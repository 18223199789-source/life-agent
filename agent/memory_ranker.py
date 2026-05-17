"""
记忆排序引擎 — 对检索到的记忆进行二次排序，选出最值得在对话中提及的。
"""
import re
from datetime import datetime
import logging

logger = logging.getLogger(__name__)


class MemoryRanker:
    """对检索到的记忆做相关性和可提及性评分"""

    def __init__(self):
        # 关键词权重：用户消息中出现这些词时，对应维度的记忆加权
        self.dimension_keywords = {
            "知识": ["学", "知道", "了解", "技术", "代码", "编程", "课程", "书", "读", "写", "项目",
                    "python", "rust", "js", "go", "react", "vue", "AI", "机器学习", "算法",
                    "设计模式", "框架", "库", "工具", "文档", "教程"],
            "财富": ["钱", "花", "买", "收入", "支出", "资产", "投资", "理财", "股票", "基金",
                    "工资", "消费", "存", "省", "贵", "便宜", "预算", "贷款", "信用卡"],
            "健康": ["跑", "运动", "健身", "睡", "吃", "体检", "身体", "累", "胖", "瘦",
                    "体重", "压力", "情绪", "焦虑", "开心", "难过", "病", "疼", "药", "医院"],
            "关系": ["朋友", "家人", "同事", "老板", "父母", "孩子", "伴侣", "同学", "聚会",
                    "联系", "聊天", "约", "见面", "生日", "结婚"],
            "使命": ["目标", "计划", "项目", "工作", "职业", "任务", "完成", "进展", "deadline",
                    "升职", "跳槽", "创业", "副业"],
            "创造": ["想法", "灵感", "创意", "写", "设计", "画", "做", "尝试", "新", "点子"]
        }

    def rank(self, query: str, memories: list, conversation_context: dict = None) -> list:
        """
        对记忆列表评分排序，返回 top-3 + 提及建议。

        Args:
            query: 用户当前消息
            memories: [{"text": ..., "timestamp": ..., "dimension_tags": ..., "distance": ...}, ...]
            conversation_context: {"intent": ..., "emotion": ..., "recent_topics": [...]}

        Returns:
            [{"text": ..., "timestamp": ..., "score": ..., "mention_hint": ...}, ...]
        """
        if not memories:
            return []

        scored = []
        for mem in memories:
            score = self._score_memory(query, mem, conversation_context)
            hint = self._generate_mention_hint(mem, score)
            scored.append({
                "text": mem.get("text", mem.get("draft", "")),
                "timestamp": mem.get("timestamp", ""),
                "dimension_tags": mem.get("dimension_tags", []),
                "distance": mem.get("distance", 1.0),
                "score": score,
                "mention_hint": hint
            })

        scored.sort(key=lambda m: m["score"], reverse=True)

        # 只返回真正值得提及的（分数 > 0.3）
        filtered = [m for m in scored if m["score"] > 0.3]
        return filtered[:3]

    def _score_memory(self, query: str, memory: dict, context: dict = None) -> float:
        """综合评分：时间新鲜度 + 语义相关度 + 维度匹配度"""
        score = 0.0

        text = memory.get("text", memory.get("draft", ""))
        if not text or len(text) < 5:
            return 0.0

        # 1. 向量距离贡献 (40%) — ChromaDB cosine distance，越小越相关
        distance = memory.get("distance", 1.0)
        # 将 distance 映射到 [0, 1] 分数 (1.0 = 最相关, 0.0 = 最不相关)
        if distance <= 0.3:
            score += 0.40
        elif distance <= 0.5:
            score += 0.30
        elif distance <= 0.7:
            score += 0.20
        elif distance <= 0.9:
            score += 0.10
        else:
            score += 0.0

        # 2. 时间新鲜度 (30%)
        timestamp = memory.get("timestamp", "")
        if timestamp:
            try:
                dt = datetime.fromisoformat(timestamp)
                days_ago = (datetime.now() - dt).days
                if days_ago <= 1:
                    score += 0.30
                elif days_ago <= 3:
                    score += 0.25
                elif days_ago <= 7:
                    score += 0.20
                elif days_ago <= 14:
                    score += 0.15
                elif days_ago <= 30:
                    score += 0.10
                else:
                    score += 0.05
            except:
                score += 0.05  # 无时间戳给最低分
        else:
            score += 0.05

        # 3. 维度匹配度 (20%)
        dim_tags = memory.get("dimension_tags", [])
        if isinstance(dim_tags, str):
            try:
                import json
                dim_tags = json.loads(dim_tags)
            except:
                dim_tags = [dim_tags]

        matched_dims = 0
        for dim, keywords in self.dimension_keywords.items():
            if any(kw in query for kw in keywords):
                if dim in dim_tags:
                    matched_dims += 1

        if matched_dims > 0:
            score += min(0.20, matched_dims * 0.10)

        # 4. 上下文匹配 (10%) — 与最近对话主题的关联
        if context and context.get("recent_topics"):
            for topic in context["recent_topics"]:
                if topic and len(topic) > 1 and topic in text:
                    score += 0.05
                    break

        return min(score, 1.0)

    def _generate_mention_hint(self, memory: dict, score: float) -> str:
        """根据记忆内容和分数生成"如何自然提及"的建议"""
        if score < 0.4:
            return "仅作背景参考，不主动提及"

        text = memory.get("text", memory.get("draft", ""))
        timestamp = memory.get("timestamp", "")
        dim_tags = memory.get("dimension_tags", [])

        # 解析时间
        time_label = ""
        if timestamp:
            try:
                dt = datetime.fromisoformat(timestamp)
                days = (datetime.now() - dt).days
                if days == 0:
                    time_label = "今天"
                elif days == 1:
                    time_label = "昨天"
                elif days == 2:
                    time_label = "前天"
                elif days <= 7:
                    time_label = f"{days}天前"
                elif days <= 30:
                    time_label = "最近"
                else:
                    time_label = "之前"
            except:
                pass

        if score >= 0.7:
            return f"高度相关（{time_label}），可在回复中自然地顺带提及：「说起来，{text[:50]}...」"
        elif score >= 0.5:
            return f"中度相关（{time_label}），如果话题契合可以轻描淡写地提一句"
        else:
            return f"弱相关（{time_label}），不主动提，除非用户明确问到"
