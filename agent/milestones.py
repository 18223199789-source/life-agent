"""
Milestones — 人生里程碑时间线管理。
"""
import json
import os
import logging
from datetime import datetime

logger = logging.getLogger(__name__)


class Milestones:
    """管理用户的人生里程碑时间线"""

    def __init__(self, user_dir, db, llm_func):
        self.user_dir = user_dir
        self.db = db
        self._llm = llm_func
        self.cache = self._load()

    def _path(self):
        return os.path.join(self.user_dir, "life_milestones.json")

    def _load(self):
        try:
            with open(self._path(), "r", encoding="utf-8") as f:
                data = json.load(f)
                if "milestones" not in data:
                    data = {"milestones": [], "last_update": None}
                return data
        except FileNotFoundError:
            return {"milestones": [], "last_update": None}
        except Exception as e:
            logger.error(f"Failed to load milestones: {e}")
            return {"milestones": [], "last_update": None}

    def _save(self, data):
        data["last_update"] = datetime.now().isoformat()
        with open(self._path(), "w", encoding="utf-8") as f:
            json.dump(data, f, ensure_ascii=False, indent=2)

    def update(self, milestones_dict):
        self._save(milestones_dict)
        self.cache = milestones_dict

    def generate(self):
        """调用 LLM 从记忆生成人生里程碑"""
        from utils.llm_client import truncate_text_by_tokens, safe_parse_llm_json

        events = self.db.get_all(limit=200)
        lines = []
        for ev in events:
            date = ev['timestamp'][:10]
            draft = ev.get('draft') or ev.get('text', '')
            if len(draft) >= 10:
                lines.append(f"{date}: {draft[:200]}")
        if not lines:
            return {"status": "no_events", "message": "还没有记忆"}

        combined = "\n".join(lines)
        combined = truncate_text_by_tokens(combined, 10000)

        existing = json.dumps(self.cache.get("milestones", []), ensure_ascii=False)
        prompt = f"""根据记忆更新我的人生里程碑时间线。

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
            resp = self._llm(messages, temperature=0.5)
            data = safe_parse_llm_json(resp)
            if "milestones" not in data:
                data["milestones"] = []
            self._save(data)
            self.cache = data
            return {"milestones": data["milestones"], "status": "ok"}
        except Exception as e:
            logger.error(f"Generating milestones failed: {e}")
            return {"status": "error", "message": str(e)[:100]}

    def to_markdown(self):
        milestones = self.cache.get("milestones", [])
        if not milestones:
            return "还没有人生里程碑。"
        return "\n".join([f"- **{m['date']}**: {m['description']}" for m in milestones])

    @staticmethod
    def parse_markdown(md_text):
        import re
        milestones = []
        for line in md_text.split("\n"):
            match = re.match(r'- \*\*(.+?)\*\*: (.*)', line.strip())
            if match:
                milestones.append({"date": match.group(1).strip(), "description": match.group(2).strip()})
        return {"milestones": milestones}
