import urllib.request
import json
import time

BASE = "http://localhost:7860"

def api(method, path, data=None, headers=None):
    url = BASE + path
    body = json.dumps(data).encode() if data else None
    h = {"Content-Type": "application/json"}
    if headers: h.update(headers)
    req = urllib.request.Request(url, data=body, headers=h, method=method)
    try:
        resp = urllib.request.urlopen(req, timeout=120)
        return resp.status, json.loads(resp.read())
    except urllib.error.HTTPError as e:
        body = e.read()
        try: return e.code, json.loads(body)
        except: return e.code, {"error": body.decode()[:200]}
    except Exception as e:
        return 0, {"error": str(e)}

def login(username, password):
    s, d = api("POST", "/api/auth/login", {"username": username, "password": password})
    return d.get("access_token", "")

def ensure_account(username, password):
    token = login(username, password)
    if not token:
        s, d = api("POST", "/api/auth/register", {"username": username, "password": password})
        token = d.get("access_token", "")
    return token

def chat(token, message):
    h = {"Authorization": f"Bearer {token}"}
    s, d = api("POST", "/api/chat", {"message": message}, headers=h)
    if s == 200:
        return d.get("conversation_id")
    return None

def daily_summary(token, conv_id):
    h = {"Authorization": f"Bearer {token}"}
    s, d = api("POST", "/api/chat/daily-summary", {"conversation_id": conv_id}, headers=h)
    print(f"    Summary: {s}")
    return s in [200, 422]

def save_ceremony(token, role, name, star):
    h = {"Authorization": f"Bearer {token}"}
    return api("POST", "/api/ceremony/save", {"system_role": role, "avatar_name": name, "north_star": star}, headers=h)

def check_all(token, label):
    h = {"Authorization": f"Bearer {token}"}
    print(f"\n  === {label} Check ===")
    s, d = api("GET", "/api/tree", headers=h)
    print(f"  Tree: {s} branches={len(d.get('branches',[]))} leaves={len(d.get('leaves',[]))} fruits={len(d.get('fruits',[]))} birds={len(d.get('birds',[]))} flowers={len(d.get('flowers',[]))}")
    s, d = api("GET", "/api/memories/narrative", headers=h)
    print(f"  Narrative: {s} cards={len(d.get('cards',[]))} total={d.get('total',0)}")
    s, d = api("GET", "/api/transactions/detail", headers=h)
    print(f"  Transactions: {s} items={len(d.get('items',[]))} total={d.get('total',0)}")
    s, d = api("GET", "/api/knowledge/detail", headers=h)
    print(f"  Knowledge: {s} items={len(d.get('items',[]))}")
    s, d = api("GET", "/api/relations/detail", headers=h)
    print(f"  Relations: {s} items={len(d.get('items',[]))}")

# ============================================================
# ACCOUNT 1: explorer
# ============================================================
print("=" * 60)
print("ACCOUNT: explorer")
print("=" * 60)
token1 = ensure_account("explorer", "explorer2024")
print(f"Token: {'OK' if token1 else 'FAIL'}")

save_ceremony(token1, "人生探索者", "小叶", "找到热爱的事业")
print("Ceremony: saved")

check_all(token1, "BEFORE")

# Add more messages
print("\n  Adding messages...")
conv = None
messages = [
    "你好！我叫小叶，最近我在思考要不要换工作",
    "我现在是一家互联网公司的产品经理，干了3年了，感觉有点倦怠",
    "我其实一直想开一家自己的咖啡店，但总觉得风险太大了",
    "今天去了朋友开的书店，看到他在做自己喜欢的事，真的很羡慕",
    "下午回家路上买了杯咖啡，花了35块钱，虽然是连锁店的但味道还不错",
    "晚上和女朋友小雅去吃了火锅，消费了280元，聊了很多关于未来的计划",
    "她建议我先利用周末时间去咖啡店打工体验一下",
    "我觉得这个建议很好，可以零风险尝试",
    "今天读了《被讨厌的勇气》，里面说人生不是由别人赋予的，而是自己选择的",
    "最近也在学习手冲咖啡，买了些器具花了450元，感觉打开了新世界",
]
for msg in messages:
    conv = chat(token1, msg)
    if conv is None:
        print(f"    Chat FAILED at: {msg[:30]}")
    time.sleep(0.5)
print("  10 messages sent.")

if conv:
    daily_summary(token1, conv)

check_all(token1, "AFTER")

# ============================================================
# ACCOUNT 2: thinker
# ============================================================
print("\n" + "=" * 60)
print("ACCOUNT: thinker")
print("=" * 60)
token2 = ensure_account("thinker", "thinker2024")
print(f"Token: {'OK' if token2 else 'FAIL'}")

save_ceremony(token2, "深度思考者", "阿哲", "理解世界的本质")
print("Ceremony: saved")

check_all(token2, "BEFORE")

print("\n  Adding messages...")
conv2 = None
messages2 = [
    "你好，我想和你聊聊关于人工智能和人类意识的话题",
    "最近在思考一个问题：如果AI真的有了意识，我们应该怎么对待它？",
    "我读过一些关于意识本质的哲学著作，比如丹尼特的《意识的解释》",
    "今天花了150元买了本《千脑智能》，霍金斯的理论很有趣",
    "刚才去健身房跑步了40分钟，感觉身体和思想都需要锻炼",
    "我最近在研究冥想，发现它帮助我更好地观察自己的思维过程",
    "买了冥想坐垫花了200元，坐上去确实比直接坐地上舒服多了",
    "高中同学老张联系我了，说在做AI创业，想拉我加入",
    "我们一起吃了顿饭花了180元，聊得挺深入的",
    "老子说'为学日益，为道日损'，学习的本质是不是在不断做减法？",
]
for msg in messages2:
    conv2 = chat(token2, msg)
    if conv2 is None:
        print(f"    Chat FAILED at: {msg[:30]}")
    time.sleep(0.5)
print("  10 messages sent.")

if conv2:
    daily_summary(token2, conv2)

check_all(token2, "AFTER")

# ============================================================
# ACCOUNT 3: dreamer
# ============================================================
print("\n" + "=" * 60)
print("ACCOUNT: dreamer")
print("=" * 60)
token3 = ensure_account("dreamer", "dreamer2024")
print(f"Token: {'OK' if token3 else 'FAIL'}")

save_ceremony(token3, "诗意生活家", "小梦", "创造美好的事物")
print("Ceremony: saved")

check_all(token3, "BEFORE")

print("\n  Adding messages...")
conv3 = None
messages3 = [
    "你好呀！今天下着小雨，我坐在窗边画画，感觉很宁静",
    "我在画雨中的城市，雨滴把霓虹灯的颜色揉碎在玻璃上",
    "去买了新的水彩颜料花了120元，颜色好漂亮",
    "晚上妈妈打电话来，聊了半小时，她说想我了",
    "给妈妈买了一条围巾作为礼物，花了180元",
    "最近在学插花，感觉插花和画画一样，都是在组织空间和色彩",
    "报名了一个线上插花课花了299元，期待明天开课",
    "好朋友丽丽来找我，我们去了美术馆看展，门票60元",
    "看到一幅关于爱与孤独的装置艺术，站在那里看了十分钟",
    "晚上回家烤了面包，满屋子都是麦香，这就是生活中的小确幸吧",
]
for msg in messages3:
    conv3 = chat(token3, msg)
    if conv3 is None:
        print(f"    Chat FAILED at: {msg[:30]}")
    time.sleep(0.5)
print("  10 messages sent.")

if conv3:
    daily_summary(token3, conv3)

check_all(token3, "AFTER")

# Save final
result = {
    "accounts": [
        {"username": "explorer", "password": "explorer2024", "persona": "探索者"},
        {"username": "thinker", "password": "thinker2024", "persona": "思考者"},
        {"username": "dreamer", "password": "dreamer2024", "persona": "梦想家"},
    ]
}
with open("test_accounts.json", "w", encoding="utf-8") as f:
    json.dump(result, f, ensure_ascii=False, indent=2)

print("\n" + "=" * 60)
print("ALL DONE! Accounts saved.")
print("explorer / explorer2024")
print("thinker / thinker2024")
print("dreamer / dreamer2024")
print("=" * 60)
