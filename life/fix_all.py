# -*- coding: utf-8 -*-
import sys, io
sys.stdout = io.TextIOWrapper(sys.stdout.buffer, encoding='utf-8')

html_path = r'd:\AI项目\life-agent\new\static\index.html'
with open(html_path, 'r', encoding='utf-8') as f:
    c = f.read()

print(f"Before: {len(c)} chars", flush=True)

# ================================================================
# 1. Add CSS for reflection-today-bar
# ================================================================
css_marker = '.section-divider { border:none; border-top:1px solid var(--border); margin:20px 0; }'
if css_marker in c:
    c = c.replace(css_marker, css_marker + '\n    .reflection-today-bar { background: linear-gradient(135deg, #fdf2e9, #f9ebd2); border: 1px solid #e8c89e; border-radius: 12px; padding: 14px 18px; margin-bottom: 12px; cursor: pointer; transition: all .25s; }\n    .reflection-today-bar:hover { box-shadow: 0 4px 16px rgba(212, 163, 115, 0.2); transform: translateY(-1px); }')
    print("1. Reflection today bar CSS added", flush=True)
else:
    print("1. CSS marker not found!", flush=True)

# ================================================================
# 2. Add modal-overlay and reflection-overlay HTML before <script>
# ================================================================
script_marker = '\n  <script>\n    // ===== State ====='
modal_html = '''
  <!-- 通用模态弹窗 -->
  <div id="modal-overlay" class="modal-overlay hidden">
    <div class="modal-panel">
      <div class="modal-header">
        <div class="modal-title" id="modal-title"></div>
        <button class="modal-close-btn" onclick="closeModal()">&times;</button>
      </div>
      <div class="modal-body" id="modal-body"></div>
      <div class="modal-footer" id="modal-footer"></div>
    </div>
  </div>

  <!-- 映照阅读弹窗 -->
  <div id="reflection-overlay" class="modal-overlay hidden">
    <div class="modal-panel reflection-panel">
      <div class="modal-header">
        <div class="modal-title" id="reflection-title"></div>
        <button class="modal-close-btn" onclick="closeReflection()">&times;</button>
      </div>
      <div class="modal-body" style="font-size:15px;line-height:2;white-space:pre-wrap;" id="reflection-body"></div>
      <div class="modal-footer" style="justify-content:space-between;">
        <div>
          <button onclick="feedbackReflection('useful')" style="background:#e8f5e9;color:#2e7d32;">&#x1f44d; 有用</button>
          <button onclick="feedbackReflection('inaccurate')" style="background:#fff3e0;color:#e65100;">&#x1f937; 不太准</button>
        </div>
        <button class="cancel-btn" onclick="closeReflection()">关闭</button>
      </div>
    </div>
  </div>

'''
if script_marker in c:
    c = c.replace(script_marker, modal_html + script_marker)
    print("2. Modal HTML added", flush=True)
else:
    print("2. Script marker not found!", flush=True)

# ================================================================
# 3. Remove old prompt/alert code for vocation (openProjectDetail + old event listeners)
# ================================================================
old_voc_block = '''    async function openProjectDetail(pid) {
      try {
        const p = vocData.projects.find(function (x) { return x.id == pid; });
        if (!p) return;
        alert('项目: ' + p.title + '\\\\n状态: ' + p.status + '\\\\n描述: ' + (p.description || '暂无'));
      } catch (e) { console.error(e); }
    }

    document.getElementById('voc-refresh')?.addEventListener('click', function () { loadVocation(); });
    document.getElementById('voc-edit-field')?.addEventListener('click', async function () {
      var f = prompt('请输入你的志业领域（如"自由写作者""架构师""全职妈妈"）：', vocData.field || '');
      if (f) { try { await api.put('/api/vocation/field', { field: f }); loadVocation(); } catch (e) { console.error(e); } }
    });
    document.getElementById('voc-new-project')?.addEventListener('click', async function () {
      var t = prompt('项目名称：'); if (!t) return;
      var d = prompt('项目描述（可选）：') || '';
      try { await api.post('/api/vocation/projects', { title: t, description: d }); loadVocation(); } catch (e) { alert('创建失败: ' + (e.message || e)); }
    });
    document.getElementById('voc-add-skill')?.addEventListener('click', async function () {
      var n = prompt('技能名称：'); if (!n) return;
      var l = prompt('熟练度（beginner/intermediate/advanced/master）：', 'beginner') || 'beginner';
      try { await api.post('/api/vocation/skills', { name: n, level: l }); loadVocation(); } catch (e) { alert('添加失败'); }
    });'''

# Replace old vocation code with just the refresh listener
new_voc_block = '''    document.getElementById('voc-refresh')?.addEventListener('click', function () { loadVocation(); });'''

if old_voc_block in c:
    c = c.replace(old_voc_block, new_voc_block)
    print("3. Old vocation prompt/alert code removed", flush=True)
else:
    print("3. Old vocation block not found exactly. Trying alternative...", flush=True)
    # Try a more flexible approach
    prefix = "    async function openProjectDetail(pid) {"
    suffix = "      try { await api.post('/api/vocation/skills', { name: n, level: l }); loadVocation(); } catch (e) { alert('添加失败'); }\n    });"
    p1 = c.find(prefix)
    p2 = c.find(suffix)
    if p1 >= 0 and p2 >= 0:
        c = c[:p1] + new_voc_block + c[p2 + len(suffix):]
        print("3. Old vocation block removed (flexible approach)", flush=True)
    else:
        print(f"3. Could not find markers: p1={p1}, p2={p2}", flush=True)

# ================================================================
# 4. Remove old aesthetic inspire handler
# ================================================================
old_aes_block = '''    document.getElementById('aes-new-inspire')?.addEventListener('click', async function () {
      var c = prompt('记录你的灵感：'); if (!c) return;
      try { await api.post('/api/aesthetic/inspires', { content: c, type: 'inspire' }); loadAesthetic(); } catch (e) { alert('记录失败'); }
    });'''

new_aes_block = ''

if old_aes_block in c:
    c = c.replace(old_aes_block, new_aes_block)
    print("4. Old aesthetic inspire handler removed", flush=True)
else:
    print("4. Old aesthetic block not found!", flush=True)

# ================================================================
# 5. Remove broken override code (lines 3054-3068)
# The modal addEventListener calls are done below so we'll keep those
# but remove the broken removeEventListener attempts
# ================================================================
broken_override = '''    // Override old functions to use modals
    document.getElementById('voc-edit-field')?.removeEventListener('click', function(){});
    document.getElementById('voc-edit-field')?.addEventListener('click', function() { showEditFieldModal(); });

    document.getElementById('voc-new-project')?.removeEventListener('click', function(){});
    document.getElementById('voc-new-project')?.addEventListener('click', function() { showNewProjectModal(); });

    document.getElementById('voc-add-skill')?.removeEventListener('click', function(){});
    document.getElementById('voc-add-skill')?.addEventListener('click', function() { showNewSkillModal(); });

    document.getElementById('aes-new-inspire')?.removeEventListener('click', function(){});
    document.getElementById('aes-new-inspire')?.addEventListener('click', function() { showNewInspireModal(); });

    // Override the inline onclick functions
    window.openProjectDetail = function(pid) { showProjectDetailModal(pid); };'''

clean_override = '''    // Bind modal functions to buttons
    document.getElementById('voc-edit-field')?.addEventListener('click', function() { showEditFieldModal(); });
    document.getElementById('voc-new-project')?.addEventListener('click', function() { showNewProjectModal(); });
    document.getElementById('voc-add-skill')?.addEventListener('click', function() { showNewSkillModal(); });
    document.getElementById('aes-new-inspire')?.addEventListener('click', function() { showNewInspireModal(); });

    window.openProjectDetail = function(pid) { showProjectDetailModal(pid); };'''

if broken_override in c:
    c = c.replace(broken_override, clean_override)
    print("5. Broken override code cleaned up", flush=True)
else:
    print("5. Broken override block not found!", flush=True)

# ================================================================
# 6. Replace remaining alert() calls in metacognition functions
# ================================================================
# Replace alert in manualReflection
old_alert1 = "      } catch (e) { alert('生成失败: ' + (e.message || e)); }"
new_alert1 = "      } catch (e) { showToast('生成失败: ' + (e.message || e), 'error'); }"
if old_alert1 in c:
    c = c.replace(old_alert1, new_alert1)
    print("6a. Replaced alert in manualReflection", flush=True)
else:
    print("6a. manualReflection alert not found!", flush=True)

# Replace alert in manualChapterCheck
old_alert2 = "          alert('当前没有检测到需要更新章节的信号。');"
new_alert2 = "          showToast('当前没有检测到需要更新章节的信号。', 'info');"
if old_alert2 in c:
    c = c.replace(old_alert2, new_alert2)
    print("6b. Replaced alert in manualChapterCheck (no signal)", flush=True)
else:
    print("6b. chapter check alert1 not found!", flush=True)

old_alert3 = "      } catch (e) { alert('检查失败'); }"
new_alert3 = "      } catch (e) { showToast('检查失败', 'error'); }"
if old_alert3 in c:
    c = c.replace(old_alert3, new_alert3)
    print("6c. Replaced alert in manualChapterCheck (catch)", flush=True)
else:
    print("6c. chapter check alert2 not found!", flush=True)

# Replace alert in acceptChapter
old_alert4 = "      } catch (e) { alert('保存失败'); }"
new_alert4 = "      } catch (e) { showToast('保存失败', 'error'); }"
if old_alert4 in c:
    c = c.replace(old_alert4, new_alert4)
    print("6d. Replaced alert in acceptChapter", flush=True)
else:
    print("6d. acceptChapter alert not found!", flush=True)

# ================================================================
# 7. Add showToast function if not present
# ================================================================
toast_css = '''    /* Toast notification */
    .toast-container { position:fixed; top:20px; right:20px; z-index:3000; display:flex; flex-direction:column; gap:8px; }
    .toast { padding:12px 20px; border-radius:10px; color:white; font-size:14px; font-family:inherit; box-shadow:0 4px 16px rgba(0,0,0,0.15); animation:slideRight .3s ease; max-width:360px; }
    .toast.error { background:#9d8189; }
    .toast.info { background:#6c7a89; }
    .toast.success { background:#7a9d7e; }
    @keyframes slideRight { from { transform:translateX(100%); opacity:0; } to { transform:translateX(0); opacity:1; } }
'''

toast_html = '\n  <div id="toast-container" class="toast-container"></div>\n'

toast_js = '''
    function showToast(msg, type) {
      type = type || 'info';
      var container = document.getElementById('toast-container');
      if (!container) { container = document.createElement('div'); container.id = 'toast-container'; container.className = 'toast-container'; document.body.appendChild(container); }
      var el = document.createElement('div');
      el.className = 'toast ' + type;
      el.textContent = msg;
      container.appendChild(el);
      setTimeout(function() { el.style.opacity = '0'; el.style.transition = 'opacity .3s'; setTimeout(function() { el.remove(); }, 300); }, 3500);
    }
'''

# Add CSS
style_end = '\n  </style>'
if style_end in c:
    c = c.replace(style_end, toast_css + style_end)
    print("7a. Toast CSS added", flush=True)
else:
    print("7a. Style end not found!", flush=True)

# Add HTML container before </body>
body_end = '\n</body>'
if body_end in c:
    c = c.replace(body_end, toast_html + body_end)
    print("7b. Toast container HTML added", flush=True)
else:
    print("7b. Body end not found!", flush=True)

# Add JS function - find a good spot (before the metacognition section)
js_marker = '    // ===== 元认知层 ====='
if js_marker in c:
    c = c.replace(js_marker, toast_js + '\n' + js_marker)
    print("7c. Toast JS added", flush=True)
else:
    print("7c. JS marker not found!", flush=True)

# ================================================================
# Write result
# ================================================================
with open(html_path, 'w', encoding='utf-8') as f:
    f.write(c)

print(f"\nAfter: {len(c)} chars", flush=True)
print("\nAll fixes applied!", flush=True)
