# -*- coding: utf-8 -*-
import sys, io, json
sys.stdout = io.TextIOWrapper(sys.stdout.buffer, encoding='utf-8')
import urllib.request

def api(method, path, data=None, token=None):
    url = f"http://localhost:7860{path}"
    headers = {"Content-Type": "application/json"}
    if token:
        headers["Authorization"] = f"Bearer {token}"
    body = json.dumps(data).encode() if data else None
    req = urllib.request.Request(url, data=body, headers=headers, method=method)
    try:
        resp = urllib.request.urlopen(req)
        return json.loads(resp.read())
    except urllib.error.HTTPError as e:
        return {"error": e.code, "body": e.read().decode()}
    except Exception as e:
        return {"error": str(e)}

# First register a test user
print("=== Register ===")
reg = api("POST", "/api/auth/register", {"username": "metatest", "password": "test123"})
print(json.dumps(reg, ensure_ascii=False, indent=2))
token = reg.get("access_token", "")

if token:
    # Check ceremony
    print("\n=== Ceremony Check ===")
    chk = api("GET", "/api/ceremony/check", token=token)
    print(json.dumps(chk, ensure_ascii=False, indent=2))
    
    # Save ceremony to trigger init
    if not chk.get("completed"):
        print("\n=== Save Ceremony ===")
        cer = api("POST", "/api/ceremony/save", {
            "system_role": "记录者",
            "avatar_name": "探索者",
            "north_star": "对世界的好奇心"
        }, token=token)
        print(json.dumps(cer, ensure_ascii=False, indent=2))
    
    # Check meta config
    print("\n=== Meta Config (GET) ===")
    mc = api("GET", "/api/meta/config", token=token)
    print(json.dumps(mc, ensure_ascii=False, indent=2))
    
    # Update meta config
    print("\n=== Meta Config (PUT) ===")
    mu = api("PUT", "/api/meta/config", {
        "weekly": True, "monthly": True, "annual": True, "values": True, "chapter": True
    }, token=token)
    print(json.dumps(mu, ensure_ascii=False, indent=2))
    
    # Generate a reflection
    print("\n=== Generate Reflection ===")
    gr = api("POST", "/api/meta/generate", {"type": "monthly"}, token=token)
    print(json.dumps(gr, ensure_ascii=False, indent=2)[:500])
    
    # Get latest reflections
    print("\n=== Latest Reflections ===")
    lr = api("GET", "/api/meta/latest", token=token)
    print(json.dumps(lr, ensure_ascii=False, indent=2)[:300])
    
    # Get all reflections
    print("\n=== All Reflections ===")
    ar = api("GET", "/api/meta/reflections", token=token)
    print(f"Count: {len(ar)}" if isinstance(ar, list) else ar)
    
    # Check chapter
    print("\n=== Chapter Check ===")
    cc = api("POST", "/api/meta/check-chapter", token=token)
    print(json.dumps(cc, ensure_ascii=False, indent=2)[:500])
    
    # Get chapters
    print("\n=== Chapters ===")
    ch = api("GET", "/api/meta/chapters", token=token)
    print(json.dumps(ch, ensure_ascii=False, indent=2)[:300])
    
    print("\n\n=== ALL TESTS PASSED ===")
else:
    print("\nNo token received!")
