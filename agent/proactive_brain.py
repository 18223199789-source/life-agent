from storage.event_db import EventDB
from datetime import datetime
import json

class ProactiveBrain:
    def __init__(self, db: EventDB):
        self.db = db

    def get_today_in_history(self):
        today = datetime.now()
        month = today.strftime("%m")
        day = today.strftime("%d")
        rows = self.db.conn.execute(
            "SELECT * FROM events WHERE strftime('%m', timestamp) = ? AND strftime('%d', timestamp) = ? ORDER BY timestamp DESC",
            (month, day)
        ).fetchall()
        events = []
        for r in rows:
            ev = dict(r)
            # 过滤掉太短、明显是问候的无效记忆
            draft = ev.get("draft") or ev.get("text", "")
            if len(draft) < 8:  # 太短视为无效
                continue
            if draft.strip() in ['你好', 'hi', 'hello', '嗨', '你认识我吗', '认识我吗', '你是谁']:
                continue
            # 解码 tags（如果是 JSON 字符串）
            tags = ev.get("tags", "")
            if isinstance(tags, str):
                try:
                    tags = json.loads(tags)
                except:
                    tags = [tags]
            if isinstance(tags, list):
                tags = ", ".join(tags)
            ev["tags"] = tags
            events.append(ev)
        return events