"""
QQ 桥接器 — 把 Life Agent 接入 QQ 个人号

依赖: pip install websocket-client requests
配合: NapCatQQ (https://github.com/NapNeko/NapCatQQ)

NapCat 配置 → 反向 WebSocket → ws://127.0.0.1:8090
QQ 消息 → bridge → Life Agent API → 回复 → QQ
"""

import json, time, threading, random, re
import logging
import requests
from websocket import WebSocketApp

logging.basicConfig(level=logging.INFO, format='%(asctime)s [QQ] %(message)s')
logger = logging.getLogger("qq_bridge")

# ============ 配置 ============
LIFE_AGENT_URL = "http://127.0.0.1:7860"
LIFE_AGENT_USER = "test"       # Life Agent 登录用户名
LIFE_AGENT_PASS = "test123"    # Life Agent 登录密码
NAP_CAT_WS = "ws://127.0.0.1:3001"  # NapCat OneBot11 WS 服务端

# 白名单：只有这些 QQ 号能使用 AI。空列表 = 所有人可用
ALLOWED_USERS = ["2369667868"]  # 只有这个号能用 AI
# 非白名单用户的回复（设为 "" 则不回复）
STRANGER_REPLY = "抱歉，这是私人助手，不对外开放。"

# ============ 登录 Life Agent ============
_token = None
_conv_ids = {}  # 每个 QQ 用户独立的对话 ID

def get_token():
    global _token
    if _token:
        return _token
    try:
        r = requests.post(f"{LIFE_AGENT_URL}/api/auth/login",
                         json={"username": LIFE_AGENT_USER, "password": LIFE_AGENT_PASS},
                         timeout=10)
        _token = r.json().get("access_token", "")
        logger.info(f"Life Agent 登录成功")
        return _token
    except Exception as e:
        logger.error(f"登录失败: {e}")
        return ""

def chat_with_agent(message, user_id, sender_name=""):
    """把 QQ 消息发给 Life Agent，每个用户独立对话"""
    global _conv_ids
    token = get_token()
    if not token:
        return "（连接 Life Agent 失败）"

    msg = message.strip()
    # 提示 AI 可以智能分段
    split_hint = (
        "\n\n[你正在QQ上聊天。想分多条消息发送时（像真人聊天），用 [split] 分隔。"
        "例如：\"今天过得怎么样？[split]对了，上次说的那事。[split]明天早点休息哦\" 会拆成三条发出。]"
    )
    msg = msg + split_hint
    body = {"message": msg}
    if user_id in _conv_ids:
        body["conversation_id"] = _conv_ids[user_id]

    try:
        r = requests.post(f"{LIFE_AGENT_URL}/api/chat",
                         json=body,
                         headers={"Authorization": f"Bearer {token}"},
                         timeout=60)
        if r.status_code == 401:
            _token = None
            return "（登录过期，请重试）"
        d = r.json()
        _conv_ids[user_id] = d.get("conversation_id", _conv_ids.get(user_id))
        reply = d.get("reply", "")
        return reply if reply else None  # 空回复 = AI 选择沉默，不发送
    except Exception as e:
        logger.error(f"Chat 失败: {e}")
        return "（网络问题，稍后再试）"

# ============ QQ 消息处理 (OneBot v11) ============
def on_message(ws, raw):
    """收到 NapCat 的 WebSocket 消息"""
    try:
        data = json.loads(raw)
    except:
        return

    # 调试：打印所有收到的消息类型
    post_type = data.get("post_type", "?")
    msg_type = data.get("message_type", "?")
    logger.info(f"收到消息: post_type={post_type}, message_type={msg_type}, "
                f"raw={raw[:200]}")

    # 只处理私聊消息
    if post_type != "message":
        return
    if msg_type != "private":
        logger.info(f"跳过非私聊消息: {msg_type}")
        return

    user_id = str(data.get("user_id", ""))
    sender = data.get("sender", {})
    nickname = sender.get("nickname", "")

    # 白名单检查
    if ALLOWED_USERS and user_id not in ALLOWED_USERS:
        logger.info(f"非白名单用户 {user_id}({nickname}) 发来消息，已拦截")
        if STRANGER_REPLY:
            _send_text_reply(ws, data, STRANGER_REPLY)
        return

    # 提取纯文本
    raw_msg = data.get("raw_message", data.get("message", ""))
    if isinstance(raw_msg, list):
        # OneBot 数组格式：[{"type":"text","data":{"text":"你好"}}]
        text_parts = []
        for seg in raw_msg:
            if isinstance(seg, dict) and seg.get("type") == "text":
                text_parts.append(seg.get("data", {}).get("text", ""))
            elif isinstance(seg, str):
                text_parts.append(seg)
        message = "".join(text_parts)
    else:
        message = str(raw_msg)

    if not message.strip():
        return

    logger.info(f"收到 QQ({nickname}): {message[:60]}")

    # 发给 Life Agent
    reply = chat_with_agent(message, user_id, nickname)
    if reply and reply.strip():
        _send_reply(ws, data, reply)
    else:
        logger.info(f"AI 选择沉默，不回复")

def _send_text_reply(ws, event, text):
    """发送纯文本回复（不分段）"""
    reply_msg = {
        "action": "send_private_msg",
        "params": {
            "user_id": event.get("user_id"),
            "message": [{"type": "text", "data": {"text": text}}]
        }
    }
    try:
        ws.send(json.dumps(reply_msg))
    except:
        pass

def _send_reply(ws, event, text, max_len=400):
    """回复 QQ 消息，按 [split] 拆分，多条发送"""
    parts = [p.strip() for p in text.split("[split]") if p.strip()]

    for i, part in enumerate(parts):
        reply_msg = {
            "action": "send_private_msg",
            "params": {
                "user_id": event.get("user_id"),
                "message": [{"type": "text", "data": {"text": part}}]
            }
        }
        if event.get("echo"):
            reply_msg["echo"] = event["echo"]
        try:
            ws.send(json.dumps(reply_msg))
        except:
            pass
        if len(parts) > 1 and i < len(parts) - 1:
            time.sleep(random.uniform(0.5, 1.0))

def on_error(ws, error):
    logger.error(f"WS error: {error}")

def on_close(ws, status, msg):
    logger.info(f"WS closed: {status} {msg}")

def on_open(ws):
    logger.info("NapCat 已连接。等待 QQ 消息...")

# ============ 内部 HTTP：供 outreach 等模块调用 ============
_bridge_ws = None
_target_qq = ALLOWED_USERS[0] if ALLOWED_USERS else "2369667868"

def _start_http_server():
    """启动内部 HTTP 服务，接收来自 outreach scheduler 的发送请求"""
    from http.server import HTTPServer, BaseHTTPRequestHandler

    class Handler(BaseHTTPRequestHandler):
        def do_POST(self):
            if self.path == "/send":
                length = int(self.headers.get("Content-Length", 0))
                body = json.loads(self.rfile.read(length))
                msg = body.get("message", "")
                if msg and _bridge_ws:
                    _send_text_reply(_bridge_ws, {"user_id": _target_qq}, msg)
                    self.send_response(200)
                    self.end_headers()
                    self.wfile.write(b'{"ok":true}')
                    logger.info(f"Outreach message sent via QQ")
                else:
                    self.send_response(400)
                    self.end_headers()
                    self.wfile.write(b'{"ok":false,"error":"no ws or msg"}')
            else:
                self.send_response(404)
                self.end_headers()
        def log_message(self, *args): pass  # silence

    srv = HTTPServer(("127.0.0.1", 7870), Handler)
    logger.info(f"内部 HTTP: 127.0.0.1:7870 (target QQ: {_target_qq})")
    srv.serve_forever()


def main():
    global _bridge_ws
    logger.info("QQ 桥接器启动")
    logger.info(f"Life Agent: {LIFE_AGENT_URL}")
    logger.info(f"连接 NapCat WebSocket: {NAP_CAT_WS}")

    get_token()
    threading.Thread(target=_start_http_server, daemon=True).start()

    ws = WebSocketApp(
        NAP_CAT_WS,
        on_message=on_message,
        on_error=on_error,
        on_close=on_close,
        on_open=on_open
    )
    _bridge_ws = ws
    ws.run_forever()

if __name__ == "__main__":
    main()
