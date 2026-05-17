"""
实体关系图谱 — 从消息中提取人名/地名/概念，建立关联，检索时扩展查询
"""
import json, logging, re
from collections import defaultdict

logger = logging.getLogger(__name__)


class EntityGraph:
    """轻量实体关系图，存 SQLite"""

    def __init__(self, db):
        self.db = db
        self._ensure_tables()
        self._nlp = None  # lazy load spaCy

    def _ensure_tables(self):
        self.db.conn.execute("""
            CREATE TABLE IF NOT EXISTS entity_nodes (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                name TEXT UNIQUE,
                type TEXT,
                first_seen TEXT,
                last_seen TEXT,
                mention_count INTEGER DEFAULT 1
            )
        """)
        self.db.conn.execute("""
            CREATE TABLE IF NOT EXISTS entity_edges (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                source TEXT,
                target TEXT,
                relation TEXT,
                weight INTEGER DEFAULT 1
            )
        """)
        self.db.conn.commit()

    def _get_nlp(self):
        if self._nlp is None:
            try:
                import spacy
                self._nlp = spacy.load("zh_core_web_sm")
            except Exception:
                logger.warning("spaCy model not available, using regex fallback")
                self._nlp = False
        return self._nlp if self._nlp is not False else None

    def extract_entities(self, text):
        """从文本中提取实体"""
        entities = []
        nlp = self._get_nlp()

        if nlp:
            doc = nlp(text[:1000])
            for ent in doc.ents:
                if ent.label_ in ("PERSON", "ORG", "GPE", "LOC", "PRODUCT", "EVENT"):
                    entities.append({"name": ent.text, "type": ent.label_})

        # Regex fallback (always runs, complements spaCy)
        # Chinese person names: 小X, 老X, 阿X pattern
        for m in re.finditer(r'[小老阿][一-鿿]', text):
            entities.append({"name": m.group(0), "type": "PERSON"})
        # Chinese full names: 2-3 chars after title/verb
        for m in re.finditer(r'(?:室友|同学|同事|朋友|室友|室友叫|叫)([一-鿿]{2,3})(?:今|明|要|结|在|说|下|去|来|的|了)', text):
            entities.append({"name": m.group(1), "type": "PERSON"})
        # More patterns for names
        for m in re.finditer(r'(?:和|跟|给|对|找|约|问|帮)([一-鿿]{2,3})(?:说|告诉|打|发|聊|去|来|的|了|，|\s)', text):
            entities.append({"name": m.group(1), "type": "PERSON"})
        # Products/tech
        for m in re.finditer(r'(MacBook|iPhone|iPad|ThinkPad|Rust|Python|Java|M4|M3|Pro|Air)', text):
            entities.append({"name": m.group(0), "type": "PRODUCT"})
        # Named entities: pets, objects, unique things
        for m in re.finditer(r'(?:叫|养了|养了只|养了一只|买了台|买了辆|取名叫)([一-鿿a-zA-Z0-9]{2,6})', text):
            entities.append({"name": m.group(1), "type": "NAMED"})
        # Chinese keywords as concepts (roles, topics, events)
        for m in re.finditer(r'(笔记软件|独立开发|辞职|结婚|伴郎|跑步|找对象|催婚|CTO|创业|室友|同事|同学|朋友|领导|老板|前端|后端|产品经理|猫|狗|宠物|橘猫)', text):
            entities.append({"name": m.group(0), "type": "CONCEPT"})

        # Deduplicate by name
        seen = set()
        unique = []
        for e in entities:
            if e["name"] not in seen:
                seen.add(e["name"])
                unique.append(e)
        entities = unique

        # Filter stop words
        stop = {"一个", "这个", "那个", "什么", "怎么", "今天", "明天", "昨天", "现在", "已经", "还是", "可以", "不是", "就是", "可能", "应该", "没有", "知道", "觉得", "因为", "所以", "但是", "如果", "虽然", "不过", "然后", "我们", "你们", "他们", "自己", "大家", "这里", "那里"}
        entities = [e for e in entities if e["name"] not in stop and len(e["name"]) >= 2]
        return entities[:15]

    def index_message(self, text):
        """索引一条消息中的实体，建立共现关系"""
        entities = self.extract_entities(text)
        if len(entities) < 1:
            return

        now = __import__('datetime').datetime.now().isoformat()
        names = []

        for ent in entities:
            name = ent["name"]
            etype = ent["type"]
            names.append(name)

            existing = self.db.conn.execute(
                "SELECT id, mention_count FROM entity_nodes WHERE name=?", (name,)
            ).fetchone()

            if existing:
                self.db.conn.execute(
                    "UPDATE entity_nodes SET last_seen=?, mention_count=? WHERE name=?",
                    (now, existing[1] + 1, name)
                )
            else:
                self.db.conn.execute(
                    "INSERT INTO entity_nodes (name, type, first_seen, last_seen) VALUES (?,?,?,?)",
                    (name, etype, now, now)
                )

        # 建立共现关系（同一消息中出现的实体有关联）
        for i in range(len(names)):
            for j in range(i + 1, len(names)):
                s, t = sorted([names[i], names[j]])
                existing = self.db.conn.execute(
                    "SELECT id, weight FROM entity_edges WHERE source=? AND target=?",
                    (s, t)
                ).fetchone()
                if existing:
                    self.db.conn.execute(
                        "UPDATE entity_edges SET weight=? WHERE id=?",
                        (existing[1] + 1, existing[0])
                    )
                else:
                    self.db.conn.execute(
                        "INSERT INTO entity_edges (source, target, relation, weight) VALUES (?,?,?,?)",
                        (s, t, "co_occur", 1)
                    )

        self.db.conn.commit()

    def expand_query(self, query_text):
        """给定查询文本，找出其中的实体，返回相关实体作为扩展关键词"""
        entities = self.extract_entities(query_text)
        expanded = []

        for ent in entities:
            name = ent["name"]
            # 找这个实体的邻居
            neighbors = self.db.conn.execute(
                """SELECT source, target, weight FROM entity_edges
                   WHERE source=? OR target=?
                   ORDER BY weight DESC LIMIT 10""",
                (name, name)
            ).fetchall()

            for row in neighbors:
                neighbor = row[1] if row[0] == name else row[0]
                if neighbor not in expanded:
                    expanded.append(neighbor)

        return expanded[:10]

    def get_entity_context(self, name):
        """获取一个实体的上下文信息"""
        node = self.db.conn.execute(
            "SELECT * FROM entity_nodes WHERE name=?", (name,)
        ).fetchone()
        if not node:
            return None

        neighbors = self.db.conn.execute(
            """SELECT source, target, relation, weight FROM entity_edges
               WHERE source=? OR target=?
               ORDER BY weight DESC LIMIT 20""",
            (name, name)
        ).fetchall()

        return {
            "name": name,
            "type": node[2],
            "mentions": node[5],
            "neighbors": [
                {"name": r[1] if r[0] == name else r[0], "weight": r[3]}
                for r in neighbors
            ]
        }
