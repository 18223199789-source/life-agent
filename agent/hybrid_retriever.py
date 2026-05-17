"""
混合检索器 — BM25 关键词 + 向量语义 + 图扩展 + Cross-encoder 重排序
"""
import json, logging, re
from collections import defaultdict

logger = logging.getLogger(__name__)


class BM25Scorer:
    """简易 BM25 打分器"""

    def __init__(self, k1=1.5, b=0.75):
        self.k1 = k1
        self.b = b
        self.doc_len = {}
        self.doc_tfs = defaultdict(dict)  # did -> {term: freq}
        self.avgdl = 0
        self.idf = {}
        self.total_docs = 0

    def add_documents(self, docs):
        """docs = [(id, text), ...]"""
        self.total_docs = len(docs)
        total_len = 0
        df = defaultdict(int)

        for did, text in docs:
            terms = self._tokenize(text)
            length = len(terms)
            self.doc_len[did] = length
            total_len += length

            # Count term frequencies per document
            tf = defaultdict(int)
            for t in terms:
                tf[t] += 1
            self.doc_tfs[did] = dict(tf)

            # Document frequency
            for t in set(terms):
                df[t] += 1

        self.avgdl = total_len / max(self.total_docs, 1)
        for term, cnt in df.items():
            self.idf[term] = __import__('math').log(
                1 + (self.total_docs - cnt + 0.5) / (cnt + 0.5)
            )

    def search(self, query, top_k=20):
        """搜索并返回 [(doc_id, score), ...]"""
        query_terms = self._tokenize(query)
        scores = []

        for did, length in self.doc_len.items():
            score = 0
            for term in query_terms:
                if term not in self.idf:
                    continue
                tf = self.doc_tfs.get(did, {}).get(term, 0)
                if tf == 0:
                    continue
                numerator = self.idf[term] * tf * (self.k1 + 1)
                denominator = tf + self.k1 * (1 - self.b + self.b * length / self.avgdl)
                score += numerator / max(denominator, 0.01)
            if score > 0:
                scores.append((did, score))

        scores.sort(key=lambda x: x[1], reverse=True)
        return scores[:top_k]

    def _tokenize(self, text):
        """中文分词 + 英文分词 + 单字补充"""
        tokens = []
        # 中文按 1-4 字滑动窗口
        for i in range(len(text)):
            for n in [1, 2, 3, 4]:
                if i + n <= len(text):
                    w = text[i:i + n]
                    if re.match(r'[一-鿿]+$', w):
                        tokens.append(w)
                    elif re.match(r'[一-鿿]$', w):
                        tokens.append(w)
        # 英文单词
        tokens.extend(re.findall(r'[a-zA-Z0-9]+', text))
        return tokens


class HybridRetriever:
    """混合检索：BM25 + 向量 + 图扩展 + Cross-encoder"""

    def __init__(self, db, vector_store, entity_graph=None):
        self.db = db
        self.vector = vector_store
        self.entity_graph = entity_graph
        self.bm25 = None
        self._reranker = None
        self._bm25_docs = []

    def _get_reranker(self):
        # Disabled for now — model download blocks server on first request
        return None

    def _build_bm25(self):
        """从 DB 构建 BM25 索引"""
        rows = self.db.conn.execute(
            "SELECT id, draft FROM events WHERE draft IS NOT NULL AND draft != ''"
        ).fetchall()
        self._bm25_docs = [(r[0], r[1] or "") for r in rows]
        self.bm25 = BM25Scorer()
        self.bm25.add_documents(self._bm25_docs)

    def retrieve(self, query, n_results=8):
        """主检索入口"""
        if self.bm25 is None:
            self._build_bm25()

        all_results = {}
        seen = set()

        # Channel 1: BM25 关键词 + 图扩展增强查询
        boosted_query = query
        if self.entity_graph:
            expanded_terms = self.entity_graph.expand_query(query)
            if expanded_terms:
                boosted_query = query + " " + " ".join(expanded_terms[:5])

        bm25_results = self.bm25.search(boosted_query, top_k=30)
        for did, score in bm25_results:
            if did not in seen:
                all_results[did] = {"id": did, "bm25_score": score, "sources": ["bm25"]}
                seen.add(did)

        # Channel 2: 向量语义
        try:
            vec_results = self.vector.search(boosted_query, n_results=20)
            for r in vec_results:
                did = r.get("event_id") or r.get("id")
                if did and did not in seen:
                    all_results[did] = {"id": did, "vec_score": r.get("distance", 0.5), "sources": ["vector"]}
                    seen.add(did)
                elif did and did in all_results and "vector" not in all_results[did]["sources"]:
                    all_results[did]["vec_score"] = r.get("distance", 0.5)
                    all_results[did]["sources"].append("vector")
        except Exception as e:
            logger.warning(f"Vector search failed: {e}")

        # Channel 3: 图扩展单独搜（加分）
        if self.entity_graph:
            for term in (expanded_terms or [])[:5]:
                extra = self.bm25.search(term, top_k=10)
                for did, score in extra:
                    if did not in seen:
                        all_results[did] = {"id": did, "graph_score": score * 1.5, "sources": ["graph"]}
                        seen.add(did)

        # 融合打分
        fused = []
        for did, info in all_results.items():
            bm = info.get("bm25_score", 0)
            vec = 1.0 - min(info.get("vec_score", 0.5), 0.99)
            graph = info.get("graph_score", 0)

            n_sources = len(info.get("sources", []))
            multi_bonus = 1.0 + (n_sources - 1) * 0.3
            score = (bm * 0.3 + vec * 0.5 + graph * 0.2) * multi_bonus
            info["fused_score"] = score
            info["n_sources"] = n_sources
            fused.append(info)

        fused.sort(key=lambda x: x["fused_score"], reverse=True)

        # Rerank top candidates with cross-encoder
        reranker = self._get_reranker()
        if reranker and len(fused) > n_results:
            top_candidates = fused[:15]
            pairs = []
            for c in top_candidates:
                draft = self._get_draft(c["id"])
                if draft:
                    pairs.append([query, draft[:300]])
                else:
                    pairs.append([query, ""])

            if pairs:
                scores = reranker.predict(pairs)
                for i, c in enumerate(top_candidates):
                    c["rerank_score"] = float(scores[i])
                top_candidates.sort(key=lambda x: x.get("rerank_score", 0), reverse=True)
                fused = top_candidates + fused[15:]

        # Enrich with full event data + time decay
        enriched = []
        now = __import__('datetime').datetime.now()
        for r in fused[:n_results]:
            eid = r["id"]
            row = self.db.conn.execute(
                "SELECT id, draft, timestamp, emotion, dimension_tags, sub_tags, source_dim FROM events WHERE id=?",
                (eid,)
            ).fetchone()
            if row:
                # 时间衰减
                ts = row[2] or ""
                days = 99
                if ts:
                    try:
                        ts_dt = __import__('datetime').datetime.fromisoformat(ts[:19])
                        days = max(0, (now - ts_dt).days)
                    except: pass
                if days <= 1: decay = 1.0
                elif days <= 3: decay = 0.85
                elif days <= 7: decay = 0.7
                elif days <= 30: decay = 0.35
                else: decay = 0.1

                # 持久度保底：permanent 不掉到 0.6 以下，stable 不掉到 0.35 以下
                sd = row[6] or ""
                sub = row[5] or ""
                if "permanent" in sub or sd in ("bio_fact", "persona_profile"):
                    decay = max(decay, 0.6)
                elif "stable" in sub or sd in ("episode_decision", "consolidated_daily", "consolidated_weekly"):
                    decay = max(decay, 0.35)

                base_score = r.get("fused_score", 0)
                final_score = base_score * decay

                item = {
                    "event_id": row[0],
                    "text": row[1] or "",
                    "draft": row[1] or "",
                    "timestamp": ts,
                    "emotion": row[3] or "",
                    "dimension_tags": json.loads(row[4]) if row[4] and row[4].startswith("[") else [],
                    "sub_tags": sub,
                    "source_dim": sd,
                    "score": final_score,
                    "distance": 1.0 - final_score,
                    "salience": final_score,
                    "sources": r.get("sources", []),
                }
                enriched.append(item)

        # 按衰减后的分数重排
        enriched.sort(key=lambda x: x["salience"], reverse=True)
        return enriched

    def _get_draft(self, eid):
        row = self.db.conn.execute(
            "SELECT draft FROM events WHERE id=?", (eid,)
        ).fetchone()
        return row[0] if row else ""
