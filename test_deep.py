"""深度测试：多话题长对话 → episode检测 → 记忆提取 → 分类 → 线索"""
import requests, json, time

BASE = 'http://localhost:7860'

r = requests.post(BASE + '/api/auth/login', json={'username': 'test', 'password': 'test123'})
token = r.json()['access_token']
h = {'Authorization': f'Bearer {token}'}

# Use xiaowu
requests.put(BASE + '/api/personality/active', json={'personality_id': 'xiaowu'}, headers=h)

# ============ TEST 1: Deep emotional conversation ============
print('=' * 60)
print('TEST 1: Deep emotional multi-topic conversation')
print('=' * 60)

r = requests.post(BASE + '/api/conversations', json={}, headers=h)
cid = r.json()['id']

conversation = [
    # Topic 1: Career anxiety
    ("最近工作压力好大，项目deadline快到了但我这边还有一堆bug", 0),
    ("每天加班到十点，感觉身体被掏空了", 0),
    ("说实话我有时候在想，这份工作到底值不值得", 0),
    # Shift signal
    ("算了不说工作了，聊聊别的吧", 1),
    # Topic 2: Family
    ("上周末回家了一趟，我妈又催婚了", 0),
    ("她说我都28了还不找对象，以后更难找", 0),
    ("我其实不是不想找，是不知道怎么开始", 0),
    ("之前谈过一个，分手后一直没走出来", 0),
    # Shift signal
    ("换个话题，说点开心的", 1),
    # Topic 3: Health & hobbies
    ("最近开始学做饭了，还挺有意思的", 0),
    ("昨天做了个红烧排骨，虽然卖相一般但味道还行", 0),
    ("花了45块买的排骨，比外卖便宜多了", 0),
    # Shift signal
    ("对了，我上周还开始跑步了", 1),
    # Topic 4: Exercise
    ("跑了两次，第一次3公里，第二次5公里", 0),
    ("感觉跑完步整个人精神好很多", 0),
]

for i, (msg, expected_shift) in enumerate(conversation):
    r = requests.post(BASE + '/api/chat', json={'message': msg, 'conversation_id': cid}, headers=h, timeout=90)
    d = r.json()
    reply_short = d['reply'][:50].replace('\n', ' ')
    ext = f" [{d.get('extracted', '')}]" if d.get('extracted') else ''
    shift_mark = ' <<< NEW EPISODE' if expected_shift else ''
    print(f'  [{i+1}] {msg[:40]}...{shift_mark}')
    print(f'       -> {reply_short}...{ext}')

# Wait for background extractions
print("\nWaiting for background extraction threads...")
time.sleep(15)

# ============ RESULTS ============
print()
print('=' * 60)
print('TEST RESULTS')
print('=' * 60)

# Check categorized memories
r = requests.get(BASE + '/api/memories/categorized', headers=h)
cats = r.json().get('categories', {})
print('\nCategorized memories:')
for cat, items in cats.items():
    if items:
        print(f'  [{cat}] {len(items)} items')
        for item in items[:2]:
            draft = (item.get('draft', '') or '')[:100].replace('\n', ' ')
            src = (item.get('source_text', '') or '')[:50]
            print(f'    - {draft}')
            if src:
                print(f'      src: "{src}"')

# Check digests
r = requests.get(BASE + '/api/memories/digests?days=1', headers=h)
digests = r.json().get('digests', [])
print(f'\nDigests today: {len(digests)}')

# Check threads
r = requests.get(BASE + '/api/memories/threads', headers=h)
threads = r.json().get('threads', [])
print(f'Threads: {len(threads)}')
for t in threads:
    print(f'  - {t.get("hint", "")[:80]}')

# Check greeting quality
r = requests.get(BASE + '/api/greeting', headers=h)
print(f"\nGreeting: {r.json().get('greeting', '')[:150]}")

print()
print('=' * 60)
print('ALL TESTS COMPLETE')
print('=' * 60)
