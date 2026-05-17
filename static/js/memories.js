// ==================== MEMORIES ====================
var memPage=1;var memPageSize=30;var currentDimFilter=null;

async function editMemory(id){
  var card=$('mem-'+id);if(!card)return;
  var body=card.querySelector('.mem-card-body');
  var footer=card.querySelector('.mem-card-footer');
  var dims=card.querySelectorAll('.mem-card-dim');
  var currentDims=[];dims.forEach(function(d){currentDims.push(d.textContent.trim())});
  var currentText=body.textContent.trim();
  var allDims=['知识','财富','健康','关系','使命','创造'];
  var dimChecks=allDims.map(function(d){
    return '<label class="mem-edit-check"><input type="checkbox" value="'+d+'"'+(currentDims.indexOf(d)>=0?' checked':'')+'>'+d+'</label>';
  }).join('');
  body.innerHTML='<textarea class="mem-edit-textarea">'+currentText+'</textarea>';
  footer.innerHTML='<div class="mem-edit-dims">'+dimChecks+'</div>';
  footer.innerHTML+='<button class="cta-btn sm" onclick="saveMemoryEdit('+id+')">保存</button>';
  footer.innerHTML+='<button class="agent-card-dismiss" onclick="loadMemories()">取消</button>';
}
async function saveMemoryEdit(id){
  var card=$('mem-'+id);if(!card)return;
  var textarea=card.querySelector('.mem-edit-textarea');
  var checks=card.querySelectorAll('.mem-edit-check input:checked');
  var newText=textarea.value.trim();
  var newDims=[];checks.forEach(function(c){newDims.push(c.value)});
  try{await put('/api/events/'+id,{draft:newText,dimension_tags:newDims,tags:newDims});toast('已保存');loadMemories()}catch(e){toast('保存失败')}
}

async function loadMemories(more){
  if(!more){memPage=1;$('mem-timeline').innerHTML='<div class="spinner"></div>'}else memPage++
  try{
    var url='/api/memories/list?limit='+memPageSize+'&offset='+((memPage-1)*memPageSize);if(currentDimFilter)url+='&dimension='+encodeURIComponent(currentDimFilter)
    var ms=await get(url)||[];if(memPage<=1)$('mem-timeline').innerHTML=''
    if(!ms.length){if(memPage<=1)$('mem-timeline').innerHTML='<div style="text-align:center;padding:60px;color:var(--ink-faint)">📖 '+(currentDimFilter?'「'+currentDimFilter+'」维度暂无记忆':'还没有记忆')+'</div>';return}
    renderMemories(ms,more)
  }catch(e){if(memPage<=1)$('mem-timeline').innerHTML='<p class="err">加载失败</p>'}
}

function renderMemories(ms,append){
  var h=append?$('mem-timeline').innerHTML:'';var lastDay='';
  var dimColors={知识:'var(--gold)',财富:'var(--gold)',健康:'var(--green)',关系:'var(--rose)',使命:'var(--blue)',创造:'var(--rose)'};
  var emoMap={喜悦:'😊',平静:'😌',疲惫:'😫',感伤:'😢',中性:'😐',生气:'😠',兴奋:'🤩',焦虑:'😰'};

  ms.forEach(function(m){
    var ts=m.timestamp||m.created_at||'';var day=ts.slice(0,10);
    if(day!==lastDay){
      if(lastDay)h+='</div>';
      var today=new Date().toISOString().slice(0,10);var yesterday=new Date(Date.now()-86400000).toISOString().slice(0,10);
      var dayLabel=day===today?'今天':day===yesterday?'昨天':day;
      h+='<div class="mem-day-group"><div class="mem-day-label">'+dayLabel+'</div>';
      lastDay=day;
    }
    var dims=m.dimension_tags||[];
    if(typeof dims==='string'){try{dims=JSON.parse(dims)}catch(e){dims=[dims]}}
    var dimCls=dims.length>0?dims[0]:'';
    var dimColor=dimColors[dimCls]||'var(--gold)';
    var emo=m.emotion||'中性';
    var tags=m.tags||[];if(typeof tags==='string'){try{tags=JSON.parse(tags)}catch(e){tags=[tags]}}

    h+='<div class="mem-card dim-'+dimCls+'" id="mem-'+m.id+'">';
    h+='<div class="mem-card-time">'+ts.slice(11,16)+'</div>';
    h+='<div class="mem-card-body">'+escapeHtml((m.draft||m.raw_text||'').slice(0,200))+'</div>';
    h+='<div class="mem-card-footer">';
    if(dims.length>0)h+=dims.map(function(d){return'<span class="mem-card-dim '+d+'">'+escapeHtml(d)+'</span>'}).join('');
    h+='<span class="mem-card-emo">'+(emoMap[emo]||'')+'</span>';
    if(tags.length>0)h+='<span class="mem-card-tags">'+tags.map(function(t){return'#'+escapeHtml(t)}).join(' ')+'</span>';
    h+='<button class="mem-card-edit" onclick="editMemory('+m.id+')" title="编辑">&#9998;</button>';
    h+='</div></div>';
  });
  h+='</div>';
  if(append){$('mem-timeline').innerHTML=h}else{$('mem-timeline').innerHTML=h}
  if(ms.length>=memPageSize){$('mem-load-more').style.display=''}else{$('mem-load-more').style.display='none'}
}

function filterMemByDim(dim){
  currentDimFilter=dim||null;
  document.querySelectorAll('.mem-dim-tab').forEach(function(t){var label=t.textContent||'';t.classList.toggle('active',(dim&&label.indexOf(dim)>=0)||(!dim&&label.indexOf('全部')>=0))})
  loadMemories()
}
function onMemSearch(){
  var q=$('mem-search').value.trim().toLowerCase();if(!q){loadMemories();return}
  var all=$('mem-timeline').querySelectorAll('.mem-card');
  all.forEach(function(card){var text=(card.textContent||'').toLowerCase();card.style.display=text.indexOf(q)>=0?'':'none'})
}

// Memory agent chat
var memChatLoading=false;
async function sendMemChat(){
  if(memChatLoading)return;var inp=$('mem-chat-input');var msg=inp.value.trim();if(!msg)return;
  inp.value='';memChatLoading=true;
  appendMemMsg('user',msg);appendMemMsg('assistant','<i>...</i>',true);
  try{
    var r=await post('/api/memories/chat',{message:msg});
    var msgs=$('mem-chat-msgs').querySelectorAll('.hl-chat-msg.assistant');
    var last=msgs.length>0?msgs[msgs.length-1]:null;
    if(last){
      var h=escapeHtml(r.reply||'');
      if(r.cmd_result&&r.cmd_result.summary)h+='<div style="margin-top:6px;padding:8px;background:var(--paper-raised);border-radius:6px;font-size:0.7rem;line-height:1.5;white-space:pre-wrap">'+escapeHtml(r.cmd_result.summary)+'</div>';
      if(r.cmd_result&&r.cmd_result.count!==undefined)h+='<div class="hl-inline-record">找到 '+r.cmd_result.count+' 条相关记忆</div>';
      last.querySelector('.hl-bubble').innerHTML=h;
    }
  }catch(e){
    var msgs=$('mem-chat-msgs').querySelectorAll('.hl-chat-msg.assistant');
    if(msgs.length>0)msgs[msgs.length-1].querySelector('.hl-bubble').innerHTML='出错了';
  }
  memChatLoading=false;
}
function appendMemMsg(role,text,ph){
  var d=document.createElement('div');d.className='hl-chat-msg '+(role==='user'?'user':'assistant');
  d.innerHTML='<div class="hl-bubble '+(role==='user'?'user':'assistant')+'">'+text+'</div>';
  if(ph)d.classList.add('placeholder');
  $('mem-chat-msgs').appendChild(d);$('mem-chat-msgs').scrollTop=$('mem-chat-msgs').scrollHeight;
}

// ==================== MILESTONE ====================
var memViewMode='about';
var editingMsId=null;

function switchMemView(mode){
  memViewMode=mode;
  document.querySelectorAll('.mem-view-btn').forEach(function(b){var t=b.textContent||'';b.classList.toggle('active',(mode==='about'&&t.indexOf('关于你')>=0)||(mode==='hierarchy'&&t.indexOf('层次')>=0)||(mode==='prompts'&&t.indexOf('提示词')>=0))});
  $('mem-about-view').style.display=mode==='about'?'':'none';
  $('mem-hierarchy-view').style.display=mode==='hierarchy'?'':'none';
  $('mem-prompts-view').style.display=mode==='prompts'?'':'none';
  loadMemStats();
  if(mode==='about')loadAboutMe();
  if(mode==='hierarchy')loadHierarchy();
  if(mode==='prompts')loadPrompts();
}

// 🧠 AI 对你的了解 — 便签式阅读
async function loadAboutMe(){
  try{
    var d=await get('/api/memories/about-me?_='+Date.now());
    var el=$('mem-about-list');if(!el)return;
    var h='';

    // L5 画像区
    if(d.profile&&d.profile.length>10){
      h+='<div class="about-card profile">';
      h+='<div class="about-card-title">🧬 AI 眼中的你</div>';
      h+='<div class="about-card-body">'+escapeHtml(d.profile).replace(/\n/g,'<br>')+'</div>';
      h+='</div>';
    }

    // 行为模式
    if(d.patterns&&d.patterns.length>0){
      h+='<div class="about-card patterns">';
      h+='<div class="about-card-title">📊 你的行为模式</div>';
      d.patterns.forEach(function(p){
        h+='<div class="about-item">';
        h+='<span class="about-item-time">'+p.time+'</span>';
        h+='<span class="about-item-text">'+escapeHtml(p.text.slice(0,300))+'</span>';
        h+='</div>';
      });
      h+='</div>';
    }

    // 传记事实
    if(d.facts&&d.facts.length>0){
      h+='<div class="about-card facts">';
      h+='<div class="about-card-title">💬 你提到过</div>';
      d.facts.forEach(function(f){
        h+='<div class="about-item fact-item">';
        h+='<span class="about-item-time">'+f.time+'</span>';
        h+='<span class="about-item-text">'+escapeHtml(f.text.slice(0,200))+'</span>';
        h+='</div>';
      });
      h+='</div>';
    }

    // 最近记录
    if(d.recent&&d.recent.length>0){
      h+='<div class="about-card recent">';
      h+='<div class="about-card-title">📅 最近记录</div>';
      d.recent.forEach(function(r){
        if(r.text&&r.text.length>8){
          h+='<div class="about-item">';
          h+='<span class="about-item-time">'+r.time+'</span>';
          h+='<span class="about-item-text">'+escapeHtml(r.text.slice(0,250))+'</span>';
          h+='</div>';
        }
      });
      h+='</div>';
    }

    if(!h){h='<div class="about-empty">还没有积累足够的记忆。<br>去和小悟聊聊天吧 🌱</div>';}
    else{
      var stats=d.stats||{};
      h+='<div class="about-footer">以上来自 '+stats.total+' 条记忆中的 '+stats.cards+' 张卡片</div>';
    }
    el.innerHTML=h;
  }catch(e){$('mem-about-list').innerHTML='<div class="about-empty">加载失败</div>'}
}

// 🔍 提示词查看+编辑
async function loadPrompts(){
  try{
    var d=await get('/api/memories/prompts');
    var el=$('mem-prompts-list');if(!el)return;
    var h='';
    var keys=['L2_episode_extract','L3_daily','L4_weekly','L5_persona'];
    keys.forEach(function(k){
      var p=d[k];if(!p)return;
      h+='<div class="about-card" style="margin:12px 16px">';
      h+='<div class="about-card-title">'+p.name+'</div>';
      h+='<div style="font-size:10px;color:var(--ink-faint);margin-bottom:6px">'+p.trigger+' | '+p.description+'</div>';
      h+='<pre id="prompt-'+k+'" contenteditable="true" style="font-size:11px;line-height:1.5;color:var(--ink-secondary);white-space:pre-wrap;background:var(--paper);padding:10px 12px;border-radius:6px;border:1px solid var(--border-subtle);max-height:400px;overflow-y:auto;outline:none">'+escapeHtml(p.prompt)+'</pre>';
      h+='<button class="cta-btn sm" onclick="savePrompt(\''+k+'\')" style="margin-top:6px;font-size:10px">💾 保存修改</button>';
      h+='</div>';
    });
    el.innerHTML=h||'<div class="about-empty">加载失败</div>';
  }catch(e){$('mem-prompts-list').innerHTML='<div class="about-empty">加载失败</div>'}
}

async function savePrompt(key){
  var pre=document.getElementById('prompt-'+key);
  if(!pre)return;
  var prompt=pre.textContent.trim();
  if(!prompt)return;
  try{
    await fetch(apiBase+'/api/memories/prompts',{
      method:'PUT',
      headers:{'Authorization':'Bearer '+token,'Content-Type':'application/json'},
      body:JSON.stringify({key:key,prompt:prompt})
    });
    toast('已保存。重启服务器后新提示词生效。');
  }catch(e){toast('保存失败');}
}

// O2: 记忆面板统计 Dashboard
async function loadMemStats(){
  try{
    var d=await get('/api/memories/stats?_='+Date.now());
    var bar=$('mem-stats-bar');
    if(!bar)return;
    var items=[
      {num:d.L1_facts,label:'L1 事实'},
      {num:d.L2_episodes,label:'L2 摘要'},
      {num:d.L3_dailies,label:'L3 每日'},
      {num:d.L4_weeklies,label:'L4 每周'},
      {num:d.L5_persona?'✓':'✗',label:'L5 画像'},
      {num:d.total,label:'总计'},
      {num:d.noise,label:'噪音'},
      {num:d.ref_rate,label:'引用'}
    ];
    var h='';
    items.forEach(function(i){h+='<div class="mem-stat-item"><span class="mem-stat-num">'+i.num+'</span><span class="mem-stat-label">'+i.label+'</span></div>'});
    if(d.last_consolidation){
      h+='<div class="mem-stat-item" style="flex:1;min-width:120px"><span class="mem-stat-num" style="font-size:12px">'+d.last_consolidation.level+'</span><span class="mem-stat-label">上次固化: '+d.last_consolidation.time+'</span></div>';
    }
    bar.innerHTML=h;bar.style.display='';
  }catch(e){}
}

async function clearMemories(){
  var mode=$('clear-mode').value;
  var msg='确定清除记忆？';
  if(mode==='all')msg='确定清除所有记忆？此操作不可恢复！';
  else if(mode==='by_date')msg='确定清除30天前的记忆？';
  else if(mode==='by_source')msg='确定清除噪音类型记忆（thread_link/dream_loop/bio_fact）？';
  if(!confirm(msg))return;
  var body={mode:mode};
  if(mode==='by_source')body.source_dims=['thread_link','dream_loop','bio_fact'];
  if(mode==='by_date')body.before_days=30;
  try{
    var r=await post('/api/memories/clear',body);
    toast('已清除 '+r.removed+' 条记忆');
    loadHierarchy();
  }catch(e){toast('清除失败: '+e.message)}
}
async function resetPersona(){
  if(!confirm('确定重置人物画像？记忆数据不受影响。'))return;
  try{
    await post('/api/memories/clear',{mode:'by_source',source_dims:['persona_profile']});
    toast('画像已重置');
    loadHierarchy();
  }catch(e){toast('失败: '+e.message)}
}
async function cleanupNoise(){
  if(!confirm('清理重复的线索关联、梦境发现和传记事实噪音？'))return;
  try{var r=await post('/api/memories/cleanup',{});toast('已清理 '+r.removed+' 条噪音');loadHierarchy()}catch(e){toast('失败: '+e.message)}
}
async function forceConsolidate(){
  try{var r=await post('/api/memories/consolidate',{});toast('固化完成');loadHierarchy()}catch(e){toast('失败: '+e.message)}
}
async function loadHierarchy(){
  var el=$('mem-hierarchy-list');
  if(!el)return;
  el.innerHTML='<div class="spinner"></div>';
  try{
    var d=await get('/api/memories/hierarchy?&_='+Date.now());
    var h='';

    // L5
    if(d.L5_persona){
      h+='<div class="h-level level-5">';
      h+='<div class="h-level-title">🧬 人物画像（L5）</div>';
      h+='<div class="h-level-body">'+escapeHtml(String(d.L5_persona))+'</div>';
      h+='</div>';
    }

    // L4
    var w4=d.L4_weeklies||[];
    if(w4.length>0){
      h+='<div class="h-level level-4"><div class="h-level-title">📊 每周模式（L4）</div>';
      w4.forEach(function(w){
        var ts=(w.timestamp||'').slice(0,10);
        var draft=(w.draft||'').slice(0,300);
        h+='<div class="h-card"><div class="h-card-date">'+ts+'</div><div class="h-card-body">'+escapeHtml(draft)+'</div></div>';
      });
      h+='</div>';
    }

    // L3
    var d3=d.L3_dailies||[];
    if(d3.length>0){
      h+='<div class="h-level level-3"><div class="h-level-title">📅 每日总结（L3）</div>';
      d3.slice(0,7).forEach(function(dd){
        var ts=(dd.timestamp||'').slice(0,10);
        var draft=(dd.draft||'').slice(0,250);
        h+='<div class="h-card"><div class="h-card-date">'+ts+'</div><div class="h-card-body">'+escapeHtml(draft)+'</div></div>';
      });
      h+='</div>';
    }

    // L2: 最近 episode
    if(d.L2_episodes&&d.L2_episodes.length>0){
      h+='<div class="h-level level-2">';
      h+='<div class="h-level-title">💬 最近对话片段（L2）</div>';
      d.L2_episodes.slice(0,5).forEach(function(ep){
        h+='<div class="h-card sm">';
        h+='<div class="h-card-body">'+escapeHtml(ep.draft.slice(0,150))+'</div>';
        h+='</div>';
      });
      h+='</div>';
    }

    // L1: 原始事实
    var l1=d.L1_facts||[];
    if(l1.length>0){
      h+='<div class="h-level level-1">';
      h+='<div class="h-level-title">📝 最近记录（L1）</div>';
      l1.slice(0,20).forEach(function(f){
        var ts=(f.timestamp||'').slice(0,16);
        h+='<div class="h-card sm"><div class="h-card-body">'+escapeHtml(f.draft.slice(0,200))+'</div>';
        h+='<div class="h-card-meta">'+ts+'</div></div>';
      });
      h+='</div>';
    }

    if(!h)h='<div style=\"text-align:center;padding:60px;color:var(--ink-faint)\">还没有固化记忆。点下方按钮强制固化。</div>';
    $('mem-hierarchy-list').innerHTML=h;
  }catch(e){
    $('mem-hierarchy-list').innerHTML='<p class="err">加载失败: '+e.message+'</p>';
  }
}

async function loadThreads(){
  $('mem-threads-list').innerHTML='<div class="spinner"></div>';
  try{
    var d=await get('/api/memories/threads');
    var threads=d.threads||[];
    var el=$('mem-threads-list');
    if(!threads.length){
      el.innerHTML='<div style="text-align:center;padding:60px;color:var(--ink-faint)"><div style="font-size:2.5rem">🧵</div><p>还没有叙事线索</p><p style="font-size:0.8rem">多聊几次，AI 会发现你反复关注的主题</p></div>';
      return;
    }
    var h='';
    threads.forEach(function(t,i){
      h+='<div class="digest-card" style="animation: fadeSlideIn 0.4s '+(i*0.1)+'s both;border-left:3px solid var(--gold)">';
      h+='<div class="digest-date">🧵 '+escapeHtml((t.hint||'').slice(0,60))+'</div>';
      h+='<div class="digest-narrative" style="font-size:13px;color:var(--ink-faint)">';
      h+='首次: '+(t.first_seen||'').slice(0,10)+' · 最近: '+(t.last_seen||'').slice(0,10);
      h+='</div>';
      h+='</div>';
    });
    el.innerHTML=h;
  }catch(e){
    $('mem-threads-list').innerHTML='<p class="err">加载线索失败</p>';
  }
}

var currentCatFilter='all';
function filterCategorized(cat){
  currentCatFilter=cat;
  document.querySelectorAll('.mem-cat-tab').forEach(function(b){b.classList.toggle('active',b.textContent.indexOf(cat)>=0||(cat==='all'&&b.textContent.indexOf('全部')>=0))});
  renderCategorized(allCategorizedData);
}
var allCategorizedData=null;
async function loadCategorized(){
  $('mem-cat-list').innerHTML='<div class="spinner"></div>';
  try{
    var d=await get('/api/memories/categorized');
    allCategorizedData=d.categories||{};
    renderCategorized(allCategorizedData);
  }catch(e){
    $('mem-cat-list').innerHTML='<p class="err">加载失败</p>';
  }
}
function renderCategorized(cats){
  if(!cats){return}
  var el=$('mem-cat-list');
  var h='';
  var typeLabels={fact:'📌 事实',pattern:'🔮 习惯/模式',decision:'💡 决定/洞察',open_question:'⚠️ 待办/未解决',conflict:'📋 问题/矛盾',bio_fact:'🧬 传记'};
  var emoMap={喜悦:'😊',平静:'😌',疲惫:'😫',感伤:'😢',中性:'',生气:'😠',焦虑:'😰'};
  for(var type in cats){
    if(currentCatFilter!=='all'&&type!==currentCatFilter)continue;
    var items=cats[type]||[];
    if(!items.length)continue;
    h+='<div class="mem-cat-group">';
    h+='<div class="mem-cat-title">'+(typeLabels[type]||type)+' ('+items.length+')</div>';
    items.forEach(function(item){
      var emo=emoMap[item.emotion]||'';
      var draft=(item.draft||'').replace(/💬 来源:.*/,'');
      h+='<div class="mem-card" style="border-left-color:var(--gold)">';
      h+='<div class="mem-card-body">'+(emo?'<span style="margin-right:4px">'+emo+'</span>':'')+escapeHtml(draft.slice(0,200))+'</div>';
      if(item.source_text){
        h+='<div class="mem-card-source" onclick="toggleSource(this)" style="display:none;margin-top:4px;padding:8px;background:var(--paper);border-radius:6px;font-size:11px;color:var(--ink-faint);line-height:1.5">💬 '+escapeHtml(item.source_text)+'</div>';
        h+='<div class="mem-card-footer"><button class="mem-card-show-source" onclick="var s=this.parentElement.parentElement.querySelector(\'.mem-card-source\');if(s){s.style.display=s.style.display==\'none\'?\'block\':\'none\'}">查看来源</button></div>';
      }
      h+='</div>';
    });
    h+='</div>';
  }
  if(!h || h.indexOf('mem-card')<0){
    el.innerHTML='<div style="text-align:center;padding:60px;color:var(--ink-faint)">还没有分类记忆。多聊一会儿，AI 会自动分类整理。</div>';
  }else{
    el.innerHTML=h;
  }
}

// ==================== DIGEST VIEW (叙事回顾) ====================
async function loadDigests(){
  $('mem-digest-list').innerHTML='<div class="spinner"></div>';
  try{
    var d=await get('/api/memories/digests?days=60');
    var digests=d.digests||[];
    var el=$('mem-digest-list');
    if(!digests.length){
      el.innerHTML='<div style="text-align:center;padding:60px;color:var(--ink-faint)"><div style="font-size:2.5rem">📝</div><p>还没有叙事回顾</p><p style="font-size:0.8rem">多聊一会儿，AI 会帮你总结这一段对话的故事</p></div>';
      return;
    }
    var h='';
    var emoMap={喜悦:'😊',平静:'😌',疲惫:'😫',感伤:'😢',中性:'',生气:'😠',焦虑:'😰'};
    digests.forEach(function(dg,idx){
      var dateLabel=dg.date||'';
      if(dateLabel){
        var today=new Date().toISOString().slice(0,10);
        var yesterday=new Date(Date.now()-86400000).toISOString().slice(0,10);
        if(dateLabel===today)dateLabel='今天';
        else if(dateLabel===yesterday)dateLabel='昨天';
      }
      h+='<div class="digest-card" style="animation: fadeSlideIn 0.4s '+(idx*0.08)+'s both">';
      h+='<div class="digest-date">'+dateLabel+'</div>';
      if(dg.narrative){
        h+='<div class="digest-narrative">'+escapeHtml(dg.narrative)+'</div>';
      }
      if(dg.facts&&dg.facts.length>0){
        h+='<div class="digest-facts">';
        dg.facts.forEach(function(f){
          var emo=emoMap[f.emotion]||'';
          h+='<div class="digest-fact">';
          if(emo)h+='<span class="digest-fact-emo">'+emo+'</span> ';
          h+=escapeHtml(f.text);
          if(f.dimensions&&f.dimensions.length>0){
            h+=' <span class="digest-fact-dims">'+f.dimensions.map(function(d){return '<span class="mem-card-dim '+d+'">'+d+'</span>'}).join('')+'</span>';
          }
          h+='</div>';
        });
        h+='</div>';
      }
      h+='</div>';
    });
    el.innerHTML=h;
  }catch(e){
    $('mem-digest-list').innerHTML='<p class="err">加载回顾失败: '+e.message+'</p>';
  }
}

async function loadMilestones(){
  try{
    var chapters=await get('/api/chapters')||[];
    var allMs=await get('/api/milestones/all-with-chapters')||[];
    var unconfirmed=await get('/api/milestones/unconfirmed')||[];
    renderMilestones(chapters,allMs,unconfirmed);
  }catch(e){$('ms-chapters').innerHTML='<p class="err">加载失败，请重试 <button onclick="loadMilestones()" style="margin-left:8px;padding:4px 12px;border-radius:6px;background:var(--gold);color:#fff;border:none;cursor:pointer">重试</button></p>'}
}

function renderMilestones(chapters,allMs,unconfirmed){
  var h='';

  // 待确认的 AI 里程碑
  if(unconfirmed&&unconfirmed.length>0){
    h+='<div class="ms-unconfirmed">';
    h+='<div class="ms-section-title">🤖 AI 发现的里程碑 <span style="font-size:0.7rem;color:var(--gold)">待确认</span></div>';
    h+='<div class="ms-unconfirmed-list">';
    unconfirmed.forEach(function(m){
      h+='<div class="ms-card ms-ai-card" style="border-left-color:var(--gold)">';
      h+='<div class="ms-card-emoji">'+(m.emoji||'📌')+'</div>';
      h+='<div class="ms-card-info"><div class="ms-card-title">'+escapeHtml(m.title)+'</div><div class="ms-card-date">'+m.milestone_date+'</div><div class="ms-card-desc">'+escapeHtml(m.description||'').slice(0,80)+'</div></div>';
      h+='<div class="ms-card-actions"><button onclick="confirmMilestone('+m.id+')" class="ms-cta-confirm">✓ 确认</button><button onclick="deleteMilestone('+m.id+')" class="ms-cta-delete">✕</button></div>';
      h+='</div>';
    });
    h+='</div></div>';
  }

  // 按篇章组织
  if(chapters&&chapters.length>0){
    chapters.forEach(function(ch){
      var msList=ch.milestones||[];
      // 找属于此篇章的里程碑
      var chapterMs=allMs.filter(function(m){return m.chapter_id===ch.id});
      // 合并
      var displayMs=chapterMs.length>0?chapterMs:msList;

      h+='<div class="ms-chapter">';
      h+='<div class="ms-chapter-header">';
      h+='<div class="ms-chapter-emoji">'+(ch.cover_emoji||'📖')+'</div>';
      h+='<div class="ms-chapter-info">';
      h+='<div class="ms-chapter-title">'+escapeHtml(ch.title)+'</div>';
      h+='<div class="ms-chapter-range">'+ch.start_date+' ~ '+(ch.end_date||'至今');
      if(ch.is_current)h+=' <span class="ms-current-badge">进行中</span>';
      h+='</div>';
      if(ch.description)h+='<div class="ms-chapter-desc">'+escapeHtml(ch.description)+'</div>';
      h+='</div>';
      h+='<div class="ms-chapter-actions">';
      h+='<button onclick="genChapterNarrative('+ch.id+')" class="ms-chapter-btn" title="AI 生成叙事">✍️</button>';
      h+='<button onclick="editChapter('+ch.id+')" class="ms-chapter-btn" title="编辑">✏️</button>';
      h+='</div>';
      h+='</div>';

      if(ch.narrative_text){
        h+='<div class="ms-narrative">'+escapeHtml(ch.narrative_text)+'</div>';
      }

      if(displayMs.length>0){
        h+='<div class="ms-milestone-cards">';
        displayMs.forEach(function(m){
          h+=buildMilestoneCard(m);
        });
        h+='</div>';
      }else{
        h+='<div class="ms-empty-chapter">此篇章暂无里程碑，拖拽或手动关联</div>';
      }
      h+='</div>';
    });
  }

  // 未归章的里程碑
  var linkedIds={};
  allMs.forEach(function(m){if(m.chapter_id)linkedIds[m.id]=true});
  var unlinked=allMs.filter(function(m){return !linkedIds[m.id]&&m.is_confirmed});
  if(unlinked.length>0){
    h+='<div class="ms-chapter">';
    h+='<div class="ms-chapter-header"><div class="ms-chapter-emoji">📍</div><div class="ms-chapter-info"><div class="ms-chapter-title">未归章的里程碑</div><div class="ms-chapter-range">可拖拽到上方篇章</div></div></div>';
    h+='<div class="ms-milestone-cards">';
    unlinked.forEach(function(m){h+=buildMilestoneCard(m)});
    h+='</div></div>';
  }

  if(!h)$('ms-chapters').innerHTML='<div style="text-align:center;padding:60px;color:var(--ink-faint)"><div style="font-size:3rem">🏆</div><p>还没有里程碑</p><p style="font-size:0.8rem">点击 <b>AI 发现里程碑</b> 让 AI 帮你找，或点 <b>手动添加</b> 创建</p></div>';
  else $('ms-chapters').innerHTML=h;
}

function buildMilestoneCard(m){
  var dimColors={知识:'var(--gold)',财富:'var(--gold)',健康:'var(--green)',关系:'var(--rose)',使命:'var(--blue)',创造:'var(--rose)'};
  var dims=m.dimension_tags||[];
  var primaryDim=dims[0]||'';
  var borderColor=dimColors[primaryDim]||'var(--gold)';
  var h='<div class="ms-card" style="border-left-color:'+borderColor+'" data-ms-id="'+m.id+'">';
  h+='<div class="ms-card-emoji">'+(m.emoji||'📌')+'</div>';
  h+='<div class="ms-card-info">';
  h+='<div class="ms-card-title">'+escapeHtml(m.title);
  if(m.significance>=4)h+=' <span class="ms-sig-star">'.repeat(m.significance-2)+'⭐</span>';
  h+='</div>';
  h+='<div class="ms-card-date">'+m.milestone_date+'</div>';
  if(m.description)h+='<div class="ms-card-desc">'+escapeHtml(m.description).slice(0,100)+'</div>';
  if(dims.length>0)h+='<div class="ms-card-dims">'+dims.map(function(d){return'<span class="ms-card-dim-tag '+d+'">'+d+'</span>'}).join('')+'</div>';
  h+='</div>';
  h+='<div class="ms-card-actions"><button onclick="editMilestone('+m.id+')" class="ms-cta-edit" title="编辑">✏️</button><button onclick="deleteMilestone('+m.id+')" class="ms-cta-delete" title="删除">🗑</button></div>';
  h+='</div>';
  return h;
}

// AI actions
async function aiDetectMilestones(){
  $('ms-ai-status').innerHTML='<span style="color:var(--gold)">⏳ AI 正在扫描记忆...</span>';
  try{
    var r=await post('/api/milestones/detect',{});
    if(r.detected&&r.detected.length>0){
      $('ms-ai-status').innerHTML='<span style="color:var(--green)">✓ 发现 '+r.count+' 个新里程碑!</span>';
    }else{
      $('ms-ai-status').innerHTML='<span style="color:var(--ink-faint)">未发现新里程碑</span>';
    }
    setTimeout(function(){$('ms-ai-status').innerHTML=''},3000);
    loadMilestones();
  }catch(e){
    $('ms-ai-status').innerHTML='<span style="color:var(--rose)">检测失败: '+e.message+'</span>';
  }
}

async function aiDetectChapters(){
  $('ms-ai-status').innerHTML='<span style="color:var(--gold)">⏳ AI 正在分析人生阶段...</span>';
  try{
    var r=await post('/api/chapters/detect',{});
    if(r.chapters&&r.chapters.length>0){
      $('ms-ai-status').innerHTML='<span style="color:var(--green)">✓ 创建了 '+r.count+' 个人生篇章!</span>';
    }else{
      $('ms-ai-status').innerHTML='<span style="color:var(--ink-faint)">'+((r||{}).message||'未检测到篇章边界')+'</span>';
    }
    setTimeout(function(){$('ms-ai-status').innerHTML=''},3000);
    loadMilestones();
  }catch(e){
    $('ms-ai-status').innerHTML='<span style="color:var(--rose)">检测失败: '+e.message+'</span>';
  }
}

async function genChapterNarrative(chapterId){
  $('ms-ai-status').innerHTML='<span style="color:var(--gold)">⏳ AI 正在撰写叙事...</span>';
  try{
    var r=await post('/api/chapters/'+chapterId+'/narrative',{});
    if(r.narrative){
      $('ms-ai-status').innerHTML='<span style="color:var(--green)">✓ 叙事已生成!</span>';
      loadMilestones();
    }else{
      $('ms-ai-status').innerHTML='<span style="color:var(--rose)">生成失败</span>';
    }
    setTimeout(function(){$('ms-ai-status').innerHTML=''},3000);
  }catch(e){
    $('ms-ai-status').innerHTML='<span style="color:var(--rose)">失败: '+e.message+'</span>';
  }
}

async function confirmMilestone(id){
  await put('/api/milestones/'+id,{is_confirmed:1});
  loadMilestones();
}

// 里程碑编辑
function showMilestoneForm(editData){
  editingMsId=editData?editData.id:null;
  $('ms-modal-title').textContent=editData?'编辑里程碑':'添加里程碑';
  $('ms-form-title').value=editData?editData.title:'';
  $('ms-form-date').value=editData?(editData.milestone_date||'') : new Date().toISOString().slice(0,10);
  $('ms-form-emoji').value=editData?(editData.emoji||'📌'):'📌';
  $('ms-form-desc').value=editData?(editData.description||''):'';
  $('ms-form-sig').value=editData?(editData.significance||3):3;
  // 维度标签
  var sel=$('ms-form-dims');
  for(var i=0;i<sel.options.length;i++)sel.options[i].selected=false;
  if(editData&&editData.dimension_tags){
    var dims=editData.dimension_tags;
    if(typeof dims==='string'){try{dims=JSON.parse(dims)}catch(e){dims=[]}}
    dims.forEach(function(d){
      for(var i=0;i<sel.options.length;i++){if(sel.options[i].value===d)sel.options[i].selected=true}
    });
  }
  $('ms-modal').style.display='';
}

function closeMsModal(){
  $('ms-modal').style.display='none';
  editingMsId=null;
}

async function saveMilestone(){
  var title=$('ms-form-title').value.trim();if(!title)return;
  var data={
    title:title,
    milestone_date:$('ms-form-date').value||new Date().toISOString().slice(0,10),
    description:$('ms-form-desc').value.trim(),
    emoji:$('ms-form-emoji').value||'📌',
    significance:parseInt($('ms-form-sig').value)||3,
    dimension_tags:Array.from($('ms-form-dims').selectedOptions).map(function(o){return o.value})
  };
  try{
    if(editingMsId){
      await put('/api/milestones/'+editingMsId,data);
    }else{
      await post('/api/milestones',data);
    }
    closeMsModal();
    loadMilestones();
  }catch(e){alert('保存失败: '+e.message)}
}

async function editMilestone(id){
  try{
    var all=await get('/api/milestones/all-with-chapters')||[];
    var m=all.find(function(x){return x.id===id});
    if(m)showMilestoneForm(m);
  }catch(e){}
}

async function deleteMilestone(id){
  if(!confirm('确定删除这个里程碑？'))return;
  try{await del('/api/milestones/'+id);loadMilestones()}catch(e){}
}

function editChapter(chapterId){
  var title=prompt('篇章标题:');if(!title)return;
  put('/api/chapters/'+chapterId,{title:title}).then(function(){loadMilestones()});
}
