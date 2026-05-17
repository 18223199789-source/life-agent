import sqlite3, json

db = sqlite3.connect('data/users/20/memory.db')
db.row_factory = sqlite3.Row

# 1. 总记忆
total = db.execute('SELECT COUNT(*) FROM events').fetchone()[0]
print(f'总记忆条数: {total}')

# 2. 按来源分类
print('\n=== 按来源分类 ===')
rows = db.execute(
    "SELECT source_dim, COUNT(*) as cnt FROM events WHERE draft != '' "
    "GROUP BY source_dim ORDER BY cnt DESC"
).fetchall()
for r in rows:
    print(f'  {r["source_dim"] or "(空)"}: {r["cnt"]} 条')

# 3. 按类型分类
print('\n=== 按类型分类 ===')
rows = db.execute(
    "SELECT sub_tags, COUNT(*) as cnt FROM events WHERE draft != '' "
    "GROUP BY sub_tags ORDER BY cnt DESC LIMIT 10"
).fetchall()
for r in rows:
    print(f'  {r["sub_tags"] or "(空)"}: {r["cnt"]} 条')

# 4. 最近 8 条记忆
print('\n=== 最近 8 条记忆 ===')
rows = db.execute(
    "SELECT timestamp, source_dim, sub_tags, draft FROM events "
    "WHERE draft != '' ORDER BY timestamp DESC LIMIT 8"
).fetchall()
for r in rows:
    ts = (r['timestamp'] or '')[:19]
    sd = r['source_dim'] or '?'
    st = (r['sub_tags'] or '')[:40]
    draft = (r['draft'] or '')[:150]
    print(f'  [{ts}] [{sd}] [{st}]')
    print(f'  {draft}')
    print()

# 5. 对话消息
msg_count = db.execute('SELECT COUNT(*) FROM messages').fetchone()[0]
print(f'\n对话消息总数: {msg_count}')

# 6. 最新对话
print('\n=== 最新对话 ===')
rows = db.execute(
    "SELECT role, content, timestamp FROM messages "
    "ORDER BY timestamp DESC LIMIT 6"
).fetchall()
for r in reversed(rows):
    role = '用户' if r['role'] == 'user' else 'AI'
    ts = (r['timestamp'] or '')[:19]
    c = (r['content'] or '')[:100]
    print(f'  [{ts}] {role}: {c}')

db.close()
