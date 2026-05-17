from storage.event_db import EventDB
from storage.vector_store import VectorStore
from agent.graph_builder import GraphBuilder
from agent.understanding_engine import UnderstandingEngine
from utils.privacy import anonymize_text, deanonymize_text
import logging

logger = logging.getLogger(__name__)

class MemoryManager:
    def __init__(self, user_id: int, db_path: str, chroma_dir: str, graph_path: str, llm_func):
        """
        llm_func: 函数签名 (messages, temperature) -> str，用于调用 LLM
        """
        self.user_id = user_id
        self.db = EventDB(db_path)
        self.vector = VectorStore(persist_dir=chroma_dir)
        self.graph = GraphBuilder(path=graph_path)
        self.engine = UnderstandingEngine()
        self.llm_func = llm_func   # 由上层注入

    def process_new_memory(self, raw_text: str):
        safe_text, mapping = anonymize_text(raw_text) if raw_text else (raw_text, {})
        related = self.vector.search(raw_text, n_results=3)
        context_str = "\n".join([r['text'] for r in related])
        # 调用引擎时传入 llm_func
        analysis = self.engine.analyze(raw_text, context_str, self.llm_func)
        if mapping:
            analysis['draft'] = deanonymize_text(analysis['draft'], mapping)
            analysis['entities'] = self._restore_entities(analysis['entities'], mapping)
        event_id = self.db.add_event(
            text=raw_text,
            draft=analysis['draft'],
            tags=analysis['tags'],
            entities=analysis.get('entities', []),
            emotion=analysis.get('emotion'),
            metadata={}
        )
        self.vector.add_event(event_id, analysis['draft'], {"tags": ",".join(analysis['tags'])})
        self.graph.add_entities(event_id, analysis.get('entities', []))
        return event_id, analysis

    def save_new_memory_with_text(self, raw_text, draft, tags, entities, emotion,
                                   dimension_tags=None, sub_tags=None, summary_batch_id=0,
                                   source_text="", source_dim="global"):
        event_id = self.db.add_event(
            text=raw_text,
            draft=draft,
            tags=tags,
            entities=entities,
            emotion=emotion,
            metadata={},
            dimension_tags=dimension_tags,
            sub_tags=sub_tags,
            summary_batch_id=summary_batch_id,
            source_text=source_text,
            source_dim=source_dim
        )
        self.vector.add_event(event_id, draft, {"tags": ",".join(tags)})
        self.graph.add_entities(event_id, entities)
        if entities:
            for name in entities:
                try:
                    self.db.upsert_relation_person(name, draft[:80] if draft else "")
                except Exception as ex:
                    logger.warning(f"Relation upsert skipped for {name}: {ex}")
        return event_id

    def delete_event(self, event_id):
        self.db.delete_event(event_id)
        self.vector.delete_event(event_id)
        self.graph.remove_event(event_id)

    def search_memories(self, query, top_k=10):
        vec_results = self.vector.search(query, top_k)
        kw_results = self.db.search_by_keyword(query, top_k)
        combined = {r['id']: r for r in vec_results}
        for r in kw_results:
            combined[str(r['id'])] = {
                'id': str(r['id']),
                'text': r['draft'] or r['text'],
                'metadata': {'tags': r['tags']}
            }
        return list(combined.values())[:top_k]

    def get_timeline(self, limit=50):
        return self.db.get_all(limit)

    def _restore_entities(self, entities, mapping):
        for ent in entities:
            ent['name'] = deanonymize_text(ent['name'], mapping)
        return entities