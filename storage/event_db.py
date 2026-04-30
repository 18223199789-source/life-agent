import sqlite3
import json
from datetime import datetime
import logging

logger = logging.getLogger(__name__)

class EventDB:
    def __init__(self, db_path="memory.db"):
        self.conn = sqlite3.connect(db_path, check_same_thread=False)
        self.conn.row_factory = sqlite3.Row
        self._init_db()

    def _init_db(self):
        self.conn.execute("""
            CREATE TABLE IF NOT EXISTS events (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                text TEXT NOT NULL,
                draft TEXT,
                timestamp TEXT,
                tags TEXT,
                entities TEXT,
                emotion TEXT,
                raw_metadata TEXT
            )
        """)
        self.conn.execute("""
            CREATE TABLE IF NOT EXISTS conversations (
                id TEXT PRIMARY KEY,
                title TEXT DEFAULT '新对话',
                created_at TEXT,
                updated_at TEXT
            )
        """)
        self.conn.execute("""
            CREATE TABLE IF NOT EXISTS messages (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                conversation_id TEXT,
                role TEXT,
                content TEXT,
                timestamp TEXT,
                FOREIGN KEY (conversation_id) REFERENCES conversations(id)
            )
        """)
        self.conn.commit()

    # ---------- 原有事件操作 ----------
    def add_event(self, text, draft=None, tags=None, entities=None, emotion=None, metadata=None):
        timestamp = datetime.now().isoformat()
        cursor = self.conn.execute(
            "INSERT INTO events (text, draft, timestamp, tags, entities, emotion, raw_metadata) VALUES (?,?,?,?,?,?,?)",
            (text, draft or text, timestamp, json.dumps(tags or []),
             json.dumps(entities or []), emotion, json.dumps(metadata or {}))
        )
        self.conn.commit()
        return cursor.lastrowid

    def get_by_tags(self, tags: list, limit=20):
        if not tags:
            return []
        placeholders = " OR ".join(["tags LIKE ?" for _ in tags])
        params = [f"%{t}%" for t in tags]
        query = f"SELECT * FROM events WHERE {placeholders} ORDER BY timestamp DESC LIMIT ?"
        rows = self.conn.execute(query, params + [limit]).fetchall()
        return [dict(r) for r in rows]

    def search_by_keyword(self, keyword: str, limit=10):
        rows = self.conn.execute(
            "SELECT * FROM events WHERE text LIKE ? OR draft LIKE ? ORDER BY timestamp DESC LIMIT ?",
            (f"%{keyword}%", f"%{keyword}%", limit)
        ).fetchall()
        return [dict(r) for r in rows]

    def get_all(self, limit=100):
        return [dict(r) for r in self.conn.execute(
            "SELECT * FROM events ORDER BY timestamp DESC LIMIT ?", (limit,)).fetchall()]

    def get_event_by_id(self, event_id):
        row = self.conn.execute("SELECT * FROM events WHERE id = ?", (event_id,)).fetchone()
        return dict(row) if row else None

    def update_event(self, event_id, text=None, draft=None, tags=None, entities=None, emotion=None):
        fields = []
        values = []
        if text is not None:
            fields.append("text = ?"); values.append(text)
        if draft is not None:
            fields.append("draft = ?"); values.append(draft)
        if tags is not None:
            fields.append("tags = ?"); values.append(json.dumps(tags))
        if entities is not None:
            fields.append("entities = ?"); values.append(json.dumps(entities))
        if emotion is not None:
            fields.append("emotion = ?"); values.append(emotion)
        if not fields:
            return False
        values.append(event_id)
        self.conn.execute(f"UPDATE events SET {', '.join(fields)} WHERE id = ?", values)
        self.conn.commit()
        return True

    def delete_event(self, event_id):
        self.conn.execute("DELETE FROM events WHERE id = ?", (event_id,))
        self.conn.commit()

    # ---------- 会话操作 ----------
    def create_conversation(self, conv_id, title="新对话"):
        now = datetime.now().isoformat()
        self.conn.execute(
            "INSERT INTO conversations (id, title, created_at, updated_at) VALUES (?,?,?,?)",
            (conv_id, title, now, now)
        )
        self.conn.commit()

    def update_conversation_title(self, conv_id, title):
        self.conn.execute("UPDATE conversations SET title = ? WHERE id = ?", (title, conv_id))
        self.conn.commit()

    def update_conversation_time(self, conv_id):
        self.conn.execute(
            "UPDATE conversations SET updated_at = ? WHERE id = ?",
            (datetime.now().isoformat(), conv_id)
        )
        self.conn.commit()

    def get_conversations(self, limit=50):
        rows = self.conn.execute(
            "SELECT * FROM conversations ORDER BY updated_at DESC LIMIT ?", (limit,)
        ).fetchall()
        return [dict(r) for r in rows]

    def delete_conversation(self, conv_id):
        self.conn.execute("DELETE FROM messages WHERE conversation_id = ?", (conv_id,))
        self.conn.execute("DELETE FROM conversations WHERE id = ?", (conv_id,))
        self.conn.commit()

    def add_message(self, conv_id, role, content):
        now = datetime.now().isoformat()
        self.conn.execute(
            "INSERT INTO messages (conversation_id, role, content, timestamp) VALUES (?,?,?,?)",
            (conv_id, role, content, now)
        )
        self.update_conversation_time(conv_id)
        self.conn.commit()

    def get_messages(self, conv_id, limit=200):
        rows = self.conn.execute(
            "SELECT role, content, timestamp FROM messages WHERE conversation_id = ? ORDER BY timestamp ASC LIMIT ?",
            (conv_id, limit)
        ).fetchall()
        return [dict(r) for r in rows]