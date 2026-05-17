import sqlite3
from utils.auth import hash_password, verify_password

class UserDB:
    def __init__(self, db_path="users.db"):
        self.conn = sqlite3.connect(db_path, check_same_thread=False)
        self.conn.row_factory = sqlite3.Row
        self._init_db()

    def _init_db(self):
        self.conn.execute("""
            CREATE TABLE IF NOT EXISTS users (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                username TEXT UNIQUE NOT NULL,
                password_hash TEXT NOT NULL,
                created_at TEXT DEFAULT CURRENT_TIMESTAMP
            )
        """)
        self.conn.execute("""
            CREATE TABLE IF NOT EXISTS user_profile (
                user_id INTEGER PRIMARY KEY,
                ceremony_completed INTEGER DEFAULT 0,
                system_role TEXT DEFAULT '',
                avatar_name TEXT DEFAULT '',
                north_star TEXT DEFAULT '',
                ceremony_timestamp TEXT DEFAULT '',
                FOREIGN KEY (user_id) REFERENCES users(id)
            )
        """)
        self.conn.commit()
        self._migrate_add_llm_columns()

    def _migrate_add_llm_columns(self):
        cursor = self.conn.execute("PRAGMA table_info(users)")
        existing_columns = [row[1] for row in cursor.fetchall()]
        if 'llm_provider' not in existing_columns:
            self.conn.execute("ALTER TABLE users ADD COLUMN llm_provider TEXT DEFAULT 'deepseek'")
        if 'llm_api_key' not in existing_columns:
            self.conn.execute("ALTER TABLE users ADD COLUMN llm_api_key TEXT")
        if 'llm_api_base' not in existing_columns:
            self.conn.execute("ALTER TABLE users ADD COLUMN llm_api_base TEXT")
        self.conn.commit()

    def create_user(self, username: str, password: str) -> bool:
        try:
            hashed = hash_password(password)
            self.conn.execute(
                "INSERT INTO users (username, password_hash) VALUES (?, ?)",
                (username, hashed)
            )
            self.conn.commit()
            return True
        except sqlite3.IntegrityError:
            return False

    def authenticate(self, username: str, password: str):
        row = self.conn.execute(
            "SELECT id, username, password_hash FROM users WHERE username = ?",
            (username,)
        ).fetchone()
        if row and verify_password(password, row["password_hash"]):
            return dict(row)
        return None

    def get_user(self, user_id: int):
        row = self.conn.execute(
            "SELECT id, username FROM users WHERE id = ?", (user_id,)
        ).fetchone()
        return dict(row) if row else None

    # ---------- LLM 配置 ----------
    def update_llm_config(self, user_id: int, provider: str, api_key: str, api_base: str = None):
        self.conn.execute(
            "UPDATE users SET llm_provider = ?, llm_api_key = ?, llm_api_base = ? WHERE id = ?",
            (provider, api_key, api_base, user_id)
        )
        self.conn.commit()

    def get_llm_config(self, user_id: int):
        row = self.conn.execute(
            "SELECT llm_provider, llm_api_key, llm_api_base FROM users WHERE id = ?",
            (user_id,)
        ).fetchone()
        import os
        fallback_key = os.getenv("DEEPSEEK_API_KEY")
        if not row:
            return {"provider": "deepseek", "api_key": fallback_key, "api_base": None}
        return {
            "provider": row["llm_provider"],
            "api_key": row["llm_api_key"] or fallback_key,
            "api_base": row["llm_api_base"]
        }

    # ---------- 用户档案 / 开幕式 ----------
    def init_profile(self, user_id: int):
        row = self.conn.execute(
            "SELECT user_id FROM user_profile WHERE user_id = ?", (user_id,)
        ).fetchone()
        if not row:
            self.conn.execute(
                "INSERT INTO user_profile (user_id) VALUES (?)", (user_id,)
            )
            self.conn.commit()

    def get_profile(self, user_id: int):
        row = self.conn.execute(
            "SELECT * FROM user_profile WHERE user_id = ?", (user_id,)
        ).fetchone()
        if not row:
            return {"ceremony_completed": False}
        return dict(row)

    def save_ceremony(self, user_id: int, system_role: str, avatar_name: str, north_star: str):
        from datetime import datetime
        self.conn.execute(
            """UPDATE user_profile SET
                ceremony_completed = 1,
                system_role = ?,
                avatar_name = ?,
                north_star = ?,
                ceremony_timestamp = ?
            WHERE user_id = ?""",
            (system_role, avatar_name, north_star, datetime.now().isoformat(), user_id)
        )
        self.conn.commit()

    def update_avatar_name(self, user_id: int, avatar_name: str):
        self.conn.execute(
            "UPDATE user_profile SET avatar_name = ? WHERE user_id = ?",
            (avatar_name, user_id)
        )
        self.conn.commit()
        self.conn.commit()

    def is_ceremony_completed(self, user_id: int) -> bool:
        row = self.conn.execute(
            "SELECT ceremony_completed FROM user_profile WHERE user_id = ?", (user_id,)
        ).fetchone()
        return bool(row and row["ceremony_completed"])

    def save_personality_id(self, user_id: int, personality_id: str):
        """保存用户选择的人格 ID"""
        try:
            self.conn.execute(
                "ALTER TABLE user_profile ADD COLUMN personality_id TEXT DEFAULT 'xiaowu'"
            )
        except:
            pass  # 列已存在
        self.conn.execute(
            "UPDATE user_profile SET personality_id = ? WHERE user_id = ?",
            (personality_id, user_id)
        )
        self.conn.commit()
