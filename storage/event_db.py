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
                episode_id TEXT,
                FOREIGN KEY (conversation_id) REFERENCES conversations(id)
            )
        """)
        try:
            self.conn.execute("ALTER TABLE messages ADD COLUMN episode_id TEXT DEFAULT ''")
        except:
            pass
        self.conn.execute("""
            CREATE TABLE IF NOT EXISTS budgets (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                category TEXT NOT NULL,
                monthly_limit REAL DEFAULT 0,
                spent REAL DEFAULT 0,
                month TEXT NOT NULL,
                created_at TEXT DEFAULT (datetime('now','localtime')),
                UNIQUE(category, month)
            )
        """)
        self.conn.execute("""
            CREATE TABLE IF NOT EXISTS knowledge_cards (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                source_event_id INTEGER,
                title TEXT NOT NULL,
                content TEXT NOT NULL,
                category TEXT DEFAULT '',
                related_entities TEXT DEFAULT '[]',
                review_count INTEGER DEFAULT 0,
                last_reviewed_at TEXT,
                created_at TEXT,
                fsrs_state TEXT DEFAULT '{}',
                parent_id INTEGER DEFAULT 0,
                FOREIGN KEY (source_event_id) REFERENCES events(id)
            )
        """)
        try: self.conn.execute("ALTER TABLE knowledge_cards ADD COLUMN fsrs_state TEXT DEFAULT '{}'")
        except: pass
        try: self.conn.execute("ALTER TABLE knowledge_cards ADD COLUMN parent_id INTEGER DEFAULT 0")
        except: pass
        try: self.conn.execute("ALTER TABLE knowledge_cards ADD COLUMN sort_order INTEGER DEFAULT 0")
        except: pass
        try: self.conn.execute("ALTER TABLE knowledge_cards ADD COLUMN is_folder INTEGER DEFAULT 0")
        except: pass
        self.conn.execute("""
            CREATE TABLE IF NOT EXISTS card_links (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                card_a_id INTEGER NOT NULL,
                card_b_id INTEGER NOT NULL,
                relation TEXT DEFAULT 'related',
                created_at TEXT DEFAULT (datetime('now','localtime')),
                FOREIGN KEY (card_a_id) REFERENCES knowledge_cards(id),
                FOREIGN KEY (card_b_id) REFERENCES knowledge_cards(id),
                UNIQUE(card_a_id, card_b_id)
            )
        """)
        self.conn.execute("""
            CREATE TABLE IF NOT EXISTS relation_persons (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                name TEXT NOT NULL,
                brief TEXT,
                sentiment TEXT DEFAULT 'neutral',
                relation_depth INTEGER DEFAULT 1,
                mention_count_total INTEGER DEFAULT 0,
                mention_count_last30 INTEGER DEFAULT 0,
                last_mentioned_at TEXT,
                milestones TEXT DEFAULT '[]',
                is_dormant INTEGER DEFAULT 0
            )
        """)
        self.conn.execute("""
            CREATE TABLE IF NOT EXISTS relation_interactions (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                person_id INTEGER NOT NULL,
                interaction_type TEXT DEFAULT 'chat',
                note TEXT DEFAULT '',
                interaction_date TEXT,
                created_at TEXT DEFAULT (datetime('now','localtime')),
                FOREIGN KEY (person_id) REFERENCES relation_persons(id)
            )
        """)
        try: self.conn.execute("ALTER TABLE relation_interactions ADD COLUMN created_at TEXT DEFAULT (datetime('now','localtime'))")
        except: pass
        try: self.conn.execute("ALTER TABLE relation_persons ADD COLUMN tags TEXT DEFAULT '[]'")
        except: pass
        try: self.conn.execute("ALTER TABLE relation_persons ADD COLUMN relation_level INTEGER DEFAULT 3")
        except: pass
        self.conn.execute("""
            CREATE TABLE IF NOT EXISTS relation_alerts (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                entity_id INTEGER,
                insight_type TEXT,
                content TEXT,
                is_dismissed INTEGER DEFAULT 0,
                created_at TEXT DEFAULT (datetime('now','localtime'))
            )
        """)
        self.conn.execute("""
            CREATE TABLE IF NOT EXISTS vocation_projects (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                title TEXT NOT NULL,
                description TEXT,
                status TEXT DEFAULT 'active',
                associated_field TEXT,
                milestone_count INTEGER DEFAULT 0,
                done_milestones INTEGER DEFAULT 0,
                started_at TEXT DEFAULT (datetime('now','localtime')),
                completed_at TEXT
            )
        """)
        self.conn.execute("""
            CREATE TABLE IF NOT EXISTS vocation_skills (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                name TEXT NOT NULL,
                level TEXT DEFAULT 'intermediate',
                last_practiced_at TEXT,
                related_projects TEXT DEFAULT '[]'
            )
        """)
        self.conn.execute("""
            CREATE TABLE IF NOT EXISTS vocation_milestones (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                title TEXT NOT NULL,
                date TEXT,
                project_id INTEGER,
                type TEXT DEFAULT 'project'
            )
        """)
        self.conn.execute("""
            CREATE TABLE IF NOT EXISTS aesthetic_media (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                title TEXT NOT NULL,
                type TEXT DEFAULT 'other',
                thought TEXT,
                rating REAL,
                created_at TEXT DEFAULT (datetime('now','localtime'))
            )
        """)
        self.conn.execute("""
            CREATE TABLE IF NOT EXISTS aesthetic_items (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                content TEXT NOT NULL,
                item_type TEXT DEFAULT 'inspire',
                created_at TEXT DEFAULT (datetime('now','localtime'))
            )
        """)
        self.conn.execute("""
            CREATE TABLE IF NOT EXISTS meta_reflections (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                title TEXT,
                type TEXT DEFAULT 'monthly',
                content TEXT,
                feedback TEXT,
                is_read INTEGER DEFAULT 1,
                created_at TEXT DEFAULT (datetime('now','localtime'))
            )
        """)
        self.conn.execute("""
            CREATE TABLE IF NOT EXISTS meta_chapters (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                title TEXT,
                reason TEXT,
                start_date TEXT DEFAULT (datetime('now','localtime')),
                end_date TEXT,
                is_current INTEGER DEFAULT 1
            )
        """)
        self.conn.execute("""
            CREATE TABLE IF NOT EXISTS meta_value_checks (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                check_type TEXT,
                detail TEXT,
                status TEXT DEFAULT 'triggered',
                user_response TEXT,
                created_at TEXT DEFAULT (datetime('now','localtime'))
            )
        """)
        self.conn.execute("""
            CREATE TABLE IF NOT EXISTS user_config (
                key TEXT PRIMARY KEY,
                value TEXT
            )
        """)
        self.conn.execute("""
            CREATE TABLE IF NOT EXISTS pending_tasks (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                agent TEXT DEFAULT '小悟',
                task_type TEXT DEFAULT 'research',
                query TEXT NOT NULL,
                context TEXT DEFAULT '',
                status TEXT DEFAULT 'pending',
                created_at TEXT DEFAULT (datetime('now','localtime')),
                completed_at TEXT
            )
        """)
        self.conn.execute("""
            CREATE TABLE IF NOT EXISTS knowledge_reviews (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                card_id INTEGER,
                reflection TEXT DEFAULT '',
                xp_earned INTEGER DEFAULT 0,
                reviewed_at TEXT,
                FOREIGN KEY (card_id) REFERENCES knowledge_cards(id)
            )
        """)
        self.conn.execute("""
            CREATE TABLE IF NOT EXISTS goals (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                user_id TEXT DEFAULT '',
                title TEXT NOT NULL,
                description TEXT DEFAULT '',
                type TEXT DEFAULT 'outcome',
                associated_dimension TEXT DEFAULT '',
                status TEXT DEFAULT 'active',
                target_date TEXT,
                created_at TEXT,
                completed_at TEXT,
                progress_note TEXT DEFAULT ''
            )
        """)
        try: self.conn.execute("ALTER TABLE goals ADD COLUMN parent_id INTEGER DEFAULT 0")
        except: pass
        self.conn.execute("""
            CREATE TABLE IF NOT EXISTS tasks (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                user_id TEXT DEFAULT '',
                goal_id INTEGER,
                type TEXT DEFAULT 'main',
                title TEXT NOT NULL,
                description TEXT DEFAULT '',
                associated_dimension TEXT DEFAULT '',
                xp_reward TEXT DEFAULT '{}',
                status TEXT DEFAULT 'active',
                deadline TEXT,
                recurrence TEXT DEFAULT '',
                generated_by TEXT DEFAULT 'user',
                ignore_count INTEGER DEFAULT 0,
                created_at TEXT,
                completed_at TEXT,
                FOREIGN KEY (goal_id) REFERENCES goals(id)
            )
        """)
        self.conn.execute("""
            CREATE TABLE IF NOT EXISTS summary_batches (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                conversation_id TEXT,
                mode TEXT DEFAULT 'unit',
                unit_start TEXT,
                unit_end TEXT,
                message_range_start INTEGER DEFAULT 0,
                message_range_end INTEGER DEFAULT 0,
                status TEXT DEFAULT 'completed',
                created_at TEXT
            )
        """)
        try: self.conn.execute("ALTER TABLE events ADD COLUMN dimension_tags TEXT DEFAULT '[]'")
        except: pass
        try: self.conn.execute("ALTER TABLE events ADD COLUMN sub_tags TEXT DEFAULT '[]'")
        except: pass
        try: self.conn.execute("ALTER TABLE events ADD COLUMN summary_batch_id INTEGER DEFAULT 0")
        except: pass
        try: self.conn.execute("ALTER TABLE events ADD COLUMN source_text TEXT DEFAULT ''")
        except: pass
        try: self.conn.execute("ALTER TABLE events ADD COLUMN source_dim TEXT DEFAULT 'global'")
        except: pass
        self._create_wealth_tables()
        self._create_health_tables()
        self._create_creativity_tables()
        self._create_mission_tables()
        self._create_milestone_tables()
        self._ensure_wiki_tables()
        self._migrate_dimension_tags()
        self.conn.commit()

    def _create_wealth_tables(self):
        self.conn.execute("""
            CREATE TABLE IF NOT EXISTS wealth_assets (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                name TEXT NOT NULL,
                type TEXT DEFAULT '现金',
                amount REAL DEFAULT 0,
                note TEXT DEFAULT '',
                created_at TEXT,
                updated_at TEXT
            )
        """)
        self.conn.execute("""
            CREATE TABLE IF NOT EXISTS wealth_transactions (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                type TEXT NOT NULL,
                amount REAL NOT NULL,
                currency TEXT DEFAULT 'CNY',
                category TEXT DEFAULT '其他',
                item TEXT DEFAULT '',
                emotion TEXT DEFAULT '',
                is_impulsive INTEGER DEFAULT 0,
                note TEXT DEFAULT '',
                tx_date TEXT,
                source_event_id INTEGER,
                created_at TEXT
            )
        """)
        try: self.conn.execute("ALTER TABLE wealth_transactions ADD COLUMN currency TEXT DEFAULT 'CNY'")
        except: pass
        try: self.conn.execute("ALTER TABLE wealth_transactions ADD COLUMN emotion TEXT DEFAULT ''")
        except: pass
        try: self.conn.execute("ALTER TABLE wealth_transactions ADD COLUMN is_impulsive INTEGER DEFAULT 0")
        except: pass
        try: self.conn.execute("ALTER TABLE wealth_transactions ADD COLUMN source_event_id INTEGER")
        except: pass

    def _create_health_tables(self):
        self.conn.execute("""
            CREATE TABLE IF NOT EXISTS health_logs (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                category TEXT NOT NULL,
                subcategory TEXT DEFAULT '',
                value REAL NOT NULL,
                unit TEXT DEFAULT '',
                quality TEXT DEFAULT '',
                note TEXT DEFAULT '',
                log_date TEXT NOT NULL,
                log_time TEXT DEFAULT '',
                source TEXT DEFAULT 'chat',
                created_at TEXT DEFAULT (datetime('now','localtime')),
                updated_at TEXT DEFAULT (datetime('now','localtime'))
            )
        """)
        try:
            self.conn.execute("ALTER TABLE health_logs ADD COLUMN subcategory TEXT DEFAULT ''")
        except: pass
        try:
            self.conn.execute("ALTER TABLE health_logs ADD COLUMN unit TEXT DEFAULT ''") 
        except: pass
        try:
            self.conn.execute("ALTER TABLE health_logs ADD COLUMN quality TEXT DEFAULT ''")
        except: pass
        try:
            self.conn.execute("ALTER TABLE health_logs ADD COLUMN log_time TEXT DEFAULT ''")
        except: pass
        try:
            self.conn.execute("ALTER TABLE health_logs ADD COLUMN source TEXT DEFAULT 'chat'")
        except: pass
        try:
            self.conn.execute("ALTER TABLE health_logs ADD COLUMN updated_at TEXT DEFAULT (datetime('now','localtime'))")
        except: pass

    def _create_creativity_tables(self):
        self.conn.execute("""
            CREATE TABLE IF NOT EXISTS creativity_logs (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                title TEXT NOT NULL,
                content TEXT DEFAULT '',
                category TEXT DEFAULT 'idea',
                tags TEXT DEFAULT '[]',
                status TEXT DEFAULT 'active',
                created_at TEXT
            )
        """)

    def _create_mission_tables(self):
        self.conn.execute("""
            CREATE TABLE IF NOT EXISTS mission_logs (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                title TEXT NOT NULL,
                content TEXT DEFAULT '',
                category TEXT DEFAULT 'project',
                priority TEXT DEFAULT 'medium',
                status TEXT DEFAULT 'active',
                deadline TEXT,
                progress INTEGER DEFAULT 0,
                created_at TEXT
            )
        """)

    def _create_milestone_tables(self):
        self.conn.execute("""
            CREATE TABLE IF NOT EXISTS life_milestones (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                title TEXT NOT NULL,
                description TEXT DEFAULT '',
                milestone_date TEXT NOT NULL,
                emoji TEXT DEFAULT '📌',
                cover_color TEXT DEFAULT '#7c3aed',
                dimension_tags TEXT DEFAULT '[]',
                linked_events TEXT DEFAULT '[]',
                is_ai_generated INTEGER DEFAULT 0,
                is_confirmed INTEGER DEFAULT 1,
                significance INTEGER DEFAULT 3,
                created_at TEXT DEFAULT (datetime('now','localtime')),
                updated_at TEXT DEFAULT (datetime('now','localtime'))
            )
        """)
        self.conn.execute("""
            CREATE TABLE IF NOT EXISTS life_chapters (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                title TEXT NOT NULL,
                description TEXT DEFAULT '',
                cover_emoji TEXT DEFAULT '📖',
                start_date TEXT NOT NULL,
                end_date TEXT,
                narrative_text TEXT DEFAULT '',
                keywords TEXT DEFAULT '[]',
                sort_order INTEGER DEFAULT 0,
                is_current INTEGER DEFAULT 0,
                ai_generated INTEGER DEFAULT 0,
                created_at TEXT DEFAULT (datetime('now','localtime')),
                updated_at TEXT DEFAULT (datetime('now','localtime'))
            )
        """)
        self.conn.execute("""
            CREATE TABLE IF NOT EXISTS chapter_milestones (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                chapter_id INTEGER NOT NULL,
                milestone_id INTEGER NOT NULL,
                sort_order INTEGER DEFAULT 0,
                FOREIGN KEY (chapter_id) REFERENCES life_chapters(id) ON DELETE CASCADE,
                FOREIGN KEY (milestone_id) REFERENCES life_milestones(id) ON DELETE CASCADE,
                UNIQUE(chapter_id, milestone_id)
            )
        """)
        self.conn.execute("""
            CREATE TABLE IF NOT EXISTS kv_store (
                key TEXT PRIMARY KEY,
                value TEXT DEFAULT ''
            )
        """)
        self.conn.execute("""
            CREATE TABLE IF NOT EXISTS profile_history (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                timestamp TEXT DEFAULT (datetime('now','localtime')),
                profile_text TEXT,
                source TEXT DEFAULT ''
            )
        """)
        try:
            self.conn.execute("ALTER TABLE kv_store ADD COLUMN updated_at TEXT DEFAULT (datetime('now','localtime'))")
        except:
            pass
        self.conn.execute("""
            CREATE TABLE IF NOT EXISTS consolidation_log (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                level TEXT DEFAULT '',
                timestamp TEXT DEFAULT (datetime('now','localtime')),
                summary TEXT DEFAULT ''
            )
        """)
        self.conn.execute("""
            CREATE TABLE IF NOT EXISTS liked_replies (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                message_id INTEGER UNIQUE,
                conversation_id TEXT,
                user_msg TEXT,
                reply_text TEXT,
                personality_id TEXT,
                memory_used TEXT,
                liked_at TEXT DEFAULT (datetime('now','localtime'))
            )
        """)

    def add_like(self, message_id, conversation_id, user_msg, reply_text, personality_id="", memory_used=""):
        cur = self.conn.execute(
            "INSERT OR REPLACE INTO liked_replies (message_id, conversation_id, user_msg, reply_text, personality_id, memory_used, liked_at) VALUES (?,?,?,?,?,?,datetime('now','localtime'))",
            (message_id, conversation_id, user_msg[:500], reply_text[:2000], personality_id, memory_used[:500])
        )
        self.conn.commit()
        return cur.lastrowid

    def remove_like(self, message_id):
        self.conn.execute("DELETE FROM liked_replies WHERE message_id=?", (message_id,))
        self.conn.commit()

    def get_liked_replies(self, limit=20):
        rows = self.conn.execute(
            "SELECT * FROM liked_replies ORDER BY liked_at DESC LIMIT ?", (limit,)
        ).fetchall()
        return [dict(r) for r in rows]

    def is_liked(self, message_id):
        row = self.conn.execute(
            "SELECT 1 FROM liked_replies WHERE message_id=?", (message_id,)
        ).fetchone()
        return row is not None

    # ==================== LLM Wiki 系统表 ====================
    def _ensure_wiki_tables(self):
        self.conn.execute("""
            CREATE TABLE IF NOT EXISTS raw_sources (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                type TEXT DEFAULT 'note',  -- url/pdf/note/chat/clip
                content TEXT DEFAULT '',
                source_url TEXT DEFAULT '',
                title TEXT DEFAULT '',
                created_at TEXT DEFAULT (datetime('now','localtime'))
            )
        """)
        self.conn.execute("""
            CREATE TABLE IF NOT EXISTS wiki_pages (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                title TEXT UNIQUE NOT NULL,
                status TEXT DEFAULT 'draft',  -- draft/confirmed
                created_at TEXT DEFAULT (datetime('now','localtime')),
                updated_at TEXT DEFAULT (datetime('now','localtime'))
            )
        """)
        self.conn.execute("""
            CREATE TABLE IF NOT EXISTS wiki_blocks (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                page_id INTEGER NOT NULL,
                content TEXT DEFAULT '',
                sort_order INTEGER DEFAULT 0,
                status TEXT DEFAULT 'active',  -- active/outdated/merged/pending_change
                change_reason TEXT DEFAULT '',
                created_at TEXT DEFAULT (datetime('now','localtime')),
                confirmed_at TEXT,
                FOREIGN KEY (page_id) REFERENCES wiki_pages(id)
            )
        """)
        self.conn.execute("""
            CREATE TABLE IF NOT EXISTS source_links (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                block_id INTEGER NOT NULL,
                raw_source_id INTEGER NOT NULL,
                fragment TEXT DEFAULT '',
                FOREIGN KEY (block_id) REFERENCES wiki_blocks(id),
                FOREIGN KEY (raw_source_id) REFERENCES raw_sources(id)
            )
        """)
        self.conn.execute("""
            CREATE TABLE IF NOT EXISTS ingest_log (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                raw_source_ids TEXT DEFAULT '[]',
                analysis_report TEXT DEFAULT '',
                proposals TEXT DEFAULT '[]',
                action_taken TEXT DEFAULT '',
                status TEXT DEFAULT 'pending',  -- pending/confirmed/denied
                created_at TEXT DEFAULT (datetime('now','localtime')),
                confirmed_at TEXT
            )
        """)
        self.conn.execute("""
            CREATE TABLE IF NOT EXISTS wiki_links (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                source_page_id INTEGER NOT NULL,
                target_title TEXT NOT NULL,
                target_page_id INTEGER,
                status TEXT DEFAULT 'pending',
                created_at TEXT DEFAULT (datetime('now','localtime')),
                FOREIGN KEY (source_page_id) REFERENCES wiki_pages(id)
            )
        """)
        try:
            self.conn.execute("ALTER TABLE raw_sources ADD COLUMN folder TEXT DEFAULT ''")
        except:
            pass
        try:
            self.conn.execute("ALTER TABLE raw_sources ADD COLUMN knowledge_type TEXT DEFAULT ''")
        except:
            pass
        try:
            self.conn.execute("ALTER TABLE raw_sources ADD COLUMN extract_status TEXT DEFAULT 'ok'")
        except:
            pass
        try:
            self.conn.execute("ALTER TABLE raw_sources ADD COLUMN extract_error TEXT DEFAULT ''")
        except:
            pass
        self.conn.execute("""
            CREATE TABLE IF NOT EXISTS steward_schema (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                key TEXT UNIQUE NOT NULL,
                value TEXT DEFAULT ''
            )
        """)
        # Schema 默认值
        try:
            self.conn.execute(
                "INSERT INTO steward_schema(key,value) VALUES('style','practical')"
            )
        except:
            pass
        try:
            self.conn.execute(
                "INSERT INTO steward_schema(key,value) VALUES('frequency','weekly')"
            )
        except:
            pass
        self.conn.commit()

    # Raw sources
    def add_raw_source(self, type, content, source_url="", title="", knowledge_type=""):
        cur = self.conn.execute(
            "INSERT INTO raw_sources(type,content,source_url,title,knowledge_type) VALUES(?,?,?,?,?)",
            (type, content[:50000], source_url, title[:200], knowledge_type)
        )
        self.conn.commit()
        return cur.lastrowid

    def get_raw_sources(self, limit=50, offset=0):
        rows = self.conn.execute(
            "SELECT * FROM raw_sources ORDER BY created_at DESC LIMIT ? OFFSET ?",
            (limit, offset)
        ).fetchall()
        return [dict(r) for r in rows]

    def get_raw_source(self, src_id):
        row = self.conn.execute("SELECT * FROM raw_sources WHERE id=?", (src_id,)).fetchone()
        return dict(row) if row else None

    # Wiki pages
    def upsert_wiki_page(self, title, status="draft"):
        existing = self.conn.execute("SELECT id FROM wiki_pages WHERE title=?", (title,)).fetchone()
        if existing:
            self.conn.execute(
                "UPDATE wiki_pages SET updated_at=datetime('now','localtime'), status=? WHERE id=?",
                (status, existing[0])
            )
            self.conn.commit()
            return existing[0]
        cur = self.conn.execute(
            "INSERT INTO wiki_pages(title,status) VALUES(?,?)", (title, status)
        )
        self.conn.commit()
        return cur.lastrowid

    def get_wiki_pages(self, status=None):
        if status:
            rows = self.conn.execute(
                "SELECT * FROM wiki_pages WHERE status=? ORDER BY updated_at DESC", (status,)
            ).fetchall()
        else:
            rows = self.conn.execute(
                "SELECT * FROM wiki_pages ORDER BY updated_at DESC"
            ).fetchall()
        return [dict(r) for r in rows]

    def get_wiki_page(self, page_id):
        row = self.conn.execute("SELECT * FROM wiki_pages WHERE id=?", (page_id,)).fetchone()
        return dict(row) if row else None

    def get_wiki_page_by_title(self, title):
        row = self.conn.execute("SELECT * FROM wiki_pages WHERE title=?", (title,)).fetchone()
        return dict(row) if row else None

    # Wiki blocks
    def add_wiki_block(self, page_id, content, sort_order=0, status="active"):
        cur = self.conn.execute(
            "INSERT INTO wiki_blocks(page_id,content,sort_order,status) VALUES(?,?,?,?)",
            (page_id, content[:20000], sort_order, status)
        )
        self.conn.commit()
        return cur.lastrowid

    def get_wiki_blocks(self, page_id):
        rows = self.conn.execute(
            "SELECT * FROM wiki_blocks WHERE page_id=? ORDER BY sort_order", (page_id,)
        ).fetchall()
        return [dict(r) for r in rows]

    def propose_block_change(self, block_id, new_content, reason):
        """识别君提议修改 Block：标记为待确认 + 存修改理由 + 新内容"""
        self.conn.execute(
            "UPDATE wiki_blocks SET status='pending_change', change_reason=?, "
            "content = content || ? WHERE id=?",
            (reason, f"\n\n[🔄 识君建议修改为：{new_content[:500]}]", block_id)
        )
        self.conn.commit()

    def confirm_block(self, block_id):
        """确认 Block：去除变更建议标记，状态回 active"""
        self.conn.execute(
            "UPDATE wiki_blocks SET status='active', change_reason='', "
            "confirmed_at=datetime('now','localtime') WHERE id=?",
            (block_id,)
        )
        self.conn.commit()

    def reject_block_change(self, block_id, original_content):
        """拒绝修改：恢复原内容"""
        self.conn.execute(
            "UPDATE wiki_blocks SET status='active', content=?, change_reason='' WHERE id=?",
            (original_content, block_id)
        )
        self.conn.commit()

    # Source links
    def link_block_to_source(self, block_id, raw_source_id, fragment=""):
        self.conn.execute(
            "INSERT INTO source_links(block_id,raw_source_id,fragment) VALUES(?,?,?)",
            (block_id, raw_source_id, fragment[:500])
        )
        self.conn.commit()

    def get_sources_for_block(self, block_id):
        rows = self.conn.execute(
            "SELECT rs.*, sl.fragment FROM raw_sources rs "
            "JOIN source_links sl ON rs.id = sl.raw_source_id "
            "WHERE sl.block_id=?", (block_id,)
        ).fetchall()
        return [dict(r) for r in rows]

    # Ingest log
    def add_ingest_log(self, raw_source_ids, analysis_report="", proposals="[]"):
        cur = self.conn.execute(
            "INSERT INTO ingest_log(raw_source_ids,analysis_report,proposals) VALUES(?,?,?)",
            (json.dumps(raw_source_ids), analysis_report, json.dumps(proposals))
        )
        self.conn.commit()
        return cur.lastrowid

    def get_pending_ingests(self):
        rows = self.conn.execute(
            "SELECT * FROM ingest_log WHERE status='pending' ORDER BY created_at DESC"
        ).fetchall()
        return [dict(r) for r in rows]

    def confirm_ingest(self, ingest_id):
        self.conn.execute(
            "UPDATE ingest_log SET status='confirmed', confirmed_at=datetime('now','localtime') WHERE id=?",
            (ingest_id,)
        )
        # 同时标记所有相关 wiki 页面为 confirmed
        self.conn.execute(
            "UPDATE wiki_pages SET status='confirmed', updated_at=datetime('now','localtime')"
        )
        self.conn.commit()

    def deny_ingest(self, ingest_id):
        self.conn.execute(
            "UPDATE ingest_log SET status='denied', confirmed_at=datetime('now','localtime') WHERE id=?",
            (ingest_id,)
        )
        self.conn.commit()

    # Schema
    def get_schema(self, key):
        row = self.conn.execute(
            "SELECT value FROM steward_schema WHERE key=?", (key,)
        ).fetchone()
        return row["value"] if row else ""

    def set_schema(self, key, value):
        self.conn.execute(
            "INSERT OR REPLACE INTO steward_schema(key,value) VALUES(?,?)", (key, value)
        )
        self.conn.commit()

    def get_all_schema(self):
        rows = self.conn.execute("SELECT key, value FROM steward_schema").fetchall()
        return {r["key"]: r["value"] for r in rows}

    # Wiki links
    def add_wiki_links(self, source_page_id, target_titles):
        import re
        for title in target_titles:
            title = title.strip()
            if not title: continue
            existing = self.conn.execute(
                "SELECT id FROM wiki_pages WHERE title=?", (title,)
            ).fetchone()
            target_id = existing[0] if existing else None
            status = 'linked' if target_id else 'pending'
            # Dedup
            dup = self.conn.execute(
                "SELECT id FROM wiki_links WHERE source_page_id=? AND target_title=?",
                (source_page_id, title)
            ).fetchone()
            if not dup:
                self.conn.execute(
                    "INSERT INTO wiki_links(source_page_id,target_title,target_page_id,status) VALUES(?,?,?,?)",
                    (source_page_id, title, target_id, status)
                )
        self.conn.commit()

    def resolve_pending_links(self, page_title, page_id):
        """当新 wiki 页面创建时，回填所有指向它的 pending 链接"""
        self.conn.execute(
            "UPDATE wiki_links SET target_page_id=?, status='linked' WHERE target_title=? AND status='pending'",
            (page_id, page_title)
        )
        self.conn.commit()

    def get_page_links(self, page_id):
        """获取页面发出的链接"""
        rows = self.conn.execute(
            "SELECT * FROM wiki_links WHERE source_page_id=?", (page_id,)
        ).fetchall()
        return [dict(r) for r in rows]

    def get_backlinks(self, page_id):
        """获取指向这个页面的反向链接"""
        page = self.conn.execute("SELECT title FROM wiki_pages WHERE id=?", (page_id,)).fetchone()
        if not page: return []
        rows = self.conn.execute(
            "SELECT wl.*, wp.title as source_title FROM wiki_links wl "
            "JOIN wiki_pages wp ON wl.source_page_id = wp.id "
            "WHERE wl.target_page_id=? OR wl.target_title=?",
            (page_id, page["title"])
        ).fetchall()
        return [dict(r) for r in rows]

    # Folder management
    def get_raw_folders(self):
        rows = self.conn.execute(
            "SELECT DISTINCT folder FROM raw_sources WHERE folder != '' ORDER BY folder"
        ).fetchall()
        return [r[0] for r in rows]

    def set_raw_folder(self, src_id, folder):
        self.conn.execute("UPDATE raw_sources SET folder=? WHERE id=?", (folder, src_id))
        self.conn.commit()

    def delete_folder(self, folder):
        self.conn.execute("UPDATE raw_sources SET folder='' WHERE folder=?", (folder,))
        self.conn.commit()

    def _migrate_dimension_tags(self):
        try:
            events = self.conn.execute(
                "SELECT id, dimension_tags, sub_tags, tags FROM events WHERE dimension_tags LIKE '%\\\\u%' OR sub_tags LIKE '%\\\\u%' OR tags LIKE '%\\\\u%'"
            ).fetchall()
            for ev in events:
                updates = []
                vals = []
                for col in ['dimension_tags', 'sub_tags', 'tags']:
                    val = ev[col]
                    if val and '\\u' in val:
                        try:
                            parsed = json.loads(val)
                            new_val = json.dumps(parsed, ensure_ascii=False)
                            if new_val != val:
                                updates.append(f"{col} = ?")
                                vals.append(new_val)
                        except:
                            pass
                if updates:
                    vals.append(ev['id'])
                    self.conn.execute(
                        f"UPDATE events SET {', '.join(updates)} WHERE id = ?",
                        vals
                    )
            if events:
                self.conn.commit()
        except Exception as e:
            logger = __import__('logging').getLogger(__name__)
            logger.debug(f"dimension_tags migration: {e}")

    def get_config(self, key, default=None):
        row = self.conn.execute("SELECT value FROM user_config WHERE key = ?", (key,)).fetchone()
        if not row: return default
        try: return json.loads(row["value"])
        except: return row["value"]

    def set_config(self, key, value):
        v = json.dumps(value) if not isinstance(value, str) else value
        self.conn.execute(
            "INSERT OR REPLACE INTO user_config (key, value) VALUES (?, ?)", (key, v)
        )
        self.conn.commit()

    def get_memory_summary_config(self):
        return {
            "mode": self.get_config("summary_mode", "unit"),
            "unit_duration_minutes": self.get_config("summary_unit_minutes", 1440),
            "inactivity_wait_minutes": self.get_config("summary_inactivity_minutes", 30),
            "last_summary_at": self.get_config("summary_last_at", ""),
            "unit_start_at": self.get_config("summary_unit_start", ""),
            "conversation_id": self.get_config("summary_conv_id", ""),
            "last_message_at": self.get_config("summary_last_msg_at", ""),
            "health_last_message_at": self.get_config("health_last_msg_at", ""),
            "health_last_summary_at": self.get_config("health_last_summary_at", ""),
            "health_unit_start_at": self.get_config("health_unit_start_at", ""),
            "knowledge_last_message_at": self.get_config("knowledge_last_msg_at", ""),
            "knowledge_last_summary_at": self.get_config("knowledge_last_summary_at", ""),
            "knowledge_unit_start_at": self.get_config("knowledge_unit_start_at", ""),
            "relations_last_message_at": self.get_config("relations_last_msg_at", ""),
            "relations_last_summary_at": self.get_config("relations_last_summary_at", ""),
            "mission_last_message_at": self.get_config("mission_last_msg_at", ""),
            "mission_last_summary_at": self.get_config("mission_last_summary_at", ""),
            "creativity_last_message_at": self.get_config("creativity_last_msg_at", ""),
            "creativity_last_summary_at": self.get_config("creativity_last_summary_at", "")
        }

    def set_memory_summary_config(self, config):
        key_map = {
            "mode": "summary_mode",
            "unit_duration_minutes": "summary_unit_minutes",
            "inactivity_wait_minutes": "summary_inactivity_minutes",
            "last_summary_at": "summary_last_at",
            "unit_start_at": "summary_unit_start",
            "conversation_id": "summary_conv_id",
            "last_message_at": "summary_last_msg_at",
            "health_last_message_at": "health_last_msg_at",
            "health_last_summary_at": "health_last_summary_at",
            "health_unit_start_at": "health_unit_start_at",
            "knowledge_last_message_at": "knowledge_last_msg_at",
            "knowledge_last_summary_at": "knowledge_last_summary_at",
            "knowledge_unit_start_at": "knowledge_unit_start_at",
            "relations_last_message_at": "relations_last_msg_at",
            "relations_last_summary_at": "relations_last_summary_at",
            "mission_last_message_at": "mission_last_msg_at",
            "mission_last_summary_at": "mission_last_summary_at",
            "creativity_last_message_at": "creativity_last_msg_at",
            "creativity_last_summary_at": "creativity_last_summary_at"
        }
        for k, v in config.items():
            if k in key_map:
                self.set_config(key_map[k], v)

    def add_summary_batch(self, conversation_id, mode, unit_start, unit_end,
                          msg_start=0, msg_end=0):
        now = datetime.now().isoformat()
        c = self.conn.execute(
            "INSERT INTO summary_batches (conversation_id, mode, unit_start, unit_end, message_range_start, message_range_end, status, created_at) VALUES (?,?,?,?,?,?,?,?)",
            (conversation_id, mode, unit_start, unit_end, msg_start, msg_end, "completed", now)
        )
        self.conn.commit()
        return c.lastrowid

    def get_events_by_dimension(self, dimension, limit=50, offset=0):
        rows = self.conn.execute(
            "SELECT * FROM events WHERE dimension_tags LIKE ? ORDER BY timestamp DESC LIMIT ? OFFSET ?",
            (f"%{dimension}%", limit, offset)
        ).fetchall()
        return [dict(r) for r in rows]

    # ============ 财富资产 CRUD ============
    def get_assets(self):
        rows = self.conn.execute("SELECT * FROM wealth_assets ORDER BY id ASC").fetchall()
        return [dict(r) for r in rows]

    def get_asset_total(self):
        """总资产 = 各类资产之和（贷款/负债按负数计算，收入/支出通过自动调整资产来体现变化）"""
        row = self.conn.execute(
            "SELECT COALESCE(SUM(CASE WHEN type='贷款' OR type LIKE '%贷款' OR type LIKE '%贷' OR type='负债' THEN -amount ELSE amount END),0) FROM wealth_assets"
        ).fetchone()
        return row[0] if row else 0

    def adjust_default_asset(self, delta, source_text=""):
        """根据交易变化自动调整默认资产"""
        assets = self.get_assets()
        default_asset = None
        for a in assets:
            if a['type'] in ('现金', '储蓄', '流动资产'):
                default_asset = a
                break
        if not default_asset and assets:
            default_asset = assets[0]
        if default_asset:
            new_amount = default_asset['amount'] + delta
            self.update_asset(default_asset['id'], amount=new_amount)
            return default_asset['name'], new_amount
        elif delta > 0:
            self.add_asset('流动资产', '现金', delta)
            return '流动资产', delta
        return None, None

    def add_asset(self, name, asset_type, amount, note=""):
        now = datetime.now().isoformat()
        cursor = self.conn.execute(
            "INSERT INTO wealth_assets (name, type, amount, note, created_at, updated_at) VALUES (?,?,?,?,?,?)",
            (name, asset_type, amount, note, now, now)
        )
        self.conn.commit()
        return cursor.lastrowid

    def update_asset(self, asset_id, name=None, asset_type=None, amount=None, note=None):
        now = datetime.now().isoformat()
        fields = []; params = []
        if name is not None: fields.append("name=?"); params.append(name)
        if asset_type is not None: fields.append("type=?"); params.append(asset_type)
        if amount is not None: fields.append("amount=?"); params.append(amount)
        if note is not None: fields.append("note=?"); params.append(note)
        fields.append("updated_at=?"); params.append(now)
        params.append(asset_id)
        self.conn.execute(f"UPDATE wealth_assets SET {', '.join(fields)} WHERE id=?", params)
        self.conn.commit()

    def delete_asset(self, asset_id):
        self.conn.execute("DELETE FROM wealth_assets WHERE id=?", (asset_id,))
        self.conn.commit()

    # ============ 财富交易 CRUD (wealth_transactions 表) ============
    def add_wealth_transaction(self, tx_type, amount, category="其他", item="", note="", tx_date=None):
        now = datetime.now().isoformat()
        cursor = self.conn.execute(
            "INSERT INTO wealth_transactions (type, amount, category, item, note, tx_date, created_at) VALUES (?,?,?,?,?,?,?)",
            (tx_type, amount, category, item, note, tx_date or now[:10], now)
        )
        self.conn.commit()
        return cursor.lastrowid

    def get_wealth_transactions(self, limit=50, month=None, year=None, day=None):
        conditions = []
        params = []
        if year:
            conditions.append("tx_date LIKE ?")
            params.append(f"{year}-%")
        if month:
            conditions.append("tx_date LIKE ?")
            params.append(f"{month}%")
        if day:
            conditions.append("tx_date LIKE ?")
            params.append(f"%{day}")
        where = (" WHERE " + " AND ".join(conditions)) if conditions else ""
        params.append(limit)
        rows = self.conn.execute(
            f"SELECT * FROM wealth_transactions{where} ORDER BY tx_date DESC, id DESC LIMIT ?",
            params
        ).fetchall()
        return [dict(r) for r in rows]

    def get_wealth_filter_options(self):
        """返回可用的年/月/日选项"""
        all_dates = self.conn.execute(
            "SELECT DISTINCT tx_date FROM wealth_transactions ORDER BY tx_date DESC"
        ).fetchall()
        years = sorted(set(d["tx_date"][:4] for d in all_dates if d["tx_date"]), reverse=True)
        months = sorted(set(d["tx_date"][:7] for d in all_dates if d["tx_date"]), reverse=True)
        days = sorted(set(d["tx_date"] for d in all_dates if d["tx_date"]), reverse=True)
        return {"years": years, "months": months, "days": days}

    def get_wealth_month_summary(self, month):
        rows = self.conn.execute(
            "SELECT type, COALESCE(SUM(amount),0) AS total FROM wealth_transactions WHERE tx_date LIKE ? GROUP BY type",
            (f"{month}%",)
        ).fetchall()
        result = {"income": 0, "outcome": 0}
        for r in rows:
            result[r["type"]] = r["total"]
        return result

    def delete_wealth_transaction(self, tx_id):
        self.conn.execute("DELETE FROM wealth_transactions WHERE id=?", (tx_id,))
        self.conn.commit()

    def get_wealth_transaction_by_id(self, tx_id):
        row = self.conn.execute(
            "SELECT * FROM wealth_transactions WHERE id=?", (tx_id,)
        ).fetchone()
        return dict(row) if row else None

    def get_events_since(self, since_timestamp, limit=200):
        rows = self.conn.execute(
            "SELECT * FROM events WHERE timestamp >= ? ORDER BY timestamp DESC LIMIT ?",
            (since_timestamp, limit)
        ).fetchall()
        return [dict(r) for r in rows]

    # ---------- 原有事件操作 ----------
    def add_event(self, text, draft=None, tags=None, entities=None, emotion=None, metadata=None,
                  dimension_tags=None, sub_tags=None, summary_batch_id=0, source_text="", source_dim="global"):
        timestamp = datetime.now().isoformat()
        cursor = self.conn.execute(
            "INSERT INTO events (text, draft, timestamp, tags, entities, emotion, raw_metadata, dimension_tags, sub_tags, summary_batch_id, source_text, source_dim) VALUES (?,?,?,?,?,?,?,?,?,?,?,?)",
            (text, draft or text, timestamp,
             json.dumps(tags or [], ensure_ascii=False),
             json.dumps(entities or [], ensure_ascii=False),
             emotion,
             json.dumps(metadata or {}, ensure_ascii=False),
             json.dumps(dimension_tags or [], ensure_ascii=False),
             json.dumps(sub_tags or [], ensure_ascii=False),
             summary_batch_id,
             source_text or "",
             source_dim)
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

    def set_budget(self, category, monthly_limit, month):
        existing = self.conn.execute(
            "SELECT id FROM budgets WHERE category = ? AND month = ?", (category, month)
        ).fetchone()
        if existing:
            self.conn.execute(
                "UPDATE budgets SET monthly_limit = ? WHERE id = ?", (monthly_limit, existing[0])
            )
        else:
            self.conn.execute(
                "INSERT INTO budgets (category, monthly_limit, spent, month) VALUES (?, ?, 0, ?)",
                (category, monthly_limit, month)
            )
        self.conn.commit()

    def get_budgets(self, month):
        rows = self.conn.execute(
            "SELECT * FROM budgets WHERE month = ?", (month,)
        ).fetchall()
        return [dict(r) for r in rows]

    def update_budget_spent(self, category, month, amount):
        existing = self.conn.execute(
            "SELECT id, spent FROM budgets WHERE category = ? AND month = ?", (category, month)
        ).fetchone()
        if existing:
            self.conn.execute(
                "UPDATE budgets SET spent = spent + ? WHERE id = ?", (amount, existing[0])
            )
            self.conn.commit()

    def get_emotion_stats(self, days=30):
        from datetime import datetime, timedelta
        cutoff = (datetime.now() - timedelta(days=days)).isoformat()
        rows = self.conn.execute(
            "SELECT emotion, COUNT(*) as cnt FROM events WHERE timestamp >= ? AND emotion != '' GROUP BY emotion ORDER BY cnt DESC",
            (cutoff,)
        ).fetchall()
        return [{"emotion": r["emotion"], "count": r["cnt"]} for r in rows]

    def search_by_keyword(self, keyword: str, limit=10):
        rows = self.conn.execute(
            "SELECT * FROM events WHERE text LIKE ? OR draft LIKE ? ORDER BY timestamp DESC LIMIT ?",
            (f"%{keyword}%", f"%{keyword}%", limit)
        ).fetchall()
        return [dict(r) for r in rows]

    def get_all(self, limit=100):
        return [dict(r) for r in self.conn.execute(
            "SELECT * FROM events ORDER BY timestamp DESC LIMIT ?", (limit,)).fetchall()]

    def get_events(self, limit=50, offset=0):
        return [dict(r) for r in self.conn.execute(
            "SELECT * FROM events ORDER BY timestamp DESC LIMIT ? OFFSET ?", (limit, offset)).fetchall()]

    def get_event_count(self):
        row = self.conn.execute("SELECT COUNT(*) as cnt FROM events").fetchone()
        return row["cnt"] if row else 0

    # -------- 待办任务（Agent 后台做功课） --------
    def add_pending_task(self, agent, task_type, query, context=""):
        self.conn.execute(
            "INSERT INTO pending_tasks (agent, task_type, query, context) VALUES (?,?,?,?)",
            (agent, task_type, query, context)
        )
        self.conn.commit()
        return self.conn.execute("SELECT last_insert_rowid()").fetchone()[0]

    def get_pending_tasks(self, agent=None, status="pending", limit=5):
        if agent:
            rows = self.conn.execute(
                "SELECT * FROM pending_tasks WHERE status=? AND agent=? ORDER BY created_at ASC LIMIT ?",
                (status, agent, limit)
            ).fetchall()
        else:
            rows = self.conn.execute(
                "SELECT * FROM pending_tasks WHERE status=? ORDER BY created_at ASC LIMIT ?",
                (status, limit)
            ).fetchall()
        return [dict(r) for r in rows]

    def complete_pending_task(self, task_id):
        from datetime import datetime
        self.conn.execute(
            "UPDATE pending_tasks SET status='completed', completed_at=? WHERE id=?",
            (datetime.now().isoformat(), task_id)
        )
        self.conn.commit()

    def get_relations(self, limit=50):
        return [dict(r) for r in self.conn.execute(
            "SELECT * FROM relation_persons ORDER BY mention_count_total DESC LIMIT ?", (limit,)).fetchall()]

    def upsert_relation_person(self, name, brief=""):
        name = str(name).strip()
        if not name or len(name) < 1 or len(name) > 20:
            return
        existing = self.conn.execute(
            "SELECT id, mention_count_total FROM relation_persons WHERE name = ?", (name,)
        ).fetchone()
        if existing:
            self.conn.execute(
                "UPDATE relation_persons SET mention_count_total = mention_count_total + 1, "
                "last_mentioned_at = datetime('now', 'localtime'), "
                "brief = CASE WHEN length(COALESCE(brief,'')) < 5 THEN COALESCE(?, brief) ELSE brief END "
                "WHERE id = ?", (brief[:80] if brief else "", existing[0])
            )
        else:
            self.conn.execute(
                "INSERT INTO relation_persons (name, brief, sentiment, mention_count_total, "
                "relation_depth, first_mentioned_at, last_mentioned_at) "
                "VALUES (?, ?, 'neutral', 1, 1, datetime('now', 'localtime'), datetime('now', 'localtime'))",
                (name, brief[:80] if brief else "")
            )
        self.conn.commit()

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


    def add_knowledge_card(self, source_event_id, title, content, category="", related_entities=None, parent_id=0):
        from datetime import datetime
        cursor = self.conn.execute(
            """INSERT INTO knowledge_cards (source_event_id, title, content, category,
               related_entities, parent_id, created_at) VALUES (?,?,?,?,?,?,?)""",
            (source_event_id, title, content, category,
             json.dumps(related_entities or []), parent_id, datetime.now().isoformat())
        )
        self.conn.commit()
        return cursor.lastrowid

    def get_knowledge_cards(self, limit=50, offset=0):
        rows = self.conn.execute(
            "SELECT * FROM knowledge_cards ORDER BY created_at DESC LIMIT ? OFFSET ?", (limit, offset)
        ).fetchall()
        result = []
        for r in rows:
            d = dict(r)
            try: d["related_entities"] = json.loads(d["related_entities"])
            except: d["related_entities"] = []
            result.append(d)
        return result

    def get_knowledge_card(self, card_id):
        row = self.conn.execute("SELECT * FROM knowledge_cards WHERE id = ?", (card_id,)).fetchone()
        if not row: return None
        d = dict(row)
        try: d["related_entities"] = json.loads(d["related_entities"])
        except: d["related_entities"] = []
        return d

    def get_cards_due_for_review(self, days_list=None):
        if days_list is None: days_list = [3, 7, 30]
        from datetime import datetime, timedelta
        now = datetime.now()
        cards = self.get_knowledge_cards(limit=200)
        due = []
        for card in cards:
            if not card.get("created_at"): continue
            created = datetime.fromisoformat(card["created_at"])
            days_passed = (now - created).days
            rc = card.get("review_count", 0)
            for d in days_list:
                if d == 3 and rc == 0 and 2 <= days_passed <= 4:
                    due.append({"card": card, "interval_days": d}); break
                elif d == 7 and rc <= 1 and 6 <= days_passed <= 8:
                    due.append({"card": card, "interval_days": d}); break
                elif d == 30 and rc <= 2 and 28 <= days_passed <= 32:
                    due.append({"card": card, "interval_days": d}); break
        return due

    def get_knowledge_card_by_event(self, event_id):
        row = self.conn.execute(
            "SELECT * FROM knowledge_cards WHERE source_event_id = ?", (event_id,)).fetchone()
        if not row: return None
        d = dict(row)
        try: d["related_entities"] = json.loads(d["related_entities"])
        except: d["related_entities"] = []
        return d

    def add_knowledge_review(self, card_id, reflection="", xp_earned=0):
        from datetime import datetime
        now = datetime.now().isoformat()
        self.conn.execute(
            "INSERT INTO knowledge_reviews (card_id, reflection, xp_earned, reviewed_at) VALUES (?,?,?,?)",
            (card_id, reflection, xp_earned, now)
        )
        self.conn.execute(
            "UPDATE knowledge_cards SET review_count = review_count + 1, last_reviewed_at = ? WHERE id = ?",
            (now, card_id)
        )
        self.conn.commit()

    def get_knowledge_reviews(self, card_id=None, limit=50):
        if card_id is not None:
            rows = self.conn.execute(
                "SELECT * FROM knowledge_reviews WHERE card_id = ? ORDER BY reviewed_at DESC LIMIT ?",
                (card_id, limit)).fetchall()
        else:
            rows = self.conn.execute(
                "SELECT * FROM knowledge_reviews ORDER BY reviewed_at DESC LIMIT ?", (limit,)).fetchall()
        return [dict(r) for r in rows]

    # ---- 知识卡片层级 ----
    def get_card_children(self, parent_id, limit=50):
        rows = self.conn.execute(
            "SELECT * FROM knowledge_cards WHERE parent_id = ? ORDER BY sort_order, created_at LIMIT ?",
            (parent_id, limit)
        ).fetchall()
        return [dict(r) for r in rows]

    def get_card_tree(self):
        """返回所有卡片的树形结构"""
        rows = self.conn.execute(
            "SELECT id, parent_id, title, category, is_folder FROM knowledge_cards ORDER BY sort_order, created_at"
        ).fetchall()
        return [dict(r) for r in rows]

    def set_card_parent(self, card_id, parent_id):
        self.conn.execute("UPDATE knowledge_cards SET parent_id = ? WHERE id = ?", (parent_id, card_id))
        self.conn.commit()

    def set_card_order(self, card_id, sort_order):
        self.conn.execute("UPDATE knowledge_cards SET sort_order = ? WHERE id = ?", (sort_order, card_id))
        self.conn.commit()

    def set_card_folder(self, card_id, is_folder):
        self.conn.execute("UPDATE knowledge_cards SET is_folder = ? WHERE id = ?", (is_folder, card_id))
        self.conn.commit()

    # ---- 卡片横向关联 ----
    def add_card_link(self, card_a_id, card_b_id, relation="related"):
        try:
            self.conn.execute(
                "INSERT OR IGNORE INTO card_links (card_a_id, card_b_id, relation) VALUES (?,?,?)",
                (card_a_id, card_b_id, relation)
            )
            self.conn.commit()
            return True
        except:
            return False

    def remove_card_link(self, card_a_id, card_b_id):
        self.conn.execute(
            "DELETE FROM card_links WHERE (card_a_id=? AND card_b_id=?) OR (card_a_id=? AND card_b_id=?)",
            (card_a_id, card_b_id, card_b_id, card_a_id)
        )
        self.conn.commit()

    def get_card_links(self, card_id):
        """获取某张卡片的所有关联"""
        rows = self.conn.execute(
            """SELECT cl.*,
                      CASE WHEN cl.card_a_id = ? THEN kc2.title ELSE kc1.title END AS linked_title,
                      CASE WHEN cl.card_a_id = ? THEN kc2.id ELSE kc1.id END AS linked_id,
                      CASE WHEN cl.card_a_id = ? THEN kc2.category ELSE kc1.category END AS linked_category
               FROM card_links cl
               JOIN knowledge_cards kc1 ON cl.card_a_id = kc1.id
               JOIN knowledge_cards kc2 ON cl.card_b_id = kc2.id
               WHERE cl.card_a_id = ? OR cl.card_b_id = ?
               ORDER BY cl.created_at DESC""",
            (card_id, card_id, card_id, card_id, card_id)
        ).fetchall()
        return [dict(r) for r in rows]

    def add_transaction(self, source_event_id, amount, currency="CNY", category="其他",
                         item="", emotion="", is_impulsive=False, note="", transaction_date=None):
        """写入 wealth_transactions 表（已合并两套交易系统）"""
        from datetime import datetime
        date_val = transaction_date or datetime.now().isoformat()
        cursor = self.conn.execute(
            """INSERT INTO wealth_transactions (type, amount, currency, category, item,
               emotion, is_impulsive, note, tx_date, source_event_id, created_at)
               VALUES (?,?,?,?,?,?,?,?,?,?,?)""",
            ("expense" if amount < 0 else "income", abs(amount), currency, category, item, emotion,
             1 if is_impulsive else 0, note, date_val, source_event_id, datetime.now().isoformat())
        )
        self.conn.commit()
        return cursor.lastrowid

    def get_transactions(self, limit=50, offset=0, category=None, days=None):
        query = "SELECT * FROM wealth_transactions"
        params = []
        conditions = []
        if category:
            conditions.append("category = ?"); params.append(category)
        if days:
            from datetime import datetime, timedelta
            cutoff = (datetime.now() - timedelta(days=days)).isoformat()
            conditions.append("tx_date >= ?"); params.append(cutoff)
        if conditions:
            query += " WHERE " + " AND ".join(conditions)
        query += " ORDER BY tx_date DESC LIMIT ? OFFSET ?"
        params.append(limit)
        params.append(offset)
        rows = self.conn.execute(query, params).fetchall()
        result = []
        for r in rows:
            d = dict(r)
            d["is_impulsive"] = bool(d.get("is_impulsive", 0))
            d["transaction_date"] = d.get("tx_date", "")
            result.append(d)
        return result

    def get_transaction_by_event(self, event_id):
        row = self.conn.execute(
            "SELECT * FROM wealth_transactions WHERE source_event_id = ?", (event_id,)).fetchone()
        if not row: return None
        d = dict(row)
        d["is_impulsive"] = bool(d.get("is_impulsive", 0))
        d["transaction_date"] = d.get("tx_date", "")
        return d

    def get_monthly_transaction_summary(self, year, month):
        start = f"{year}-{month:02d}-01"
        if month == 12: end = f"{year+1}-01-01"
        else: end = f"{year}-{month+1:02d}-01"
        rows = self.conn.execute(
            "SELECT * FROM wealth_transactions WHERE tx_date >= ? AND tx_date < ?",
            (start, end)).fetchall()
        result = []
        for r in rows:
            d = dict(r)
            d["is_impulsive"] = bool(d.get("is_impulsive", 0))
            d["transaction_date"] = d.get("tx_date", "")
            result.append(d)
        return result

    def get_transaction_count(self):
        row = self.conn.execute("SELECT COUNT(*) as cnt FROM wealth_transactions").fetchone()
        return row["cnt"] if row else 0


    # ---------- 目标 (Goals) 操作 ----------
    def add_goal(self, title, description="", type="outcome", associated_dimension="",
                 status="active", target_date=None, progress_note="", parent_id=0):
        from datetime import datetime
        now = datetime.now().isoformat()
        cursor = self.conn.execute(
            """INSERT INTO goals (title, description, type, associated_dimension,
               status, target_date, created_at, progress_note, parent_id)
               VALUES (?,?,?,?,?,?,?,?,?)""",
            (title, description, type, associated_dimension, status, target_date, now, progress_note, parent_id)
        )
        self.conn.commit()
        return cursor.lastrowid

    def get_goals(self, status=None, limit=50):
        if status:
            rows = self.conn.execute(
                "SELECT * FROM goals WHERE status = ? ORDER BY created_at DESC LIMIT ?",
                (status, limit)).fetchall()
        else:
            rows = self.conn.execute(
                "SELECT * FROM goals ORDER BY created_at DESC LIMIT ?", (limit,)).fetchall()
        return [dict(r) for r in rows]

    def get_goal(self, goal_id):
        row = self.conn.execute("SELECT * FROM goals WHERE id = ?", (goal_id,)).fetchone()
        return dict(row) if row else None

    def update_goal(self, goal_id, **kwargs):
        allowed = ['title', 'description', 'type', 'associated_dimension', 'status',
                   'target_date', 'progress_note', 'completed_at', 'parent_id']
        updates = {k: v for k, v in kwargs.items() if k in allowed}
        if not updates: return
        set_clause = ", ".join(f"{k} = ?" for k in updates)
        values = list(updates.values()) + [goal_id]
        self.conn.execute(f"UPDATE goals SET {set_clause} WHERE id = ?", values)
        self.conn.commit()

    def delete_goal(self, goal_id):
        self.conn.execute("DELETE FROM tasks WHERE goal_id = ?", (goal_id,))
        self.conn.execute("DELETE FROM goals WHERE id = ?", (goal_id,))
        self.conn.commit()

    def get_goal_task_count(self, goal_id):
        row = self.conn.execute(
            "SELECT COUNT(*) as total, SUM(CASE WHEN status='completed' THEN 1 ELSE 0 END) as done FROM tasks WHERE goal_id = ?",
            (goal_id,)).fetchone()
        return {"total": row["total"] or 0, "done": row["done"] or 0} if row else {"total": 0, "done": 0}

    # ---------- 任务 (Tasks) 操作 ----------
    def add_task(self, title, goal_id=None, type="main", description="",
                 associated_dimension="", xp_reward=None, status="active",
                 deadline=None, recurrence="", generated_by="user"):
        from datetime import datetime
        now = datetime.now().isoformat()
        xp_str = json.dumps(xp_reward or {})
        cursor = self.conn.execute(
            """INSERT INTO tasks (goal_id, type, title, description, associated_dimension,
               xp_reward, status, deadline, recurrence, generated_by, created_at)
               VALUES (?,?,?,?,?,?,?,?,?,?,?)""",
            (goal_id, type, title, description, associated_dimension,
             xp_str, status, deadline, recurrence, generated_by, now)
        )
        self.conn.commit()
        return cursor.lastrowid

    def get_tasks(self, status=None, goal_id=None, type=None, limit=100):
        query = "SELECT * FROM tasks WHERE 1=1"
        params = []
        if status: query += " AND status = ?"; params.append(status)
        if goal_id is not None: query += " AND goal_id = ?"; params.append(goal_id)
        if type: query += " AND type = ?"; params.append(type)
        query += " ORDER BY CASE status WHEN 'active' THEN 0 ELSE 1 END, created_at DESC LIMIT ?"
        params.append(limit)
        rows = self.conn.execute(query, params).fetchall()
        result = []
        for r in rows:
            d = dict(r)
            try: d["xp_reward"] = json.loads(d["xp_reward"])
            except: d["xp_reward"] = {}
            result.append(d)
        return result

    def get_task(self, task_id):
        row = self.conn.execute("SELECT * FROM tasks WHERE id = ?", (task_id,)).fetchone()
        if not row: return None
        d = dict(row)
        try: d["xp_reward"] = json.loads(d["xp_reward"])
        except: d["xp_reward"] = {}
        return d

    def update_task(self, task_id, **kwargs):
        allowed = ['title', 'description', 'type', 'associated_dimension', 'xp_reward',
                   'status', 'deadline', 'recurrence', 'ignore_count', 'goal_id', 'completed_at']
        updates = {}
        for k, v in kwargs.items():
            if k in allowed:
                if k == 'xp_reward' and isinstance(v, dict):
                    updates[k] = json.dumps(v)
                else:
                    updates[k] = v
        if not updates: return
        set_clause = ", ".join(f"{k} = ?" for k in updates)
        values = list(updates.values()) + [task_id]
        self.conn.execute(f"UPDATE tasks SET {set_clause} WHERE id = ?", values)
        self.conn.commit()

    def delete_task(self, task_id):
        self.conn.execute("DELETE FROM tasks WHERE id = ?", (task_id,))
        self.conn.commit()

    def ignore_task(self, task_id):
        task = self.get_task(task_id)
        if not task: return
        count = (task.get("ignore_count") or 0) + 1
        new_status = "ignored"
        if count >= 3:
            new_status = "ignored"
        self.update_task(task_id, ignore_count=count, status=new_status)

    def complete_task(self, task_id):
        from datetime import datetime
        self.update_task(task_id, status="completed", completed_at=datetime.now().isoformat())

    def get_active_task_count(self):
        row = self.conn.execute("SELECT COUNT(*) as cnt FROM tasks WHERE status = 'active'").fetchone()
        return row["cnt"] if row else 0

    def reset_daily_task(self, task_id):
        from datetime import datetime
        self.update_task(task_id, status="active", completed_at=None)

    def delete_conversation(self, conv_id):
        self.conn.execute("DELETE FROM messages WHERE conversation_id = ?", (conv_id,))
        self.conn.execute("DELETE FROM conversations WHERE id = ?", (conv_id,))
        self.conn.commit()

    # ========== 健康维度 ==========
    def add_health_log(self, category, subcategory=None, value=None, unit="", quality="", note="", log_date=None, log_time=None, source="chat"):
        from datetime import datetime
        now = datetime.now().isoformat()
        dt = log_date or datetime.now().strftime("%Y-%m-%d")
        c = self.conn.execute(
            "INSERT INTO health_logs (category, subcategory, value, unit, quality, note, log_date, log_time, source, created_at, updated_at) VALUES (?,?,?,?,?,?,?,?,?,?,?)",
            (category, subcategory or '', value, unit or '', quality or '', note or '', dt, log_time or '', source or 'chat', now, now)
        )
        self.conn.commit()
        return c.lastrowid

    def get_health_logs(self, category=None, limit=50, offset=0, year=None, month=None, day=None):
        q = "SELECT * FROM health_logs WHERE 1=1"
        p = []
        if category:
            q += " AND category = ?"; p.append(category)
        if year:
            q += " AND log_date LIKE ?"; p.append(f"{year}-%")
        if month:
            q += " AND log_date LIKE ?"; p.append(f"{month}%")
        if day:
            q += " AND log_date LIKE ?"; p.append(f"%{day}")
        q += " ORDER BY log_date DESC, log_time DESC LIMIT ? OFFSET ?"
        p.extend([limit, offset])
        return [dict(r) for r in self.conn.execute(q, p).fetchall()]

    def get_health_today(self, log_date=None):
        from datetime import datetime
        dt = log_date or datetime.now().strftime("%Y-%m-%d")
        rows = self.conn.execute(
            "SELECT * FROM health_logs WHERE log_date = ? ORDER BY log_time DESC, created_at DESC", (dt,)
        ).fetchall()
        return [dict(r) for r in rows]

    def get_health_week(self):
        from datetime import datetime, timedelta
        today = datetime.now()
        week_ago = (today - timedelta(days=7)).strftime("%Y-%m-%d")
        today_str = today.strftime("%Y-%m-%d")
        rows = self.conn.execute(
            "SELECT * FROM health_logs WHERE log_date >= ? AND log_date <= ? ORDER BY log_date DESC, log_time DESC",
            (week_ago, today_str)
        ).fetchall()
        return [dict(r) for r in rows]

    def get_health_week_summary(self):
        """本周各维度汇总"""
        from datetime import datetime, timedelta
        today = datetime.now()
        week_ago = (today - timedelta(days=7)).strftime("%Y-%m-%d")
        today_str = today.strftime("%Y-%m-%d")
        rows = self.conn.execute(
            "SELECT category, COUNT(*) as cnt, COALESCE(SUM(value),0) as total FROM health_logs WHERE log_date >= ? AND log_date <= ? GROUP BY category",
            (week_ago, today_str)
        ).fetchall()
        result = {}
        for r in rows:
            result[r['category']] = {"count": r['cnt'], "total": r['total']}
        return result

    def get_health_filter_options(self):
        all_dates = self.conn.execute(
            "SELECT DISTINCT log_date FROM health_logs ORDER BY log_date DESC"
        ).fetchall()
        years = sorted(set(d["log_date"][:4] for d in all_dates if d["log_date"]), reverse=True)
        months = sorted(set(d["log_date"][:7] for d in all_dates if d["log_date"]), reverse=True)
        days = sorted(set(d["log_date"] for d in all_dates if d["log_date"]), reverse=True)
        return {"years": years, "months": months, "days": days}

    def get_health_log_by_id(self, log_id):
        row = self.conn.execute("SELECT * FROM health_logs WHERE id = ?", (log_id,)).fetchone()
        return dict(row) if row else None

    def delete_health_log(self, log_id):
        self.conn.execute("DELETE FROM health_logs WHERE id = ?", (log_id,))
        self.conn.commit()

    def get_health_trends(self, days=30):
        """获取最近N天的每日聚合数据，用于趋势图"""
        from datetime import datetime, timedelta
        today = datetime.now()
        start = (today - timedelta(days=days)).strftime("%Y-%m-%d")
        end = today.strftime("%Y-%m-%d")

        daily = {}
        for i in range(days + 1):
            d = (today - timedelta(days=days - i)).strftime("%Y-%m-%d")
            daily[d] = {"date": d}

        weights = self.conn.execute(
            "SELECT log_date, value FROM health_logs WHERE category='身体' AND subcategory='体重' AND value > 0 AND log_date >= ? AND log_date <= ? ORDER BY log_date",
            (start, end)
        ).fetchall()
        for w in weights:
            daily[w["log_date"]]["weight"] = w["value"]

        steps = self.conn.execute(
            "SELECT log_date, SUM(value) as steps FROM health_logs WHERE category='身体' AND subcategory='步数' AND log_date >= ? AND log_date <= ? GROUP BY log_date",
            (start, end)
        ).fetchall()
        for s in steps:
            daily[s["log_date"]]["steps"] = s["steps"]

        sleeps = self.conn.execute(
            "SELECT log_date, value FROM health_logs WHERE category='睡眠' AND subcategory='时长' AND value > 0 AND log_date >= ? AND log_date <= ? ORDER BY value DESC",
            (start, end)
        ).fetchall()
        seen_dates = set()
        for sl in sleeps:
            d = sl["log_date"]
            if d not in seen_dates:
                daily[d]["sleep_hours"] = sl["value"]
                seen_dates.add(d)

        emotions = self.conn.execute(
            "SELECT log_date, subcategory FROM health_logs WHERE category='情绪' AND log_date >= ? AND log_date <= ?",
            (start, end)
        ).fetchall()
        for em in emotions:
            d = daily.get(em["log_date"], {})
            if "emotions" not in d:
                d["emotions"] = []
            d["emotions"].append(em["subcategory"])
            daily[em["log_date"]] = d

        exercises = self.conn.execute(
            "SELECT log_date, subcategory, value, unit FROM health_logs WHERE category='运动' AND log_date >= ? AND log_date <= ?",
            (start, end)
        ).fetchall()
        for ex in exercises:
            d = daily.get(ex["log_date"], {})
            if "exercises" not in d:
                d["exercises"] = []
            minutes = ex["value"]
            if ex["unit"] == "小时":
                minutes = ex["value"] * 60
            elif ex["unit"] == "km":
                minutes = ex["value"] * 6
            d["exercises"].append({"type": ex["subcategory"], "minutes": minutes})
            daily[ex["log_date"]] = d

        result = sorted(daily.values(), key=lambda x: x["date"])
        return result

    # ========== 创造维度 ==========
    def add_creativity_log(self, title, content="", category="idea", tags=None):
        from datetime import datetime
        now = datetime.now().isoformat()
        c = self.conn.execute(
            "INSERT INTO creativity_logs (title, content, category, tags, status, created_at) VALUES (?,?,?,?,?,?)",
            (title, content, category, json.dumps(tags or [], ensure_ascii=False), "active", now)
        )
        self.conn.commit()
        return c.lastrowid

    def get_creativity_logs(self, category=None, status="active", limit=50, offset=0):
        q = "SELECT * FROM creativity_logs WHERE 1=1"
        p = []
        if category:
            q += " AND category = ?"; p.append(category)
        if status:
            q += " AND status = ?"; p.append(status)
        q += " ORDER BY created_at DESC LIMIT ? OFFSET ?"
        p.extend([limit, offset])
        rows = self.conn.execute(q, p).fetchall()
        result = []
        for r in rows:
            d = dict(r)
            try: d["tags"] = json.loads(d.get("tags", "[]"))
            except: d["tags"] = []
            result.append(d)
        return result

    def get_creativity_log(self, log_id):
        row = self.conn.execute("SELECT * FROM creativity_logs WHERE id = ?", (log_id,)).fetchone()
        if not row: return None
        d = dict(row)
        try: d["tags"] = json.loads(d["tags"])
        except: d["tags"] = []
        return d

    def update_creativity_log(self, log_id, **kwargs):
        allowed = ["title", "content", "category", "status", "tags"]
        updates = {}
        for k, v in kwargs.items():
            if k in allowed:
                updates[k] = json.dumps(v, ensure_ascii=False) if k == "tags" and isinstance(v, list) else v
        if not updates: return
        set_clause = ", ".join(f"{k} = ?" for k in updates)
        self.conn.execute(f"UPDATE creativity_logs SET {set_clause} WHERE id = ?", list(updates.values()) + [log_id])
        self.conn.commit()

    def delete_creativity_log(self, log_id):
        self.conn.execute("DELETE FROM creativity_logs WHERE id = ?", (log_id,))
        self.conn.commit()

    # ========== 使命维度 ==========
    def add_mission_log(self, title, content="", category="project", priority="medium", deadline=None):
        from datetime import datetime
        now = datetime.now().isoformat()
        c = self.conn.execute(
            "INSERT INTO mission_logs (title, content, category, priority, status, deadline, progress, created_at) VALUES (?,?,?,?,?,?,?,?)",
            (title, content, category, priority, "active", deadline, 0, now)
        )
        self.conn.commit()
        return c.lastrowid

    def get_mission_logs(self, category=None, status="active", limit=50, offset=0):
        q = "SELECT * FROM mission_logs WHERE 1=1"
        p = []
        if category:
            q += " AND category = ?"; p.append(category)
        if status:
            q += " AND status = ?"; p.append(status)
        q += " ORDER BY CASE priority WHEN 'high' THEN 0 WHEN 'medium' THEN 1 ELSE 2 END, created_at DESC LIMIT ? OFFSET ?"
        p.extend([limit, offset])
        return [dict(r) for r in self.conn.execute(q, p).fetchall()]

    def get_mission_log(self, log_id):
        row = self.conn.execute("SELECT * FROM mission_logs WHERE id = ?", (log_id,)).fetchone()
        return dict(row) if row else None

    def update_mission_log(self, log_id, **kwargs):
        allowed = ["title", "content", "category", "priority", "status", "deadline", "progress"]
        updates = {k: v for k, v in kwargs.items() if k in allowed}
        if not updates: return
        set_clause = ", ".join(f"{k} = ?" for k in updates)
        self.conn.execute(f"UPDATE mission_logs SET {set_clause} WHERE id = ?", list(updates.values()) + [log_id])
        self.conn.commit()

    def delete_mission_log(self, log_id):
        self.conn.execute("DELETE FROM mission_logs WHERE id = ?", (log_id,))
        self.conn.commit()

    def add_message(self, conv_id, role, content):
        now = datetime.now().isoformat()
        cur = self.conn.execute(
            "INSERT INTO messages (conversation_id, role, content, timestamp) VALUES (?,?,?,?)",
            (conv_id, role, content, now)
        )
        self.update_conversation_time(conv_id)
        self.conn.commit()
        return cur.lastrowid

    def set_messages_episode(self, msg_ids, episode_id):
        """批量更新消息的 episode_id"""
        if not msg_ids:
            return
        placeholders = ",".join("?" for _ in msg_ids)
        self.conn.execute(
            f"UPDATE messages SET episode_id = ? WHERE id IN ({placeholders})",
            [episode_id] + list(msg_ids)
        )
        self.conn.commit()

    def get_messages(self, conv_id, limit=200):
        rows = self.conn.execute(
            "SELECT role, content, timestamp FROM messages WHERE conversation_id = ? ORDER BY timestamp ASC LIMIT ?",
            (conv_id, limit)
        ).fetchall()
        return [dict(r) for r in rows]

    # ========== 人生里程碑 ==========
    def add_milestone(self, title, milestone_date, description="", emoji="📌", cover_color="#7c3aed",
                      dimension_tags=None, linked_events=None, is_ai_generated=0, significance=3):
        now = datetime.now().isoformat()
        c = self.conn.execute(
            """INSERT INTO life_milestones (title, description, milestone_date, emoji, cover_color,
               dimension_tags, linked_events, is_ai_generated, is_confirmed, significance, created_at, updated_at)
               VALUES (?,?,?,?,?,?,?,?,?,?,?,?)""",
            (title, description, milestone_date, emoji, cover_color,
             json.dumps(dimension_tags or [], ensure_ascii=False),
             json.dumps(linked_events or [], ensure_ascii=False),
             is_ai_generated, 1 if not is_ai_generated else 0, significance, now, now)
        )
        self.conn.commit()
        return c.lastrowid

    def get_milestones(self, limit=50, offset=0, confirmed_only=False, dimension=None):
        q = "SELECT * FROM life_milestones WHERE 1=1"
        p = []
        if confirmed_only:
            q += " AND is_confirmed = 1"
        if dimension:
            q += " AND dimension_tags LIKE ?"
            p.append(f"%{dimension}%")
        q += " ORDER BY milestone_date DESC LIMIT ? OFFSET ?"
        p.extend([limit, offset])
        rows = self.conn.execute(q, p).fetchall()
        result = []
        for r in rows:
            d = dict(r)
            for field in ['dimension_tags', 'linked_events']:
                try: d[field] = json.loads(d[field]) if isinstance(d[field], str) else d[field]
                except: d[field] = []
            result.append(d)
        return result

    def get_milestone(self, milestone_id):
        row = self.conn.execute("SELECT * FROM life_milestones WHERE id = ?", (milestone_id,)).fetchone()
        if not row: return None
        d = dict(row)
        for field in ['dimension_tags', 'linked_events']:
            try: d[field] = json.loads(d[field]) if isinstance(d[field], str) else d[field]
            except: d[field] = []
        return d

    def update_milestone(self, milestone_id, **kwargs):
        allowed = ["title", "description", "milestone_date", "emoji", "cover_color",
                   "dimension_tags", "linked_events", "is_ai_generated", "is_confirmed", "significance"]
        updates = {}
        for k, v in kwargs.items():
            if k in allowed:
                if k in ('dimension_tags', 'linked_events') and isinstance(v, list):
                    updates[k] = json.dumps(v, ensure_ascii=False)
                else:
                    updates[k] = v
        if not updates: return
        updates["updated_at"] = datetime.now().isoformat()
        set_clause = ", ".join(f"{k} = ?" for k in updates)
        self.conn.execute(f"UPDATE life_milestones SET {set_clause} WHERE id = ?",
                          list(updates.values()) + [milestone_id])
        self.conn.commit()

    def delete_milestone(self, milestone_id):
        self.conn.execute("DELETE FROM chapter_milestones WHERE milestone_id = ?", (milestone_id,))
        self.conn.execute("DELETE FROM life_milestones WHERE id = ?", (milestone_id,))
        self.conn.commit()

    def get_unconfirmed_milestones(self):
        rows = self.conn.execute(
            "SELECT * FROM life_milestones WHERE is_ai_generated = 1 AND is_confirmed = 0 ORDER BY milestone_date DESC"
        ).fetchall()
        result = []
        for r in rows:
            d = dict(r)
            for field in ['dimension_tags', 'linked_events']:
                try: d[field] = json.loads(d[field]) if isinstance(d[field], str) else d[field]
                except: d[field] = []
            result.append(d)
        return result

    # ========== 人生篇章 ==========
    def add_chapter(self, title, start_date, end_date=None, description="", cover_emoji="📖",
                    narrative_text="", keywords=None, sort_order=0, is_current=0, ai_generated=0):
        now = datetime.now().isoformat()
        c = self.conn.execute(
            """INSERT INTO life_chapters (title, description, cover_emoji, start_date, end_date,
               narrative_text, keywords, sort_order, is_current, ai_generated, created_at, updated_at)
               VALUES (?,?,?,?,?,?,?,?,?,?,?,?)""",
            (title, description, cover_emoji, start_date, end_date, narrative_text,
             json.dumps(keywords or [], ensure_ascii=False), sort_order, is_current, ai_generated, now, now)
        )
        self.conn.commit()
        return c.lastrowid

    def get_chapters(self):
        rows = self.conn.execute(
            "SELECT * FROM life_chapters ORDER BY sort_order ASC, start_date ASC"
        ).fetchall()
        result = []
        for r in rows:
            d = dict(r)
            try: d['keywords'] = json.loads(d['keywords']) if isinstance(d['keywords'], str) else d['keywords']
            except: d['keywords'] = []
            d['milestones'] = self.get_chapter_milestones(d['id'])
            result.append(d)
        return result

    def get_chapter(self, chapter_id):
        row = self.conn.execute("SELECT * FROM life_chapters WHERE id = ?", (chapter_id,)).fetchone()
        if not row: return None
        d = dict(row)
        try: d['keywords'] = json.loads(d['keywords']) if isinstance(d['keywords'], str) else d['keywords']
        except: d['keywords'] = []
        d['milestones'] = self.get_chapter_milestones(d['id'])
        return d

    def update_chapter(self, chapter_id, **kwargs):
        allowed = ["title", "description", "cover_emoji", "start_date", "end_date",
                   "narrative_text", "keywords", "sort_order", "is_current", "ai_generated"]
        updates = {}
        for k, v in kwargs.items():
            if k in allowed:
                if k == 'keywords' and isinstance(v, list):
                    updates[k] = json.dumps(v, ensure_ascii=False)
                else:
                    updates[k] = v
        if not updates: return
        updates["updated_at"] = datetime.now().isoformat()
        set_clause = ", ".join(f"{k} = ?" for k in updates)
        self.conn.execute(f"UPDATE life_chapters SET {set_clause} WHERE id = ?",
                          list(updates.values()) + [chapter_id])
        self.conn.commit()

    def delete_chapter(self, chapter_id):
        self.conn.execute("DELETE FROM chapter_milestones WHERE chapter_id = ?", (chapter_id,))
        self.conn.execute("DELETE FROM life_chapters WHERE id = ?", (chapter_id,))
        self.conn.commit()

    # ========== 篇章-里程碑关联 ==========
    def link_milestone_to_chapter(self, chapter_id, milestone_id, sort_order=0):
        try:
            self.conn.execute(
                "INSERT OR REPLACE INTO chapter_milestones (chapter_id, milestone_id, sort_order) VALUES (?,?,?)",
                (chapter_id, milestone_id, sort_order)
            )
            self.conn.commit()
        except: pass

    def unlink_milestone_from_chapter(self, chapter_id, milestone_id):
        self.conn.execute(
            "DELETE FROM chapter_milestones WHERE chapter_id = ? AND milestone_id = ?",
            (chapter_id, milestone_id)
        )
        self.conn.commit()

    def get_chapter_milestones(self, chapter_id):
        rows = self.conn.execute(
            """SELECT m.* FROM life_milestones m
               JOIN chapter_milestones cm ON m.id = cm.milestone_id
               WHERE cm.chapter_id = ?
               ORDER BY cm.sort_order ASC, m.milestone_date ASC""",
            (chapter_id,)
        ).fetchall()
        result = []
        for r in rows:
            d = dict(r)
            for field in ['dimension_tags', 'linked_events']:
                try: d[field] = json.loads(d[field]) if isinstance(d[field], str) else d[field]
                except: d[field] = []
            result.append(d)
        return result

    def get_unlinked_milestones(self):
        rows = self.conn.execute(
            """SELECT * FROM life_milestones WHERE id NOT IN (SELECT milestone_id FROM chapter_milestones)
               ORDER BY milestone_date DESC"""
        ).fetchall()
        result = []
        for r in rows:
            d = dict(r)
            for field in ['dimension_tags', 'linked_events']:
                try: d[field] = json.loads(d[field]) if isinstance(d[field], str) else d[field]
                except: d[field] = []
            result.append(d)
        return result

    def get_all_milestones_with_chapters(self):
        """Return all milestones with their chapter info"""
        rows = self.conn.execute(
            """SELECT m.*, c.id as chapter_id, c.title as chapter_title, c.cover_emoji as chapter_emoji
               FROM life_milestones m
               LEFT JOIN chapter_milestones cm ON m.id = cm.milestone_id
               LEFT JOIN life_chapters c ON cm.chapter_id = c.id
               ORDER BY m.milestone_date DESC"""
        ).fetchall()
        result = []
        for r in rows:
            d = dict(r)
            for field in ['dimension_tags', 'linked_events']:
                try: d[field] = json.loads(d[field]) if isinstance(d[field], str) else d[field]
                except: d[field] = []
            result.append(d)
        return result