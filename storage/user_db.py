import sqlite3
from utils.auth import hash_password, verify_password

class UserDB:
    def __init__(self, db_path="users.db"):
        self.conn = sqlite3.connect(db_path, check_same_thread=False)
        self.conn.row_factory = sqlite3.Row
        self._init_db()

    def _init_db(self):
        # 创建基础用户表（如果不存在）
        self.conn.execute("""
            CREATE TABLE IF NOT EXISTS users (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                username TEXT UNIQUE NOT NULL,
                password_hash TEXT NOT NULL,
                created_at TEXT DEFAULT CURRENT_TIMESTAMP
            )
        """)
        self.conn.commit()
        # 执行迁移：为已有表添加 LLM 配置列
        self._migrate_add_llm_columns()

    def _migrate_add_llm_columns(self):
        """检查并添加缺失的 LLM 配置列（用于从旧版本升级）"""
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
        if not row:
            return {"provider": "deepseek", "api_key": None, "api_base": None}
        return {
            "provider": row["llm_provider"],
            "api_key": row["llm_api_key"],
            "api_base": row["llm_api_base"]
        }