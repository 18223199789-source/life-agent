# -*- coding: utf-8 -*-
import sys, io
sys.stdout = io.TextIOWrapper(sys.stdout.buffer, encoding='utf-8')

# ================================================================
# 1. Add metacognition tables to event_db.py
# ================================================================
db_path = r'd:\AI项目\life-agent\new\storage\event_db.py'
with open(db_path, 'r', encoding='utf-8') as f:
    db = f.read()

old = '        self.conn.execute("""\n            CREATE TABLE IF NOT EXISTS user_config ('
new = '''        self.conn.execute("""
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
        self.conn.execute("""\n            CREATE TABLE IF NOT EXISTS user_config ('''

if old in db:
    db = db.replace(old, new)
    print("Meta DB tables added", flush=True)
else:
    print("DB target not found!", flush=True)

with open(db_path, 'w', encoding='utf-8') as f:
    f.write(db)
print(f"event_db.py: {len(db)} chars", flush=True)

# ================================================================
# 2. Add metacognition API endpoints to server.py
# ================================================================
srv_path = r'd:\AI项目\life-agent\new\server.py'
with open(srv_path, 'r', encoding='utf-8') as f:
    srv = f.read()

idx = srv.rfind('if __name__')

meta_endpoints = r'''
# ========== 元认知层 API ==========

class MetaConfigRequest(BaseModel):
    weekly: Optional[bool] = True
    monthly: Optional[bool] = True
    annual: Optional[bool] = True
    values: Optional[bool] = True
    chapter: Optional[bool] = True

class MetaGenerateRequest(BaseModel):
    type: Optional[str] = "monthly"

class MetaFeedbackRequest(BaseModel):
    feedback: Optional[str] = "useful"

class MetaChapterRequest(BaseModel):
    title: str
    reason: Optional[str] = None

@app.get("/api/meta/config")
async def get_meta_config(user=Depends(get_current_user)):
    agent = agent_manager.get_agent(user["id"])
    db = agent.mem.db
    row = db.conn.execute("SELECT value FROM user_config WHERE key='meta_config'").fetchone()
    if row:
        try:
            import json
            return json.loads(row["value"])
        except:
            pass
    return {"weekly": True, "monthly": True, "annual": True, "values": True, "chapter": True}

@app.put("/api/meta/config")
async def update_meta_config(req: MetaConfigRequest, user=Depends(get_current_user)):
    agent = agent_manager.get_agent(user["id"])
    db = agent.mem.db
    val = json.dumps(req.model_dump())
    db.conn.execute("INSERT OR REPLACE INTO user_config (key, value) VALUES ('meta_config', ?)", (val,))
    db.conn.commit()
    return {"ok": True}

@app.get("/api/meta/latest")
async def get_latest_reflections(user=Depends(get_current_user)):
    agent = agent_manager.get_agent(user["id"])
    db = agent.mem.db
    rows = db.conn.execute(
        "SELECT * FROM meta_reflections WHERE is_read=0 ORDER BY created_at DESC LIMIT 3"
    ).fetchall()
    return [dict(r) for r in rows]

@app.get("/api/meta/reflections")
async def get_reflections(limit: int = 20, user=Depends(get_current_user)):
    agent = agent_manager.get_agent(user["id"])
    db = agent.mem.db
    rows = db.conn.execute(
        "SELECT * FROM meta_reflections ORDER BY created_at DESC LIMIT ?", (limit,)
    ).fetchall()
    # Mark all as read
    db.conn.execute("UPDATE meta_reflections SET is_read=1 WHERE is_read=0")
    db.conn.commit()
    return [dict(r) for r in rows]

@app.get("/api/meta/reflections/{reflection_id}")
async def get_reflection_detail(reflection_id: int, user=Depends(get_current_user)):
    agent = agent_manager.get_agent(user["id"])
    db = agent.mem.db
    row = db.conn.execute("SELECT * FROM meta_reflections WHERE id=?", (reflection_id,)).fetchone()
    if not row:
        raise HTTPException(status_code=404, detail="Not found")
    db.conn.execute("UPDATE meta_reflections SET is_read=1 WHERE id=?", (reflection_id,))
    db.conn.commit()
    return dict(row)

@app.post("/api/meta/reflections/{reflection_id}/feedback")
async def feedback_reflection(reflection_id: int, req: MetaFeedbackRequest, user=Depends(get_current_user)):
    agent = agent_manager.get_agent(user["id"])
    db = agent.mem.db
    db.conn.execute("UPDATE meta_reflections SET feedback=? WHERE id=?", (req.feedback, reflection_id))
    db.conn.commit()
    return {"ok": True}

@app.get("/api/meta/chapters")
async def get_chapters(user=Depends(get_current_user)):
    agent = agent_manager.get_agent(user["id"])
    db = agent.mem.db
    rows = db.conn.execute("SELECT * FROM meta_chapters ORDER BY start_date DESC").fetchall()
    return [dict(r) for r in rows]

@app.post("/api/meta/chapters")
async def create_chapter(req: MetaChapterRequest, user=Depends(get_current_user)):
    agent = agent_manager.get_agent(user["id"])
    db = agent.mem.db
    # Mark existing chapters as not current
    db.conn.execute("UPDATE meta_chapters SET is_current=0, end_date=datetime('now','localtime') WHERE is_current=1")
    db.conn.execute("INSERT INTO meta_chapters (title, reason, is_current) VALUES (?, ?, 1)",
                    (req.title, req.reason))
    db.conn.commit()
    return {"ok": True}

# ===== LLM-powered 映照生成 =====
@app.post("/api/meta/generate")
async def generate_reflection(req: MetaGenerateRequest, user=Depends(get_current_user)):
    """Generate a reflection using LLM based on user data"""
    agent = agent_manager.get_agent(user["id"])
    db = agent.mem.db
    
    # Collect data for the reflection
    rtype = req.type or "monthly"
    
    # Get recent memories for emotional analysis
    recent_mems = db.conn.execute(
        "SELECT emotion, timestamp FROM events ORDER BY timestamp DESC LIMIT 50"
    ).fetchall()
    
    # Get XP log
    xp_rows = db.conn.execute(
        "SELECT dim_key, amount, timestamp FROM xp_log ORDER BY timestamp DESC LIMIT 100"
    ).fetchall()
    
    # Get recent entities
    ent_rows = db.conn.execute(
        "SELECT name, mention_count_total FROM relation_persons ORDER BY mention_count_last30 DESC LIMIT 5"
    ).fetchall()
    
    # Get knowledge cards count
    kc_count = db.conn.execute("SELECT COUNT(*) as cnt FROM knowledge_cards").fetchone()
    
    # Get task stats
    task_total = db.conn.execute("SELECT COUNT(*) as cnt FROM tasks").fetchone()
    task_done = db.conn.execute("SELECT COUNT(*) as cnt FROM tasks WHERE status='completed'").fetchone()
    
    # Get user info
    north_star_row = db.conn.execute("SELECT value FROM user_config WHERE key='north_star'").fetchone()
    north_star = north_star_row["value"] if north_star_row else ""
    
    protagonist_row = db.conn.execute("SELECT value FROM user_config WHERE key='protagonist_name'").fetchone()
    protagonist = protagonist_row["value"] if protagonist_row else "探索者"
    
    # Count emotions
    emotions = {}
    for m in recent_mems:
        emo = m["emotion"] or "neutral"
        emotions[emo] = emotions.get(emo, 0) + 1
    
    # Sum XP by dimension
    dim_xp = {}
    for x in xp_rows:
        dk = x["dim_key"] or "unknown"
        dim_xp[dk] = dim_xp.get(dk, 0) + (x["amount"] or 0)
    
    # Build top entities list
    top_entities = [dict(e) for e in ent_rows[:3]] if ent_rows else []
    
    # Title
    if rtype == "weekly":
        title = "七曜小记"
    elif rtype == "annual":
        title = "年度人生信"
    else:
        title = "月度映照"
    
    # Build a simple reflection without LLM for now (fallback mode)
    # In production, this would call agent.chat() with a specific prompt
    
    top_emo = max(emotions.items(), key=lambda x: x[1]) if emotions else ("平静", 0)
    top_dim = max(dim_xp.items(), key=lambda x: x[1]) if dim_xp else ("未知", 0)
    
    dim_names = {
        "vitality": "活力", "creativity": "创造力", "wisdom": "智慧",
        "resilience": "韧性", "connection": "联结", "abundance": "丰盛"
    }
    
    content = f"""{protagonist}，

最近这段时间，你记录的情感中，「{top_emo[0]}」是最常出现的。而你的「{dim_names.get(top_dim[0], top_dim[0])}」维度在这些日子里最为活跃。

你提炼了{kc_count["cnt"] if kc_count else 0}张知识卡片，完成了{task_done["cnt"] if task_done else 0}/{task_total["cnt"] if task_total else 0}个任务。"""

    if top_entities:
        content += f"\n\n在你的人际世界里，{'、'.join([e['name'] for e in top_entities])}是最近出现最多的人。"
    
    if north_star:
        content += f"\n\n你曾把「{north_star}」放进口袋。它还在那里吗？在这段日子的匆忙与停顿之间，它是否依然亮着？"
    else:
        content += "\n\n你还没有设定口袋锚点。在这个世界的起伏之间，有什么东西是你愿意始终带在身上的？那或许就是你的北斗星。"
    
    content += "\n\n带着这些问题，进入你的下一段旅程。\n\n你的档案馆"
    
    # Save to DB
    cur = db.conn.execute(
        "INSERT INTO meta_reflections (title, type, content, is_read) VALUES (?, ?, ?, 0)",
        (title, rtype, content)
    )
    db.conn.commit()
    reflection_id = cur.lastrowid
    
    # Also log as an event for XP
    try:
        agent.mem.append_memory(
            f"[系统映照] {title}已生成", 
            tags="reflection,meta",
            emotion="平静",
            metadata={"type": "reflection", "reflection_id": reflection_id}
        )
    except:
        pass
    
    return {"id": reflection_id, "title": title, "type": rtype}

# ===== 人生章节检查 =====
@app.post("/api/meta/check-chapter")
async def check_life_chapter(user=Depends(get_current_user)):
    """Check if a new life chapter should be suggested"""
    agent = agent_manager.get_agent(user["id"])
    db = agent.mem.db
    
    # Check completed goals
    goals = db.conn.execute(
        "SELECT * FROM goals WHERE status='completed' ORDER BY updated_at DESC LIMIT 3"
    ).fetchall()
    
    # Check location changes
    loc_rows = db.conn.execute(
        "SELECT entities FROM events ORDER BY timestamp DESC LIMIT 30"
    ).fetchall()
    
    suggestions = []
    
    if goals:
        for g in goals:
            gd = dict(g)
            suggestions.append({
                "signal": "goal_completed",
                "proposed_name": gd["title"][:8] if gd.get("title") else "新篇章",
                "reason": f"你完成了「{gd.get('title', '目标')}」，这或许是一个章节的句点。",
                "type": "completion"
            })
    
    # Check for significant entity changes
    top_persons = db.conn.execute(
        "SELECT name FROM relation_persons ORDER BY mention_count_last30 DESC LIMIT 3"
    ).fetchall()
    
    dormant = db.conn.execute(
        "SELECT * FROM relation_persons WHERE mention_count_total>5 AND mention_count_last30=0 AND is_dormant=0 ORDER BY mention_count_total DESC LIMIT 1"
    ).fetchall()
    
    if dormant:
        d = dict(dormant[0])
        suggestions.append({
            "signal": "relationship_change",
            "proposed_name": f"后{d['name'][:2]}时代",
            "reason": f"「{d['name']}」曾是高频出现的人物，但最近已淡出你的记录。",
            "type": "transition"
        })
    
    if not suggestions:
        # Try to suggest based on time
        chapters = db.conn.execute("SELECT COUNT(*) as cnt FROM meta_chapters").fetchone()
        if chapters and chapters["cnt"] == 0:
            protagonist_row = db.conn.execute("SELECT value FROM user_config WHERE key='protagonist_name'").fetchone()
            name = protagonist_row["value"] if protagonist_row else "探索者"
            return {
                "suggestion": f"欢迎来到你的人生档案馆，{name}。这将是你的第一章。你想叫它什么？",
                "proposed_name": "起点",
                "reason": "一切故事的开始。"
            }
        
        return {"message": "当前没有检测到需要更新章节的信号。系统会在合适的时机再次映照。"}
    
    # Return first suggestion
    s = suggestions[0]
    protagonist_row = db.conn.execute("SELECT value FROM user_config WHERE key='protagonist_name'").fetchone()
    name = protagonist_row["value"] if protagonist_row else "探索者"
    
    return {
        "suggestion": f"{s['reason']}\n\n我想建议，把你接下来的这段旅程命名为「{s['proposed_name']}」。当然，这只是一个映照。你觉得呢？你可以接受、修改，或者告诉我一个更好的名字。",
        "proposed_name": s["proposed_name"],
        "reason": s["reason"],
        "type": s.get("type", "suggestion")
    }

'''

if idx > 0:
    srv = srv[:idx] + meta_endpoints + '\n' + srv[idx:]
    print("Meta API endpoints added", flush=True)
else:
    print("API insertion point not found!", flush=True)

with open(srv_path, 'w', encoding='utf-8') as f:
    f.write(srv)
print(f"server.py: {len(srv)} chars", flush=True)
