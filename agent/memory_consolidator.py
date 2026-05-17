"""
TiMem 风格五层记忆固化引擎

L1 事实片段 → L2 会话摘要 → L3 每日总结 → L4 每周模式 → L5 人物画像
底层积够了自动向上一层固化。带去重——不再重复创建相同内容。
"""

import json
import logging
from datetime import datetime, timedelta
from utils.llm_client import truncate_text_by_tokens, safe_parse_llm_json
from agent.constants import Src

logger = logging.getLogger(__name__)


class MemoryConsolidator:
    """五层记忆固化：逐层向上抽象，每层有独立的触发条件和去重逻辑"""

    def __init__(self, db, llm_func, vector_store=None):
        self.db = db
        self.llm_func = llm_func
        self.vector = vector_store
        self._ensure_tables()

    def _get_prompt(self, key, default):
        """获取用户自定义提示词，没有则返回默认"""
        try:
            row = self.db.conn.execute(
                "SELECT value FROM kv_store WHERE key=?", (f"prompt_override_{key}",)
            ).fetchone()
            if row and row["value"]:
                return row["value"]
        except:
            pass
        return default

    def _ensure_tables(self):
        try:
            self.db.conn.execute(
                "CREATE TABLE IF NOT EXISTS consolidation_log ("
                "id INTEGER PRIMARY KEY AUTOINCREMENT, "
                "timestamp TEXT, level TEXT, input_count INTEGER, "
                "output_count INTEGER, output_ids TEXT)"
            )
            self.db.conn.commit()
        except:
            pass

    # ==================== L2: 会话摘要 ====================
    # 已由 episode_extractor 完成，这里只做质量检查

    def get_unconsolidated_episodes(self, since_hours=24):
        """获取还没被 L3 吸收的 episode 摘要"""
        rows = self.db.conn.execute(
            """SELECT id, draft, timestamp, emotion, dimension_tags
               FROM events WHERE source_dim IN (
                   'episode_summary','dialogue_summary'
               ) AND draft != ''
               AND timestamp >= ?
               ORDER BY timestamp ASC""",
            ((datetime.now() - timedelta(hours=since_hours)).isoformat(),)
        ).fetchall()
        return [dict(r) for r in rows]

    # ==================== L3: 每日总结 ====================
    def consolidate_daily(self, target_date=None):
        """把一天内的所有 L2 会话摘要固化为 L3 每日总结"""
        if target_date is None:
            target_date = datetime.now().strftime("%Y-%m-%d")

        # 收集今天的 episode 摘要
        rows = self.db.conn.execute(
            """SELECT id, draft, timestamp, emotion, dimension_tags, sub_tags
               FROM events WHERE source_dim IN (
                   'episode_summary','dialogue_summary','episode_fact',
                   'episode_pattern','episode_decision','episode_conflict',
                   'dialogue_fact'
               ) AND draft != ''
               AND date(timestamp) = ?
               ORDER BY timestamp ASC""",
            (target_date,)
        ).fetchall()

        if not rows or len(rows) < 2:
            return None

        # 去重检查：今天是否已经有 L3 总结
        existing = self.db.conn.execute(
            "SELECT id FROM events WHERE source_dim='consolidated_daily' "
            "AND date(timestamp)=?", (target_date,)
        ).fetchone()
        if existing:
            logger.info(f"L3 daily already exists for {target_date}, updating...")
            # 删除旧的，重新生成
            self.db.conn.execute("DELETE FROM events WHERE id=?", (existing["id"],))
            self.db.conn.commit()

        # 构建 prompt
        summaries = []
        dims_today = set()
        emotions_today = []
        for r in rows:
            draft = (r["draft"] or "")[:200]
            if draft and len(draft) > 10:
                summaries.append(draft)
            dt = r["dimension_tags"] or ""
            if dt:
                try:
                    for d in (json.loads(dt) if dt.startswith("[") else [dt]):
                        dims_today.add(d)
                except:
                    pass
            emo = r["emotion"] or ""
            if emo and emo != "中性":
                emotions_today.append(emo)

        if not summaries:
            return None

        joined = "\n".join(f"- {s}" for s in summaries[:20])
        dims_str = "、".join(dims_today) if dims_today else "各种话题"
        emo_str = "、".join(emotions_today[:5]) if emotions_today else "无明显情绪波动"

        default_l3 = f"""以下是用户今天（{target_date}）的对话片段摘要。请整合成一段 150-250 字的「今日回顾」。

要求：
1. 用「ta今天...」开头，描述用户说了什么、做了什么、感受到什么
2. 如果有值得记住的互动——比如你们聊到某个话题特别深、ta说了平时不会说的话、或者你们之间有重要的来回——用「你们聊到...」来记录这个互动
3. 区分清楚：「ta」=用户，「你们」=你们之间的互动
4. 话题：{dims_str}，情绪基调：{emo_str}
5. 有矛盾或转变就指出来

片段：
{joined[:4000]}

直接返回回顾文本。"""
        prompt = self._get_prompt("L3_daily", default_l3)

        try:
            resp = self.llm_func([{"role": "user", "content": prompt}], temperature=0.5)
            if resp and len(resp) > 20:
                # 保存 L3
                event_id = self._save_consolidated(
                    draft=resp.strip()[:600],
                    source_dim=Src.CONSOLIDATED_DAILY,
                    tags=["daily_summary"],
                    dimension_tags=list(dims_today),
                    emotion=max(set(emotions_today), key=emotions_today.count) if emotions_today else "中性",
                    source_text=f"consolidated from {len(rows)} episodes on {target_date}"
                )
                self._log_consolidation("L3_daily", len(rows), 1)
                logger.info(f"L3 daily consolidated: {target_date}, {len(rows)} episodes → 1 daily")
                return {"id": event_id, "draft": resp.strip()[:200], "episode_count": len(rows)}
        except Exception as e:
            logger.warning(f"L3 consolidation failed: {e}")
        return None

    # ==================== L4: 每周模式 ====================
    def consolidate_weekly(self):
        """把最近 7 天的 L3 每日总结固化为 L4 每周模式"""
        week_ago = (datetime.now() - timedelta(days=7)).strftime("%Y-%m-%d")

        # 收集 L3 每日总结
        rows = self.db.conn.execute(
            """SELECT id, draft, timestamp, emotion, dimension_tags
               FROM events WHERE source_dim='consolidated_daily'
               AND date(timestamp) >= ?
               ORDER BY timestamp ASC""",
            (week_ago,)
        ).fetchall()

        if not rows or len(rows) < 3:
            return None

        # 去重：本周是否已有
        this_week = datetime.now().strftime("%Y-W%W")
        existing = self.db.conn.execute(
            "SELECT id FROM events WHERE source_dim='consolidated_weekly' "
            "AND draft LIKE ?", (f"%{this_week}%",)
        ).fetchone()
        if existing:
            self.db.conn.execute("DELETE FROM events WHERE id=?", (existing["id"],))
            self.db.conn.commit()

        dailies = [dict(r) for r in rows]

        # 统计本周维度分布
        dim_count = {}
        all_drafts = []
        for d in dailies:
            all_drafts.append((d["draft"] or "")[:200])
            dt = d["dimension_tags"] or ""
            dims = json.loads(dt) if dt.startswith("[") else ([dt] if dt else [])
            for dim in dims:
                dim_count[dim] = dim_count.get(dim, 0) + 1

        top_dims = sorted(dim_count.items(), key=lambda x: x[1], reverse=True)[:3]
        dims_str = "、".join(f"{d}({c}天)" for d, c in top_dims)

        joined = "\n".join(f"【{d['timestamp'][:10]}】{d['draft'][:150]}" for d in dailies)
        default_l4 = f"""以下是用户最近 7 天的每日回顾。请整合成一段 150-200 字的「本周概览」。

要求：
1. 用「ta这周...」开头，写用户的行为、情绪、关注点
2. 如果有贯穿本周的深度话题——ta反复提起的、和你有重要对话的——用「你们这周聊得比较深的是...」单独提一下
3. 主线：{dims_str}
4. 情绪周变化、未解决的事

每日回顾：
{joined[:4000]}

直接返回本周概览文本。"""
        prompt = self._get_prompt("L4_weekly", default_l4)

        try:
            resp = self.llm_func([{"role": "user", "content": prompt}], temperature=0.5)
            if resp and len(resp) > 20:
                event_id = self._save_consolidated(
                    draft=f"【{this_week}】{resp.strip()[:600]}",
                    source_dim=Src.CONSOLIDATED_WEEKLY,
                    tags=["weekly_summary"],
                    dimension_tags=[d for d, _ in top_dims],
                    emotion="中性",
                    source_text=f"consolidated from {len(rows)} dailies"
                )
                self._log_consolidation("L4_weekly", len(rows), 1)
                logger.info(f"L4 weekly consolidated: {len(rows)} dailies → 1 weekly")
                return {"id": event_id, "draft": resp.strip()[:200], "daily_count": len(rows)}
        except Exception as e:
            logger.warning(f"L4 consolidation failed: {e}")
        return None

    # ==================== L5: 人物画像 ====================
    def consolidate_persona(self):
        """把 L3+L4 抽象为 L5 人物画像（和现有的 _compress_user_profile 互补）"""
        # 收集最近 30 天的 L3 和 L4
        month_ago = (datetime.now() - timedelta(days=30)).strftime("%Y-%m-%d")
        rows = self.db.conn.execute(
            """SELECT draft, source_dim, timestamp FROM events
               WHERE source_dim IN ('consolidated_daily','consolidated_weekly','bio_fact',
                                    'episode_pattern','episode_decision')
               AND draft != '' AND date(timestamp) >= ?
               ORDER BY timestamp DESC LIMIT 30""",
            (month_ago,)
        ).fetchall()

        if not rows or len(rows) < 5:
            return None

        facts = "\n".join(f"- {r['draft'][:120]}" for r in rows)

        # 取上一个画像版本做 diff
        prev = self.db.conn.execute(
            "SELECT value FROM kv_store WHERE key='user_profile'"
        ).fetchone()
        prev_text = prev["value"][:300] if prev else ""

        prompt = f"""根据以下关于**用户**的记忆，更新**用户画像**。用 150-200 字。

核心规则：只描述用户本人——ta的身份、性格、习惯、困扰、追求、变化趋势。
不要描述AI助手。但可以提及「ta倾向于在XX类话题上有深度对话」这类关于用户对话偏好的观察。

记忆：
{facts[:4000]}

{"上一个画像版本：" + prev_text if prev_text else ""}

{"有变化就在末尾标注变化趋势。" if prev_text else ""}
直接返回画像文本。"""

        try:
            resp = self.llm_func([{"role": "user", "content": prompt}], temperature=0.5)
            if resp and len(resp) > 30:
                # 存入 kv_store（和现有画像系统共用）
                self.db.conn.execute(
                    "INSERT OR REPLACE INTO kv_store (key, value) VALUES ('user_profile', ?)",
                    (resp.strip()[:600],)
                )
                # 也存一份到 events 作为可追溯的画像版本
                self._save_consolidated(
                    draft=resp.strip()[:600],
                    source_dim=Src.PERSONA_PROFILE,
                    tags=["persona", "L5"],
                    dimension_tags=["画像"],
                    emotion="中性",
                    source_text="consolidated from 30-day memory"
                )
                # 存档历史
                self.db.conn.execute(
                    "INSERT INTO profile_history (timestamp, profile_text, trigger_reason) VALUES (?, ?, ?)",
                    (datetime.now().isoformat(), resp.strip()[:600], "L5_consolidation")
                )
                self.db.conn.commit()
                self._log_consolidation("L5_persona", len(rows), 1)
                logger.info(f"L5 persona updated: {len(resp)} chars")
                return {"draft": resp.strip()[:200]}
        except Exception as e:
            logger.warning(f"L5 consolidation failed: {e}")
        return None

    # ==================== 全链路运行 ====================
    def run_all(self):
        """运行所有层级的固化（由 dream_loop 调用）"""
        results = {}

        # L3: 每日总结（取今天和昨天）
        for days_ago in [0, 1]:
            target = (datetime.now() - timedelta(days=days_ago)).strftime("%Y-%m-%d")
            r = self.consolidate_daily(target)
            if r:
                results[f"L3_{target}"] = r

        # L4: 每周模式（只在周日跑，或强制触发）
        if datetime.now().weekday() == 6:  # 周日
            r = self.consolidate_weekly()
            if r:
                results["L4_weekly"] = r

        # L5: 人物画像（每月1号跑）
        if datetime.now().day == 1:
            r = self.consolidate_persona()
            if r:
                results["L5_persona"] = r

        return results if results else None

    def force_consolidate_all(self):
        """强制运行全链路（手动触发）"""
        results = {}

        # L3
        for days_ago in range(7):
            target = (datetime.now() - timedelta(days=days_ago)).strftime("%Y-%m-%d")
            r = self.consolidate_daily(target)
            if r:
                results[f"L3_{target}"] = r

        # L4
        r = self.consolidate_weekly()
        if r:
            results["L4_weekly"] = r

        # L5
        r = self.consolidate_persona()
        if r:
            results["L5_persona"] = r

        return results

    # ==================== 辅助 ====================
    def _save_consolidated(self, draft, source_dim, tags, dimension_tags, emotion, source_text):
        """保存固化后的记忆"""
        # 存到 events 表
        cursor = self.db.conn.execute(
            """INSERT INTO events (text, draft, tags, entities, emotion,
               dimension_tags, sub_tags, source_text, source_dim, timestamp)
               VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?)""",
            (draft[:500], draft, json.dumps(tags), "[]",
             emotion, json.dumps(dimension_tags), json.dumps(tags),
             source_text[:300], source_dim, datetime.now().isoformat())
        )
        self.db.conn.commit()
        eid = cursor.lastrowid

        # 同步到向量库（如果有）
        if self.vector:
            try:
                self.vector.add_event(eid, draft[:500], {"tags": ",".join(tags)})
            except:
                pass

        return eid

    def _log_consolidation(self, level, input_count, output_count):
        try:
            self.db.conn.execute(
                "INSERT INTO consolidation_log (timestamp, level, input_count, output_count) "
                "VALUES (?,?,?,?)",
                (datetime.now().isoformat(), level, input_count, output_count)
            )
            self.db.conn.commit()
        except:
            pass

    def cleanup_noise(self):
        """清理重复的 thread_link、dream_loop、bio_fact 噪音

        每种类型只保留最新的 3 条，其余全部删除。
        这些是后台任务产生的元数据，堆积多了没有价值。
        """
        removed = 0
        try:
            for source in (Src.noise_set()):
                # 保留最新的 5 条，删除其余
                rows = self.db.conn.execute(
                    f"SELECT id FROM events WHERE source_dim='{source}' "
                    "ORDER BY timestamp DESC LIMIT -1 OFFSET 5"
                ).fetchall()
                for r in rows:
                    self.db.conn.execute("DELETE FROM events WHERE id=?", (r["id"],))
                    removed += 1

            self.db.conn.commit()
            logger.info(f"Noise cleanup: removed {removed} old items")
        except Exception as e:
            logger.warning(f"Cleanup failed: {e}")
        return {"removed": removed}

    def get_hierarchy(self, days=0):
        """获取五层记忆层次结构。days=0 表示不限时间"""
        since = (datetime.now() - timedelta(days=days)).isoformat() if days > 0 else "2000-01-01T00:00:00"
        result = {
            "L1_facts": [],
            "L2_episodes": [],
            "L3_dailies": [],
            "L4_weeklies": [],
            "L5_persona": None
        }

        # L1: 最近的事实
        rows = self.db.conn.execute(
            "SELECT id, draft, timestamp, emotion, dimension_tags FROM events "
            "WHERE source_dim IN ('episode_fact','dialogue_fact') AND draft != '' "
            "AND timestamp >= ? ORDER BY timestamp DESC LIMIT 20", (since,)
        ).fetchall()
        result["L1_facts"] = [self._row_to_dict(r) for r in rows]

        # 关系时刻
        rows = self.db.conn.execute(
            "SELECT id, draft, timestamp, emotion, dimension_tags FROM events "
            "WHERE source_dim IN ('rel_moment') AND draft != '' "
            "AND timestamp >= ? ORDER BY timestamp DESC LIMIT 5", (since,)
        ).fetchall()
        result["rel_moments"] = [self._row_to_dict(r) for r in rows]

        # L2: 最近的 episode
        rows = self.db.conn.execute(
            "SELECT id, draft, timestamp, emotion, dimension_tags FROM events "
            "WHERE source_dim IN ('episode_summary','dialogue_summary') AND draft != '' "
            "AND timestamp >= ? ORDER BY timestamp DESC LIMIT 10", (since,)
        ).fetchall()
        result["L2_episodes"] = [self._row_to_dict(r) for r in rows]

        # L3: 每日总结
        rows = self.db.conn.execute(
            "SELECT id, draft, timestamp, emotion, dimension_tags FROM events "
            "WHERE source_dim='consolidated_daily' AND draft != '' "
            "AND timestamp >= ? ORDER BY timestamp DESC LIMIT 14", (since,)
        ).fetchall()
        result["L3_dailies"] = [self._row_to_dict(r) for r in rows]

        # L4: 每周模式
        rows = self.db.conn.execute(
            "SELECT id, draft, timestamp, emotion, dimension_tags FROM events "
            "WHERE source_dim='consolidated_weekly' AND draft != '' "
            "AND timestamp >= ? ORDER BY timestamp DESC LIMIT 4", (since,)
        ).fetchall()
        result["L4_weeklies"] = [self._row_to_dict(r) for r in rows]

        # L5: 最新画像
        row = self.db.conn.execute(
            "SELECT value FROM kv_store WHERE key='user_profile'"
        ).fetchone()
        if row:
            result["L5_persona"] = row["value"]

        return result

    def _row_to_dict(self, r):
        dt = r["dimension_tags"] or ""
        try:
            dims = json.loads(dt) if dt.startswith("[") else ([dt] if dt else [])
        except:
            dims = []
        return {
            "id": r["id"],
            "draft": r["draft"] or "",
            "timestamp": r["timestamp"] or "",
            "emotion": r["emotion"] or "",
            "dimensions": dims
        }
