# -*- coding: utf-8 -*-
import sys, io
sys.stdout = io.TextIOWrapper(sys.stdout.buffer, encoding='utf-8')

srv_path = r'd:\AI项目\life-agent\new\server.py'
with open(srv_path, 'r', encoding='utf-8') as f:
    srv = f.read()

old = """# ===== 人生章节检查 =====
@app.post("/api/meta/check-chapter")
async def check_life_chapter(user=Depends(get_current_user)):
    \"\"\"Check if a new life chapter should be suggested\"\"\"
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
    }"""

new = """# ===== 人生章节检查 =====
@app.post("/api/meta/check-chapter")
async def check_life_chapter(user=Depends(get_current_user)):
    try:
        agent = agent_manager.get_agent(user["id"])
        db = agent.mem.db

        try:
            goals = db.conn.execute(
                "SELECT * FROM goals WHERE status='completed' ORDER BY updated_at DESC LIMIT 3"
            ).fetchall()
        except:
            goals = []

        suggestions = []

        if goals:
            for g in goals:
                gd = dict(g)
                suggestions.append({
                    "signal": "goal_completed",
                    "proposed_name": gd["title"][:8] if gd.get("title") else "\u65b0\u7bc7\u7ae0",
                    "reason": f"\u4f60\u5b8c\u6210\u4e86\u300c{gd.get('title', '\u76ee\u6807')}\u300d\uff0c\u8fd9\u6216\u8bb8\u662f\u4e00\u4e2a\u7ae0\u8282\u7684\u53e5\u70b9\u3002",
                    "type": "completion"
                })

        try:
            dormant = db.conn.execute(
                "SELECT * FROM relation_persons WHERE mention_count_total>5 AND mention_count_last30=0 AND is_dormant=0 ORDER BY mention_count_total DESC LIMIT 1"
            ).fetchall()
        except:
            dormant = []

        if dormant:
            d = dict(dormant[0])
            suggestions.append({
                "signal": "relationship_change",
                "proposed_name": f"\u540e{d['name'][:2]}\u65f6\u4ee3",
                "reason": f"\u300c{d['name']}\u300d\u66fe\u662f\u9ad8\u9891\u51fa\u73b0\u7684\u4eba\u7269\uff0c\u4f46\u6700\u8fd1\u5df2\u6de1\u51fa\u4f60\u7684\u8bb0\u5f55\u3002",
                "type": "transition"
            })

        if not suggestions:
            try:
                chapters = db.conn.execute("SELECT COUNT(*) as cnt FROM meta_chapters").fetchone()
            except:
                chapters = None

            if chapters and chapters["cnt"] == 0:
                try:
                    protagonist_row = db.conn.execute("SELECT value FROM user_config WHERE key='protagonist_name'").fetchone()
                except:
                    protagonist_row = None
                name = protagonist_row["value"] if protagonist_row else "\u63a2\u7d22\u8005"
                return {
                    "suggestion": f"\u6b22\u8fce\u6765\u5230\u4f60\u7684\u4eba\u751f\u6863\u6848\u9986\uff0c{name}\u3002\u8fd9\u5c06\u662f\u4f60\u7684\u7b2c\u4e00\u7ae0\u3002\u4f60\u60f3\u53eb\u5b83\u4ec0\u4e48\uff1f",
                    "proposed_name": "\u8d77\u70b9",
                    "reason": "\u4e00\u5207\u6545\u4e8b\u7684\u5f00\u59cb\u3002"
                }

            return {"message": "\u5f53\u524d\u6ca1\u6709\u68c0\u6d4b\u5230\u9700\u8981\u66f4\u65b0\u7ae0\u8282\u7684\u4fe1\u53f7\u3002\u7cfb\u7edf\u4f1a\u5728\u5408\u9002\u7684\u65f6\u673a\u518d\u6b21\u6620\u7167\u3002"}

        s = suggestions[0]
        try:
            protagonist_row = db.conn.execute("SELECT value FROM user_config WHERE key='protagonist_name'").fetchone()
        except:
            protagonist_row = None
        name = protagonist_row["value"] if protagonist_row else "\u63a2\u7d22\u8005"

        return {
            "suggestion": f"{s['reason']}\\n\\n\u6211\u60f3\u5efa\u8bae\uff0c\u628a\u4f60\u63a5\u4e0b\u6765\u7684\u8fd9\u6bb5\u65c5\u7a0b\u547d\u540d\u4e3a\u300c{s['proposed_name']}\u300d\u3002\u5f53\u7136\uff0c\u8fd9\u53ea\u662f\u4e00\u4e2a\u6620\u7167\u3002\u4f60\u89c9\u5f97\u5462\uff1f\u4f60\u53ef\u4ee5\u63a5\u53d7\u3001\u4fee\u6539\uff0c\u6216\u8005\u544a\u8bc9\u6211\u4e00\u4e2a\u66f4\u597d\u7684\u540d\u5b57\u3002",
            "proposed_name": s["proposed_name"],
            "reason": s["reason"],
            "type": s.get("type", "suggestion")
        }
    except Exception as e:
        raise HTTPException(status_code=500, detail=f"\u7ae0\u8282\u68c0\u67e5\u5931\u8d25: {str(e)}")"""

if old in srv:
    srv = srv.replace(old, new)
    print("Chapter check endpoint fixed", flush=True)
else:
    print("Pattern not found, trying alternatives...", flush=True)
    # Try with different quote escaping
    alt = old.replace('\\"', '"')
    if alt in srv:
        srv = srv.replace(alt, new)
        print("Fixed with alt pattern", flush=True)
    else:
        # Find the section
        idx = srv.find("人生章节检查")
        print(f"Found at index {idx}", flush=True)

with open(srv_path, 'w', encoding='utf-8') as f:
    f.write(srv)
print(f"server.py: {len(srv)} chars", flush=True)
