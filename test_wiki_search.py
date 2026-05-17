"""Test wiki compiler with search skill"""
import sys, threading, time, json, requests
sys.path.insert(0, '.')

from server import app
import uvicorn
def run(): uvicorn.run(app, host='127.0.0.1', port=7871, log_level='warning')
t = threading.Thread(target=run, daemon=True)
t.start()
time.sleep(3)

s = requests.Session()
u = 'test_search_' + str(int(time.time()))
s.post('http://127.0.0.1:7871/api/auth/register', json={'username': u, 'password': 'test123'})
r = s.post('http://127.0.0.1:7871/api/auth/login', json={'username': u, 'password': 'test123'})
token = r.json()['access_token']
h = {'Authorization': 'Bearer ' + token}

# CRITICAL: Set LLM config BEFORE any wiki calls (agent caches config on creation)
s.put('http://127.0.0.1:7871/api/llm/config', json={
    'provider': 'deepseek', 'api_key': 'YOUR_DEEPSEEK_API_KEY', 'model': 'deepseek-v4-pro'
}, headers=h)
# Force re-login to get a fresh agent with the new config
r = s.post('http://127.0.0.1:7871/api/auth/login', json={'username': u, 'password': 'test123'})
token = r.json()['access_token']
h = {'Authorization': 'Bearer ' + token}
print('LLM configured with deepseek-v4-pro')

# Extract paper
import fitz
doc = fitz.open(r"e:\读研\论文\当前版本\工业机器人应用的共同富裕效应：基于城乡收入差距的视角_刘青.pdf")
pdf_text = ''
for i in range(doc.page_count):
    pdf_text += doc[i].get_text()
doc.close()
print(f'Paper: {len(pdf_text)} chars')

# Add raw source
r = s.post('http://127.0.0.1:7871/api/wiki/raw-source', json={
    'type': 'note', 'content': pdf_text,
    'title': '工业机器人应用的共同富裕效应'
}, headers=h)
src_id = r.json()['id']
print(f'Raw source: id={src_id}')

# Compile
print('Compiling (with web+academic search)...')
r = s.post('http://127.0.0.1:7871/api/wiki/compile', json={'raw_source_ids': [src_id]}, headers=h)
d = r.json()
print(f'Status: {d["status"]}')
proposals = d.get('proposals', [])
print(f'Proposals: {len(proposals)}')

for i, p in enumerate(proposals):
    detail = p.get('detail', {})
    body = detail.get('block_content', '')
    print(f'\n{"="*60}')
    print(f'Wiki Page {i+1}: {detail.get("title","?")}')
    print(f'Confidence: {p.get("confidence","?")}')
    print(f'Reason: {p.get("reason","")}')
    print(f'Content ({len(body)} chars):')
    print(body[:2000])

# Confirm
if proposals:
    pending = s.get('http://127.0.0.1:7871/api/wiki/pending', headers=h).json()
    if pending['items']:
        log_id = pending['items'][0]['id']
        s.post(f'http://127.0.0.1:7871/api/wiki/confirm/{log_id}',
               json={'approved_proposals': proposals, 'rejected_ids': []}, headers=h)
        print('\n\nConfirmed! Wiki page created.')

print(f'\nTest account: {u} / test123')
