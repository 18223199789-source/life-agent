# -*- coding: utf-8 -*-
import sys, io
sys.stdout = io.TextIOWrapper(sys.stdout.buffer, encoding='utf-8')

html_path = r'd:\AI项目\life-agent\new\static\index.html'
with open(html_path, 'r', encoding='utf-8') as f:
    c = f.read()

fixes = 0

r1 = "try { await api.post('/api/vocation/projects', { title: t, description: d }); loadVocation(); } catch (e) { alert('创建失败: ' + (e.message || e)); }"
n1 = "try { await api.post('/api/vocation/projects', { title: t, description: d }); loadVocation(); } catch (e) { showToast('创建失败: ' + (e.message || e), 'error'); }"
if r1 in c:
    c = c.replace(r1, n1)
    fixes += 1
    print("1. Fixed project creation alert", flush=True)
else:
    print("1. NOT FOUND", flush=True)

r2 = "try { await api.post('/api/vocation/skills', { name: n, level: l }); loadVocation(); } catch (e) { alert('添加失败'); }"
n2 = "try { await api.post('/api/vocation/skills', { name: n, level: l }); loadVocation(); } catch (e) { showToast('添加失败', 'error'); }"
if r2 in c:
    c = c.replace(r2, n2)
    fixes += 1
    print("2. Fixed skill add alert", flush=True)
else:
    print("2. NOT FOUND", flush=True)

r3 = "try { await api.post('/api/aesthetic/inspires', { content: c, item_type: 'inspire' }); loadAesthetic(); } catch (e) { alert('记录失败'); }"
n3 = "try { await api.post('/api/aesthetic/inspires', { content: c, item_type: 'inspire' }); loadAesthetic(); } catch (e) { showToast('记录失败', 'error'); }"
if r3 in c:
    c = c.replace(r3, n3)
    fixes += 1
    print("3. Fixed inspire alert", flush=True)
else:
    print("3. NOT FOUND", flush=True)

with open(html_path, 'w', encoding='utf-8') as f:
    f.write(c)

print(f"\nFixed {fixes} alerts. File: {len(c)} chars", flush=True)
