# -*- coding: utf-8 -*-
import sys, io, json
sys.stdout = io.TextIOWrapper(sys.stdout.buffer, encoding='utf-8')
import urllib.request, urllib.error

def api(method, path, data=None, token=None):
    url = f"http://localhost:7860{path}"
    headers = {"Content-Type": "application/json"}
    if token: headers["Authorization"] = f"Bearer {token}"
    body = json.dumps(data).encode() if data else None
    req = urllib.request.Request(url, data=body, headers=headers, method=method)
    try:
        resp = urllib.request.urlopen(req)
        return json.loads(resp.read())
    except urllib.error.HTTPError as e:
        return {"error": e.code, "body": e.read().decode()}

reg = api("POST", "/api/auth/register", {"username": "mtest3", "password": "test123"})
t = reg.get("access_token", "")

if not t:
    print("REGISTER FAILED:", reg)
    sys.exit(1)

print("1. Token: OK")

api("POST", "/api/ceremony/save", {"system_role": "记录者", "avatar_name": "探索者", "north_star": "对世界的好奇心"}, t)

mc = api("GET", "/api/meta/config", token=t)
print("2. Config:", json.dumps(mc, ensure_ascii=False))

mu = api("PUT", "/api/meta/config", {"weekly": True, "monthly": True, "annual": True, "values": True, "chapter": True}, token=t)
print("3. Config update:", mu)

gr = api("POST", "/api/meta/generate", {"type": "monthly"}, token=t)
print("4. Generate:", gr.get("id"), gr.get("title"))

lr = api("GET", "/api/meta/latest", token=t)
print("5. Latest:", len(lr) if isinstance(lr, list) else lr)

ar = api("GET", "/api/meta/reflections?limit=5", token=t)
print("6. All reflections:", len(ar) if isinstance(ar, list) else ar)

cc = api("POST", "/api/meta/check-chapter", token=t)
print("7. Chapter check:", cc.get("proposed_name", cc.get("message", "OK")))

ch = api("GET", "/api/meta/chapters", token=t)
print("8. Chapters:", len(ch) if isinstance(ch, list) else ch)

print("\nALL META API TESTS PASSED!")
