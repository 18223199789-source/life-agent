# -*- coding: utf-8 -*-
import sys, io
sys.stdout = io.TextIOWrapper(sys.stdout.buffer, encoding='utf-8')

src = r'd:\AI项目\life-agent\new\static\index.html'
with open(src, 'r', encoding='utf-8') as f:
    c = f.read()

changes = 0

# ================================================================
# PART 1: Add modal HTML at end of body (before </body>)
# ================================================================
old_body_end = '\n</body>'

modal_html = '''
  <!-- 通用模态弹窗 -->
  <div id="modal-overlay" class="modal-overlay hidden">
    <div class="modal-panel" id="modal-panel">
      <div class="modal-header">
        <div class="modal-title" id="modal-title">标题</div>
        <button class="modal-close-btn" onclick="closeModal()">\u2715</button>
      </div>
      <div class="modal-body" id="modal-body"></div>
      <div class="modal-footer" id="modal-footer"></div>
    </div>
  </div>

  <!-- 映照阅读模态 -->
  <div id="reflection-overlay" class="modal-overlay hidden">
    <div class="modal-panel reflection-panel">
      <div class="modal-header">
        <div class="modal-title" id="reflection-title">映照</div>
        <button class="modal-close-btn" onclick="closeReflection()">\u2715</button>
      </div>
      <div class="modal-body" id="reflection-body" style="white-space:pre-wrap;line-height:2;font-size:16px;"></div>
      <div class="modal-footer" style="display:flex;gap:10px;justify-content:center;">
        <button onclick="feedbackReflection(\'useful\')">\U0001f44d 有用</button>
        <button onclick="feedbackReflection(\'inaccurate\')">\U0001f937 不太准</button>
        <button onclick="closeReflection()">关闭</button>
      </div>
    </div>
  </div>

</body>'''

if old_body_end in c:
    c = c.replace(old_body_end, modal_html)
    changes += 1
    print("Part 1: Modal HTML added", flush=True)

# ================================================================
# PART 2: Add modal CSS before </style>
# ================================================================
old_style_end = '  </style>'

modal_css = '''
    /* ===== 通用模态弹窗 ===== */
    .modal-overlay { position:fixed; top:0; left:0; width:100%; height:100%; background:rgba(0,0,0,0.45); z-index:2000; display:flex; justify-content:center; align-items:center; animation:fadeIn .25s; }
    .modal-overlay.hidden { display:none; }
    .modal-panel { background:var(--card); border-radius:16px; padding:0; width:480px; max-width:90vw; max-height:80vh; overflow-y:auto; box-shadow:0 16px 40px rgba(0,0,0,0.2); animation:slideDown .3s ease; display:flex; flex-direction:column; }
    .modal-header { display:flex; justify-content:space-between; align-items:center; padding:20px 24px 16px; border-bottom:1px solid var(--border); }
    .modal-title { font-size:18px; font-weight:700; color:var(--accent); }
    .modal-close-btn { background:none; color:var(--muted); font-size:20px; padding:4px 10px; border-radius:50%; cursor:pointer; transition:all .2s; }
    .modal-close-btn:hover { background:rgba(0,0,0,0.05); color:var(--text); }
    .modal-body { padding:20px 24px; flex:1; overflow-y:auto; }
    .modal-body label { display:block; font-size:13px; color:var(--muted); margin-bottom:6px; font-weight:600; }
    .modal-body input, .modal-body select, .modal-body textarea { width:100%; padding:10px 14px; border:1px solid var(--border); border-radius:10px; font-size:15px; font-family:inherit; background:var(--bg); color:var(--text); margin-bottom:14px; }
    .modal-body textarea { min-height:80px; resize:vertical; }
    .modal-footer { padding:16px 24px 20px; border-top:1px solid var(--border); display:flex; justify-content:flex-end; gap:10px; }
    .modal-footer button { font-size:14px; padding:10px 22px; border-radius:10px; }
    .modal-footer button.cancel-btn { background:transparent; color:var(--text); border:1px solid var(--border); }
    .modal-footer button.cancel-btn:hover { background:rgba(0,0,0,0.04); }
    .reflection-panel { width:600px; max-width:92vw; }
    .section-divider { border:none; border-top:1px solid var(--border); margin:20px 0; }
'''

idx = c.rfind(old_style_end)
if idx > 0:
    c = c[:idx] + modal_css + '\n' + c[idx:]
    changes += 1
    print("Part 2: Modal CSS added", flush=True)

# ================================================================
# PART 3: Add metacognition HTML sections (today prompt + growth history)
# ================================================================
# Add reflection prompt to tab-today (before chat-box)
old_chat_box = '<div id="chat-box" class="chat-box">'
new_today = '<div id="reflection-today-bar" class="reflection-today-bar hidden"></div>\n        <div id="chat-box" class="chat-box">'

if old_chat_box in c:
    c = c.replace(old_chat_box, new_today)
    changes += 1
    print("Part 3a: Today reflection bar added", flush=True)

# Add metacognition section to tab-settings
old_settings_end = '<div id="settings-status" style="font-size:13px;color:var(--muted);margin-top:8px;"></div>'
if old_settings_end in c:
    new_settings = old_settings_end + '''
        <hr class="section-divider">
        <h3 style="color:var(--accent);margin-bottom:16px;">\U0001f9e0 元认知层</h3>
        <div style="display:flex;flex-direction:column;gap:12px;" id="meta-settings">
          <label style="display:flex;align-items:center;gap:10px;font-size:14px;cursor:pointer;">
            <input type="checkbox" id="meta-weekly" checked onchange="saveMetaSettings()"> \u6bcf\u5468\u4e03\u66dc\u5c0f\u8bb0
          </label>
          <label style="display:flex;align-items:center;gap:10px;font-size:14px;cursor:pointer;">
            <input type="checkbox" id="meta-monthly" checked onchange="saveMetaSettings()"> \u6bcf\u6708\u6620\u7167
          </label>
          <label style="display:flex;align-items:center;gap:10px;font-size:14px;cursor:pointer;">
            <input type="checkbox" id="meta-annual" checked onchange="saveMetaSettings()"> \u5e74\u5ea6\u4eba\u751f\u4fe1
          </label>
          <label style="display:flex;align-items:center;gap:10px;font-size:14px;cursor:pointer;">
            <input type="checkbox" id="meta-values" checked onchange="saveMetaSettings()"> \u4ef7\u503c\u89c2\u6f02\u79fb\u68c0\u6d4b
          </label>
          <label style="display:flex;align-items:center;gap:10px;font-size:14px;cursor:pointer;">
            <input type="checkbox" id="meta-chapter" checked onchange="saveMetaSettings()"> \u4eba\u751f\u7ae0\u8282\u81ea\u52a8\u547d\u540d
          </label>
          <button onclick="manualGenerateReflection()" style="margin-top:8px;">\u624b\u52a8\u751f\u6210\u6620\u7167</button>
        </div>'''
    c = c.replace(old_settings_end, new_settings)
    changes += 1
    print("Part 3b: Metacognition settings added", flush=True)

# Add sub-view to tab-growth for past reflections
old_growth_end = '<div id="growth-recent"></div>'
if old_growth_end in c:
    # Found growth tab - let me check
    pass

# Instead, find tab-growth closing </section>
old_growth_close = '    <!-- ===== Growth ====='
idx_g = c.find('id="tab-growth"')
idx_ge = c.find('</section>', idx_g)
if idx_g > 0 and idx_ge > 0:
    # Add before closing </section>
    growth_add = '''
    <div id="growth-reflections" style="margin-top:30px;">
      <div style="font-weight:600;margin-bottom:16px;color:var(--accent);font-size:16px;">\U0001f4dc 过去映照</div>
      <div id="reflections-list" style="display:flex;flex-direction:column;gap:12px;"></div>
    </div>
    <div id="growth-chapters" style="margin-top:30px;">
      <div style="font-weight:600;margin-bottom:16px;color:var(--accent);font-size:16px;">\U0001f4d6 人生章节</div>
      <div id="chapters-list" style="display:flex;flex-direction:column;gap:12px;"></div>
    </div>
'''
    c = c[:idx_ge] + growth_add + c[idx_ge:]
    changes += 1
    print("Part 3c: Growth reflections added", flush=True)

# Save intermediate
with open(src, 'w', encoding='utf-8') as f:
    f.write(c)
print(f"Phase 1-3 done: {len(c)} chars, {changes} changes", flush=True)
