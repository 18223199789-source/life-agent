from utils.llm_client import safe_parse_llm_json
import json
import re

class UnderstandingEngine:
    @staticmethod
    def analyze(user_input, related_events_context="", llm_func=None):
        prompt = f"""你是我的私人记忆管家。从用户的生活碎片中提取结构化信息。
1. 第一人称整理成温暖事件描述。
2. **实体提取（极其重要）**：每个实体需要：
   - type：人物/地点/组织/物品/其他
   - name：名称
   - relation：用一句话描述这个实体与用户的关系或背景。例如：“豆豆是用户在乌鲁木齐真美足浴店遇到的洗脚女生”。如果信息不足，写“暂时未知”。
3. 情感、标签、疑问同前。

返回 JSON 格式：
{{
  "draft": "...",
  "entities": [
    {{"type": "人物", "name": "豆豆", "relation": "在乌鲁木齐足浴店洗脚的当地女生"}},
    {{"type": "地点", "name": "国贸", "relation": "用户和朋友晓敏吃川菜的地方"}}
  ],
  "emotion": "正面",
  "emotion_reason": "...",
  "tags": ["..."],
  "questions": ["..."],
  "summary": "..."
}}

历史相关记忆：{related_events_context if related_events_context else "无"}
用户输入：{user_input}"""
        messages = [
            {"role": "system", "content": "你是细致的记忆分析器，必须返回 JSON，确保每个实体都有 relation 字段。"},
            {"role": "user", "content": prompt}
        ]
        if llm_func is None:
            # 后备（不应该发生）
            from utils.llm_client import get_llm_response_global
            resp = get_llm_response_global(messages)
        else:
            resp = llm_func(messages, temperature=0.5)
        try:
            json_match = re.search(r'```(?:json)?\s*(\{.*?\})\s*```', resp, re.DOTALL)
            data = json.loads(json_match.group(1)) if json_match else json.loads(resp)
            if 'entities' not in data or not isinstance(data['entities'], list):
                data['entities'] = []
            for ent in data['entities']:
                if 'relation' not in ent:
                    ent['relation'] = '未知'
            return data
        except Exception as e:
            return {
                "draft": user_input,
                "entities": [],
                "emotion": "neutral",
                "emotion_reason": "",
                "tags": [],
                "questions": ["请确认以上整理是否符合你的回忆？"],
                "summary": user_input[:50]
            }