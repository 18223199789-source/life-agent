"""Test three knowledge types: concept, evidence, procedure"""
import sys, threading, time, json, requests
sys.path.insert(0, '.')

from server import app
import uvicorn
def run(): uvicorn.run(app, host='127.0.0.1', port=7872, log_level='warning')
t = threading.Thread(target=run, daemon=True)
t.start()
time.sleep(3)

s = requests.Session()
u = 'kt_test_' + str(int(time.time()))
s.post('http://127.0.0.1:7872/api/auth/register', json={'username': u, 'password': 'test123'})
r = s.post('http://127.0.0.1:7872/api/auth/login', json={'username': u, 'password': 'test123'})
token = r.json()['access_token']
h = {'Authorization': 'Bearer ' + token}

# Set LLM
s.put('http://127.0.0.1:7872/api/llm/config', json={
    'provider': 'deepseek', 'api_key': 'YOUR_DEEPSEEK_API_KEY', 'model': 'deepseek-v4-pro'
}, headers=h)
# Re-login for fresh agent
r = s.post('http://127.0.0.1:7872/api/auth/login', json={'username': u, 'password': 'test123'})
token = r.json()['access_token']
h = {'Authorization': 'Bearer ' + token}

# === Test 1: CONCEPT ===
print('='*50)
print('TEST 1: 概念型 — RAG 概念')
print('='*50)
s.post('http://127.0.0.1:7872/api/wiki/raw-source', json={
    'type': 'note',
    'knowledge_type': 'concept',
    'title': 'RAG 检索增强生成',
    'content': 'RAG（Retrieval-Augmented Generation）是一种结合信息检索与文本生成的技术范式。它通过先从外部知识库中检索相关信息，再把检索到的内容作为上下文提供给大语言模型，让模型基于真实资料生成回答。RAG 主要解决大模型的两大问题：知识过时（训练数据有截止日期）和幻觉（编造不存在的事实）。典型流程：检索（从知识库找到相关文档）→ 增强（把文档和问题拼成 prompt）→ 生成（LLM 基于增强后的 prompt 回答）。RAG 特别适合客服问答、企业知识库、产品文档助手等场景。'
}, headers=h)

r = s.post('http://127.0.0.1:7872/api/wiki/compile', json={'raw_source_ids': [1]}, headers=h)
d = r.json()
print(f'Proposals: {len(d.get("proposals",[]))}')
for p in d.get('proposals',[])[:1]:
    body = p.get('detail',{}).get('block_content','')
    print(f'Title: {p.get("detail",{}).get("title","?")}')
    print(f'Content ({len(body)} chars):')
    print(body[:600])
    print('...')

# Confirm
pending = s.get('http://127.0.0.1:7872/api/wiki/pending', headers=h).json()
if pending['items']:
    s.post(f'http://127.0.0.1:7872/api/wiki/confirm/{pending["items"][0]["id"]}',
           json={'approved_proposals': d['proposals'], 'rejected_ids': []}, headers=h)

# === Test 2: EVIDENCE (paper) ===
print('\n' + '='*50)
print('TEST 2: 实证型 — 工业机器人论文')
print('='*50)
import fitz
doc = fitz.open(r"e:\读研\论文\当前版本\工业机器人应用的共同富裕效应：基于城乡收入差距的视角_刘青.pdf")
pdf_text = ''
for i in range(doc.page_count):
    pdf_text += doc[i].get_text()
doc.close()

s.post('http://127.0.0.1:7872/api/wiki/raw-source', json={
    'type': 'note',
    'knowledge_type': 'evidence',
    'title': '工业机器人应用的共同富裕效应',
    'content': pdf_text
}, headers=h)

r = s.post('http://127.0.0.1:7872/api/wiki/compile', json={'raw_source_ids': [2]}, headers=h)
d = r.json()
print(f'Proposals: {len(d.get("proposals",[]))}')
for p in d.get('proposals',[])[:1]:
    body = p.get('detail',{}).get('block_content','')
    print(f'Title: {p.get("detail",{}).get("title","?")}')
    print(f'Content ({len(body)} chars):')
    print(body[:600])
    print('...')

pending = s.get('http://127.0.0.1:7872/api/wiki/pending', headers=h).json()
if pending['items']:
    s.post(f'http://127.0.0.1:7872/api/wiki/confirm/{pending["items"][1]["id"]}',
           json={'approved_proposals': d['proposals'], 'rejected_ids': []}, headers=h)

# === Test 3: PROCEDURE ===
print('\n' + '='*50)
print('TEST 3: 操作型 — DRF 代码')
print('='*50)
s.post('http://127.0.0.1:7872/api/wiki/raw-source', json={
    'type': 'code',
    'knowledge_type': 'procedure',
    'title': 'Django REST Framework 最简 API',
    'content': """from rest_framework.decorators import api_view
from rest_framework.response import Response

@api_view(["GET", "POST"])
def hello_world(request):
    if request.method == "POST":
        return Response({"message": "Created!", "data": request.data})
    return Response({"message": "Hello, World!"})

# @api_view 装饰器把普通函数变成 API 视图
# 自动处理请求方法路由和响应序列化
# 常见坑：忘记在 settings.py 里注册 rest_framework"""
}, headers=h)

r = s.post('http://127.0.0.1:7872/api/wiki/compile', json={'raw_source_ids': [3]}, headers=h)
d = r.json()
print(f'Proposals: {len(d.get("proposals",[]))}')
for p in d.get('proposals',[])[:1]:
    body = p.get('detail',{}).get('block_content','')
    print(f'Title: {p.get("detail",{}).get("title","?")}')
    print(f'Content ({len(body)} chars):')
    print(body[:600])
    print('...')

pending = s.get('http://127.0.0.1:7872/api/wiki/pending', headers=h).json()
if pending['items']:
    s.post(f'http://127.0.0.1:7872/api/wiki/confirm/{pending["items"][2]["id"]}',
           json={'approved_proposals': d['proposals'], 'rejected_ids': []}, headers=h)

print('\n' + '='*50)
print('ALL THREE TYPES TESTED')
print(f'Account: {u} / test123')
print('='*50)
