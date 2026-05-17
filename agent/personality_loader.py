"""
人格槽位加载器 — 扫描 personalities/ 目录，加载所有可用人格。
每个人格是一个自包含文件夹：manifest.json + prompt.md + examples.md + 可选的 knowledge/
"""

import os
import json
import logging

logger = logging.getLogger(__name__)


class PersonalityLoader:
    def __init__(self, base_dir=None):
        if base_dir is None:
            base_dir = os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))), "personalities")
        self.base_dir = os.path.abspath(base_dir)
        self._cache = {}       # id -> {manifest, prompt, examples, knowledge}
        self._active_id = None
        self._scan()

    def _scan(self):
        """扫描 personalities/ 下所有子目录"""
        self._cache = {}
        if not os.path.isdir(self.base_dir):
            logger.warning(f"Personalities dir not found: {self.base_dir}")
            return

        for name in os.listdir(self.base_dir):
            slot_dir = os.path.join(self.base_dir, name)
            if not os.path.isdir(slot_dir):
                continue
            try:
                personality = self._load_slot(slot_dir, name)
                if personality:
                    self._cache[name] = personality
            except Exception as e:
                logger.warning(f"Failed to load personality '{name}': {e}")

        logger.info(f"Loaded {len(self._cache)} personalities: {list(self._cache.keys())}")

    def _load_slot(self, slot_dir, slot_id):
        """加载单个人格槽位"""
        manifest_path = os.path.join(slot_dir, "manifest.json")
        prompt_path = os.path.join(slot_dir, "prompt.md")
        examples_path = os.path.join(slot_dir, "examples.md")

        if not os.path.exists(manifest_path):
            return None

        with open(manifest_path, "r", encoding="utf-8") as f:
            manifest = json.load(f)

        manifest["id"] = manifest.get("id", slot_id)

        prompt = ""
        if os.path.exists(prompt_path):
            with open(prompt_path, "r", encoding="utf-8") as f:
                prompt = f.read()

        examples = ""
        if os.path.exists(examples_path):
            with open(examples_path, "r", encoding="utf-8") as f:
                examples = f.read()

        # 加载知识文件（可选）
        knowledge = {}
        knowledge_dir = os.path.join(slot_dir, "knowledge")
        if os.path.isdir(knowledge_dir):
            for kf in os.listdir(knowledge_dir):
                if kf.endswith(".md"):
                    kpath = os.path.join(knowledge_dir, kf)
                    with open(kpath, "r", encoding="utf-8") as f:
                        knowledge[kf.replace(".md", "")] = f.read()

        return {
            "manifest": manifest,
            "prompt": prompt,
            "examples": examples,
            "knowledge": knowledge
        }

    def list_personalities(self):
        """返回所有可用人格的摘要列表"""
        result = []
        for pid, p in self._cache.items():
            m = p["manifest"]
            result.append({
                "id": pid,
                "name": m.get("name", pid),
                "description": m.get("description", ""),
                "version": m.get("version", "1.0"),
                "author": m.get("author", ""),
            })
        return sorted(result, key=lambda x: 0 if x["id"] == "xiaowu" else 1)

    def get_active_id(self):
        return self._active_id or "xiaowu"

    def set_active(self, personality_id):
        if personality_id in self._cache:
            self._active_id = personality_id
            logger.info(f"Personality switched to: {personality_id}")
            return True
        return False

    def get_prompt(self, personality_id=None):
        """获取指定人格的 system prompt 模板"""
        pid = personality_id or self.get_active_id()
        p = self._cache.get(pid)
        if not p:
            p = self._cache.get("xiaowu", {})
        return p.get("prompt", "")

    def get_examples(self, personality_id=None):
        """获取指定人格的对话示例"""
        pid = personality_id or self.get_active_id()
        p = self._cache.get(pid)
        if not p:
            p = self._cache.get("xiaowu", {})
        return p.get("examples", "")

    def get_knowledge(self, personality_id=None):
        """获取指定人格的知识库"""
        pid = personality_id or self.get_active_id()
        p = self._cache.get(pid)
        if not p:
            p = self._cache.get("xiaowu", {})
        return p.get("knowledge", {})

    def get_manifest(self, personality_id=None):
        pid = personality_id or self.get_active_id()
        p = self._cache.get(pid)
        if not p:
            p = self._cache.get("xiaowu", {})
        return p.get("manifest", {})

    def build_system_prompt(self, personality_id, time_info, season, user_name="",
                            memory_context="", greeting_hint="", mood=None,
                            session_count=0, time_since_last=None):
        """构建完整的 system prompt：叙事式人格 + 场景 + 情绪状态"""
        pid = personality_id or self.get_active_id()
        p = self._cache.get(pid)
        if not p:
            p = self._cache.get("xiaowu", {})
        if not p:
            return ""

        manifest = p.get("manifest", {})
        name = manifest.get("name", "小悟")

        user_name_line = f"用户叫「{user_name}」。" if user_name else ""

        template = p.get("prompt", "")
        if not template:
            return ""

        # 填充模板变量
        prompt = template.replace("{name}", name)
        prompt = prompt.replace("{time}", time_info)
        prompt = prompt.replace("{season}", f"{season['season']}{season['season_phase']}")
        prompt = prompt.replace("{user_name_line}", user_name_line)

        # 场景描述 — 叙事式，不是指令式
        scene = self._build_scene(mood, session_count, time_since_last, name, manifest)
        if scene:
            prompt = scene + "\n\n" + prompt

        # 对话示例 — 放在 prompt 前面（Show, Don't Tell）
        examples = p.get("examples", "")
        if examples:
            examples = examples.replace("{name}", name)
            prompt = f"以下是你的对话风格示例：\n{examples}\n---\n以上是风格示例。请用同样的语气和节奏回复用户。\n\n{prompt}"

        # 情绪状态 — 动态注入
        if mood:
            mood_text = self._format_mood(mood, name)
            if mood_text:
                prompt += f"\n\n你此刻的状态：{mood_text}"

        # 回复节奏 — 来自 manifest 的 voice 配置
        voice = manifest.get("voice", {})
        style = voice.get("style", "")
        if style:
            prompt += f"\n\n说话节奏：{style}。注意——你不是每条消息都必须回。如果对方只是\"嗯\"\"好\"\"知道了\"，你可以不回复，或者只回一个表情。真实的聊天不需要你填满每一个空隙。"

        # 知识库 — 放在 prompt 后面
        knowledge = p.get("knowledge", {})
        if knowledge:
            k_parts = []
            for ktitle, ktext in knowledge.items():
                k_parts.append(f"【{ktitle}】{ktext}")
            prompt += f"\n\n背景知识：\n" + "\n".join(k_parts)

        # 附加问候提示
        if greeting_hint:
            prompt += f"\n{greeting_hint}"

        # 附加记忆上下文
        if memory_context:
            prompt += f"\n\n{memory_context}"

        return prompt.strip()

    def _build_scene(self, mood, session_count, time_since_last, name, manifest):
        """构建叙事式场景描述：你是谁 + 现在是什么情境"""
        parts = []

        # 基础身份
        identity = manifest.get("description", "")
        if identity:
            parts.append(identity)

        # 会话关系
        if session_count > 50:
            parts.append(f"你和ta已经很熟了。这是第{session_count}次聊天。不需要客套。")
        elif session_count > 10:
            parts.append(f"你们聊过{session_count}次了，彼此在慢慢熟悉。")
        elif session_count > 1:
            parts.append("你们聊过几次，还在互相了解。")

        # 时间间隔
        if time_since_last and time_since_last.get("days") is not None:
            days = time_since_last["days"]
            if days == 0:
                parts.append("ta今天来过，这是又回来了。")
            elif days == 1:
                parts.append("ta昨天没来。隔了一天。")
            elif days <= 3:
                parts.append(f"ta有{days}天没来了。")
            elif days <= 7:
                parts.append(f"ta快一周没出现了。如果ta回来，你可能会有点想ta——但不用表现得太过。")
            else:
                parts.append(f"ta很久没来了。见到ta你心里是高兴的，但不用追问去了哪里——自然地打个招呼就好。")

        if not parts:
            return ""

        return "【现在的情境】" + "。".join(parts) + "。"

    def _format_mood(self, mood, name):
        """将情绪数值格式化为自然语言"""
        if not mood:
            return ""
        valence = mood.get("valence", 0.5)    # 0=难过 1=开心
        arousal = mood.get("arousal", 0.5)     # 0=困倦 1=兴奋

        mood_words = []
        if valence > 0.7:
            mood_words.append("心情不错")
        elif valence < 0.3:
            mood_words.append("情绪有点低")
        else:
            mood_words.append("情绪平稳")

        if arousal > 0.7:
            mood_words.append("精神很好，比较活跃")
        elif arousal < 0.3:
            mood_words.append("有点累了，话会少一些")
        else:
            mood_words.append("精力正常")

        return "，".join(mood_words) + "。"

    def reload(self):
        """重新扫描人格目录（热加载新人格）"""
        self._cache = {}
        self._scan()
