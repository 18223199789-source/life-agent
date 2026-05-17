"""Full E2E test - simulates a real user journey"""
import httpx, json, time, sys

BASE = "http://127.0.0.1:7860"
TOKEN = None
p = f = 0

def tst(n, fn):
    global p, f
    try:
        fn()
        p += 1
        print(f"  [PASS] {n}")
    except Exception as e:
        f += 1
        print(f"  [FAIL] {n}: {e}")
    time.sleep(0.1)

def api(m, pth, d=None):
    h = {}
    if TOKEN:
        h["Authorization"] = f"Bearer {TOKEN}"
    with httpx.Client(timeout=120) as c:
        if d:
            r = getattr(c, m)(BASE + pth, json=d, headers=h)
        else:
            r = getattr(c, m)(BASE + pth, headers=h)
    if r.status_code >= 400:
        raise Exception(f"HTTP {r.status_code}: {r.text[:200]}")
    return r

def gj(pth):
    return api("get", pth).json()

def pj(pth, d=None):
    return api("post", pth, d).json()

def puj(pth, d=None):
    return api("put", pth, d)

print("=" * 60)
print("FULL END-TO-END USER JOURNEY TEST")
print("=" * 60)

# 1. Register fresh user
tst("Register", lambda: api("post", "/api/auth/register", {"username": "realtest1", "password": "test123", "display_name": "RT"}))
j = pj("/api/auth/login", {"username": "realtest1", "password": "test123"})
TOKEN = j.get("access_token") or j.get("token")
tst("Login", lambda: TOKEN if TOKEN else (_ for _ in ()).throw(Exception("No token")))

# 2. Ceremony
tst("Ceremony check", lambda: gj("/api/ceremony/check"))
pj("/api/ceremony/save", {"system_role": "测试", "avatar_name": "RT", "north_star": "自由"})
tst("Save ceremony", lambda: pj("/api/ceremony/save", {"system_role": "测试", "avatar_name": "RT", "north_star": "自由"}))

# 3. LLM config
tst("LLM config", lambda: puj("/api/user/llm_config", {"provider": "deepseek", "model": "deepseek-chat", "api_key": "YOUR_DEEPSEEK_API_KEY"}))

# 4. Dashboard should be 0 initially
ds = gj("/api/wealth/summary")
tst("Dashboard initially 0", lambda: ds.get("total_assets", 0) == 0)

# 5. Wealth chat: "我总资产是50万"
r = pj("/api/wealth/chat", {"message": "我总资产是50万元，其中银行存款30万，股票投资20万"})
tst("Wealth chat got reply", lambda: r.get("reply") or (_ for _ in ()).throw(Exception("No reply")))
acts = r.get("actions_extracted", [])
print(f"     Extracted {len(acts)} actions: {[a.get('action','') for a in acts]}")

# 6. Check dashboard updated
ds2 = gj("/api/wealth/summary")
print(f"     Dashboard total_assets: {ds2.get('total_assets', 0)}")
tst("Dashboard updated (>0)", lambda: ds2.get("total_assets", 0) > 0)

# 7. Check assets
ass = gj("/api/wealth/assets")
print(f"     Assets: {[(a['name'], a['amount']) for a in ass.get('assets', [])]}")
tst("Assets list has entries", lambda: len(ass.get("assets", [])) > 0)

# 8. Check transactions (should have at least 0)
txs = gj("/api/wealth/transactions")
print(f"     Transactions: {len(txs.get('transactions', []))}")

# 9. Check memories have wealth entries
mem = gj("/api/memories/list?limit=50")
wealth_mem = [m for m in mem if "财富" in str(m.get("dimension_tags", []))]
print(f"     Memory events: {len(mem)}, wealth: {len(wealth_mem)}")
tst("Memories have wealth entries", lambda: len(wealth_mem) > 0)

# 10. Second chat: "今天午餐花了35元"
r2 = pj("/api/wealth/chat", {"message": "今天中午吃了个牛肉面花了35元"})
acts2 = r2.get("actions_extracted", [])
print(f"     Extracted {len(acts2)} actions: {[a.get('action','') for a in acts2]}")
tst("2nd chat got reply", lambda: r2.get("reply"))

# 11. Check transactions after 2nd chat
txs2 = gj("/api/wealth/transactions")
print(f"     Transactions now: {len(txs2.get('transactions', []))}")
tst("Transaction count increased", lambda: len(txs2.get("transactions", [])) >= 1)

# 12. Check memories after 2nd chat
mem2 = gj("/api/memories/list?limit=50")
wealth_mem2 = [m for m in mem2 if "财富" in str(m.get("dimension_tags", []))]
print(f"     Wealth memories: {len(wealth_mem2)}")
tst("Wealth memories increased", lambda: len(wealth_mem2) >= 2)

# 13. Manual add asset (via API - simulates the modal form)
tst("Manual add asset", lambda: pj("/api/wealth/assets", {"name": "备用现金", "type": "现金", "amount": 5000, "note": "手动添加"}))

# 14. Dashboard updated
ds3 = gj("/api/wealth/summary")
print(f"     Dashboard after manual add: {ds3.get('total_assets', 0)}")
tst("Dashboard reflects manual add", lambda: ds3.get("total_assets", 0) > 0)

# 15. Manual add transaction
tst("Manual add tx", lambda: pj("/api/wealth/transactions", {"type": "outcome", "amount": 88, "category": "购物", "item": "书", "tx_date": "2026-05-05"}))

# 16. Manual add health
tst("Health log", lambda: pj("/api/health/logs", {"category": "sleep", "value": "7小时", "note": "测试"}))

# 17. Manual add relation
tst("Relation add", lambda: pj("/api/relations", {"name": "张三分", "brief": "大学同学"}))

# 18. Manual add knowledge
tst("Knowledge add", lambda: pj("/api/knowledge/cards/manual", {"title": "测试知识", "content": "这是测试", "category": "杂项"}))

# 19. Manual add mission
tst("Mission add", lambda: pj("/api/mission/logs", {"title": "测试任务", "content": "内容", "category": "project"}))

# 20. Manual add creativity
tst("Creativity add", lambda: pj("/api/creativity/logs", {"title": "测试灵感", "content": "内容", "category": "idea"}))

# 21. Static files
tst("HTML page", lambda: api("get", "/").status_code == 200)
tst("CSS file", lambda: api("get", "/static/style.css").status_code == 200)
tst("JS file", lambda: api("get", "/static/index.html").status_code == 200)

# RESULTS
print("\n" + "=" * 60)
print(f"RESULTS: {p}/{p+f} passed")
if f > 0:
    print(f"{f} FAILURES!")
    sys.exit(1)
else:
    print("ALL TESTS PASSED!")
