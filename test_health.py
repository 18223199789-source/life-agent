import requests, json, time, sys, os
os.environ['PYTHONIOENCODING'] = 'utf-8'

base = 'http://localhost:7860'
uid = 'hl_' + str(int(time.time()))
passed = 0
failed = 0
results = []

fout = open('hl_result.txt', 'w', encoding='utf-8')

def log(msg):
    print(msg, flush=True)
    fout.write(msg + '\n')
    fout.flush()

def ok(msg):
    global passed; passed += 1
    results.append(('OK', msg))
    log(f"  [OK] {msg}")

def fail(msg):
    global failed; failed += 1
    results.append(('FAIL', msg))
    log(f"  [FAIL] {msg}")

log(f"User: {uid}")

# ===== SETUP =====
log("=== SETUP ===")
requests.post(base+'/api/auth/register', json={'username':uid,'password':'test123'}, timeout=10)
token = requests.post(base+'/api/auth/login', json={'username':uid,'password':'test123'}, timeout=10).json()['access_token']
h = {'Authorization': f'Bearer {token}'}
requests.post(base+'/api/ceremony/save', json={'system_role':'test','avatar_name':'FT','north_star':'test'}, headers=h, timeout=10)
requests.put(base+'/api/user/llm_config', json={'provider':'deepseek','api_key':'YOUR_DEEPSEEK_API_KEY'}, headers=h, timeout=10)
log("Setup complete\n")

def summary():
    r = requests.get(base+'/api/health/summary', headers=h, timeout=10)
    return r.json()

def total_logs():
    r = requests.get(base+'/api/health/logs?limit=200', headers=h, timeout=10)
    return r.json().get('logs', [])

# Record counts before each round
prev_count = 0

def check_extracted(desc, cat=None, sub=None, min_new=1):
    global prev_count
    s = summary()
    new_count = s['today_count']
    delta = new_count - prev_count
    prev_count = new_count
    log(f"  Total: {new_count}, New: {delta}")
    log(f"  Logs: {[(l['category'], l.get('subcategory',''), l['value']) for l in s['today_logs']]}")
    if delta >= min_new:
        ok(desc)
    else:
        fail(f"{desc} (delta={delta}, need>={min_new})")

# ===== R1: 运动 =====
log("\n=== R1: Sport - ran 5km ===")
r = requests.post(base+'/api/health/chat', json={'message':'今天跑步5公里，状态不错'}, headers=h, timeout=180)
log(f"  Reply: {r.json().get('reply','')[:100]}")
time.sleep(0.5)
check_extracted("R1: 运动记录")

# ===== R2: 睡眠 =====
log("\n=== R2: Sleep - 7 hours ===")
r = requests.post(base+'/api/health/chat', json={'message':'昨晚睡了7小时，睡得不太好，中间醒了一次'}, headers=h, timeout=180)
log(f"  Reply: {r.json().get('reply','')[:100]}")
time.sleep(0.5)
check_extracted("R2: 睡眠记录")

# ===== R3: 身体指标 =====
log("\n=== R3: Body - weight 71.3kg ===")
r = requests.post(base+'/api/health/chat', json={'message':'今早体重71.3公斤'}, headers=h, timeout=180)
log(f"  Reply: {r.json().get('reply','')[:100]}")
time.sleep(0.5)
check_extracted("R3: 体重记录")

# ===== R4: 情绪 =====
log("\n=== R4: Emotion - anxiety ===")
r = requests.post(base+'/api/health/chat', json={'message':'最近工作压力特别大，感觉很焦虑，有时候晚上睡不着'}, headers=h, timeout=180)
log(f"  Reply: {r.json().get('reply','')[:100]}")
time.sleep(0.5)
check_extracted("R4: 情绪记录")

# ===== R5: 混合场景 =====
log("\n=== R5: Mixed - gym + diet + mood ===")
r = requests.post(base+'/api/health/chat', json={'message':'今天中午吃了沙拉大概350大卡，下午去健身房练了1小时力量，练完感觉心情变好了'}, headers=h, timeout=180)
log(f"  Reply: {r.json().get('reply','')[:100]}")
time.sleep(0.5)
check_extracted("R5: 混合记录", min_new=2)

# ===== R6: 疾病症状 =====
log("\n=== R6: Symptom - headache + BP ===")
r = requests.post(base+'/api/health/chat', json={'message':'今天头疼得厉害，量了一下血压135/88，有点担心'}, headers=h, timeout=180)
log(f"  Reply: {r.json().get('reply','')[:100]}")
time.sleep(0.5)
check_extracted("R6: 症状+血压")

# ===== R7: 手动添加 =====
log("\n=== R7: Manual - steps ===")
requests.post(base+'/api/health/logs', json={
    'category':'身体','subcategory':'步数','value':8500,'unit':'步','quality':'好','note':'下午散步'
}, headers=h, timeout=10)
time.sleep(0.3)
check_extracted("R7: 手动添加")

# ===== R8: 验证最终数据量 =====
log("\n=== R8: Final count check ===")
all_logs = total_logs()
log(f"  Total history: {len(all_logs)}")
if len(all_logs) >= 7:
    ok(f"R8: total records={len(all_logs)}")
else:
    fail(f"R8: expected>=7, got {len(all_logs)}")

# ===== R9: 按类别筛选 =====
log("\n=== R9: Category filter ===")
r = requests.get(base+'/api/health/logs?category=运动&limit=50', headers=h, timeout=10)
sport_logs = r.json().get('logs',[])
log(f"  Sport logs: {len(sport_logs)}")
if len(sport_logs) >= 1:
    ok(f"R9: sport filter found {len(sport_logs)}")
else:
    fail("R9: no sport logs")

# ===== R10: 筛选选项 =====
log("\n=== R10: Filter options ===")
r = requests.get(base+'/api/health/filter-options', headers=h, timeout=10)
opts = r.json()
log(f"  Years: {opts.get('years',[])}")
if opts.get('years'):
    ok("R10: filter options OK")
else:
    fail("R10: no filter options")

# ===== SUMMARY =====
log(f"\n{'='*50}")
log(f"RESULTS: {passed} passed, {failed} failed, {passed+failed} total")
log(f"{'='*50}")

fout.write(f"Passed={passed} Failed={failed}\n")
fout.close()
print(f"\nPassed={passed} Failed={failed}")
