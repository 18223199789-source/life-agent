# -*- coding: utf-8 -*-
import sys, io
sys.stdout = io.TextIOWrapper(sys.stdout.buffer, encoding='utf-8')

srv_path = r'd:\AI项目\life-agent\new\server.py'
with open(srv_path, 'r', encoding='utf-8') as f:
    srv = f.read()

# Find and replace the chapter check function
old_start = '# ===== 人生章节检查 ====='
old_end = '"type": s.get("type", "suggestion")\n    }'

p1 = srv.find(old_start)
p2 = srv.find(old_end, p1)

if p1 >= 0 and p2 >= 0:
    p2 += len(old_end)
    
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
                    "proposed_name": gd["title"][:8] if gd.get("title") else "新篇章",
                    "reason": f"你完成了「{gd.get('title', '目标')}」，这或许是一个章节的句点。",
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
                "proposed_name": f"后{d['name'][:2]}时代",
                "reason": f"「{d['name']}」曾是高频出现的人物，但最近已淡出你的记录。",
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
                name = protagonist_row["value"] if protagonist_row else "探索者"
                return {
                    "suggestion": f"欢迎来到你的人生档案馆，{name}。这将是你的第一章。你想叫它什么？",
                    "proposed_name": "起点",
                    "reason": "一切故事的开始。"
                }

            return {"message": "当前没有检测到需要更新章节的信号。系统会在合适的时机再次映照。"}

        s = suggestions[0]
        try:
            protagonist_row = db.conn.execute("SELECT value FROM user_config WHERE key='protagonist_name'").fetchone()
        except:
            protagonist_row = None
        name = protagonist_row["value"] if protagonist_row else "探索者"

        return {
            "suggestion": f"{s['reason']}\\n\\n我想建议，把你接下来的这段旅程命名为「{s['proposed_name']}」。当然，这只是一个映照。你觉得呢？你可以接受、修改，或者告诉我一个更好的名字。",
            "proposed_name": s["proposed_name"],
            "reason": s["reason"],
            "type": s.get("type", "suggestion")
        }
    except Exception as e:
        raise HTTPException(status_code=500, detail=f"章节检查失败: {str(e)}")"""

    srv = srv[:p1] + new + srv[p2:]
    print(f"Fixed chapter check. Range: {p1}-{p2}", flush=True)
else:
    print(f"Markers not found: p1={p1}, p2={p2}", flush=True)

with open(srv_path, 'w', encoding='utf-8') as f:
    f.write(srv)
print(f"server.py: {len(srv)} chars", flush=True)
