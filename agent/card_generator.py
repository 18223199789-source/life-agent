"""
留言卡片生成器 — 各 Agent 在页面上留下值得说的话。
"""
import json
import logging
from datetime import datetime, timedelta

logger = logging.getLogger(__name__)


class CardGenerator:
    """检查各维度数据，生成有价值的 Agent 留言卡片"""

    def __init__(self, db, greeter, reminders, llm_func):
        self.db = db
        self.greeter = greeter
        self.reminders = reminders
        self.llm_func = llm_func

    def generate_all(self) -> list:
        """生成所有 Agent 的留言卡片，按优先级排序"""
        cards = []

        # 优先：做功课卡片——Agent 在你不在时帮你研究过的事
        research_card = self._cards_from_research()
        if research_card:
            cards.append(research_card)

        cards.extend(self._cards_from_greeter())
        cards.extend(self._cards_from_knowledge())
        cards.extend(self._cards_from_health())
        cards.extend(self._cards_from_wealth())
        cards.extend(self._cards_from_relations())
        cards.extend(self._cards_from_mission())
        cards.extend(self._cards_from_system())
        cards.extend(self._cards_from_dormant_contexts())

        cards.sort(key=lambda c: c.get("priority", 2))
        return cards

    # ============================
    # 后台功课 — Agent 在你不在时帮你研究
    # ============================
    def _cards_from_research(self) -> dict or None:
        """挑一个待办任务，用 LLM 做深度研究，生成功课卡片"""
        try:
            tasks = self.db.get_pending_tasks(status="pending", limit=1)
            if not tasks:
                return None

            task = tasks[0]
            query = task["query"]
            ctx = task.get("context", "")

            # 收集相关知识库内容作为参考
            all_cards = self.db.conn.execute(
                "SELECT title, content, category FROM knowledge_cards LIMIT 30"
            ).fetchall()
            kc_context = ""
            if all_cards:
                relevant = [c for c in all_cards if any(
                    kw in (c["title"] + (c["content"] or ""))
                    for kw in query[:20].split()
                )]
                if relevant:
                    kc_context = "相关知识卡片：\n" + "\n".join(
                        [f"- [{c['category']}] {c['title']}: {(c['content'] or '')[:100]}" for c in relevant[:3]]
                    )

            prompt = f"""用户之前问过一个问题，现在你帮ta深入研究一下。

用户的问题：{query}

{kc_context}

请给出你的研究结果：
1. 直接回答问题核心（2-3句话）
2. 补充一个用户可能不知道的相关点（1-2句话）
3. 如果有不同观点或争议，提一下

语气：像朋友聊天时分享一个发现，不是写论文。控制在80字以内。
直接返回研究结果，不要前缀。"""

            try:
                result = self.llm_func([{"role": "user", "content": prompt}], temperature=0.6)
                if result and len(result) > 10:
                    # 标记任务完成
                    self.db.complete_pending_task(task["id"])
                    return {
                        "id": f"research_{task['id']}",
                        "agent": "小悟",
                        "agent_icon": "L",
                        "message": f"上次你问「{query[:40]}」——我帮你看了看。{result.strip()[:150]}",
                        "action_label": "聊聊",
                        "action_type": "chat",
                        "action_context": query[:50],
                        "priority": 1,
                    }
            except Exception as e:
                logger.warning(f"Research LLM failed: {e}")

        except Exception as e:
            logger.warning(f"Research card failed: {e}")
        return None

    # ============================
    # 小悟 — 问候 + 记忆回顾
    # ============================
    def _cards_from_greeter(self) -> list:
        cards = []
        try:
            greeting_data = self.greeter.generate()
            greeting = greeting_data.get("greeting", "")
            if greeting and len(greeting) > 5:
                cards.append({
                    "id": "greeting",
                    "agent": "小悟",
                    "agent_icon": "L",
                    "message": greeting,
                    "action_label": "聊聊",
                    "action_type": "chat",
                    "action_context": "",
                    "priority": 1,
                })

            for h in greeting_data.get("highlights", []):
                cards.append({
                    "id": f"highlight_{hash(h) % 10000}",
                    "agent": "小悟",
                    "agent_icon": "L",
                    "message": h,
                    "action_label": "看看",
                    "action_type": "memories",
                    "action_context": "",
                    "priority": 2,
                })
        except Exception as e:
            logger.warning(f"Greeter cards failed: {e}")
        return cards

    # ============================
    # 知识管家 — LLM 洞察
    # ============================
    def _cards_from_knowledge(self) -> list:
        cards = []
        try:
            total = self.db.conn.execute(
                "SELECT COUNT(*) FROM knowledge_cards"
            ).fetchone()[0]
            if total < 3:
                return cards

            # 取所有卡片标题和分类
            all_cards = self.db.conn.execute(
                "SELECT title, category, content FROM knowledge_cards ORDER BY created_at DESC LIMIT 30"
            ).fetchall()
            if not all_cards:
                return cards

            # 用 LLM 生成有洞察的观察
            titles_text = "\n".join([f"- [{c['category']}] {c['title']}" for c in all_cards])
            prompt = f"""你有用户的知识库。看看这些卡片，找出一件值得说的事。

规则：
- 不说「你有X张卡片」「X张没关联」这种数据报告
- 说一个模式、一个关联、或者一个有趣的观察
- 比如「你最近同时在学 Rust 和 Python，好像在用 Python 快速验证想法，用 Rust 打磨性能」
- 比如「你的知识卡片里，编程占了大半，但最近开始出现金融和AI的内容了」
- 1-2 句话，不超过 60 字
- 如果卡片太少看不出什么，就说「看起来刚开始积累，慢慢来」

卡片列表：
{titles_text[:1500]}

直接返回洞察文本，不要任何前缀或引号。"""

            try:
                insight = self.llm_func([{"role":"user","content":prompt}], temperature=0.7)
                if insight and len(insight) > 5:
                    cards.append({
                        "id": "kc_insight",
                        "agent": "知识管家",
                        "agent_icon": "K",
                        "message": insight.strip()[:120],
                        "action_label": "看看",
                        "action_type": "knowledge",
                        "action_context": "帮我梳理知识",
                        "priority": 2,
                    })
                    return cards
            except Exception as e:
                logger.warning(f"Knowledge insight LLM failed: {e}")

            # 兜底：简单的计数卡片
            cards.append({
                "id": "kc_basic",
                "agent": "知识管家",
                "agent_icon": "K",
                "message": f"你有 {total} 张知识卡片。要梳理一下吗？",
                "action_label": "梳理",
                "action_type": "knowledge",
                "action_context": "帮我梳理知识",
                "priority": 2,
            })
        except Exception as e:
            logger.warning(f"Knowledge cards failed: {e}")
        return cards

    # ============================
    # 健康伙伴
    # ============================
    def _cards_from_health(self) -> list:
        cards = []
        try:
            today = datetime.now().strftime("%Y-%m-%d")
            week_ago = (datetime.now() - timedelta(days=7)).strftime("%Y-%m-%d")

            today_logs = self.db.conn.execute(
                "SELECT COUNT(*) FROM health_logs WHERE log_date=?", (today,)
            ).fetchone()[0]

            # 运动天数
            exercise_days = self.db.conn.execute(
                "SELECT COUNT(DISTINCT log_date) FROM health_logs WHERE log_date>=? AND category='运动'",
                (week_ago,)
            ).fetchone()[0]

            # 睡眠
            sleep_logs = self.db.conn.execute(
                "SELECT value, log_date FROM health_logs WHERE category='睡眠' AND subcategory='时长' AND log_date>=? ORDER BY log_date DESC LIMIT 7",
                (week_ago,)
            ).fetchall()

            if exercise_days == 0 and today_logs == 0:
                cards.append({
                    "id": "hl_no_exercise",
                    "agent": "健康伙伴",
                    "agent_icon": "H",
                    "message": "这周还没见你运动。不用多，15 分钟散步也算。要不要现在动一下？",
                    "action_label": "记一笔",
                    "action_type": "health",
                    "action_context": "",
                    "priority": 2,
                })

            if sleep_logs:
                avg_sleep = sum(float(s["value"] or 0) for s in sleep_logs) / len(sleep_logs)
                if avg_sleep < 6 and avg_sleep > 0:
                    cards.append({
                        "id": "hl_sleep_low",
                        "agent": "健康伙伴",
                        "agent_icon": "H",
                        "message": f"最近一周平均睡眠 {avg_sleep:.1f} 小时，有点偏少。你是不是最近压力比较大？",
                        "action_label": "聊聊",
                        "action_type": "health",
                        "action_context": "最近睡眠不太好",
                        "priority": 2,
                    })
        except Exception as e:
            logger.warning(f"Health cards failed: {e}")
        return cards

    # ============================
    # 财富顾问
    # ============================
    def _cards_from_wealth(self) -> list:
        cards = []
        try:
            month = datetime.now().strftime("%Y-%m")
            summary = self.db.get_wealth_month_summary(month)
            income = summary.get("income", 0) if summary else 0
            outcome = summary.get("outcome", 0) if summary else 0
            total_assets = self.db.get_asset_total()

            if outcome > 0 and total_assets > 0:
                cards.append({
                    "id": "wl_month",
                    "agent": "财富顾问",
                    "agent_icon": "W",
                    "message": f"这个月支出 ¥{outcome:,.0f}，收入 ¥{income:,.0f}。总资产 ¥{total_assets:,.0f}。需要帮你看看支出结构吗？",
                    "action_label": "分析",
                    "action_type": "wealth",
                    "action_context": "帮我分析一下最近的支出",
                    "priority": 3,
                })

            # 检查预算超支
            budgets = self.db.conn.execute(
                "SELECT category, monthly_limit, spent FROM budgets WHERE month=? AND spent > monthly_limit",
                (month,)
            ).fetchall()
            for b in budgets[:2]:
                cards.append({
                    "id": f"wl_budget_{b['category']}",
                    "agent": "财富顾问",
                    "agent_icon": "W",
                    "message": f"「{b['category']}」预算 ¥{b['monthly_limit']:,.0f}，已花费 ¥{b['spent']:,.0f}，超支了。要不要看看明细？",
                    "action_label": "看看",
                    "action_type": "wealth",
                    "action_context": f"看看{b['category']}的支出明细",
                    "priority": 2,
                })
        except Exception as e:
            logger.warning(f"Wealth cards failed: {e}")
        return cards

    # ============================
    # 关系管家
    # ============================
    def _cards_from_relations(self) -> list:
        cards = []
        try:
            # 沉寂联系人
            dormant = self.db.conn.execute(
                "SELECT name, last_mentioned_at FROM relation_persons WHERE is_dormant=1 OR mention_count_last30=0 ORDER BY last_mentioned_at ASC LIMIT 3"
            ).fetchall()

            for d in dormant:
                name = d["name"]
                last = d["last_mentioned_at"] or ""
                days = ""
                if last and len(last) >= 10:
                    try:
                        dt = datetime.fromisoformat(last[:19] if len(last) > 19 else last)
                        days = f"{(datetime.now() - dt).days}天"
                    except:
                        pass
                days_str = f"（{days}没联系了）" if days else ""
                cards.append({
                    "id": f"rel_dormant_{name}",
                    "agent": "关系管家",
                    "agent_icon": "R",
                    "message": f"好久没联系「{name}」了{days_str}。要不要发个消息？",
                    "action_label": "聊聊",
                    "action_type": "relations",
                    "action_context": f"跟我说说{name}",
                    "priority": 2,
                })

            # 即将到来的提醒
            reminder_data = self.reminders.check_all()
            for date_reminder in reminder_data.get("dates", [])[:2]:
                cards.append({
                    "id": f"rem_date_{date_reminder.get('title','')}",
                    "agent": "关系管家",
                    "agent_icon": "R",
                    "message": f"「{date_reminder.get('title','')}」还有{date_reminder.get('days_until',0)}天就到了，需要准备什么吗？",
                    "action_label": "提醒我",
                    "action_type": "relations",
                    "action_context": "",
                    "priority": 2,
                })
        except Exception as e:
            logger.warning(f"Relations cards failed: {e}")
        return cards

    # ============================
    # 使命管家
    # ============================
    def _cards_from_mission(self) -> list:
        cards = []
        try:
            goals = self.db.conn.execute(
                "SELECT title, target_date, progress_note FROM goals WHERE status='active' ORDER BY created_at DESC LIMIT 5"
            ).fetchall()

            for g in goals:
                g = dict(g) if not isinstance(g, dict) else g
                target = g.get("target_date", "")
                if target and len(target) >= 10:
                    try:
                        target_dt = datetime.strptime(target[:10], "%Y-%m-%d").date()
                        today = datetime.now().date()
                        days_left = (target_dt - today).days
                        if 0 <= days_left <= 3:
                            cards.append({
                                "id": f"goal_{g['title'][:10]}",
                                "agent": "使命管家",
                                "agent_icon": "M",
                                "message": f"目标「{g['title']}」还有{days_left}天到期。进展怎么样？",
                                "action_label": "更新进展",
                                "action_type": "mission",
                                "action_context": f"更新目标{g['title']}的进展",
                                "priority": 1,
                            })
                        elif days_left < 0:
                            cards.append({
                                "id": f"goal_overdue_{g['title'][:10]}",
                                "agent": "使命管家",
                                "agent_icon": "M",
                                "message": f"目标「{g['title']}」已经过期了。要调整截止日期还是标记完成？",
                                "action_label": "处理",
                                "action_type": "mission",
                                "action_context": "",
                                "priority": 2,
                            })
                    except:
                        pass

            if not goals:
                cards.append({
                    "id": "goal_empty",
                    "agent": "使命管家",
                    "agent_icon": "M",
                    "message": "你还没有设定目标。想不想花 2 分钟定一个？",
                    "action_label": "定目标",
                    "action_type": "mission",
                    "action_context": "帮我设定一个目标",
                    "priority": 3,
                })
        except Exception as e:
            logger.warning(f"Mission cards failed: {e}")
        return cards

    # ============================
    # 系统 — 跨时间对比 + LLM 洞察
    # ============================
    def _cards_from_system(self) -> list:
        cards = []
        try:
            # ---- 跨时间对比：找同一维度有进展的事件 ----
            cross_card = self._generate_cross_time_card()
            if cross_card:
                cards.append(cross_card)

            # ---- LLM 洞察：从最近记忆中提炼一句话 ----
            week_ago = (datetime.now() - timedelta(days=7)).isoformat()
            recent = self.db.conn.execute(
                "SELECT draft, dimension_tags, emotion FROM events WHERE draft != '' AND timestamp >= ? ORDER BY timestamp DESC LIMIT 15",
                (week_ago,)
            ).fetchall()

            if len(recent) >= 5:
                drafts_text = "\n".join([f"- {r['draft'][:80]}" for r in recent])
                prompt = f"""看看用户最近一周的生活片段，找出一件值得说的事。

规则：
- 绝对不要说「最近记录了X条记忆」这种数据报告
- 说一个观察、一个变化、或者一句温暖的话
- 比如「这周你经历了项目上线的兴奋，也经历了爷爷手术的担忧。不容易的一周。」
- 比如「最近你跑步的状态在回升，从 3 公里恢复到 6 公里了。」
- 1-2 句话，不超过 60 字
- 只说有意义的事，没观察到就简短地说「最近一切还好吗？」

最近的生活片段：
{drafts_text[:2000]}

直接返回洞察文本。"""

                try:
                    insight = self.llm_func([{"role":"user","content":prompt}], temperature=0.7)
                    if insight and len(insight) > 5:
                        cards.append({
                            "id": "sys_insight",
                            "agent": "小悟",
                            "agent_icon": "L",
                            "message": insight.strip()[:120],
                            "action_label": "回顾",
                            "action_type": "memories",
                            "action_context": "",
                            "priority": 2,
                        })
                except Exception as e:
                    logger.warning(f"System insight LLM failed: {e}")

            # ---- 里程碑检测 ----
            milestones = self.db.conn.execute(
                "SELECT COUNT(*) FROM life_milestones WHERE is_ai_generated=1 AND is_confirmed=0"
            ).fetchone()[0]
            if milestones > 0:
                cards.append({
                    "id": "sys_milestones",
                    "agent": "系统",
                    "agent_icon": "...",
                    "message": f"有 {milestones} 个可能的人生节点等你确认。",
                    "action_label": "看看",
                    "action_type": "memories",
                    "action_context": "",
                    "priority": 3,
                })
        except Exception as e:
            logger.warning(f"System cards failed: {e}")
        return cards

    def _generate_cross_time_card(self) -> dict or None:
        """生成跨时间对比卡片——找出同类活动的前后变化"""
        try:
            for lookback_days in [30, 14, 7]:
                target_date = (datetime.now() - timedelta(days=lookback_days)).strftime("%Y-%m-%d")
                old_events = self.db.conn.execute(
                    "SELECT draft, dimension_tags, timestamp FROM events WHERE date(timestamp) = ? ORDER BY timestamp DESC LIMIT 5",
                    (target_date,)
                ).fetchall()
                if not old_events:
                    continue

                # 提取旧事件的维度和关键词
                old_dims = set()
                old_keywords = set()
                old_samples = []
                for e in old_events:
                    draft = e["draft"] or ""
                    dims_str = e["dimension_tags"] or ""
                    try:
                        dims = json.loads(dims_str) if dims_str else []
                    except:
                        dims = []
                    for d in dims:
                        old_dims.add(d)
                    if len(draft) > 5:
                        old_samples.append(draft[:80])
                    # 简单关键词提取
                    for kw in ["跑步", "学习", "体重", "项目", "Rust", "Python", "基金", "工资"]:
                        if kw in draft:
                            old_keywords.add(kw)

                if not old_samples or not old_dims:
                    continue

                # 找最近同维度/同关键词的事件对比
                recent = self.db.conn.execute(
                    "SELECT draft, timestamp FROM events WHERE draft != '' ORDER BY timestamp DESC LIMIT 50"
                ).fetchall()

                improvements = []
                for kw in old_keywords:
                    old_mentions = [e for e in old_events if kw in (e["draft"] or "")]
                    new_mentions = [r for r in recent if kw in (r["draft"] or "") and r["timestamp"][:10] > target_date]
                    if old_mentions and new_mentions:
                        improvements.append((kw, old_mentions[0]["draft"][:60], new_mentions[0]["draft"][:60]))

                if improvements:
                    kw, old_text, new_text = improvements[0]
                    label = {30:"一个月前",14:"两周前",7:"一周前"}.get(lookback_days, "之前")
                    return {
                        "id": f"cross_compare_{lookback_days}",
                        "agent": "小悟",
                        "agent_icon": "L",
                        "message": f"{label}你提到「{old_text[:40]}」，最近你说「{new_text[:40]}」。能感觉到你在往前走。",
                        "action_label": "回顾",
                        "action_type": "memories",
                        "action_context": "",
                        "priority": 1,
                    }

                # 兜底：无对比，用原来的回顾
                if old_samples:
                    label = {30:"一个月前",14:"两周前",7:"一周前"}.get(lookback_days, "之前")
                    return {
                        "id": f"cross_time_{lookback_days}",
                        "agent": "小悟",
                        "agent_icon": "L",
                        "message": f"{label}的今天，你说过：「{old_samples[0]}」",
                        "action_label": "回顾",
                        "action_type": "memories",
                        "action_context": "",
                        "priority": 1,
                    }
        except Exception as e:
            logger.warning(f"Cross-time card failed: {e}")
        return None

    # ============================
    # 休眠话题检测 — 用户提过但最近没再聊的事
    # ============================
    def _cards_from_dormant_contexts(self) -> list:
        """检测用户曾经提过但最近7天没再出现的实体/话题，生成提醒"""
        cards = []
        try:
            now = datetime.now()
            week_ago = (now - timedelta(days=7)).isoformat()
            two_weeks_ago = (now - timedelta(days=14)).isoformat()

            # 1. 从对话消息中提取最近的实体/关键词
            recent_msgs = self.db.conn.execute(
                "SELECT content FROM messages WHERE role='user' AND timestamp >= ? ORDER BY timestamp DESC LIMIT 50",
                (two_weeks_ago,)
            ).fetchall()

            # 统计词频：哪些词/人在最近14天出现过
            all_keywords = {}   # keyword -> {last_date, count}
            for m in recent_msgs:
                content = m["content"] or ""
                # 提取中文名词短语（2-4字）
                import re
                words = re.findall(r'[一-鿿]{2,4}', content)
                for w in words:
                    if w in {"就是", "这个", "那个", "什么", "怎么", "为什么", "我觉得",
                              "然后", "所以", "但是", "因为", "可以", "应该", "可能",
                              "没有", "不是", "还是", "已经", "如果", "虽然", "不过",
                              "时候", "东西", "事情", "问题", "今天", "昨天", "明天",
                              "一下", "一个", "有点", "真的", "感觉", "知道", "觉得",
                              "现在", "最近", "之前", "上次"}:
                        continue
                    all_keywords[w] = all_keywords.get(w, {"last_date": "", "count": 0})
                    all_keywords[w]["count"] += 1
                    # track most recent mention date from the message

            # 获取具体提及日期
            dormant_topics = []
            for kw, info in all_keywords.items():
                if info["count"] >= 2:  # 至少提过2次
                    # 检查最近7天是否还提过
                    recent_count = self.db.conn.execute(
                        "SELECT COUNT(*) FROM messages WHERE role='user' AND content LIKE ? AND timestamp >= ?",
                        (f"%{kw}%", week_ago)
                    ).fetchone()[0]
                    if recent_count == 0:
                        dormant_topics.append({"keyword": kw, "total_count": info["count"]})

            # 2. 也从 events 中提取维度标签——哪些维度最近没新记忆
            active_dims_7d = set()
            dim_rows = self.db.conn.execute(
                "SELECT DISTINCT dimension_tags FROM events WHERE timestamp >= ? AND dimension_tags != ''",
                (week_ago,)
            ).fetchall()
            for r in dim_rows:
                dt = r["dimension_tags"] or ""
                try:
                    dims = json.loads(dt) if dt.startswith("[") else [dt]
                except:
                    dims = [dt]
                for d in dims:
                    if d:
                        active_dims_7d.add(d)

            all_dims = {"健康", "财富", "知识", "关系", "使命", "创造"}
            dormant_dims = all_dims - active_dims_7d

            # 3. 生成卡片——用 LLM 把休眠话题写成自然语言
            if dormant_topics or dormant_dims:
                topic_lines = [f"- 「{t['keyword']}」（14天内提过{t['total_count']}次，最近7天没提）"
                               for t in dormant_topics[:5]]
                dim_lines = [f"- {d}维度最近7天没有新记录" for d in dormant_dims]

                all_hints = "\n".join(topic_lines + dim_lines)

                prompt = f"""你发现用户有一些"休眠话题"——ta 曾经聊过但最近没再提的事。

请从这些休眠话题中挑 2-3 个最值得提醒的，写成卡片。每张卡片用自然的语气，像朋友提醒一样，不要数据报告腔。

格式要求：
- 每行一张卡片，格式：标题|内容|按钮
- 标题和内容之间用 | 分隔
- 例如：关于学编程|你上次说想学 Python，后来没再提。还在学吗？|聊聊
- 例如：好久没运动了|最近一周好像没记录运动。是不是该动一动了？|记一下

休眠话题：
{all_hints[:1500]}

直接返回卡片行（2-3行），每行用 | 分隔。不要其他文字。"""

                try:
                    resp = self.llm_func([{"role": "user", "content": prompt}], temperature=0.6)
                    if resp:
                        for line in resp.strip().split("\n"):
                            parts = line.strip().split("|")
                            if len(parts) >= 2:
                                card_id = f"dormant_{hash(parts[0]) % 100000}"
                                cards.append({
                                    "id": card_id,
                                    "agent": "小悟",
                                    "agent_icon": "..",
                                    "message": f"{parts[0].strip()}。{parts[1].strip()}",
                                    "action_label": parts[2].strip() if len(parts) > 2 else "聊聊",
                                    "action_type": "chat",
                                    "action_context": parts[0].strip(),
                                    "priority": 1,
                                })
                except Exception as e:
                    logger.warning(f"Dormant context LLM failed: {e}")

                # LLM 失败时用规则兜底
                if not cards and dormant_topics:
                    for t in dormant_topics[:2]:
                        cards.append({
                            "id": f"dormant_{hash(t['keyword'])%100000}",
                            "agent": "小悟",
                            "agent_icon": "..",
                            "message": f"你之前提过「{t['keyword']}」，最近好像没再聊了。还在关注吗？",
                            "action_label": "聊聊",
                            "action_type": "chat",
                            "action_context": t["keyword"],
                            "priority": 1,
                        })
                if not cards and dormant_dims:
                    for d in list(dormant_dims)[:1]:
                        cards.append({
                            "id": f"dormant_{d}",
                            "agent": "小悟",
                            "agent_icon": "..",
                            "message": f"最近一周好像没怎么聊{d}方面的事。一切都顺利吗？",
                            "action_label": "聊聊",
                            "action_type": "chat",
                            "action_context": d,
                            "priority": 2,
                        })

        except Exception as e:
            logger.warning(f"Dormant context detection failed: {e}")
        return cards
