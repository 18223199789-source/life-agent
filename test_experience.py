"""全面体验测试 — 输出到文件避免终端编码问题"""
import json, urllib.request, sys

BASE = "http://localhost:7862"
TOKEN = None
results = []

def log(s):
    results.append(s)
    print(s)

def api(method, path, data=None):
    url = BASE + path
    body = json.dumps(data).encode() if data else None
    req = urllib.request.Request(url, data=body, method=method)
    req.add_header("Authorization", f"Bearer {TOKEN}")
    req.add_header("Content-Type", "application/json")
    try:
        with urllib.request.urlopen(req, timeout=90) as resp:
            return json.loads(resp.read())
    except Exception as e:
        return {"error": str(e)}

# Login
r = api("POST", "/api/auth/login", {"username":"lifeagent","password":"demo123456"})
TOKEN = r.get("access_token")
log("=== Login OK ===")

# ======== 1. SPACE CARDS ========
log("\n======== 1. SPACE CARDS ========")
cards_data = api("GET", "/api/space/cards")
cards = cards_data.get("cards", [])
log(f"Total cards: {len(cards)}")
for c in cards:
    log(f"  [{c.get('priority')}] {c.get('agent')}: {c.get('message','')[:100]}")
    log(f"       -> [{c.get('action_label')}] {c.get('action_type')}")

# ======== 2. CHAT ========
log("\n======== 2. CHAT ========")

log("\n[Test: memory-aware conversation]")
r = api("POST", "/api/chat", {"message": "最近膝盖怎么样来着？之前跑步说疼"})
conv_id = r.get("conversation_id")
log(f"[user] 最近膝盖怎么样来着？跑步说疼")
log(f"[xiaowu] {r.get('reply','')[:200]}")

log("\n[Test: emotional + memory]")
r = api("POST", "/api/chat", {"message": "爷爷做手术了，心情不太好", "conversation_id": conv_id})
log(f"[user] 爷爷做手术了，心情不太好")
log(f"[xiaowu] {r.get('reply','')[:200]}")

log("\n[Test: cross-reference - mention a person from memory]")
r = api("POST", "/api/chat", {"message": "小李下周生日，你觉得我该送他什么？他好像在创业来着", "conversation_id": conv_id})
log(f"[user] 小李下周生日，该送什么？他好像在创业")
log(f"[xiaowu] {r.get('reply','')[:200]}")

log("\n[Test: follow-up on same topic - should remember context]")
r = api("POST", "/api/chat", {"message": "我觉得送本书挺好的", "conversation_id": conv_id})
log(f"[user] 我觉得送本书挺好的")
log(f"[xiaowu] {r.get('reply','')[:200]}")

log("\n[Test: question with opinion expected]")
r = api("POST", "/api/chat", {"message": "你觉得我该继续学 Rust 还是回去把 Python 搞熟？", "conversation_id": conv_id})
log(f"[user] 该继续学Rust还是回去把Python搞熟？")
log(f"[xiaowu] {r.get('reply','')[:200]}")

log("\n[Test: knowledge detection in chat]")
r = api("POST", "/api/chat", {"message": "学了Python的装饰器，本质是闭包的语法糖", "conversation_id": conv_id})
ke = r.get("knowledge_extracted")
log(f"[user] 学了Python的装饰器，本质是闭包的语法糖")
log(f"[xiaowu] {r.get('reply','')[:150]}")
log(f"[knowledge_detected] auto_created={ke.get('auto_created') if ke else 'N/A'}, title={ke.get('title','') if ke else 'N/A'}")

# ======== 3. KNOWLEDGE ========
log("\n======== 3. KNOWLEDGE ========")
r = api("POST", "/api/knowledge/search", {"message": "Rust"})
log(f"Search 'Rust': {len(r.get('results',[]))} results")
for item in r.get("results", [])[:3]:
    log(f"  - {item.get('title','')} [{item.get('relevance','')}]")

r = api("POST", "/api/knowledge/chat", {"message": "帮我梳理一下我有的知识"})
log(f"\nKnowledge chat response:")
log(f"  {r.get('reply','')[:250]}")
if r.get("pending_cards"):
    log(f"  Pending cards: {len(r['pending_cards'])}")

# ======== 4. WEALTH ========
log("\n======== 4. WEALTH ========")
r = api("GET", "/api/wealth/summary")
if "error" not in r:
    log(f"Total assets: {r.get('total_assets','N/A')}")

r = api("POST", "/api/wealth/chat", {"message": "最近一个月我花了多少钱，花在哪了"})
log(f"Wealth chat: {r.get('reply','')[:200]}")

# ======== 5. MEMORIES ========
log("\n======== 5. MEMORIES ========")
r = api("GET", "/api/memories/narrative?limit=5")
items = r.get("items", [])
log(f"Narrative items: {len(items)}")
for item in items[:3]:
    log(f"  [{item.get('timestamp','')[:10]}] {(item.get('draft') or '')[:80]}")

r = api("GET", "/api/memories/insights")
log(f"Insights: total_events={r.get('total_events','N/A')}")

# ======== 6. GREETING (dynamic) ========
log("\n======== 6. GREETING ========")
r = api("GET", "/api/greeting")
log(f"Greeting: {r.get('greeting','')[:150]}")
log(f"Highlights: {r.get('highlights',[])}")
reminders = r.get("reminders",{})
log(f"Health alerts: {reminders.get('health',[])}")
log(f"Goal alerts: {reminders.get('goals',[])}")

log("\n======== ALL TESTS COMPLETE ========")
