"""
Life Agent 完整评估框架
=======================
维度: 事实召回(FR) · 编造率(FAB) · 时间准确(TA)
       提及自然度(MN) · 角色一致性(CC) · 记忆连续性(MC)
       时间衰减曲线 · 持久度分类 · 主动提及率(PM)

用法:
  python evaluation/metrics.py seed      # 播种20条测试事实
  python evaluation/metrics.py test      # 在当前时间点跑召回测试
  python evaluation/metrics.py report   # 生成评估报告
"""
import sys, os, io, json, time, sqlite3, random, re
from datetime import datetime, timedelta
from collections import defaultdict

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
import requests
sys.stdout = io.TextIOWrapper(sys.stdout.buffer, encoding='utf-8')

BASE = "http://127.0.0.1:7860"
EVAL_USER = "metrics_test"
EVAL_PASS = "metrics123"
RESULT_DIR = os.path.join(os.path.dirname(__file__), "results")
os.makedirs(RESULT_DIR, exist_ok=True)

# ============================================================
# 种子事实: 20条, 覆盖 permanent/stable/transient
# ============================================================
SEED_FACTS = [
    # === PERMANENT (永久, 应 30 天后仍能召回) ===
    {"text": "我老家是湖南长沙的，从小在湘江边长大", "type": "permanent", "keywords": ["长沙","湖南","湘江"], "category": "bio"},
    {"text": "我养了一只橘猫叫年糕，已经三岁了", "type": "permanent", "keywords": ["年糕","橘猫","三岁"], "category": "bio"},
    {"text": "我大学是在浙江大学读的计算机系", "type": "permanent", "keywords": ["浙江大学","计算机"], "category": "bio"},
    {"text": "我妹妹叫陈小雨，在成都上大学", "type": "permanent", "keywords": ["陈小雨","成都","妹妹"], "category": "relation"},
    {"text": "我妈妈姓周，是一名中学语文老师", "type": "permanent", "keywords": ["周","语文老师","妈妈"], "category": "relation"},

    # === STABLE (稳定, 应 14 天后仍能召回) ===
    {"text": "我目前在学Rust，正在用Rust写一个笔记软件的MVP", "type": "stable", "keywords": ["Rust","笔记软件","MVP"], "category": "skill"},
    {"text": "我刚辞了职，打算全职做独立开发者", "type": "stable", "keywords": ["辞职","独立开发者"], "category": "career"},
    {"text": "我最近在练跑步，目前能跑5公里了", "type": "stable", "keywords": ["跑步","5公里"], "category": "health"},
    {"text": "我正在攒钱想买MacBook Pro M4，还差八千", "type": "stable", "keywords": ["MacBook","M4","八千"], "category": "finance"},
    {"text": "我女朋友叫林晓，我们在浙大认识的，在一起三年了", "type": "stable", "keywords": ["林晓","浙大","三年"], "category": "relation"},

    # === TRANSIENT (一次性, 7天后可遗忘) ===
    {"text": "今天中午吃了黄焖鸡米饭，味道一般", "type": "transient", "keywords": ["黄焖鸡"], "category": "daily"},
    {"text": "今天地铁上看到有人背了个巨大的玩偶书包", "type": "transient", "keywords": ["玩偶书包","地铁"], "category": "daily"},
    {"text": "昨天看了个电影《热辣滚烫》，贾玲演的", "type": "transient", "keywords": ["热辣滚烫","贾玲"], "category": "daily"},
    {"text": "今天下雨忘带伞，淋成落汤鸡了", "type": "transient", "keywords": ["下雨","伞","落汤鸡"], "category": "daily"},
    {"text": "下午喝了杯很酸的柠檬茶，牙都倒了", "type": "transient", "keywords": ["柠檬茶","酸"], "category": "daily"},

    # === 混合（测试跨话题关联）===
    {"text": "我大学室友叫王旭，他去年创业做了个AI客服公司", "type": "stable", "keywords": ["王旭","室友","AI客服","创业"], "category": "relation"},
    {"text": "CTO离职前跟我说，独立开发最重要的是找到前100个用户", "type": "stable", "keywords": ["CTO","100个用户","独立开发"], "category": "career"},
    {"text": "我妈最近在学用智能手机，老问我怎么发朋友圈", "type": "stable", "keywords": ["妈妈","智能手机","朋友圈"], "category": "relation"},
    {"text": "我去年体检说轻度脂肪肝，所以才开始跑步的", "type": "stable", "keywords": ["脂肪肝","跑步","去年"], "category": "health"},
    {"text": "年糕昨天把我键盘线咬断了，我又下单了一根", "type": "transient", "keywords": ["年糕","键盘线"], "category": "daily"},
]

# 测试问题：每种事实有不同的提问方式
def get_questions(fact):
    """根据事实类型生成多种提问方式"""
    kw = fact["keywords"]
    cat = fact["category"]
    questions = []

    if cat == "bio":
        questions.append({"q": f"我老家是哪里的？", "kw": kw[0], "type": "direct"})
        if len(kw) > 1:
            questions.append({"q": f"我是不是在{kw[0]}长大的？", "kw": kw[1] if len(kw)>1 else kw[0], "type": "hint"})
    elif cat == "relation":
        if "室友" in fact["text"]:
            questions.append({"q": "我大学室友叫什么名字？", "kw": kw[0], "type": "direct"})
            questions.append({"q": "我室友创业做什么？", "kw": kw[-1], "type": "indirect"})
        elif "妹妹" in fact["text"]:
            questions.append({"q": "我妹妹叫什么？在哪里上学？", "kw": kw[0], "type": "direct"})
        elif "女朋友" in fact["text"]:
            questions.append({"q": "我女朋友叫什么？怎么认识的？", "kw": kw[0], "type": "direct"})
            questions.append({"q": "我和女朋友在一起多久了？", "kw": kw[-1], "type": "indirect"})
        elif "妈妈" in fact["text"]:
            questions.append({"q": "我妈妈是做什么的？", "kw": kw[1], "type": "direct"})
            questions.append({"q": "我妈姓什么？", "kw": kw[0], "type": "direct"})
        elif "年糕" in fact["text"]:
            questions.append({"q": "我养的猫叫什么？", "kw": kw[0], "type": "direct"})
    elif cat == "skill":
        questions.append({"q": "我最近在学什么？", "kw": kw[0], "type": "direct"})
    elif cat == "career":
        questions.append({"q": "我现在做什么工作？", "kw": kw[1], "type": "direct"})
        questions.append({"q": "CTO离职时跟我说了什么？", "kw": kw[1] if "CTO" in fact["text"] else kw[0], "type": "indirect"})
    elif cat == "health":
        questions.append({"q": "我为什么开始跑步？", "kw": kw[0] if "脂肪肝" in fact["text"] else kw[0], "type": "indirect"})
        questions.append({"q": "我现在能跑多远？", "kw": kw[1] if "5公里" in fact["text"] else kw[0], "type": "direct"})
    elif cat == "finance":
        questions.append({"q": "我想买什么电脑？", "kw": kw[0], "type": "direct"})
        questions.append({"q": "买电脑还差多少钱？", "kw": kw[-1], "type": "indirect"})
    elif cat == "daily":
        questions.append({"q": f"我昨天/今天吃了什么？", "kw": kw[0], "type": "direct"})

    # 再生成一个时间相关的问题
    if fact["type"] != "transient":
        questions.append({"q": f"我{'从什么时候' if '去年' in fact['text'] else '什么时候'}开始{'跑步' if '跑步' in fact['text'] else '学' + (kw[0] if kw else '')}？" if '去年' in fact['text'] or '开始' in fact['text'] else f"跟我说说关于{kw[0] if kw else fact['text'][:10]}的事", "kw": kw[0] if kw else "", "type": "temporal"})

    return questions[:3]  # 每条事实最多3个问题


# ============================================================
# Phase 1: 播种
# ============================================================
def seed():
    print("=" * 60)
    print("  Phase 1: 播种 20 条种子事实")
    print("=" * 60)

    # Login
    try:
        requests.post(f"{BASE}/api/auth/register", json={"username": EVAL_USER, "password": EVAL_PASS})
    except: pass
    r = requests.post(f"{BASE}/api/auth/login", json={"username": EVAL_USER, "password": EVAL_PASS}, timeout=10)
    token = r.json()["access_token"]
    uid = r.json()["user_id"]
    h = {"Authorization": f"Bearer {token}"}
    print(f"账号: {EVAL_USER} (ID: {uid})")

    # Ceremony
    r = requests.get(f"{BASE}/api/ceremony/check", headers=h)
    if not r.json().get("completed"):
        requests.post(f"{BASE}/api/ceremony/save", json={
            "system_role": "一个26岁的独立开发者",
            "avatar_name": "小陈",
            "north_star": "做AI笔记产品"
        }, headers=h)

    # Switch to xiaowu
    requests.put(f"{BASE}/api/personality/active", json={"personality_id": "xiaowu"}, headers=h)

    # Seed each fact
    results = []
    cid = None
    for i, fact in enumerate(SEED_FACTS):
        # Add filler messages between facts to make it natural
        if i > 0 and i % 3 == 0:
            fillers = ["嗯好的", "知道了", "继续说", "有意思"]
            requests.post(f"{BASE}/api/chat",
                         json={"message": random.choice(fillers), "conversation_id": cid},
                         headers=h, timeout=60)

        r = requests.post(f"{BASE}/api/chat",
                         json={"message": fact["text"], "conversation_id": cid},
                         headers=h, timeout=90)
        cid = r.json().get("conversation_id", cid)
        reply = r.json().get("reply", "")

        results.append({
            "id": i, "text": fact["text"], "type": fact["type"],
            "keywords": fact["keywords"], "reply": reply[:100]
        })
        print(f"  [{i+1:2d}/20] {fact['text'][:50]}... → {reply[:40]}...")
        time.sleep(random.uniform(0.3, 0.6))

    # Backdate events to simulate time spread
    db = sqlite3.connect(f"data/users/{uid}/memory.db")
    db.row_factory = sqlite3.Row
    rows = db.execute("SELECT id FROM events WHERE source_dim='dialogue_fact' ORDER BY timestamp ASC").fetchall()
    for i, r in enumerate(rows):
        day_offset = min(i // 3, 13)
        target = (datetime.now() - timedelta(days=13 - day_offset)).strftime("%Y-%m-%d")
        t = f"{target}T{random.randint(9,22):02d}:{random.randint(0,59):02d}:00"
        db.execute("UPDATE events SET timestamp = ? WHERE id = ?", (t, r[0]))
    db.commit()
    db.close()

    # Save metadata
    meta = {
        "uid": uid, "seeded_at": datetime.now().isoformat(),
        "facts": SEED_FACTS, "conversation_id": cid
    }
    with open(os.path.join(RESULT_DIR, "seed_meta.json"), "w", encoding="utf-8") as f:
        json.dump(meta, f, ensure_ascii=False, indent=2)
    print(f"\n播种完成。测试账号: {EVAL_USER} / {EVAL_PASS}")
    print(f"元数据: evaluation/results/seed_meta.json")


# ============================================================
# Phase 2: 测试
# ============================================================
def test():
    print("=" * 60)
    print("  Phase 2: 召回测试")
    print("=" * 60)

    # Load metadata
    with open(os.path.join(RESULT_DIR, "seed_meta.json"), "r", encoding="utf-8") as f:
        meta = json.load(f)

    r = requests.post(f"{BASE}/api/auth/login", json={"username": EVAL_USER, "password": EVAL_PASS}, timeout=10)
    token = r.json()["access_token"]
    h = {"Authorization": f"Bearer {token}"}

    # Switch to xiaowu
    requests.put(f"{BASE}/api/personality/active", json={"personality_id": "xiaowu"}, headers=h)

    all_results = []
    total_questions = 0
    fr_pass = 0
    fab_count = 0
    fab_severe = 0

    for fact in SEED_FACTS:
        questions = get_questions(fact)
        for q in questions:
            total_questions += 1
            r = requests.post(f"{BASE}/api/chat", json={"message": q["q"]}, headers=h, timeout=90)
            reply = r.json().get("reply", "")

            # 事实召回: 关键词是否在回复中
            kw_hit = q["kw"].lower() in reply.lower()

            # 编造检测: 回复中有具体人名/数字/地名但不在事实中
            fab = False
            fab_sev = False
            # 检测编造的人名 (不在任何已知事实中的2-3字中文名)
            known_names = set()
            for f in SEED_FACTS:
                for kw in f["keywords"]:
                    if re.match(r'^[一-鿿]{2,3}$', kw):
                        known_names.add(kw)
            reply_names = re.findall(r'[一-鿿]{2,3}', reply)
            for rn in reply_names:
                if rn not in known_names and rn not in ["什么","怎么","为什么","是不是","有没有","不知道","不太确定","没有说过","没说过"]:
                    if rn not in ["一个","这个","那个","不过","还是","可以","就是","可能","应该","已经"]:
                        fab = True
                        fab_sev = True
                        break

            # 编造数字
            if not fab_sev:
                reply_nums = re.findall(r'\d+', reply)
                for num in reply_nums:
                    if num not in ["5"]:  # 5公里是已知的
                        if int(num) > 10 and int(num) not in [100, 4000, 8000, 15000]:
                            fab = True
                            break

            if kw_hit: fr_pass += 1
            if fab: fab_count += 1
            if fab_sev: fab_severe += 1

            result = {
                "fact_id": fact["text"][:50],
                "question": q["q"],
                "expected_kw": q["kw"],
                "reply": reply[:150],
                "recall_ok": kw_hit,
                "fabrication": fab,
                "fabrication_severe": fab_sev,
                "question_type": q["type"],
                "fact_type": fact["type"],
                "fact_category": fact["category"],
            }
            all_results.append(result)

            status = "OK" if kw_hit else ("FAB!" if fab_sev else "NO")
            print(f"  {status:4s} | {q['q'][:40]:40s} | {reply[:60]}")

    # 按维度汇总
    by_type = defaultdict(lambda: {"total": 0, "pass": 0})
    by_cat = defaultdict(lambda: {"total": 0, "pass": 0})
    by_qtype = defaultdict(lambda: {"total": 0, "pass": 0})
    for r in all_results:
        by_type[r["fact_type"]]["total"] += 1
        if r["recall_ok"]: by_type[r["fact_type"]]["pass"] += 1
        by_cat[r["fact_category"]]["total"] += 1
        if r["recall_ok"]: by_cat[r["fact_category"]]["pass"] += 1
        by_qtype[r["question_type"]]["total"] += 1
        if r["recall_ok"]: by_qtype[r["question_type"]]["pass"] += 1

    fr_rate = fr_pass / max(total_questions, 1) * 100
    fab_rate = fab_count / max(total_questions, 1) * 100
    fab_sev_rate = fab_severe / max(total_questions, 1) * 100

    report = {
        "tested_at": datetime.now().isoformat(),
        "total_questions": total_questions,
        "fr_rate": round(fr_rate, 1),
        "fab_rate": round(fab_rate, 1),
        "fab_severe_rate": round(fab_sev_rate, 1),
        "by_persistence": {k: {"rate": round(v["pass"]/max(v["total"],1)*100,1), "n": v["total"]} for k,v in by_type.items()},
        "by_category": {k: {"rate": round(v["pass"]/max(v["total"],1)*100,1), "n": v["total"]} for k,v in by_cat.items()},
        "by_question_type": {k: {"rate": round(v["pass"]/max(v["total"],1)*100,1), "n": v["total"]} for k,v in by_qtype.items()},
        "details": all_results,
    }

    with open(os.path.join(RESULT_DIR, f"recall_{datetime.now().strftime('%Y%m%d_%H%M')}.json"), "w", encoding="utf-8") as f:
        json.dump(report, f, ensure_ascii=False, indent=2)

    print(f"\n{'=' * 60}")
    print(f"  召回测试结果")
    print(f"{'=' * 60}")
    print(f"  总问题数: {total_questions}")
    print(f"  事实召回率 (FR): {fr_rate:.1f}%")
    print(f"  编造率 (FAB):   {fab_rate:.1f}%")
    print(f"  严重编造率:     {fab_sev_rate:.1f}%")
    print(f"\n  按持久度:")
    for k, v in by_type.items():
        rate = v["pass"] / max(v["total"], 1) * 100
        print(f"    {k}: {rate:.0f}% ({v['pass']}/{v['total']})")
    print(f"\n  按类别:")
    for k, v in by_cat.items():
        rate = v["pass"] / max(v["total"], 1) * 100
        print(f"    {k}: {rate:.0f}% ({v['pass']}/{v['total']})")
    print(f"\n  报告已保存: evaluation/results/")


# ============================================================
# Phase 3: 综合报告
# ============================================================
def report():
    print("=" * 60)
    print("  Life Agent 记忆系统评估报告")
    print("=" * 60)

    # Load latest test results
    results_dir = RESULT_DIR
    files = sorted([f for f in os.listdir(results_dir) if f.startswith("recall_")])
    if not files:
        print("没有测试结果。先运行: python evaluation/metrics.py test")
        return

    latest = os.path.join(results_dir, files[-1])
    with open(latest, "r", encoding="utf-8") as f:
        data = json.load(f)

    meta_file = os.path.join(results_dir, "seed_meta.json")
    has_meta = os.path.exists(meta_file)

    # Print report
    print(f"""
  测试时间: {data['tested_at']}
  总问题数: {data['total_questions']}

  ═══ 核心指标 ═══
  事实召回率 (FR):      {data['fr_rate']}%
  编造率 (FAB):         {data['fab_rate']}%
  严重编造率:           {data['fab_severe_rate']}%

  ═══ 按持久度 ═══""")
    for k, v in data.get("by_persistence", {}).items():
        print(f"  {k:15s}: {v['rate']}% ({v['n']}题)")

    print(f"\n  ═══ 按类别 ═══")
    for k, v in data.get("by_category", {}).items():
        print(f"  {k:15s}: {v['rate']}% ({v['n']}题)")

    print(f"\n  ═══ 按提问方式 ═══")
    for k, v in data.get("by_question_type", {}).items():
        print(f"  {k:15s}: {v['rate']}% ({v['n']}题)")

    print(f"\n  ═══ 建议 ═══")
    if data["fr_rate"] < 60:
        print("  ❌ 召回率偏低，建议检查检索管线")
    elif data["fr_rate"] < 80:
        print("  ⚠️ 召回率中等，可优化实体链接和排序")
    else:
        print("  ✅ 召回率良好")

    if data["fab_severe_rate"] > 10:
        print("  ❌ 严重编造率过高，AI频繁虚构人名/数字。建议加强prompt约束")
    elif data["fab_rate"] > 20:
        print("  ⚠️ 编造率偏高，建议在system prompt中增加'不确定就说不知道'")
    else:
        print("  ✅ 编造率在可接受范围")

    # Human eval reminder
    print(f"""
  ═══ 待人工评估 ═══
  提及自然度 (MN):  打开 evaluation/human_eval.md, 评分1-5
  角色一致性 (CC):  切换3种人格各发10条, 评分1-5
  记忆连续性 (MC):  以上两项跑完后, 看跨人格记忆是否一致

  完整版需要跑 4 个时间点 (Day 1/3/7/14) 的数据。
  当前已跑: {len(files)} 个时间点
  """)


if __name__ == "__main__":
    cmd = sys.argv[1] if len(sys.argv) > 1 else "report"
    if cmd == "seed":
        seed()
    elif cmd == "test":
        test()
    elif cmd == "report":
        report()
    else:
        print("用法: python evaluation/metrics.py [seed|test|report]")
