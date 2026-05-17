"""
主动触达引擎 — 让小悟有自己的"想你了"时刻

参考 HumanPersonaBase 的 TimingController + Euphoria 的 Mood-Driven 切换
不是定时任务，是心情驱动的主动联系
"""

import json
import random
import logging
from datetime import datetime, timedelta

logger = logging.getLogger(__name__)

# 中国节日（农历用简化日期，以公历近似替代）
HOLIDAYS = {
    "01-01": "元旦",
    "02-14": "情人节",
    "05-01": "劳动节",
    "06-01": "儿童节",
    "10-01": "国庆节",
    "12-25": "圣诞节",
    "12-31": "跨年夜",
}

# 季节描述
SEASON_MONTHS = {
    3: "春天来了", 4: "春天", 5: "初夏",
    6: "夏天", 7: "盛夏", 8: "夏末",
    9: "初秋", 10: "秋天", 11: "深秋",
    12: "冬天", 1: "寒冬", 2: "早春",
}


class OutreachDecider:
    """心情驱动的主动联系决策器"""

    def __init__(self, db, llm_func):
        self.db = db
        self._llm = llm_func
        self._sent_milestones = self._load_sent()

    def _load_sent(self):
        """加载已发送的里程碑记录（防止重复）"""
        try:
            row = self.db.conn.execute(
                "SELECT value FROM kv_store WHERE key='outreach_sent'"
            ).fetchone()
            if row and row["value"]:
                return json.loads(row["value"])
        except:
            pass
        return {"milestones": [], "dates": []}

    def _save_sent(self):
        try:
            self.db.conn.execute(
                "INSERT OR REPLACE INTO kv_store (key, value) VALUES ('outreach_sent', ?)",
                (json.dumps(self._sent_milestones, ensure_ascii=False),)
            )
            self.db.conn.commit()
        except:
            pass

    def should_reach_out(self, affinity, mood, personality_traits, last_chat_time):
        """
        判断是否应该主动联系。返回 (should: bool, reason: str, intensity: str)

        intensity: "gentle" (轻触) / "warm" (温暖) / "eager" (热切)
        """
        now = datetime.now()

        # 1. 凌晨不打扰
        hour = now.hour
        if 1 <= hour <= 7:
            return False, "凌晨休息", ""

        # 2. 距离上次聊天的时间
        days_since = 99
        if last_chat_time:
            try:
                if isinstance(last_chat_time, str):
                    last_chat_time = datetime.fromisoformat(last_chat_time)
                days_since = max(0, (now - last_chat_time).days)
            except:
                pass

        # 3. 想念度 = 亲和度 × 时间衰减
        missing = min(100, affinity * min(days_since / 5, 1.0) * 0.6)

        # 4. 人格的主动度影响
        proactiveness = personality_traits.get("proactiveness", 5) / 10.0
        curiosity = personality_traits.get("curiosity", 5) / 10.0

        # 5. 心情影响：valence 低时更倾向沉默
        valence = mood.get("valence", 0.5)

        # 6. 概率决策（高斯噪声，不是硬阈值——像人一样不是每次都主动）
        threshold = 60 - proactiveness * 10 - curiosity * 5
        roll = random.gauss(missing, 12)

        if roll < threshold:
            return False, "", ""

        # 决定强度
        if missing > 80:
            intensity = "eager"
        elif missing > 60:
            intensity = "warm"
        else:
            intensity = "gentle"

        # 理由
        if days_since >= 7:
            reason = f"已经{days_since}天没见了"
        elif missing > 75:
            reason = "忽然想起来了"
        elif affinity > 70 and valence < 0.4:
            reason = "感觉ta最近情绪不太好"
        else:
            reason = "想问问近况"

        return True, reason, intensity

    def detect_milestones(self):
        """扫描记忆，检测值得主动提起的里程碑事件"""
        milestones = []
        now = datetime.now()

        # 按维度检测
        detections = [
            self._check_streak("运动", "跑步|运动|健身|游泳|骑行", "坚持运动"),
            self._check_streak("学习", "学|理解|搞懂|掌握|看完|读完", "持续学习"),
            self._check_pattern_change(),
            self._check_first_time(),
        ]

        for m in detections:
            if m and m["id"] not in self._sent_milestones["milestones"]:
                milestones.append(m)

        # 节日检测
        today_str = now.strftime("%m-%d")
        if today_str in HOLIDAYS:
            hid = f"holiday_{today_str}_{now.year}"
            if hid not in self._sent_milestones["dates"]:
                milestones.append({
                    "id": hid,
                    "type": "holiday",
                    "name": HOLIDAYS[today_str],
                    "date": now.strftime("%Y-%m-%d"),
                    "season": SEASON_MONTHS.get(now.month, ""),
                })

        # 生日检测（从 kv_store 读用户生日）
        try:
            row = self.db.conn.execute(
                "SELECT value FROM kv_store WHERE key='user_birthday'"
            ).fetchone()
            if row and row["value"]:
                bday = row["value"]  # format: MM-DD
                if bday == today_str:
                    hid = f"birthday_{now.year}"
                    if hid not in self._sent_milestones["dates"]:
                        milestones.append({
                            "id": hid,
                            "type": "birthday",
                            "name": "你的生日",
                            "date": now.strftime("%Y-%m-%d"),
                        })
        except:
            pass

        return milestones

    def _check_streak(self, dim_name, keyword_pattern, label):
        """检测某维度的持续记录（连续出现超过 N 天/周）"""
        import re
        try:
            rows = self.db.conn.execute(
                "SELECT draft, timestamp FROM events WHERE draft != '' "
                "AND (dimension_tags LIKE ? OR draft LIKE ? OR draft LIKE ?) "
                "ORDER BY timestamp DESC LIMIT 30",
                (f'%{dim_name}%', f'%{keyword_pattern}%', f'%{label}%')
            ).fetchall()

            if len(rows) >= 4:
                # 检查是否形成趋势
                drafts = [r["draft"] or "" for r in rows[:10]]
                positive = sum(1 for d in drafts if any(
                    kw in d for kw in ["好多了", "进步", "坚持", "稳定", "开心", "更好"]
                ))
                if positive >= 2:
                    return {
                        "id": f"streak_{dim_name}_{len(rows)}",
                        "type": "streak",
                        "dim": dim_name,
                        "name": f"{label}形成了习惯",
                        "count": len(rows),
                        "trend": "positive",
                    }
        except:
            pass
        return None

    def _check_pattern_change(self):
        """检测行为模式的明显变化"""
        try:
            # 查最近两次 L4 周报，看是否有情绪或话题的重大变化
            rows = self.db.conn.execute(
                "SELECT draft, timestamp FROM events "
                "WHERE source_dim='consolidated_weekly' AND draft != '' "
                "ORDER BY timestamp DESC LIMIT 2"
            ).fetchall()

            if len(rows) >= 2:
                old = rows[1]["draft"] or ""
                new = rows[0]["draft"] or ""
                # 简单启发式：情绪词翻转
                for pair in [("焦虑", "平静"), ("疲惫", "有精神"), ("低落", "开心")]:
                    if pair[0] in old and pair[1] in new:
                        return {
                            "id": f"pattern_change_{rows[0]['timestamp'][:10]}",
                            "type": "pattern_change",
                            "name": f"这周比上周{pair[1]}了很多",
                            "from": pair[0], "to": pair[1],
                        }
        except:
            pass
        return None

    def _check_first_time(self):
        """检测'第一次'事件"""
        try:
            rows = self.db.conn.execute(
                "SELECT draft, timestamp FROM events WHERE draft LIKE '%第一次%' "
                "OR draft LIKE '%第一次%' OR draft LIKE '%头一回%' "
                "ORDER BY timestamp DESC LIMIT 5"
            ).fetchall()

            for r in rows:
                draft = r["draft"] or ""
                ts = r["timestamp"] or ""
                hid = f"first_{hash(draft[:30])}"
                if hid not in self._sent_milestones["milestones"]:
                    return {
                        "id": hid,
                        "type": "first_time",
                        "name": draft[:80],
                        "date": ts[:10],
                    }
        except:
            pass
        return None

    def generate_message(self, reason, intensity, milestones, profile):
        """生成主动联系的消息"""

        avatar_name = profile.get("avatar_name", "") or ""

        # 节日消息
        for m in milestones:
            if m["type"] == "holiday":
                return self._holiday_message(m, avatar_name, intensity)
            if m["type"] == "birthday":
                return self._birthday_message(avatar_name)

        # 里程碑消息
        for m in milestones:
            if m["type"] == "streak":
                return self._streak_message(m, avatar_name)
            if m["type"] == "pattern_change":
                return self._pattern_change_message(m, avatar_name)

        # 默认：心情驱动的联系
        context = self._get_recent_context()
        system_role = profile.get("system_role", "一个独立开发者")

        prompt = f"""你是小悟，{system_role}的AI伙伴。

现在的场景：{"ta已经好几天没出现了" if "天没见" in reason else "你想起了ta"}。你想发一条消息给ta。

消息要求：
- 不是"我想你了"或"最近怎么样"（太模板）
- 如果你记得ta最近在做什么，自然地提起（不要刻意）
- 语气匹配联系强度：{intensity}（gentle=轻轻问一句，warm=关心，eager=有点想ta了）
- 最多三句话。不要用感叹号堆砌。
- 如果ta叫{avatar_name}，可以叫名字

最近ta的记忆：
{context}

写一条你觉得ta收到会心头一动的消息："""

        try:
            resp = self._llm([{"role": "user", "content": prompt}], temperature=0.8)
            if resp and len(resp.strip()) > 3:
                return resp.strip()
        except:
            pass

        # 兜底
        if "天没见" in reason:
            return f"这两天还好吗？"
        return "忽然想起你。在做什么呢？"

    def _holiday_message(self, milestone, avatar_name, intensity):
        name = milestone["name"]
        season = milestone.get("season", "")
        return f"{name}快乐{'' if not avatar_name else '，' + avatar_name}。{season}，今天怎么过的？"

    def _birthday_message(self, avatar_name):
        return f"生日快乐{'，' + avatar_name if avatar_name else ''}。新的一岁，有什么想做的吗？"

    def _streak_message(self, milestone, avatar_name):
        return f"你知道吗——你已经{milestone['name']}了。从开始到现在，真的在变好。"

    def _pattern_change_message(self, milestone, avatar_name):
        return f"我注意到你最近比之前{milestone['to']}了。是好事。"

    def _get_recent_context(self):
        """获取最近的记忆上下文"""
        try:
            rows = self.db.conn.execute(
                "SELECT draft FROM events WHERE source_dim IN "
                "('consolidated_daily','consolidated_weekly','episode_summary') "
                "AND draft != '' ORDER BY timestamp DESC LIMIT 5"
            ).fetchall()
            return "\n".join(f"- {r['draft'][:150]}" for r in rows)
        except:
            return "（暂无记忆）"

    def mark_sent(self, milestone_ids):
        """标记已发送，防止重复"""
        for mid in milestone_ids:
            if mid.startswith("holiday_") or mid.startswith("birthday_"):
                if mid not in self._sent_milestones["dates"]:
                    self._sent_milestones["dates"].append(mid)
            else:
                if mid not in self._sent_milestones["milestones"]:
                    self._sent_milestones["milestones"].append(mid)
        # 只保留最近 50 条
        self._sent_milestones["milestones"] = self._sent_milestones["milestones"][-50:]
        self._sent_milestones["dates"] = self._sent_milestones["dates"][-50:]
        self._save_sent()

    def run(self, affinity, mood, personality_traits, last_chat_time, profile):
        """一次完整的决策+生成流程。返回消息或 None（不发送）"""
        milestones = self.detect_milestones()

        # 有节日或生日时，亲和度 > 20 就发
        has_special = any(m["type"] in ("holiday", "birthday") for m in milestones)
        if has_special and affinity > 20:
            msg = self.generate_message("special", "warm", milestones, profile)
            mids = [m["id"] for m in milestones]
            self.mark_sent(mids)
            return msg

        # 有里程碑时，亲和度 > 40 且 quiet_hours 为 False
        if milestones and affinity > 40:
            should, reason, intensity = self.should_reach_out(
                affinity, mood, personality_traits, last_chat_time
            )
            if should:
                msg = self.generate_message(reason, intensity, milestones, profile)
                mids = [m["id"] for m in milestones]
                self.mark_sent(mids)
                return msg

        # 普通心情驱动
        should, reason, intensity = self.should_reach_out(
            affinity, mood, personality_traits, last_chat_time
        )
        if should:
            msg = self.generate_message(reason, intensity, [], profile)
            return msg

        return None
