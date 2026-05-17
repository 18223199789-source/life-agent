"""
Core API tests for Life Agent.
Run: python -m pytest tests/test_api.py -v
or:  python tests/test_api.py
"""
import sys
import os
sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

try:
    import pytest
except ImportError:
    pytest = None
from fastapi.testclient import TestClient
from server import app

client = TestClient(app)

# Use a unique test user to avoid conflicts
TEST_USER = "testrunner"
TEST_PASS = "test123"
token = None


class TestAuth:
    """登录与注册"""

    def test_register(self):
        resp = client.post("/api/auth/register", json={
            "username": TEST_USER, "password": TEST_PASS
        })
        assert resp.status_code in (200, 400)  # 200=created, 400=already exists

    def test_login(self):
        global token
        resp = client.post("/api/auth/login", json={
            "username": TEST_USER, "password": TEST_PASS
        })
        assert resp.status_code == 200
        data = resp.json()
        assert "access_token" in data
        token = data["access_token"]

    def test_login_fail(self):
        resp = client.post("/api/auth/login", json={
            "username": "noone", "password": "wrong"
        })
        assert resp.status_code == 401


class TestPersonality:
    """人格槽位 CRUD"""

    @property
    def headers(self):
        return {"Authorization": f"Bearer {token}"}

    def test_list_personalities(self):
        resp = client.get("/api/personalities", headers=self.headers)
        assert resp.status_code == 200
        data = resp.json()
        assert isinstance(data, list)
        assert any(p["id"] == "xiaowu" for p in data)

    def test_get_active(self):
        resp = client.get("/api/personality/active", headers=self.headers)
        assert resp.status_code == 200
        data = resp.json()
        assert "active_id" in data

    def test_switch_personality(self):
        resp = client.put("/api/personality/active", json={
            "personality_id": "xiaowu"
        }, headers=self.headers)
        assert resp.status_code == 200
        assert resp.json()["active_id"] == "xiaowu"

    def test_switch_invalid(self):
        resp = client.put("/api/personality/active", json={
            "personality_id": "nonexistent_xyz"
        }, headers=self.headers)
        assert resp.status_code == 404


class TestChat:
    """对话接口"""

    @property
    def headers(self):
        return {"Authorization": f"Bearer {token}"}

    def test_chat_simple(self):
        resp = client.post("/api/chat", json={
            "message": "你好，今天天气真好"
        }, headers=self.headers)
        assert resp.status_code == 200
        data = resp.json()
        assert "reply" in data
        assert len(data["reply"]) > 0

    def test_chat_empty(self):
        resp = client.post("/api/chat", json={
            "message": ""
        }, headers=self.headers)
        assert resp.status_code == 400


class TestMemory:
    """记忆系统"""

    @property
    def headers(self):
        return {"Authorization": f"Bearer {token}"}

    def test_get_config(self):
        resp = client.get("/api/memory/config", headers=self.headers)
        assert resp.status_code == 200

    def test_list_memories(self):
        resp = client.get("/api/memories/list", headers=self.headers)
        assert resp.status_code == 200
        data = resp.json()
        assert isinstance(data, list)


class TestGreeting:
    """动态问候"""

    @property
    def headers(self):
        return {"Authorization": f"Bearer {token}"}

    def test_greeting(self):
        resp = client.get("/api/greeting", headers=self.headers)
        assert resp.status_code == 200
        data = resp.json()
        assert "greeting" in data


class TestAuthFlow:
    """需要认证的接口在无 token 时返回 401/403"""

    def test_no_token_chat(self):
        resp = client.post("/api/chat", json={"message": "hi"})
        assert resp.status_code in (401, 403)

    def test_no_token_personalities(self):
        resp = client.get("/api/personalities")
        assert resp.status_code in (401, 403)


if __name__ == "__main__":
    # Run directly without pytest
    print("=== Life Agent API Tests ===\n")

    passed = 0
    failed = 0

    def run_test(name, fn):
        global passed, failed
        try:
            fn()
            print(f"  PASS  {name}")
            passed += 1
        except Exception as e:
            print(f"  FAIL  {name}: {e}")
            failed += 1

    # Auth
    print("[Auth]")
    t = TestAuth()
    run_test("register", t.test_register)
    run_test("login", t.test_login)
    run_test("login_fail", t.test_login_fail)

    # Personality
    print("[Personality]")
    tp = TestPersonality()
    run_test("list", tp.test_list_personalities)
    run_test("get_active", tp.test_get_active)
    run_test("switch", tp.test_switch_personality)
    run_test("switch_invalid", tp.test_switch_invalid)

    # Chat
    print("[Chat]")
    tc = TestChat()
    run_test("simple", tc.test_chat_simple)

    # Memory
    print("[Memory]")
    tm = TestMemory()
    run_test("get_config", tm.test_get_config)
    run_test("list", tm.test_list_memories)

    # Greeting
    print("[Greeting]")
    tg = TestGreeting()
    run_test("greeting", tg.test_greeting)

    # Auth flow
    print("[AuthFlow]")
    taf = TestAuthFlow()
    run_test("no_token_chat", taf.test_no_token_chat)
    run_test("no_token_personalities", taf.test_no_token_personalities)

    print(f"\n{passed} passed, {failed} failed out of {passed + failed} tests")
    if failed:
        sys.exit(1)
