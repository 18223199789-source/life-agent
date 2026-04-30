import os
import re
import json
import logging
import tiktoken
from openai import OpenAI

logger = logging.getLogger(__name__)

# 提供商配置映射
PROVIDER_CONFIG = {
    "deepseek": {
        "base_url": "https://api.deepseek.com/v1",
        "model": "deepseek-chat",
    },
    "dashscope": {   # 通义千问
        "base_url": "https://dashscope.aliyuncs.com/compatible-mode/v1",
        "model": "qwen-turbo",
    },
    "moonshot": {    # Kimi
        "base_url": "https://api.moonshot.cn/v1",
        "model": "moonshot-v1-8k",
    },
    "openai": {
        "base_url": "https://api.openai.com/v1",
        "model": "gpt-3.5-turbo",
    },
    "custom": {
        "base_url": None,
        "model": None,
    }
}

def create_llm_client(provider: str, api_key: str, api_base: str = None):
    """根据用户配置创建 OpenAI 兼容客户端，返回 (client, model)"""
    config = PROVIDER_CONFIG.get(provider, PROVIDER_CONFIG["deepseek"])
    base_url = api_base if api_base else config["base_url"]
    model = config["model"]
    if provider == "custom":
        # 自定义需要提供完整的 base_url 和 model，这里 model 可默认，实际调用时需用户传
        model = "gpt-3.5-turbo"
    client = OpenAI(api_key=api_key, base_url=base_url, timeout=90.0)
    return client, model

def get_llm_response(messages, user_config: dict, temperature=0.5):
    """
    user_config: dict with keys: provider, api_key, api_base (optional)
    """
    if not user_config.get("api_key"):
        logger.error("No API key provided for LLM call")
        return json.dumps({"error": "Missing API key"})

    try:
        client, model = create_llm_client(
            user_config["provider"],
            user_config["api_key"],
            user_config.get("api_base")
        )
        # 尝试使用 JSON 模式
        try:
            response = client.chat.completions.create(
                model=model,
                messages=messages,
                temperature=temperature,
                response_format={"type": "json_object"}
            )
            return response.choices[0].message.content
        except Exception:
            # 降级为普通模式
            response = client.chat.completions.create(
                model=model,
                messages=messages,
                temperature=temperature
            )
            return response.choices[0].message.content
    except Exception as e:
        logger.error(f"LLM error for provider {user_config['provider']}: {e}")
        return json.dumps({"error": str(e)})

# 以下为兼容旧代码的全局函数（若其他模块仍使用环境变量）
def get_llm_response_global(messages, temperature=0.5):
    """使用环境变量中的 DEEPSEEK_API_KEY 调用（向后兼容）"""
    api_key = os.getenv("DEEPSEEK_API_KEY")
    config = {"provider": "deepseek", "api_key": api_key, "api_base": None}
    return get_llm_response(messages, config, temperature)

# token 计数工具（保持不变）
try:
    enc = tiktoken.get_encoding("cl100k_base")
except Exception:
    enc = tiktoken.get_encoding("gpt2")

def truncate_text_by_tokens(text: str, max_tokens: int) -> str:
    tokens = enc.encode(text)
    if len(tokens) <= max_tokens:
        return text
    return enc.decode(tokens[:max_tokens])

def safe_parse_llm_json(text: str) -> dict:
    text = text.strip()
    match = re.search(r'```(?:json)?\s*(\{.*?\})\s*```', text, re.DOTALL)
    if match:
        text = match.group(1)
    else:
        start = text.find('{')
        end = text.rfind('}')
        if start != -1 and end != -1:
            text = text[start:end+1]
    try:
        data = json.loads(text)
    except json.JSONDecodeError:
        fixed = re.sub(r',\s*}', '}', text)
        fixed = re.sub(r',\s*]', ']', fixed)
        try:
            data = json.loads(fixed)
        except Exception:
            return {}
    return data if isinstance(data, dict) else {}