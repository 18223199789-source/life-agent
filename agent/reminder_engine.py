"""
主动提醒引擎 — 从记忆中检测重要日期和待办事项。
"""
import re
import logging
from datetime import datetime, timedelta

logger = logging.getLogger(__name__)


class ReminderEngine:
    """检测值得提醒用户的事项"""

    def __init__(self, db):
        self.db = db

    def check_all(self) -> dict:
        """
        运行所有检测，返回提醒列表。

        Returns:
            {"dates": [...], "contacts": [...], "goals": [...], "health": [...]}
        """
        return {
            "dates": self.detect_upcoming_dates(),
            "contacts": self.check_dormant_contacts(),
            "goals": self.check_stalled_goals(),
            "health": self.check_health_alerts(),
        }

    def detect_upcoming_dates(self, days_ahead: int = 7) -> list:
        """
        扫描记忆中提到的日期，检测未来 N 天内的重要日子。

        策略：
        1. 在事件 draft 中搜索日期模式（生日、纪念日、XX周年等）
        2. 检查 milestone 表中日期在未来 N 天内的条目
        """
        reminders = []
        today = datetime.now().date()

        try:
            # 从 milestones 表中找
            rows = self.db.conn.execute(
                "SELECT title, milestone_date, emoji, description FROM life_milestones "
                "WHERE milestone_date IS NOT NULL ORDER BY milestone_date"
            ).fetchall()

            for r in rows:
                try:
                    md_str = r["milestone_date"]
                    if len(md_str) >= 10:
                        md = datetime.strptime(md_str[:10], "%Y-%m-%d").date()
                        # 计算今年这个日期的周年
                        this_year = today.replace(month=md.month, day=md.day)
                        # 如果今年已过，看明年
                        if this_year < today:
                            this_year = this_year.replace(year=today.year + 1)
                        days_until = (this_year - today).days
                        if 0 <= days_until <= days_ahead:
                            age = today.year - md.year
                            reminders.append({
                                "type": "milestone",
                                "title": r["title"],
                                "date": md_str[:10],
                                "days_until": days_until,
                                "age": age,
                                "emoji": r.get("emoji", "📌"),
                                "description": (r.get("description") or "")[:100]
                            })
                except:
                    continue

            # 从事件中扫描生日、纪念日关键词
            recent = self.db.conn.execute(
                "SELECT draft, timestamp FROM events WHERE "
                "(draft LIKE '%生日%' OR draft LIKE '%纪念日%' OR draft LIKE '%周年%') "
                "ORDER BY timestamp DESC LIMIT 20"
            ).fetchall()

            seen_names = set()
            for r in recent:
                draft = r["draft"] or ""
                # 提取人名
                name_match = re.search(r'(?:给|和|为|的)(.{2,4})(?:过|送|庆祝|生日|纪念)', draft)
                if name_match and name_match.group(1) not in seen_names:
                    name = name_match.group(1)
                    seen_names.add(name)
                    # 尝试从 draft 中提取月份日期
                    date_match = re.search(r'(\d{1,2})月(\d{1,2})[日号]', draft)
                    if date_match:
                        try:
                            m, d = int(date_match.group(1)), int(date_match.group(2))
                            event_date = today.replace(month=m, day=d)
                            if event_date < today:
                                event_date = event_date.replace(year=today.year + 1)
                            days_until = (event_date - today).days
                            if 0 <= days_until <= days_ahead:
                                reminders.append({
                                    "type": "birthday",
                                    "name": name,
                                    "days_until": days_until,
                                    "hint": draft[:100]
                                })
                        except:
                            pass

        except Exception as e:
            logger.warning(f"Date detection failed: {e}")

        return reminders

    def check_dormant_contacts(self) -> list:
        """检查长时间未联系的人"""
        try:
            rows = self.db.conn.execute(
                "SELECT name, brief, last_mentioned_at FROM relation_persons "
                "WHERE is_dormant=1 OR mention_count_last30=0 "
                "ORDER BY last_mentioned_at ASC LIMIT 5"
            ).fetchall()

            contacts = []
            for r in rows:
                last = r.get("last_mentioned_at", "")
                days = None
                if last and len(last) >= 10:
                    try:
                        dt = datetime.fromisoformat(last[:19] if len(last) > 19 else last)
                        days = (datetime.now() - dt).days
                    except:
                        pass
                contacts.append({
                    "name": r["name"],
                    "brief": (r.get("brief") or "")[:80],
                    "days_since_contact": days
                })
            return contacts
        except Exception as e:
            logger.warning(f"Contact check failed: {e}")
            return []

    def check_stalled_goals(self) -> list:
        """检查停滞的目标"""
        try:
            rows = self.db.conn.execute(
                "SELECT title, target_date, progress_note FROM goals "
                "WHERE status='active' ORDER BY created_at DESC LIMIT 5"
            ).fetchall()

            stalled = []
            for r in rows:
                target = r.get("target_date", "")
                is_overdue = False
                if target and len(target) >= 10:
                    try:
                        target_dt = datetime.strptime(target[:10], "%Y-%m-%d").date()
                        is_overdue = target_dt < datetime.now().date()
                    except:
                        pass
                if is_overdue:
                    stalled.append({
                        "title": r["title"],
                        "status": "已过期",
                        "target_date": target
                    })
            return stalled
        except:
            return []

    def check_health_alerts(self) -> list:
        """检查健康趋势异常"""
        alerts = []
        try:
            # 检查连续未运动天数
            week_ago = (datetime.now() - timedelta(days=7)).strftime("%Y-%m-%d")
            exercise_days = self.db.conn.execute(
                "SELECT COUNT(DISTINCT log_date) as cnt FROM health_logs "
                "WHERE log_date >= ? AND category='运动'",
                (week_ago,)
            ).fetchone()

            if exercise_days and exercise_days["cnt"] == 0:
                alerts.append({
                    "type": "health",
                    "message": "这周还没有运动记录，要不要动一下？"
                })

            # 检查近期情绪
            negative = self.db.conn.execute(
                "SELECT COUNT(*) as cnt FROM events WHERE timestamp >= ? "
                "AND emotion IN ('焦虑','低落','疲惫','烦躁','压力','难过','悲伤')",
                (week_ago,)
            ).fetchone()

            if negative and negative["cnt"] >= 3:
                alerts.append({
                    "type": "mood",
                    "message": "最近情绪好像有些低落，注意照顾自己"
                })
        except:
            pass

        return alerts
