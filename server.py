import os
import json
from fastapi import FastAPI, UploadFile, File, HTTPException, Depends, status
from fastapi.security import HTTPBearer, HTTPAuthorizationCredentials
from fastapi.staticfiles import StaticFiles
from fastapi.responses import FileResponse
from pydantic import BaseModel
from typing import Optional, List
import uvicorn

from user_agent_manager import agent_manager
from storage.user_db import UserDB
from utils.auth import create_access_token, decode_access_token
from agent.session_manager import SessionManager

app = FastAPI(title="人生档案馆 API")
security = HTTPBearer()
user_db = UserDB()

BASE_DIR = os.path.dirname(os.path.abspath(__file__))
app.mount("/static", StaticFiles(directory=os.path.join(BASE_DIR, "static")), name="static")

# 活跃会话运行时状态缓存
active_sessions = {}  # conv_id -> {"chat_history": [...], "pending_draft": None or dict}

# ---------- 认证依赖 ----------
async def get_current_user(credentials: HTTPAuthorizationCredentials = Depends(security)):
    token = credentials.credentials
    payload = decode_access_token(token)
    if not payload or "user_id" not in payload:
        raise HTTPException(status_code=status.HTTP_401_UNAUTHORIZED, detail="Invalid token")
    user = user_db.get_user(payload["user_id"])
    if not user:
        raise HTTPException(status_code=status.HTTP_401_UNAUTHORIZED)
    return user

# ---------- 公开页面 ----------
@app.get("/")
async def root():
    return FileResponse(os.path.join(BASE_DIR, "static", "index.html"))

# ---------- 认证 API ----------
class RegisterRequest(BaseModel):
    username: str
    password: str

class LoginRequest(BaseModel):
    username: str
    password: str

@app.post("/api/auth/register")
async def register(req: RegisterRequest):
    success = user_db.create_user(req.username, req.password)
    if not success:
        raise HTTPException(status_code=400, detail="Username already exists")
    return {"message": "User created"}

@app.post("/api/auth/login")
async def login(req: LoginRequest):
    user = user_db.authenticate(req.username, req.password)
    if not user:
        raise HTTPException(status_code=401, detail="Invalid credentials")
    token = create_access_token({"user_id": user["id"], "username": user["username"]})
    return {"access_token": token, "token_type": "bearer", "user_id": user["id"]}

# ---------- LLM 配置 API ----------
class LLMConfigUpdate(BaseModel):
    provider: str
    api_key: str
    api_base: Optional[str] = None

@app.get("/api/user/llm_config")
async def get_llm_config(user=Depends(get_current_user)):
    config = user_db.get_llm_config(user["id"])
    # 不返回完整 api_key，只返回是否有 key
    return {
        "provider": config["provider"],
        "has_key": bool(config.get("api_key")),
        "api_base": config.get("api_base")
    }

@app.put("/api/user/llm_config")
async def update_llm_config(update: LLMConfigUpdate, user=Depends(get_current_user)):
    user_db.update_llm_config(user["id"], update.provider, update.api_key, update.api_base)
    # 更新该用户的 Agent 实例（如果已存在），强制下次请求时重建
    agent_manager.invalidate_agent(user["id"])
    return {"status": "ok"}

# ---------- 会话 API ----------
@app.get("/api/conversations")
async def list_conversations(user=Depends(get_current_user)):
    agent = agent_manager.get_agent(user["id"])
    session_mgr = SessionManager(agent.mem.db)
    return session_mgr.list_sessions()

@app.post("/api/conversations")
async def create_conversation(user=Depends(get_current_user)):
    agent = agent_manager.get_agent(user["id"])
    session_mgr = SessionManager(agent.mem.db)
    conv_id = session_mgr.create()
    active_sessions[conv_id] = {"chat_history": [], "pending_draft": None}
    return {"id": conv_id}

@app.delete("/api/conversations/{conv_id}")
async def delete_conversation(conv_id: str, user=Depends(get_current_user)):
    agent = agent_manager.get_agent(user["id"])
    session_mgr = SessionManager(agent.mem.db)
    session_mgr.delete(conv_id)
    if conv_id in active_sessions:
        del active_sessions[conv_id]
    return {"status": "ok"}

@app.get("/api/conversations/{conv_id}/messages")
async def get_conversation_messages(conv_id: str, user=Depends(get_current_user)):
    agent = agent_manager.get_agent(user["id"])
    session_mgr = SessionManager(agent.mem.db)
    return session_mgr.get_history(conv_id)

# ---------- 事件 API ----------
class UpdateEvent(BaseModel):
    text: Optional[str] = None
    draft: Optional[str] = None
    tags: Optional[List[str]] = None

@app.get("/api/events")
async def get_events(tag: Optional[str] = None, user=Depends(get_current_user)):
    agent = agent_manager.get_agent(user["id"])
    events = agent.get_all_events()
    if tag:
        events = [e for e in events if tag in e.get("tags", [])]
    return events

@app.get("/api/events/{event_id}")
async def get_event(event_id: int, user=Depends(get_current_user)):
    agent = agent_manager.get_agent(user["id"])
    ev = agent.get_event_detail(event_id)
    if not ev:
        raise HTTPException(status_code=404, detail="Event not found")
    return ev

@app.put("/api/events/{event_id}")
async def update_event(event_id: int, update: UpdateEvent, user=Depends(get_current_user)):
    agent = agent_manager.get_agent(user["id"])
    agent.update_event(event_id, new_draft=update.draft, new_tags=update.tags)
    return {"status": "ok"}

@app.delete("/api/events/{event_id}")
async def delete_event(event_id: int, user=Depends(get_current_user)):
    agent = agent_manager.get_agent(user["id"])
    agent.delete_event(event_id)
    return {"status": "ok"}

# ---------- 聊天 ----------
class ChatRequest(BaseModel):
    message: str
    conversation_id: Optional[str] = None

class ChatResponse(BaseModel):
    reply: str
    conversation_id: str
    pending_draft: bool
    draft_preview: Optional[str] = None
    questions: Optional[List[str]] = []

@app.post("/api/chat", response_model=ChatResponse)
async def chat(req: ChatRequest, user=Depends(get_current_user)):
    agent = agent_manager.get_agent(user["id"])
    session_mgr = SessionManager(agent.mem.db)

    conv_id = req.conversation_id
    if not conv_id:
        conv_id = session_mgr.create(f"关于 {req.message[:20]}...")
        active_sessions[conv_id] = {"chat_history": [], "pending_draft": None}
        session_mgr.add_message(conv_id, "user", req.message)
    else:
        if conv_id not in active_sessions:
            history = session_mgr.get_history(conv_id)
            active_sessions[conv_id] = {"chat_history": history, "pending_draft": None}
        session_mgr.add_message(conv_id, "user", req.message)

    state = active_sessions[conv_id]
    reply, new_history, new_draft = agent.process_message(
        req.message,
        chat_history=state["chat_history"],
        pending_draft=state["pending_draft"]
    )
    state["chat_history"] = new_history
    state["pending_draft"] = new_draft
    session_mgr.add_message(conv_id, "assistant", reply)

    if len(session_mgr.get_history(conv_id)) == 2:
        session_mgr.update_title(conv_id, req.message[:20])

    return ChatResponse(
        reply=reply,
        conversation_id=conv_id,
        pending_draft=new_draft is not None,
        draft_preview=new_draft["analysis"]["draft"] if new_draft else None,
        questions=new_draft["analysis"]["questions"] if new_draft else []
    )

# ---------- 探索 ----------
@app.get("/api/explore")
async def explore(question: str, user=Depends(get_current_user)):
    agent = agent_manager.get_agent(user["id"])
    answer = agent.explore_answer(question)
    return {"answer": answer}

# ---------- 历史上的今天 ----------
@app.get("/api/today_in_history")
async def today_in_history(user=Depends(get_current_user)):
    agent = agent_manager.get_agent(user["id"])
    events = agent.brain.get_today_in_history()
    for e in events:
        tags = e.get("tags", "")
        if isinstance(tags, str):
            try:
                e["tags"] = json.loads(tags) if tags else []
            except json.JSONDecodeError:
                e["tags"] = []
        elif not isinstance(tags, list):
            e["tags"] = []
    return events

# ---------- 实体网络 ----------
@app.get("/api/entity_network")
async def get_entity_network(user=Depends(get_current_user)):
    agent = agent_manager.get_agent(user["id"])
    return agent.entity_cache

@app.get("/api/entity_network/markdown")
async def get_entity_network_markdown(user=Depends(get_current_user)):
    agent = agent_manager.get_agent(user["id"])
    return {"markdown": agent.get_entity_network_markdown()}

@app.post("/api/entity_network/generate")
async def generate_entity_network(user=Depends(get_current_user)):
    agent = agent_manager.get_agent(user["id"])
    return agent.generate_entity_network()

@app.put("/api/entity_network")
async def update_entity_network(data: dict, user=Depends(get_current_user)):
    agent = agent_manager.get_agent(user["id"])
    if "markdown" in data:
        net = agent.parse_entity_markdown_to_network(data["markdown"])
        agent.update_entity_network(net)
    else:
        agent.update_entity_network(data)
    return {"status": "ok"}

# ---------- 里程碑 ----------
@app.get("/api/milestones")
async def get_milestones(user=Depends(get_current_user)):
    agent = agent_manager.get_agent(user["id"])
    return agent.milestone_cache

@app.get("/api/milestones/markdown")
async def get_milestones_markdown(user=Depends(get_current_user)):
    agent = agent_manager.get_agent(user["id"])
    return {"markdown": agent.get_milestones_markdown()}

@app.post("/api/milestones/generate")
async def generate_milestones(user=Depends(get_current_user)):
    agent = agent_manager.get_agent(user["id"])
    return agent.generate_life_milestones()

@app.put("/api/milestones")
async def update_milestones(data: dict, user=Depends(get_current_user)):
    agent = agent_manager.get_agent(user["id"])
    if "markdown" in data:
        md = agent.parse_milestones_markdown(data["markdown"])
        agent.update_milestones(md)
    else:
        agent.update_milestones(data)
    return {"status": "ok"}

# ---------- 导出 / 导入 ----------
@app.get("/api/export/markdown")
async def export_markdown(user=Depends(get_current_user)):
    agent = agent_manager.get_agent(user["id"])
    path = agent.export_markdown()
    return FileResponse(path, media_type="text/markdown", filename="life_archive.md")

@app.get("/api/export/json")
async def export_json(user=Depends(get_current_user)):
    agent = agent_manager.get_agent(user["id"])
    path = agent.export_json()
    return FileResponse(path, media_type="application/json", filename="life_archive.json")

@app.post("/api/import")
async def import_json(file: UploadFile = File(...), user=Depends(get_current_user)):
    agent = agent_manager.get_agent(user["id"])
    tmp_path = os.path.join(BASE_DIR, f"temp_{file.filename}")
    with open(tmp_path, "wb") as f:
        f.write(await file.read())
    class FakeFile:
        name = tmp_path
    result = agent.import_json_file(FakeFile())
    try:
        os.remove(tmp_path)
    except:
        pass
    return {"result": result}

if __name__ == "__main__":
    uvicorn.run(app, host="0.0.0.0", port=7860)