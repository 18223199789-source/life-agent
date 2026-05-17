// ==================== SETTINGS STATE ====================
var settingsState = {
  personalities: [],
  activePid: 'xiaowu',
  activeMeta: null  // {name, description} of active personality
};

// ==================== RENDER ====================
function renderSettings() {
  var sc = document.getElementById('settings-content');
  if (!sc) return;

  var h = '';

  // ── 对话人格 ──
  h += '<div class="set-group"><div class="set-group-title">对话人格</div>';
  h += '<div id="personality-selector" style="position:relative">';
  h += '<div id="personality-current" class="personality-current" onclick="togglePersonalityList()">';
  h += '<span id="personality-current-name">加载中…</span>';
  h += '<span id="personality-current-chevron" class="personality-chevron">▾</span>';
  h += '</div>';
  h += '<div id="personality-dropdown" class="personality-dropdown hidden"></div>';
  h += '</div>';
  h += '<div style="margin-top:8px;display:flex;gap:6px;flex-wrap:wrap">';
  h += '<button class="cta-btn sm" id="btn-create-personality">+ 创建</button>';
  h += '<button class="cta-btn sm" id="btn-edit-personality">编辑当前</button>';
  h += '<button class="cta-btn sm" id="btn-delete-personality" style="background:var(--rose);color:#fff">删除当前</button>';
  h += '</div>';
  h += '<div id="personality-editor" style="display:none;margin-top:8px"></div>';
  h += '</div>';

  // ── 头像 + 名字 ──
  h += '<div class="set-group"><div class="set-group-title">小悟</div>';
  h += '<div style="display:flex;align-items:center;gap:10px">';
  h += '<div class="set-avatar" id="settings-avatar" title="点击更换形象">';
  var av = localStorage.getItem('la_avatar') || '';
  if (av) { h += '<img src="' + av + '" alt="小悟">'; }
  else { h += '<div class="set-avatar-placeholder">✨</div>'; }
  h += '</div>';
  h += '<div style="flex:1">';
  h += '<div style="font-size:10px;color:var(--ink-faint);margin-bottom:2px">名字</div>';
  h += '<input class="set-input" id="set-char-name" value="' + escapeHtml(localStorage.getItem('la_char_name') || '小悟') + '" style="width:100%">';
  h += '<button class="cta-btn sm" id="btn-save-name" style="margin-top:4px">保存名字</button>';
  h += '</div></div></div>';

  // ── 外观 ──
  h += '<div class="set-group"><div class="set-group-title">外观</div>';
  var cur = document.documentElement.getAttribute('data-theme') || 'dark';
  h += '<select class="set-select" id="theme-select">';
  h += '<option value="dark"' + (cur === 'dark' ? ' selected' : '') + '>暗色</option>';
  h += '<option value="light"' + (cur === 'light' ? ' selected' : '') + '>亮色</option>';
  h += '</select></div>';

  // ── LLM 配置 ──
  h += '<div class="set-group"><div class="set-group-title">LLM 配置</div>';
  h += '<select class="set-select" id="llm-provider">';
  h += '<option value="deepseek">DeepSeek</option><option value="dashscope">通义千问</option><option value="moonshot">Kimi</option><option value="openai">OpenAI</option></select>';
  h += '<input class="set-input" id="llm-key" type="password" placeholder="sk-..." style="margin-top:6px;width:100%">';
  h += '<div class="set-hint">密钥仅存储在本地数据库中</div>';
  h += '<button class="cta-btn" id="btn-save-llm" style="margin-top:6px">保存</button><span id="llm-status"></span></div>';

  // ── 记忆总结 ──
  h += '<div class="set-group"><div class="set-group-title">记忆总结</div>';
  h += buildMemConfigSettings();
  h += '<button class="cta-btn" id="btn-save-mem" style="margin-top:8px">保存</button></div>';

  // ── 数据 ──
  h += '<div class="set-group"><div class="set-group-title">数据</div>';
  h += '<button class="cta-btn" id="btn-export">导出 JSON</button>';
  h += '<button class="cta-btn" id="btn-import" style="margin-left:8px">导入 JSON</button>';
  h += '<input type="file" id="import-file" style="display:none" accept=".json"></div>';

  // ── 账户 ──
  h += '<div class="set-group"><div class="set-group-title">账户</div>';
  h += '<button class="cta-btn" id="btn-logout" style="background:var(--rose);color:#fff">退出登录</button></div>';

  sc.innerHTML = h;

  // bind events after DOM is ready
  bindSettingsEvents();
  // load data async
  loadSettingsData();
}

// ==================== EVENT BINDING ====================
function bindSettingsEvents() {
  var el;
  // Theme select
  el = document.getElementById('theme-select');
  if (el) el.onchange = function () { changeTheme(this.value); };

  // Avatar click → trigger file input
  el = document.getElementById('settings-avatar');
  if (el) el.onclick = function () {
    var f = document.getElementById('avatar-upload-char');
    if (f) f.click();
  };

  // Save name
  el = document.getElementById('btn-save-name');
  if (el) el.onclick = saveCharName;

  // LLM save
  el = document.getElementById('btn-save-llm');
  if (el) el.onclick = saveLLMSettings;

  // Memory config save
  el = document.getElementById('btn-save-mem');
  if (el) el.onclick = saveMemConfigNow;

  // Export / Import
  el = document.getElementById('btn-export');
  if (el) el.onclick = exportData;
  el = document.getElementById('btn-import');
  if (el) el.onclick = function () { document.getElementById('import-file').click(); };
  el = document.getElementById('import-file');
  if (el) el.onchange = function () { importData(this); };

  // Logout
  el = document.getElementById('btn-logout');
  if (el) el.onclick = logout;

  // Personality buttons — bind to the list container
  el = document.getElementById('btn-create-personality');
  if (el) el.onclick = showCreatePersonality;
  el = document.getElementById('btn-edit-personality');
  if (el) el.onclick = editCurrentPersonality;
  el = document.getElementById('btn-delete-personality');
  if (el) el.onclick = deleteCurrentPersonality;
}

// ==================== DATA LOADING ====================
var _settingsLoadAttempts = 0;

async function loadSettingsData() {
  _settingsLoadAttempts++;
  var loadId = _settingsLoadAttempts;
  var hadError = false;

  // Load personalities
  try {
    var list = await get('/api/personalities');
    if (list && Array.isArray(list)) {
      settingsState.personalities = list;
    } else {
      console.error('[settings] personalities response not an array:', typeof list);
      hadError = true;
    }
  } catch (e) {
    console.error('[settings] Failed to load personalities:', e.message || e);
    hadError = true;
  }

  // Load active personality
  try {
    var active = await get('/api/personality/active');
    settingsState.activePid = (active && active.active_id) || 'xiaowu';
  } catch (e) {
    console.error('[settings] Failed to load active personality:', e.message || e);
    hadError = true;
  }

  // Load LLM config
  try {
    var llm = await get('/api/user/llm_config');
    var prov = document.getElementById('llm-provider');
    var key = document.getElementById('llm-key');
    if (prov && llm) prov.value = llm.provider || 'deepseek';
    if (key && llm) key.value = llm.api_key || '';
  } catch (e) { /* LLM config is optional */ }

  // Load memory config
  try {
    var mem = await get('/api/memory/config');
    if (mem && mem.mode) {
      var ms = document.getElementById('mem-mode');
      var mu = document.getElementById('mem-unit');
      if (ms) ms.value = mem.mode;
      if (mu) mu.value = mem.unit_duration_minutes || 1440;
    }
  } catch (e) { /* memory config is optional */ }

  // Only render if this is still the latest load attempt (prevent stale renders)
  if (loadId === _settingsLoadAttempts) {
    renderPersonalityList(hadError);
  }
}

// ==================== PERSONALITY RENDERING ====================
var _personalityListOpen = false;

function togglePersonalityList() {
  var dd = document.getElementById('personality-dropdown');
  var chev = document.getElementById('personality-current-chevron');
  if (!dd) return;
  _personalityListOpen = !_personalityListOpen;
  if (_personalityListOpen) {
    dd.classList.remove('hidden');
    if (chev) chev.textContent = '▴';
    // close on outside click
    setTimeout(function () {
      document.addEventListener('click', _closePersonalityOnOutside);
    }, 50);
  } else {
    dd.classList.add('hidden');
    if (chev) chev.textContent = '▾';
    document.removeEventListener('click', _closePersonalityOnOutside);
  }
}

function _closePersonalityOnOutside(e) {
  var sel = document.getElementById('personality-selector');
  if (sel && !sel.contains(e.target)) {
    var dd = document.getElementById('personality-dropdown');
    var chev = document.getElementById('personality-current-chevron');
    if (dd) dd.classList.add('hidden');
    if (chev) chev.textContent = '▾';
    _personalityListOpen = false;
    document.removeEventListener('click', _closePersonalityOnOutside);
  }
}

function renderPersonalityList(hadError) {
  var currentNameEl = document.getElementById('personality-current-name');
  var ddEl = document.getElementById('personality-dropdown');
  if (!currentNameEl || !ddEl) return;

  var list = settingsState.personalities || [];
  var activeId = settingsState.activePid;

  if (list.length === 0) {
    currentNameEl.textContent = hadError ? '加载失败，点此重试' : '暂无可用人格';
    currentNameEl.style.color = hadError ? 'var(--rose)' : 'var(--ink-muted)';
    var curEl = document.getElementById('personality-current');
    if (curEl && hadError) curEl.onclick = function () { loadSettingsData(); };
    ddEl.innerHTML = '';
    ddEl.classList.add('hidden');
    return;
  }

  // Find active personality
  var activeName = '';
  for (var i = 0; i < list.length; i++) {
    if (list[i].id === activeId) {
      activeName = list[i].name;
      break;
    }
  }
  currentNameEl.textContent = activeName || list[0].name;
  currentNameEl.style.color = 'var(--amber)';

  // Build dropdown items
  var h = '';
  for (var j = 0; j < list.length; j++) {
    var p = list[j];
    var isActive = p.id === activeId;
    h += '<div class="personality-item' + (isActive ? ' active' : '') + '" data-pid="' + escapeHtml(p.id) + '">';
    h += '<span>' + escapeHtml(p.name) + '</span>';
    if (isActive) h += '<span class="personality-badge">当前</span>';
    h += '</div>';
  }
  ddEl.innerHTML = h;

  // Bind clicks
  var items = ddEl.querySelectorAll('.personality-item');
  for (var k = 0; k < items.length; k++) {
    items[k].onclick = function (e) {
      e.stopPropagation();
      var pid = this.getAttribute('data-pid');
      if (pid && pid !== settingsState.activePid) {
        switchPersonality(pid);
      }
      // close dropdown
      ddEl.classList.add('hidden');
      var chev = document.getElementById('personality-current-chevron');
      if (chev) chev.textContent = '▾';
      _personalityListOpen = false;
      document.removeEventListener('click', _closePersonalityOnOutside);
    };
  }
}

// ==================== PERSONALITY ACTIONS ====================
async function switchPersonality(pid) {
  if (!pid) return;
  try {
    await put('/api/personality/active', { personality_id: pid });
    settingsState.activePid = pid;
    renderPersonalityList();
    toast('人格已切换');
  } catch (e) { toast('切换失败'); }
}

async function editCurrentPersonality() {
  var pid = settingsState.activePid;
  if (!pid) { toast('没有选中的人格'); return; }
  try {
    var data = await get('/api/personalities/' + pid + '/files');
    var ed = document.getElementById('personality-editor');
    if (!ed) return;
    ed.style.display = '';
    ed.innerHTML = '<div style="border-top:1px solid var(--border-subtle);padding-top:10px">' +
      '<div class="set-row"><span class="set-label">名称</span><input class="set-input" id="edit-name" value="' + escapeHtml(data.manifest.name || '') + '"></div>' +
      '<div class="set-row"><span class="set-label">描述</span><input class="set-input" id="edit-desc" value="' + escapeHtml(data.manifest.description || '') + '"></div>' +
      '<div class="set-row"><span class="set-label">Prompt</span><textarea class="set-input" id="edit-prompt" style="height:120px;font-size:12px;font-family:monospace">' + escapeHtml(data.prompt || '') + '</textarea></div>' +
      '<div class="set-row"><span class="set-label">Examples</span><textarea class="set-input" id="edit-examples" style="height:80px;font-size:12px;font-family:monospace">' + escapeHtml(data.examples || '') + '</textarea></div>' +
      '<button class="cta-btn sm" id="btn-save-edit">保存修改</button>' +
      '<button class="cta-btn sm" id="btn-cancel-edit" style="margin-left:8px;background:transparent;border:1px solid var(--border-default);color:var(--ink-muted)">取消</button>' +
      '<span id="edit-status" style="margin-left:8px;font-size:11px"></span></div>';

    document.getElementById('btn-save-edit').onclick = function () { savePersonalityEdit(pid); };
    document.getElementById('btn-cancel-edit').onclick = function () {
      document.getElementById('personality-editor').style.display = 'none';
    };
  } catch (e) { toast('加载失败'); }
}

async function savePersonalityEdit(pid) {
  try {
    var data = {
      name: document.getElementById('edit-name').value.trim(),
      description: document.getElementById('edit-desc').value.trim(),
      prompt: document.getElementById('edit-prompt').value,
      examples: (document.getElementById('edit-examples') || {}).value || ''
    };
    await put('/api/personalities/' + pid + '/files', data);
    var st = document.getElementById('edit-status');
    if (st) st.textContent = '已保存';
    document.getElementById('personality-editor').style.display = 'none';
    toast('人格已更新');
    // Reload to refresh cached data
    try {
      var list = await get('/api/personalities');
      settingsState.personalities = list || [];
    } catch (e) { }
    renderPersonalityList();
  } catch (e) { toast('保存失败'); }
}

async function deleteCurrentPersonality() {
  var pid = settingsState.activePid;
  if (!pid) { toast('没有选中的人格'); return; }
  if (pid === 'xiaowu') { toast('不能删除默认人格'); return; }
  if (!confirm('确定删除人格「' + pid + '」？此操作不可恢复。')) return;
  try {
    await del('/api/personalities/' + pid);
    toast('已删除');
    // Reload
    try {
      var active = await get('/api/personality/active');
      settingsState.activePid = (active && active.active_id) || 'xiaowu';
      var list = await get('/api/personalities');
      settingsState.personalities = list || [];
    } catch (e) { }
    renderPersonalityList();
  } catch (e) { toast('删除失败'); }
}

function showCreatePersonality() {
  var name = prompt('新人格名称（如：老师、损友）：');
  if (!name) return;
  var pid = prompt('人格ID（英文，如：teacher）：');
  if (!pid) return;
  post('/api/personalities/create', { id: pid, name: name, description: '新人格' }).then(function () {
    toast('已创建');
    // Reload
    get('/api/personalities').then(function (list) {
      settingsState.personalities = list || [];
      renderPersonalityList();
    }).catch(function () { });
  }).catch(function () { toast('创建失败'); });
}

// ==================== LLM CONFIG ====================
async function saveLLMSettings() {
  var provider = document.getElementById('llm-provider').value;
  var key = document.getElementById('llm-key').value.trim();
  if (!key) { toast('请输入API Key'); return; }
  try {
    await fetch(apiBase + '/api/user/llm_config', {
      method: 'PUT',
      headers: { 'Authorization': 'Bearer ' + token, 'Content-Type': 'application/json' },
      body: JSON.stringify({ provider: provider, api_key: key, api_base: '' })
    });
    var st = document.getElementById('llm-status');
    if (st) { st.textContent = '已保存'; st.style.color = 'var(--green)'; }
    toast('LLM 配置已保存');
  } catch (e) { toast('保存失败'); }
}

// loadLLMConfigForm kept for backward compat (called from core.js line 432, 440)
function loadLLMConfigForm() {
  try {
    get('/api/user/llm_config').then(function (r) {
      var prov = document.getElementById('llm-provider');
      var key = document.getElementById('llm-key');
      if (prov) prov.value = r.provider || 'deepseek';
      if (key) key.value = r.api_key || '';
    }).catch(function () { });
  } catch (e) { }
}

// ==================== MEMORY CONFIG ====================
function buildMemConfigSettings() {
  return '<div class="set-row"><span class="set-label">总结模式</span>' +
    '<select class="set-select" id="mem-mode">' +
    '<option value="unit">固定间隔</option><option value="silence">静默触发</option></select></div>' +
    '<div class="set-row"><span class="set-label">间隔(分钟)</span>' +
    '<input class="set-input" id="mem-unit" type="number" value="1440"></div>';
}

async function saveMemConfigNow() {
  var modeEl = document.getElementById('mem-mode');
  var unitEl = document.getElementById('mem-unit');
  if (!modeEl || !unitEl) { toast('表单未就绪'); return; }
  try {
    var cfg = {
      mode: modeEl.value,
      unit_duration_minutes: parseInt(unitEl.value) || 1440
    };
    await post('/api/memory/config', cfg);
    memConfigState.mode = cfg.mode;
    memConfigState.unit_duration_minutes = cfg.unit_duration_minutes;
    toast('已保存');
  } catch (e) { toast('保存失败'); }
}

// loadMemoryConfig kept for backward compat (called from core.js line 74)
async function loadMemoryConfig() {
  try {
    var r = await get('/api/memory/config');
    if (r && r.mode) {
      memConfigState.mode = r.mode;
      memConfigState.unit_duration_minutes = r.unit_duration_minutes || 1440;
      var ms = document.getElementById('mem-mode');
      var mu = document.getElementById('mem-unit');
      if (ms) ms.value = r.mode;
      if (mu) mu.value = r.unit_duration_minutes || 1440;
    }
  } catch (e) { }
}

// ==================== THEME ====================
function changeTheme(v) {
  document.documentElement.setAttribute('data-theme', v);
  localStorage.setItem('la_theme', v);
}

// ==================== CHAR NAME ====================
async function saveCharName() {
  var input = document.getElementById('set-char-name');
  if (!input) return;
  var name = input.value.trim();
  if (!name) { toast('名字不能为空'); return; }
  localStorage.setItem('la_char_name', name);
  updateCharName(name);
  // Sync to backend so AI knows the new name
  try {
    await put('/api/user/profile', { avatar_name: name });
    toast('名字已保存');
  } catch (e) {
    toast('名字已保存（本地），同步到AI失败');
  }
}

// ==================== DATA ====================
function exportData() {
  window.location = '/api/data/export?token=' + token;
}

function importData(input) {
  toast('导入请通过API');
}

// ==================== LOGOUT ====================
function logout() {
  sessionStorage.clear();
  location.reload();
}
