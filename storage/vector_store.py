import chromadb
from chromadb.config import Settings
from utils.local_models import embed_text
import logging

logger = logging.getLogger(__name__)

class VectorStore:
    def __init__(self, persist_dir="chroma_life"):
        self.client = chromadb.PersistentClient(path=persist_dir)
        self.collection = self.client.get_or_create_collection(
            name="life_events",
            metadata={"hnsw:space": "cosine"}
        )

    def add_event(self, event_id: int, text: str, metadata: dict = None):
        embedding = embed_text(text)
        self.collection.add(
            embeddings=[embedding],
            documents=[text],
            metadatas=[metadata or {}],
            ids=[str(event_id)]
        )

    def search(self, query: str, n_results=5) -> list:
        query_emb = embed_text(query)
        results = self.collection.query(query_embeddings=[query_emb], n_results=n_results)
        output = []
        for i in range(len(results['ids'][0])):
            output.append({
                'id': results['ids'][0][i],
                'text': results['documents'][0][i],
                'metadata': results['metadatas'][0][i],
                'distance': results['distances'][0][i] if results['distances'] else None
            })
        return output

    def delete_event(self, event_id: int):
        try:
            self.collection.delete(ids=[str(event_id)])
            logger.info(f"Deleted vector for event {event_id}")
        except Exception as e:
            logger.error(f"Failed to delete vector {event_id}: {e}")

    def update_event(self, event_id: int, new_text: str, metadata: dict = None):
        self.delete_event(event_id)
        self.add_event(event_id, new_text, metadata)