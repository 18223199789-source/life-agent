# -*- coding: utf-8 -*-
import sys, io
sys.stdout = io.TextIOWrapper(sys.stdout.buffer, encoding='utf-8')

src = r'd:\AI项目\life-agent\new\static\index.html'
with open(src, 'r', encoding='utf-8') as f:
    c = f.read()

changes = 0

# ============================================================
# FIX: Add metacognition settings in tab-settings
# Find the closing </section> of tab-settings
# ============================================================
idx = c.find('id="tab-settings"')
idx2 = c.find('</section>', idx)

if idx2 > 0:
    meta_settings = '''
        <hr class="section-divider">
        <h3 style="color:var(--accent);margin-bottom:16px;">\U0001f9e0 元认知层</h3>
        <div style="display:flex;flex-direction:column;gap:12px;" id="meta-settings">
          <label style="display:flex;align-items:center;gap:10px;font-size:14px;cursor:pointer;">
            <input type="checkbox" id="meta-weekly" checked onchange="saveMetaSettings()"> 每周七曜小记
          </label>
          <label style="display:flex;align-items:center;gap:10px;font-size:14px;cursor:pointer;">
            <input type="checkbox" id="meta-monthly" checked onchange="saveMetaSettings()"> 每月映照
          </label>
          <label style="display:flex;align-items:center;gap:10px;font-size:14px;cursor:pointer;">
            <input type="checkbox" id="meta-annual" checked onchange="saveMetaSettings()"> 年度人生信
          </label>
          <label style="display:flex;align-items:center;gap:10px;font-size:14px;cursor:pointer;">
            <input type="checkbox" id="meta-values" checked onchange="saveMetaSettings()"> 价值观漂移检测
          </label>
          <label style="display:flex;align-items:center;gap:10px;font-size:14px;cursor:pointer;">
            <input type="checkbox" id="meta-chapter" checked onchange="saveMetaSettings()"> 人生章节自动命名
          </label>
          <button onclick="manualReflection()" style="margin-top:8px;">手动生成月度映照</button>
          <button onclick="manualChapterCheck()" style="margin-top:4px;">检查人生章节</button>
        </div>
'''
    c = c[:idx2] + meta_settings + '\n' + c[idx2:]
    changes += 1
    print("Metacognition settings added", flush=True)

# ============================================================
# Replace all prompt()/alert() with modal calls
# Also add all JS for modal + metacognition
# ============================================================

# Find the JS section and add all new functions
# Look for the end of the script
old_script_end = '\n  </script>\n</body>\n</html>'

all_new_js = r'''
    // ===== 通用模态弹窗 =====
    let modalCallback = null;

    function openModal(title, bodyHtml, footerHtml, onConfirm) {
      document.getElementById('modal-title').textContent = title;
      document.getElementById('modal-body').innerHTML = bodyHtml;
      document.getElementById('modal-footer').innerHTML = footerHtml || '<button class="cancel-btn" onclick="closeModal()">取消</button><button id="modal-confirm-btn" onclick="confirmModal()">确认</button>';
      document.getElementById('modal-overlay').classList.remove('hidden');
      modalCallback = onConfirm || null;
      document.getElementById('modal-confirm-btn')?.focus();
    }

    function closeModal() {
      document.getElementById('modal-overlay').classList.add('hidden');
      modalCallback = null;
    }

    function confirmModal() {
      if (modalCallback) modalCallback();
      closeModal();
    }

    document.getElementById('modal-overlay')?.addEventListener('click', function(e) {
      if (e.target === document.getElementById('modal-overlay')) closeModal();
    });

    // ===== 志业板块模态弹窗 =====
    function showEditFieldModal() {
      var currentField = document.getElementById('voc-field-name')?.textContent || '';
      if (currentField === '\u2014') currentField = '';
      var currentDesc = (document.getElementById('voc-field-desc')?.textContent || '').replace('在对话中告诉我你的志业领域，或者让我从你的日常记录中发现它', '');
      var body = '<label>志业领域</label><input id="modal-field-input" value="' + currentField + '" placeholder="如：自由写作者、架构师、全职妈妈">'
        + '<label>描述（可选）</label><textarea id="modal-field-desc" placeholder="简短描述你的志业">' + currentDesc + '</textarea>';
      openModal('编辑志业领域', body, null, async function() {
        var f = document.getElementById('modal-field-input').value.trim();
        var d = document.getElementById('modal-field-desc').value.trim();
        if (!f) return;
        try { await api.put('/api/vocation/field', { field: f, field_desc: d }); loadVocation(); } catch (e) { console.error(e); }
      });
    }

    function showNewProjectModal() {
      var body = '<label>项目名称</label><input id="modal-proj-title" placeholder="如：写一本小说、准备晋升答辩">'
        + '<label>描述（可选）</label><textarea id="modal-proj-desc" placeholder="项目描述"></textarea>';
      openModal('新建项目', body, null, async function() {
        var t = document.getElementById('modal-proj-title').value.trim();
        if (!t) return;
        var d = document.getElementById('modal-proj-desc').value.trim();
        try { await api.post('/api/vocation/projects', { title: t, description: d }); loadVocation(); } catch (e) { alert('创建失败: ' + (e.message || e)); }
      });
    }

    function showNewSkillModal() {
      var body = '<label>技能名称</label><input id="modal-skill-name" placeholder="如：Python、剪辑、写作">'
        + '<label>熟练度</label><select id="modal-skill-level"><option value="beginner">新手</option><option value="intermediate" selected>熟练</option><option value="advanced">进阶</option><option value="master">精通</option></select>';
      openModal('添加技能', body, null, async function() {
        var n = document.getElementById('modal-skill-name').value.trim();
        if (!n) return;
        var l = document.getElementById('modal-skill-level').value;
        try { await api.post('/api/vocation/skills', { name: n, level: l }); loadVocation(); } catch (e) { alert('添加失败'); }
      });
    }

    function showProjectDetailModal(pid) {
      var p = vocData.projects.find(function(x) { return x.id == pid; });
      if (!p) return;
      var pct = p.total_milestones > 0 ? Math.round((p.done_milestones || 0) / p.total_milestones * 100) : 0;
      var statusText = p.status === 'active' ? '\U0001f7e2 进行中' : p.status === 'completed' ? '\u2705 已完成' : '\u23f8\ufe0f 暂停';
      var body = '<div style="font-size:14px;"><div style="margin-bottom:8px;"><strong>状态:</strong> ' + statusText + '</div>'
        + '<div style="margin-bottom:8px;"><strong>描述:</strong> ' + (p.description || '暂无') + '</div>'
        + '<div style="margin-bottom:8px;"><strong>里程碑:</strong> ' + (p.done_milestones || 0) + '/' + (p.milestone_count || 0) + '</div>'
        + '<div class="voc-project-bar" style="margin-top:8px;"><div class="voc-project-fill" style="width:' + pct + '%"></div></div></div>';
      openModal(p.title, body, '<button class="cancel-btn" onclick="closeModal()">关闭</button>', null);
    }

    // ===== 审美板块模态弹窗 =====
    function showNewInspireModal() {
      var body = '<label>灵感内容</label><textarea id="modal-inspire-content" placeholder="记录下你的灵感..."></textarea>';
      openModal('记录灵感', body, null, async function() {
        var c = document.getElementById('modal-inspire-content').value.trim();
        if (!c) return;
        try { await api.post('/api/aesthetic/inspires', { content: c, item_type: 'inspire' }); loadAesthetic(); } catch (e) { alert('记录失败'); }
      });
    }

    // Override old functions to use modals
    document.getElementById('voc-edit-field')?.removeEventListener('click', function(){});
    document.getElementById('voc-edit-field')?.addEventListener('click', function() { showEditFieldModal(); });

    document.getElementById('voc-new-project')?.removeEventListener('click', function(){});
    document.getElementById('voc-new-project')?.addEventListener('click', function() { showNewProjectModal(); });

    document.getElementById('voc-add-skill')?.removeEventListener('click', function(){});
    document.getElementById('voc-add-skill')?.addEventListener('click', function() { showNewSkillModal(); });

    document.getElementById('aes-new-inspire')?.removeEventListener('click', function(){});
    document.getElementById('aes-new-inspire')?.addEventListener('click', function() { showNewInspireModal(); });

    // Override the inline onclick functions
    window.openProjectDetail = function(pid) { showProjectDetailModal(pid); };

    // ===== 元认知层 =====
    let metaConfig = { weekly: true, monthly: true, annual: true, values: true, chapter: true };
    let currentReflection = null;

    async function loadMetaConfig() {
      try {
        var resp = await api.get('/api/meta/config');
        if (resp && Object.keys(resp).length) metaConfig = resp;
        document.getElementById('meta-weekly').checked = metaConfig.weekly !== false;
        document.getElementById('meta-monthly').checked = metaConfig.monthly !== false;
        document.getElementById('meta-annual').checked = metaConfig.annual !== false;
        document.getElementById('meta-values').checked = metaConfig.values !== false;
        document.getElementById('meta-chapter').checked = metaConfig.chapter !== false;
      } catch (e) { console.error('loadMetaConfig:', e); }
    }

    async function saveMetaSettings() {
      metaConfig = {
        weekly: document.getElementById('meta-weekly')?.checked !== false,
        monthly: document.getElementById('meta-monthly')?.checked !== false,
        annual: document.getElementById('meta-annual')?.checked !== false,
        values: document.getElementById('meta-values')?.checked !== false,
        chapter: document.getElementById('meta-chapter')?.checked !== false
      };
      try { await api.put('/api/meta/config', metaConfig); } catch (e) { console.error(e); }
    }

    async function loadReflectionPrompt() {
      try {
        var resp = await api.get('/api/meta/latest');
        if (!resp || !resp.length) { document.getElementById('reflection-today-bar').classList.add('hidden'); return; }
        var r = resp[0];
        var bar = document.getElementById('reflection-today-bar');
        bar.classList.remove('hidden');
        bar.innerHTML = '<div style="display:flex;justify-content:space-between;align-items:center;cursor:pointer;" onclick="openReflection(' + r.id + ')">'
          + '<span>\U0001f4dc <strong>' + r.title + '</strong> \u5df2\u751f\u6210\uff0c\u70b9\u51fb\u9605\u8bfb</span>'
          + '<span style="font-size:12px;color:var(--muted);">' + (r.created_at || '').substring(0, 10) + '</span></div>';
      } catch (e) { console.error(e); }
    }

    async function openReflection(id) {
      try {
        var resp = await api.get('/api/meta/reflections/' + id);
        if (!resp) return;
        currentReflection = resp;
        document.getElementById('reflection-title').textContent = resp.title || '映照';
        document.getElementById('reflection-body').textContent = resp.content || '';
        document.getElementById('reflection-overlay').classList.remove('hidden');
      } catch (e) { console.error(e); }
    }

    function closeReflection() {
      document.getElementById('reflection-overlay').classList.add('hidden');
    }

    async function feedbackReflection(type) {
      if (!currentReflection) { closeReflection(); return; }
      try {
        await api.post('/api/meta/reflections/' + currentReflection.id + '/feedback', { feedback: type });
        if (type === 'useful') {
          document.getElementById('reflection-body').textContent += '\n\n\u2014\u2014 \u611f\u8c22\u4f60\u7684\u53cd\u9988\uff0c\u6211\u4f1a\u7ee7\u7eed\u52aa\u529b\u3002';
        }
        setTimeout(closeReflection, 1500);
      } catch (e) { closeReflection(); }
    }

    document.getElementById('reflection-overlay')?.addEventListener('click', function(e) {
      if (e.target === document.getElementById('reflection-overlay')) closeReflection();
    });

    async function loadReflectionsHistory() {
      try {
        var resp = await api.get('/api/meta/reflections?limit=20');
        var box = document.getElementById('reflections-list');
        if (!box) return;
        if (!resp || !resp.length) { box.innerHTML = '<div style="color:var(--muted);">暂无映照记录</div>'; return; }
        box.innerHTML = resp.map(function(r) {
          var icon = r.type === 'weekly' ? '\U0001f4c5' : r.type === 'monthly' ? '\U0001f31f' : '\U0001f4c4';
          return '<div style="background:var(--card);border-radius:10px;padding:14px;border:1px solid var(--border);cursor:pointer;" onclick="openReflection(' + r.id + ')">'
            + '<div style="display:flex;justify-content:space-between;"><span>' + icon + ' ' + r.title + '</span><span style="font-size:12px;color:var(--muted);">' + (r.created_at || '').substring(0, 10) + '</span></div></div>';
        }).join('');
      } catch (e) { console.error(e); }
    }

    async function loadChaptersHistory() {
      try {
        var resp = await api.get('/api/meta/chapters');
        var box = document.getElementById('chapters-list');
        if (!box) return;
        if (!resp || !resp.length) { box.innerHTML = '<div style="color:var(--muted);">暂无章节记录</div>'; return; }
        box.innerHTML = resp.map(function(ch) {
          return '<div style="background:var(--card);border-radius:10px;padding:14px;border:1px solid var(--border);">'
            + '<div style="display:flex;justify-content:space-between;align-items:center;">'
            + '<div><div style="font-weight:600;">\U0001f4d6 ' + (ch.title || '未命名') + '</div><div style="font-size:13px;color:var(--muted);">' + (ch.reason || '') + '</div></div>'
            + '<span style="font-size:12px;color:var(--muted);">' + (ch.start_date || '') + '</span></div></div>';
        }).join('');
      } catch (e) { console.error(e); }
    }

    // Manual triggers
    async function manualReflection() {
      try {
        var resp = await api.post('/api/meta/generate', { type: 'monthly' });
        if (resp && resp.id) {
          openReflection(resp.id);
          loadReflectionPrompt();
          loadReflectionsHistory();
        }
      } catch (e) { alert('生成失败: ' + (e.message || e)); }
    }

    async function manualChapterCheck() {
      try {
        var resp = await api.post('/api/meta/check-chapter');
        if (resp && resp.suggestion) {
          var body = '<p style="font-size:15px;line-height:1.8;">' + resp.suggestion + '</p>'
            + '<div style="margin-top:16px;"><label>章节名称</label><input id="modal-chapter-name" value="' + (resp.proposed_name || '') + '" placeholder="输入章节名..."></div>';
          openModal('人生章节建议', body, '<button class="cancel-btn" onclick="closeModal()">拒绝</button><button onclick="acceptChapter()">接受</button>', null);
          window._pendingChapter = resp;
        } else {
          alert('当前没有检测到需要更新章节的信号。');
        }
      } catch (e) { alert('检查失败'); }
    }

    window.acceptChapter = async function() {
      var name = document.getElementById('modal-chapter-name')?.value || window._pendingChapter?.proposed_name || '';
      try {
        await api.post('/api/meta/chapters', { title: name, reason: window._pendingChapter?.reason || '' });
        closeModal();
        loadChaptersHistory();
      } catch (e) { alert('保存失败'); }
    };

    // Enhance switchTab to load growth history
    var origSwitchTab = switchTab;
    switchTab = function(tabName) {
      origSwitchTab(tabName);
      if (tabName === 'growth') {
        loadReflectionsHistory();
        loadChaptersHistory();
      }
      if (tabName === 'settings') {
        loadMetaConfig();
      }
      if (tabName === 'today') {
        loadReflectionPrompt();
      }
    };

    // Load on startup
    setTimeout(function() {
      if (document.getElementById('tab-today')?.classList.contains('active')) {
        loadReflectionPrompt();
      }
    }, 2000);

  </script>
</body>
</html>'''

if old_script_end in c:
    c = c.replace(old_script_end, all_new_js)
    changes += 1
    print("All JS added: modals + metacognition", flush=True)
else:
    # Try alternative
    idx_end = c.rfind('</script>')
    if idx_end > 0:
        c = c[:idx_end] + all_new_js
        changes += 1
        print("All JS added (alt method)", flush=True)

with open(src, 'w', encoding='utf-8') as f:
    f.write(c)

print(f"Phase 2 done: {len(c)} chars, {changes} changes", flush=True)
