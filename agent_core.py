import os
import json
import threading
import logging
from datetime import datetime, timedelta
from agent.memory_manager import MemoryManager
from agent.proactive_brain import ProactiveBrain
from utils.llm_client import get_llm_response, safe_parse_llm_json, truncate_text_by_tokens

logger = logging.getLogger(__name__)

class LifeAgentV2:
    def __init__(self, user_id: int, llm_config: dict, base_data_dir: str = "data/users"):
        """
        user_id: 用户ID
        llm_config: 包含 provider, api_key, api_base 的字典
        base_data_dir: 用户数据根目录
        """
        self.user_id = user_id
        self.llm_config = llm_config
        self.user_dir = os.path.join(base_data_dir, str(user_id))
        os.makedirs(self.user_dir, exist_ok=True)

        # 注入 LLM 调用函数到 MemoryManager
        self.mem = MemoryManager(
            user_id=user_id,
            db_path=os.path.join(self.user_dir, "memory.db"),
            chroma_dir=os.path.join(self.user_dir, "chroma_life"),
            graph_path=os.path.join(self.user_dir, "graph.json"),
            llm_func=self._call_llm
        )
        self.brain = ProactiveBrain(self.mem.db)
        self._entity_lock = threading.Lock()
        self.entity_cache = self._load_entity_network()
        self.milestone_cache = self._load_milestones()

    # ---------- LLM 调用封装 ----------
    def _call_llm(self, messages, temperature=0.5):
        """使用用户自己的 LLM 配置调用大模型，若没有配置则抛出异常"""
        if not self.llm_config.get("api_key"):
            raise Exception("请先在「设置」页配置您的 API Key")
        return get_llm_response(messages, self.llm_config, temperature)

    # ---------- 实体网络持久化 ----------
    def _entity_network_path(self):
        return os.path.join(self.user_dir, "entity_network.json")

    def _milestones_path(self):
        return os.path.join(self.user_dir, "life_milestones.json")

    def _load_entity_network(self):
        try:
            with open(self._entity_network_path(), "r", encoding="utf-8") as f:
                data = json.load(f)
                if not isinstance(data, dict) or "categories" not in data:
                    data = {"categories": {}, "last_update": None}
                return data
        except FileNotFoundError:
            logger.info(f"entity_network.json not found for user {self.user_id}, starting fresh")
            return {"categories": {}, "last_update": None}
        except Exception as e:
            logger.error(f"Failed to load entity network: {e}")
            return {"categories": {}, "last_update": None}

    def _save_entity_network(self, data):
        with self._entity_lock:
            data["last_update"] = datetime.now().isoformat()
            with open(self._entity_network_path(), "w", encoding="utf-8") as f:
                json.dump(data, f, ensure_ascii=False, indent=2)

    def update_entity_network(self, network_dict):
        self._save_entity_network(network_dict)
        self.entity_cache = network_dict

    def generate_entity_network(self):
        events = self.get_all_events()
        if not events:
            return {"status": "no_events", "message": "还没有记忆，请先在“记录”页保存一些记忆"}

        memory_texts = []
        for ev in events:
            draft = ev.get("draft") or ev.get("text", "")
            if len(draft) >= 10:
                memory_texts.append(f"[{ev['timestamp'][:10]}] {draft[:300]}")
        if not memory_texts:
            return {"status": "no_events", "message": "还没有足够长的记忆，无法生成实体网络"}

        combined = "\n\n".join(memory_texts)
        combined = truncate_text_by_tokens(combined, 10000)

        existing = json.dumps(self.entity_cache.get("categories", {}), ensure_ascii=False, indent=2)
        prompt = f"""你是我的私人知识管家。请基于记忆片段，帮我更新实体网络（保留已经手动修改的条目）。

**现有实体网络 (JSON)**：
{existing}

**最新记忆**：
{combined}

请返回严格 JSON，格式：{{"categories": {{"人物": [{{"name": "姓名", "relation": "与我的关系", "tags": ["标签"]}}], "地点": [...], "活动/兴趣": [...], "组织/团体": [...], "重要物品/其他": [...]}}}}
- 只纳入直接相关实体。
- 如果某个类别没有任何实体，可以省略该键。
- 每个实体至少包含 name、relation，可选 tags。
"""
        messages = [
            {"role": "system", "content": "你是一个精确的 JSON 生成器，只输出要求的 JSON，不添加任何解释。"},
            {"role": "user", "content": prompt}
        ]
        try:
            resp = self._call_llm(messages, temperature=0.4)
            data = safe_parse_llm_json(resp)
            if "categories" not in data:
                data["categories"] = {}
            self._save_entity_network(data)
            self.entity_cache = data
            return {"categories": data["categories"], "status": "ok"}
        except Exception as e:
            logger.error(f"生成实体网络失败: {e}")
            return {"status": "error", "message": f"生成失败：{str(e)[:100]}"}

    def get_entity_network_markdown(self):
        net = self.entity_cache
        cats = net.get("categories", {})
        if not cats:
            return "📭 还没有实体网络。"
        md = ""
        for cat, items in cats.items():
            md += f"## {cat}\n\n"
            for item in items:
                name = item.get("name", "?")
                relation = item.get("relation", "")
                tags = ", ".join(item.get("tags", []))
                tags_str = f" ({tags})" if tags else ""
                md += f"- **{name}**{tags_str}: {relation}\n"
            md += "\n"
        return md

    def parse_entity_markdown_to_network(self, md_text):
        import re
        categories = {}
        current_cat = None
        for line in md_text.split("\n"):
            line = line.strip()
            if line.startswith("## "):
                current_cat = line[3:].strip()
                categories[current_cat] = []
            elif line.startswith("- **") and current_cat:
                match = re.match(r'- \*\*(.+?)\*\*(.*?): (.*)', line)
                if match:
                    name = match.group(1).strip()
                    tags_raw = match.group(2).strip()
                    relation = match.group(3).strip()
                    tags = []
                    if tags_raw.startswith("(") and ")" in tags_raw:
                        tags = [t.strip() for t in tags_raw[1:tags_raw.index(")")].split(",") if t.strip()]
                    categories[current_cat].append({"name": name, "relation": relation, "tags": tags})
        return {"categories": categories}

    # ---------- 里程碑 ----------
    def _load_milestones(self):
        try:
            with open(self._milestones_path(), "r", encoding="utf-8") as f:
                data = json.load(f)
                if "milestones" not in data:
                    data = {"milestones": [], "last_update": None}
                return data
        except FileNotFoundError:
            logger.info(f"life_milestones.json not found for user {self.user_id}")
            return {"milestones": [], "last_update": None}
        except Exception as e:
            logger.error(f"Failed to load milestones: {e}")
            return {"milestones": [], "last_update": None}

    def _save_milestones(self, data):
        data["last_update"] = datetime.now().isoformat()
        with open(self._milestones_path(), "w", encoding="utf-8") as f:
            json.dump(data, f, ensure_ascii=False, indent=2)

    def update_milestones(self, milestones_dict):
        self._save_milestones(milestones_dict)
        self.milestone_cache = milestones_dict

    def generate_life_milestones(self):
        events = self.get_all_events()
        lines = []
        for ev in events:
            date = ev['timestamp'][:10]
            draft = ev.get('draft') or ev.get('text', '')
            if len(draft) >= 10:
                lines.append(f"{date}: {draft[:200]}")
        if not lines:
            return {"status": "no_events", "message": "还没有记忆，无法生成人生里程碑"}

        combined = "\n".join(lines)
        combined = truncate_text_by_tokens(combined, 10000)

        existing = json.dumps(self.milestone_cache.get("milestones", []), ensure_ascii=False)
        prompt = f"""根据记忆更新我的人生里程碑时间线（保留已手动修改的条目）。

现有里程碑：{existing}

新记忆：{combined}

返回严格 JSON：{{"milestones": [{{"date": "YYYY-MM-DD", "description": "简要描述"}}]}}
只描述重要转折点，保持简洁，不超过20条。
"""
        messages = [
            {"role": "system", "content": "你是人生历史学家，输出有效 JSON。"},
            {"role": "user", "content": prompt}
        ]
        try:
            resp = self._call_llm(messages, temperature=0.5)
            data = safe_parse_llm_json(resp)
            if "milestones" not in data:
                data["milestones"] = []
            self._save_milestones(data)
            self.milestone_cache = data
            return {"milestones": data["milestones"], "status": "ok"}
        except Exception as e:
            logger.error(f"生成里程碑失败: {e}")
            return {"status": "error", "message": f"生成失败：{str(e)[:100]}"}

    def get_milestones_markdown(self):
        milestones = self.milestone_cache.get("milestones", [])
        if not milestones:
            return "📭 还没有人生里程碑。"
        return "\n".join([f"- **{m['date']}**: {m['description']}" for m in milestones])

    def parse_milestones_markdown(self, md_text):
        import re
        milestones = []
        for line in md_text.split("\n"):
            match = re.match(r'- \*\*(.+?)\*\*: (.*)', line.strip())
            if match:
                milestones.append({"date": match.group(1).strip(), "description": match.group(2).strip()})
        return {"milestones": milestones}

    # ---------- 记忆管理接口 ----------
    def get_all_events(self):
        events = self.mem.db.get_all(limit=200)
        return [
            {
                "id": ev["id"],
                "timestamp": ev["timestamp"],
                "text": ev["text"],
                "draft": ev.get("draft", ""),
                "tags": json.loads(ev["tags"]) if ev["tags"] else [],
                "emotion": ev.get("emotion", "")
            }
            for ev in events
        ]

    def get_event_detail(self, event_id):
        row = self.mem.db.get_event_by_id(event_id)
        if row:
            row["tags"] = json.loads(row["tags"]) if row["tags"] else []
            return row
        return None

    def update_event(self, event_id, new_text=None, new_tags=None, new_draft=None):
        ev = self.get_event_detail(event_id)
        if not ev:
            return False
        if new_text is not None:
            self.mem.db.conn.execute("UPDATE events SET text = ? WHERE id = ?", (new_text, event_id))
        if new_draft is not None:
            self.mem.db.conn.execute("UPDATE events SET draft = ? WHERE id = ?", (new_draft, event_id))
        if new_tags is not None:
            self.mem.db.conn.execute("UPDATE events SET tags = ? WHERE id = ?", (json.dumps(new_tags), event_id))
        self.mem.db.conn.commit()
        final_draft = new_draft if new_draft is not None else ev['draft']
        try:
            self.mem.vector.update_event(event_id, final_draft, {"tags": ",".join(new_tags if new_tags else ev['tags'])})
        except Exception as e:
            logger.error(f"向量更新失败: {e}")
        logger.warning("记忆已修改，知识图谱未自动同步，请在实体网络页面手动刷新")
        return True

    def delete_event(self, event_id):
        self.mem.delete_event(event_id)
        return True

    # ---------- 核心对话与记录 ----------
    def process_message(self, user_input, chat_history=None, pending_draft=None):
        if chat_history is None:
            chat_history = []
        logger.info(f"收到: {user_input[:80]} | 待确认草稿: {bool(pending_draft)}")
        if pending_draft:
            return self._handle_with_draft(user_input, chat_history, pending_draft)
        chat_history.append({"role": "user", "content": user_input})
        if len(chat_history) > 20:
            chat_history = chat_history[-20:]
        if self._is_record_command(user_input):
            return self._generate_memory_from_chat(chat_history)
        reply, chat_history = self._handle_chat(user_input, chat_history)
        return reply, chat_history, None

    def _is_record_command(self, text):
        keywords = [
            '记一下', '记录下来', '帮我记', '记录', '备忘', '写下来',
            '整理成记忆', '存档', '存为记忆', '帮我保存', '整理成笔记',
            '记录一下', '记下来', '总结成记忆', '保存为记忆', '帮我整理'
        ]
        text_lower = text.strip().lower()
        for kw in keywords:
            if kw in text_lower:
                return True
        if len(text) <= 10 and ('记' in text or '备忘' in text):
            return True
        return False

    def _generate_memory_from_chat(self, chat_history):
        dialogue = []
        for m in chat_history[-12:]:
            if m['role'] == 'user':
                dialogue.append(f"用户说：{m['content']}")
            else:
                short_reply = m['content'][:120] if len(m['content']) > 120 else m['content']
                dialogue.append(f"助理回复：{short_reply}")
        history_text = "\n".join(dialogue)
        history_text = truncate_text_by_tokens(history_text, 4000)

        prompt = f"""你是记忆整理助手。以下是我和助理的完整对话。我需要你从中提取出**我明确说过的、希望记录的具体事件**，整理成一条第一人称的记忆草稿。

⚠️ 铁规：
1. 只能使用对话中我（用户）已经明确说出的事实、人名、地名、数字、动作、情感，严禁猜测或编造。
2. 如果我在对话中提到了一个具体事件，你必须把事件核心要素原样写入，不得模糊化。
3. 不要新增任何我不曾提到的信息。
4. 用优美自然的第一人称重写，保持信息无损。
5. 不要在草稿中加入“助理让我记录”之类的元描述。
6. 输出纯 JSON，不使用表情、动作描写或颜文字。

输出 JSON：
{{"draft": "...", "entities": [{{"type": "...", "name": "...", "relation": "..."}}], "emotion": "从以下情绪中选择最贴切的一种：喜悦、平静、疲惫、感伤、生气。如果无法确定，填'中性'。请根据用户的叙述语气和事件性质判断，不要简单用正负面概括。", "emotion_reason": "简要说明为什么判定为该情绪", "tags": [...], "questions": [...], "summary": "..."}}

对话内容：
{history_text}"""

        messages = [
            {"role": "system", "content": "你是极度负责的记忆整理助手，必须基于对话中用户已明确说出的信息整理，不添加任何未提及的细节。"},
            {"role": "user", "content": prompt}
        ]
        resp = self._call_llm(messages)
        analysis = safe_parse_llm_json(resp)
        if not analysis or "draft" not in analysis:
            recent_user_msgs = [m['content'] for m in chat_history[-6:] if m['role'] == 'user']
            analysis = {
                "draft": "\n".join(recent_user_msgs),
                "entities": [],
                "emotion": "中性",
                "emotion_reason": "",
                "tags": [],
                "questions": [],
                "summary": "\n".join(recent_user_msgs)[:50]
            }
            logger.warning("LLM 返回无效，使用原始文本作为草稿")
        analysis.setdefault("entities", [])
        analysis.setdefault("emotion", "中性")
        analysis.setdefault("tags", [])
        analysis.setdefault("questions", [])
        analysis.setdefault("summary", "")

        raw_text = "\n".join([m['content'] for m in chat_history if m['role'] == 'user'][-10:])
        pending_draft = {
            "raw_text": raw_text,
            "analysis": analysis
        }
        reply = f"📝 我整理了一条记忆：\n\n{analysis['draft']}\n"
        if analysis.get('summary'):
            reply += f"📌 一句话：{analysis['summary']}\n"
        if analysis.get('emotion'):
            reply += f"😊 情感：{analysis['emotion']}"
            if analysis.get('emotion_reason'):
                reply += f"（{analysis['emotion_reason']}）"
            reply += "\n"
        reply += "\n💬 直接回复「确认」「取消」或继续补充细节。"
        return reply, chat_history, pending_draft

    def _handle_chat(self, user_text, chat_history):
        try:
            related = self.mem.vector.search(user_text, n_results=3)
        except Exception as e:
            logger.warning(f"向量搜索失败: {e}")
            related = []
        context = ""
        if related:
            context = "（仅供背景理解，非必要勿提）\n" + "\n".join([r['text'] for r in related])
        history_text = "\n".join(
            [f"用户: {m['content']}" if m['role'] == 'user' else f"助手: {m['content']}" for m in chat_history[-6:]]
        )
        system_prompt = f"""你是我的私人记忆管家，正温柔地和我聊天。请严格遵守：
1. 聚焦我当前说的内容，不要主动引入无关的旧回忆。
2. 如果我提到和过去相关的事，你可以自然联系，但不可生硬转移话题。
3. 回答简洁、温暖，不带任何动作描写或颜文字。
4. 不要重复我刚刚说过的话，直接给出有意义的回应。

仅作背景参考（不必主动提起）：
{context}

最近对话：
{history_text}"""
        messages = [
            {"role": "system", "content": system_prompt},
            {"role": "user", "content": user_text}
        ]
        try:
            reply = self._call_llm(messages, temperature=0.5)
        except Exception as e:
            reply = f"抱歉，我暂时无法回应：{e}"
            logger.error(f"聊天 LLM 失败: {e}")
        chat_history.append({"role": "assistant", "content": reply})
        return reply, chat_history

    def _handle_with_draft(self, feedback, chat_history, pending_draft):
        fb = feedback.strip().lower()
        logger.info(f"待确认模式，输入: {fb}")
        if fb in ['暂存', '先不存', '等等再说', '稍后处理', 'stash', 'hold']:
            return "📌 好的，这条记忆先放这儿了。我们继续聊？", chat_history, pending_draft
        if fb in ['清空草稿', '放弃草稿']:
            return "🗑️ 草稿已清空。", chat_history, None
        if fb in ['确认', '确认保存', 'ok', '好', 'yes', '没问题', 'confirm']:
            if not pending_draft:
                return "当前没有待确认的记忆。", chat_history, None
            analysis = pending_draft['analysis']
            raw_text = pending_draft['raw_text']
            self.mem.save_new_memory_with_text(
                raw_text=raw_text,
                draft=analysis['draft'],
                tags=analysis['tags'],
                entities=analysis.get('entities', []),
                emotion=analysis.get('emotion', '')
            )
            return "✅ 已保存！继续聊聊别的吧。", chat_history, None
        if fb in ['取消', '放弃', '取消保存', 'cancel']:
            return "🗑️ 已丢弃。继续聊天吧。", chat_history, None
        modify_keywords = ['改', '修改', '不对', '不是', '应该是', '换', '调整', '更正', '纠正', 'modify']
        if any(kw in fb for kw in modify_keywords):
            return self._modify_draft(feedback, chat_history, pending_draft)
        elif len(fb) > 10:
            return self._merge_and_regenerate(feedback, chat_history, pending_draft)
        else:
            return "👋 当前有一条待确认的记忆，你可以直接说「确认」「取消」或补充细节。", chat_history, pending_draft

    def _modify_draft(self, user_feedback, chat_history, pending_draft):
        if not pending_draft:
            return "当前没有待确认的草稿。", chat_history, None
        analysis = pending_draft['analysis']
        prompt = f"""根据修改意见调整草稿，只反映新信息。
草稿：
{analysis['draft']}

意见：{user_feedback}

输出 JSON：{{"draft": "修改后的草稿", "questions": [...]}}"""
        messages = [
            {"role": "system", "content": "你是助手，按意见修改草稿。"},
            {"role": "user", "content": prompt}
        ]
        resp = self._call_llm(messages)
        data = safe_parse_llm_json(resp)
        if not data or "draft" not in data:
            return "✏️ 修改失败，你可以说简单点，比如「把豆豆改成小王」", chat_history, pending_draft
        analysis['draft'] = data.get('draft', analysis['draft'])
        analysis['questions'] = data.get('questions', [])
        pending_draft['analysis'] = analysis
        reply = f"✏️ 已更新：\n\n{analysis['draft']}\n\n"
        if analysis['questions']:
            reply += "❓ 仍需要确认：\n" + "\n".join(f"· {q}" for q in analysis['questions'])
            reply += "\n没问题就说「确认」。"
        else:
            reply += "如果没问题，回复「确认」保存。"
        return reply, chat_history, pending_draft

    def _merge_and_regenerate(self, new_input, chat_history, pending_draft):
        chat_history.append({"role": "user", "content": new_input})
        return self._generate_memory_from_chat(chat_history)

    # ---------- 探索回答 ----------
    def explore_answer(self, question):
        try:
            related = self.mem.vector.search(question, n_results=3)
        except Exception as e:
            logger.warning(f"探索搜索失败: {e}")
            related = []
        if not related:
            return "我好像还没有相关的记忆，你可以先告诉我一些生活片段，以后就能问了。"
        context = "\n\n".join([r['text'] for r in related])
        system = f"""你是我的人生记忆助手。下面是与问题相关的记忆片段：
{context}

请用温暖、了解我的语气回答，如果信息不足请告知。"""
        messages = [
            {"role": "system", "content": system},
            {"role": "user", "content": question}
        ]
        try:
            answer = self._call_llm(messages, temperature=0.3)
        except Exception as e:
            answer = f"抱歉，暂时无法回答：{e}"
        return answer

    # ---------- 导出 / 导入 ----------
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
        with open(path, "w", encoding="utf-8") as f:
            f.write(md)
        return path

    def export_json(self):
        events = self.get_all_events()
        path = os.path.join(self.user_dir, "export_memory.json")
        with open(path, "w", encoding="utf-8") as f:
            json.dump(events, f, ensure_ascii=False, indent=2)
        return path

    def import_json_file(self, file_obj):
        try:
            with open(file_obj.name, "r", encoding="utf-8") as f:
                data = json.load(f)
        except Exception as e:
            logger.error(f"导入文件失败: {e}")
            return f"导入失败：{e}"

        count = 0
        for item in data:
            if "text" in item:
                text = item["text"]
                draft = item.get("draft", text)
                tags = item.get("tags", [])
                if isinstance(tags, str):
                    tags = [t.strip() for t in tags.split(",") if t.strip()]
                entities = item.get("entities", [])
                emotion = item.get("emotion", "")
                event_id = self.mem.db.add_event(
                    text=text,
                    draft=draft,
                    tags=tags,
                    entities=entities,
                    emotion=emotion,
                    metadata={}
                )
                try:
                    self.mem.vector.add_event(event_id, draft, {"tags": ",".join(tags)})
                except Exception as e:
                    logger.error(f"导入时添加向量失败 (event {event_id}): {e}")
                try:
                    self.mem.graph.add_entities(event_id, entities)
                except Exception as e:
                    logger.error(f"导入时添加图谱实体失败 (event {event_id}): {e}")
                count += 1

        return (f"✅ 成功导入 {count} 条记忆，向量库和图谱已同步。\n\n"
                "⚠️ 实体网络和人生里程碑尚未更新，请前往「浏览」页或「探索」页点击「刷新」按钮更新。")

    # ---------- 情感日历 ----------
    def get_emotion_timeline(self, days=7):
        end_date = datetime.now()
        start_date = end_date - timedelta(days=days)
        rows = self.mem.db.conn.execute(
            "SELECT timestamp, emotion, draft FROM events WHERE timestamp >= ? ORDER BY timestamp DESC",
            (start_date.isoformat(),)
        ).fetchall()
        result = []
        for r in rows:
            date_str = r["timestamp"][:10]
            if not any(d["date"] == date_str for d in result):
                result.append({
                    "date": date_str,
                    "emotion": r["emotion"] or "neutral",
                    "summary": (r["draft"] or "")[:50]
                })
        return result