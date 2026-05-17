"""
Life Agent 常量枚举 — 所有 source_dim、persistence、card_type 字符串定义一次。
避免散落各处的硬编码字符串导致的拼写 bug。
"""

# ==================== source_dim — 记忆来源维度 ====================
class Src:
    # L2: Episode 提取产物
    EPISODE_SUMMARY = "episode_summary"
    EPISODE_FACT = "episode_fact"
    EPISODE_PATTERN = "episode_pattern"
    EPISODE_DECISION = "episode_decision"
    EPISODE_CONFLICT = "episode_conflict"
    EPISODE_OPEN_QUESTION = "episode_open_question"
    REL_MOMENT = "rel_moment"
    BIO_FACT = "bio_fact"

    # L1: 对话级（MemoryExtractor 旧产物，保留兼容）
    DIALOGUE_SUMMARY = "dialogue_summary"
    DIALOGUE_FACT = "dialogue_fact"

    # L3/L4/L5: 固化物
    CONSOLIDATED_DAILY = "consolidated_daily"
    CONSOLIDATED_WEEKLY = "consolidated_weekly"
    PERSONA_PROFILE = "persona_profile"

    # 后台任务
    DREAM_LOOP = "dream_loop"
    THREAD_LINK = "thread_link"

    # 全局默认
    GLOBAL = "global"

    # 所有 episode 系列
    @classmethod
    def episode_set(cls):
        return {cls.EPISODE_SUMMARY, cls.EPISODE_FACT, cls.EPISODE_PATTERN,
                cls.EPISODE_DECISION, cls.EPISODE_CONFLICT, cls.EPISODE_OPEN_QUESTION}

    # 所有对话系列（旧）
    @classmethod
    def dialogue_set(cls):
        return {cls.DIALOGUE_SUMMARY, cls.DIALOGUE_FACT}

    # L2 系列（episode + dialogue）
    @classmethod
    def l2_set(cls):
        return cls.episode_set() | cls.dialogue_set()

    # L3/L4 高层抽象
    @classmethod
    def consolidated_set(cls):
        return {cls.CONSOLIDATED_DAILY, cls.CONSOLIDATED_WEEKLY}

    # 噪音类型（可被 cleanup 清理）
    @classmethod
    def noise_set(cls):
        return {cls.THREAD_LINK, cls.DREAM_LOOP, cls.BIO_FACT}


# ==================== Persistence — 记忆持久度 ====================
class Persist:
    PERMANENT = "permanent"
    STABLE = "stable"
    TRANSIENT = "transient"


# ==================== Card Type — 记忆卡片类型 ====================
class CardType:
    FACT = "fact"
    PATTERN = "pattern"
    DECISION = "decision"
    OPEN_QUESTION = "open_question"
    CONFLICT = "conflict"
    REL_MOMENT = "rel_moment"

    @classmethod
    def all_types(cls):
        return [cls.FACT, cls.PATTERN, cls.DECISION, cls.OPEN_QUESTION, cls.CONFLICT]

    @classmethod
    def episode_prefix(cls, t):
        """card_type → source_dim prefix"""
        return f"episode_{t}"
