"""EpisodeBuffer — 实时话题边界检测 + 消息分组"""


class EpisodeBuffer:
    """对话片段缓冲区：实时检测话题边界，积累完整 episode 后触发提取

    第1层：话题边界检测
    - 明确切换信号词（规则快筛）→ LLM 轻量验证（是否回溯引用）
    - 语义距离：当前消息和 episode 最近 3 条的 embedding 余弦相似度
    - 关键词重叠率 + 模糊区间 LLM 判断
    """

    def __init__(self, vector_store=None, llm_func=None, user_id=""):
        self.episodes = []           # 已关闭的 episode
        self.current = []            # 当前 episode 的消息缓冲区
        self._current_msg_ids = []   # 当前 episode 的消息 DB ID 列表
        self._on_close = None        # episode 关闭时的回调
        self._vector = vector_store
        self._llm = llm_func         # LLM 轻量判断函数
        self._user_id = str(user_id)
        self._last_msg_time = None
        self._silence_seconds = 300  # 5分钟静默视为 episode 结束
        self._episode_counter = 0

    def _new_episode_id(self):
        """生成唯一 episode ID"""
        import time
        self._episode_counter += 1
        ts = time.strftime("%Y%m%d%H%M%S")
        return f"ep_{ts}_{self._user_id}_{self._episode_counter}"

    def feed(self, message, role="user", msg_db_id=None):
        """喂入一条消息。返回：(是否开启新episode, 当前episode_id)"""
        import time
        now = time.time()

        # 静默检测（5分钟没说话 → 关掉当前 episode）
        if self._last_msg_time and (now - self._last_msg_time) > self._silence_seconds:
            if len(self.current) >= 3:
                self._close_episode("silence")
            self.current = []
            self._current_msg_ids = []

        self._last_msg_time = now

        if not self.current:
            # 第一条消息，开始新 episode
            self._ep_id = self._new_episode_id()
            self.current.append({"role": role, "content": message, "time": now, "db_id": msg_db_id})
            if msg_db_id:
                self._current_msg_ids.append(msg_db_id)
            return True, self._ep_id

        # 话题边界检测
        is_boundary = self._detect_boundary(message)

        if is_boundary and len(self.current) >= 2:
            self._close_episode("topic_shift")
            self.current = []
            self._current_msg_ids = []
            self._ep_id = self._new_episode_id()
            self.current.append({"role": role, "content": message, "time": now, "db_id": msg_db_id})
            if msg_db_id:
                self._current_msg_ids.append(msg_db_id)
            return True, self._ep_id
        else:
            self.current.append({"role": role, "content": message, "time": now, "db_id": msg_db_id})
            if msg_db_id:
                self._current_msg_ids.append(msg_db_id)
            return False, getattr(self, '_ep_id', '')

    def _detect_boundary(self, new_message):
        """规则 + LLM 轻量语义判断话题是否切换

        关键改进：'对了'/'说起来'/'想起来了' 等信号词不再直接判定为切换，
        而是经过 LLM 轻量判断——用户可能是在回溯引用之前的对话。
        """
        # 1. 信号词检测 → 进入 LLM 验证（不再直接切）
        backtrack_signals = ["对了", "说起来", "回到", "想起来了", "突然想到",
                             "刚才说到", "你上次说", "你之前说", "你之前提到",
                             "你还记得", "那个", "上次聊到"]
        hard_shift_signals = ["不说这个了", "换个话题", "换个事", "聊聊别的",
                              "算了不说这个", "说个别的", "不说这个"]
        msg_lower = new_message.lower()

        # 硬切换信号 → 直接切
        if any(s in msg_lower for s in hard_shift_signals):
            return True

        # 回溯引用信号 → LLM 轻量判断
        if any(s in msg_lower for s in backtrack_signals) and self._llm:
            is_new_topic = self._llm_check_backtrack(new_message)
            if is_new_topic is not None:
                return is_new_topic
            # LLM 失败 → 默认不切（保守：宁可不切也不错切）

        # 2. 关键词突变检测
        current_texts = [m["content"] for m in self.current[-3:]]
        current_kw = self._extract_keywords(" ".join(current_texts))
        new_kw = self._extract_keywords(new_message)

        if not new_kw:
            return False

        overlap = len(current_kw & new_kw) / len(new_kw)

        # 3. embedding 精确判断（overlap < 0.3）
        if overlap < 0.3 and self._vector:
            try:
                current_joined = " ".join(current_texts)[:500]
                sim = self._vector.similarity(current_joined, new_message)
                if sim is not None and sim < 0.35:
                    return True
            except Exception:
                pass

        # 4. 模糊区间 (0.2 <= overlap <= 0.4) → LLM 轻量判断
        if 0.2 <= overlap <= 0.4 and len(new_message) > 15 and self._llm:
            is_boundary = self._llm_check_boundary(current_texts, new_message)
            if is_boundary is not None:
                return is_boundary

        # 5. 纯关键词判断兜底
        if overlap == 0 and len(new_message) > 15:
            return True

        return False

    def _llm_check_backtrack(self, new_message):
        """LLM 轻量判断：信号词是回溯引用还是真的切话题"""
        if not self._llm:
            return None
        try:
            recent = " ".join([m["content"][:60] for m in self.current[-3:]])
            prompt = f"""用户刚说：「{new_message[:150]}」

当前话题（最近对话）：「{recent[:300]}」

用户是在回溯引用当前/之前的对话话题，还是在开启一个全新的话题？
只回答一个字：「旧」（在聊同一个/相关的事）或「新」（完全切到新话题）。"""
            resp = self._llm([{"role": "user", "content": prompt}], temperature=0.0)
            if resp:
                return "新" in resp[:4]
        except Exception:
            pass
        return None

    def _llm_check_boundary(self, current_texts, new_message):
        """LLM 轻量判断：模糊关键词区间是否真的切换了话题"""
        if not self._llm:
            return None
        try:
            recent = " ".join([t[:80] for t in current_texts])
            prompt = f"""对话A：「{recent[:300]}」
对话B：「{new_message[:200]}」

B 是在继续 A 的话题吗？只答「是」或「否」。"""
            resp = self._llm([{"role": "user", "content": prompt}], temperature=0.0)
            if resp:
                return "否" in resp[:4]
        except Exception:
            pass
        return None

    def _extract_keywords(self, text):
        """提取 2-4 字中文关键词"""
        import re
        words = set(re.findall(r'[一-鿿]{2,4}', text))
        stop = {"就是","这个","那个","什么","怎么","为什么","我觉得","然后","所以",
                "但是","因为","可以","应该","可能","没有","不是","还是","已经","如果",
                "虽然","不过","时候","东西","事情","问题","今天","昨天","明天","一下",
                "一个","有点","真的","感觉","知道","觉得","现在","最近","之前","上次"}
        return words - stop

    def _close_episode(self, reason="manual"):
        """关闭当前 episode 并触发回调"""
        if len(self.current) < 2:
            return
        episode = {
            "episode_id": getattr(self, '_ep_id', ''),
            "messages": list(self.current),
            "msg_db_ids": list(self._current_msg_ids),
            "closed_at": self.current[-1].get("time", 0),
            "reason": reason
        }
        self.episodes.append(episode)
        if self._on_close:
            try:
                self._on_close(episode)
            except Exception:
                pass

    def on_close(self, callback):
        """设置 episode 关闭时的回调"""
        self._on_close = callback

    def close_current(self):
        """手动关闭当前 episode"""
        self._close_episode("manual")
        self.current = []
        self._current_msg_ids = []

    def need_extraction(self):
        """检查是否需要强制提取（缓冲区满了）"""
        return len(self.current) >= 5

    def get_current_messages(self):
        return [{"role": m["role"], "content": m["content"]} for m in self.current]
