"""
Multi-signal 记忆检索器 — 三路并行搜索 + RRF 融合

ChromaDB 语义向量 + SQLite FTS5 关键词 + 实体名精确匹配
三路结果用 Reciprocal Rank Fusion 加权融合
"""

import re
import json
import logging
from datetime import datetime

logger = logging.getLogger(__name__)


class MemoryRetriever:
    """三通道记忆检索，补足纯向量搜索的召回盲区"""

    # 停用词——FTS5 搜索时跳过
    STOP_WORDS = {"的", "了", "是", "我", "你", "他", "她", "它", "们", "在", "有",
                  "和", "就", "不", "人", "都", "一", "一个", "上", "也", "很", "到", "说",
                  "要", "去", "会", "着", "没", "看", "好", "自己", "这", "那", "吗", "呢", "吧"}

    def __init__(self, db, vector_store):
        self.db = db
        self.vector = vector_store
        self._ensure_fts5()

    def _ensure_fts5(self):
        """确保 FTS5 全文索引存在（独立表，非外部内容）"""
        try:
            # 检查表是否存在
            exists = self.db.conn.execute(
                "SELECT name FROM sqlite_master WHERE type='table' AND name='events_fts'"
            ).fetchone()
            if not exists:
                self.db.conn.execute(
                    "CREATE VIRTUAL TABLE events_fts USING fts5("
                    "event_id, draft"
                    ")"
                )
                # 全量同步
                self.db.conn.execute(
                    "INSERT INTO events_fts(event_id, draft) "
                    "SELECT id, draft FROM events WHERE draft != ''"
                )
                self.db.conn.commit()
                logger.info("FTS5 index created and populated")
            else:
                # 增量同步：补上 events 中有但 fts 中没有的记录
                try:
                    self.db.conn.execute(
                        "INSERT INTO events_fts(event_id, draft) "
                        "SELECT e.id, e.draft FROM events e "
                        "WHERE e.draft != '' AND e.id NOT IN "
                        "(SELECT CAST(fts.event_id AS INTEGER) FROM events_fts fts "
                        "WHERE fts.event_id != '' AND fts.event_id = CAST(e.id AS TEXT))"
                    )
                    self.db.conn.commit()
                except Exception:
                    pass
        except Exception as e:
            logger.warning(f"FTS5 setup failed: {e}")

    def sync_fts_index(self, event_id, draft):
        """新增或更新单条 FTS 记录"""
        try:
            # 先删后插
            self.db.conn.execute(
                "DELETE FROM events_fts WHERE event_id = ?", (str(event_id),)
            )
            if draft and len(draft) > 3:
                self.db.conn.execute(
                    "INSERT INTO events_fts(event_id, draft) VALUES (?, ?)",
                    (str(event_id), draft)
                )
            self.db.conn.commit()
        except Exception:
            pass

    def retrieve(self, query, n_results=12):
        """
        三路并行搜索 → RRF 融合 → 返回 top 结果

        Returns:
            [{"event_id": ..., "text": ..., "dimension_tags": [...], "timestamp": ..., "distance": ...}, ...]
        """
        # Channel 1: ChromaDB 语义搜索
        vector_results = self._vector_search(query, n_results)

        # Channel 2: SQLite FTS5 关键词搜索
        keyword_results = self._fts5_search(query, n_results)

        # Channel 3: 实体名精确匹配
        entity_results = self._entity_search(query, n_results)

        # RRF 融合
        fused = self._rrf_fusion(vector_results, keyword_results, entity_results)

        # 补全时间戳和维度标签
        enriched = self._enrich_results(fused)

        logger.info(
            f"Retrieval: vector={len(vector_results)} kw={len(keyword_results)} "
            f"entity={len(entity_results)} → fused={len(enriched)}"
        )
        return enriched

    def _vector_search(self, query, n_results):
        """ChromaDB 语义向量搜索"""
        try:
            raw = self.vector.search(query, n_results=n_results)
            results = []
            for r in raw:
                results.append({
                    "event_id": r.get("event_id") or r.get("id", ""),
                    "text": r.get("text", ""),
                    "distance": r.get("distance", 1.0),
                    "source": "vector"
                })
            return results
        except Exception as e:
            logger.warning(f"Vector search failed: {e}")
            return []

    def _fts5_search(self, query, n_results):
        """SQLite FTS5 全文关键词搜索"""
        try:
            # 提取有意义的词（去停用词，取 2-8 字的中文词）
            keywords = self._extract_keywords(query)
            if not keywords:
                return []

            # 用 OR 连接所有关键词做 MATCH
            fts_query = " OR ".join(keywords)
            rows = self.db.conn.execute(
                """SELECT e.id as event_id, e.draft as text, e.timestamp, e.dimension_tags,
                   rank as relevance
                   FROM events_fts
                   JOIN events e ON CAST(events_fts.event_id AS INTEGER) = e.id
                   WHERE events_fts MATCH ?
                   AND e.draft != ''
                   ORDER BY rank
                   LIMIT ?""",
                (fts_query, n_results)
            ).fetchall()

            results = []
            for r in rows:
                results.append({
                    "event_id": r["event_id"],
                    "text": r["text"] or "",
                    "timestamp": r["timestamp"] or "",
                    "relevance": r["relevance"],
                    "source": "fts5"
                })
            return results
        except Exception as e:
            # FTS5 may fail on syntax errors with special chars in query
            logger.warning(f"FTS5 search failed: {e}")
            return []

    def _entity_search(self, query, n_results):
        """实体名精确/模糊匹配搜索"""
        try:
            # 从 query 中提取可能的实体名（2-4 个中文字符的连续片段）
            entities = re.findall(r'[一-鿿]{2,4}', query)
            if not entities:
                return []

            # 排除停用词和常见词
            meaningful = [e for e in entities if e not in self.STOP_WORDS and len(e) >= 2]
            if not meaningful:
                return []

            # 用 LIKE 查 events 表和 relation_persons 表
            results = []
            seen_ids = set()

            for entity in meaningful[:5]:  # 最多查 5 个实体
                # 查 events 的 draft 和 tags
                rows = self.db.conn.execute(
                    """SELECT id as event_id, draft as text, timestamp, dimension_tags
                       FROM events WHERE (draft LIKE ? OR tags LIKE ?) AND draft != ''
                       ORDER BY timestamp DESC LIMIT ?""",
                    (f"%{entity}%", f"%{entity}%", n_results // len(meaningful[:3]) or 1)
                ).fetchall()
                for r in rows:
                    if r["event_id"] not in seen_ids:
                        seen_ids.add(r["event_id"])
                        results.append({
                            "event_id": r["event_id"],
                            "text": r["text"] or "",
                            "timestamp": r["timestamp"] or "",
                            "source": "entity",
                            "matched_entity": entity
                        })

            # 也查 relation_persons
            for entity in meaningful[:3]:
                persons = self.db.conn.execute(
                    "SELECT name FROM relation_persons WHERE name LIKE ? LIMIT 3",
                    (f"%{entity}%",)
                ).fetchall()
                for p in persons:
                    name = p["name"]
                    rows = self.db.conn.execute(
                        """SELECT id as event_id, draft as text, timestamp, dimension_tags
                           FROM events WHERE (draft LIKE ? OR tags LIKE ?) AND draft != ''
                           ORDER BY timestamp DESC LIMIT 5""",
                        (f"%{name}%", f"%{name}%")
                    ).fetchall()
                    for r in rows:
                        if r["event_id"] not in seen_ids:
                            seen_ids.add(r["event_id"])
                            results.append({
                                "event_id": r["event_id"],
                                "text": r["text"] or "",
                                "timestamp": r["timestamp"] or "",
                                "source": "entity",
                                "matched_entity": name
                            })

            return results
        except Exception as e:
            logger.warning(f"Entity search failed: {e}")
            return []

    def _rrf_fusion(self, *result_lists, k=60):
        """Reciprocal Rank Fusion — 多路结果融合排序"""
        scores = {}

        for result_list in result_lists:
            for rank, item in enumerate(result_list):
                eid = item.get("event_id", "")
                if not eid:
                    text = item.get("text", "")
                    eid = f"text:{hash(text)}" if text else None
                if not eid:
                    continue
                rrf_score = item.get("rrf_base", 1.0) / (k + rank + 1)
                if eid in scores:
                    # 多路命中加权
                    scores[eid]["score"] += rrf_score * 1.2
                    scores[eid]["hits"] += 1
                else:
                    scores[eid] = {
                        "event_id": eid,
                        "text": item.get("text", ""),
                        "score": rrf_score,
                        "hits": 1,
                        "sources": [item.get("source", "unknown")]
                    }
                # 多源附加分
                src = item.get("source", "")
                if src and src not in scores[eid]["sources"]:
                    scores[eid]["sources"].append(src)

        # 按分数排序，多路命中加分
        ranked = sorted(scores.values(), key=lambda x: x["score"] * (1 + 0.3 * (x["hits"] - 1)), reverse=True)
        return ranked

    def _extract_keywords(self, text):
        """从查询中提取有意义的关键词"""
        # 提取中文词（2-8字）
        words = re.findall(r'[一-鿿]{2,8}', text)
        # 去停用词
        keywords = [w for w in words if w not in self.STOP_WORDS]
        # 按长度排序（长词更有意义）
        keywords.sort(key=lambda w: len(w), reverse=True)
        return keywords[:10]

    def _enrich_results(self, fused_results):
        """补全时间戳和维度标签"""
        enriched = []
        for item in fused_results:
            eid = item.get("event_id", "")
            if not eid or not str(eid).isdigit():
                enriched.append(item)
                continue
            try:
                row = self.db.conn.execute(
                    "SELECT timestamp, dimension_tags, draft, emotion, sub_tags, source_dim FROM events WHERE id=?",
                    (int(eid),)
                ).fetchone()
                if row:
                    ts = row["timestamp"] or ""
                    dt_raw = row["dimension_tags"] or ""
                    dim_tags = []
                    if dt_raw:
                        try:
                            dim_tags = json.loads(dt_raw) if dt_raw else []
                        except Exception:
                            dim_tags = [dt_raw] if dt_raw else []
                    item["timestamp"] = ts
                    item["dimension_tags"] = dim_tags
                    item["text"] = row["draft"] or item.get("text", "")
                    item["emotion"] = row["emotion"] or ""
                    item["sub_tags"] = row["sub_tags"] or ""
                    item["source_dim"] = row["source_dim"] or ""
            except Exception:
                pass
            enriched.append(item)
        return enriched

    def refresh_fts_index(self):
        """全量重建 FTS5 索引"""
        try:
            self.db.conn.execute("DELETE FROM events_fts")
            self.db.conn.execute(
                "INSERT INTO events_fts(event_id, draft, dimension_tags, source_text) "
                "SELECT id, draft, dimension_tags, '' FROM events WHERE draft != ''"
            )
            self.db.conn.commit()
            logger.info("FTS5 index rebuilt")
        except Exception as e:
            logger.warning(f"FTS5 rebuild failed: {e}")
