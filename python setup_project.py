#!/usr/bin/env python3
"""人生档案馆 V2 项目一键生成（稳健版）"""
import os

FILES = {}

# 需要用三引号的，统一用三单引号包裹，内部的三双引号不受影响
FILES["requirements.txt"] = '''gradio>=4.0
openai
python-dotenv
chromadb
sentence-transformers
networkx
sqlite-utils
pydantic
'''

FILES["utils/__init__.py"] = ""
FILES["storage/__init__.py"] = ""
FILES["agent/__init__.py"] = ""

FILES["utils/local_models.py"] = '''from sentence_transformers import SentenceTransformer

model = SentenceTransformer('all-MiniLM-L6-v2', device='cpu')

def embed_text(text: str) -> list:
    return model.encode(text).tolist()
'''

FILES["utils/privacy.py"] = '''import re
from typing import Dict, Tuple

def anonymize_text(text: str) -> Tuple[str, Dict[str, str]]:
    mapping = {}
    date_pattern = r'\\d{4}[-/]\\d{1,2}[-/]\\d{1,2}'
    for i, match in enumerate(re.findall(date_pattern, text)):
        placeholder = f'[DATE-{i}]'
        mapping[placeholder] = match
    text = re.sub(date_pattern, lambda m, i=iter(range(100)): f'[DATE-{next(i)}]', text)
    persons = ['张三', '李四', '王五', '晓敏']
    for i, person in enumerate(persons):
        if person in text:
            placeholder = f'[PERSON-{i}]'
            mapping[placeholder] = person
            text = text.replace(person, placeholder)
    return text, mapping

def deanonymize_text(text: str, mapping: Dict[str, str]) -> str:
    for k, v in mapping.items():
        text = text.replace(k, v)
    return text
'''

FILES["utils/llm_client.py"] = '''import os
from dotenv import load_dotenv
from openai import OpenAI
import json

load_dotenv()
client = OpenAI(
    api_key=os.getenv("DEEPSEEK_API_KEY"),
    base_url="https://api.deepseek.com/v1"
)

def get_llm_response(messages, model="deepseek-chat", temperature=0.5):
    try:
        response = client.chat.completions.create(
            model=model,
            messages=messages,
            temperature=temperature,
            response_format={"type": "json_object"}
        )
        return response.choices[0].message.content
    except Exception:
        try:
            response = client.chat.completions.create(
                model=model,
                messages=messages,
                temperature=temperature
            )
            return response.choices[0].message.content
        except Exception as e:
            print(f"LLM error: {e}")
            return json.dumps({"error": str(e)})
'''

FILES["storage/event_db.py"] = '''import sqlite3
import json
from datetime import datetime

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
        self.conn.commit()

    def add_event(self, text, draft=None, tags=None, entities=None, emotion=None, metadata=None):
        timestamp = datetime.now().isoformat()
        cursor = self.conn.execute(
            "INSERT INTO events (text, draft, timestamp, tags, entities, emotion, raw_metadata) VALUES (?,?,?,?,?,?,?)",
            (text, draft or text, timestamp, json.dumps(tags or []), json.dumps(entities or []), emotion, json.dumps(metadata or {}))
        )
        self.conn.commit()
        return cursor.lastrowid

    def get_by_tags(self, tags: list, limit=20):
        query = "SELECT * FROM events WHERE " + " OR ".join([f"tags LIKE '%{t}%'" for t in tags])
        rows = self.conn.execute(query + " ORDER BY timestamp DESC LIMIT ?", (limit,)).fetchall()
        return [dict(r) for r in rows]

    def search_by_keyword(self, keyword: str, limit=10):
        rows = self.conn.execute(
            "SELECT * FROM events WHERE text LIKE ? OR draft LIKE ? ORDER BY timestamp DESC LIMIT ?",
            (f"%{keyword}%", f"%{keyword}%", limit)
        ).fetchall()
        return [dict(r) for r in rows]

    def get_all(self, limit=100):
        return [dict(r) for r in self.conn.execute("SELECT * FROM events ORDER BY timestamp DESC LIMIT ?", (limit,)).fetchall()]
'''

FILES["storage/vector_store.py"] = '''import chromadb
from chromadb.config import Settings
from utils.local_models import embed_text

class VectorStore:
    def __init__(self, persist_dir="chroma_life"):
        self.client = chromadb.Client(Settings(
            chroma_db_impl="duckdb+parquet",
            persist_directory=persist_dir
        ))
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
'''

FILES["agent/graph_builder.py"] = '''import networkx as nx
import json

class GraphBuilder:
    def __init__(self, path="graph.json"):
        self.graph = nx.Graph()
        self.path = path
        self.load()

    def add_entities(self, event_id, entities: list):
        for ent in entities:
            node_id = f"{ent['type']}:{ent['name']}"
            if not self.graph.has_node(node_id):
                self.graph.add_node(node_id, type=ent['type'], name=ent['name'])
            self.graph.add_edge(f"event:{event_id}", node_id, relation='involves')
        self.save()

    def get_context_for_event(self, event_id):
        node = f"event:{event_id}"
        if not self.graph.has_node(node):
            return []
        neighbors = list(self.graph.neighbors(node))
        context = []
        for n in neighbors:
            ntype = self.graph.nodes[n].get('type')
            if ntype != 'event':
                events = [nbr for nbr in self.graph.neighbors(n) if nbr.startswith('event:')]
                context.append({
                    'entity': n,
                    'related_events': events
                })
        return context

    def save(self):
        data = nx.node_link_data(self.graph)
        with open(self.path, 'w', encoding='utf-8') as f:
            json.dump(data, f, ensure_ascii=False, indent=2)

    def load(self):
        try:
            with open(self.path, 'r') as f:
                data = json.load(f)
            self.graph = nx.node_link_graph(data)
        except FileNotFoundError:
            pass
'''

FILES["agent/understanding_engine.py"] = '''from utils.llm_client import get_llm_response
import json

class UnderstandingEngine:
    @staticmethod
    def analyze(user_input, related_events_context=""):
        prompt = f"""你是记忆理解专家。基于以下用户输入和历史相关记忆，提取结构化信息。
历史记忆片段：{related_events_context if related_events_context else "无"}
用户输入：{user_input}

请以JSON返回：
{{
  "draft": "用第一人称写出完整、温暖的事件描述",
  "entities": [{{"type": "person/location/organization/object", "name": "..."}}],
  "emotion": "正面/负面/中性",
  "tags": ["标签"],
  "questions": ["需要确认的点"],
  "summary": "一句话概括"
}}"""
        messages = [{"role":"system","content":"你是精准的记忆分析器。"},
                   {"role":"user","content":prompt}]
        resp = get_llm_response(messages)
        try:
            return json.loads(resp)
        except:
            return {
                "draft": user_input,
                "entities": [],
                "emotion": "neutral",
                "tags": [],
                "questions": [],
                "summary": user_input[:50]
            }
'''

FILES["agent/memory_manager.py"] = '''from storage.event_db import EventDB
from storage.vector_store import VectorStore
from agent.graph_builder import GraphBuilder
from agent.understanding_engine import UnderstandingEngine
from utils.privacy import anonymize_text, deanonymize_text

class MemoryManager:
    def __init__(self):
        self.db = EventDB()
        self.vector = VectorStore()
        self.graph = GraphBuilder()
        self.engine = UnderstandingEngine()

    def process_new_memory(self, raw_text: str):
        safe_text, mapping = anonymize_text(raw_text) if raw_text else (raw_text, {})
        related = self.vector.search(raw_text, n_results=3)
        context_str = "\\n".join([r['text'] for r in related])
        analysis = self.engine.analyze(raw_text, context_str)
        if mapping:
            analysis['draft'] = deanonymize_text(analysis['draft'], mapping)
            analysis['entities'] = self._restore_entities(analysis['entities'], mapping)
        event_id = self.db.add_event(
            text=raw_text,
            draft=analysis['draft'],
            tags=analysis['tags'],
            entities=analysis['entities'],
            emotion=analysis.get('emotion'),
            metadata={}
        )
        self.vector.add_event(event_id, analysis['draft'], {"tags": ",".join(analysis['tags'])})
        self.graph.add_entities(event_id, analysis.get('entities', []))
        return event_id, analysis

    def search_memories(self, query, top_k=10):
        vec_results = self.vector.search(query, top_k)
        kw_results = self.db.search_by_keyword(query, top_k)
        combined = {r['id']: r for r in vec_results}
        for r in kw_results:
            combined[str(r['id'])] = {'id': str(r['id']), 'text': r['draft'] or r['text'], 'metadata': {'tags': r['tags']}}
        return list(combined.values())[:top_k]

    def get_timeline(self, limit=50):
        return self.db.get_all(limit)

    def _restore_entities(self, entities, mapping):
        for ent in entities:
            ent['name'] = deanonymize_text(ent['name'], mapping)
        return entities
'''

FILES["agent/proactive_brain.py"] = '''from storage.event_db import EventDB
from datetime import datetime

class ProactiveBrain:
    def __init__(self, db: EventDB):
        self.db = db

    def get_today_in_history(self):
        today = datetime.now()
        month = today.strftime("%m")
        day = today.strftime("%d")
        rows = self.db.conn.execute(
            "SELECT * FROM events WHERE strftime('%m', timestamp) = ? AND strftime('%d', timestamp) = ? ORDER BY timestamp",
            (month, day)
        ).fetchall()
        return [dict(r) for r in rows]
'''

FILES["agent_core.py"] = '''from agent.memory_manager import MemoryManager
from agent.proactive_brain import ProactiveBrain

class LifeAgentV2:
    def __init__(self):
        self.mem = MemoryManager()
        self.brain = ProactiveBrain(self.mem.db)
        self.pending_draft = None

    def start_session(self):
        today_events = self.brain.get_today_in_history()
        if today_events:
            return f"📅 历史上的今天你有 {len(today_events)} 条记忆。要不要看看？"
        return "👋 今天想记录什么故事？"

    def process_message(self, user_input):
        if self.pending_draft:
            return self._handle_confirmation(user_input)
        else:
            return self._start_new_memory(user_input)

    def _start_new_memory(self, text):
        event_id, analysis = self.mem.process_new_memory(text)
        self.pending_draft = {
            "event_id": event_id,
            "draft": analysis['draft'],
            "questions": analysis['questions'],
            "tags": analysis['tags']
        }
        reply = f"📝 我帮你整理了一下：\\n\\n{analysis['draft']}\\n\\n"
        if analysis['questions']:
            reply += "❓ 还想确认：\\n" + "\\n".join(f"· {q}" for q in analysis['questions'])
        else:
            reply += "如果没问题，回复“确认”我就保存啦。"
        return reply

    def _handle_confirmation(self, feedback):
        fb = feedback.strip().lower()
        if fb in ['确认', 'ok', '好', 'yes']:
            self.pending_draft = None
            return "✅ 已永久保存！继续说吧。"
        elif fb in ['取消', '放弃']:
            self.mem.db.conn.execute("DELETE FROM events WHERE id=?", (self.pending_draft['event_id'],))
            self.mem.db.conn.commit()
            self.pending_draft = None
            return "🗑️ 已丢弃。"
        else:
            return "✏️ 修改功能开发中，请重新描述或回复确认/取消。"

    def search(self, query):
        return self.mem.search_memories(query)
'''

FILES["ui_gradio.py"] = '''import gradio as gr
from agent_core import LifeAgentV2

agent = LifeAgentV2()

def chat_fn(message, history):
    if not message.strip():
        return history, ""
    bot_resp = agent.process_message(message)
    history.append({"role": "user", "content": message})
    history.append({"role": "assistant", "content": bot_resp})
    return history, ""

def search_fn(query):
    results = agent.search(query)
    if not results:
        return "没有找到相关记忆。"
    return "\\n\\n".join(f"📌 {r['text']}" for r in results)

def today_fn():
    events = agent.brain.get_today_in_history()
    if not events:
        return "📭 今天没有历史上的记忆。"
    return "\\n\\n".join(f"📅 {e['timestamp'][:10]}\\n{e['draft'][:150]}..." for e in events)

with gr.Blocks(title="人生档案馆 V2") as demo:
    gr.Markdown("# 🧠 人生档案馆 V2 · 你的第二大脑")
    with gr.Tab("记录"):
        chatbot = gr.Chatbot(type="messages", height=500)
        msg = gr.Textbox(label="说出你的故事", placeholder="昨天和晓敏吃了顿川菜...")
        send_btn = gr.Button("发送")
        send_btn.click(chat_fn, [msg, chatbot], [chatbot, msg])
        msg.submit(chat_fn, [msg, chatbot], [chatbot, msg])
    with gr.Tab("探索"):
        search_box = gr.Textbox(label="搜索你的记忆")
        search_output = gr.Textbox(label="结果", interactive=False, lines=10)
        search_box.submit(search_fn, search_box, search_output)
    with gr.Tab("历史上的今天"):
        gr.Button("查看").click(today_fn, outputs=gr.Markdown())

if __name__ == "__main__":
    demo.launch()
'''

FILES["main.py"] = '''if __name__ == "__main__":
    from ui_gradio import demo
    demo.launch(server_name="127.0.0.1", server_port=7860)
'''

def create_project():
    for folder in ["utils", "storage", "agent"]:
        os.makedirs(folder, exist_ok=True)
    for filepath, content in FILES.items():
        with open(filepath, "w", encoding="utf-8") as f:
            f.write(content.lstrip("\n"))
        print(f"✅ 已创建 {filepath}")
    print("\n🚀 项目生成完毕！")
    print("1. 创建 .env 文件，写入 DEEPSEEK_API_KEY=你的key")
    print("2. pip install -r requirements.txt")
    print("3. python main.py 启动")

if __name__ == "__main__":
    create_project()