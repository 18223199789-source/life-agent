# -*- coding: utf-8 -*-
import sys, io
sys.stdout = io.TextIOWrapper(sys.stdout.buffer, encoding='utf-8')

srv_path = r'd:\AI项目\life-agent\new\server.py'
with open(srv_path, 'r', encoding='utf-8') as f:
    srv = f.read()

old_start = '# ===== LLM-powered'
old_end = 'return {"id": reflection_id, "title": title, "type": rtype}'

p1 = srv.find(old_start)
p2 = srv.find(old_end, p1)

if p1 >= 0 and p2 >= 0:
    p2 += len(old_end)
    
    new_code = '''# ===== LLM-powered 映照生成 =====
@app.post("/api/meta/generate")
async def generate_reflection(req: MetaGenerateRequest, user=Depends(get_current_user)):
    """Generate a reflection using LLM based on user data"""
    try:
        agent = agent_manager.get_agent(user["id"])
        db = agent.mem.db
        
        rtype = req.type or "monthly"
        
        try:
            recent_mems = db.conn.execute(
                "SELECT emotion, timestamp FROM events ORDER BY timestamp DESC LIMIT 50"
            ).fetchall()
        except:
            recent_mems = []
        
        try:
            xp_rows = db.conn.execute(
                "SELECT dim_key, amount, timestamp FROM xp_log ORDER BY timestamp DESC LIMIT 100"
            ).fetchall()
        except:
            xp_rows = []
        
        try:
            ent_rows = db.conn.execute(
                "SELECT name, mention_count_total FROM relation_persons ORDER BY mention_count_last30 DESC LIMIT 5"
            ).fetchall()
        except:
            ent_rows = []
        
        try:
            kc_count = db.conn.execute("SELECT COUNT(*) as cnt FROM knowledge_cards").fetchone()
        except:
            kc_count = None
        
        try:
            task_total = db.conn.execute("SELECT COUNT(*) as cnt FROM tasks").fetchone()
            task_done = db.conn.execute("SELECT COUNT(*) as cnt FROM tasks WHERE status='completed'").fetchone()
        except:
            task_total = None
            task_done = None
        
        try:
            north_star_row = db.conn.execute("SELECT value FROM user_config WHERE key='north_star'").fetchone()
        except:
            north_star_row = None
        
        try:
            protagonist_row = db.conn.execute("SELECT value FROM user_config WHERE key='protagonist_name'").fetchone()
        except:
            protagonist_row = None
        
        north_star = north_star_row["value"] if north_star_row else ""
        protagonist = protagonist_row["value"] if protagonist_row else "\u63a2\u7d22\u8005"
        
        emotions = {}
        for m in recent_mems:
            emo = m["emotion"] or "neutral"
            emotions[emo] = emotions.get(emo, 0) + 1
        
        dim_xp = {}
        for x in xp_rows:
            dk = x["dim_key"] or "unknown"
            dim_xp[dk] = dim_xp.get(dk, 0) + (x["amount"] or 0)
        
        top_entities = [dict(e) for e in ent_rows[:3]] if ent_rows else []
        
        if rtype == "weekly":
            title = "\u4e03\u66dc\u5c0f\u8bb0"
        elif rtype == "annual":
            title = "\u5e74\u5ea6\u4eba\u751f\u4fe1"
        else:
            title = "\u6708\u5ea6\u6620\u7167"
        
        top_emo = max(emotions.items(), key=lambda x: x[1]) if emotions else ("\u5e73\u9759", 0)
        top_dim = max(dim_xp.items(), key=lambda x: x[1]) if dim_xp else ("\u672a\u77e5", 0)
        
        dim_names = {
            "vitality": "\u6d3b\u529b", "creativity": "\u521b\u9020\u529b", "wisdom": "\u667a\u6167",
            "resilience": "\u97e7\u6027", "connection": "\u8054\u7ed3", "abundance": "\u4e30\u76db"
        }
        
        content = f\"\"\"{protagonist}\uff0c

\u6700\u8fd1\u8fd9\u6bb5\u65f6\u95f4\uff0c\u4f60\u8bb0\u5f55\u7684\u60c5\u611f\u4e2d\uff0c\u300c{top_emo[0]}\u300d\u662f\u6700\u5e38\u51fa\u73b0\u7684\u3002\u800c\u4f60\u7684\u300c{dim_names.get(top_dim[0], top_dim[0])}\u300d\u7ef4\u5ea6\u5728\u8fd9\u4e9b\u65e5\u5b50\u91cc\u6700\u4e3a\u6d3b\u8dc3\u3002

\u4f60\u63d0\u70bc\u4e86{kc_count["cnt"] if kc_count else 0}\u5f20\u77e5\u8bc6\u5361\u7247\uff0c\u5b8c\u6210\u4e86{task_done["cnt"] if task_done else 0}/{task_total["cnt"] if task_total else 0}\u4e2a\u4efb\u52a1\u3002\"\"\"

        if top_entities:
            content += f\"\\n\\n\u5728\u4f60\u7684\u4eba\u9645\u4e16\u754c\u91cc\uff0c{'\\u3001'.join([e['name'] for e in top_entities])}\u662f\u6700\u8fd1\u51fa\u73b0\u6700\u591a\u7684\u4eba\u3002\"
        
        if north_star:
            content += f\"\\n\\n\u4f60\u66fe\u628a\u300c{north_star}\u300d\u653e\u8fdb\u53e3\u888b\u3002\u5b83\u8fd8\u5728\u90a3\u91cc\u5417\uff1f\u5728\u8fd9\u6bb5\u65e5\u5b50\u7684\u5306\u5fd9\u4e0e\u505c\u987f\u4e4b\u95f4\uff0c\u5b83\u662f\u5426\u4f9d\u7136\u4eae\u7740\uff1f\"
        else:
            content += \"\\n\\n\u4f60\u8fd8\u6ca1\u6709\u8bbe\u5b9a\u53e3\u888b\u951a\u70b9\u3002\u5728\u8fd9\u4e2a\u4e16\u754c\u7684\u8d77\u4f0f\u4e4b\u95f4\uff0c\u6709\u4ec0\u4e48\u4e1c\u897f\u662f\u4f60\u613f\u610f\u59cb\u7ec8\u5e26\u5728\u8eab\u4e0a\u7684\uff1f\u90a3\u6216\u8bb8\u5c31\u662f\u4f60\u7684\u5317\u6597\u661f\u3002\"
        
        content += \"\\n\\n\u5e26\u7740\u8fd9\u4e9b\u95ee\u9898\uff0c\u8fdb\u5165\u4f60\u7684\u4e0b\u4e00\u6bb5\u65c5\u7a0b\u3002\\n\\n\u4f60\u7684\u6863\u6848\u9986\"
        
        try:
            cur = db.conn.execute(
                "INSERT INTO meta_reflections (title, type, content, is_read) VALUES (?, ?, ?, 0)",
                (title, rtype, content)
            )
            db.conn.commit()
            reflection_id = cur.lastrowid
        except:
            db.conn.execute(\"\"\"CREATE TABLE IF NOT EXISTS meta_reflections (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                title TEXT, type TEXT DEFAULT 'monthly',
                content TEXT, feedback TEXT,
                is_read INTEGER DEFAULT 1,
                created_at TEXT DEFAULT (datetime('now','localtime'))
            )\"\"\")
            db.conn.commit()
            cur = db.conn.execute(
                "INSERT INTO meta_reflections (title, type, content, is_read) VALUES (?, ?, ?, 0)",
                (title, rtype, content)
            )
            db.conn.commit()
            reflection_id = cur.lastrowid
        
        try:
            agent.mem.append_memory(
                f\"[\u7cfb\u7edf\u6620\u7167] {title}\u5df2\u751f\u6210\", 
                tags=\"reflection,meta\",
                emotion=\"\u5e73\u9759\",
                metadata={\"type\": \"reflection\", \"reflection_id\": reflection_id}
            )
        except:
            pass
        
        return {\"id\": reflection_id, \"title\": title, \"type\": rtype}
    except Exception as e:
        raise HTTPException(status_code=500, detail=f\"\u751f\u6210\u6620\u7167\u5931\u8d25: {str(e)}\")'''
    
    srv = srv[:p1] + new_code + srv[p2:]
    print(f"Fixed generate endpoint. p1={p1}, p2={p2}", flush=True)
else:
    print(f"Markers not found: p1={p1}, p2={p2}", flush=True)

with open(srv_path, 'w', encoding='utf-8') as f:
    f.write(srv)
print(f"server.py: {len(srv)} chars", flush=True)
