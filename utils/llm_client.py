"""LLM Client — multi-provider adapter with JSON parsing utilities."""
import json
import re
import logging
import requests

logger = logging.getLogger(__name__)


# ==================== Provider Routing ====================

def get_llm_response(messages: list, config: dict, temperature: float = 0.5) -> str:
    """Route to the correct provider based on config['provider']."""
    provider = config.get("provider", "openai").lower()
    api_key = config.get("api_key", "")
    api_base = config.get("api_base", "")
    model = config.get("model", "gpt-3.5-turbo")

    if not api_key:
        raise Exception("请先在设置页配置 API Key")

    if provider in ("openai", "moonshot", "zhipu", "qwen", "kimi", "deepseek"):
        return _openai_compatible(messages, api_key, api_base or _default_base(provider),
                                  model or _default_model(provider), temperature, provider)
    else:
        return _openai_compatible(messages, api_key, api_base or "https://api.openai.com/v1",
                                  model or "gpt-3.5-turbo", temperature, provider)


def _default_base(provider: str) -> str:
    bases = {
        "deepseek": "https://api.deepseek.com",
        "moonshot": "https://api.moonshot.cn/v1",
        "zhipu": "https://open.bigmodel.cn/api/paas/v4",
        "qwen": "https://dashscope.aliyuncs.com/compatible-mode/v1",
        "kimi": "https://api.moonshot.cn/v1",
    }
    return bases.get(provider, "https://api.openai.com/v1")


def _default_model(provider: str) -> str:
    models = {
        "deepseek": "deepseek-v4-flash",
        "moonshot": "moonshot-v1-8k",
        "zhipu": "glm-4",
        "qwen": "qwen-plus",
        "kimi": "moonshot-v1-8k",
    }
    return models.get(provider, "gpt-3.5-turbo")


def _openai_compatible(messages: list, api_key: str, api_base: str,
                       model: str, temperature: float, provider: str = "") -> str:
    # Use default model for provider if model is generic/empty
    if not model or model in ("gpt-3.5-turbo", ""):
        model = _default_model(provider) if provider else "gpt-3.5-turbo"
    url = f"{api_base.rstrip('/')}/chat/completions"
    headers = {
        "Authorization": f"Bearer {api_key}",
        "Content-Type": "application/json",
    }
    body = {
        "model": model,
        "messages": messages,
        "temperature": temperature,
        "max_tokens": 4096,
    }
    try:
        resp = requests.post(url, headers=headers, json=body, timeout=120)
        if resp.status_code != 200:
            raise Exception(f"LLM API error ({resp.status_code}): {resp.text[:300]}")
        data = resp.json()
        return data["choices"][0]["message"]["content"]
    except requests.exceptions.Timeout:
        raise Exception("LLM 请求超时，请检查网络或稍后重试")
    except requests.exceptions.ConnectionError:
        raise Exception("无法连接到 LLM 服务，请检查 API 地址和网络")
    except Exception as e:
        if "LLM API error" in str(e) or "LLM 请求超时" in str(e) or "无法连接" in str(e):
            raise
        raise Exception(f"LLM 请求失败: {str(e)[:200]}")


# ==================== JSON Parsing ====================

def safe_parse_llm_json(text: str):
    """Parse JSON from LLM output. Handles markdown code blocks, nested arrays,
    and various formatting quirks from different LLM providers.

    Uses bracket counting to correctly extract nested JSON structures.
    """
    if not text or not text.strip():
        return {}
    text = text.strip()

    # Normalize smart/curly quotes
    text = text.replace('“', '"').replace('”', '"')
    text = text.replace('‘', "'").replace('’', "'")
    text = text.replace('＂', '"').replace('＇', "'")

    # 1. Extract from markdown code block if present
    m = re.search(r'```(?:json)?\s*\n?(.+?)\n?```', text, re.DOTALL)
    if m:
        text = m.group(1).strip()

    # 2. Extract outermost JSON structure using bracket counting
    first_arr = text.find('[')
    first_obj = text.find('{')

    if first_arr != -1 and (first_obj == -1 or first_arr < first_obj):
        # Array is outermost
        depth = 0
        end = first_arr
        for i in range(first_arr, len(text)):
            if text[i] == '[':
                depth += 1
            elif text[i] == ']':
                depth -= 1
                if depth == 0:
                    end = i
                    break
        text = text[first_arr:end + 1]
    elif first_obj != -1:
        # Object is outermost
        depth = 0
        end = first_obj
        for i in range(first_obj, len(text)):
            if text[i] == '{':
                depth += 1
            elif text[i] == '}':
                depth -= 1
                if depth == 0:
                    end = i
                    break
        text = text[first_obj:end + 1]

    # Remove trailing commas
    text = re.sub(r',\s*\]', ']', text)
    text = re.sub(r',\s*\}', '}', text)

    try:
        data = json.loads(text)
    except json.JSONDecodeError:
        try:
            data = json.loads(text.replace('\n', ' ').replace('\r', ''))
        except Exception:
            return {}

    # Unwrap single-object dict if it contains an array
    if isinstance(data, dict):
        for key in ('pages', 'results', 'items'):
            if key in data and isinstance(data[key], list):
                return data[key]
    return data if isinstance(data, (dict, list)) else {}


def truncate_text_by_tokens(text: str, max_chars: int = 5000) -> str:
    """Simple truncation by character count (rough token estimate)."""
    if len(text) <= max_chars:
        return text
    return text[:max_chars] + "\n\n...(truncated)..."
