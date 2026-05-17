// ====== Global Error Boundary (silent, log only) ======
window.onerror=function(msg,url,line,col,err){
  console.error('Error:',msg,'at',url,line);
  return true; // 阻止默认浏览器错误弹窗
};
window.onunhandledrejection=function(e){
  console.error('Promise error:',e.reason);
};

// ====== API Retry Wrapper ======
async function apiFetch(url,options,retries){
  if(!retries)retries=0;
  try{
    var r=await fetch(apiBase+url,options);
    if(r.status===401){logout();throw new Error('登录已过期')}
    if(!r.ok){
      if(retries<2){await new Promise(function(ok){setTimeout(ok,800*(retries+1))});return apiFetch(url,options,retries+1)}
      throw new Error('请求失败('+r.status+')');
    }
    return r;
  }catch(e){
    if(retries<2&&e.message!=='登录已过期'){await new Promise(function(ok){setTimeout(ok,800*(retries+1))});return apiFetch(url,options,retries+1)}
    throw e;
  }
}

// ====== Theme Toggle ======
(function(){
  var saved=localStorage.getItem('la_theme')||'dark';
  document.documentElement.setAttribute('data-theme',saved);
})();
function toggleTheme(){
  var cur=document.documentElement.getAttribute('data-theme');
  var next=cur==='light'?'dark':'light';
  document.documentElement.setAttribute('data-theme',next);
  localStorage.setItem('la_theme',next);
}

var token='',apiBase='',convId='',chatSending=false,chatEmptyEl=null;
var memPage=1,memPageSize=20;
var memConfigState={mode:'unit',unit_duration_minutes:1440,inactivity_wait_minutes:30};
var dimNavStack={};

function $(id){return document.getElementById(id)}
function show(id){var e=$(id);if(e)e.style.display=''}
function hide(id){var e=$(id);if(e)e.style.display='none'}
function escapeHtml(s){return (s||'').replace(/&/g,'&amp;').replace(/</g,'&lt;').replace(/>/g,'&gt;').replace(/"/g,'&quot;')}

async function get(p){var r=await apiFetch(p,{headers:{'Authorization':'Bearer '+token}});return r.json()}
async function post(p,b){var r=await apiFetch(p,{method:'POST',headers:{'Authorization':'Bearer '+token,'Content-Type':'application/json'},body:JSON.stringify(b)});return r.json()}
async function put(p,b){var r=await apiFetch(p,{method:'PUT',headers:{'Authorization':'Bearer '+token,'Content-Type':'application/json'},body:JSON.stringify(b)});return r.json()}
async function del(p){var r=await apiFetch(p,{method:'DELETE',headers:{'Authorization':'Bearer '+token}});return r.json()}

function toast(m){var t=document.createElement('div');t.className='toast-fly';t.textContent=m;document.body.appendChild(t);setTimeout(function(){t.remove()},2600)}

// ==================== LOGIN / CEREMONY ====================
async function doLogin(){var u=$('login-user').value,p=$('login-pass').value;try{var r=await post('/api/auth/login',{username:u,password:p});token=r.access_token;sessionStorage.setItem('la_token',token);checkCeremony()}catch(e){$('login-err').textContent='登录失败: '+(e.message||'')}}
async function doRegister(){var u=$('login-user').value,p=$('login-pass').value;try{await post('/api/auth/register',{username:u,password:p});toast('注册成功, 请登录');doLogin()}catch(e){$('login-err').textContent='注册失败'}}
async function checkCeremony(){try{var r=await get('/api/ceremony/check');if(r.completed){launchApp()}else{hide('login-overlay');show('ceremony-overlay');startCeremony()}}catch(e){$('login-err').textContent='连接失败'}}
async function startCeremony(){var c=$('ceremony-content');c.innerHTML='<p style="color:var(--gold);margin-bottom:16px">🌱 欢迎来到 Life Agent！先简单介绍一下你自己吧。</p><label>你想让AI怎么称呼你？（如：小明的助手）</label><input id="cer-system-role" placeholder="如：一个热爱编程的独立开发者" style="display:block;width:100%;padding:8px 12px;border:1px solid var(--border-default);border-radius:8px;background:var(--paper);color:var(--ink-secondary);margin-bottom:10px"><label>你希望被怎样称呼？</label><input id="cer-avatar-name" placeholder="你的名字或昵称" style="display:block;width:100%;padding:8px 12px;border:1px solid var(--border-default);border-radius:8px;background:var(--paper);color:var(--ink-secondary);margin-bottom:10px"><label>你人生的北极星是什么？（可选）</label><input id="cer-north-star" placeholder="如：成为一名能影响他人的创造者" style="display:block;width:100%;padding:8px 12px;border:1px solid var(--border-default);border-radius:8px;background:var(--paper);color:var(--ink-secondary);margin-bottom:16px"><button class="cta-btn" onclick="doCeremony()">完成建档 →</button>'}
async function doCeremony(){var r=$('cer-system-role').value.trim(),a=$('cer-avatar-name').value.trim(),n=$('cer-north-star').value.trim();try{var resp=await post('/api/ceremony/save',{system_role:r,avatar_name:a,north_star:n});if(resp.status==='ok'){hide('ceremony-overlay');launchApp()}}catch(e){toast('❌ 提交失败')}}
function launchApp(){
  hide('login-overlay');hide('ceremony-overlay');show('app');$('app').style.display='';
  refreshCharAvatar()
  var savedName=localStorage.getItem('la_char_name')
  if(savedName)updateCharName(savedName)
  loadAffinity()
  // 恢复上次所在的面板
  var lastPanel=sessionStorage.getItem('la_last_panel')||'chat';
  switchDimPanel(lastPanel);
  // 后台加载不阻塞渲染
  try{loadLLMConfig()}catch(e){}
  try{loadMemoryConfig()}catch(e){}
}

var greetingTimer = null;
async function loadGreeting(){
  try{
    var d=await get('/api/greeting');
    var g=$('greeting-text'), m=$('greeting-meta'), card=$('greeting-card');
    if(!d.greeting||d.greeting.length<4)return;
    g.textContent=d.greeting;
    var meta=[];
    if(d.highlights&&d.highlights.length>0){d.highlights.forEach(function(h){meta.push('<span class="greeting-tag">'+h+'</span>')})}
    if(d.reminders&&d.reminders.dates&&d.reminders.dates.length>0){
      d.reminders.dates.forEach(function(r){meta.push('<span class="greeting-tag reminder">📅 '+r.title||r.name||r.hint+'</span>')})
    }
    m.innerHTML=meta.join('');
    card.style.display='';
    // 8秒后自动淡出
    if(greetingTimer)clearTimeout(greetingTimer);
    greetingTimer=setTimeout(function(){dismissGreeting()},8000);
  }catch(e){/* 问候加载失败不影响主流程 */}
}
async function loadMemoryHighlights(){
  try{
    var d=await get('/api/memories/narrative?limit=3');
    var mh=$('memory-highlights'), cards=$('mh-cards');
    if(!d||!d.items||d.items.length===0){return}
    var h='';
    d.items.forEach(function(m){
      var draft=m.draft||m.text||'';
      if(draft.length<10)return;
      var time=m.timestamp?m.timestamp.slice(0,10):'';
      var dims=m.dimension_tags||[];
      var dimLabel=dims.length>0?dims[0]:'';
      var emo=m.emotion||'';
      var emoMap={喜悦:'😊',平静:'😌',疲惫:'😮‍💨',感伤:'💧',生气:'😤',焦虑:'😰',开心:'😄',低落:'🌧',中性:''};
      var emoIcon=emoMap[emo]||'';
      h+='<div class="mh-card" onclick="switchDimPanel(\'memories\')">';
      h+='<span class="mh-card-emoji">'+(emoIcon||'💭')+'</span>';
      h+='<div class="mh-card-body"><p class="mh-card-text">'+escapeHtml(draft.slice(0,80))+'</p>';
      h+='<span class="mh-card-meta">'+time+'</span>';
      if(dimLabel)h+='<span class="mh-card-dim">'+dimLabel+'</span>';
      h+='</div></div>';
    });
    if(h){cards.innerHTML=h;mh.style.display=''}
  }catch(e){/* silent fail */}
}
function dismissGreeting(){
  var card=$('greeting-card');
  if(!card)return;
  card.style.opacity='0';
  card.style.transition='opacity 0.5s';
  setTimeout(function(){card.style.display='none'},500);
  if(greetingTimer)clearTimeout(greetingTimer);
}

// ==================== CHAT HISTORY ====================
async function toggleConvList(){
  var dd=$('conv-list-dropdown');
  if(dd.classList.contains('hidden')){dd.classList.remove('hidden');loadConvList()}
  else{dd.classList.add('hidden')}
}
var allConvs=[];
function filterConvList(){
  var q=($('conv-search')||{}).value;if(!q){q=''}
  q=q.toLowerCase().trim();
  var items=$('conv-list-items').querySelectorAll('.conv-item');
  items.forEach(function(item){
    var title=(item.querySelector('.conv-item-title')||{}).textContent||'';
    item.style.display=(!q||title.toLowerCase().indexOf(q)>=0)?'':'none'
  });
}
async function loadConvList(){
  try{
    var convs=await get('/api/conversations')||[];
    var h='';
    convs.forEach(function(c){
      var isActive=c.id===convId;
      h+='<div class="conv-item'+(isActive?' active':'')+'" onclick="switchConversation(\''+c.id+'\')">';
      h+='<span class="conv-item-title">'+escapeHtml(c.title||'新对话')+'</span>';
      h+='<span class="conv-item-time">'+(c.updated_at||'').slice(0,16)+'</span>';
      h+='<button class="conv-item-del" onclick="event.stopPropagation();deleteConversation(\''+c.id+'\')">🗑</button>';
      h+='</div>';
    });
    if(!convs.length)h='<div class="conv-item" style="color:var(--ink-faint);text-align:center">暂无历史对话</div>';
    $('conv-list-items').innerHTML=h;
  }catch(e){}
}
async function switchConversation(id){
  convId=id;
  $('conv-list-dropdown').classList.add('hidden');
  $('chat-msgs').innerHTML='<div class="empty-state" id="chat-empty">📜 加载历史消息…</div>';
  chatEmptyEl=document.getElementById('chat-empty');
  try{
    var msgs=await get('/api/conversations/'+id+'/messages')||[];
    $('chat-msgs').innerHTML='';
    chatEmptyEl=null;
    msgs.forEach(function(m){appendChatMsg(m.role,m.content)});
    scrollChatBottom();
  }catch(e){$('chat-msgs').innerHTML='<div class="empty-state">加载失败</div>'}
}
async function newConversation(){
  try{
    var r=await post('/api/conversations',{});
    convId=r.id;
    $('chat-msgs').innerHTML='<div class="empty-state" id="chat-empty">✨ 开始新的对话吧</div>';
    chatEmptyEl=document.getElementById('chat-empty');
    $('conv-list-dropdown').classList.add('hidden');
    toast('新对话已创建');
  }catch(e){toast('创建失败')}
}
async function deleteConversation(id){
  if(!confirm('删除这个对话？'))return;
  try{await del('/api/conversations/'+id);if(convId===id){convId='';$('chat-msgs').innerHTML='<div class="empty-state" id="chat-empty">✨ 开始和你的 AI 生活伙伴对话吧</div>';chatEmptyEl=document.getElementById('chat-empty')}loadConvList()}catch(e){}
}
document.addEventListener('click',function(e){var dd=$('conv-list-dropdown');if(dd&&!dd.classList.contains('hidden')&&!e.target.closest('.conv-list-dropdown')&&!e.target.closest('.chat-top-btn'))dd.classList.add('hidden')});

// ==================== SIDEBAR ====================
var dismissedCards={};
try{var saved=localStorage.getItem('la_dismissed');if(saved){dismissedCards=JSON.parse(saved)}}catch(e){}
function saveDismissed(){try{localStorage.setItem('la_dismissed',JSON.stringify(dismissedCards))}catch(e){}}

async function loadSpaceCards(){
  var c=$('space-cards');if(!c)return;
  c.innerHTML='<div class="space-loading">🌱</div>';
  try{
    var data=await get('/api/space/cards');
    var cards=(data&&data.cards)||[];
    if(cards.length===0){
      c.innerHTML='<div class="space-empty"><div class="space-empty-icon">🌱</div><div class="space-empty-title">暂时没有新消息</div><div class="space-empty-desc">去和小悟聊聊，或者记点东西吧</div></div>';
    }else{
      var h='';
      cards.forEach(function(card,i){
        if(dismissedCards[card.id])return;
        var priorityCls=card.priority===1?' priority-1':'';
        h+='<div class="agent-card'+priorityCls+'" id="card-'+i+'" style="animation-delay:'+(i*0.05)+'s">';
        h+='<div class="agent-card-avatar">'+escapeHtml(card.agent_icon||'💬')+'</div>';
        h+='<div class="agent-card-body">';
        h+='<div class="agent-card-header"><span class="agent-card-name">'+escapeHtml(card.agent||'')+'</span><span class="agent-card-time">现在</span></div>';
        h+='<div class="agent-card-msg">'+escapeHtml(card.message||'')+'</div>';
        h+='<div class="agent-card-actions">';
        h+='<button class="agent-card-btn" onclick="onCardAction(\''+(card.id||'')+'\',\''+(card.action_type||'chat')+'\',\''+escapeHtml(card.action_context||'').replace(/'/g,'\\\'')+'\','+i+')">'+(card.action_label||'查看')+'</button>';
        h+='<button class="agent-card-dismiss" onclick="onCardDismiss(\''+(card.id||'')+'\','+i+')">忽略</button>';
        h+='</div></div></div>';
      });
      if(!h || h.indexOf('agent-card')<0){
        c.innerHTML='<div class="space-empty"><div class="space-empty-icon">🌱</div><div class="space-empty-title">暂时没有新消息</div><div class="space-empty-desc">去和小悟聊聊，或者记点东西吧</div></div>';
      }else{c.innerHTML=h}
    }
  }catch(e){c.innerHTML='<div class="space-loading">加载失败，点右上角刷新</div>'}
}

function onCardAction(cardId, actionType, actionContext, idx){
  var dimMap={chat:'chat',memories:'memories'};
  var targetDim=dimMap[actionType]||'chat';
  switchDimPanel(targetDim, true);
  if(actionContext && actionContext.length>2){
    setTimeout(function(){
      var inputMap={chat:'chat-input'};
      var inpId=inputMap[actionType];
      var inp=inpId?$(inpId):null;
      if(inp){inp.value=actionContext;inp.focus()}
    },300);
  }
  if((!actionContext || actionContext.length<3) && actionType==='memories'){
    toast('在记忆面板中可以查看和生成回顾');
  }
  dismissedCards[cardId]=true;
  // 被点击的卡片瞬间移除
  var card=$('card-'+idx);
  if(card){card.style.opacity='0';card.style.transition='opacity 0.15s';
    setTimeout(function(){if(card.parentNode)card.parentNode.removeChild(card)},150);}
}

function onCardDismiss(cardId, idx){
  dismissedCards[cardId]=true;saveDismissed();
  var card=$('card-'+idx);
  if(card){
    card.style.opacity='0';card.style.transition='opacity 0.15s';
    setTimeout(function(){if(card.parentNode)card.parentNode.removeChild(card)},150);
  }
}

function switchDimPanel(dim, forceReload){
  sessionStorage.setItem('la_last_panel',dim);
  document.querySelectorAll('.dim-nav-item').forEach(function(b){b.classList.toggle('active',b.dataset.dim===dim)})
  document.querySelectorAll('.dim-panel').forEach(function(p){p.classList.toggle('active',p.id==='panel-'+dim)})
  dimNavStack[dim]=dimNavStack[dim]||[]
  if(dim==='chat'){dimNavStack[dim]=[{view:'chat'}];if(forceReload){newConversation()}}
  if(dim==='memories'){dimNavStack[dim]=[{view:memViewMode||'about'}];memPage=1;switchMemView(memViewMode||'about')}
  if(dim==='settings'){if(forceReload||dimNavStack[dim].length===0){dimNavStack[dim].push({view:'main'});renderSettings()}else{try{loadSettingsData()}catch(e){}}}
}

// ==================== CHAT ====================
async function sendChat(){
  if(chatSending)return;var inp=$('chat-input'),msg=inp.value.trim();if(!msg)return
  inp.value='';inp.style.height='auto';chatSending=true
  if(chatEmptyEl){chatEmptyEl.remove();chatEmptyEl=null}
  appendChatMsg('user',msg);scrollChatBottom()
  try{
    var body={message:msg};if(convId)body.conversation_id=convId
    var r=await fetch(apiBase+'/api/chat',{method:'POST',headers:{'Authorization':'Bearer '+token,'Content-Type':'application/json'},body:JSON.stringify(body)})
    if(r.status===401){logout();return}
    var d=await r.json();convId=d.conversation_id;
    var bubbleText=d.reply;
    if(d.extracted){bubbleText+='<div class="extract-feedback">'+escapeHtml(d.extracted)+'</div>'}
    appendChatMsgHTML('assistant',bubbleText);
    // 点赞按钮
    if(d.asst_msg_id){
      var lastMsg=document.querySelector('#chat-msgs .chat-msg:last-child');
      if(lastMsg){lastMsg.setAttribute('data-msg-id',d.asst_msg_id);lastMsg.setAttribute('data-conv-id',convId);
        var btn=document.createElement('span');btn.className='like-btn';btn.title='喜欢这条回复';
        btn.onclick=function(e){e.stopPropagation();toggleLike(d.asst_msg_id,convId,msg,d.reply,btn)};
        btn.textContent='♡';lastMsg.appendChild(btn)}
    }
    if(d.knowledge_extracted){showKnowledgeProposal(d.knowledge_extracted)}
    if(d.summary_result&&d.summary_result.saved_count>0){showSummaryToast(d.summary_result)}
  }catch(e){appendChatMsg('system','❌ 发送失败: '+e.message)}
  chatSending=false;scrollChatBottom();loadAffinity()
}
// 文字到表情的映射（微信风格）
var emojiMap={
  '（笑）':'😊','（哭）':'😢','（大哭）':'😭','（尴尬）':'😅','（汗）':'😓',
  '（生气）':'😡','（白眼）':'🙄','（坏笑）':'😏','（亲）':'😘','（抱）':'🤗',
  '（握手）':'🤝','（赞）':'👍','（ok）':'👌','（耶）':'✌️','（拳头）':'👊',
  '（爱心）':'❤️','（心）':'❤️','（玫瑰）':'🌹','（太阳）':'☀️','（星星）':'⭐',
  '（哭笑脸）':'😂','（捂脸）':'🤦','（摊手）':'🤷','（加油）':'💪','（强）':'💪',
  '（啤酒）':'🍺','（干杯）':'🥂','（蛋糕）':'🎂','（礼物）':'🎁','（烟花）':'🎆',
  '（思考）':'🤔','（灵光）':'💡','（笔记）':'📝','（警告）':'⚠️','（禁止）':'🚫',
  '（OK）':'👌','（ok）':'👌',
  ': )':'\u{1F60A}',':)':'\u{1F60A}',':(':'\u{1F615}',':D':'\u{1F601}','; )':'\u{1F609}'
};
function replaceEmoji(text){
  for(var k in emojiMap){text=text.split(k).join(emojiMap[k])}
  return text
}
function appendChatMsg(role,text){
  var c=$('chat-msgs');var d=document.createElement('div');d.className='chat-msg '+role
  d.innerHTML='<div class="chat-bubble">'+replaceEmoji(escapeHtml(text))+'</div>';c.appendChild(d)
}
function appendChatMsgHTML(role,html){
  var c=$('chat-msgs');var d=document.createElement('div');d.className='chat-msg '+role
  var avatarHtml=role==='assistant'?'<div class="avatar-dot" id="chat-avatar"></div>':''
  d.innerHTML=avatarHtml+'<div class="chat-bubble">'+replaceEmoji(html)+'</div>';c.appendChild(d)
  if(role==='assistant')kwRefreshAvatar()
}
function kwRefreshAvatar(){
  var avatarUrl=localStorage.getItem('la_avatar')||''
  var dots=document.querySelectorAll('.avatar-dot')
  dots.forEach(function(d){
    if(avatarUrl){d.innerHTML='<img src=\"'+avatarUrl+'\" alt=\"小悟\">'}
    else{d.innerHTML=''}
  })
}
function scrollChatBottom(){var c=$('chat-msgs');c.scrollTop=c.scrollHeight;requestAnimationFrame(function(){c.scrollTop=c.scrollHeight})}
// 共享渲染 — 可传入任意容器
function appendChatMsgTo(container,role,text){
  var d=document.createElement('div');d.className='chat-msg '+role
  d.innerHTML='<div class="chat-bubble">'+replaceEmoji(escapeHtml(text))+'</div>';container.appendChild(d)
}
function appendChatMsgHTMLTo(container,role,html){
  var d=document.createElement('div');d.className='chat-msg '+role
  d.innerHTML='<div class="chat-bubble">'+replaceEmoji(html)+'</div>';container.appendChild(d)
}
function scrollChatBottomTo(c){c.scrollTop=c.scrollHeight;requestAnimationFrame(function(){c.scrollTop=c.scrollHeight})}
var knowledgeToastTimer=null,summaryToastTimer=null;
function showKnowledgeProposal(ki){
  var t=$('knowledge-toast');
  t.querySelector('.kc-toast-text').textContent='已加入知识库: '+escapeHtml(ki.title||'知识点');
  t.querySelector('.kc-toast-goto').textContent='知道了';
  t.querySelector('.kc-toast-goto').style.background='';t.querySelector('.kc-toast-goto').style.color='';
  t.querySelector('.kc-toast-goto').style.border='';
  t.querySelector('.kc-toast-goto').onclick=function(){t.classList.add('hidden')};
  t.classList.remove('hidden');
  if(knowledgeToastTimer)clearTimeout(knowledgeToastTimer);
  knowledgeToastTimer=setTimeout(function(){t.classList.add('hidden')},6000);
}
function showSummaryToast(r){
  var t=$('summary-toast');t.querySelector('.kc-toast-text').textContent='📝 自动总结完成：保存 '+(r.saved_count||0)+' 条记忆'
  if(r.dimensions_covered&&r.dimensions_covered.length)t.querySelector('.kc-toast-text').textContent+=' | 维度：'+r.dimensions_covered.join('·')
  t.querySelector('.kc-toast-goto').onclick=function(){switchDimPanel('memories')}
  t.classList.remove('hidden')
  if(summaryToastTimer)clearTimeout(summaryToastTimer);
  summaryToastTimer=setTimeout(function(){t.classList.add('hidden')},6000);
}

// ==================== 👍 点赞系统 ====================
async function toggleLike(msgId, convId, userMsg, replyText, btn){
  try{
    var r=await fetch(apiBase+'/api/like/check/'+msgId,{headers:{'Authorization':'Bearer '+token}});
    var d=await r.json();
    if(d.liked){
      await fetch(apiBase+'/api/like/'+msgId,{method:'DELETE',headers:{'Authorization':'Bearer '+token}});
      if(btn)btn.textContent='♡';btn.classList.remove('liked');
    }else{
      await fetch(apiBase+'/api/like',{method:'POST',headers:{'Authorization':'Bearer '+token,'Content-Type':'application/json'},body:JSON.stringify({message_id:msgId,conversation_id:convId,user_msg:userMsg,reply_text:replyText})});
      if(btn){btn.textContent='❤️';btn.classList.add('liked')}
    }
  }catch(e){}
}
async function loadLikedForHistory(){
  try{
    var r=await fetch(apiBase+'/api/liked?limit=100',{headers:{'Authorization':'Bearer '+token}});
    var d=await r.json();
    var likedIds={};
    (d.items||[]).forEach(function(item){likedIds[item.message_id]=true});
    document.querySelectorAll('#chat-msgs .chat-msg[data-msg-id]').forEach(function(el){
      var mid=parseInt(el.getAttribute('data-msg-id'));
      if(likedIds[mid]){
        var btn=el.querySelector('.like-btn');
        if(btn){btn.textContent='❤️';btn.classList.add('liked')}
      }
    });
  }catch(e){}
}
// Character Avatar
function uploadAvatarChar(input){
  var file=input.files[0];if(!file)return
  var reader=new FileReader()
  reader.onload=function(e){
    var url=e.target.result
    localStorage.setItem('la_avatar',url)
    refreshCharAvatar(url)
    if(typeof renderSettings==='function')renderSettings()
  }
  reader.readAsDataURL(file)
}
function uploadAvatar(input){ uploadAvatarChar(input) }
function resetAvatar(){
  localStorage.removeItem('la_avatar')
  refreshCharAvatar('')
  if(typeof renderSettings==='function')renderSettings()
}
function refreshCharAvatar(url){
  if(!url)url=localStorage.getItem('la_avatar')||''
  var ca=document.getElementById('char-avatar')
  if(ca){
    if(url){ca.innerHTML='<img src=\"'+url+'\" alt=\"小悟\">'}
    else{ca.innerHTML='<div class=\"char-avatar-placeholder\">✨</div>'}
  }
  var dots=document.querySelectorAll('.avatar-dot')
  dots.forEach(function(d){
    if(url){d.innerHTML='<img src=\"'+url+'\" alt=\"小悟\">'}
    else{d.innerHTML=''}
  })
}
function kwRefreshAvatar(){ refreshCharAvatar() }

// Affinity bar
function updateAffinityBar(val){
  var fill=document.getElementById('char-affinity-fill')
  var valEl=document.getElementById('char-affinity-val')
  if(fill)fill.style.width=Math.min(100,Math.max(0,val))+'%'
  if(valEl)valEl.textContent=Math.round(val)
}

// Update character name from personality
function updateCharName(name){
  var el=document.getElementById('char-name')
  if(el&&name)el.textContent=name
}

function saveCharName(){
  var n=document.getElementById('set-char-name').value.trim()
  if(n){localStorage.setItem('la_char_name',n);updateCharName(n);toast('名字已改')}
}

// Load affinity from server
async function loadAffinity(){
  try{
    var r=await get('/api/conversation/health')
    if(r&&r.affinity!==undefined){updateAffinityBar(r.affinity)}
  }catch(e){}
}

async function loadAffinity(){
  try{
    var r=await get('/api/affinity')
    if(r&&r.affinity!==undefined){
      updateAffinityBar(r.affinity)
      if(r.name)updateCharName(r.name)
    }
  }catch(e){}
}
function chatKeyDown(e){if(e.key==='Enter'&&!e.shiftKey){e.preventDefault();sendChat()}setTimeout(function(){var inp=$('chat-input');inp.style.height='auto';inp.style.height=Math.min(200,inp.scrollHeight)+'px'},10)}
