"""
动态问候生成器 — 每次打开页面时生成个性化问候。
"""
import json
import logging
from datetime import datetime, timedelta

logger = logging.getLogger(__name__)


class Greeter:
    """生成个性化的页面问候语"""

    def __init__(self, db, llm_func):
        self.db = db
        self.llm_func = llm_func

    def generate(self, time_since_last: dict = None) -> dict:
        """
        生成动态问候。

        Returns:
            {"greeting": "问候文本", "highlights": [...], "reminders": [...]}
        """
        now = datetime.now()
        season_info = self._get_season(now)
        time_of_day = self._get_time_of_day(now.hour)

        # 收集上下文数据
        recent_memories = self._get_recent_memories(7)
        memory_count = len(recent_memories)
        new_knowledge = self._get_recent_knowledge(7)
        upcoming = self._detect_upcoming(now)

        # 构建 prompt 数据
        data = {
            "time_of_day": time_of_day,
            "weekday": ["周一","周二","周三","周四","周五","周六","周日"][now.weekday()],
            "season": season_info,
            "days_since_last": time_since_last.get("days") if time_since_last else None,
            "humanized_gap": time_since_last.get("humanized", "首次") if time_since_last else "首次",
            "total_sessions": time_since_last.get("total_sessions", 0) if time_since_last else 0,
            "recent_memory_count": memory_count,
            "recent_memory_samples": recent_memories[:3],
            "new_knowledge_cards": new_knowledge,
            "upcoming_dates": upcoming,
        }

        greeting = self._compose_greeting(data)

        highlights = []
        if memory_count > 0:
            highlights.append(f"最近7天有{memory_count}条新记忆")
        if new_knowledge > 0:
            highlights.append(f"新增了{new_knowledge}张知识卡片")
        if upcoming:
            highlights.append(f"有{len(upcoming)}个即将到来的日子")

        return {
            "greeting": greeting,
            "highlights": highlights,
            "time_context": {
                "time_of_day": time_of_day,
                "weekday": data["weekday"],
                "season": season_info,
                "days_since_last": data["days_since_last"],
                "total_sessions": data["total_sessions"],
            }
        }

    def _compose_greeting(self, data: dict) -> str:
        """通过 LLM 生成自然语言问候，失败时用规则兜底"""
        days = data["days_since_last"]
        sessions = data["total_sessions"]

        # 构建精简 prompt
        gap_desc = ""
        if days is None:
            gap_desc = "这是用户第一次来"
        elif days == 0:
            gap_desc = f"今天已经聊过了，现在是{data['time_of_day']}"
        elif days <= 3:
            gap_desc = f"距离上次见面{data['humanized_gap']}"
        else:
            gap_desc = f"距离上次见面已经{data['humanized_gap']}了"

        memory_hint = ""
        if data["recent_memory_samples"]:
            samples = []
            for m in data["recent_memory_samples"][:3]:
                if isinstance(m, dict):
                    txt = m.get("draft", "")[:80]
                    ts = m.get("timestamp", "")
                    if txt and len(txt) > 5:
                        # 在代码层替换相对时间词，不依赖 LLM 做时间数学
                        txt = self._fix_relative_time(txt, ts)
                        samples.append(txt)
            if samples:
                memory_hint = "最近发生的事（已经根据记录时间调整过表述）：" + "；".join(samples[:2])

        upcoming_hint = ""
        if data["upcoming_dates"]:
            u = data["upcoming_dates"][:2]
            upcoming_hint = "即将到来的日子：" + "；".join(u)

        prompt = f"""你是小悟，用户的AI生活伙伴。生成一句温暖的个性化问候（2-3句话，不超过80字）。

背景：
- 现在是{data['season']}的{data['time_of_day']}，{data['weekday']}
- {gap_desc}
- 这是第{sessions}次对话
{memory_hint + chr(10) if memory_hint else ''}
{upcoming_hint + chr(10) if upcoming_hint else ''}

要求：
1. 像一个认识很久的朋友，不端着也不讨好
2. 如果用户很久没来，表达想念但不过度（"好久不见"就够了）
3. 如果有最近的记忆，很自然地顺带提一句（不超过1句）
4. 如果有即将到来的日子，温和提醒（不超过1句）
5. 绝对不要用"欢迎回来！"这种客服腔调
6. 可以偶尔用"你"但不要太频繁

直接返回问候语，不要引号，不要前缀。"""

        try:
            resp = self.llm_func(
                [{"role": "user", "content": prompt}],
                temperature=0.7
            )
            if resp and len(resp.strip()) >= 8:
                return resp.strip()
        except Exception as e:
            logger.warning(f"Greeting LLM failed: {e}")

        # 规则兜底
        return self._fallback_greeting(data)

    def _fallback_greeting(self, data: dict) -> str:
        """LLM 失败时的规则兜底问候"""
        days = data["days_since_last"]
        tod = data["time_of_day"]

        if days is None:
            return f"{tod}好。我是小悟，很高兴认识你。想聊点什么？"

        if days == 0:
            return f"{tod}好。又见面了。"

        if days <= 2:
            return f"{tod}好。这两天过得怎么样？"

        if days <= 7:
            return f"有一阵没见了。最近还好吗？"

        return f"好久不见。你不在的时候，我帮你存了些记忆。最近一切都好吗？"

    def _fix_relative_time(self, text: str, timestamp: str) -> str:
        """根据记忆的时间戳，把相对时间词替换为从今天视角看正确的表述。

        原理：记忆是 days_ago 天前写的。那时说的"明天"(+1天)，
        从今天看就是 days_ago-1 天前发生的事。
        用占位符避免替换后的词被二次替换。
        """
        if not timestamp:
            return text
        try:
            dt = datetime.fromisoformat(timestamp)
            # 按日历日期算天数差，不是按 datetime 小时差
            # 5月7日20:40 → 5月9日14:00 = 跨了2个日历日，"明天"应换算为"昨天"
            days_ago = (datetime.now().date() - dt.date()).days
            if days_ago < 0:
                days_ago = 0
        except:
            return text

        time_words = [
            ("明天早上", 1), ("明天", 1),
            ("今天晚上", 0), ("今晚", 0), ("今早", 0), ("今天", 0),
            ("昨晚", -1), ("昨天", -1), ("前天", -2),
            ("下周", 7),
        ]

        replacements = []
        for word, word_offset in time_words:
            idx = text.find(word)
            if idx == -1:
                continue
            actual_offset = days_ago - word_offset
            if actual_offset == 0:
                repl = "今天"
            elif actual_offset == 1:
                repl = "昨天"
            elif actual_offset == 2:
                repl = "前天"
            elif actual_offset < 0:
                repl = "明天" if actual_offset == -1 else f"{-actual_offset}天后"
            else:
                repl = f"{actual_offset}天前"
            # 用唯一占位符避免二次替换
            placeholder = f"__TIME_FIX_{len(replacements)}__"
            text = text.replace(word, placeholder, 1)
            replacements.append((placeholder, repl))

        for placeholder, repl in replacements:
            text = text.replace(placeholder, repl)

        return text

    def _get_season(self, now: datetime) -> str:
        m = now.month
        if m in [3, 4, 5]:
            return "春天"
        elif m in [6, 7, 8]:
            return "夏天"
        elif m in [9, 10, 11]:
            return "秋天"
        return "冬天"

    def _get_time_of_day(self, hour: int) -> str:
        if 5 <= hour < 9:
            return "清晨"
        elif 9 <= hour < 12:
            return "上午"
        elif 12 <= hour < 14:
            return "午后"
        elif 14 <= hour < 18:
            return "下午"
        elif 18 <= hour < 22:
            return "傍晚"
        elif 22 <= hour < 24:
            return "深夜"
        return "凌晨"

    def _get_recent_memories(self, days: int) -> list:
        """获取最近 N 天的记忆摘要，返回带时间戳的 dict"""
        try:
            since = (datetime.now() - timedelta(days=days)).isoformat()
            rows = self.db.conn.execute(
                "SELECT draft, timestamp FROM events WHERE draft != '' "
                "AND timestamp >= ? ORDER BY timestamp DESC LIMIT 10",
                (since,)
            ).fetchall()
            results = []
            for r in rows:
                draft = r["draft"] or ""
                ts = r["timestamp"] or ""
                if len(draft) > 5:
                    results.append({"draft": draft, "timestamp": ts})
            return results
        except Exception as e:
            logger.warning(f"Get recent memories failed: {e}")
            return []

    def _get_recent_knowledge(self, days: int) -> int:
        """获取最近 N 天新增的知识卡片数"""
        try:
            since = (datetime.now() - timedelta(days=days)).strftime("%Y-%m-%d")
            row = self.db.conn.execute(
                "SELECT COUNT(*) as cnt FROM knowledge_cards WHERE created_at >= ?",
                (since,)
            ).fetchone()
            return row["cnt"] if row else 0
        except:
            return 0

    def _detect_upcoming(self, now: datetime) -> list:
        """检测近期可能需要关注的事项"""
        reminders = []

        try:
            # 检查沉寂的联系人
            dormant = self.db.conn.execute(
                "SELECT name FROM relation_persons WHERE is_dormant=1 LIMIT 3"
            ).fetchall()
            if dormant:
                names = [d["name"] for d in dormant]
                reminders.append(f"好久没联系{', '.join(names)}了")

            # 检查进行中的目标
            goals = self.db.conn.execute(
                "SELECT title FROM goals WHERE status='active' LIMIT 3"
            ).fetchall()
            if goals:
                g_names = [g["title"] for g in goals]
                reminders.append(f"还有{len(goals)}个目标在进行中")
        except Exception as e:
            logger.warning(f"Reminder detection failed: {e}")

        return reminders
