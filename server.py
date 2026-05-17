import os, json, logging, asyncio, threading, time, requests
from contextlib import asynccontextmanager
from datetime import datetime, timedelta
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

security = HTTPBearer()
user_db = UserDB()
logger = logging.getLogger(__name__)

BASE_DIR = os.path.dirname(os.path.abspath(__file__))
active_sessions = {}
_bg_task = None


async def background_inactivity_checker():
    while True:
        await asyncio.sleep(30)
        try:
            for conv_id in list(active_sessions.keys()):
                state = active_sessions.get(conv_id)
                if not state or not state.get("user_id"): continue
                agent = agent_manager.get_agent(state["user_id"])
                if not agent: continue
                config = agent.mem.db.get_memory_summary_config()
                if config.get("mode") != "inactivity": continue
                result = agent.check_and_summarize(conv_id)
                if result and result.get("saved_count", 0) > 0:
                    agent.mem.db.set_memory_summary_config({"last_message_at": datetime.now().isoformat()})
        except asyncio.CancelledError: break
        except Exception as e: logger.warning(f"BG checker error: {e}")


def start_outreach_scheduler():
    def _send_via_bridge(message: str):
        """通过 QQ 桥接器的内部 HTTP 发送消息"""
        try:
            r = requests.post("http://127.0.0.1:7870/send",
                            json={"message": message}, timeout=10)
            return r.status_code == 200
        except Exception as e:
            logger.warning(f"Bridge send failed: {e}")
            return False

    def _loop():
        while True:
            time.sleep(600)
            try:
                for uid in list(agent_manager._agents.keys()):
                    agent = agent_manager._agents.get(uid)
                    if agent:
                        result = agent.check_outreach()
                        if result and isinstance(result, str) and len(result) > 2:
                            logger.info(f"Outreach triggered: {result[:60]}...")
                            _send_via_bridge(result)
            except Exception as e:
                logger.warning(f"Outreach scheduler error: {e}")
    t = threading.Thread(target=_loop, daemon=True)
    t.start()


@asynccontextmanager
async def lifespan(app: FastAPI):
    global _bg_task
    _bg_task = asyncio.create_task(background_inactivity_checker())
    start_outreach_scheduler()
    logger.info("Background services started")
    yield
    if _bg_task:
        _bg_task.cancel()
        try: await _bg_task
        except asyncio.CancelledError: pass


app = FastAPI(title="Life Agent API", lifespan=lifespan)
app.mount("/static", StaticFiles(directory=os.path.join(BASE_DIR, "static")), name="static")


# ==================== Auth ====================
async def get_current_user(credentials: HTTPAuthorizationCredentials = Depends(security)):
    payload = decode_access_token(credentials.credentials)
    if not payload or "user_id" not in payload:
        raise HTTPException(status_code=status.HTTP_401_UNAUTHORIZED, detail="Invalid token")
    user = user_db.get_user(payload["user_id"])
    if not user: raise HTTPException(status_code=status.HTTP_401_UNAUTHORIZED)
    return user


@app.get("/")
async def root():
    return FileResponse(os.path.join(BASE_DIR, "static", "index.html"))


class RegisterRequest(BaseModel):
    username: str
    password: str


class LoginRequest(BaseModel):
    username: str
    password: str


@app.post("/api/auth/register")
async def register(req: RegisterRequest):
    success = user_db.create_user(req.username, req.password)
    if not success: raise HTTPException(status_code=400, detail="Username already exists")
    user = user_db.authenticate(req.username, req.password)
    user_db.init_profile(user["id"])
    token = create_access_token({"user_id": user["id"], "username": user["username"]})
    return {"access_token": token, "token_type": "bearer", "user_id": user["id"], "ceremony_completed": False}


@app.post("/api/auth/login")
async def login(req: LoginRequest):
    user = user_db.authenticate(req.username, req.password)
    if not user: raise HTTPException(status_code=401, detail="Invalid credentials")
    token = create_access_token({"user_id": user["id"], "username": user["username"]})
    ceremony_done = user_db.is_ceremony_completed(user["id"])
    return {"access_token": token, "token_type": "bearer", "user_id": user["id"], "ceremony_completed": ceremony_done}


@app.get("/api/auth/me")
async def get_me(user=Depends(get_current_user)):
    return {"id": user["id"], "username": user["username"]}


# ==================== User Profile ====================
@app.get("/api/user/profile")
async def get_user_profile(user=Depends(get_current_user)):
    profile = user_db.get_profile(user["id"])
    return profile or {"system_role": "", "avatar_name": "", "north_star": ""}


class UpdateProfileNameRequest(BaseModel):
    avatar_name: str


@app.put("/api/user/profile")
async def update_profile_name(req: UpdateProfileNameRequest, user=Depends(get_current_user)):
    name = req.avatar_name.strip()
    if not name: raise HTTPException(status_code=400, detail="名称不能为空")
    user_db.update_avatar_name(user["id"], name)
    agent = agent_manager.get_agent(user["id"])
    if agent and agent.profile: agent.profile["avatar_name"] = name
    return {"status": "ok", "avatar_name": name}


# ==================== Ceremony ====================
class CeremonyData(BaseModel):
    system_role: str
    avatar_name: str = ""
    north_star: str = ""


@app.get("/api/ceremony/check")
async def check_ceremony(user=Depends(get_current_user)):
    completed = user_db.is_ceremony_completed(user["id"])
    profile = user_db.get_profile(user["id"]) if completed else None
    return {"completed": completed, "profile": profile}


@app.post("/api/ceremony/save")
async def save_ceremony(data: CeremonyData, user=Depends(get_current_user)):
    user_db.save_ceremony(user["id"], data.system_role, data.avatar_name, data.north_star)
    return {"status": "ok"}


# ==================== Affinity ====================
@app.get("/api/affinity")
async def get_affinity(user=Depends(get_current_user)):
    agent = agent_manager.get_agent(user["id"])
    name = agent.profile.get("avatar_name", "小悟")
    return {"affinity": agent.affinity, "name": name, "mood": agent.mood}


@app.get("/api/conversation/health")
async def get_conversation_health(days: int = 7, user=Depends(get_current_user)):
    return agent_manager.get_agent(user["id"]).get_conversation_health(days)


# ==================== Personality ====================
class PersonalitySwitchRequest(BaseModel):
    personality_id: str


class CreatePersonalityRequest(BaseModel):
    id: str
    name: str
    description: str = ""
    prompt: str = ""
    examples: str = ""


class UpdatePersonalityRequest(BaseModel):
    name: Optional[str] = None
    description: Optional[str] = None
    prompt: Optional[str] = None
    examples: Optional[str] = None


@app.get("/api/personalities")
async def list_personalities(user=Depends(get_current_user)):
    return agent_manager.get_agent(user["id"]).personality.list_personalities()


@app.get("/api/personality/active")
async def get_active_personality(user=Depends(get_current_user)):
    agent = agent_manager.get_agent(user["id"])
    return {"active_id": agent.personality.get_active_id(), "manifest": agent.personality.get_manifest()}


@app.put("/api/personality/active")
async def set_active_personality(req: PersonalitySwitchRequest, user=Depends(get_current_user)):
    agent = agent_manager.get_agent(user["id"])
    ok = agent.personality.set_active(req.personality_id)
    if not ok: raise HTTPException(status_code=404, detail=f"人格 '{req.personality_id}' 不存在")
    user_db.save_personality_id(user["id"], req.personality_id)
    return {"status": "ok", "active_id": req.personality_id}


@app.post("/api/personalities/create")
async def create_personality(req: CreatePersonalityRequest, user=Depends(get_current_user)):
    pid = req.id.strip().lower().replace(" ", "_")
    if not pid or not req.name: raise HTTPException(status_code=400, detail="id 和 name 不能为空")
    slot_dir = os.path.join(BASE_DIR, "personalities", pid)
    if os.path.exists(slot_dir): raise HTTPException(status_code=409, detail=f"人格 '{pid}' 已存在")
    os.makedirs(slot_dir, exist_ok=True)
    manifest = {"id": pid, "name": req.name, "description": req.description, "version": "1.0", "author": "user"}
    with open(os.path.join(slot_dir, "manifest.json"), "w", encoding="utf-8") as f:
        json.dump(manifest, f, ensure_ascii=False, indent=2)
    with open(os.path.join(slot_dir, "prompt.md"), "w", encoding="utf-8") as f:
        f.write(req.prompt or f"你是{req.name}。")
    with open(os.path.join(slot_dir, "examples.md"), "w", encoding="utf-8") as f:
        f.write(req.examples or "")
    agent_manager.get_agent(user["id"]).personality.reload()
    return {"status": "ok", "id": pid}


@app.delete("/api/personalities/{personality_id}")
async def delete_personality(personality_id: str, user=Depends(get_current_user)):
    if personality_id in ("xiaowu",): raise HTTPException(status_code=400, detail="不能删除默认人格")
    import shutil
    slot_dir = os.path.join(BASE_DIR, "personalities", personality_id)
    if not os.path.exists(slot_dir): raise HTTPException(status_code=404, detail=f"人格 '{personality_id}' 不存在")
    shutil.rmtree(slot_dir)
    agent = agent_manager.get_agent(user["id"])
    agent.personality.reload()
    if agent.personality.get_active_id() == personality_id:
        agent.personality.set_active("xiaowu")
        user_db.save_personality_id(user["id"], "xiaowu")
    return {"status": "ok"}


@app.get("/api/personalities/{personality_id}/files")
async def get_personality_files(personality_id: str, user=Depends(get_current_user)):
    slot_dir = os.path.join(BASE_DIR, "personalities", personality_id)
    if not os.path.exists(slot_dir): raise HTTPException(status_code=404, detail=f"人格 '{personality_id}' 不存在")
    def read_file(name):
        path = os.path.join(slot_dir, name)
        if os.path.exists(path):
            with open(path, "r", encoding="utf-8") as f: return f.read()
        return ""
    manifest = {}
    manifest_path = os.path.join(slot_dir, "manifest.json")
    if os.path.exists(manifest_path):
        with open(manifest_path, "r", encoding="utf-8") as f: manifest = json.load(f)
    return {"id": personality_id, "manifest": manifest, "prompt": read_file("prompt.md"), "examples": read_file("examples.md")}


@app.put("/api/personalities/{personality_id}/files")
async def update_personality_files(personality_id: str, req: UpdatePersonalityRequest, user=Depends(get_current_user)):
    slot_dir = os.path.join(BASE_DIR, "personalities", personality_id)
    if not os.path.exists(slot_dir): raise HTTPException(status_code=404, detail=f"人格 '{personality_id}' 不存在")
    if req.name is not None:
        manifest_path = os.path.join(slot_dir, "manifest.json")
        manifest = {}
        if os.path.exists(manifest_path):
            with open(manifest_path, "r", encoding="utf-8") as f: manifest = json.load(f)
        manifest["name"] = req.name
        if req.description is not None: manifest["description"] = req.description
        with open(manifest_path, "w", encoding="utf-8") as f: json.dump(manifest, f, ensure_ascii=False, indent=2)
    if req.prompt is not None:
        with open(os.path.join(slot_dir, "prompt.md"), "w", encoding="utf-8") as f: f.write(req.prompt)
    if req.examples is not None:
        with open(os.path.join(slot_dir, "examples.md"), "w", encoding="utf-8") as f: f.write(req.examples)
    agent_manager.get_agent(user["id"]).personality.reload()
    return {"status": "ok"}


# ==================== LLM Config ====================
class LLMConfigUpdate(BaseModel):
    provider: str
    api_key: str
    api_base: str = ""


@app.get("/api/user/llm_config")
async def get_llm_config(user=Depends(get_current_user)):
    return user_db.get_llm_config(user["id"])


@app.put("/api/user/llm_config")
async def update_llm_config(update: LLMConfigUpdate, user=Depends(get_current_user)):
    user_db.save_llm_config(user["id"], update.provider, update.api_key, update.api_base)
    agent_manager.invalidate_agent(user["id"])
    return {"status": "ok"}


# ==================== Conversations ====================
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
    return {"conversation_id": conv_id}


@app.delete("/api/conversations/{conv_id}")
async def delete_conversation(conv_id: str, user=Depends(get_current_user)):
    agent = agent_manager.get_agent(user["id"])
    session_mgr = SessionManager(agent.mem.db)
    session_mgr.delete(conv_id)
    return {"status": "ok"}


@app.get("/api/conversations/{conv_id}/messages")
async def get_conversation_messages(conv_id: str, user=Depends(get_current_user)):
    agent = agent_manager.get_agent(user["id"])
    session_mgr = SessionManager(agent.mem.db)
    return session_mgr.get_history(conv_id)


# ==================== Events ====================
@app.get("/api/events")
async def get_events(tag: Optional[str] = None, user=Depends(get_current_user)):
    agent = agent_manager.get_agent(user["id"])
    events = agent.get_all_events()
    if tag: events = [e for e in events if tag in (e.get("tags") or [])]
    return events


@app.get("/api/events/{event_id}")
async def get_event(event_id: int, user=Depends(get_current_user)):
    ev = agent_manager.get_agent(user["id"]).get_event_detail(event_id)
    if not ev: raise HTTPException(status_code=404, detail="Event not found")
    return ev


class UpdateEvent(BaseModel):
    draft: Optional[str] = None
    tags: Optional[List[str]] = None
    dimension_tags: Optional[List[str]] = None
    sub_tags: Optional[List[str]] = None
    source_dim: Optional[str] = None


@app.put("/api/events/{event_id}")
async def update_event(event_id: int, update: UpdateEvent, user=Depends(get_current_user)):
    agent = agent_manager.get_agent(user["id"])
    agent.update_event(event_id, new_draft=update.draft, new_tags=update.tags,
                       new_dimension_tags=update.dimension_tags, new_sub_tags=update.sub_tags,
                       new_source_dim=update.source_dim)
    return {"status": "ok"}


@app.delete("/api/events/{event_id}")
async def delete_event(event_id: int, user=Depends(get_current_user)):
    agent_manager.get_agent(user["id"]).delete_event(event_id)
    return {"status": "ok"}


# ==================== Chat ====================
class ChatRequest(BaseModel):
    message: str
    conversation_id: Optional[str] = None


class DailySummaryRequest(BaseModel):
    conversation_id: str


@app.post("/api/chat")
async def chat(req: ChatRequest, user=Depends(get_current_user)):
    if not req.message.strip(): raise HTTPException(status_code=400, detail="消息不能为空")
    agent = agent_manager.get_agent(user["id"])
    if req.conversation_id:
        active_sessions[req.conversation_id] = {"user_id": user["id"], "last_active": datetime.now().isoformat()}

    # 从 DB 加载该会话的完整历史
    chat_history = []
    if req.conversation_id:
        try:
            session_mgr = SessionManager(agent.mem.db)
            chat_history = session_mgr.get_history(req.conversation_id)
        except Exception:
            pass

    # 超长会话自动压缩早期消息为摘要
    convo_summary = ""
    MAX_RECENT = 20
    if len(chat_history) > MAX_RECENT:
        early = chat_history[:-MAX_RECENT]
        chat_history = chat_history[-MAX_RECENT:]
        # 用 LLM 将早期对话压缩成一段摘要
        try:
            early_text = "\n".join([f"{m['role']}: {m['content'][:120]}" for m in early[-40:]])
            prompt = f"将以下对话压缩为一段 100 字以内的摘要，保留关键话题和决定：\n{early_text}"
            resp = agent._call_llm([{"role": "user", "content": prompt}], temperature=0.2)
            if resp and len(resp) > 5:
                convo_summary = resp.strip()
        except Exception:
            pass

    # 保存用户消息到 DB
    msg_db_id = None
    bundled_context = ""
    if req.conversation_id:
        try:
            session_mgr = SessionManager(agent.mem.db)
            msg_db_id = session_mgr.add_message(req.conversation_id, "user", req.message)
            # 检查 30 秒内是否有未回复的连续消息 — 有就合并
            all_msgs = session_mgr.get_history(req.conversation_id)
            unreplied = []
            for m in reversed(all_msgs):
                if m["role"] == "assistant":
                    break
                if m["role"] == "user" and m["content"] != req.message:
                    unreplied.insert(0, m["content"])
            if unreplied:
                bundled_context = "（ta 在 30 秒内连续发了以下消息，请一起回复，不要每条分别回）\n" + \
                    "\n".join([f"ta 也说：{t[:200]}" for t in unreplied[-5:]])
                logger.info(f"Bundled {len(unreplied)} unreplied messages")
        except Exception:
            pass

    if bundled_context:
        req.message = req.message + "\n\n" + bundled_context

    reply, chat_history_new, pending_draft, k_info, summary_result, extracted_summary = \
        agent.process_message(req.message, chat_history=chat_history,
                              conversation_id=req.conversation_id or "",
                              convo_summary=convo_summary)

    # 保存 AI 回复到 DB
    if req.conversation_id and reply:
        try:
            session_mgr = SessionManager(agent.mem.db)
            session_mgr.add_message(req.conversation_id, "assistant", reply)
        except Exception:
            pass

    return {"reply": reply, "conversation_id": req.conversation_id or "",
            "extracted": extracted_summary, "knowledge_extracted": k_info, "summary_result": summary_result,
            "asst_msg_id": msg_db_id}


@app.post("/api/memory/daily-summary")
async def daily_summary(req: DailySummaryRequest, user=Depends(get_current_user)):
    return agent_manager.get_agent(user["id"]).summarize_today()


# ==================== Memory Config ====================
class MemorySummaryConfig(BaseModel):
    mode: str = "unit"
    unit_duration_minutes: int = 1440
    inactivity_wait_minutes: int = 30


@app.get("/api/memory/config")
async def get_memory_config(user=Depends(get_current_user)):
    return agent_manager.get_agent(user["id"]).mem.db.get_memory_summary_config()


@app.post("/api/memory/config")
async def update_memory_config(req: MemorySummaryConfig, user=Depends(get_current_user)):
    agent_manager.get_agent(user["id"]).mem.db.set_memory_summary_config(req.model_dump())
    return {"status": "ok"}


@app.post("/api/memory/summarize")
async def force_summarize(req: DailySummaryRequest, user=Depends(get_current_user)):
    return agent_manager.get_agent(user["id"]).summarize_today()


# ==================== Greeting ====================
@app.get("/api/greeting")
async def get_greeting(user=Depends(get_current_user)):
    return agent_manager.get_agent(user["id"]).generate_greeting()


@app.get("/api/time-since-last")
async def get_time_since_last(user=Depends(get_current_user)):
    return agent_manager.get_agent(user["id"]).get_time_since_last()


# ==================== Memories ====================
class MemoryChatRequest(BaseModel):
    message: str


@app.post("/api/memories/chat")
async def memories_chat(req: MemoryChatRequest, user=Depends(get_current_user)):
    agent = agent_manager.get_agent(user["id"])
    try:
        reply, actions, cmd_result = await asyncio.to_thread(agent.memory_agent.chat, req.message)
        out = {"reply": reply}
        if cmd_result: out["cmd_result"] = cmd_result
        return out
    except Exception as e:
        raise HTTPException(status_code=500, detail=f"处理失败: {str(e)}")


@app.get("/api/memories/list")
async def list_memories(limit: int = 20, offset: int = 0, dimension: str = "", user=Depends(get_current_user)):
    agent = agent_manager.get_agent(user["id"])
    events = agent.mem.db.get_events_by_dimension(dimension, limit, offset) if dimension else agent.mem.db.get_events(limit=limit, offset=offset)
    result = []
    for e in events:
        d = dict(e)
        for key in ["dimension_tags", "sub_tags", "tags"]:
            try:
                val = d.get(key, "[]")
                if isinstance(val, str): d[key] = json.loads(val)
            except: d[key] = []
        result.append(d)
    return result


@app.get("/api/memory/hierarchy")
async def get_memory_hierarchy(days: int = 30, user=Depends(get_current_user)):
    return agent_manager.get_agent(user["id"]).consolidator.get_hierarchy(days)


@app.post("/api/memory/cleanup-noise")
async def cleanup_memory_noise(user=Depends(get_current_user)):
    agent_manager.get_agent(user["id"]).consolidator.cleanup_noise()
    return {"status": "ok"}


class ClearMemoryRequest(BaseModel):
    mode: str = "all"
    source_dims: Optional[List[str]] = None
    before_date: Optional[str] = None


@app.post("/api/memory/clear")
async def clear_memories(req: ClearMemoryRequest, user=Depends(get_current_user)):
    agent = agent_manager.get_agent(user["id"])
    db = agent.mem.db
    if req.mode == "by_date" and req.before_date:
        db.conn.execute("DELETE FROM events WHERE timestamp < ?", (req.before_date,))
    elif req.mode == "by_source" and req.source_dims:
        for dim in req.source_dims:
            db.conn.execute("DELETE FROM events WHERE source_dim = ?", (dim,))
    else:
        db.conn.execute("DELETE FROM events")
    db.conn.commit()
    return {"status": "ok"}


@app.post("/api/memory/force-consolidate")
async def force_consolidate(user=Depends(get_current_user)):
    agent_manager.get_agent(user["id"]).consolidator.force_consolidate_all()
    return {"status": "ok"}


@app.post("/api/memory/dream-loop")
async def trigger_dream_loop(user=Depends(get_current_user)):
    result = agent_manager.get_agent(user["id"]).dream_loop()
    return result or {"status": "ok"}


# ==================== Memory UI aliases (frontend expects /api/memories/...) ====================
@app.get("/api/memories/stats")
async def mem_stats(user=Depends(get_current_user)):
    agent = agent_manager.get_agent(user["id"])
    db = agent.mem.db
    l1 = db.conn.execute(
        "SELECT COUNT(*) FROM events WHERE source_dim IN ('dialogue_fact','episode_fact')"
    ).fetchone()[0]
    l2 = db.conn.execute(
        "SELECT COUNT(*) FROM events WHERE source_dim IN ('episode_summary','dialogue_summary')"
    ).fetchone()[0]
    l3 = db.conn.execute(
        "SELECT COUNT(*) FROM events WHERE source_dim='consolidated_daily'"
    ).fetchone()[0]
    l4 = db.conn.execute(
        "SELECT COUNT(*) FROM events WHERE source_dim='consolidated_weekly'"
    ).fetchone()[0]
    l5_row = db.conn.execute(
        "SELECT value FROM kv_store WHERE key='user_profile'"
    ).fetchone()
    total = db.conn.execute("SELECT COUNT(*) FROM events").fetchone()[0]
    noise = db.conn.execute(
        "SELECT COUNT(*) FROM events WHERE source_dim IN ('thread_link','dream_loop')"
    ).fetchone()[0]
    return {
        "L1_facts": l1,
        "L2_episodes": l2,
        "L3_dailies": l3,
        "L4_weeklies": l4,
        "L5_persona": l5_row["value"] if l5_row else None,
        "total": total,
        "noise": noise
    }


@app.get("/api/memories/prompts")
async def get_mem_prompts(user=Depends(get_current_user)):
    agent = agent_manager.get_agent(user["id"])
    rows = agent.mem.db.conn.execute(
        "SELECT key, value FROM kv_store WHERE key LIKE 'prompt_%'"
    ).fetchall()
    return {r["key"].replace("prompt_", ""): r["value"] for r in rows}


@app.put("/api/memories/prompts")
async def save_mem_prompt(data: dict, user=Depends(get_current_user)):
    agent = agent_manager.get_agent(user["id"])
    for key, value in data.items():
        agent.mem.db.conn.execute(
            "INSERT OR REPLACE INTO kv_store (key, value) VALUES (?, ?)",
            (f"prompt_{key}", value)
        )
    agent.mem.db.conn.commit()
    return {"status": "ok"}


@app.get("/api/memories/about-me")
async def about_me(user=Depends(get_current_user)):
    agent = agent_manager.get_agent(user["id"])
    rows = agent.mem.db.conn.execute(
        "SELECT draft, timestamp, dimension_tags, source_dim FROM events "
        "WHERE source_dim IN ('consolidated_daily','consolidated_weekly','persona_profile','bio_fact','episode_fact','dialogue_fact','dialogue_summary','episode_pattern','episode_decision','episode_conflict') "
        "AND draft != '' ORDER BY timestamp DESC LIMIT 30"
    ).fetchall()
    return [{"content": r["draft"], "timestamp": r["timestamp"],
             "dimension": r["dimension_tags"], "source": r["source_dim"]} for r in rows]


@app.get("/api/memories/hierarchy")
async def mem_hierarchy_alias(days: int = 30, user=Depends(get_current_user)):
    return agent_manager.get_agent(user["id"]).consolidator.get_hierarchy(days)


@app.post("/api/memories/cleanup")
async def mem_cleanup_alias(user=Depends(get_current_user)):
    agent_manager.get_agent(user["id"]).consolidator.cleanup_noise()
    return {"status": "ok", "removed": 0}


@app.post("/api/memories/consolidate")
async def mem_consolidate_alias(user=Depends(get_current_user)):
    agent_manager.get_agent(user["id"]).consolidator.force_consolidate_all()
    return {"status": "ok"}


@app.get("/api/memories/threads")
async def mem_threads(user=Depends(get_current_user)):
    agent = agent_manager.get_agent(user["id"])
    rows = agent.mem.db.conn.execute(
        "SELECT draft, timestamp, dimension_tags FROM events WHERE source_dim='thread_link' "
        "ORDER BY timestamp DESC LIMIT 20"
    ).fetchall()
    return [{"content": r["draft"], "timestamp": r["timestamp"], "dimension": r["dimension_tags"]} for r in rows]


@app.get("/api/memories/categorized")
async def mem_categorized(user=Depends(get_current_user)):
    agent = agent_manager.get_agent(user["id"])
    rows = agent.mem.db.conn.execute(
        "SELECT draft, timestamp, source_dim, dimension_tags FROM events "
        "WHERE source_dim IN ('episode_fact','episode_pattern','episode_decision','episode_open_question','bio_fact','episode_conflict') "
        "AND draft != '' ORDER BY timestamp DESC LIMIT 50"
    ).fetchall()
    result = []
    for r in rows:
        result.append({
            "content": r["draft"], "timestamp": r["timestamp"],
            "category": r["source_dim"], "dimension": r["dimension_tags"]
        })
    return result


@app.get("/api/memories/digests")
async def mem_digests(days: int = 60, user=Depends(get_current_user)):
    agent = agent_manager.get_agent(user["id"])
    rows = agent.mem.db.conn.execute(
        "SELECT draft, timestamp FROM events WHERE source_dim IN ('consolidated_daily','consolidated_weekly') "
        "AND timestamp >= datetime('now', ?) AND draft != '' ORDER BY timestamp DESC LIMIT 20",
        (f'-{days} days',)
    ).fetchall()
    return [{"content": r["draft"], "timestamp": r["timestamp"]} for r in rows]


# ==================== Outreach ====================
@app.post("/api/outreach/check")
async def check_outreach(user=Depends(get_current_user)):
    agent = agent_manager.get_agent(user["id"])
    result = agent.check_outreach()
    if result and isinstance(result, str):
        # Send via bridge
        try:
            requests.post("http://127.0.0.1:7870/send", json={"message": result}, timeout=5)
        except: pass
        return {"should_reach_out": True, "message": result}
    # Debug info
    import sqlite3
    try:
        row = agent.mem.db.conn.execute(
            "SELECT timestamp FROM messages WHERE role='user' ORDER BY timestamp DESC LIMIT 1"
        ).fetchone()
        last_ts = row["timestamp"] if row else None
    except: last_ts = None
    return {
        "should_reach_out": False,
        "debug": {
            "affinity": agent.affinity,
            "mood": agent.mood,
            "traits": agent.personality.get_manifest().get("traits", {}),
            "last_chat": last_ts
        }
    }


# ==================== Milestones ====================
class MilestoneCreateReq(BaseModel):
    title: str
    milestone_date: str
    description: str = ""
    emoji: str = ""
    cover_color: str = ""
    dimension_tags: List[str] = []
    linked_events: List[int] = []
    significance: int = 3


class MilestoneUpdateReq(BaseModel):
    title: Optional[str] = None
    milestone_date: Optional[str] = None
    description: Optional[str] = None
    emoji: Optional[str] = None
    cover_color: Optional[str] = None
    dimension_tags: Optional[List[str]] = None
    significance: Optional[int] = None
    is_confirmed: Optional[int] = None


class ChapterCreateReq(BaseModel):
    title: str
    start_date: str
    end_date: str = ""
    description: str = ""
    cover_emoji: str = ""


class ChapterUpdateReq(BaseModel):
    title: Optional[str] = None
    description: Optional[str] = None
    start_date: Optional[str] = None
    end_date: Optional[str] = None


class ChapterLinkReq(BaseModel):
    chapter_id: int
    milestone_id: int
    sort_order: int = 0


@app.get("/api/milestones/all-with-chapters")
async def all_milestones_with_chapters(user=Depends(get_current_user)):
    return agent_manager.get_agent(user["id"]).mem.db.get_all_milestones_with_chapters()


@app.get("/api/milestones/unconfirmed")
async def unconfirmed_milestones(user=Depends(get_current_user)):
    return agent_manager.get_agent(user["id"]).mem.db.get_unconfirmed_milestones()


@app.post("/api/milestones")
async def create_milestone(req: MilestoneCreateReq, user=Depends(get_current_user)):
    mid = agent_manager.get_agent(user["id"]).mem.db.add_milestone(
        title=req.title, milestone_date=req.milestone_date, description=req.description,
        emoji=req.emoji, cover_color=req.cover_color, dimension_tags=req.dimension_tags,
        linked_events=req.linked_events, significance=req.significance)
    return {"id": mid, "status": "ok"}


@app.put("/api/milestones/{milestone_id}")
async def update_milestone(milestone_id: int, req: MilestoneUpdateReq, user=Depends(get_current_user)):
    updates = {k: v for k, v in req.model_dump().items() if v is not None}
    agent_manager.get_agent(user["id"]).mem.db.update_milestone(milestone_id, **updates)
    return {"status": "ok"}


@app.delete("/api/milestones/{milestone_id}")
async def delete_milestone(milestone_id: int, user=Depends(get_current_user)):
    agent_manager.get_agent(user["id"]).mem.db.delete_milestone(milestone_id)
    return {"status": "ok"}


@app.post("/api/milestones/detect")
async def detect_milestones(user=Depends(get_current_user)):
    agent = agent_manager.get_agent(user["id"])
    if not agent.memory_agent: raise HTTPException(status_code=500, detail="记忆 Agent 未初始化")
    return await asyncio.to_thread(agent.memory_agent.detect_milestones)


@app.get("/api/chapters")
async def get_chapters(user=Depends(get_current_user)):
    return agent_manager.get_agent(user["id"]).mem.db.get_chapters()


@app.post("/api/chapters")
async def create_chapter(req: ChapterCreateReq, user=Depends(get_current_user)):
    cid = agent_manager.get_agent(user["id"]).mem.db.add_chapter(
        title=req.title, start_date=req.start_date, end_date=req.end_date or req.start_date,
        description=req.description, cover_emoji=req.cover_emoji)
    return {"id": cid, "status": "ok"}


@app.put("/api/chapters/{chapter_id}")
async def update_chapter(chapter_id: int, req: ChapterUpdateReq, user=Depends(get_current_user)):
    updates = {k: v for k, v in req.model_dump().items() if v is not None}
    agent_manager.get_agent(user["id"]).mem.db.update_chapter(chapter_id, **updates)
    return {"status": "ok"}


@app.delete("/api/chapters/{chapter_id}")
async def delete_chapter(chapter_id: int, user=Depends(get_current_user)):
    agent_manager.get_agent(user["id"]).mem.db.delete_chapter(chapter_id)
    return {"status": "ok"}


@app.post("/api/chapters/link-milestone")
async def link_milestone(req: ChapterLinkReq, user=Depends(get_current_user)):
    agent_manager.get_agent(user["id"]).mem.db.link_milestone_to_chapter(req.chapter_id, req.milestone_id, req.sort_order)
    return {"status": "ok"}


@app.delete("/api/chapters/{chapter_id}/milestones/{milestone_id}")
async def unlink_milestone(chapter_id: int, milestone_id: int, user=Depends(get_current_user)):
    agent_manager.get_agent(user["id"]).mem.db.unlink_milestone_from_chapter(chapter_id, milestone_id)
    return {"status": "ok"}


# ==================== Entity Network ====================
@app.get("/api/entity_network")
async def get_entity_network(user=Depends(get_current_user)):
    return agent_manager.get_agent(user["id"]).entity_cache


@app.get("/api/entity_network/markdown")
async def get_entity_network_markdown(user=Depends(get_current_user)):
    return {"markdown": agent_manager.get_agent(user["id"]).get_entity_network_markdown()}


@app.post("/api/entity_network/generate")
async def generate_entity_network(user=Depends(get_current_user)):
    return agent_manager.get_agent(user["id"]).generate_entity_network()


@app.put("/api/entity_network")
async def update_entity_network(data: dict, user=Depends(get_current_user)):
    agent = agent_manager.get_agent(user["id"])
    if "markdown" in data:
        net = agent.parse_entity_markdown_to_network(data["markdown"])
        agent.update_entity_network(net)
    else:
        agent.update_entity_network(data)
    return {"status": "ok"}


# ==================== Export / Import ====================
@app.get("/api/export/markdown")
async def export_markdown(user=Depends(get_current_user)):
    path = agent_manager.get_agent(user["id"]).export_markdown()
    return FileResponse(path, filename="life_memory.md")


@app.get("/api/export/json")
async def export_json(user=Depends(get_current_user)):
    path = agent_manager.get_agent(user["id"]).export_json()
    return FileResponse(path, filename="life_memory.json")


@app.post("/api/import")
async def import_data(file: UploadFile = File(...), user=Depends(get_current_user)):
    import tempfile
    with tempfile.NamedTemporaryFile(delete=False, suffix=".json") as tmp:
        tmp.write(await file.read())
        tmp.flush()
        result = agent_manager.get_agent(user["id"]).import_json_file(tmp)
    os.unlink(tmp.name)
    return {"status": "ok", "message": result}


# ==================== Likes ====================
class LikeRequest(BaseModel):
    message_id: int
    conversation_id: str
    user_msg: str = ""
    reply_text: str = ""


@app.post("/api/like")
async def add_like(req: LikeRequest, user=Depends(get_current_user)):
    agent_manager.get_agent(user["id"]).mem.db.add_liked_reply(
        req.message_id, req.conversation_id, req.user_msg, req.reply_text)
    return {"status": "ok"}


@app.delete("/api/like/{message_id}")
async def remove_like(message_id: int, user=Depends(get_current_user)):
    agent_manager.get_agent(user["id"]).mem.db.remove_like(message_id)
    return {"status": "ok"}


@app.get("/api/like/check/{message_id}")
async def check_like(message_id: int, user=Depends(get_current_user)):
    return {"liked": agent_manager.get_agent(user["id"]).mem.db.is_liked(message_id)}


@app.get("/api/liked")
async def get_liked(limit: int = 100, user=Depends(get_current_user)):
    return agent_manager.get_agent(user["id"]).mem.db.get_liked_replies(limit)


# ==================== Data Export (legacy) ====================
@app.get("/api/data/export")
async def data_export(token: str = ""):
    return {"message": "Use /api/export/json or /api/export/markdown"}


# ==================== Persona Reset ====================
@app.post("/api/memory/reset-persona")
async def reset_persona(user=Depends(get_current_user)):
    db = agent_manager.get_agent(user["id"]).mem.db
    db.conn.execute("DELETE FROM kv_store WHERE key='user_profile'")
    db.conn.execute("DELETE FROM profile_history")
    db.conn.commit()
    return {"status": "ok"}


if __name__ == "__main__":
    uvicorn.run(app, host="0.0.0.0", port=7860)
