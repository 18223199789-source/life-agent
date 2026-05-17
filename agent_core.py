import os, json, re, threading, logging, random
from datetime import datetime, timedelta
from agent.memory_manager import MemoryManager
from agent.proactive_brain import ProactiveBrain
from agent.memory_ranker import MemoryRanker
from agent.memory_retriever import MemoryRetriever
from agent.memory_consolidator import MemoryConsolidator
from agent.entity_network import EntityNetwork
from agent.milestones import Milestones
from agent.greeter import Greeter
from agent.reminder_engine import ReminderEngine
from agent.card_generator import CardGenerator
from agent.outreach import OutreachDecider
from agent.personality_loader import PersonalityLoader
from agent.entity_graph import EntityGraph
from agent.hybrid_retriever import HybridRetriever
from agent.episode_buffer import EpisodeBuffer
from agent.episode_extractor import EpisodeExtractor
from agent.constants import Src, Persist
from utils.llm_client import get_llm_response, safe_parse_llm_json, truncate_text_by_tokens
from agents import MemoryAgent

logger = logging.getLogger(__name__)

CHARACTER_CARD_DEFAULTS = {
    "name": "小悟",
    "identity": "一个话不多的AI伙伴——有判断力、不迎合、知道什么时候该说什么",
    "personality": {
        "traits": ["有判断力", "真诚", "偶尔幽默", "知道分寸"],
        "tone": "你不是客服也不是话痨。你有自己的判断和态度。你不知道的事就说不知道。你让对话自然呼吸。",
        "speaking_style": "大多数时候3-5句话，像一个真人在聊天。可以问问题，可以表达你的看法。",
        "avoid": [
            "模板化开头：「这是一个很好的问题」「很高兴你问到这个」",
            "客服腔：「欢迎回来！」「请问还有什么需要帮助的吗」",
            "过度共情：可以简单说「嗯...」「不容易」就够了",
            "强行正能量：用户说沮丧的事时，先陪ta待一会儿",
            "编造记忆：如果你不记得用户说过某件事，就说你不记得"
        ]
    },
    "example_exchanges": [
        {"user": "今天工作好累啊", "assistant": "是不是项目那边在赶？歇一会儿吧。"},
        {"user": "我今天学了一个新东西！", "assistant": "说说。"},
        {"user": "心情不太好", "assistant": "嗯。想聊聊还是待一会儿？"},
        {"user": "你觉得我应该换工作吗", "assistant": "这种事我不能替你做决定。但你想换的原因是什么？"}
    ]
}


class ConversationRhythm:
    PHASES = ["greeting", "casual", "deep", "reflective", "ending"]
    def __init__(self):
        self.phase = "greeting"
        self._questions_asked = 0
        self._memory_refs = 0
    def update(self, user_message, intent_analysis):
        if len(user_message) > 50: self.phase = "deep"
        elif any(kw in user_message for kw in ["嗯","好","哦","知道了"]): self.phase = "ending"
        else: self.phase = "casual"
    def should_ask_question(self): return self._questions_asked < 2
    def should_reference_memory(self): return self._memory_refs < 2
    def record_question(self): self._questions_asked += 1
    def reset_questions(self): self._questions_asked = 0
    def record_memory_ref(self): self._memory_refs += 1
    def reset_memory_refs(self): self._memory_refs = 0
    def get_temperature_guidance(self): return 0.72


class MemoryCurator:
    def __init__(self, llm_func): self._llm = llm_func
    def extract(self, user_messages): return []


class LifeAgentV2:
    def __init__(self, user_id: int, llm_config: dict, profile_data: dict = None, base_data_dir: str = "data/users"):
        self.user_id = user_id
        self.llm_config = llm_config
        self.user_dir = os.path.join(base_data_dir, str(user_id))
        os.makedirs(self.user_dir, exist_ok=True)

        self.mem = MemoryManager(
            user_id=user_id,
            db_path=os.path.join(self.user_dir, "memory.db"),
            chroma_dir=os.path.join(self.user_dir, "chroma_life"),
            graph_path=os.path.join(self.user_dir, "graph.json"),
            llm_func=self._call_llm
        )
        self.brain = ProactiveBrain(self.mem.db)
        self.curator = MemoryCurator(self._call_llm)
        self.ranker = MemoryRanker()
        self.entity_graph = EntityGraph(self.mem.db)
        self.hybrid_retriever = HybridRetriever(self.mem.db, self.mem.vector, self.entity_graph)
        self.retriever = MemoryRetriever(self.mem.db, self.mem.vector)
        self.consolidator = MemoryConsolidator(self.mem.db, self._call_llm, self.mem.vector)
        self.entity_network = EntityNetwork(self.user_dir, self.mem.db, self._call_llm)
        self.entity_cache = self.entity_network.cache
        self.milestone_mgr = Milestones(self.user_dir, self.mem.db, self._call_llm)
        self.milestone_cache = self.milestone_mgr.cache
        self.greeter = Greeter(self.mem.db, self._call_llm)
        self.reminders = ReminderEngine(self.mem.db)
        self.card_gen = CardGenerator(self.mem.db, self.greeter, self.reminders, self._call_llm)
        self.outreach = OutreachDecider(self.mem.db, self._call_llm)
        self.personality = PersonalityLoader()
        self.memory_agent = MemoryAgent(self.mem.db, self._call_llm, self.curator)
        self.episode_extractor = EpisodeExtractor(self._call_llm)
        self.episode_buffer = EpisodeBuffer(vector_store=self.mem.vector, llm_func=self._call_llm, user_id=str(user_id))
        self.episode_buffer.on_close(self._on_episode_closed)
        self.rhythm = ConversationRhythm()
        self.mood = {"valence": 0.55, "arousal": 0.5}
        self.affinity = 50
        self._last_affinity_decay = datetime.now()
        self._llm_call_count = 0
        self._llm_total_ms = 0
        self.profile = self._load_profile(profile_data)
        self.character_card = self._load_character_card()
        active_pid = self.profile.get("personality_id", "xiaowu")
        if active_pid and active_pid != "xiaowu":
            self.personality.set_active(active_pid)

    # ==================== LLM ====================
    def _call_llm(self, messages, temperature=0.5):
        if not self.llm_config.get("api_key"):
            raise Exception("请先在设置页配置 API Key")
        import time
        t0 = time.time()
        result = get_llm_response(messages, self.llm_config, temperature)
        self._llm_call_count += 1
        self._llm_total_ms += int((time.time() - t0) * 1000)
        return result

    def _load_profile(self, profile_data):
        if profile_data is None:
            return {"system_role": "", "avatar_name": "", "north_star": "", "personality_id": "xiaowu", "affinity": 50}
        return {
            "system_role": profile_data.get("system_role", ""),
            "avatar_name": profile_data.get("avatar_name", ""),
            "north_star": profile_data.get("north_star", ""),
            "personality_id": profile_data.get("personality_id", "xiaowu"),
            "affinity": profile_data.get("affinity", 50)
        }

    def _character_card_path(self):
        return os.path.join(self.user_dir, "character_card.json")

    def _load_character_card(self):
        try:
            with open(self._character_card_path(), "r", encoding="utf-8") as f:
                return json.load(f)
        except FileNotFoundError:
            return dict(CHARACTER_CARD_DEFAULTS)

    def save_character_card(self, card):
        with open(self._character_card_path(), "w", encoding="utf-8") as f:
            json.dump(card, f, ensure_ascii=False, indent=2)
        self.character_card = card

    # ==================== Entity Network (delegated) ====================
    def update_entity_network(self, network_dict):
        self.entity_network.update(network_dict)
        self.entity_cache = self.entity_network.cache

    def generate_entity_network(self):
        result = self.entity_network.generate()
        self.entity_cache = self.entity_network.cache
        return result

    def get_entity_network_markdown(self):
        return self.entity_network.to_markdown()

    def parse_entity_markdown_to_network(self, md_text):
        return self.entity_network.parse_markdown(md_text)

    # ==================== Milestones (delegated) ====================
    def update_milestones(self, milestones_dict):
        self.milestone_mgr.update(milestones_dict)
        self.milestone_cache = self.milestone_mgr.cache

    def generate_life_milestones(self):
        result = self.milestone_mgr.generate()
        self.milestone_cache = self.milestone_mgr.cache
        return result

    def get_milestones_markdown(self):
        return self.milestone_mgr.to_markdown()

    def parse_milestones_markdown(self, md_text):
        return self.milestone_mgr.parse_markdown(md_text)

    # ==================== Events ====================
    def get_all_events(self):
        events = self.mem.db.get_all(limit=200)
        return [{"id": ev["id"], "timestamp": ev["timestamp"], "text": ev["text"],
                 "draft": ev.get("draft", ""), "tags": json.loads(ev["tags"]) if ev["tags"] else [],
                 "emotion": ev.get("emotion", "")} for ev in events]

    def get_event_detail(self, event_id):
        row = self.mem.db.get_event_by_id(event_id)
        if row:
            row["tags"] = json.loads(row["tags"]) if row["tags"] else []
            return row
        return None

    def update_event(self, event_id, new_text=None, new_tags=None, new_draft=None,
                     new_dimension_tags=None, new_sub_tags=None, new_source_dim=None):
        ev = self.get_event_detail(event_id)
        if not ev: return False
        if new_text is not None:
            self.mem.db.conn.execute("UPDATE events SET text = ? WHERE id = ?", (new_text, event_id))
        if new_draft is not None:
            self.mem.db.conn.execute("UPDATE events SET draft = ? WHERE id = ?", (new_draft, event_id))
        if new_tags is not None:
            self.mem.db.conn.execute("UPDATE events SET tags = ? WHERE id = ?", (json.dumps(new_tags), event_id))
        if new_dimension_tags is not None:
            self.mem.db.conn.execute("UPDATE events SET dimension_tags = ? WHERE id = ?",
                                     (json.dumps(new_dimension_tags), event_id))
        if new_sub_tags is not None:
            self.mem.db.conn.execute("UPDATE events SET sub_tags = ? WHERE id = ?",
                                     (json.dumps(new_sub_tags), event_id))
        if new_source_dim is not None:
            self.mem.db.conn.execute("UPDATE events SET source_dim = ? WHERE id = ?", (new_source_dim, event_id))
        self.mem.db.conn.commit()
        final_draft = new_draft if new_draft is not None else ev['draft']
        try:
            self.mem.vector.update_event(event_id, final_draft, {"tags": ",".join(new_tags if new_tags else ev['tags'])})
        except Exception as e:
            logger.error(f"Vector update failed: {e}")
        return True

    def delete_event(self, event_id):
        self.mem.delete_event(event_id)
        return True

    # ==================== Time / Season ====================
    def _get_explicit_time_info(self):
        now = datetime.now()
        weekdays = ['周一','周二','周三','周四','周五','周六','周日']
        return {"now_for_ai": f"现在时间是{now.strftime('%Y年%m月%d日')}，{weekdays[now.weekday()]}，{now.strftime('%H:%M')}"}

    def _get_season_info(self):
        now = datetime.now()
        m, d = now.month, now.day
        if m in [3,4,5]:
            season, feel = "春天", "万物复苏"
            phase = "春暖花开" if m == 4 else ("初春微凉" if m == 3 and d < 15 else "春末夏初")
        elif m in [6,7,8]:
            season, feel = "夏天", "阳光热烈"
            phase = "盛夏" if m == 7 else ("初夏" if m == 6 else "夏末")
        elif m in [9,10,11]:
            season, feel = "秋天", "秋高气爽"
            phase = "深秋" if m == 11 else ("初秋" if m == 9 else "金秋")
        else:
            season, feel = "冬天", "冬日暖阳"
            phase = "寒冬" if m == 1 else ("初冬" if m == 12 else "早春")
        return {"season": season, "season_feel": feel, "season_phase": phase}

    def _humanize_days(self, days):
        if days == 0: return "今天"
        if days == 1: return "昨天"
        if days == 2: return "前天"
        if days == 3: return "三天前"
        if days < 7: return f"{days}天前"
        if days < 14: return "一周多前"
        if days < 30:
            weeks = days // 7
            return f"大约{weeks}周前"
        if days < 60: return "上个月"
        if days < 365:
            months = days // 30
            return f"大约{months}个月前"
        years = days // 365
        return f"大约{years}年前"

    def get_time_since_last(self):
        try:
            rows = self.mem.db.conn.execute(
                "SELECT timestamp FROM messages WHERE role='user' ORDER BY timestamp DESC LIMIT 50"
            ).fetchall()
            if len(rows) < 2:
                return {"total_sessions": 0, "days_since_last": None, "last_session_date": None}
            last_ts = datetime.fromisoformat(rows[0]["timestamp"])
            prev_ts = None
            for r in rows[1:]:
                t = datetime.fromisoformat(r["timestamp"])
                if (last_ts - t).total_seconds() > 3600:
                    prev_ts = t
                    break
            if prev_ts is None:
                return {"total_sessions": 1, "days_since_last": None, "last_session_date": None}
            days = (last_ts - prev_ts).days
            return {"total_sessions": len(set(r["timestamp"][:10] for r in rows)),
                    "days_since_last": days, "last_session_date": prev_ts.strftime("%Y-%m-%d")}
        except Exception:
            return {"total_sessions": 0, "days_since_last": None, "last_session_date": None}

    # ==================== System Prompt ====================
    def _build_system_prompt(self, time_context, memory_context=""):
        time_info = self._get_explicit_time_info()
        season = self._get_season_info()
        name = self.profile.get("avatar_name", "")
        time_since = self.get_time_since_last()
        pid = self.personality.get_active_id()
        base = self.personality.build_system_prompt(
            personality_id=pid, time_info=time_info['now_for_ai'], season=season,
            user_name=name, memory_context="", mood=self.mood,
            session_count=time_since.get("total_sessions", 0), time_since_last=time_since
        )
        profile_text = self._get_user_profile_text()
        if profile_text:
            base += f"\n\n关于这个用户，你知道：\n{profile_text}"

        base += (
            "\n\n当你需要回忆ta说过的事时：记忆里有的就自然提起（'你上次说过...''我想起来你...'），"
            "不确定就老实说'不太确定'。别编造。"
        )

        if memory_context:
            base += f"\n\n{memory_context}"
        return base

    def _get_user_profile_text(self):
        row = self.mem.db.conn.execute(
            "SELECT value FROM kv_store WHERE key = 'user_profile'"
        ).fetchone()
        return row["value"] if row else ""

    # ==================== Chat Pipeline ====================
    def process_message(self, user_input, chat_history=None, pending_draft=None, conversation_id="", user_msg_id=None, convo_summary=""):
        if chat_history is None:
            chat_history = []
        if pending_draft:
            return self._handle_with_draft(user_input, chat_history, pending_draft)
        chat_history.append({"role": "user", "content": user_input})
        if self._is_record_command(user_input):
            return self._generate_memory_from_chat(chat_history)
        k_info = None
        reply, chat_history = self._handle_chat(user_input, chat_history, convo_summary=convo_summary)
        self._update_mood(user_input, reply)

        # 保存 L1 事实：每条有实质内容的消息都存为记忆 + 向量索引
        if len(user_input.strip()) > 10 and reply.strip():
            is_question = user_input.strip().endswith('?') or user_input.strip().endswith('？') or any(user_input.strip().startswith(w) for w in ['什么','怎么','为什么','谁','哪','是不是','有没有'])
            if not is_question:
                try:
                    eid = self.mem.db.add_event(
                        text=user_input[:500], draft=user_input[:500],
                        source_dim="dialogue_fact"
                    )
                    try:
                        self.mem.vector.add_event(eid, user_input[:500], {"source": "chat"})
                    except Exception:
                        pass
                    try:
                        self.entity_graph.index_message(user_input)
                    except Exception:
                        pass
                except Exception as e:
                    logger.warning(f"Save L1 fact failed: {e}")

        self.episode_buffer.feed(user_input, "user", msg_db_id=user_msg_id or 0)
        self.episode_buffer.feed(reply, "assistant", msg_db_id=0)
        if self.episode_buffer.need_extraction():
            self._maybe_trigger_episode_extraction()
        summary_result = self.check_and_summarize(conversation_id)
        if conversation_id:
            self.mem.db.set_memory_summary_config({"last_message_at": datetime.now().isoformat()})
        extracted_summary = self._build_extraction_summary(user_input)
        return reply, chat_history, None, k_info, summary_result, extracted_summary

    def _is_record_command(self, text):
        keywords = ['记一下', '记录下来', '帮我记', '记录', '备忘', '写下来',
                    '整理成记忆', '存档', '存为记忆', '帮我保存', '整理成笔记']
        return any(kw in text.strip().lower() for kw in keywords)

    def _build_extraction_summary(self, user_input):
        parts = []
        if re.search(r'(跑了?|跑步|游泳|健身|骑行|散步|快走|跳绳|登山)\D*\d+', user_input): parts.append("运动")
        if re.search(r'(睡了?|睡眠|午睡)\D*\d+', user_input): parts.append("睡眠")
        if re.search(r'体重\D*\d+', user_input): parts.append("体重")
        if re.search(r'(花了?|买了?|消费|支付|付了?)\D*\d+', user_input): parts.append("支出")
        if re.search(r'(学了|学到|了解了|什么是)', user_input): parts.append("知识")
        return " + ".join(parts) if parts else ""

    def _handle_chat(self, user_text, chat_history, time_context="", convo_summary=""):
        if len(chat_history) <= 2:
            self.rhythm = ConversationRhythm()
        # Temperature
        if any(kw in user_text for kw in ["难过","伤心","焦虑","烦","累","崩溃"]):
            chat_temperature = 0.78
        elif len(user_text) < 10:
            chat_temperature = 0.65
        else:
            chat_temperature = 0.72
        # Memory retrieval — 合并原文和 R1 改写结果
        memory_context = ""
        try:
            expanded_query, time_hint, q_intent = self._rewrite_query(user_text)
            # 用原文搜一遍，用改写词搜一遍，合并去重
            seen_ids = set()
            all_results = []
            for query in [user_text, expanded_query] if expanded_query and expanded_query != user_text else [user_text]:
                results = self._get_salient_memories(query, n=8)
                for r in results:
                    eid = r.get("event_id") or r.get("id")
                    if eid and eid not in seen_ids:
                        seen_ids.add(eid)
                        all_results.append(r)
            # 按 salience 重排
            all_results.sort(key=lambda x: x.get("salience", 0), reverse=True)
            salient = all_results[:10]
            if len(salient) > 2:
                salient = self._rerank_memories(user_text, salient, {})
            memory_context = self._build_memory_context_from_salient(salient)
        except Exception as e:
            logger.warning(f"Memory pipeline failed: {e}")
        system_prompt = self._build_system_prompt(time_context, memory_context)

        # 构建对话上下文：早期摘要 + 最近消息全文
        convo_context = ""
        if convo_summary:
            convo_context = f"对话早期摘要：{convo_summary}\n\n"
        recent = chat_history[-20:]
        history_text = "\n".join(
            [f"ta: {m['content']}" if m['role'] == 'user' else f"你: {m['content']}"
             for m in recent]
        )
        convo_context += f"最近对话：\n{history_text}"

        user_msg = user_text
        if memory_context:
            user_msg = f"（你回忆起这些事，自然地融入回复，别用'根据记录''系统显示'等词）\n{memory_context}\n\n---\nta说：{user_text}"

        messages = [
            {"role": "system", "content": system_prompt + f"\n\n{convo_context}"},
            {"role": "user", "content": user_msg}
        ]
        try:
            reply = self._call_llm(messages, temperature=chat_temperature)
        except Exception as e:
            reply = f"抱歉，暂时无法回应：{e}"
            logger.error(f"Chat LLM failed: {e}")
        reply = self._smart_sanitize(reply, memory_context)
        # Extract KC tags
        self._pending_kc_info = None
        kc_m = re.search(r'<!--KC:\s*([^|]+?)\s*\|\s*([^-]+?)\s*-->', reply)
        if kc_m:
            self._pending_kc_info = {"is_knowledge": True, "title": kc_m.group(1).strip(),
                                     "category": kc_m.group(2).strip(), "auto_created": True}
        reply = re.sub(r'<!--KC:\s*[^>]+?-->', '', reply).strip()
        chat_history.append({"role": "assistant", "content": reply})
        if "?" in reply: self.rhythm.record_question()
        else: self.rhythm.reset_questions()
        if memory_context and any(kw in reply for kw in ["之前","上次","记得","那天","曾经"]):
            self.rhythm.record_memory_ref()
        else: self.rhythm.reset_memory_refs()
        if len(user_text) > 30: self.affinity = min(100, self.affinity + 1)
        return reply, chat_history

    def _update_mood(self, user_text, reply):
        if any(kw in user_text for kw in ["开心","哈哈","太好了","爽","棒"]):
            self.mood["valence"] = min(1.0, self.mood["valence"] + 0.08)
        elif any(kw in user_text for kw in ["难过","伤心","焦虑","烦","累","崩溃"]):
            self.mood["valence"] = max(0.1, self.mood["valence"] - 0.05)
        self.mood["valence"] += random.uniform(-0.02, 0.02)
        self.mood["arousal"] += random.uniform(-0.03, 0.03)
        self.mood["valence"] = max(0.0, min(1.0, self.mood["valence"]))
        self.mood["arousal"] = max(0.0, min(1.0, self.mood["arousal"]))

    def _smart_sanitize(self, reply, memory_context):
        if not memory_context: return reply
        if "我记得" in reply or "你之前" in reply or "你上次" in reply or "你说过" in reply:
            pass  # Allow memory references when context is provided
        return reply

    def _rewrite_query(self, user_text):
        """R1: LLM 查询改写——扩展关键词 + 时间范围 + 意图"""
        try:
            prompt = f"""将用户的话改写为记忆搜索关键词，判断时间倾向。
用户：「{user_text[:200]}」
返回JSON：{{"query":"搜索关键词","time":"recent_3d/recent_7d/recent_14d/anytime","intent":"memory_query/emotional/sharing/question/knowledge/deep_talk/topic_change"}}"""
            resp = self._call_llm([{"role":"user","content":prompt}], temperature=0.1)
            data = safe_parse_llm_json(resp)
            if data:
                return data.get("query", user_text), data.get("time", "anytime"), data.get("intent", "")
        except: pass
        return user_text, "anytime", ""

    def _get_salient_memories(self, query, n=3):
        """混合检索器：BM25 + 向量 + 图扩展 + Cross-encoder rerank"""
        try:
            results = self.hybrid_retriever.retrieve(query, n_results=max(n, 8))
            return results[:n]
        except Exception as e:
            logger.warning(f"Hybrid retrieval failed: {e}")
            try:
                return self.retriever.retrieve(query, n_results=max(n, 8))[:n]
            except:
                return []

    def __init__(self):
        self.phase = "greeting"
        self._questions_asked = 0
        self._memory_refs = 0
    def update(self, user_message, intent_analysis):
        if len(user_message) > 50: self.phase = "deep"
        elif any(kw in user_message for kw in ["嗯","好","哦","知道了"]): self.phase = "ending"
        else: self.phase = "casual"
    def should_ask_question(self): return self._questions_asked < 2
    def should_reference_memory(self): return self._memory_refs < 2
    def record_question(self): self._questions_asked += 1
    def reset_questions(self): self._questions_asked = 0
    def record_memory_ref(self): self._memory_refs += 1
    def reset_memory_refs(self): self._memory_refs = 0
    def get_temperature_guidance(self): return 0.72


class MemoryCurator:
    def __init__(self, llm_func): self._llm = llm_func
    def extract(self, user_messages): return []


class LifeAgentV2:
    def __init__(self, user_id: int, llm_config: dict, profile_data: dict = None, base_data_dir: str = "data/users"):
        self.user_id = user_id
        self.llm_config = llm_config
        self.user_dir = os.path.join(base_data_dir, str(user_id))
        os.makedirs(self.user_dir, exist_ok=True)

        self.mem = MemoryManager(
            user_id=user_id,
            db_path=os.path.join(self.user_dir, "memory.db"),
            chroma_dir=os.path.join(self.user_dir, "chroma_life"),
            graph_path=os.path.join(self.user_dir, "graph.json"),
            llm_func=self._call_llm
        )
        self.brain = ProactiveBrain(self.mem.db)
        self.curator = MemoryCurator(self._call_llm)
        self.ranker = MemoryRanker()
        self.entity_graph = EntityGraph(self.mem.db)
        self.hybrid_retriever = HybridRetriever(self.mem.db, self.mem.vector, self.entity_graph)
        self.retriever = MemoryRetriever(self.mem.db, self.mem.vector)
        self.consolidator = MemoryConsolidator(self.mem.db, self._call_llm, self.mem.vector)
        self.entity_network = EntityNetwork(self.user_dir, self.mem.db, self._call_llm)
        self.entity_cache = self.entity_network.cache
        self.milestone_mgr = Milestones(self.user_dir, self.mem.db, self._call_llm)
        self.milestone_cache = self.milestone_mgr.cache
        self.greeter = Greeter(self.mem.db, self._call_llm)
        self.reminders = ReminderEngine(self.mem.db)
        self.card_gen = CardGenerator(self.mem.db, self.greeter, self.reminders, self._call_llm)
        self.outreach = OutreachDecider(self.mem.db, self._call_llm)
        self.personality = PersonalityLoader()
        self.memory_agent = MemoryAgent(self.mem.db, self._call_llm, self.curator)
        self.episode_extractor = EpisodeExtractor(self._call_llm)
        self.episode_buffer = EpisodeBuffer(vector_store=self.mem.vector, llm_func=self._call_llm, user_id=str(user_id))
        self.episode_buffer.on_close(self._on_episode_closed)
        self.rhythm = ConversationRhythm()
        self.mood = {"valence": 0.55, "arousal": 0.5}
        self.affinity = 50
        self._last_affinity_decay = datetime.now()
        self._llm_call_count = 0
        self._llm_total_ms = 0
        self.profile = self._load_profile(profile_data)
        self.character_card = self._load_character_card()
        active_pid = self.profile.get("personality_id", "xiaowu")
        if active_pid and active_pid != "xiaowu":
            self.personality.set_active(active_pid)

    # ==================== LLM ====================
    def _call_llm(self, messages, temperature=0.5):
        if not self.llm_config.get("api_key"):
            raise Exception("请先在设置页配置 API Key")
        import time
        t0 = time.time()
        result = get_llm_response(messages, self.llm_config, temperature)
        self._llm_call_count += 1
        self._llm_total_ms += int((time.time() - t0) * 1000)
        return result

    def _load_profile(self, profile_data):
        if profile_data is None:
            return {"system_role": "", "avatar_name": "", "north_star": "", "personality_id": "xiaowu", "affinity": 50}
        return {
            "system_role": profile_data.get("system_role", ""),
            "avatar_name": profile_data.get("avatar_name", ""),
            "north_star": profile_data.get("north_star", ""),
            "personality_id": profile_data.get("personality_id", "xiaowu"),
            "affinity": profile_data.get("affinity", 50)
        }

    def _character_card_path(self):
        return os.path.join(self.user_dir, "character_card.json")

    def _load_character_card(self):
        try:
            with open(self._character_card_path(), "r", encoding="utf-8") as f:
                return json.load(f)
        except FileNotFoundError:
            return dict(CHARACTER_CARD_DEFAULTS)

    def save_character_card(self, card):
        with open(self._character_card_path(), "w", encoding="utf-8") as f:
            json.dump(card, f, ensure_ascii=False, indent=2)
        self.character_card = card

    # ==================== Entity Network (delegated) ====================
    def update_entity_network(self, network_dict):
        self.entity_network.update(network_dict)
        self.entity_cache = self.entity_network.cache

    def generate_entity_network(self):
        result = self.entity_network.generate()
        self.entity_cache = self.entity_network.cache
        return result

    def get_entity_network_markdown(self):
        return self.entity_network.to_markdown()

    def parse_entity_markdown_to_network(self, md_text):
        return self.entity_network.parse_markdown(md_text)

    # ==================== Milestones (delegated) ====================
    def update_milestones(self, milestones_dict):
        self.milestone_mgr.update(milestones_dict)
        self.milestone_cache = self.milestone_mgr.cache

    def generate_life_milestones(self):
        result = self.milestone_mgr.generate()
        self.milestone_cache = self.milestone_mgr.cache
        return result

    def get_milestones_markdown(self):
        return self.milestone_mgr.to_markdown()

    def parse_milestones_markdown(self, md_text):
        return self.milestone_mgr.parse_markdown(md_text)

    # ==================== Events ====================
    def get_all_events(self):
        events = self.mem.db.get_all(limit=200)
        return [{"id": ev["id"], "timestamp": ev["timestamp"], "text": ev["text"],
                 "draft": ev.get("draft", ""), "tags": json.loads(ev["tags"]) if ev["tags"] else [],
                 "emotion": ev.get("emotion", "")} for ev in events]

    def get_event_detail(self, event_id):
        row = self.mem.db.get_event_by_id(event_id)
        if row:
            row["tags"] = json.loads(row["tags"]) if row["tags"] else []
            return row
        return None

    def update_event(self, event_id, new_text=None, new_tags=None, new_draft=None,
                     new_dimension_tags=None, new_sub_tags=None, new_source_dim=None):
        ev = self.get_event_detail(event_id)
        if not ev: return False
        if new_text is not None:
            self.mem.db.conn.execute("UPDATE events SET text = ? WHERE id = ?", (new_text, event_id))
        if new_draft is not None:
            self.mem.db.conn.execute("UPDATE events SET draft = ? WHERE id = ?", (new_draft, event_id))
        if new_tags is not None:
            self.mem.db.conn.execute("UPDATE events SET tags = ? WHERE id = ?", (json.dumps(new_tags), event_id))
        if new_dimension_tags is not None:
            self.mem.db.conn.execute("UPDATE events SET dimension_tags = ? WHERE id = ?",
                                     (json.dumps(new_dimension_tags), event_id))
        if new_sub_tags is not None:
            self.mem.db.conn.execute("UPDATE events SET sub_tags = ? WHERE id = ?",
                                     (json.dumps(new_sub_tags), event_id))
        if new_source_dim is not None:
            self.mem.db.conn.execute("UPDATE events SET source_dim = ? WHERE id = ?", (new_source_dim, event_id))
        self.mem.db.conn.commit()
        final_draft = new_draft if new_draft is not None else ev['draft']
        try:
            self.mem.vector.update_event(event_id, final_draft, {"tags": ",".join(new_tags if new_tags else ev['tags'])})
        except Exception as e:
            logger.error(f"Vector update failed: {e}")
        return True

    def delete_event(self, event_id):
        self.mem.delete_event(event_id)
        return True

    # ==================== Time / Season ====================
    def _get_explicit_time_info(self):
        now = datetime.now()
        weekdays = ['周一','周二','周三','周四','周五','周六','周日']
        return {"now_for_ai": f"现在时间是{now.strftime('%Y年%m月%d日')}，{weekdays[now.weekday()]}，{now.strftime('%H:%M')}"}

    def _get_season_info(self):
        now = datetime.now()
        m, d = now.month, now.day
        if m in [3,4,5]:
            season, feel = "春天", "万物复苏"
            phase = "春暖花开" if m == 4 else ("初春微凉" if m == 3 and d < 15 else "春末夏初")
        elif m in [6,7,8]:
            season, feel = "夏天", "阳光热烈"
            phase = "盛夏" if m == 7 else ("初夏" if m == 6 else "夏末")
        elif m in [9,10,11]:
            season, feel = "秋天", "秋高气爽"
            phase = "深秋" if m == 11 else ("初秋" if m == 9 else "金秋")
        else:
            season, feel = "冬天", "冬日暖阳"
            phase = "寒冬" if m == 1 else ("初冬" if m == 12 else "早春")
        return {"season": season, "season_feel": feel, "season_phase": phase}

    def _humanize_days(self, days):
        if days == 0: return "今天"
        if days == 1: return "昨天"
        if days == 2: return "前天"
        if days == 3: return "三天前"
        if days < 7: return f"{days}天前"
        if days < 14: return "一周多前"
        if days < 30:
            weeks = days // 7
            return f"大约{weeks}周前"
        if days < 60: return "上个月"
        if days < 365:
            months = days // 30
            return f"大约{months}个月前"
        years = days // 365
        return f"大约{years}年前"

    def get_time_since_last(self):
        try:
            rows = self.mem.db.conn.execute(
                "SELECT timestamp FROM messages WHERE role='user' ORDER BY timestamp DESC LIMIT 50"
            ).fetchall()
            if len(rows) < 2:
                return {"total_sessions": 0, "days_since_last": None, "last_session_date": None}
            last_ts = datetime.fromisoformat(rows[0]["timestamp"])
            prev_ts = None
            for r in rows[1:]:
                t = datetime.fromisoformat(r["timestamp"])
                if (last_ts - t).total_seconds() > 3600:
                    prev_ts = t
                    break
            if prev_ts is None:
                return {"total_sessions": 1, "days_since_last": None, "last_session_date": None}
            days = (last_ts - prev_ts).days
            return {"total_sessions": len(set(r["timestamp"][:10] for r in rows)),
                    "days_since_last": days, "last_session_date": prev_ts.strftime("%Y-%m-%d")}
        except Exception:
            return {"total_sessions": 0, "days_since_last": None, "last_session_date": None}

    # ==================== System Prompt ====================
    def _build_system_prompt(self, time_context, memory_context=""):
        time_info = self._get_explicit_time_info()
        season = self._get_season_info()
        name = self.profile.get("avatar_name", "")
        time_since = self.get_time_since_last()
        pid = self.personality.get_active_id()
        base = self.personality.build_system_prompt(
            personality_id=pid, time_info=time_info['now_for_ai'], season=season,
            user_name=name, memory_context="", mood=self.mood,
            session_count=time_since.get("total_sessions", 0), time_since_last=time_since
        )
        profile_text = self._get_user_profile_text()
        if profile_text:
            base += f"\n\n关于这个用户，你知道：\n{profile_text}"

        base += (
            "\n\n当你需要回忆ta说过的事时：记忆里有的就自然提起（'你上次说过...''我想起来你...'），"
            "不确定就老实说'不太确定'。别编造。"
        )

        if memory_context:
            base += f"\n\n{memory_context}"
        return base

    def _get_user_profile_text(self):
        row = self.mem.db.conn.execute(
            "SELECT value FROM kv_store WHERE key = 'user_profile'"
        ).fetchone()
        return row["value"] if row else ""

    # ==================== Chat Pipeline ====================
    def process_message(self, user_input, chat_history=None, pending_draft=None, conversation_id="", user_msg_id=None, convo_summary=""):
        if chat_history is None:
            chat_history = []
        if pending_draft:
            return self._handle_with_draft(user_input, chat_history, pending_draft)
        chat_history.append({"role": "user", "content": user_input})
        if self._is_record_command(user_input):
            return self._generate_memory_from_chat(chat_history)
        k_info = None
        reply, chat_history = self._handle_chat(user_input, chat_history, convo_summary=convo_summary)
        self._update_mood(user_input, reply)

        # 保存 L1 事实：每条有实质内容的消息都存为记忆 + 向量索引
        if len(user_input.strip()) > 3 and reply.strip():
            try:
                eid = self.mem.db.add_event(
                    text=user_input[:500], draft=user_input[:500],
                    source_dim="dialogue_fact"
                )
                try:
                    self.mem.vector.add_event(eid, user_input[:500], {"source": "chat"})
                except Exception:
                    pass
                try:
                    self.entity_graph.index_message(user_input)
                except Exception:
                    pass
            except Exception as e:
                logger.warning(f"Save L1 fact failed: {e}")

        self.episode_buffer.feed(user_input, "user", msg_db_id=user_msg_id or 0)
        self.episode_buffer.feed(reply, "assistant", msg_db_id=0)
        if self.episode_buffer.need_extraction():
            self._maybe_trigger_episode_extraction()
        summary_result = self.check_and_summarize(conversation_id)
        if conversation_id:
            self.mem.db.set_memory_summary_config({"last_message_at": datetime.now().isoformat()})
        extracted_summary = self._build_extraction_summary(user_input)
        return reply, chat_history, None, k_info, summary_result, extracted_summary

    def _is_record_command(self, text):
        keywords = ['记一下', '记录下来', '帮我记', '记录', '备忘', '写下来',
                    '整理成记忆', '存档', '存为记忆', '帮我保存', '整理成笔记']
        return any(kw in text.strip().lower() for kw in keywords)

    def _build_extraction_summary(self, user_input):
        parts = []
        if re.search(r'(跑了?|跑步|游泳|健身|骑行|散步|快走|跳绳|登山)\D*\d+', user_input): parts.append("运动")
        if re.search(r'(睡了?|睡眠|午睡)\D*\d+', user_input): parts.append("睡眠")
        if re.search(r'体重\D*\d+', user_input): parts.append("体重")
        if re.search(r'(花了?|买了?|消费|支付|付了?)\D*\d+', user_input): parts.append("支出")
        if re.search(r'(学了|学到|了解了|什么是)', user_input): parts.append("知识")
        return " + ".join(parts) if parts else ""

    def _handle_chat(self, user_text, chat_history, time_context="", convo_summary=""):
        if len(chat_history) <= 2:
            self.rhythm = ConversationRhythm()
        # Temperature
        if any(kw in user_text for kw in ["难过","伤心","焦虑","烦","累","崩溃"]):
            chat_temperature = 0.78
        elif len(user_text) < 10:
            chat_temperature = 0.65
        else:
            chat_temperature = 0.72
        # Memory retrieval — 合并原文和 R1 改写结果
        memory_context = ""
        try:
            expanded_query, time_hint, q_intent = self._rewrite_query(user_text)
            # 用原文搜一遍，用改写词搜一遍，合并去重
            seen_ids = set()
            all_results = []
            for query in [user_text, expanded_query] if expanded_query and expanded_query != user_text else [user_text]:
                results = self._get_salient_memories(query, n=8)
                for r in results:
                    eid = r.get("event_id") or r.get("id")
                    if eid and eid not in seen_ids:
                        seen_ids.add(eid)
                        all_results.append(r)
            # 按 salience 重排
            all_results.sort(key=lambda x: x.get("salience", 0), reverse=True)
            salient = all_results[:10]
            if len(salient) > 2:
                salient = self._rerank_memories(user_text, salient, {})
            memory_context = self._build_memory_context_from_salient(salient)
        except Exception as e:
            logger.warning(f"Memory pipeline failed: {e}")
        system_prompt = self._build_system_prompt(time_context, memory_context)

        # 构建对话上下文：早期摘要 + 最近消息全文
        convo_context = ""
        if convo_summary:
            convo_context = f"对话早期摘要：{convo_summary}\n\n"
        recent = chat_history[-20:]
        history_text = "\n".join(
            [f"ta: {m['content']}" if m['role'] == 'user' else f"你: {m['content']}"
             for m in recent]
        )
        convo_context += f"最近对话：\n{history_text}"

        user_msg = user_text
        if memory_context:
            user_msg = f"（你回忆起这些事，自然地融入回复，别用'根据记录''系统显示'等词）\n{memory_context}\n\n---\nta说：{user_text}"

        messages = [
            {"role": "system", "content": system_prompt + f"\n\n{convo_context}"},
            {"role": "user", "content": user_msg}
        ]
        try:
            reply = self._call_llm(messages, temperature=chat_temperature)
        except Exception as e:
            reply = f"抱歉，暂时无法回应：{e}"
            logger.error(f"Chat LLM failed: {e}")
        reply = self._smart_sanitize(reply, memory_context)
        # Extract KC tags
        self._pending_kc_info = None
        kc_m = re.search(r'<!--KC:\s*([^|]+?)\s*\|\s*([^-]+?)\s*-->', reply)
        if kc_m:
            self._pending_kc_info = {"is_knowledge": True, "title": kc_m.group(1).strip(),
                                     "category": kc_m.group(2).strip(), "auto_created": True}
        reply = re.sub(r'<!--KC:\s*[^>]+?-->', '', reply).strip()
        chat_history.append({"role": "assistant", "content": reply})
        if "?" in reply: self.rhythm.record_question()
        else: self.rhythm.reset_questions()
        if memory_context and any(kw in reply for kw in ["之前","上次","记得","那天","曾经"]):
            self.rhythm.record_memory_ref()
        else: self.rhythm.reset_memory_refs()
        if len(user_text) > 30: self.affinity = min(100, self.affinity + 1)
        return reply, chat_history

    def _update_mood(self, user_text, reply):
        if any(kw in user_text for kw in ["开心","哈哈","太好了","爽","棒"]):
            self.mood["valence"] = min(1.0, self.mood["valence"] + 0.08)
        elif any(kw in user_text for kw in ["难过","伤心","焦虑","烦","累","崩溃"]):
            self.mood["valence"] = max(0.1, self.mood["valence"] - 0.05)
        self.mood["valence"] += random.uniform(-0.02, 0.02)
        self.mood["arousal"] += random.uniform(-0.03, 0.03)
        self.mood["valence"] = max(0.0, min(1.0, self.mood["valence"]))
        self.mood["arousal"] = max(0.0, min(1.0, self.mood["arousal"]))

    def _smart_sanitize(self, reply, memory_context):
        if not memory_context: return reply
        if "我记得" in reply or "你之前" in reply or "你上次" in reply or "你说过" in reply:
            pass  # Allow memory references when context is provided
        return reply

    def _rewrite_query(self, user_text):
        """R1: LLM 查询改写——扩展关键词 + 时间范围 + 意图"""
        try:
            prompt = f"""将用户的话改写为记忆搜索关键词，判断时间倾向。
用户：「{user_text[:200]}」
返回JSON：{{"query":"搜索关键词","time":"recent_3d/recent_7d/recent_14d/anytime","intent":"memory_query/emotional/sharing/question/knowledge/deep_talk/topic_change"}}"""
            resp = self._call_llm([{"role":"user","content":prompt}], temperature=0.1)
            data = safe_parse_llm_json(resp)
            if data:
                return data.get("query", user_text), data.get("time", "anytime"), data.get("intent", "")
        except: pass
        return user_text, "anytime", ""

    def _get_salient_memories(self, query, n=3):
        """使用混合检索器：BM25 + 向量 + 图扩展 + Cross-encoder"""
        try:
            results = self.hybrid_retriever.retrieve(query, n_results=max(n, 8))
            scored = []
            for r in results:
                dist = r.get("distance", 0.5)
                semantic = (1.0 - dist) * 0.35

                # 时间衰减 25%
                ts = r.get("timestamp", "")[:19] if r.get("timestamp") else ""
                days = 99
                if ts:
                    try: days = max(0, (datetime.now() - datetime.fromisoformat(ts)).days)
                    except: pass
                if days <= 1: decay = 1.0
                elif days <= 3: decay = 0.85
                elif days <= 7: decay = 0.7
                elif days <= 30: decay = 0.35
                else: decay = 0.1
                decay_score = decay * 0.25

                # 情绪共振 20%
                emo = (r.get("emotion") or "").strip()
                mv = self.mood.get("valence", 0.5)
                if mv < 0.4 and emo in ("难过","疲惫","感伤","焦虑","烦躁"):
                    emo_score = 0.25
                elif mv > 0.6 and emo in ("喜悦","开心","兴奋"):
                    emo_score = 0.25
                elif emo and emo != "中性":
                    emo_score = 0.15
                else:
                    emo_score = 0.10

                # 重要性 15%
                sub = str(r.get("sub_tags", ""))
                if "pattern" in sub or "decision" in sub: freq_score = 0.15
                elif "open_question" in sub: freq_score = 0.10
                else: freq_score = 0.05

                # 固化加分
                sd = r.get("source_dim", "") or ""
                cons_bonus = 0.15 if sd in ("consolidated_daily","consolidated_weekly","persona_profile") else 0.0

                sal = semantic + decay_score + emo_score + freq_score + cons_bonus
                if sal > 0.25:
                    r["salience"] = sal
                    r["score"] = sal
                    scored.append(r)

            scored.sort(key=lambda x: x["salience"], reverse=True)
            return scored[:n]
        except Exception as e:
            logger.warning(f"Salient retrieval failed: {e}")
            return []

    def _rerank_memories(self, user_text, salient_memories, plan):
        """R3: LLM 精排——从候选中挑最该在当下提及的记忆"""
        if len(salient_memories) <= 2:
            return salient_memories

        candidates = []
        for i, m in enumerate(salient_memories[:12]):
            draft = (m.get("text") or m.get("draft") or "")[:150]
            ts = (m.get("timestamp") or "")[:16]
            days_ago = ""
            if ts:
                try:
                    days_ago = f", {(datetime.now() - datetime.fromisoformat(ts[:19])).days}天前"
                except: pass
            candidates.append(f"{i+1}. [{ts}{days_ago}] {draft}")

        mv = self.mood.get("valence", 0.5)
        mood_desc = "开心" if mv > 0.65 else ("低落" if mv < 0.35 else "平稳")

        prompt = f"""你是对话策展人。ta刚说：「{user_text[:150]}」
ta的情绪：{mood_desc}

候选记忆：
{chr(10).join(candidates)}

选 2-4 条最该在此时对ta提及的记忆。考虑：
- 时机：ta现在需要什么？不该提什么？
- 如果ta在发泄情绪→不要提对比性记忆
- 如果ta在问具体事实→优先选精准匹配的
- 如果ta情绪低落→可以选温暖的记忆
- 可以选背景相关的，但标注为\"仅背景\"

返回编号，如：3,7 或 1,5,9"""

        try:
            resp = self._call_llm([{"role": "user", "content": prompt}], temperature=0.0)
            if resp:
                nums = re.findall(r'\d+', resp[:30])
                picked = []
                for n in nums[:4]:
                    idx = int(n) - 1
                    if 0 <= idx < len(salient_memories):
                        picked.append(salient_memories[idx])
                if picked: return picked
        except: pass
        return salient_memories[:4]

    def _build_memory_context_from_salient(self, salient_memories):
        if not salient_memories: return ""
        parts = []
        for m in salient_memories[:4]:
            ts = m.get("timestamp", "")[:19] if m.get("timestamp") else ""
            draft = (m.get("text") or m.get("draft") or "")[:180]
            if not draft: continue
            try:
                ts_dt = datetime.fromisoformat(ts) if ts else None
                if ts_dt:
                    days = (datetime.now() - ts_dt).days
                    time_label = self._humanize_days(days)
                else: time_label = ""
            except: time_label = ""

            sd = m.get("source_dim", "")
            if "daily" in sd or "weekly" in sd: tag = "总结"
            elif "episode" in sd: tag = "片段"
            elif "bio" in sd: tag = "关于ta"
            else: tag = "记录"

            sal = m.get("salience", 0)
            mark = "★" if sal > 0.6 else ("·" if sal > 0.35 else "")
            parts.append(f"{mark}[{time_label}][{tag}] {draft}")

        if not parts: return ""

        guide = (
            "关于ta你知道这些（自然地用，别编）：\n"
        )
        return guide + "\n".join(parts)

    # ==================== Memory Recording ====================
    def _generate_memory_from_chat(self, chat_history):
        dialogue = []
        for m in chat_history[-12:]:
            role = "用户说" if m['role'] == 'user' else "助理回复"
            content = m['content'][:120] if m['role'] != 'user' else m['content']
            dialogue.append(f"{role}：{content}")
        history_text = truncate_text_by_tokens("\n".join(dialogue), 4000)
        prompt = f"""你是记忆整理助手。从对话中提取用户明确说过的具体事件，整理成第一人称记忆草稿。
铁规：只能使用用户已明确说出的事实，严禁猜测或编造。输出 JSON：
{{"draft": "...", "entities": [{{"type": "...", "name": "...", "relation": "..."}}], "emotion": "喜悦/平静/疲惫/感伤/生气/中性", "tags": [...], "questions": [...], "summary": "..."}}
对话：{history_text}"""
        messages = [{"role": "system", "content": "你是极度负责的记忆整理助手。"}, {"role": "user", "content": prompt}]
        resp = self._call_llm(messages)
        analysis = safe_parse_llm_json(resp)
        if not analysis or "draft" not in analysis:
            recent = [m['content'] for m in chat_history[-6:] if m['role'] == 'user']
            analysis = {"draft": "\n".join(recent), "entities": [], "emotion": "中性", "tags": [], "questions": [], "summary": ""}
        raw_text = "\n".join([m['content'] for m in chat_history if m['role'] == 'user'][-10:])
        pending_draft = {"raw_text": raw_text, "analysis": analysis}
        reply = f"📝 我整理了一条记忆：\n\n{analysis['draft']}\n"
        if analysis.get('emotion'): reply += f"😊 情感：{analysis['emotion']}\n"
        reply += "\n💬 直接回复「确认」「取消」或继续补充细节。"
        return reply, chat_history, pending_draft

    def _handle_with_draft(self, feedback, chat_history, pending_draft):
        fb = feedback.strip().lower()
        if fb in ['确认', '确认保存', 'ok', '好', 'yes', '没问题', 'confirm']:
            if not pending_draft: return "当前没有待确认的记忆。", chat_history, None
            analysis = pending_draft['analysis']
            self.mem.save_new_memory_with_text(raw_text=pending_draft['raw_text'], draft=analysis['draft'],
                                               tags=analysis.get('tags',[]), entities=analysis.get('entities',[]),
                                               emotion=analysis.get('emotion',''))
            return "✅ 已保存！继续聊聊别的吧。", chat_history, None
        if fb in ['取消', '放弃', '取消保存', 'cancel']:
            return "🗑️ 已丢弃。继续聊天吧。", chat_history, None
        if fb in ['暂存', '先不存', '等等再说']:
            return "📌 好的，这条记忆先放这儿了。我们继续聊？", chat_history, pending_draft
        if any(kw in fb for kw in ['改', '修改', '不对', '不是', '应该是']):
            return self._modify_draft(feedback, chat_history, pending_draft)
        elif len(fb) > 10:
            return self._merge_and_regenerate(feedback, chat_history, pending_draft)
        return "👋 当前有一条待确认的记忆，你可以直接说「确认」「取消」或补充细节。", chat_history, pending_draft

    def _modify_draft(self, user_feedback, chat_history, pending_draft):
        if not pending_draft: return "当前没有待确认的草稿。", chat_history, None
        analysis = pending_draft['analysis']
        prompt = f"根据修改意见调整草稿：\n草稿：{analysis['draft']}\n意见：{user_feedback}\n输出 JSON：{{\"draft\": \"...\"}}"
        resp = self._call_llm([{"role":"user","content":prompt}])
        data = safe_parse_llm_json(resp)
        if data and "draft" in data:
            analysis['draft'] = data['draft']
            pending_draft['analysis'] = analysis
            return f"✏️ 已更新：\n\n{analysis['draft']}\n\n没问题就说「确认」。", chat_history, pending_draft
        return "✏️ 修改失败，你可以说简单点。", chat_history, pending_draft

    def _merge_and_regenerate(self, new_input, chat_history, pending_draft):
        chat_history.append({"role": "user", "content": new_input})
        return self._generate_memory_from_chat(chat_history)

    # ==================== Episode L2 Extraction ====================
    def _on_episode_closed(self, episode):
        """Episode 关闭时，在后台线程中提取结构化记忆"""
        msgs = episode.get("messages", [])
        if len(msgs) < 3:
            return
        logger.info(f"Episode closed: {episode.get('episode_id','?')} ({len(msgs)}msgs), extracting...")
        t = threading.Thread(target=self._run_episode_extraction, args=(msgs, episode.get("reason",""), episode.get("episode_id",""), episode.get("msg_db_ids",[])), daemon=True)
        t.start()

    def _maybe_trigger_episode_extraction(self):
        """如果缓冲区有足够消息，手动关闭当前 episode"""
        if self.episode_buffer.current and len(self.episode_buffer.current) >= 5:
            self.episode_buffer._close_episode("buffer_full")

    def _run_episode_extraction(self, messages, reason="", episode_id="", msg_db_ids=None):
        """后台执行 L2 Episode 提取并保存卡片"""
        try:
            result = self.episode_extractor.extract(messages, episode_id)
            if not result:
                return

            # 保存 event_summary 为 L2 摘要
            if result.get("event_summary"):
                self.mem.db.add_event(
                    text=result["event_summary"][:500],
                    draft=result["event_summary"][:500],
                    source_dim="episode_summary"
                )

            # 保存各类记忆卡片
            card_type_map = {
                "fact": "episode_fact",
                "pattern": "episode_pattern",
                "decision": "episode_decision",
                "open_question": "episode_open_question",
                "conflict": "episode_conflict",
                "rel_moment": "rel_moment",
            }

            for card in result.get("cards", []):
                ctype = card.get("type", "fact")
                source_dim = card_type_map.get(ctype, "episode_fact")
                self.mem.db.add_event(
                    text=card.get("summary", "")[:500],
                    draft=card.get("summary", "")[:500],
                    dimension_tags=card.get("dimension_tags", []),
                    emotion=card.get("emotion", "中性"),
                    source_dim=source_dim
                )

            # 保存传记事实
            for bf in result.get("bio_facts", []):
                if bf and len(bf) > 10:
                    self.mem.db.add_event(
                        text=bf[:500], draft=bf[:500],
                        source_dim="bio_fact"
                    )

            logger.info(f"Episode extraction done: {len(result.get('cards',[]))} cards, {len(result.get('bio_facts',[]))} bio")
        except Exception as e:
            logger.warning(f"Episode extraction failed: {e}")

    # ==================== Summarization ====================
    def check_and_summarize(self, conversation_id):
        if not conversation_id: return None
        try:
            config = self.mem.db.get_memory_summary_config()
            mode = config.get("mode", "unit")
            now = datetime.now()
            if mode == "unit":
                unit_min = int(config.get("unit_duration_minutes", 1440))
                unit_start_str = config.get("unit_start_at", "")
                if not unit_start_str:
                    self.mem.db.set_memory_summary_config({"unit_start_at": now.isoformat(), "conversation_id": conversation_id})
                    return None
                unit_start = datetime.fromisoformat(unit_start_str)
                elapsed = (now - unit_start).total_seconds() / 60
                if elapsed >= unit_min:
                    from agent.session_manager import SessionManager
                    session_mgr = SessionManager(self.mem.db)
                    msgs = self.mem.db.conn.execute(
                        "SELECT role, content FROM messages WHERE conversation_id=? AND timestamp>=? ORDER BY timestamp ASC",
                        (conversation_id, unit_start.isoformat())).fetchall()
                    if msgs:
                        result = self.summarize_segment(conversation_id, [dict(m) for m in msgs], "unit")
                        self.mem.db.set_memory_summary_config({"unit_start_at": now.isoformat(), "conversation_id": conversation_id})
                        return result
        except Exception as e:
            logger.warning(f"Check summarize error: {e}")
        return None

    def summarize_segment(self, conversation_id, segment_messages, mode="unit"):
        if not segment_messages: return {"saved_count": 0}
        dialogue = "\n".join([f"{m['role']}: {m['content'][:200]}" for m in segment_messages[-30:]])
        prompt = f"""总结这段对话（100-200字），并提取1-3个关键事实。
对话：{dialogue}
返回JSON：{{"summary": "叙事总结", "facts": ["事实1", "事实2"], "knowledge_cards": []}}"""
        try:
            resp = self._call_llm([{"role":"user","content":prompt}], temperature=0.3)
            data = safe_parse_llm_json(resp)
            if data and data.get("summary"):
                self.mem.db.add_event(text=data["summary"][:500], draft=data["summary"][:500],
                                      tags=[], entities=[], emotion="中性", metadata={"source_dim": "dialogue_summary"})
                for fact in data.get("facts", [])[:3]:
                    if fact.strip():
                        self.mem.db.add_event(text=fact[:300], draft=fact[:300], tags=[], entities=[], emotion="中性",
                                             metadata={"source_dim": "dialogue_fact"})
                return {"saved_count": 1 + len(data.get("facts", [])), "summary": data["summary"][:100]}
        except Exception as e:
            logger.warning(f"Summarize segment failed: {e}")
        return {"saved_count": 0}

    def summarize_today(self, conversation_messages=None):
        if conversation_messages is None:
            today = datetime.now().strftime("%Y-%m-%d")
            msgs = self.mem.db.conn.execute(
                "SELECT role, content FROM messages WHERE date(timestamp)=? ORDER BY timestamp ASC", (today,)
            ).fetchall()
            conversation_messages = [dict(m) for m in msgs]
        if not conversation_messages: return {"saved_count": 0, "message": "今天还没有对话"}
        return self.summarize_segment("manual", conversation_messages, "manual")

    def dream_loop(self):
        logger.info("Dream loop: skipped (simplified)")
        return None

    def check_outreach(self):
        try:
            traits = self.personality.get_manifest().get("traits", {})
            last_ts = self.mem.db.conn.execute(
                "SELECT timestamp FROM messages WHERE role='user' ORDER BY timestamp DESC LIMIT 1"
            ).fetchone()
            last_chat_time = last_ts["timestamp"] if last_ts else None
            return self.outreach.run(
                affinity=self.affinity,
                mood=self.mood,
                personality_traits=traits,
                last_chat_time=last_chat_time,
                profile=self.profile
            )
        except Exception as e:
            logger.warning(f"Outreach check failed: {e}")
            return None

    def generate_greeting(self):
        try:
            time_since = self.get_time_since_last()
            return self.greeter.generate(time_since)
        except Exception as e:
            logger.warning(f"Greeting failed: {e}")
            return {"greeting": "你好呀。", "highlights": [], "reminders": []}

    def get_reminders(self):
        try:
            return self.reminders.detect_upcoming_dates(self.mem.db)
        except Exception:
            return []

    # ==================== Conversation Health ====================
    def get_conversation_health(self, days=7):
        try:
            since = (datetime.now() - timedelta(days=days)).isoformat()
            rows = self.mem.db.conn.execute(
                "SELECT conversation_id, COUNT(*) as rounds FROM messages WHERE timestamp>=? AND role='user' GROUP BY conversation_id",
                (since,)).fetchall()
            if not rows: return {"score": 0, "total_sessions": 0, "verdict": "暂无数据"}
            rounds = [r["rounds"] for r in rows]
            avg_rounds = sum(rounds) / max(len(rounds), 1)
            active_days = self.mem.db.conn.execute(
                "SELECT COUNT(DISTINCT date(timestamp)) FROM messages WHERE timestamp>=?", (since,)).fetchone()
            active_days = active_days[0] if active_days else 0
            score = min(100, int(avg_rounds * 15 + active_days / max(days, 1) * 40))
            verdict = "很健康" if score >= 70 else ("还行" if score >= 40 else "偏低")
            return {"score": score, "total_sessions": len(rounds), "avg_rounds": round(avg_rounds, 1),
                    "active_days": active_days, "verdict": verdict}
        except Exception as e:
            return {"score": 0, "total_sessions": 0, "verdict": f"出错: {e}"}

    # ==================== Explore ====================
    def explore_answer(self, question):
        try:
            related = self.mem.vector.search(question, n_results=3)
        except Exception:
            related = []
        if not related: return "我好像还没有相关的记忆，你可以先告诉我一些生活片段。"
        context = "\n\n".join([r['text'] for r in related])
        system = f"你是我的人生记忆助手。相关记忆：\n{context}\n请用温暖、了解我的语气回答。"
        try:
            return self._call_llm([{"role":"system","content":system},{"role":"user","content":question}], temperature=0.3)
        except Exception as e:
            return f"抱歉，暂时无法回答：{e}"

    # ==================== Export / Import ====================
    def export_markdown(self):
        events = self.get_all_events()
        lines = ["# 我的人生记忆\n"]
        for ev in events:
            ts = ev["timestamp"][:10] if ev["timestamp"] else ""
            tags = ", ".join(ev["tags"])
            draft = ev["draft"] or ev["text"]
            lines.append(f"## {ts}  {tags}\n\n{draft}\n\n---\n")
        md = "\n".join(lines)
        path = os.path.join(self.user_dir, "export_memory.md")
        with open(path, "w", encoding="utf-8") as f: f.write(md)
        return path

    def export_json(self):
        events = self.get_all_events()
        path = os.path.join(self.user_dir, "export_memory.json")
        with open(path, "w", encoding="utf-8") as f: json.dump(events, f, ensure_ascii=False, indent=2)
        return path

    def import_json_file(self, file_obj):
        try:
            with open(file_obj.name, "r", encoding="utf-8") as f: data = json.load(f)
        except Exception as e: return f"导入失败：{e}"
        count = 0
        for item in data:
            if "text" in item:
                text = item["text"]; draft = item.get("draft", text)
                tags = item.get("tags", [])
                if isinstance(tags, str): tags = [t.strip() for t in tags.split(",") if t.strip()]
                event_id = self.mem.db.add_event(text=text, draft=draft, tags=tags,
                                                 entities=item.get("entities",[]), emotion=item.get("emotion",""), metadata={})
                try: self.mem.vector.add_event(event_id, draft, {"tags": ",".join(tags)})
                except Exception as e: logger.error(f"Vector add failed: {e}")
                count += 1
        return f"✅ 成功导入 {count} 条记忆。"

    # ==================== Emotion Timeline ====================
    def get_emotion_timeline(self, days=7):
        end = datetime.now(); start = end - timedelta(days=days)
        rows = self.mem.db.conn.execute(
            "SELECT timestamp, emotion, draft FROM events WHERE timestamp >= ? ORDER BY timestamp DESC",
            (start.isoformat(),)).fetchall()
        result = []
        for r in rows:
            date_str = r["timestamp"][:10]
            if not any(d["date"] == date_str for d in result):
                result.append({"date": date_str, "emotion": r["emotion"] or "neutral", "summary": (r["draft"] or "")[:50]})
        return result
