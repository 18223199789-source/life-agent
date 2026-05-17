import json
import os
import logging
from datetime import datetime, timedelta
from utils.llm_client import get_llm_response

logger = logging.getLogger(__name__)

# ---------- 等级曲线 ----------
LEVEL_NAMES = ["萌芽", "幼苗", "新枝", "树木", "森林", "山川", "星辰", "宇宙"]

def xp_to_level(xp):
    if xp <= 0:
        return 1
    for i in range(1, 9):
        if xp < level_threshold(i + 1):
            return i
    return 8

def level_threshold(level):
    return int(50 * (1.6 ** (level - 1)) - 50)

def xp_for_next_level(current_xp):
    lv = xp_to_level(current_xp)
    if lv >= 8:
        return 0
    return level_threshold(lv + 1) - current_xp

# ---------- 经验值评估 ----------
REFLECTION_PROMPT = """你是一位温柔的人生映照者。请分析以下记忆，评估其中体现的成长价值。

记忆内容：
{text}

请返回 JSON：
{{
  "reflection_depth": 1-5的整数,
  "depth_reason": "简短解释",
  "main_dimension": "最匹配的维度名（如无匹配则填null）",
  "dim_xp": 5-20的整数,
  "secondary_dimension": "第二匹配的维度名（或无则null）",
  "dim2_xp": 0-10的整数（无第二维度则为0）
}}

评估标准：
一级：纯事实记录，无感受
二级：带有感受或情绪描述 → x1.2
三级：带有自我反思或模式识别 → x1.5
四级：带有行为改变意图或洞察 → x1.8
五级：深刻的自我重新理解 → x2.0"""

NARRATIVE_PROMPT = """你是一位温柔的人生映照者。根据用户的维度成长数据，生成一段2-3句的自然语言描述。

数据：
{data}

要求：像一个了解用户的老朋友在说话，突出近期最活跃的维度，温和提及安静的维度。用隐喻和自然语言。"""


class XPSystem:
    def __init__(self, event_db, llm_config=None, profile=None):
        self.db = event_db
        self.llm_config = llm_config or {}
        self.profile = profile or {}
        self._last_celebrated_streak = 0
        self._last_celebrated_milestones = set()
        self._load_celebration_state()

    def _load_celebration_state(self):
        try:
            row = self.db.conn.execute(
                "SELECT value FROM user_config WHERE key='celebration_state'"
            ).fetchone()
            if row:
                state = json.loads(row["value"])
                self._last_celebrated_streak = state.get("last_celebrated_streak", 0)
                self._last_celebrated_milestones = set(state.get("last_celebrated_milestones", []))
        except:
            pass

    def _save_celebration_state(self):
        try:
            val = json.dumps({
                "last_celebrated_streak": self._last_celebrated_streak,
                "last_celebrated_milestones": list(self._last_celebrated_milestones)
            }, ensure_ascii=False)
            self.db.conn.execute(
                "INSERT OR REPLACE INTO user_config (key, value) VALUES ('celebration_state', ?)",
                (val,)
            )
            self.db.conn.commit()
        except:
            pass

    def set_celebration_path(self, path):
        pass

    def evaluate_memory(self, event_id, text):
        if not self.llm_config.get("api_key"):
            return self._default_evaluation(event_id, text)

        dimensions = self.db.get_dimensions(status_filter="active")
        dim_names = [d["name"] for d in dimensions]
        dim_hint = "已有维度：" + ",".join(dim_names) if dim_names else "尚无维度"

        prompt = REFLECTION_PROMPT.format(text=text[:1500])
        prompt = prompt.replace("（如无匹配则填null）", dim_hint)

        try:
            raw = get_llm_response(
                [{"role": "user", "content": prompt}],
                self.llm_config, temperature=0.3
            )
            clean = raw.strip()
            if clean.startswith("```"):
                clean = clean.split("\n", 1)[1].rsplit("```", 1)[0]
            result = json.loads(clean)
        except Exception as e:
            logger.warning(f"XP eval failed: {e}")
            return self._default_evaluation(event_id, text)

        depth = max(1, min(5, int(result.get("reflection_depth", 1))))
        depth_map = {1: 1.0, 2: 1.2, 3: 1.5, 4: 1.8, 5: 2.0}
        mult = depth_map.get(depth, 1.0)

        dim_xp = {}
        main_dim = result.get("main_dimension")
        if main_dim and main_dim != "null":
            d = self._find_or_create_dimension(main_dim)
            xp_val = max(5, min(20, int(result.get("dim_xp", 10))))
            dim_xp[d["name"]] = xp_val
            self.db.update_dimension_xp(d["id"], xp_add=xp_val)

        sec_dim = result.get("secondary_dimension")
        sec_xp = int(result.get("dim2_xp", 0))
        if sec_dim and sec_dim != "null" and sec_xp > 0:
            d2 = self._find_or_create_dimension(sec_dim)
            dim_xp[d2["name"]] = sec_xp
            self.db.update_dimension_xp(d2["id"], xp_add=sec_xp)

        continuity_days = self._calc_continuity()
        continuity_bonus = 10 if (continuity_days > 0 and continuity_days % 7 == 0) else 0

        base_xp = 5
        total_xp = int((base_xp + sum(dim_xp.values()) + continuity_bonus) * mult)

        self.db.add_xp_log(
            event_id=event_id, base_xp=base_xp,
            dimension_xp=dim_xp,
            reflection_depth=depth,
            reflection_multiplier=mult,
            goal_bonus=1.0,
            continuity_days=continuity_days,
            continuity_bonus=continuity_bonus,
            total_xp=total_xp,
            evaluation_raw=json.dumps(result, ensure_ascii=False)
        )

        self._recalc_all_levels()
        return {"total_xp": total_xp, "depth": depth, "dimensions": dim_xp}

    def _default_evaluation(self, event_id, text):
        self.db.add_xp_log(
            event_id=event_id, base_xp=5, dimension_xp={},
            reflection_depth=1, reflection_multiplier=1.0,
            goal_bonus=1.0, continuity_days=0,
            continuity_bonus=0, total_xp=5,
            evaluation_raw=json.dumps({"note": "no LLM key, default"}, ensure_ascii=False)
        )
        return {"total_xp": 5, "depth": 1, "dimensions": {}}

    def _find_or_create_dimension(self, name):
        dims = self.db.get_dimensions()
        for d in dims:
            if d["name"] == name:
                return d
        dim_id = self.db.add_dimension(name=name)
        return self.db.get_dimension(dim_id)

    def create_dimension(self, name, definition="", color="#D4A373", weight=1.0):
        dim_id = self.db.add_dimension(name=name, definition=definition,
                                         color=color, weight=weight)
        return self.db.get_dimension(dim_id)

    def get_dimensions(self):
        return self.db.get_dimensions()

    def rename_dimension(self, dim_id, name, definition=None):
        self.db.rename_dimension(dim_id, name, definition)

    def set_dimension_status(self, dim_id, status):
        self.db.set_dimension_status(dim_id, status)

    def set_dimension_weight(self, dim_id, weight):
        self.db.set_dimension_weight(dim_id, weight)

    def _recalc_all_levels(self):
        for d in self.db.get_dimensions(status_filter="active"):
            new_lv = xp_to_level(d["xp"])
            if new_lv != d["level"]:
                self.db.update_dimension_xp(d["id"], level=new_lv)
                name = LEVEL_NAMES[new_lv - 1] if 1 <= new_lv <= 8 else "萌芽"
                self.db.add_milestone(d["id"], None, new_lv,
                    f"新阶段「{name}」")

    def get_awakening_level(self):
        active = self.db.get_dimensions(status_filter="active")
        if not active:
            return 1
        total_weight = sum(d["weight"] for d in active)
        if total_weight == 0:
            return 1
        weighted = sum(d["level"] * d["weight"] for d in active) / total_weight
        return max(1, min(8, round(weighted)))

    def _calc_continuity(self):
        logs = self.db.get_xp_summary(days=14)
        if not logs:
            return 1
        today = datetime.now().date()
        recorded_days = set()
        for log in logs:
            try:
                d = datetime.fromisoformat(log["created_at"]).date()
                recorded_days.add(d)
            except:
                pass
        streak = 0
        check = today
        while check in recorded_days:
            streak += 1
            check -= timedelta(days=1)
        return streak

    def get_dashboard_data(self):
        dims = self.db.get_dimensions()
        active_dims = [d for d in dims if d["status"] == "active"]
        awakening = self.get_awakening_level()
        recent_xp = self.db.get_xp_summary(days=30)
        total_xp_30 = sum(log["total_xp"] for log in recent_xp)

        for d in active_dims:
            lv = d["level"]
            d["level_name"] = LEVEL_NAMES[lv - 1] if 1 <= lv <= 8 else "萌芽"
            d["next_threshold"] = xp_for_next_level(d["xp"])

        return {
            "awakening_level": awakening,
            "awakening_name": LEVEL_NAMES[awakening - 1] if 1 <= awakening <= 8 else "萌芽",
            "dimensions": active_dims,
            "all_dimensions": dims,
            "total_xp_30d": total_xp_30,
            "continuity_days": self._calc_continuity(),
            "recent_logs": recent_xp[:20],
            "system_role": self.profile.get("system_role", ""),
            "avatar_name": self.profile.get("avatar_name", ""),
            "north_star": self.profile.get("north_star", "")
        }

    def generate_narrative(self):
        data = self.get_dashboard_data()
        if not self.llm_config.get("api_key"):
            return self._fallback_narrative(data)

        summary = {
            "觉醒等级": data["awakening_name"],
            "活跃维度": [
                {"名称": d["name"], "等级": d["level_name"], "经验值": d["xp"]}
                for d in data["dimensions"]
            ],
            "30天经验值": data["total_xp_30d"],
            "北星": data["north_star"],
        }
        try:
            return get_llm_response(
                [{"role": "user", "content": NARRATIVE_PROMPT.format(
                    data=json.dumps(summary, ensure_ascii=False)
                )}],
                self.llm_config, temperature=0.7
            )
        except:
            return self._fallback_narrative(data)

    def _fallback_narrative(self, data):
        dims = data["dimensions"]
        if not dims:
            return "你才刚刚开始这段旅程，每一粒星尘都新鲜。"
        active = sorted(dims, key=lambda d: d["xp"], reverse=True)
        top = active[0]
        lines = [f"最近的你，在「{top['name']}」上似乎花了不少心思。"]
        if len(active) > 1:
            quiet = active[-1]
            if quiet["xp"] < top["xp"] * 0.3:
                lines.append(f"而「{quiet['name']}」最近有些安静——也许这是你的选择，也许它悄悄滑走了，都没关系。")
        return " ".join(lines)
    def handle_knowledge_extraction(self, event_id, card_title, memory_summary):
        dim = self._find_or_create_dimension("智慧")
        xp_val = 15
        self.db.update_dimension_xp(dim["id"], xp_add=xp_val)
        note = f"你从记忆'{memory_summary[:30]}'中提炼了知识点'{card_title}'，智慧+{xp_val}"
        self.db.add_xp_log(
            event_id=event_id, base_xp=0, dimension_xp={"智慧": xp_val},
            reflection_depth=3, reflection_multiplier=1.5,
            goal_bonus=1.0, continuity_days=0, continuity_bonus=0,
            total_xp=xp_val,
            evaluation_raw=json.dumps({"type":"knowledge_extraction","note":note}, ensure_ascii=False)
        )
        self._recalc_all_levels()
        return xp_val

    def handle_knowledge_review(self, card_id, card_title):
        dim = self._find_or_create_dimension("智慧")
        xp_val = 5
        self.db.update_dimension_xp(dim["id"], xp_add=xp_val)
        note = f"你重新回顾了'{card_title}'，有了新的理解，智慧+{xp_val}"
        event_id = None
        try:
            card = self.db.get_knowledge_card(card_id)
            if card: event_id = card["source_event_id"]
        except: pass
        self.db.add_xp_log(
            event_id=event_id or -1, base_xp=0, dimension_xp={"智慧": xp_val},
            reflection_depth=4, reflection_multiplier=1.8,
            goal_bonus=1.0, continuity_days=0, continuity_bonus=0,
            total_xp=xp_val,
            evaluation_raw=json.dumps({"type":"knowledge_review","note":note}, ensure_ascii=False)
        )
        self._recalc_all_levels()
        return xp_val

    def handle_wealth_conscious(self, event_id, item, amount):
        dim = self._find_or_create_dimension("丰盛")
        xp_val = min(15, max(8, 8 + min(7, int(amount / 100))))
        self.db.update_dimension_xp(dim["id"], xp_add=xp_val)
        note = f"你在'{item[:20]}'(¥{amount})上的消费是有意识的选择，丰盛+{xp_val}"
        self.db.add_xp_log(
            event_id=event_id, base_xp=0, dimension_xp={"丰盛": xp_val},
            reflection_depth=3, reflection_multiplier=1.2,
            goal_bonus=1.0, continuity_days=0, continuity_bonus=0,
            total_xp=xp_val,
            evaluation_raw=json.dumps({"type":"wealth_conscious","note":note}, ensure_ascii=False)
        )
        self._recalc_all_levels()
        return xp_val

    def handle_wealth_restraint(self, event_id):
        dim = self._find_or_create_dimension("韧性")
        xp_val = 10
        self.db.update_dimension_xp(dim["id"], xp_add=xp_val)
        note = f"你克制住了消费冲动，韧性+{xp_val}"
        self.db.add_xp_log(
            event_id=event_id, base_xp=0, dimension_xp={"韧性": xp_val},
            reflection_depth=4, reflection_multiplier=1.5,
            goal_bonus=1.0, continuity_days=0, continuity_bonus=0,
            total_xp=xp_val,
            evaluation_raw=json.dumps({"type":"wealth_restraint","note":note}, ensure_ascii=False)
        )
        self._recalc_all_levels()
        return xp_val

    def handle_wealth_connection(self, event_id, item):
        dim = self._find_or_create_dimension("联结")
        xp_val = 10
        self.db.update_dimension_xp(dim["id"], xp_add=xp_val)
        note = f"你为重要的人付出了'{item[:20]}'，联结+{xp_val}"
        self.db.add_xp_log(
            event_id=event_id, base_xp=0, dimension_xp={"联结": xp_val},
            reflection_depth=3, reflection_multiplier=1.2,
            goal_bonus=1.0, continuity_days=0, continuity_bonus=0,
            total_xp=xp_val,
            evaluation_raw=json.dumps({"type":"wealth_connection","note":note}, ensure_ascii=False)
        )
        self._recalc_all_levels()
        return xp_val

    def classify_wealth_xp(self, event_id, transaction_data):
        results = []
        item = transaction_data.get("item", "")
        note_str = transaction_data.get("note", "")
        amount = transaction_data.get("amount", 0)
        is_impulsive = transaction_data.get("is_impulsive", False)
        combined = (note_str + " " + item).lower()
        if not is_impulsive:
            has_intent = any(kw in combined for kw in ["一直想","终于","犒劳","奖励","心愿","选择"])
            if has_intent:
                xp = self.handle_wealth_conscious(event_id, item, amount)
                results.append({"dim":"丰盛","xp":xp})
        if any(kw in combined for kw in ["礼物","送","妈妈","朋友","家人","老爸","老妈","重要"]):
            xp = self.handle_wealth_connection(event_id, item)
            results.append({"dim":"联结","xp":xp})
        return results


    def award_quest_xp(self, dim_key, amount, task_id=None, note=""):
        """直接奖励维度XP，用于任务完成等场景"""
        dimensions = self.db.get_dimensions()
        dim_name = dim_key
        for d in dimensions:
            if d["key"] == dim_key or d["name"] == dim_key:
                dim_name = d["name"]
                self.db.update_dimension_xp(d["id"], xp_add=amount)
                break
        # Record a simple xp_log entry
        self.db.add_xp_log(
            event_id=task_id or 0, base_xp=0,
            dimension_xp={dim_name: amount},
            reflection_depth=1, reflection_multiplier=1.0,
            goal_bonus=1.0, continuity_days=0, continuity_bonus=0,
            total_xp=amount,
            evaluation_raw=json.dumps({"source_type": "quest", "note": note or f"任务奖励: {dim_name}+{amount}"}, ensure_ascii=False)
        )
        self._recalc_all_levels()
        return amount

    def handle_quest_complete(self, task_title, dim_key, base_xp=20):
        return self.award_quest_xp(dim_key, base_xp, note=f"完成任务: {task_title}")

    def handle_quest_streak(self, dim_key, streak_days=7):
        from datetime import datetime, timedelta
        cutoff = (datetime.now() - timedelta(days=streak_days)).isoformat()
        logs = self.db.get_xp_logs(source_type="quest", limit=200)
        if logs:
            daily_completions = set()
            for log in logs:
                ts = log.get("timestamp", "")
                if ts >= cutoff:
                    daily_completions.add(ts[:10])
            if len(daily_completions) >= streak_days:
                bonus = streak_days * 3
                self.award_quest_xp(dim_key, bonus, note=f"连续{streak_days}天完成日常任务")
                return bonus
        return 0

    def get_celebration_if_any(self):
        celebrations = []

        streak = self._calc_continuity()
        streak_milestones = [3, 7, 14, 30, 60, 100]
        for m in streak_milestones:
            if streak >= m and self._last_celebrated_streak < m:
                celebrations.append(f"连续记录 {m} 天了！你已经在这条路上走了不短的距离。")
                self._last_celebrated_streak = m
                break

        dims = self.db.get_dimensions(status_filter="active")
        for d in dims:
            lv = d.get("level", 1)
            milestone_key = f"{d['name']}_lv{lv}"
            if lv >= 3 and milestone_key not in self._last_celebrated_milestones:
                celebrations.append(
                    f"你的「{d['name']}」维度达到了「{LEVEL_NAMES[lv-1] if 1<=lv<=8 else '萌芽'}」！这是你在这个方向上成长的印记。"
                )
                self._last_celebrated_milestones.add(milestone_key)

        if celebrations:
            self._save_celebration_state()
            return "\n".join(celebrations)
        return ""
