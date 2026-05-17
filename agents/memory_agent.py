import json
from datetime import datetime
from utils.llm_client import safe_parse_llm_json

class MemoryAgent:
    """记忆维度 Agent——搜索记忆、时间线总结、跨维度问答"""

    def __init__(self, db, llm_func, curator):
        self.db = db
        self.llm_func = llm_func
        self.curator = curator
        self.chat_history = []

    def _build_memory_context(self):
        total = self.db.get_event_count()
        by_dim = {}
        for dim in ["知识", "财富", "健康", "关系", "使命", "创造"]:
            cnt = len(self.db.get_events_by_dimension(dim, limit=1))
            by_dim[dim] = "有" if cnt > 0 else "无"

        emotion = self.db.get_emotion_stats(30)
        ctx = f"\n\n【记忆库概况】\n总计 {total} 条记忆\n"
        ctx += f"维度分布：{', '.join([f'{d}({by_dim[d]})' for d in by_dim])}\n"
        if emotion:
            ctx += f"最近30天情绪：{json.dumps(emotion, ensure_ascii=False)[:200]}\n"

        # Recent memories
        recent = self.db.get_events(limit=5)
        if recent:
            ctx += "\n最近记忆：\n"
            for r in recent:
                dims = r.get("dimension_tags", "[]")
                try: dims = json.loads(dims) if isinstance(dims, str) else dims
                except: dims = []
                ctx += f"  - [{','.join(dims[:2])}] {(r.get('draft') or r.get('text',''))[:100]}\n"

        return ctx

    def chat(self, user_message):
        self.chat_history.append({"role": "user", "content": user_message})

        cmd_result = None
        msg_lower = user_message.lower().strip()

        # Search memories for keywords
        search_terms = []
        if any(kw in msg_lower for kw in ['关于','学了','做过','去了','聊了','记得','以前','之前','回忆','想想']):
            # Try to search relevant memories
            try:
                all_events = self.db.get_events(limit=100)
                relevant = []
                for ev in all_events:
                    draft = (ev.get("draft") or ev.get("text") or "").lower()
                    text = (ev.get("text") or "").lower()
                    if any(term in draft or term in text for term in user_message.lower().split()[:6]):
                        relevant.append(ev)
                if len(relevant) > 0:
                    memories_text = "\n".join([
                        f"- [{','.join(r.get('dimension_tags','[]') if isinstance(r.get('dimension_tags'), list) else [])}] {(r.get('draft') or r.get('text',''))[:200]}"
                        for r in relevant[:15]
                    ])
                    cmd_result = {"type": "search", "count": len(relevant), "memories": memories_text[:3000]}
            except Exception as e:
                cmd_result = {"type": "search", "error": str(e)}

        # Time period summary
        if any(kw in msg_lower for kw in ['总结','汇总','这个月','这周','最近','上个月','上周']):
            try:
                events = self.db.get_events(limit=50)
                dim_counts = {}
                emotions = {}
                for ev in events:
                    dims = ev.get("dimension_tags", "[]")
                    try: dims = json.loads(dims) if isinstance(dims, str) else dims
                    except: dims = []
                    for d in dims: dim_counts[d] = dim_counts.get(d, 0) + 1
                    emo = ev.get("emotion", "") or "中性"
                    emotions[emo] = emotions.get(emo, 0) + 1

                summary = f"最近记忆概况（{len(events)}条）：\n"
                if dim_counts:
                    summary += "维度分布：" + ", ".join([f"{d}({c})" for d, c in sorted(dim_counts.items(), key=lambda x: -x[1])[:6]]) + "\n"
                if emotions:
                    top_emo = max(emotions, key=emotions.get)
                    summary += f"主要情绪：{top_emo}（{emotions[top_emo]}次）\n"
                cmd_result = {"type": "summary", "summary": summary[:1000]}
            except Exception as e:
                cmd_result = {"type": "summary", "error": str(e)}

        ctx = self._build_memory_context()

        hist_text = "\n".join([
            f"用户: {m['content']}" if m['role'] == 'user' else f"助手: {m['content']}"
            for m in self.chat_history[-6:]
        ])

        system = f"""你是用户的记忆管家。你帮用户搜索、回顾、总结过去的记忆。

你能做的事：
- 搜索记忆：「我学过 Python 的什么？」→ 搜索相关记忆并总结
- 时间回顾：「上个月我做了什么？」→ 汇总那段时间的记忆
- 维度回顾：「关于健康，我记录了什么？」→ 筛选健康维度的记忆
- 跨维度串联：「帮我找找关于 AI 的所有记忆」→ 不限维度的全文搜索

核心原则：
- 回答基于实际记忆内容，不要编造
- 用自然语言总结，给出具体的日期和细节
- 回复2-4句话，记忆较多时给出要点

当前时间：{datetime.now().strftime('%Y年%m月%d日 %H:%M')}
{ctx}

最近对话：
{hist_text}"""

        messages = [
            {"role": "system", "content": system},
            {"role": "user", "content": user_message}
        ]
        try:
            reply = self.llm_func(messages, temperature=0.5)
        except Exception as e:
            reply = f"抱歉：{e}"
        if not reply or not reply.strip():
            reply = "我在听。你想搜索哪方面的记忆？"

        self.chat_history.append({"role": "assistant", "content": reply})

        try:
            config = self.db.get_memory_summary_config()
            config["memory_agent_last_at"] = datetime.now().isoformat()
            self.db.set_memory_summary_config(config)
        except:
            pass

        return reply, [], cmd_result

    def detect_milestones(self):
        """AI 自动扫描记忆，发现潜在里程碑事件"""
        events = self.db.get_events(limit=200)
        if not events:
            return {"detected": [], "message": "暂无足够记忆来发现里程碑"}

        existing = self.db.get_milestones(limit=200)
        existing_titles = {m['title'] for m in existing}

        events_text = "\n".join([
            f"[{e.get('id')}] {e.get('timestamp','')[:10]} | dims={e.get('dimension_tags','[]')} | emo={e.get('emotion','')} | {e.get('draft') or e.get('text','')}"
            for e in events[:150]
        ])

        system = f"""你是人生里程碑发现助手。从用户的记忆流中识别重大事件。

里程碑类型：
1. **第一次/首次**：第一次跑步、第一次项目、第一次旅行等
2. **数字里程碑**：第100天、第50次、10000元等有纪念意义的数字
3. **成就解锁**：学会了什么、完成了什么、通过了什么
4. **情感高峰**：特别开心、特别感动、特别难忘的时刻
5. **关系节点**：认识重要的人、重逢、深度交流
6. **转折点**：换工作、搬家、方向调整等改变轨迹的事件

规则：
- 每个里程碑提取：title(简短有力)、description(一句话)、date(YYYY-MM-DD)、emoji、dimension_tags、linked_event_ids、significance(1-5)
- 只返回真正重要的时刻，宁缺毋滥
- 忽略日常琐事（吃饭、普通记录等）
- 如果没发现值得标记的里程碑，返回空数组

当前时间：{datetime.now().strftime('%Y-%m-%d')}
已有里程碑（去重）：{', '.join(existing_titles) if existing_titles else '无'}

返回 JSON：
{{"milestones": [{{"title":"...","description":"...","date":"...","emoji":"...","dimension_tags":["..."],"linked_event_ids":[1,2],"significance":3}}]}}"""

        try:
            reply = self.llm_func([
                {"role": "system", "content": system},
                {"role": "user", "content": f"从以下记忆中识别里程碑：\n\n{events_text[:8000]}"}
            ], temperature=0.3)
            result = safe_parse_llm_json(reply)
            milestones = result.get("milestones", []) if isinstance(result, dict) else []
            if isinstance(milestones, list):
                saved = []
                for m in milestones:
                    title = (m.get("title") or "").strip()
                    if not title or title in existing_titles:
                        continue
                    mid = self.db.add_milestone(
                        title=title,
                        milestone_date=m.get("date", datetime.now().strftime('%Y-%m-%d')),
                        description=m.get("description", ""),
                        emoji=m.get("emoji", "📌"),
                        cover_color="#7c3aed",
                        dimension_tags=m.get("dimension_tags", []),
                        linked_events=m.get("linked_event_ids", []),
                        is_ai_generated=1,
                        significance=m.get("significance", 3)
                    )
                    saved.append({"id": mid, "title": title, "date": m.get("date", "")})
                return {"detected": saved, "count": len(saved)}
            return {"detected": [], "message": "AI 未发现新里程碑"}
        except Exception as e:
            return {"detected": [], "error": str(e)}

    def generate_chapter_narrative(self, chapter_id):
        """AI 为篇章生成叙事文本"""
        chapter = self.db.get_chapter(chapter_id)
        if not chapter:
            return {"error": "篇章不存在"}

        milestones = chapter.get("milestones", [])
        ms_text = "\n".join([
            f"- {m.get('milestone_date','')} | {m.get('emoji','')} {m['title']} | {m.get('description','')}"
            for m in milestones
        ]) if milestones else "(暂无里程碑)"

        # 篇章时间段内的记忆
        start_date = chapter.get("start_date", "")
        end_date = chapter.get("end_date", "") or datetime.now().strftime('%Y-%m-%d')

        system = f"""你是人生叙事作家。为用户的一个"人生篇章"写一段优美、温暖的叙事总结。

篇章标题：{chapter.get('title')}
时间范围：{start_date} ~ {end_date}
篇章描述：{chapter.get('description','')}
里程碑事件：
{ms_text}

要求：
- 200-400字
- 第一人称（"我"）
- 温暖、真实、有文学感但不矫情
- 串联里程碑事件，提炼这段时间的成长/变化/收获
- 给出章节关键词 3-5 个

返回 JSON：
{{"narrative": "...", "keywords": ["..."]}}"""

        try:
            reply = self.llm_func([
                {"role": "system", "content": system},
                {"role": "user", "content": f"请为这个人生篇章写一段叙事。"}
            ], temperature=0.7)
            result = safe_parse_llm_json(reply)
            narrative = result.get("narrative", "") if isinstance(result, dict) else ""
            keywords = result.get("keywords", []) if isinstance(result, dict) else []

            if narrative:
                self.db.update_chapter(chapter_id, narrative_text=narrative, keywords=keywords)
                return {"narrative": narrative, "keywords": keywords}
            return {"error": "生成失败"}
        except Exception as e:
            return {"error": str(e)}

    def detect_chapters(self):
        """AI 检测人生阶段转折，建议篇章划分"""
        events = self.db.get_events(limit=500)
        if len(events) < 5:
            return {"chapters": [], "message": "记忆太少，不足以划分篇章"}

        existing_chapters = self.db.get_chapters()

        events_text = "\n".join([
            f"[{e.get('id')}] {e.get('timestamp','')[:10]} | dims={e.get('dimension_tags','[]')} | emo={e.get('emotion','')} | {(e.get('draft') or e.get('text',''))[:150]}"
            for e in sorted(events, key=lambda x: x.get('timestamp',''))
        ])

        existing_info = "\n".join([
            f"已有篇章：{c['title']} ({c.get('start_date','')} ~ {c.get('end_date','') or '至今'})"
            for c in existing_chapters
        ]) if existing_chapters else "（尚无篇章）"

        system = f"""你是人生篇章规划师。根据用户的记忆流，将人生划分为有意义的"篇章"。

篇章划分依据：
- 生活阶段变化（学生→工作、单身→恋爱、换城市等）
- 重要转折（开始某个项目、重要决定）
- 年度自然分段
- 维度重心转移（如从"财富积累期"转向"知识爆发期"）
- 情绪/状态明显变化

规则：
- 每章有：title(诗意但接地气)、start_date、end_date(可为空)、description(一句话)、cover_emoji
- 每章应覆盖一段相对连贯的时期
- 章节之间可以有重叠但最好不要
- 当前进行中的章节 end_date 为 null
- 如果没有明确的阶段划分，按年/半年划分也行

{existing_info}

当前时间：{datetime.now().strftime('%Y-%m-%d')}
最早记忆：{events[-1].get('timestamp','')[:10] if events else '未知'}
最新记忆：{events[0].get('timestamp','')[:10] if events else '未知'}

返回 JSON：
{{"chapters": [{{"title":"...","start_date":"YYYY-MM-DD","end_date":"YYYY-MM-DD或null","description":"...","cover_emoji":"...","is_current":true/false}}]}}"""

        try:
            reply = self.llm_func([
                {"role": "system", "content": system},
                {"role": "user", "content": f"根据以下记忆流划分人生篇章：\n\n{events_text[:10000]}"}
            ], temperature=0.5)
            result = safe_parse_llm_json(reply)
            chapters = result.get("chapters", []) if isinstance(result, dict) else []
            if isinstance(chapters, list) and chapters:
                saved = []
                for i, ch in enumerate(chapters):
                    title = (ch.get("title") or "").strip()
                    if not title: continue
                    cid = self.db.add_chapter(
                        title=title,
                        start_date=ch.get("start_date", ""),
                        end_date=ch.get("end_date") if ch.get("end_date") else None,
                        description=ch.get("description", ""),
                        cover_emoji=ch.get("cover_emoji", "📖"),
                        sort_order=i,
                        is_current=1 if ch.get("is_current") else 0,
                        ai_generated=1
                    )
                    saved.append({"id": cid, "title": title, "start_date": ch.get("start_date", "")})
                return {"chapters": saved, "count": len(saved)}
            return {"chapters": [], "message": "AI 未检测到明确的篇章边界"}
        except Exception as e:
            return {"chapters": [], "error": str(e)}


