"""
Episode 深度提取器（第2层）— LLM 驱动的对话片段理解

输入：一个完整的 episode（对话消息列表，含用户+助手）
输出：传记层事实 + 5类记忆分类 + 带来源引用的记忆卡片
"""

import json
import logging
from datetime import datetime
from utils.llm_client import safe_parse_llm_json, truncate_text_by_tokens

logger = logging.getLogger(__name__)

# 5类记忆输出
MEMORY_TYPES = {
    "fact": "📌 事实",
    "pattern": "🔮 习惯/模式",
    "decision": "💡 决定/洞察",
    "open_question": "⚠️ 待办/未解决",
    "conflict": "📋 问题/矛盾",
    "rel_moment": "💞 关系时刻 — 对话中对关系有意义的互动"
}


class EpisodeExtractor:
    """从对话 episode 中提取结构化记忆——区分"发生了什么"和"这说明了你是谁" """

    def __init__(self, llm_func):
        self.llm_func = llm_func

    def extract(self, episode_messages, episode_id=""):
        """
        对单个 episode 做深度提取。

        Returns:
            {
                "event_summary": "事件层总结（发生了什么）",
                "bio_facts": [传记层事实],
                "cards": [5类记忆卡片，每张带 type/summary/source/dimensions/emotion],
                "people": [涉及的人物],
                "thread_hints": [可能关联的叙事线索关键词]
            }
        """
        if not episode_messages or len(episode_messages) < 2:
            return None

        dialogue = self._format_dialogue(episode_messages)

        prompt = f"""你是敏锐的记忆策展人。阅读下面这段对话，从三个层次理解它。

【第1层：事件层】这段对话表面发生了什么？用户说了什么事、表达了什么情绪、提到了什么人？

【第2层：传记层】这段对话揭示了用户是一个什么样的人？有什么行为模式、思维习惯、价值观在起作用？

【第3层：关系层】这段对话里有没有对关系重要的时刻？比如：
- 用户第一次坦白了某件事
- 用户表达了平时不会说的脆弱
- 你们的对话出现了转折（ta从防御变得敞开、从模糊变得具体）
- 用户说了一句让你觉得「ta信任你」的话
如果没有，这层可以空着。

然后，把对话中的内容分类输出为记忆卡片：

记忆类型（6类）：
- fact: 用户提到的具体事件/数据
- pattern: 用户的行为模式/思维倾向
- decision: 用户表达的决心、认识、转折
- open_question: 用户提出但未解决的问题
- conflict: 用户的困扰、矛盾
- rel_moment: 这段对话中对你们关系有意义的时刻。只有当对话确实有深度互动时才输出此类。引用对话中双方的原话。

每条卡片必须带 source_citation 和 persistence。

persistence 是记忆保质期：
- permanent: 永久事实（"我叫小明"、"养了只猫叫小花"、"老家在成都"）— 永不过时
- stable: 稳定状态（"在学Python"、"在XX公司"、"最近压力大"）— 短期内不变
- transient: 一次性事件（"昨天跑了5公里"、"午饭吃了麻辣烫"）— 过了就过了

返回 JSON：
{{
  "event_summary": "事件层1-2句话总结",
  "bio_facts": ["传记层事实"],
  "rel_moments": ["关系时刻描述——如果有的话。描述这个互动为什么值得记住"],
  "cards": [
    {{
      "type": "fact|pattern|decision|open_question|conflict|rel_moment",
      "summary": "卡片内容",
      "emotion": "喜悦|平静|疲惫|感伤|生气|中性|焦虑",
      "dimension_tags": ["维度1","维度2"],
      "source_citation": "引用",
      "people": ["人名"],
      "importance": 1-5,
      "persistence": "permanent|stable|transient"
    }}
  ],
  "thread_hints": ["关键词"]
}}

对话：
{dialogue}

直接返回 JSON。"""

        messages = [
            {"role": "system", "content": "你是专业的记忆策展人。从对话中提取结构化记忆。只返回 JSON。"},
            {"role": "user", "content": prompt}
        ]

        try:
            resp = self.llm_func(messages, temperature=0.4)
            result = safe_parse_llm_json(resp)
            if not result:
                return self._fallback_extract(episode_messages)
            return result
        except Exception as e:
            logger.warning(f"Episode extractor failed: {e}")
            return self._fallback_extract(episode_messages)

    def _format_dialogue(self, messages):
        """格式化对话为文本"""
        lines = []
        for i, m in enumerate(messages):
            role = m.get("role", "unknown")
            content = (m.get("content", "") or "")[:300]
            if content.strip():
                prefix = "用户" if role == "user" else "助手"
                lines.append(f"[{i+1}] {prefix}：{content}")
        text = "\n".join(lines)
        return truncate_text_by_tokens(text, 5000)

    def _fallback_extract(self, episode_messages):
        """LLM 失败时的规则兜底"""
        user_msgs = [m for m in episode_messages if m.get("role") == "user"]
        if not user_msgs:
            return None

        user_texts = [(m.get("content", "") or "")[:100] for m in user_msgs]

        import re
        people = []
        for t in user_texts:
            found = re.findall(r'(?:和|跟|给|对|帮|找|联系|约)([一-鿿]{2,3})', t)
            people.extend(found)
            found2 = re.findall(r'([一-鿿]{2,3})(?:说|告诉|打电话|发消息|联系|约)', t)
            people.extend(found2)

        return {
            "event_summary": "；".join(user_texts[:3]),
            "bio_facts": [],
            "rel_moments": [],
            "cards": [
                {
                    "type": "fact",
                    "summary": t[:80],
                    "emotion": "中性",
                    "dimension_tags": [],
                    "source_citation": t[:60],
                    "people": list(set(people))[:5],
                    "importance": 1,
                    "persistence": "transient"
                }
                for t in user_texts[:3] if len(t) > 10
            ],
            "thread_hints": [],
        }
