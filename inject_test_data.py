"""注入4周的模拟生活数据到 lifeagent 测试账号"""
import sqlite3, json, os
from datetime import datetime, timedelta

DB = "data/users/154/memory.db"
now = datetime.now()

conn = sqlite3.connect(DB)
conn.row_factory = sqlite3.Row

def ts(days_ago, hour=9, minute=0):
    dt = now - timedelta(days=days_ago)
    return dt.replace(hour=hour, minute=minute, second=0).isoformat()

# ====== 事件/记忆 ======
events = [
    # 第1周（28-21天前）
    (ts(28, 20, 30), "今天开始学 Rust 了，装了一下午环境终于跑通了 Hello World", "我开始学习 Rust 编程语言，花了一下午配置好了开发环境", ["知识","编程"], "兴奋"),
    (ts(27, 7, 30), "昨晚睡了大概7个小时，质量还行", "我昨晚睡了约7个小时，睡眠质量还可以", ["健康","睡眠"], "平静"),
    (ts(27, 18, 0), "今天跑步5公里，配速6分20秒，膝盖有点不舒服", "我今天跑了5公里，配速6分20秒，右膝盖有点不适", ["健康","运动"], "疲惫"),
    (ts(26, 12, 30), "中午和小李吃饭，他最近在创业做AI教育，聊了很多", "我和朋友小李吃了午饭，他在做AI教育方向的创业", ["关系"], "开心"),
    (ts(25, 21, 0), "Rust 的所有权概念有点绕，看了官方文档的第四章，做了一些笔记", "我在学习Rust的所有权（ownership）概念，阅读了官方文档并做了笔记", ["知识","编程"], "专注"),
    (ts(24, 23, 0), "失眠了，脑子里一直在想过年要回老家的事，快两点了还没睡着", "我失眠了，因为想着过年回老家的事直到深夜还没睡着", ["健康","睡眠","情绪"], "焦虑"),
    (ts(23, 15, 0), "买了点基金，沪深300指数基金，投了5000块试试水", "我投资了5000元买入沪深300指数基金", ["财富","投资"], "平静"),
    # 第2周（21-14天前）
    (ts(21, 8, 30), "早上称体重71.5公斤，比上周重了0.5", "我今早称体重71.5公斤，比上周增加了0.5公斤", ["健康","身体"], "平静"),
    (ts(20, 19, 0), "跑步6公里，膝盖好了，感觉状态回升了", "我今晚跑了6公里，膝盖恢复了，运动状态在回升", ["健康","运动"], "开心"),
    (ts(19, 22, 0), "Rust 的生命周期标注搞明白了，写了篇博客记录了一下理解", "我理解了Rust的生命周期标注（lifetime annotation），并写了博客记录", ["知识","编程"], "兴奋"),
    (ts(18, 12, 0), "老板找我聊了年终绩效，说整体不错但希望我多带带新人", "老板和我进行年终绩效谈话，说我表现不错但需要多指导新人", ["使命","工作"], "平静"),
    (ts(17, 20, 0), "帮小李看了他的BP，给了些建议，他说很有用", "我帮朋友小李审阅了他的商业计划书并提供了建议", ["关系"], "开心"),
    (ts(16, 21, 0), "看了一个讲 monorepo 的视频，觉得我们项目也应该用 turborepo", "我学习了monorepo的概念，认为当前项目应该引入turborepo工具", ["知识","编程"], "专注"),
    (ts(15, 23, 30), "又失眠，这次是因为项目下周一要上线，压力有点大", "我因为项目即将上线的压力再次失眠", ["健康","睡眠","情绪"], "焦虑"),
    # 第3周（14-7天前）
    (ts(14, 6, 30), "项目上线了！凌晨4点搞完的，没出大问题", "我负责的项目成功上线了，凌晨4点完成部署，没有出大问题", ["使命","工作"], "兴奋"),
    (ts(13, 20, 0), "庆祝上线，请团队吃了顿火锅，花了480", "我请团队吃火锅庆祝上线，花费480元", ["财富","消费","关系"], "开心"),
    (ts(12, 10, 0), "睡到十点才起，终于补了一觉，太爽了", "我睡到上午十点才起床，终于补充了之前缺失的睡眠", ["健康","睡眠"], "开心"),
    (ts(11, 15, 0), "继续学 Rust，开始做一个小项目——用 axum 写一个 todo API", "我开始用Rust的axum框架构建一个todo API项目作为练习", ["知识","编程"], "专注"),
    (ts(10, 18, 0), "跑步3公里就停了，感觉体力没恢复", "我今天只跑了3公里就感到体力不支而停止", ["健康","运动"], "疲惫"),
    (ts(9, 21, 0), "和妈妈视频电话，她说最近身体不太好，让我多回去看看", "我和妈妈视频通话，她告诉我最近身体状况不佳，希望我能多回家", ["关系","家庭"], "感伤"),
    (ts(8, 20, 0), "学了 Python 的 asyncio，发现和 Rust 的 tokio 设计思路挺像的", "我学习Python的asyncio库后发现其设计理念与Rust的tokio相似", ["知识","编程"], "专注"),
    (ts(8, 22, 0), "发了工资，到手18500，存了5000到定期", "我收到工资18500元，将其中5000元存入了定期存款", ["财富","收入"], "平静"),
    # 第4周（7-1天前）
    (ts(7, 7, 0), "体重70.8公斤，终于降下来了一点", "我今早体重70.8公斤，比之前有所下降", ["健康","身体"], "开心"),
    (ts(6, 19, 0), "跑步5.5公里，配速6分，进步了！", "我今天跑了5.5公里，配速提升到6分钟每公里", ["健康","运动"], "兴奋"),
    (ts(5, 14, 0), "花了 35 块买了两本技术书——《Rust程序设计》和《Designing Data-Intensive Applications》", "我花费35元购买了两本技术书籍", ["财富","消费","知识"], "开心"),
    (ts(4, 21, 0), "小李说他下周三生日请我吃饭，得想个礼物", "朋友小李邀请我下周三参加他的生日聚餐，我需要准备礼物", ["关系"], "开心"),
    (ts(3, 10, 0), "Rust todo API 做完了，包含了 CRUD 和 JWT 认证，很有成就感", "我完成了Rust todo API项目，实现了CRUD操作和JWT认证功能", ["知识","编程"], "兴奋"),
    (ts(3, 18, 0), "买了双新跑鞋，Nike 的，花了 799", "我购买了一双Nike跑鞋，花费799元", ["财富","消费","健康"], "开心"),
    (ts(2, 22, 0), "晚上有点 emo，翻相册看到大学时候的照片，有点想那时候的同学们", "我晚上翻看大学时期的照片后感到伤感，想念当时的同学们", ["情绪","关系"], "感伤"),
    (ts(1, 8, 0), "早上跑了4公里，新鞋不错，跑起来很舒服", "我今天早上用新跑鞋跑了4公里，感觉很舒适", ["健康","运动"], "开心"),
    (ts(1, 14, 0), "这周基金涨了3%，赚了150块，虽然不多但感觉不错", "我的基金本周上涨3%获利150元，虽然金额不大但体验良好", ["财富","投资"], "开心"),
    (ts(0, 23, 0), "今天爷爷做了手术，还算顺利，不知道后面恢复怎么样", "我爷爷今天做了手术，手术还算顺利但后续恢复情况未知", ["关系","家庭","情绪"], "平静"),
]

for ts_val, text, draft, tags, emotion in events:
    conn.execute(
        "INSERT INTO events (text, draft, timestamp, tags, emotion, dimension_tags) VALUES (?,?,?,?,?,?)",
        (text, draft, ts_val, json.dumps(tags), emotion, json.dumps(tags))
    )
print(f"Inserted {len(events)} events")

# ====== 健康日志 ======
health_logs = [
    # (days_ago, cat, sub, val, unit, quality)
    (27, "睡眠", "时长", 7, "小时", "好"),
    (27, "运动", "跑步", 5, "km", "中"),
    (24, "睡眠", "时长", 4.5, "小时", "差"),
    (21, "身体", "体重", 71.5, "kg", ""),
    (20, "运动", "跑步", 6, "km", "好"),
    (15, "睡眠", "时长", 5, "小时", "差"),
    (14, "睡眠", "时长", 10, "小时", "好"),
    (10, "运动", "跑步", 3, "km", "差"),
    (7, "身体", "体重", 70.8, "kg", ""),
    (7, "运动", "跑步", 5.5, "km", "好"),
    (1, "运动", "跑步", 4, "km", "好"),
    (0, "情绪", "焦虑", 1, "", "中"),
]

for days_ago, cat, sub, val, unit, quality in health_logs:
    d = (now - timedelta(days=days_ago)).strftime("%Y-%m-%d")
    t = (now - timedelta(days=days_ago)).strftime("%H:%M")
    conn.execute(
        "INSERT INTO health_logs (category, subcategory, value, unit, quality, log_date, log_time) VALUES (?,?,?,?,?,?,?)",
        (cat, sub, val, unit, quality, d, t)
    )
print(f"Inserted {len(health_logs)} health logs")

# ====== 财富资产和交易 ======
conn.execute("INSERT INTO wealth_assets (name, type, amount, note) VALUES (?,?,?,?)",
             ("银行存款", "储蓄", 50000, "工资卡"))
conn.execute("INSERT INTO wealth_assets (name, type, amount, note) VALUES (?,?,?,?)",
             ("沪深300基金", "基金", 5000, "试水投资"))
conn.execute("INSERT INTO wealth_assets (name, type, amount, note) VALUES (?,?,?,?)",
             ("定期存款", "储蓄", 5000, "每月定存"))

txns = [
    (23, "income", "投资", "买入沪深300基金", 5000, "基金"),
    (13, "expense", "餐饮", "庆祝上线请团队火锅", 480, "火锅"),
    (8, "income", "工资", "11月工资到账", 18500, "工资"),
    (5, "expense", "购物", "买技术书两本", 35, "书籍"),
    (3, "expense", "购物", "买新跑鞋", 799, "跑鞋"),
    (0, "expense", "餐饮", "晚饭外卖", 28, "外卖"),
]

for days_ago, ttype, cat, item, amt, note in txns:
    d = (now - timedelta(days=days_ago)).strftime("%Y-%m-%d")
    conn.execute(
        "INSERT INTO wealth_transactions (type, category, item, amount, note, tx_date) VALUES (?,?,?,?,?,?)",
        (ttype, cat, item, amt, note, d)
    )
print(f"Inserted {len(txns)} wealth transactions")

# ====== 知识卡片 ======
kcs = [
    ("Rust所有权概念", "Rust的所有权系统是它最独特的特性。核心规则：每个值有且只有一个所有者(owner)；值在离开作用域时被自动释放；通过借用(borrowing)可以临时访问值而不转移所有权。这取代了GC和手动内存管理。", "编程", ts(19, 22, 0)),
    ("Rust生命周期标注", "生命周期(lifetime)是Rust编译器用来确保引用始终有效的机制。标注语法为 'a。当函数返回引用时，编译器需要知道返回的引用和哪个参数的生命周期相关。常见的模式包括：输入引用都来自同一个生命周期，或者某个引用需要活得更长。", "编程", ts(19, 22, 0)[:19]),
    ("Python asyncio 协程", "asyncio是Python3.4+引入的异步I/O框架。核心概念：协程(async/await)、事件循环(event loop)、Future/Task。协程是可以在await处暂停并在结果就绪时恢复的函数。与多线程不同，协程是协作式调度，在一个线程内手动切换，避免了锁的问题。适合I/O密集型而非CPU密集型任务。", "编程", ts(8, 20, 0)[:19]),
    ("monorepo 工程实践", "Monorepo是将多个项目代码放在一个仓库中管理的策略。优点：统一版本管理、跨项目重构容易、代码共享方便。工具有turborepo、nx、Bazel等。但需要良好的构建缓存和增量编译机制，否则构建时间会随项目增长失控。", "编程", ts(16, 21, 0)[:19]),
    ("Rust axum 框架", "axum是基于tokio和tower的Rust Web框架。强调类型安全和零成本抽象。通过extractor模式提取请求参数，用tower中间件处理横切关注点。适合构建高性能API服务。", "编程", ts(11, 15, 0)[:19]),
    ("AI教育创业观察", "和小李聊完后总结：AI教育赛道三个方向——个性化学习路径、AI批改/反馈、知识图谱构建。最大挑战不是技术而是用户留存和教育场景的独特性。", "AI", ts(26, 12, 0)[:19]),
    ("基金投资入门", "沪深300指数基金跟踪沪深300指数，覆盖A股市场市值最大的300只股票。费用率低、分散风险、适合长期定投。不适合短期投机。", "金融", ts(23, 15, 0)[:19]),
]

for title, content, cat, created in kcs:
    conn.execute(
        "INSERT INTO knowledge_cards (title, content, category, created_at) VALUES (?,?,?,?)",
        (title, content, cat, created)
    )
print(f"Inserted {len(kcs)} knowledge cards")

# ====== 关系 ======
conn.execute("INSERT INTO relation_persons (name, brief, sentiment, relation_depth, mention_count_total, mention_count_last30, last_mentioned_at) VALUES (?,?,?,?,?,?,?)",
             ("小李", "大学同学，正在做AI教育创业", "positive", 4, 8, 3, ts(4, 21, 0)))
conn.execute("INSERT INTO relation_persons (name, brief, sentiment, relation_depth, mention_count_total, mention_count_last30, last_mentioned_at) VALUES (?,?,?,?,?,?,?)",
             ("妈妈", "在老家，最近身体不太好", "positive", 5, 5, 1, ts(9, 21, 0)))
conn.execute("INSERT INTO relation_persons (name, brief, sentiment, relation_depth, mention_count_total, mention_count_last30, last_mentioned_at) VALUES (?,?,?,?,?,?,?)",
             ("老板", "直属上级，对工作整体满意", "neutral", 3, 2, 1, ts(18, 12, 0)))
print("Inserted 3 relation persons")

# ====== 目标 ======
conn.execute("INSERT INTO goals (title, description, type, status, target_date, associated_dimension) VALUES (?,?,?,?,?,?)",
             ("完成 Rust todo API 项目", "用 axum 做一个完整的 CRUD API，包含 JWT 认证", "project", "completed", (now - timedelta(days=3)).strftime("%Y-%m-%d"), "知识"))
conn.execute("INSERT INTO goals (title, description, type, status, target_date, associated_dimension) VALUES (?,?,?,?,?,?)",
             ("每周跑步3次", "恢复跑步习惯，每次不少于3公里", "habit", "active", (now + timedelta(days=21)).strftime("%Y-%m-%d"), "健康"))
conn.execute("INSERT INTO goals (title, description, type, status, target_date, associated_dimension) VALUES (?,?,?,?,?,?)",
             ("体重降到68公斤", "通过规律运动和饮食控制", "outcome", "active", (now + timedelta(days=60)).strftime("%Y-%m-%d"), "健康"))
print("Inserted 3 goals")

# ====== 里程碑 ======
conn.execute("INSERT INTO life_milestones (title, milestone_date, description, emoji, cover_color, dimension_tags, is_ai_generated, is_confirmed) VALUES (?,?,?,?,?,?,?,?)",
             ("开始学 Rust", (now - timedelta(days=28)).strftime("%Y-%m-%d"), "迈出了系统学习Rust的第一步", "🦀", "#f59e0b", json.dumps(["知识"]), 1, 1))
conn.execute("INSERT INTO life_milestones (title, milestone_date, description, emoji, cover_color, dimension_tags, is_ai_generated, is_confirmed) VALUES (?,?,?,?,?,?,?,?)",
             ("项目成功上线", (now - timedelta(days=14)).strftime("%Y-%m-%d"), "凌晨4点完成部署，项目顺利上线", "🚀", "#10b981", json.dumps(["使命"]), 1, 1))
conn.execute("INSERT INTO life_milestones (title, milestone_date, description, emoji, cover_color, dimension_tags, is_ai_generated, is_confirmed) VALUES (?,?,?,?,?,?,?,?)",
             ("爷爷手术", (now - timedelta(days=0)).strftime("%Y-%m-%d"), "爷爷今天做了手术，还算顺利", "❤️", "#ef4444", json.dumps(["关系"]), 0, 0))
print("Inserted 3 milestones")

# ====== interaction_state 模拟长期使用 ======
state_path = "data/users/154/interaction_state.json"
state = {
    "last_interaction": (now - timedelta(days=1, hours=3)).isoformat(),
    "total_sessions": 23,
    "first_interaction": (now - timedelta(days=30)).isoformat()
}
os.makedirs("data/users/154", exist_ok=True)
with open(state_path, "w") as f:
    json.dump(state, f)
print("Set interaction_state: 23 sessions over 30 days")

conn.commit()
conn.close()
print("\nDone! Data injected for user 154.")
