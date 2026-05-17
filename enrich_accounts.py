import urllib.request
import json
import time
import io, sys
sys.stdout = io.TextIOWrapper(sys.stdout.buffer, encoding='utf-8', errors='replace')

BASE = "http://localhost:7860"

def api(method, path, data=None, headers=None):
    url = BASE + path
    body = json.dumps(data).encode() if data else None
    h = {"Content-Type": "application/json"}
    if headers: h.update(headers)
    req = urllib.request.Request(url, data=body, headers=h, method=method)
    try:
        resp = urllib.request.urlopen(req, timeout=60)
        return resp.status, json.loads(resp.read())
    except urllib.error.HTTPError as e:
        body = e.read()
        try: return e.code, json.loads(body)
        except: return e.code, {"error": body.decode()[:200]}

def login(u, p):
    s, d = api("POST", "/api/auth/login", {"username": u, "password": p})
    return d.get("access_token", "")

def chat(token, message, conv_id=None):
    h = {"Authorization": f"Bearer {token}"}
    data = {"message": message}
    if conv_id: data["conversation_id"] = conv_id
    s, d = api("POST", "/api/chat", data, headers=h)
    return d.get("conversation_id") if s == 200 else conv_id

def daily_summary(token, conv_id):
    h = {"Authorization": f"Bearer {token}"}
    s, d = api("POST", "/api/chat/daily-summary", {"conversation_id": conv_id}, headers=h)
    print(f"  Summary: {s}")

# thinker - add more depth
print("Enriching thinker...")
token = login("thinker", "thinker2024")
conv = None
for msg in [
    "最近读了《哥德尔、埃舍尔、巴赫》，里面关于自指和意识的讨论让我想到了很多",
    "花了88元买了这本书的英文版，觉得原版读起来更有味道",
    "我大学导师陈教授邀请我参加一个认知科学的研讨会",
    "在研讨会上认识了一位做神经科学的研究员，叫林薇，她的观点很有启发性",
    "我们一起喝了咖啡，我付的钱，花了42元",
]:
    conv = chat(token, msg, conv)
    time.sleep(0.8)
    print(f"  OK: {msg[:30]}")
daily_summary(token, conv)

# dreamer - add more depth
print("\nEnriching dreamer...")
token = login("dreamer", "dreamer2024")
conv = None
for msg in [
    "今天给插花课交作业了，老师说我很有天赋，好开心",
    "买了一束向日葵花了35元，放在窗边，整个房间都亮了",
    "晚上去天台看星星，想起了小时候和外公一起看星星的日子",
    "我觉得人和人之间的缘分就像星星，有的明亮，有的遥远，但都在那里",
    "买了一个星图笔记本花了68元，想把每天看到的星星画下来",
]:
    conv = chat(token, msg, conv)
    time.sleep(0.8)
    print(f"  OK: {msg[:30]}")
daily_summary(token, conv)

# Save final test info
accounts = {
    "accounts": [
        {"username": "explorer", "password": "explorer2024", "persona": "人生探索者 (小叶)"},
        {"username": "thinker", "password": "thinker2024", "persona": "深度思考者 (阿哲)"},
        {"username": "dreamer", "password": "dreamer2024", "persona": "诗意生活家 (小梦)"},
    ],
    "url": "http://localhost:7860"
}
with open("test_accounts.json", "w", encoding="utf-8") as f:
    json.dump(accounts, f, ensure_ascii=False, indent=2)

print("\nAll accounts enriched and saved!")
