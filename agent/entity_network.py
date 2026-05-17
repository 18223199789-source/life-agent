"""
Entity Network — 从记忆中自动构建人物/地点/兴趣等实体关系网络。
"""
import json
import os
import logging
from datetime import datetime

logger = logging.getLogger(__name__)


class EntityNetwork:
    """管理用户的实体关系网络（人物、地点、兴趣等）"""

    def __init__(self, user_dir, db, llm_func):
        self.user_dir = user_dir
        self.db = db
        self._llm = llm_func
        self._lock = __import__('threading').Lock()
        self.cache = self._load()

    def _path(self):
        return os.path.join(self.user_dir, "entity_network.json")

    def _load(self):
        try:
            with open(self._path(), "r", encoding="utf-8") as f:
                data = json.load(f)
                if not isinstance(data, dict) or "categories" not in data:
                    data = {"categories": {}, "last_update": None}
                return data
        except FileNotFoundError:
            return {"categories": {}, "last_update": None}
        except Exception as e:
            logger.error(f"Failed to load entity network: {e}")
            return {"categories": {}, "last_update": None}

    def _save(self, data):
        with self._lock:
            data["last_update"] = datetime.now().isoformat()
            with open(self._path(), "w", encoding="utf-8") as f:
                json.dump(data, f, ensure_ascii=False, indent=2)

    def update(self, network_dict):
        self._save(network_dict)
        self.cache = network_dict

    def generate(self):
        """调用 LLM 从记忆生成实体网络"""
        from utils.llm_client import truncate_text_by_tokens, safe_parse_llm_json

        events = self.db.get_all(limit=200)
        if not events:
            return {"status": "no_events", "message": "还没有记忆，请先记录一些生活片段"}

        memory_texts = []
        for ev in events:
            draft = ev.get("draft") or ev.get("text", "")
            if len(draft) >= 10:
                memory_texts.append(f"[{ev['timestamp'][:10]}] {draft[:300]}")
        if not memory_texts:
            return {"status": "no_events", "message": "还没有足够长的记忆"}

        combined = "\n\n".join(memory_texts)
        combined = truncate_text_by_tokens(combined, 10000)

        existing = json.dumps(self.cache.get("categories", {}), ensure_ascii=False, indent=2)
        prompt = f"""你是我的私人知识管家。请基于记忆片段，帮我更新实体网络（保留已经手动修改的条目）。

现有实体网络 (JSON)：
{existing}

最新记忆：
{combined}

请返回严格 JSON，格式：{{"categories": {{"人物": [{{"name": "姓名", "relation": "与我的关系", "tags": ["标签"]}}], "地点": [...], "活动/兴趣": [...], "组织/团体": [...], "重要物品/其他": [...]}}}}
"""
        messages = [
            {"role": "system", "content": "你是一个精确的 JSON 生成器，只输出要求的 JSON，不添加任何解释。"},
            {"role": "user", "content": prompt}
        ]
        try:
            resp = self._llm(messages, temperature=0.4)
            data = safe_parse_llm_json(resp)
            if "categories" not in data:
                data["categories"] = {}
            self._save(data)
            self.cache = data
            return {"categories": data["categories"], "status": "ok"}
        except Exception as e:
            logger.error(f"Generating entity network failed: {e}")
            return {"status": "error", "message": str(e)[:100]}

    def to_markdown(self):
        cats = self.cache.get("categories", {})
        if not cats:
            return "还没有实体网络。"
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

    @staticmethod
    def parse_markdown(md_text):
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
