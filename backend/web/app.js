/* V2138_COMBINED */
/* V2137_NOTIFICATIONS_CRICKET */
/* V21361_NAV_TRANSFER_SCHEDULE */
/* V21360_CREATOR_UX */
const state = {
  token: localStorage.getItem("lemmiq_token") || "",
  user: JSON.parse(localStorage.getItem("lemmiq_user") || "null"),
  chats: [],
  groups: [],
  activeChat: null,
  activeGroup: null,
  messages: [],
  groupMessages: [],
  chatCalls: [],
  messagePageSize: 40,
  chatHasMore: false,
  groupHasMore: false,
  chatCache: new Map(),
  groupCache: new Map(),
  chatListLoadedAt: 0,
  chatListInflight: null,
  mediaBlobUrls: new Map(),
  chatFilterMode: "ALL",
  statuses: [],
  statusStoryIds: [],
  statusIndex: -1,
  statusBlobUrl: null,
  trustHistory: [],
  socialBrief: null,
  qHome: null,
  qCoordination: {inbox:[],outbox:[]},
  qThread: {unread_count:0,items:[]},
  vision: [],
  visionBlobUrl: null,
  replyTo: null,
  socket: null,
  installPrompt: null,
  mediaRecorder: null,
  voiceChunks: [],
  voiceStartedAt: 0,
  voiceTarget: "direct",
  callRoom: null,
  callId: null,
  callPhase: "idle",
  callTimerHandle: null,
  callTimeoutHandle: null,
  callSeconds: 0,
  callType: "VOICE",
  cameraFacing: "user",
  ringAudio: null,
  appConfig:{android_download_url:"",android_play_url:"",android_install_url:"/download/android",android_download_configured:false,web_install_enabled:true}
};

window.lemmiqState=state;

const $ = id => document.getElementById(id);
const qsa = s => [...document.querySelectorAll(s)];
const escapeHtml = s => String(s ?? "").replace(/[&<>"']/g, c => ({'&':'&amp;','<':'&lt;','>':'&gt;','"':'&quot;',"'":'&#39;'}[c]));
const money = cents => new Intl.NumberFormat(undefined,{style:"currency",currency:"AUD"}).format((cents||0)/100);
const initials = s => (s||"?").trim().split(/\s+/).map(x=>x[0]).join("").slice(0,2).toUpperCase();

const timeOnly = iso => { try{return new Date(iso).toLocaleTimeString([],{hour:"numeric",minute:"2-digit"})}catch{return ""} };
const formatDuration = sec => `${String(Math.floor((sec||0)/60)).padStart(2,"0")}:${String((sec||0)%60).padStart(2,"0")}`;
function friendlyDay(iso){
  try{
    const d=new Date(iso),now=new Date();
    const a=new Date(d.getFullYear(),d.getMonth(),d.getDate());
    const b=new Date(now.getFullYear(),now.getMonth(),now.getDate());
    const diff=Math.round((b-a)/86400000);
    if(diff===0)return "Today";
    if(diff===1)return "Yesterday";
    if(diff>1&&diff<7)return d.toLocaleDateString([],{weekday:"long"});
    return d.toLocaleDateString([],{day:"numeric",month:"long",year:"numeric"});
  }catch{return ""}
}
function avatarHtml(u){
  if(u?.avatar_url)return `<span class="avatar v2135-avatar"><span class="v2135-initial">${escapeHtml(initials(u.display_name||"?"))}</span><img src="${escapeHtml(u.avatar_url)}" alt=""></span>`;
  return `<span class="avatar">${escapeHtml(initials(u?.display_name||"?"))}</span>`;
}
function renderMeAvatar(){
  if(!$("meAvatar"))return;
  $("meAvatar").classList.add("v2135-avatar");
  $("meAvatar").innerHTML=state.user?.avatar_url?`<span class="v2135-initial">${escapeHtml(initials(state.user.display_name||"?"))}</span><img src="${escapeHtml(state.user.avatar_url)}" alt="">`:`<span>${escapeHtml(initials(state.user?.display_name||"?"))}</span>`;
}


function toast(msg, error=false){
  const t=$("toast"); t.textContent=String(msg??"").slice(0,360); t.className="toast"+(error?" error":"");
  clearTimeout(window.__toast); window.__toast=setTimeout(()=>t.classList.add("hidden"),3500);
}
function authHeaders(extra={}) {
  return {...extra, ...(state.token ? {"Authorization":`Bearer ${state.token}`} : {})};
}
async function api(path, opts={}){
  const requestToken=state.token;
  const headers=authHeaders(opts.headers||{});
  if(opts.body && !(opts.body instanceof FormData) && !headers['Content-Type']) headers['Content-Type']='application/json';
  const method=String(opts.method||'GET').toUpperCase();
  const endpoint=String(path).split('?')[0].replace(/[\r\n]/g,'').slice(0,180);
  const fail=(message,status=0)=>{const e=new Error(`${endpoint}: ${message}${status?' (HTTP '+status+')':''}`);e.status=status;return e};
  const retryable=method==='GET' && !opts.signal && /^\/(?:v28|v29|v306)\/(?:admin|predict\/admin)(?:\/|$)/.test(endpoint);
  // Only retry safe, read-only admin requests on temporary gateway failures.
  for(let attempt=0;attempt<2;attempt++){
    if(requestToken!==state.token)throw new Error('Session changed');
    let r;
    try{r=await fetch(path,{...opts,headers});}catch(e){
      if(e?.name==='AbortError')throw e;
      if(retryable&&attempt===0){await new Promise(resolve=>setTimeout(resolve,700));continue;}
      throw fail('Network connection failed. Check server availability.');
    }
    if(requestToken!==state.token)throw new Error('Session changed');
    if(r.status===401&&requestToken){logout();throw fail('Session expired',401);}
    if(retryable&&attempt===0&&[502,503,504].includes(r.status)){
      await r.body?.cancel().catch(()=>{});await new Promise(resolve=>setTimeout(resolve,700));continue;
    }
    const ct=(r.headers.get('content-type')||'').toLowerCase();
    let body=null;
    if(ct.includes('application/json')||ct.includes('+json')){
      try{body=await r.json()}catch{throw fail('Invalid JSON response from server.',r.status)}
    }else{
      if(r.status===204||r.status===205)return null;
      const raw=await r.text();
      if(ct.includes('text/html')||/^\s*<(?:!doctype|html|head|body|svg)\b/i.test(raw)){
        const hint=r.status===404?'API endpoint not found. Check deployed backend version.':r.status>=500?'Backend or gateway unavailable. Check Render logs.':'Unexpected HTML instead of API data. Check server routing.';
        throw fail(hint,r.status);
      }
      body=raw;
    }
    if(!r.ok){
      const raw=body?.detail??body?.message??body??`HTTP ${r.status}`;
      const msg=Array.isArray(raw)?raw.map(x=>typeof x==='string'?x:(x?.msg||x?.message||'Validation error')).join('; '):typeof raw==='object'&&raw?(raw.msg||raw.message||'Request failed'):String(raw);
      throw fail(msg.replace(/<[^>]*>/g,' ').replace(/\s+/g,' ').trim().slice(0,220)||'Request failed',r.status);
    }
    if(requestToken!==state.token)throw new Error('Session changed');
    return body;
  }
}
function saveSession(data){
  state.token=data.token; state.user=data.user;
  localStorage.setItem("lemmiq_token",state.token);
  localStorage.setItem("lemmiq_user",JSON.stringify(state.user));
}
function logout(){
  drafts5.clear();
  window.v318Media?.close();
  for(const url of state.mediaBlobUrls.values())URL.revokeObjectURL(url);
  state.mediaBlobUrls.clear();previewJobs.length=0;
  state.chatCache.clear();state.groupCache.clear();
  localStorage.removeItem("lemmiq_token");localStorage.removeItem("lemmiq_user");
  state.token="";state.user=null;
  if(state.socket) try{state.socket.close()}catch{}
  $("appView").classList.add("hidden");$("authView").classList.remove("hidden");
  ++window.__lemmiqWsSerial;clearTimeout(window.__lemmiqWsReconnect);clearTimeout(window.__lemmiqChatListRefresh);clearInterval(window.__wsPing);
  if(state.statusBlobUrl)URL.revokeObjectURL(state.statusBlobUrl);
  if(state.visionBlobUrl)URL.revokeObjectURL(state.visionBlobUrl);
  Object.assign(state,{activeChat:null,activeGroup:null,chats:[],groups:[],messages:[],groupMessages:[],chatCalls:[],statuses:[],vision:[],qHome:null,qThread:{unread_count:0,items:[]},qCoordination:{inbox:[],outbox:[]},trustHistory:[],replyTo:null,chatListLoadedAt:0});
  // Reinitialise every module's private in-memory account state, not only app.js.
  history.replaceState({view:'chats'},'',location.pathname+location.search+'#chats');location.reload();
}
function showApp(){
  if(sessionStorage.getItem("q5.join")){location.assign("/web/shield/index.html");return}
  $("authView").classList.add("hidden");$("appView").classList.remove("hidden");
  $("meName").textContent=state.user?.display_name||"LEMMIQ User";
  $("meUsername").textContent="@"+(state.user?.username||"");
  renderMeAvatar();
  // V21351_SELF_REFRESH: refresh stale cached user data upon opening the app.
  api("/me").then(fresh=>{
    if(!fresh || state.user?.id!==fresh.id)return;
    state.user={...state.user,...fresh};
    localStorage.setItem("lemmiq_user",JSON.stringify(state.user));
    renderMeAvatar();
  }).catch(()=>{});
  connectSocket();
  const requested=(location.hash||"").replace(/^#/,"");
  const directViews = new Set(["chats","meetings","updates","agent","q-economy","q-predict","calls","more","trust","business","activity","money","me","q-admin","q-creators"]);
  if(requested==="admin") setView("q-admin");
  else if(directViews.has(requested)) { setView(requested); if(requested==="meetings") window.v610LoadMeetingsTab?.(); }
  else refreshCurrent();
  if(window.refreshV28Access) window.refreshV28Access();
  const pendingMeeting=sessionStorage.getItem("meeting610.pending");if(pendingMeeting&&/^[A-Za-z0-9_-]{20,64}$/.test(pendingMeeting)){sessionStorage.removeItem("meeting610.pending");location.assign("/web/meet/index.html#"+pendingMeeting)}
}
let conversationEpoch300=0;
// Chat-list position stays in memory only and is keyed to the current user/filter.
let chatListScroll305=0,chatListKey305='',chatListRestoreSeq305=0,chatListRestoring305=false;
function chatListFilterKey305(){return JSON.stringify([state.user?.id??null,($("chatFilter")?.value||"").toLowerCase().trim(),state.chatFilterMode]);}
function chatListVisible305(el){return !!(el&&el.clientHeight>0&&$("view-chats")?.classList.contains("active")&&!document.querySelector(".chat-layout")?.classList.contains("open-chat"));}
function rememberChatList305(){
  const el=$("conversationList"),key=chatListFilterKey305();
  if(chatListKey305!==key){chatListKey305=key;chatListScroll305=0;return;}
  if(!chatListRestoring305&&chatListVisible305(el))chatListScroll305=el.scrollTop;
}
function restoreChatList305(){
  const el=$("conversationList"),key=chatListFilterKey305(),seq=++chatListRestoreSeq305;
  if(chatListKey305!==key){chatListKey305=key;chatListScroll305=0;}
  const top=chatListScroll305;chatListRestoring305=true;
  // The layout observer applies the list/home class before the next frame.
  if(chatListVisible305(el))el.scrollTop=top;
  requestAnimationFrame(()=>{if(seq!==chatListRestoreSeq305)return;chatListRestoring305=false;if(key===chatListFilterKey305()&&chatListVisible305(el))el.scrollTop=top;});
}
function chatsHome(pushHistory=false){
  rememberChatList305();
  ++conversationEpoch300;
  state.activeChat=null;state.activeGroup=null;state.replyTo=null;
  $("globalQOrb")?.classList.remove("q2106-hide-orb");
  const layout=document.querySelector(".chat-layout");if(layout)layout.classList.remove("open-chat");
  if($("activeQThread"))$("activeQThread").classList.add("hidden");
  if($("activeChat"))$("activeChat").classList.add("hidden");
  if($("activeGroup"))$("activeGroup").classList.add("hidden");
  if($("emptyChat"))$("emptyChat").classList.remove("hidden");
  window.scrollTo({top:0,behavior:"instant"});
  renderChats(true);
  loadChats().catch(()=>{});
  if(pushHistory)history.pushState({view:"chats"},"","#chats");
}

function setView(name){
  rememberChatList305();
  qsa(".view").forEach(v=>v.classList.remove("active"));
  if(name!=="chats"){++conversationEpoch300;$("globalQOrb")?.classList.remove("q2106-hide-orb");}
  const target=$(`view-${name}`);if(!target)return;
  target.classList.add("active");
  document.body.classList.toggle("v307-admin-active",name==="q-admin");
  if(name!=="q-admin")window.v307LeaveAdmin?.();
  document.body.classList.toggle("v302-predict-active",name==="q-predict");
  if(name!=="chats"){
    document.body.classList.remove("v300-conversation","v305-chat-list");
    window.scrollTo(0,0);
  }else{
    const open=!!document.querySelector(".chat-layout")?.classList.contains("open-chat");
    document.body.classList.toggle("v300-conversation",open);
    document.body.classList.toggle("v305-chat-list",!open);
  }
  const secondary=["trust","business","activity","money","me","q-admin","networker"];
  const navName=(name==="updates"||name==="meetings"||name==="q-creators"||name==="professional-inbox")?"chats":(secondary.includes(name)?"more":(name==="agent"?"q-economy":name));
  qsa("#nav button").forEach(b=>b.classList.toggle("active",b.dataset.view===navName));
  const meta={
    chats:["Chats","Search conversations or ask Q."],
    meetings:["Q Meetings","Host private HD meetings & screen sharing."],
    updates:["Updates","LEMMIQ Status — text, photo and video for 24 hours."],
    agent:["Q","Ask across chats, groups, voice-note transcripts and Social IQ memory."],
    calls:["Calls","Voice and video call history."],
    more:["More","Account, Q tools and support."],
    networker:["My Network Business","Referrals, package sales, rank and requests."],
    trust:["LEMMIQ Trust","Fact / Scam Check with saved history."],
    business:["Business Agent","Teach LEMMIQ how your business operates."],
    activity:["Activity","Detected phone activity synced by your Android companion."],
    money:["Money","Review and correct notification-derived payment insights."],
    me:["Me","Your profile photo, account and LEMMIQ access."],
    "q-economy":["Q Economy","Wallet, mining, subscriptions, referrals and Q Market."],
    "q-predict":["Q Earning","Q Earning wallet · Predict, Trading Pools, Business Packages and Q Exchange."],
    "q-admin":["Q Admin","Treasury, Q Predict, USDT payments, marketplace and economy controls."],
    "q-creators":["Q Creators","Discover, follow and support professional creators."],
    "professional-inbox":["Professional Creator Inbox","Paid creator messages separate from your personal chats."]
  }[name]||["LEMMIQ","Messaging with social IQ."];
  $("pageTitle").textContent=meta[0];$("pageSub").textContent=meta[1];
  if(name==="chats")restoreChatList305();
  refreshView(name);
}
async function refreshView(name){
  try{
    if(name==="chats") await loadChats();
    if(name==="updates") await loadStatuses();
    if(name==="agent") await loadAgentV24();
    if(name==="calls") await loadCalls();
    if(name==="trust") await loadTrustHistory();
    if(name==="business") await loadBusiness();
    if(name==="activity") await loadActivity();
    if(name==="money") await loadMoney();
    if(name==="me") renderMeAvatar();
    if(name==="q-economy" && window.loadQEconomy) await window.loadQEconomy();
    if(name==="q-creators" && window.loadQCreators) await window.loadQCreators();
    if(name==="q-predict" && window.loadQPredict) await window.loadQPredict();
    if(name==="q-admin" && window.loadQAdmin) await window.loadQAdmin();
  }catch(e){toast(e.message,true)}
}
function refreshCurrent(){
  const active=document.querySelector(".view.active")?.id?.replace("view-","")||"chats";
  refreshView(active);
}

async function connectSocket(){
  /* LEMMIQ_V21316_SOCKET */
  if(!state.token)return;
  const serial=(Number(window.__lemmiqWsSerial)||0)+1;
  window.__lemmiqWsSerial=serial;
  const tokenAtStart=state.token;
  if(window.__lemmiqWsReconnect)clearTimeout(window.__lemmiqWsReconnect);
  if(window.__wsPing)clearInterval(window.__wsPing);
  if(state.socket)try{state.socket.close()}catch{}
  const scheduleRetry=()=>{
    if(serial!==window.__lemmiqWsSerial||state.token!==tokenAtStart)return;
    window.__lemmiqWsAttempts=Math.min(7,(window.__lemmiqWsAttempts||0)+1);
    const delayMs=Math.min(30000,1500*2**(window.__lemmiqWsAttempts-1))+Math.round(Math.random()*500);
    window.__lemmiqWsReconnect=setTimeout(()=>{if(state.token===tokenAtStart)connectSocket()},delayMs);
  };
  let ticket;
  try{({ticket}=await api("/v21316/ws-ticket",{method:"POST"}));}
  catch(e){$("socketDot").classList.remove("on");$("socketText").textContent="offline";scheduleRetry();return;}
  if(!ticket||serial!==window.__lemmiqWsSerial||state.token!==tokenAtStart)return;
  const proto=location.protocol==="https:"?"wss":"ws";
  const ws=new WebSocket(`${proto}://${location.host}/ws`,["lemmiq.v1",`ticket.${ticket}`]);
  state.socket=ws;
  ws.onopen=()=>{
    if(state.socket!==ws)return;
    window.__lemmiqWsAttempts=0;
    $("socketDot").classList.add("on");$("socketText").textContent="connected";ws.send("hello");
  };
  ws.onclose=()=>{
    if(state.socket!==ws)return;
    $("socketDot").classList.remove("on");$("socketText").textContent="offline";
    if(window.__wsPing)clearInterval(window.__wsPing);
    scheduleRetry();
  };
  ws.onerror=()=>{};
  ws.onmessage=async ev=>{
    try{
      const p=JSON.parse(ev.data);
      if(p.type==='q_action310'){await loadQThread();if(!$("activeQThread").classList.contains("hidden")&&!$("qThreadList").querySelector("textarea:focus"))renderQThread();renderChats();return;}
      // V2135_PROFILE_UPDATED_HOOK: contact avatar changed
      if(p.type === "profile_updated"){
        await loadChats(true).catch(()=>{});
        const current=state.activeChat && state.chats.find(c=>c.id===state.activeChat.id);
        if(current){
          state.activeChat=current;
          const avatar=document.getElementById("chatAvatar");
          if(avatar)avatar.innerHTML=current.other_user.avatar_url
            ? `<img src="${escapeHtml(current.other_user.avatar_url)}" alt="">`
            : escapeHtml(initials(current.other_user.display_name));
        }
        return;
      }
      if(p.type==="message"){
        if(p.data?.chat_id&&p.data?.id){
          const cached=state.chatCache.get(p.data.chat_id);
          if(cached&&!cached.some(m=>m.id===p.data.id)){cached.push(p.data);if(cached.length>state.messagePageSize*2)cached.splice(0,cached.length-state.messagePageSize*2);}
        }
        if(state.activeChat&&p.data?.chat_id===state.activeChat.id&&p.data?.id&&!state.messages.some(m=>m.id===p.data.id)){
          const host=$("messageList"),near=host.scrollHeight-host.scrollTop-host.clientHeight<160;state.messages.push(p.data);renderMessages(near);
        }
        scheduleChatListRefresh();
      }else if(p.type==="message_update"){
        if(state.activeChat&&p.data?.chat_id===state.activeChat.id){
          state.messages=state.messages.map(m=>m.id===p.data.id?p.data:m);renderMessages(false);
        }
        scheduleChatListRefresh();
      }else if(p.type==="group_photo_updated"){
        const gid=Number(p.group_id);
        state.groupCache.delete(gid);scheduleChatListRefresh();
        if(state.activeGroup?.id===gid){
          try{const g=await api('/v24/groups/'+gid);if(state.activeGroup?.id===gid){state.activeGroup=g;$("groupAvatar").innerHTML=g.photo_url?`<img data-group-photo="${escapeHtml(g.photo_url)}" alt="">`:escapeHtml(initials(g.name));window.v610GroupPhotos?.()}}catch{}
        }
      }else if(p.type==="group_meta_updated"){
        window.v602OnGroupMetaUpdated?.(p.group_id);
      }else if(p.type==="group_message"){
        if(state.activeGroup&&p.group_id===state.activeGroup.id&&p.data?.id&&!state.groupMessages.some(m=>m.id===p.data.id)){
          const host=$("groupMessageList"),near=host.scrollHeight-host.scrollTop-host.clientHeight<130;state.groupMessages.push(p.data);renderGroupMessages(near);
        }
        scheduleChatListRefresh();
      }else if(p.type==="group_message_update"){
        if(state.activeGroup&&p.group_id===state.activeGroup.id&&p.data?.id){
          state.groupMessages=state.groupMessages.map(m=>m.id===p.data.id?p.data:m);renderGroupMessages(false);
        }
        scheduleChatListRefresh();
      }else if(["q_coordination_request","q_coordination_response","q_coordination_closed"].includes(p.type)){
        await loadQThread();
        if(!$("activeQThread")?.classList.contains("hidden"))renderQThread();
        await loadAgentV24().catch(()=>{});
      }else if(p.type==="incoming_call"){
        showIncomingCall(p);
      }else if(p.type==="call_answered"&&state.callId===p.call_id){
        onRemoteAnswered();
      }else if((p.type==="call_declined"||p.type==="call_ended")&&state.callId===p.call_id){
        stopRing();clearInterval(state.callTimerHandle);clearTimeout(state.callTimeoutHandle);
        $("callState").textContent=p.type==="call_declined"?"Declined":"Call ended";
        setTimeout(()=>endVoiceCall(false),700);
      }
    }catch{}
  };
  window.__wsPing=setInterval(()=>{if(ws.readyState===1)ws.send("ping")},20000);
}

async function loadQThread(){
  state.qThread=await api("/v2106/q/thread").catch(()=>({unread_count:0,items:[]}));
  return state.qThread;
}
async function loadChats(force=false){
  const now=Date.now();
  if(!force && state.chatListLoadedAt && (now-state.chatListLoadedAt)<6000){
    renderChats();return;
  }
  if(state.chatListInflight)return state.chatListInflight;
  state.chatListInflight=(async()=>{
    const [chats,groups,qThread]=await Promise.all([api("/v21315/chats"),api("/v24/groups"),loadQThread()]);
    state.chats=chats.map(c=>({...c,draft_text:drafts5.get(c.id)||""}));state.groups=groups;state.qThread=qThread||state.qThread;
    state.chatListLoadedAt=Date.now();
    renderChats();
  })();
  try{await state.chatListInflight}finally{state.chatListInflight=null}
}
function scheduleChatListRefresh(){
  clearTimeout(window.__lemmiqChatListRefresh);
  window.__lemmiqChatListRefresh=setTimeout(()=>loadChats(true).catch(()=>{}),800);
}
function renderChats(restore305=false){
  if(restore305!==true)rememberChatList305();
  const query=($("chatFilter")?.value||"").toLowerCase().trim();
  let rows=[
    ...state.chats.map(c=>({kind:"chat",data:c,updated:c.updated_at||"",unread:c.unread||0,pinned:!!c.pinned,
      hay:`${c.other_user.display_name} ${c.other_user.username} ${c.last_message||""} ${c.draft_text||""}`.toLowerCase()})),
    ...state.groups.map(g=>({kind:"group",data:g,updated:g.updated_at||"",unread:g.unread||0,pinned:false,
      hay:`${g.name} ${g.last_message||""} ${(g.members||[]).map(m=>m.username).join(" ")}`.toLowerCase()}))
  ];
  rows=rows.filter(r=>r.hay.includes(query));
  if(state.chatFilterMode==="UNREAD")rows=rows.filter(r=>r.unread>0);
  if(state.chatFilterMode==="GROUPS")rows=rows.filter(r=>r.kind==="group");
  rows.sort((a,b)=>(Number(b.pinned)-Number(a.pinned))||(new Date(b.updated)-new Date(a.updated)));
  const el=$("conversationList");if(!el)return;
  const qp=(state.qThread?.items||[])[0];
  const qHay=`q lemmiq assistant ${qp?.title||""} ${qp?.body||""}`.toLowerCase();
  const qVisible=state.chatFilterMode!=="GROUPS" && (state.chatFilterMode!=="UNREAD" || Number(state.qThread?.unread_count||0)>0) && qHay.includes(query);
  const qRow=qVisible?`<button class="chat-row q-thread-row" onclick="openQThread()"><span class="avatar q-thread-avatar">Q</span><span class="body"><strong>Q · LEMMIQ Assistant</strong><small>${escapeHtml(qp?.body||"Q requests, results and coordination updates")}</small></span>${state.qThread?.unread_count?`<span class="badge">${state.qThread.unread_count}</span>`:""}</button>`:"";
  const normalRows=rows.length?rows.map(r=>{
    if(r.kind==="group"){
      const g=r.data;
      const av=g.photo_url?`<span class="avatar v2135-avatar"><span class="v2135-initial">${escapeHtml(initials(g.name))}</span><img data-group-photo="${escapeHtml(g.photo_url)}" alt=""></span>`:`<span class="avatar">${escapeHtml(initials(g.name))}</span>`;
      return `<button class="chat-row ${state.activeGroup?.id===g.id?"active":""}" onclick="openGroup(${g.id})">${av}
        <span class="body"><strong>${g.favourite?"⭐ ":""}${g.muted?"🔕 ":""}${escapeHtml(g.name)}</strong><small>${g.member_count} members · ${escapeHtml(g.last_message||"New group")}</small></span>
        ${g.unread?`<span class="badge">${g.unread}</span>`:""}</button>`;
    }
    const c=r.data,draft=c.draft_text?`Draft: ${c.draft_text}`:(c.last_message||"Start chatting");
    return `<button class="chat-row ${state.activeChat?.id===c.id?"active":""}" onclick="openChat(${c.id})">${avatarHtml(c.other_user)}
      <span class="body"><strong>${c.pinned?"📌 ":""}${c.favourite?"⭐ ":""}${escapeHtml(c.other_user.display_name)}</strong><small>${escapeHtml(draft)}</small></span>
      ${c.unread?`<span class="badge">${c.unread}</span>`:""}</button>`;
  }).join(""):``;
  el.innerHTML=qRow+normalRows || `<div class="empty-state"><p>No matching conversations.</p></div>`;
  window.v610GroupPhotos?.();
  restoreChatList305();
}
async function openQThread(){
  rememberChatList305();
  const epoch=++conversationEpoch300,token=state.token;
  state.activeChat=null;state.activeGroup=null;state.replyTo=null;
  $("globalQOrb")?.classList.add("q2106-hide-orb");
  await loadQThread();
  if(epoch!==conversationEpoch300||token!==state.token)return;
  $("emptyChat").classList.add("hidden");$("activeChat").classList.add("hidden");$("activeGroup").classList.add("hidden");$("activeQThread").classList.remove("hidden");
  document.querySelector(".chat-layout")?.classList.add("open-chat");
  renderQThread();
  await api("/v2106/q/thread/read",{method:"POST"}).catch(()=>{});
  state.qThread.unread_count=0;renderChats();
  if(location.hash!=="#q-thread")history.pushState({view:"chats",qThread:true},"","#q-thread");
}
let qFilter310='ALL';
const labels310={BUSINESS:'Business',CREATORS:'Creators',PREDICT:'Predict',ECONOMY:'Economy'};
function actionCard310(x){
 const id=Number(x.action_id),pending=x.status==='PENDING';
 return `<article class="q-thread-card q310-card ${pending?'needs-response':''}"><div class="q-thread-card-head"><strong>${escapeHtml(labels310[x.category]||'Q Assistant')}</strong><span>${escapeHtml(x.status)}</span></div><h4>${escapeHtml(x.title)}</h4><p>${escapeHtml(x.body)}</p>${x.reason?`<small>${escapeHtml(x.reason)}</small>`:''}${x.acknowledged?'<p class="micro">Customer acknowledgement recorded.</p>':''}${pending?`<label>Reviewed reply<textarea data-q310-draft="${id}" rows="4" maxlength="1800" placeholder="Write or review a reply">${escapeHtml(x.draft||'')}</textarea></label><div class="q310-buttons"><button class="primary" data-q310-action="SEND" data-id="${id}">Approve &amp; send</button><button class="ghost" data-q310-action="DISMISS" data-id="${id}">Dismiss</button></div>`:''}<div class="q310-buttons">${x.chat_id?`<button class="ghost" data-q310-chat="${Number(x.chat_id)}">Open chat</button>`:''}${x.category!=='BUSINESS'?`<button class="ghost" data-q311-id="${id}" data-q310-view="${x.category==='ECONOMY'?'q-economy':x.category==='CREATORS'?'q-creators':'q-predict'}">Open ${escapeHtml(labels310[x.category])}</button>`:''}</div><small>${escapeHtml(String(x.created_at||'').replace('T',' ').slice(0,19))}</small></article>`;
}
function bind310(host){
 host.querySelectorAll('[data-q310-action]').forEach(b=>b.onclick=async()=>{const id=Number(b.dataset.id),action=b.dataset.q310Action,text=host.querySelector(`[data-q310-draft="${id}"]`)?.value.trim()||'';if(action==='SEND'&&!text)return toast('Enter a reviewed reply',true);if(!confirm(action==='SEND'?'Confirm you reviewed this reply and want to send it?':'Dismiss this review?'))return;const token=state.token;b.disabled=true;try{await api(`/v310/q/actions/${id}/decision`,{method:'POST',body:JSON.stringify({action,text})});if(token!==state.token)return;await loadQThread();renderQThread();renderChats();toast('Action recorded')}catch(e){toast(e.message,true)}finally{b.disabled=false}});
 host.querySelectorAll('[data-q310-chat]').forEach(b=>b.onclick=()=>openChat(Number(b.dataset.q310Chat)));
 host.querySelectorAll('[data-q310-view]').forEach(b=>b.onclick=()=>{const row=(state.qThread?.items||[]).find(x=>x.action_id===Number(b.dataset.q311Id));if(row?.market_id&&row.wallet_mode&&window.openPredictResult311)window.openPredictResult311(row.wallet_mode,row.market_id);else setView(b.dataset.q310View)});
 host.querySelectorAll('[data-q310-filter]').forEach(b=>b.onclick=()=>{qFilter310=b.dataset.q310Filter;renderQThread()});
 host.querySelector('[data-q310-prefs]')?.addEventListener('click',prefs310);
 host.querySelector('[data-q310-refresh]')?.addEventListener('click',async()=>{await loadQThread();renderQThread();renderChats()});
}
async function prefs310(){try{const t=state.token,p=await api('/v310/q/actions/preferences');if(t!==state.token)return;const fields={economy:'Daily Q Economy activity',results:'My prediction results',creators:'New mainstream creators (digest)',markets:'New demo markets (digest)',acknowledgement:'Automatic customer acknowledgement'};openModal(`<h3>Q Assistant preferences</h3>${Object.entries(fields).map(([k,v])=>`<label class="biz-toggle308">${v}<input type="checkbox" data-q310-pref="${k}" ${p[k]?'checked':''}></label>`).join('')}<p class="micro">Business review requests stay private in your Q thread. Discovery is optional. Existing Q quiet hours apply to discovery and economy updates.</p><button id="save310prefs" class="primary">Save preferences</button>`);$('save310prefs').onclick=async()=>{if(t!==state.token)return;const body=Object.fromEntries([...document.querySelectorAll('[data-q310-pref]')].map(x=>[x.dataset.q310Pref,x.checked]));try{await api('/v310/q/actions/preferences',{method:'PUT',body:JSON.stringify(body)});closeModal();await loadQThread();renderQThread()}catch(e){toast(e.message,true)}}}catch(e){toast(e.message,true)}}
function toolbar310(rows){const pending=rows.filter(x=>x.kind==='ACTION310'&&x.status==='PENDING').length;return `<div class="q310-toolbar"><div class="q310-buttons"><strong>Q Action Centre (${pending} pending)</strong><button class="ghost" data-q310-refresh>Refresh</button><button class="ghost" data-q310-prefs>Preferences</button></div><div class="q310-filters">${['ALL','PENDING','BUSINESS','CREATORS','PREDICT','ECONOMY','LEGACY'].map(k=>`<button class="ghost ${qFilter310===k?'on':''}" data-q310-filter="${k}">${escapeHtml({ALL:'All',PENDING:'Action required',LEGACY:'Q-to-Q / Catch-up'}[k]||labels310[k]||k)}</button>`).join('')}</div></div>`;}

function renderQThread(){
  const host=$("qThreadList");if(!host)return;
  const all=state.qThread?.items||[];
  const rows=all.filter(x=>qFilter310==='ALL'||(qFilter310==='PENDING'?x.status==='PENDING':qFilter310==='LEGACY'?x.kind!=='ACTION310':x.category===qFilter310));
  host.innerHTML=toolbar310(all)+(rows.length?rows.map(item=>{
    if(item.kind==='ACTION310')return actionCard310(item);
    const options=(item.options||[]).slice(0,4);
    const status=item.kind==="ASSISTANT"?"Catch-up":item.can_respond?"Needs your response":item.mine&&item.status==="PENDING"?`Waiting for ${escapeHtml(item.other_user?.display_name||"contact")}`:item.status==="RESPONDED"?(item.mine?"Response received":"You responded"):item.status==="CLOSED"?"Closed":item.status;
    return `<div class="q-thread-card ${item.can_respond?"needs-response":""}"><div class="q-thread-card-head"><strong>${item.kind==="ASSISTANT"?"Q · Assistant":"Q ↔ Q"}</strong><span>${escapeHtml(status)}</span></div><h4>${escapeHtml(item.title)}</h4><p>${escapeHtml(item.body)}</p>${item.can_respond?`<div class="q-thread-options">${options.map(o=>`<button class="ghost" data-qthread-choice="${item.request_id}" data-choice="${escapeHtml(o)}">${escapeHtml(o)}</button>`).join("")}</div><div class="q-thread-reply"><input data-qthread-input="${item.request_id}" placeholder="Reply to Q…"><button class="primary" data-qthread-send="${item.request_id}">Send</button></div>`:""}${item.can_cancel?`<button class="mini" data-qthread-cancel="${escapeHtml(item.request_key||"")}">Cancel request</button>`:""}<small>${escapeHtml(String(item.created_at||"").replace("T"," ").slice(0,19))}</small></div>`;
  }).join(""):`<div class="empty-state"><h3>Q</h3><p>No Q updates yet.</p></div>`);
  bind310(host);
  host.querySelectorAll("[data-qthread-choice]").forEach(b=>b.onclick=()=>respondQThread(Number(b.dataset.qthreadChoice),b.dataset.choice||""));
  host.querySelectorAll("[data-qthread-send]").forEach(b=>b.onclick=()=>{const id=Number(b.dataset.qthreadSend),inp=host.querySelector(`[data-qthread-input="${id}"]`);const val=(inp?.value||"").trim();if(val)respondQThread(id,val)});
  host.querySelectorAll("[data-qthread-cancel]").forEach(b=>b.onclick=()=>cancelQThread(b.dataset.qthreadCancel||""));
  host.scrollTop=0;
}
async function respondQThread(id,choice){
  try{await api(`/v27/q/coordination/${id}/respond`,{method:"POST",body:JSON.stringify({choice,note:""})});await loadQThread();renderQThread();renderChats();toast("Response sent to Q")}
  catch(e){toast(e.message,true)}
}
async function cancelQThread(key){
  if(!key)return;try{await api(`/v27/q/coordination/${encodeURIComponent(key)}`,{method:"DELETE"});await loadQThread();renderQThread();renderChats();toast("Q-to-Q request cancelled")}
  catch(e){toast(e.message,true)}
}
function _cacheChatMessages(cid, rows){
  state.chatCache.set(cid, rows.slice(-state.messagePageSize));
  while(state.chatCache.size>25){state.chatCache.delete(state.chatCache.keys().next().value)}
}
async function openChat(cid,mark=true){
  rememberChatList305();
  const epoch=++conversationEpoch300,token=state.token;
  let chat=state.chats.find(x=>x.id===cid);
  if(!chat){await loadChats();chat=state.chats.find(x=>x.id===cid)}
  if(!chat||epoch!==conversationEpoch300||token!==state.token)return;
  const cached=state.chatCache.get(cid);
  state.activeGroup=null;state.activeChat=chat;state.replyTo=null;state.messages=cached?[...cached]:[];state.chatCalls=[];
  state.chatHasMore=cached?cached.length>=state.messagePageSize:false;
  $("globalQOrb")?.classList.add("q2106-hide-orb");
  // Show chat shell immediately (0ms perceived latency) instead of waiting blankly on network
  $("emptyChat").classList.add("hidden");$("activeQThread")?.classList.add("hidden");$("activeGroup").classList.add("hidden");$("activeChat").classList.remove("hidden");
  $("chatName").textContent=chat.other_user.display_name;
  $("chatMeta").textContent=`@${chat.other_user.username} · ${chat.category} · AI ${chat.ai_mode}`;
  $("chatAvatar").innerHTML=chat.other_user.avatar_url?`<img src="${escapeHtml(chat.other_user.avatar_url)}" alt="">`:escapeHtml(initials(chat.other_user.display_name));
  businessState309=null;$("bizStatus309").hidden=true;
  discardSuggestion();
  $("assistBar").classList.add("hidden");
  $("messageInput").value=chat.draft_text||"";
  clearReplyPreview();
  document.querySelector(".chat-layout").classList.add("open-chat");
  document.body.classList.add("v300-conversation");
  document.body.classList.remove("v305-chat-list");
  if(cached&&cached.length){
    renderMessages(true);
  }else{
    $("messageList").innerHTML=`<div class="empty-state" style="padding:28px"><p class="micro">Loading latest messages…</p></div>`;
  }
  if(mark&&location.hash!==`#chat-${cid}`)history.pushState({view:"chats",chatId:cid},"",`#chat-${cid}`);
  renderChats();

  // Fetch latest messages first without blocking on calls or business badge
  const messages=await api(`/v21315/chats/${cid}/messages?limit=${state.messagePageSize}`);
  if(epoch!==conversationEpoch300||token!==state.token||state.activeChat?.id!==cid)return;
  const received=new Map(messages.map(m=>[m.id,m]));
  for(const m of state.messages)if(m.chat_id===cid&&m.id<0)received.set(m.id,m);
  state.messages=[...received.values()].sort((a,b)=>a.id-b.id);
  state.chatHasMore=messages.length>=state.messagePageSize;
  _cacheChatMessages(cid, state.messages.filter(m=>m.id>0));
  renderMessages(true);

  if(mark){
    if(chat.unread>0){chat.unread=0;renderChats();}
    api(`/chats/${cid}/read`,{method:"POST"}).catch(()=>{});
  }
  refreshBusinessBadge308(chat.id);
  // Load call events asynchronously so they never slow down opening messages
  api(`/v24/chats/${cid}/calls`).then(calls=>{
    if(epoch!==conversationEpoch300||token!==state.token||state.activeChat?.id!==cid)return;
    if(!Array.isArray(calls)||!calls.length)return;
    const host=$("messageList"),near=host?(host.scrollHeight-host.scrollTop-host.clientHeight<180):true;
    state.chatCalls=calls;
    renderMessages(near);
  }).catch(()=>{});
}
function isImageAttachment(a){
  const mime=String(a?.mime_type||"").toLowerCase(),name=String(a?.name||"").toLowerCase();
  return a?.kind==="PHOTO" || mime.startsWith("image/") || /\.(jpe?g|png|webp|gif)$/i.test(name);
}
function mediaPreviewHtml(messageId,a,isGroup=false){
  const name=escapeHtml(a?.name||"Photo"),kind=isGroup?"group":"direct";
  const endpoint=isGroup?`/v24/group-media/${messageId}/thumb`:`/v21316/media/thumb/${messageId}`;
  return `<div class="v318-photo-wrap" data-kind="${kind}" data-id="${Number(messageId)}"><button class="lemmiq-media-preview" data-media-endpoint="${escapeHtml(endpoint)}" data-media-name="${name}" data-kind="${kind}" data-id="${Number(messageId)}" aria-label="Open photo"><span class="lemmiq-media-loading">Loading photo…</span></button><div class="v318-photo-actions"><button type="button" data-v318-vision>Q Vision</button><button type="button" class="v2122-edit-trigger" data-source="${Number(messageId)}" data-v318-edit>Edit with Q</button><button type="button" data-v318-menu aria-label="Photo actions">⋯</button></div></div>`;
}
/* LEMMIQ_V21315_LAZY_MEDIA */
const previewJobs=[];
let previewActive=0;
async function hydrateVisiblePreview(btn){
  const endpoint=btn.dataset.mediaEndpoint,token=state.token;
  try{
    let src=state.mediaBlobUrls.get(endpoint);
    if(!src){
      const r=await fetch(endpoint,{headers:authHeaders(),cache:"no-store"});
      if(!r.ok)throw new Error(`HTTP ${r.status}`);
      const blob=await r.blob();
      if(token!==state.token||!btn.isConnected)return;
      if(!String(blob.type||"").startsWith("image/"))throw new Error("Not an image");
      // Bounded thumbnail cache; do not cache original photo blobs.
      src=URL.createObjectURL(blob);state.mediaBlobUrls.set(endpoint,src);
      while(state.mediaBlobUrls.size>160){const k=state.mediaBlobUrls.keys().next().value;URL.revokeObjectURL(state.mediaBlobUrls.get(k));state.mediaBlobUrls.delete(k)}
    }
    if(!btn.isConnected||token!==state.token)return;
    const listHost=btn.closest('.messages');
    const wasNearBottom=listHost?(listHost.scrollHeight-listHost.scrollTop-listHost.clientHeight<260):false;
    btn.innerHTML=`<img src="${src}" alt="${escapeHtml(btn.dataset.mediaName||"Photo")}" loading="lazy" decoding="async">`;
    const img=btn.querySelector('img');
    if(img&&wasNearBottom&&listHost){img.addEventListener('load',()=>{listHost.scrollTop=listHost.scrollHeight},{once:true})}
    btn.onclick=()=>window.v318Media?.show(btn.dataset.kind,Number(btn.dataset.id));
  }catch{
    if(!btn.isConnected||token!==state.token)return;
    btn.classList.add("failed");btn.innerHTML=`<span>Photo unavailable · Retry</span>`;
    btn.onclick=()=>{delete btn.dataset.loaded;btn.classList.remove("failed");enqueuePreview(btn)};
  }
}
function pumpPreviewJobs(){
  while(previewActive<3&&previewJobs.length){
    const btn=previewJobs.shift();
    if(!btn.isConnected)continue;
    previewActive++;
    hydrateVisiblePreview(btn).finally(()=>{previewActive--;pumpPreviewJobs()});
  }
}
function enqueuePreview(btn){
  if(btn.dataset.loaded)return;
  btn.dataset.loaded="1";
  previewJobs.push(btn);
  pumpPreviewJobs();
}
const mediaPreviewObserver=typeof IntersectionObserver!=="undefined"?new IntersectionObserver(entries=>{
  for(const entry of entries)if(entry.isIntersecting){
    mediaPreviewObserver.unobserve(entry.target);enqueuePreview(entry.target);
  }
},{rootMargin:"250px"}):null;
function hydrateMediaPreviews(hostId){
  const host=$(hostId);if(!host)return;
  window.v318Media?.bind(host);
  host.querySelectorAll(".lemmiq-media-preview:not([data-loaded])").forEach(btn=>{
    if(mediaPreviewObserver)mediaPreviewObserver.observe(btn);else enqueuePreview(btn);
  });
}
function openMediaLightbox(src,name="Photo"){
  let box=$("lemmiqMediaLightbox");
  if(!box){
    box=document.createElement("div");box.id="lemmiqMediaLightbox";box.className="lemmiq-media-lightbox hidden";
    box.innerHTML=`<button class="lemmiq-media-close" aria-label="Close">×</button><img alt="">`;
    document.body.appendChild(box);
    box.querySelector(".lemmiq-media-close").onclick=()=>box.classList.add("hidden");
    box.onclick=e=>{if(e.target===box)box.classList.add("hidden")};
    document.addEventListener("keydown",e=>{if(e.key==="Escape")box.classList.add("hidden")});
  }
  box.querySelector("img").src=src;box.querySelector("img").alt=name;box.classList.remove("hidden");
}
async function loadOlderMessages(){
  if(!state.activeChat||!state.chatHasMore||!state.messages.length)return;
  const epoch=conversationEpoch300,token=state.token,cid=state.activeChat.id;
  const host=$("messageList"),beforeHeight=host?.scrollHeight||0,before=state.messages[0].id;
  const rows=await api(`/v21315/chats/${state.activeChat.id}/messages?limit=${state.messagePageSize}&before=${before}`);
  if(epoch!==conversationEpoch300||token!==state.token||state.activeChat?.id!==cid)return;
  state.chatHasMore=rows.length>=state.messagePageSize;
  const known=new Set(state.messages.map(x=>x.id));
  state.messages=[...rows.filter(x=>!known.has(x.id)),...state.messages];
  renderMessages(false);

}
window.loadOlderMessages=loadOlderMessages;
function formatChatText300(text){return escapeHtml(text||"").replace(/\*\*([^*\n]+)\*\*/g,"<strong>$1</strong>").replace(/\n/g,"<br>")}
function fileCard300(mid,a,kind){const name=a.name||a.kind||"Attachment",size=Number(a.size_bytes)||0,type=a.mime_type==='application/pdf'?'PDF':a.kind||'FILE';return `<button type="button" class="ghost v300-file-card" data-v300-file="${Number(mid)}" data-kind="${kind}" data-name="${escapeHtml(name)}"><span>📎</span><span><strong>${escapeHtml(name)}</strong><small>${escapeHtml(type)}${size>0?' · '+Math.max(1,Math.round(size/1024)).toLocaleString()+' KB':''}</small></span></button>`}
// V306: preserve first visible message through DOM updates, jump before paint.
function v306Snapshot(host){
  const rect=host.getBoundingClientRect();const el=[...host.querySelectorAll('[data-mid]')].find(e=>e.getBoundingClientRect().bottom>rect.top);
  return {top:host.scrollTop,id:el?.dataset.mid,offset:el?el.getBoundingClientRect().top-rect.top:0};
}
let v306SuppressPagingUntil=0;
function v306SnapBottom(host){
  if(!host)return;
  v306SuppressPagingUntil=Date.now()+550;
  host.scrollTop=host.scrollHeight;
  requestAnimationFrame(()=>{
    host.scrollTop=host.scrollHeight;
    v306JumpUpdate(host);
  });
  setTimeout(()=>{
    if(host.isConnected && host.scrollHeight-host.scrollTop-host.clientHeight<480){
      host.scrollTop=host.scrollHeight;
      v306JumpUpdate(host);
    }
  },90);
}
function v306Restore(host,snapshot,latest){
  if(latest){v306SnapBottom(host);}
  else {const el=snapshot.id?[...host.querySelectorAll('[data-mid]')].find(e=>e.dataset.mid===snapshot.id):null;
    host.scrollTop=el?host.scrollTop+el.getBoundingClientRect().top-host.getBoundingClientRect().top-snapshot.offset:snapshot.top;}
  v306JumpUpdate(host);
}
const v306Paging=new Map();
function v306JumpUpdate(host){
  const id=host.id+'Jump306';let button=document.getElementById(id);
  if(!button){button=document.createElement('button');button.id=id;button.type='button';button.className='v306-jump ghost';button.textContent='↓ Latest';button.onclick=()=>{v306SnapBottom(host)};host.parentElement.appendChild(button);}
  button.hidden=host.scrollHeight-host.scrollTop-host.clientHeight<130;
}
function v306Listen(host,group){host.addEventListener('scroll',()=>{v306JumpUpdate(host);if(Date.now()<v306SuppressPagingUntil||host.scrollTop>80||host.clientHeight===0)return;
  const key=conversationEpoch300+':'+host.id,has=group?state.groupHasMore:state.chatHasMore;
  if(!has||v306Paging.has(key))return;
  const p=Promise.resolve().then(()=>group?loadOlderGroupMessages():loadOlderMessages()).catch(e=>toast(e.message,true)).finally(()=>v306Paging.delete(key));v306Paging.set(key,p);
},{passive:true});}
function renderMessages(scrollToBottom=true){
  const host306=$("messageList"),snap306=v306Snapshot(host306);
  const me=state.user?.id,items=[];
  (state.messages||[]).forEach(m=>items.push({type:"message",at:m.created_at,m}));
  (state.chatCalls||[]).forEach(c=>items.push({type:"call",at:c.started_at,c}));
  items.sort((a,b)=>new Date(a.at)-new Date(b.at));
  let lastDay="",html="";
  for(const item of items){
    const day=friendlyDay(item.at);
    if(day!==lastDay){html+=`<div class="date-separator"><span>${escapeHtml(day)}</span></div>`;lastDay=day}
    if(item.type==="call"){
      const c=item.c;
      const kind=String(c.call_type||"VOICE").toUpperCase()==="VIDEO"?"video call":"voice call";
      const label=c.status==="MISSED"?`Missed ${kind}`:c.status==="DECLINED"?`${kind[0].toUpperCase()+kind.slice(1)} · declined`:c.status==="RINGING"?`${kind[0].toUpperCase()+kind.slice(1)} · no answer`:(kind[0].toUpperCase()+kind.slice(1));
      const detail=c.duration_seconds?`${formatDuration(c.duration_seconds)} · ${timeOnly(c.started_at)}`:timeOnly(c.started_at);
      html+=`<div class="msg call-event"><strong>📞 ${label}</strong><div class="micro">${detail}</div></div>`;
      continue;
    }
    const m=item.m,mine=m.sender_id===me,a=m.attachment;const photo=Boolean(a?.media_id&&isImageAttachment(a)&&!m.deleted_for_everyone);let attach="";
    if(a?.kind==="CONTACT")attach=`<div class="answer-box">👤 <strong>${escapeHtml(a.contact_name)}</strong><br><small>${escapeHtml(a.contact_phone)}</small></div>`;
    else if(a?.kind==="VOICE")attach=`<div class="voice-note"><button class="mini" onclick="loadVoice(${m.id},false,this)">▶ ${Math.round((a.duration_ms||0)/1000)}s</button><button class="mini" onclick="voiceAI(${m.id})">Q</button></div>${a.transcript?`<div class="micro">Transcript: ${escapeHtml(a.transcript)}</div>`:""}`;
    else if(a?.media_id&&isImageAttachment(a))attach=mediaPreviewHtml(m.id,a,false);
    else if(a?.media_id)attach=fileCard300(m.id,a,"direct");
    const quote=m.reply_to?`<div class="reply-quote">${escapeHtml(m.reply_to.text||"")}</div>`:"";
    const reactions=(m.reactions||[]).map(r=>`<button class="reaction-pill" onclick="reactMessage(${m.id},'${escapeHtml(r.emoji)}')">${escapeHtml(r.emoji)} ${r.count}</button>`).join("");
    html+=`<div class="msg ${mine?"mine":"theirs"}${photo?" v318-photo-msg":""}" data-mid="${m.id}">
      <button class="mini msg-action-trigger message-menu" aria-label="Message actions" onclick="event.stopPropagation();openMessageMenu(${m.id})">⋯</button>
      ${m.forwarded?`<div class="v318-forwarded">↗ Forwarded</div>`:""}${m.ai_generated&&!photo?`<div class="micro">✨ AI generated</div>`:""}${quote}${photo?attach:""}
      ${photo?"":attach}${(!photo)?`<span class="v653-body-flow"${m.deleted_for_everyone?' style="font-style:italic;opacity:.72"':""}>${(m.ai_generated?formatChatText300(m.text):((window.v2131RenderChatOffer?.(m.text,mine))||formatChatText300(m.text)))}${m.edited_at?`<span class="edited-tag"> edited</span>`:""}</span>`:""}
      <div class="meta"><span>${timeOnly(m.created_at)}</span>${mine?`<span class="v653-ticks${m.read_at?" read":""}">${m.read_at?"✓✓":"✓"}</span>`:""}</div>
      ${reactions?`<div class="reaction-strip">${reactions}</div>`:""}
    </div>`;
  }
  if(state.chatHasMore)html=`<div class="load-older-wrap"><button class="ghost load-older-btn" onclick="loadOlderMessages()">↑ Load older messages</button></div>`+html;
  $("messageList").innerHTML=html;
  hydrateMediaPreviews("messageList");
  if(window.v2131HydrateChatOffers)window.v2131HydrateChatOffers();
  v306Restore(host306,snap306,scrollToBottom);
}
/* LEMMIQ_V21315_OPTIMISTIC_SEND */
async function sendMessage(){
  const text=$("messageInput").value.trim();
  const chat=state.activeChat;
  if(!chat||!text||!safe5.allow(text))return;
  clearTimeout(window.__draftTimer);
  const chatId=chat.id;
  const draftReply=state.replyTo?.id||null;
  const temporaryId=-Date.now();
  const pending={id:temporaryId,chat_id:chatId,sender_id:state.user.id,text,
    created_at:new Date().toISOString(),read_at:null,ai_generated:false,
    attachment:null,reactions:[],reply_to:null};
  $("messageInput").value="";
  state.messages.push(pending);
  renderMessages(true);
  try{
    const sent=draftReply
      ? await api(`/v24/chats/${chatId}/reply`,{method:"POST",body:JSON.stringify({text,reply_to_message_id:draftReply})})
      : await api(`/chats/${chatId}/messages`,{method:"POST",body:JSON.stringify({text})});
    if(state.activeChat?.id===chatId){
      state.messages=state.messages.filter(m=>m.id!==temporaryId);
      if(sent?.id&&!state.messages.some(x=>x.id===sent.id))state.messages.push(sent);
      _cacheChatMessages(chatId, state.messages.filter(m=>m.id>0));
      clearReplyPreview();renderMessages(true);
      saveDraft("").catch(()=>{});
    }
    scheduleChatListRefresh();
  }catch(e){
    if(state.activeChat?.id===chatId){
      state.messages=state.messages.filter(m=>m.id!==temporaryId);
      if(!$("messageInput").value.trim())$("messageInput").value=text;
      renderMessages(true);
    }
    toast("Message not sent: "+e.message,true);
  }
}
let directSuggest303=false;
async function suggestReply(){
  if(state.activeChat && await businessSelected309(state.activeChat.id))return businessChatSettings();
  if(!state.activeChat||state.activeChat.ai_mode!=="ASSIST"||directSuggest303)return;
  const cid=state.activeChat.id,epoch=conversationEpoch300,token=state.token,btn=$("assistBarBtn");
  directSuggest303=true;btn.disabled=true;btn.textContent="Q is thinking…";
  try{
    const r=await api(`/chats/${cid}/suggest`,{method:"POST"});
    if(epoch===conversationEpoch300&&token===state.token&&state.activeChat?.id===cid&&state.activeChat.ai_mode==="ASSIST"&&!window.businessSelectedUI309?.())showSuggestion(r.reply);
  }catch(e){if(token===state.token&&state.activeChat?.id===cid)toast(e.message,true)}
  finally{directSuggest303=false;btn.disabled=false;btn.textContent="✨ Suggest reply"}
}
function showSuggestion(reply){
  const cid=state.activeChat?.id,token=state.token,epoch=conversationEpoch300;if(!cid)return;
  const el=$("suggestionCard");
  el.classList.remove("hidden");
  el.innerHTML=`<strong>Q suggested reply</strong><p class="suggestion-text"></p><div class="suggestion-actions"><button class="ghost" data-action="discard">Discard</button><button class="ghost" data-action="edit">Edit</button><button class="primary" data-action="send">Send</button></div>`;
  el.querySelector(".suggestion-text").textContent=reply;
  el.querySelector('[data-action="discard"]').addEventListener("click",()=>discardSuggestion());
  el.querySelector('[data-action="edit"]').addEventListener("click",()=>{$("messageInput").value=reply;discardSuggestion();$("messageInput").focus();saveDraft(reply)});
  el.querySelector('[data-action="send"]').addEventListener("click",async e=>{const btn=e.currentTarget;if(btn.disabled||token!==state.token||epoch!==conversationEpoch300||state.activeChat?.id!==cid)return;btn.disabled=true;try{await api(`/chats/${cid}/messages`,{method:"POST",body:JSON.stringify({text:reply})});if(token===state.token&&epoch===conversationEpoch300&&state.activeChat?.id===cid){discardSuggestion();await openChat(cid,false)}}catch(e){toast(e.message,true)}finally{btn.disabled=false}})
}
function discardSuggestion(){$("suggestionCard").classList.add("hidden");$("suggestionCard").innerHTML=""}

async function checkMessage(id){
  const m=state.messages.find(x=>x.id===id); if(!m||window.__v2138TrustBusy)return;
  window.__v2138TrustBusy=true;
  try{
    setView("trust");
    const result=document.getElementById("trustResult");
    if(result){result.classList.remove("hidden");result.innerHTML='<div class="v2138-fact-pending">⏳ Q is analysing this message… Checking claims and scam indicators.</div>'}
    await runTrust(m.text);
  }catch(e){toast(e.message||"Unable to analyse message",true)}
  finally{window.__v2138TrustBusy=false}
}
async function runTrust(text){
  $("trustResult").classList.remove("hidden");
  $("trustResult").innerHTML="<h3>🛡 Checking…</h3><p>Analysing scam signals and available evidence.</p>";
  try{
    const r=await api("/trust/check",{method:"POST",body:JSON.stringify({text})});
    const sources=(r.sources||[]).map(s=>`<a class="source" target="_blank" rel="noopener" href="${escapeHtml(s.url)}">↗ ${escapeHtml(s.title||s.url)}</a>`).join("");
    $("trustResult").innerHTML=`
      <span class="status">${escapeHtml(r.status||"UNVERIFIED")}</span>
      <h3>${escapeHtml(r.summary||"Trust result")}</h3>
      <p><strong>Evidence confidence: ${Number(r.confidence||0)}%</strong></p>
      ${(r.reasons||[]).map(x=>`<p>• ${escapeHtml(x)}</p>`).join("")}
      ${sources}
      ${r.advice?`<p><strong>Advice:</strong> ${escapeHtml(r.advice)}</p>`:""}
      <p class="micro">Confidence reflects available evidence, not certainty.</p>`;
    setView("trust");
  }catch(e){$("trustResult").innerHTML=`<h3>Could not complete check</h3><p>${escapeHtml(e.message)}</p>`}
}
window.checkMessage=checkMessage;

async function downloadMedia(id,name){
  try{
    const r=await fetch(`/media/${id}`,{headers:authHeaders()});
    if(!r.ok)throw new Error(`Download failed (${r.status})`);
    const blob=await r.blob(); const url=URL.createObjectURL(blob);
    const a=document.createElement("a");a.href=url;a.download=name||"lemmiq-file";document.body.appendChild(a);a.click();a.remove();
    setTimeout(()=>URL.revokeObjectURL(url),1000);
  }catch(e){toast(e.message,true)}
}
window.downloadMedia=downloadMedia;

async function compressPhotoForChat(file){
  const mime=(file?.type||"").toLowerCase();
  if(!file||!mime.startsWith("image/")||mime==="image/gif"||file.size<=320*1024)return file;
  try{
    const url=URL.createObjectURL(file);
    const img=await new Promise((res,rej)=>{const i=new Image();i.onload=()=>res(i);i.onerror=rej;i.src=url});
    URL.revokeObjectURL(url);
    const maxDim=1600,scale=Math.min(1,maxDim/Math.max(img.naturalWidth||1,img.naturalHeight||1));
    const w=Math.max(1,Math.round((img.naturalWidth||1)*scale)),h=Math.max(1,Math.round((img.naturalHeight||1)*scale));
    const c=document.createElement("canvas");c.width=w;c.height=h;
    c.getContext("2d").drawImage(img,0,0,w,h);
    const blob=await new Promise(res=>c.toBlob(res,"image/jpeg",0.82));
    if(!blob||blob.size>=file.size)return file;
    const base=(file.name||"photo").replace(/\.[^.]+$/,"");
    return new File([blob],base+".jpg",{type:"image/jpeg",lastModified:Date.now()});
  }catch{return file}
}
function uploadMediaWithProgress(url,formData,onProgress){
  return new Promise((resolve,reject)=>{
    const xhr=new XMLHttpRequest();
    xhr.open("POST",url,true);
    const h=authHeaders();
    for(const [k,v] of Object.entries(h))xhr.setRequestHeader(k,v);
    if(xhr.upload&&typeof onProgress==="function"){
      xhr.upload.onprogress=e=>{if(e.lengthComputable)onProgress(Math.min(99,Math.round((e.loaded/e.total)*100)))};
    }
    xhr.onload=()=>{
      let d={};try{d=JSON.parse(xhr.responseText||"{}")}catch{}
      if(xhr.status>=200&&xhr.status<300)resolve(d);
      else reject(new Error(typeof d.detail==="string"?d.detail:`Upload failed (${xhr.status})`));
    };
    xhr.onerror=()=>reject(new Error("Network error while uploading"));
    xhr.send(formData);
  });
}
function appendOptimisticUpload(hostId,file,isPhoto){
  const host=$(hostId);if(!host)return {update(){},remove(){},localUrl:null};
  const localUrl=isPhoto?URL.createObjectURL(file):null;
  const el=document.createElement("div");
  el.className="msg mine v300-pending"+(isPhoto?" v318-photo-msg":"");
  el.innerHTML=isPhoto
    ? `<div class="v318-photo-wrap"><img class="v631-opt-img" src="${localUrl}" alt="Uploading photo"><div class="v631-upload-pill">Uploading…</div></div>`
    : `<div class="v631-upload-file"><span>${(file.type||"").startsWith("video/")?"🎬":"📎"} ${escapeHtml(file.name||"Attachment")}</span><div class="v631-upload-pill">Uploading…</div></div>`;
  host.appendChild(el);host.scrollTop=host.scrollHeight;
  const pill=el.querySelector(".v631-upload-pill");
  return {
    localUrl,
    update(pct){if(pill)pill.textContent=pct>=99?"Finalizing…":`Uploading ${pct}%`},
    remove(){el.remove()}
  };
}
async function uploadAttachment(file){
  if(!state.activeChat||!file)return;
  const cid=state.activeChat.id,token=state.token;
  const isImg=(file.type||"").toLowerCase().startsWith("image/")||/\.(jpe?g|png|webp|gif)$/i.test(file.name||"");
  const opt=appendOptimisticUpload("messageList",file,isImg);
  try{
    const ready=isImg?await compressPhotoForChat(file):file;
    const fd=new FormData();fd.append("file",ready);
    const sent=await uploadMediaWithProgress(`/chats/${cid}/attachments`,fd,pct=>opt.update(pct));
    opt.remove();
    if(sent?.id&&opt.localUrl){state.mediaBlobUrls.set(`/v21316/media/thumb/${sent.id}`,opt.localUrl);}
    else if(opt.localUrl)URL.revokeObjectURL(opt.localUrl);
    if(token===state.token&&state.activeChat?.id===cid){if(sent?.id&&!state.messages.some(x=>x.id===sent.id))state.messages.push(sent);renderMessages(true)}
    scheduleChatListRefresh();
  }catch(e){opt.remove();if(opt.localUrl)URL.revokeObjectURL(opt.localUrl);toast(e.message,true)}
}
async function showNewChat(){
  openModal(`<h3>Start a new chat</h3><input id="userSearch" placeholder="Search username or name"><div id="userResults" class="modal-results"></div>`);
  $("userSearch").oninput=async e=>{
    const q=e.target.value.trim();
    if(q.length<2){$("userResults").innerHTML="";return}
    try{
      const rows=await api(`/users/search?q=${encodeURIComponent(q)}`);
      $("userResults").innerHTML=rows.map(u=>`<div class="user-result"><div><strong>${escapeHtml(u.display_name)}</strong><small> @${escapeHtml(u.username)}</small></div><button class="primary" onclick="startChat(${u.id})">Chat</button></div>`).join("");
    }catch(e){toast(e.message,true)}
  };
}
async function startChat(uid){
  try{
    const c=await api("/chats/direct",{method:"POST",body:JSON.stringify({user_id:uid})});
    closeModal();await loadChats();await openChat(c.id);
  }catch(e){toast(e.message,true)}
}
window.startChat=startChat;

async function loadAgent(){
  const [brief,profile]=await Promise.all([api("/agent/brief"),api("/agent/profile?days=30")]);
  $("briefText").textContent=brief.summary||"";
  $("briefStats").innerHTML=`<div class="stat"><strong>${brief.unread_total||0}</strong><span>Unread</span></div><div class="stat"><strong>${brief.needs_reply_count||0}</strong><span>Needs reply</span></div>`;
  $("styleSummary").textContent=profile.summary||"Not enough messages yet.";
  $("styleSignals").innerHTML=(profile.signals||[]).map(x=>`<span>${escapeHtml(x)}</span>`).join("");
}
async function askAgent(){
  const q=$("agentQuestion").value.trim();if(!q)return;
  $("agentAnswer").innerHTML="<div class='answer-box'>Q is thinking…</div>";
  try{
    const r=await api("/agent/ask",{method:"POST",body:JSON.stringify({question:q,days:30,external_context:[]})});
    $("agentAnswer").innerHTML=`<div class="answer-box"><strong>Q</strong><p>${escapeHtml(r.answer||"")}</p>${(r.references||[]).map(x=>`<p class="micro">• ${escapeHtml(x.contact||"")}: ${escapeHtml(x.text||"")}</p>`).join("")}</div>`;
  }catch(e){$("agentAnswer").innerHTML=`<div class="answer-box">${escapeHtml(e.message)}</div>`}
}
async function chatSummary(){
  if(!state.activeChat)return;
  openModal("<h3>🧠 Chat Summary</h3><p>Generating…</p>");
  try{
    const r=await api(`/agent/chats/${state.activeChat.id}/summary`);
    $("modalContent").innerHTML=`<h3>🧠 Chat Summary</h3><p>${escapeHtml(r.summary||"")}</p>
    ${(r.key_points||[]).length?`<h4>Key points</h4>${r.key_points.map(x=>`<p>• ${escapeHtml(x)}</p>`).join("")}`:""}
    ${(r.follow_ups||[]).length?`<h4>Possible follow-ups</h4>${r.follow_ups.map(x=>`<p>• ${escapeHtml(x)}</p>`).join("")}`:""}`;
  }catch(e){$("modalContent").innerHTML=`<h3>Summary failed</h3><p>${escapeHtml(e.message)}</p>`}
}

// V308 Business Agent: separate profile and knowledge requests; keep dirty form intact.
const bizFields308={business_name:'bizName',business_type:'bizType',description:'bizDescription',website:'bizWebsite',phone:'bizPhone',email:'bizEmail',hours:'bizHours',service_area:'bizArea',tone:'bizTone',currency:'bizCurrency',auto_threshold:'bizThreshold'};
let bizProfile308=null,bizDirty308=false,bizSaving308=false,bizSeq308=0,bizRows308=[],bizTab308='profile';
function bizNotice308(id,msg){const el=$(id);if(el)el.textContent=String(msg||'');}
function bizEnable308(ready){for(const id of ['bizEnabled',...Object.values(bizFields308),'saveBizBtn','bizSaveAI308'])if($(id))$(id).disabled=!ready;}
function bizStatus308(){bizNotice308('bizState308',bizProfile308?(bizProfile308.enabled?'Enabled':'Disabled')+(bizProfile308.updated_at?' · Saved '+new Date(bizProfile308.updated_at).toLocaleString():''):'Profile not loaded');}
function bizRead308(){const body={enabled:$("bizEnabled").checked,updated_at:bizProfile308?.updated_at||null};for(const [key,id] of Object.entries(bizFields308))body[key]=key==='auto_threshold'?Number($(id).value):$(id).value.trim();return body;}
function bizApply308(p){if(!p||typeof p.enabled!=='boolean'||typeof p.business_name!=='string')throw Error('Invalid business profile response');bizProfile308=p;$("bizEnabled").checked=p.enabled;for(const [key,id] of Object.entries(bizFields308))$(id).value=p[key]??(key==='auto_threshold'?90:'');bizDirty308=false;bizStatus308();}
async function loadBizProfile308(force=false){if(bizSaving308)return;if(bizDirty308&&!force)return;const seq=++bizSeq308,t=state.token;bizEnable308(false);bizNotice308('bizProfileStatus308','Loading saved business profile...');try{const p=await api('/business/profile');if(seq!==bizSeq308||t!==state.token)return;bizApply308(p);bizEnable308(true);bizNotice308('bizProfileStatus308',p.business_name?'Saved profile loaded.':'No business name is currently stored for this account. Existing knowledge is preserved.');}catch(e){if(seq!==bizSeq308||t!==state.token)return;bizProfile308=null;bizStatus308();bizNotice308('bizProfileStatus308',e.message+'  -  retry before editing.');}}
async function loadBizKnowledge308(){try{const t=state.token;const rows=await api('/business/knowledge');if(t!==state.token)return;if(!Array.isArray(rows))throw Error('Invalid knowledge response');bizRows308=rows;renderKnowledge(rows);bizNotice308('bizKnowledgeStatus308',`${rows.length} saved knowledge items loaded.`);}catch(e){bizNotice308('bizKnowledgeStatus308',e.message);}}
async function loadBusiness(){setupBusiness308();await loadBizProfile308();if(bizTab308==='knowledge')await loadBizKnowledge308();if(bizTab308==='customers')await loadBizCustomers308();}
function renderKnowledge(rows){const q=($('bizSearch308')?.value||'').trim().toLowerCase();const filtered=rows.filter(k=>!q||[k.title,k.category,k.content].some(x=>String(x||'').toLowerCase().includes(q)));$('knowledgeList').innerHTML=filtered.length?filtered.map(k=>`<details class="kb biz-kb308"><summary><span class="tag">${escapeHtml(k.category)}</span> <strong>${escapeHtml(k.title)}</strong><small>${k.approved&&k.active?'Approved · Active':'Not used for replies'} · ${escapeHtml(k.source||'Manual')}</small></summary><p>${escapeHtml(k.content)}</p><div class="biz-actions308"><button class="ghost" type="button" data-biz-edit="${Number(k.id)}">Edit / approval</button><button class="ghost" type="button" data-biz-delete="${Number(k.id)}">Delete</button></div></details>`).join(''):'<p class="micro">No matching knowledge items.</p>'; $('knowledgeList').querySelectorAll('[data-biz-edit]').forEach(b=>b.onclick=()=>editBizKnowledge308(+b.dataset.bizEdit));$('knowledgeList').querySelectorAll('[data-biz-delete]').forEach(b=>b.onclick=()=>deleteKb(+b.dataset.bizDelete));}
async function saveBusiness(){if(!bizProfile308||bizSaving308)return;const body=bizRead308();if(!body.business_name){bizNotice308('bizProfileStatus308','Enter a business name before saving.');return}if(!Number.isInteger(body.auto_threshold)||body.auto_threshold<70||body.auto_threshold>100){bizNotice308('bizProfileStatus308','AUTO threshold must be a whole number from 70 to 100.');return}bizSaving308=true;bizEnable308(false);const t=state.token;bizNotice308('bizProfileStatus308','Saving profile...');try{const saved=await api('/business/profile',{method:'PUT',body:JSON.stringify(body)});const check=await api('/business/profile');if(t!==state.token)return;for(const key of ['enabled',...Object.keys(bizFields308)])if(check[key]!==saved[key])throw Error('Saved profile changed before verification. Reload and review.');bizApply308(check);bizNotice308('bizProfileStatus308','Saved and verified from server.');toast('Business profile saved and verified');}catch(e){if(t!==state.token)return;bizNotice308('bizProfileStatus308',e.message+'  -  your form has been retained.');toast(e.message,true);}finally{bizSaving308=false;if(t===state.token)bizEnable308(!!bizProfile308);}}
async function editBizKnowledge308(id){const k=bizRows308.find(x=>x.id===id);if(!k)return;openModal(`<h3>Edit knowledge</h3><label>Title<input id="bizEditTitle308" maxlength="120" value="${escapeHtml(k.title)}"></label><label>Category<select id="bizEditCategory308">${['FAQ','SERVICE','PRICING','POLICY','HOURS','AREA','OTHER'].map(c=>`<option ${c===k.category?'selected':''}>${c}</option>`).join('')}</select></label><label>Content<textarea id="bizEditContent308" maxlength="60000" rows="9">${escapeHtml(k.content)}</textarea></label><label class="biz-toggle308"><input type="checkbox" id="bizEditApproved308" ${k.approved?'checked':''}> Approved for replies</label><label class="biz-toggle308"><input type="checkbox" id="bizEditActive308" ${k.active?'checked':''}> Active</label><button id="bizEditSave308" class="primary">Save knowledge</button>`);$('bizEditSave308').onclick=async()=>{const b=$('bizEditSave308');b.disabled=true;try{await api(`/business/knowledge/${id}`,{method:'PUT',body:JSON.stringify({title:$('bizEditTitle308').value.trim(),category:$('bizEditCategory308').value,content:$('bizEditContent308').value.trim(),approved:$('bizEditApproved308').checked,active:$('bizEditActive308').checked})});closeModal();await loadBizKnowledge308();}catch(e){toast(e.message,true);b.disabled=false}};}
async function loadBizCustomers308(){const h=$('bizCustomers308');if(!h)return;h.textContent='Loading linked customer chats...';try{const t=state.token,rows=await api('/business/customers');if(t!==state.token)return;h.innerHTML=rows.map(c=>`<div class="kb"><strong>${escapeHtml(c.display_name)}</strong><small>@${escapeHtml(c.username)} · ${escapeHtml(c.mode)} · ${c.enabled?'Enabled':'Disabled'}</small><button class="ghost" type="button" data-biz-chat="${Number(c.chat_id)}">Open chat</button></div>`).join('')||'<p>No linked chats. Open a conversation â†’ Business Agent to link it.</p>';h.querySelectorAll('[data-biz-chat]').forEach(b=>b.onclick=async()=>{setView('chats');await openChat(+b.dataset.bizChat)});}catch(e){h.textContent=e.message;}}
function setupBusiness308(){const host=$('view-business');if(host.dataset.bizReady308)return;host.dataset.bizReady308='1';bizEnable308(false);host.querySelectorAll('[data-biz-tab]').forEach(b=>b.onclick=()=>{bizTab308=b.dataset.bizTab;host.querySelectorAll('[data-biz-tab]').forEach(x=>x.setAttribute('aria-pressed',String(x===b)));host.querySelectorAll('[data-biz-panel]').forEach(x=>x.hidden=x.dataset.bizPanel!==bizTab308);if(bizTab308==='knowledge')loadBizKnowledge308();if(bizTab308==='customers')loadBizCustomers308();});for(const id of ['bizEnabled',...Object.values(bizFields308)])$(id).addEventListener('input',()=>{bizDirty308=true;bizNotice308('bizProfileStatus308','Unsaved changes');});$('bizSearch308').oninput=()=>renderKnowledge(bizRows308);$('bizReload308').onclick=()=>{if(!bizDirty308||confirm('Discard unsaved profile edits and reload?'))loadBizProfile308(true)};$('bizSaveAI308').onclick=saveBusiness;}

async function addKnowledge(){
  const body={category:$("kbCategory").value,title:$("kbTitle").value.trim(),content:$("kbContent").value.trim(),source:"Web dashboard",approved:true,active:true};
  if(!body.title||!body.content)return toast("Add a title and content",true);
  try{await api("/business/knowledge",{method:"POST",body:JSON.stringify(body)});$("kbTitle").value="";$("kbContent").value="";await loadBizKnowledge308();toast("Knowledge added")}
  catch(e){toast(e.message,true)}
}
async function deleteKb(id){
  if(!confirm("Delete this knowledge item?"))return;
  try{await api(`/business/knowledge/${id}`,{method:"DELETE"});await loadBizKnowledge308()}catch(e){toast(e.message,true)}
}
window.deleteKb=deleteKb;
async function uploadBizDoc(file){
  if(!file)return;const fd=new FormData();fd.append("file",file);
  try{toast("Reading business document…");await api("/business/knowledge/upload",{method:"POST",body:fd});await loadBizKnowledge308();toast("Document added to knowledge")}
  catch(e){toast(e.message,true)}
}


async function personalChatSettings(){
  if(state.activeChat && await businessSelected309(state.activeChat.id))return businessChatSettings();
  if(!state.activeChat)return;
  const c=state.activeChat;
  const categories=["PARTNER","DATING","BESTIE","FRIEND","FAMILY","WORK","CUSTOMER","SALES","STUDY","CUSTOM"];
  const tones=["Natural","Warm","Casual","Professional","Direct","Playful","Respectful"];
  openModal(`<h3>⚙ Chat Intelligence — ${escapeHtml(c.other_user.display_name)}</h3>
    <div class="settings-grid">
      <label>AI mode
        <select id="personalAiMode">
          ${["OFF","ASSIST","AUTO"].map(x=>`<option ${c.ai_mode===x?"selected":""}>${x}</option>`).join("")}
        </select>
      </label>
      <label>Relationship / category
        <select id="personalCategory">
          ${categories.map(x=>`<option ${c.category===x?"selected":""}>${x}</option>`).join("")}
        </select>
      </label>
      <label class="wide">Tone
        <select id="personalTone">${tones.map(x=>`<option ${c.tone===x?"selected":""}>${x}</option>`).join("")}</select>
      </label>
    </div>
    <div class="answer-box" style="margin-top:14px">
      <strong>How it works</strong>
      <p class="micro"><b>ASSIST</b> drafts replies for you. <b>AUTO</b> can reply server-side even when you are using Safari/iPhone. If the Business Agent is enabled for this customer chat, Business AUTO takes priority over Personal AUTO.</p>
    </div>
    <div class="suggestion-actions"><button id="savePersonalAi" class="primary">Save Chat Intelligence</button><button id="switchBusiness309" class="ghost">Switch to Business Agent</button></div>`);
  $("switchBusiness309").onclick=()=>{closeModal();businessChatSettings()};
  $("savePersonalAi").onclick=async()=>{
    try{
      const updated=await api(`/chats/${c.id}/settings`,{
        method:"PUT",
        body:JSON.stringify({
          category:$("personalCategory").value,
          ai_mode:$("personalAiMode").value,
          tone:$("personalTone").value
        })
      });
      state.chats=state.chats.map(x=>x.id===updated.id?updated:x);
      if(state.activeChat?.id!==c.id)return;
      state.activeChat=updated;
      $("assistBar").classList.toggle("hidden",updated.ai_mode!=="ASSIST");
      if(updated.ai_mode!=="ASSIST")discardSuggestion();
      $("chatMeta").textContent=`@${updated.other_user.username} · ${updated.category} · AI ${updated.ai_mode}`;
      renderChats();closeModal();toast("Chat Intelligence saved");
    }catch(e){toast(e.message,true)}
  };
}

let businessState309=null;
async function businessSelected309(cid){
 const token=state.token;
 try{const b=await api(`/business/chats/${cid}/status`);if(token!==state.token||state.activeChat?.id!==cid)return true;return !!b.enabled;}
 catch(e){toast('Unable to verify AI settings: '+e.message,true);return true;}
}
async function businessChatSettings(){
 const c=state.activeChat;if(!c)return;const cid=c.id,t=state.token;let data,p;
 try{[data,p]=await Promise.all([api(`/business/chats/${cid}`),api('/business/profile')]);}catch(e){return toast(e.message,true)}
 const valid=()=>state.token===t&&state.activeChat?.id===cid;if(!valid())return;
 const s=data.setting,m=data.memory,ready=!!p.enabled&&!!p.business_name;
 openModal(`<h3>Business Agent  -  ${escapeHtml(c.other_user.display_name)}</h3><p class="micro">Business profile: ${ready?'Enabled':'Setup required'}</p><p class="micro">Business selection disables Personal AI, including when mode is OFF. Uncheck and save to switch back to Personal.</p>${ready?'':'<button class="primary" id="bcSetup308">Set up Business Agent</button>'}<label class="biz-toggle308">Enable for this chat <input id="bcEnabled" type="checkbox" ${s.enabled?'checked':''}></label><label>Mode<select id="bcMode">${['OFF','ASSIST','AUTO'].map(x=>`<option ${s.mode===x?'selected':''}>${x}</option>`).join('')}</select></label><label>Customer label<input id="bcLabel" value="${escapeHtml(s.customer_label||'')}"></label><label>Customer notes<textarea id="bcNotes">${escapeHtml(m.notes||'')}</textarea></label><label>Tags<input id="bcTags" value="${escapeHtml(m.tags||'')}"></label><div class="suggestion-actions"><button id="bcSave" class="primary">Save</button><button id="bcDiagnostics309" class="ghost">AUTO diagnostics</button><button id="bcSuggest" class="ghost" ${ready?'':'disabled'}>Generate business reply</button></div><p class="micro">ASSIST lets you review replies. AUTO requires sufficient grounding and passes safety checks.</p>`);
 if($('bcSetup308'))$('bcSetup308').onclick=()=>{closeModal();setView('business')};
 async function persist(){if(!valid())throw Error('Conversation changed');const enabled=$('bcEnabled').checked,mode=$('bcMode').value;if(enabled&&mode!=='OFF'&&!ready)throw Error('Enable and save the main Business Agent profile first.');await api(`/business/chats/${cid}`,{method:'PUT',body:JSON.stringify({enabled,mode,customer_label:$('bcLabel').value})});if(!valid())throw Error('Conversation changed');await api(`/business/chats/${cid}/memory`,{method:'PUT',body:JSON.stringify({notes:$('bcNotes').value,tags:$('bcTags').value})});if(valid()){if(enabled||s.enabled){state.activeChat.ai_mode='OFF';discardSuggestion();}await refreshBusinessBadge308(cid);}}
 async function run(generate){const b=$('bcSave'),d=$('bcSuggest');b.disabled=d.disabled=true;try{await persist();if(!valid())return;if(generate){const r=await api(`/business/chats/${cid}/suggest`,{method:'POST'});if(valid()){closeModal();showBusinessSuggestion(r)}}else{toast('Business chat settings saved');closeModal()}}catch(e){toast(e.message,true);b.disabled=false;d.disabled=!ready;}}
 $('bcSave').onclick=()=>run(false);$('bcSuggest').onclick=()=>run(true);$('bcDiagnostics309').onclick=()=>showBusinessDiagnostics309(cid);
}
window.businessSelectedUI309=()=>!!(businessState309?.cid===state.activeChat?.id&&businessState309?.enabled);
async function refreshBusinessBadge308(cid){
 const t=state.token;const meta=$('chatMeta');if(!meta)return;
 try{const b=await api(`/business/chats/${cid}/status`);if(t!==state.token||state.activeChat?.id!==cid)return;
 const c=state.activeChat;businessState309={...b,cid};
 meta.textContent=b.enabled?`@${c.other_user.username} | Business ${b.profile_enabled?b.mode:'PAUSED'}`:`@${c.other_user.username} | ${c.category} | AI ${c.ai_mode}`;
 $('assistBar').classList.toggle('hidden',b.enabled||c.ai_mode!=='ASSIST');$('bizStatus309').hidden=!b.enabled;
 $('bizTools309').onclick=businessChatSettings;$('bizDiag309').onclick=()=>showBusinessDiagnostics309(cid);
 }catch{if(t===state.token&&state.activeChat?.id===cid){$('assistBar').classList.add('hidden');meta.textContent='AI settings unavailable';}}
}
async function showBusinessDiagnostics309(cid){
 const t=state.token;try{const d=await api(`/business/chats/${cid}/diagnostics`);if(t!==state.token||state.activeChat?.id!==cid)return;
 openModal(`<h3>Business AUTO diagnostics</h3><p class="micro">Private to you. Latest 20 decisions since this update. Review flagged enquiries manually.</p>${(d.items||[]).map(x=>`<div class="answer-box"><strong>${escapeHtml(x.status.replaceAll('_',' '))}</strong><p>${escapeHtml(x.reason)}</p><small>Message #${Number(x.message_id)} | ${Number(x.confidence)}% | ${escapeHtml(new Date(x.updated_at).toLocaleString())}</small></div>`).join('')||'<p>No new Business Agent decisions yet.</p>'}<button id="bizDiagRefresh309" class="ghost">Refresh</button><button id="bizDiagBack309" class="primary">Business settings / generate reply</button>`);
 $('bizDiagRefresh309').onclick=()=>showBusinessDiagnostics309(cid);$('bizDiagBack309').onclick=businessChatSettings;
 }catch(e){toast(e.message,true)}
}
function showBusinessSuggestion(r){
 const reply=String(r.reply||'').trim(),el=$('suggestionCard'),cid=state.activeChat?.id,t=state.token;el.classList.remove('hidden');
 if(!reply){el.innerHTML=`<strong>Business Agent needs attention</strong><p>${escapeHtml(r.reason||'No reply generated.')}</p><button class="ghost" id="bizReplySetup308">Business settings</button><button class="ghost" id="bizReplyDismiss308">Dismiss</button>`;$('bizReplySetup308').onclick=()=>{discardSuggestion();businessChatSettings()};$('bizReplyDismiss308').onclick=discardSuggestion;return;}
 const src=(r.sources||[]).map(x=>x.title).join(', ');el.innerHTML=`<strong>Business Agent · ${Number(r.confidence||0)}% grounded${r.requires_review?' · Review required':''}</strong><p class="suggestion-text"></p><p class="micro">${escapeHtml(r.reason||'')}${src?`<br>Sources: ${escapeHtml(src)}`:''}</p><div class="suggestion-actions"><button class="ghost" data-action="discard">Discard</button><button class="ghost" data-action="edit">Edit</button><button class="primary" data-action="send">Send</button></div>`;
 el.querySelector('.suggestion-text').textContent=reply;const valid=()=>state.token===t&&state.activeChat?.id===cid;el.querySelector('[data-action="discard"]').onclick=discardSuggestion;el.querySelector('[data-action="edit"]').onclick=()=>{if(!valid())return;$('messageInput').value=reply;discardSuggestion();$('messageInput').focus();saveDraft(reply)};el.querySelector('[data-action="send"]').onclick=async()=>{if(!valid())return;if(r.requires_review&&!confirm('Confirm you reviewed this business reply before sending.'))return;discardSuggestion();try{await api(`/chats/${cid}/messages`,{method:'POST',body:JSON.stringify({text:reply})});if(valid())await openChat(cid,false)}catch(e){toast(e.message,true)}};
}


let lastInsightBrief=null;

function eventHtml(e){
  const amount=e.amount_cents==null?"":`${e.direction==="IN"?"+":e.direction==="OUT"?"−":""}${money(e.amount_cents)}`;
  return `<div class="event">
    <div>
      <strong>${escapeHtml(e.title)}</strong>
      <small>${escapeHtml(e.source)} · ${escapeHtml(e.category)} · ${new Date(e.occurred_at).toLocaleString()}</small>
      <small>${escapeHtml(e.detail||"")}</small>
      <div class="event-actions"><button class="mini" onclick="manageInsightEvent(${Number(e.id)})">Edit / manage</button></div>
    </div>
    ${amount?`<div class="money">${amount}</div>`:""}
  </div>`;
}

async function fetchInsights(){
  lastInsightBrief=await api("/insights/brief?days=30");
  return lastInsightBrief;
}

async function loadActivity(){
  const r=await fetchInsights();
  $("spendingValue").textContent=money(r.spending_cents);
  $("activityStats").innerHTML=`<div class="stat"><strong>${r.detected_count||0}</strong><span>Detected events</span></div><div class="stat"><strong>${r.transactions||0}</strong><span>Transactions</span></div><div class="stat"><strong>${money(r.incoming_cents)}</strong><span>Detected incoming</span></div>`;
  $("activityList").innerHTML=(r.events||[]).length?(r.events||[]).map(eventHtml).join(""):"<p class='micro'>No synced notification activity yet.</p>";
}

async function loadMoney(){
  const r=await fetchInsights();
  $("moneySpendValue").textContent=money(r.spending_cents);
  const payments=(r.events||[]).filter(x=>x.category==="MONEY");
  $("moneyStats").innerHTML=`<div class="stat"><strong>${money(r.incoming_cents)}</strong><span>Detected income</span></div><div class="stat"><strong>${payments.length}</strong><span>Payment alerts shown</span></div>`;
  $("moneyEventList").innerHTML=payments.length?payments.map(eventHtml).join(""):"<p class='micro'>No synced Money events yet.</p>";
}

async function manageInsightEvent(id){
  if(!lastInsightBrief)await fetchInsights();
  const e=(lastInsightBrief.events||[]).find(x=>Number(x.id)===Number(id));
  if(!e)return toast("Event is no longer available",true);
  const amount=e.amount_cents==null?"":(e.amount_cents/100).toFixed(2);
  const cats=["MONEY","BILL","DELIVERY","WORK","TRAVEL","TRUST","GENERAL"];
  const dirs=["OUT","IN","UNKNOWN"];
  openModal(`<h3>Manage detected event</h3>
    <p class="micro">Correct notification-derived data or remove incorrect/duplicate events. Totals recalculate automatically.</p>
    <div class="settings-grid">
      <label>Category<select id="eventCategory">${cats.map(x=>`<option ${e.category===x?"selected":""}>${x}</option>`).join("")}</select></label>
      <label>Direction<select id="eventDirection">${dirs.map(x=>`<option ${e.direction===x?"selected":""}>${x}</option>`).join("")}</select></label>
      <label class="wide">Title<input id="eventTitle" value="${escapeHtml(e.title)}"></label>
      <label>Source<input id="eventSource" value="${escapeHtml(e.source)}"></label>
      <label>Amount AUD<input id="eventAmount" value="${escapeHtml(amount)}" placeholder="Blank if none"></label>
      <label class="wide">Description<textarea id="eventDetail">${escapeHtml(e.detail||"")}</textarea></label>
      <label class="wide">Date/time<input id="eventOccurred" value="${escapeHtml(e.occurred_at)}"></label>
    </div>
    <div class="suggestion-actions">
      <button id="deleteEventBtn" class="danger">Delete / duplicate / incorrect</button>
      <button id="saveEventBtn" class="primary">Save changes</button>
    </div>`);
  $("saveEventBtn").onclick=async()=>{
    const raw=$("eventAmount").value.trim().replace(/,/g,"");
    const amountCents=raw===""?null:Math.round(Number(raw)*100);
    if(raw!=="" && !Number.isFinite(amountCents))return toast("Enter a valid amount",true);
    try{
      await api(`/insights/events/${id}`,{
        method:"PUT",
        body:JSON.stringify({
          category:$("eventCategory").value,
          source:$("eventSource").value,
          title:$("eventTitle").value,
          detail:$("eventDetail").value,
          amount_cents:amountCents,
          direction:$("eventDirection").value,
          occurred_at:$("eventOccurred").value
        })
      });
      closeModal();toast("Detected event updated");await refreshInsightViews();
    }catch(err){toast(err.message,true)}
  };
  $("deleteEventBtn").onclick=async()=>{
    if(!confirm("Remove this event from detected data and totals?"))return;
    try{await api(`/insights/events/${id}`,{method:"DELETE"});closeModal();toast("Detected event removed");await refreshInsightViews()}
    catch(err){toast(err.message,true)}
  };
}
window.manageInsightEvent=manageInsightEvent;

async function resetInsights(scope){
  const label=scope==="MONEY"?"Money data":scope==="ACTIVITY"?"Activity data":"all detected data";
  if(!confirm(`Reset ${label}? This cannot be undone.`))return;
  try{
    await api(`/insights/events?scope=${encodeURIComponent(scope)}`,{method:"DELETE"});
    toast(`${label} reset`);
    await refreshInsightViews();
  }catch(e){toast(e.message,true)}
}
async function refreshInsightViews(){
  lastInsightBrief=null;
  const current=document.querySelector("#nav button.active")?.dataset.view;
  if(current==="money")await loadMoney(); else if(current==="activity")await loadActivity();
}

function openModal(html){$("modalContent").innerHTML=html;$("modal").showModal()}
function closeModal(){$("modal").close()}

async function loadAppConfig(){
  try{
    state.appConfig=await api("/app-config");
    // The public directory is optional. Never block login or Android installation on it.
    fetch("/v6/catalogue",{cache:"no-store",credentials:"omit"}).then(r=>r.ok?r.json():null).then(d=>{
      if(!d?.services)return;
      const coming=!Object.values(d.services).some(s=>s.active);
      const entry=$("lifeMore6")?.querySelector("small");
      if(entry)entry.textContent=(coming?"Coming soon · ":"")+"Q Travel, Q Exchange, Q Card and more";
      if($("lifeLogin6"))$("lifeLogin6").textContent=coming?"Coming soon · Q Travel, Q Exchange & Q Card":"Explore Q Services";
    }).catch(()=>{});
    const configured=!!state.appConfig.android_download_configured;
    $("androidBtnTop")?.classList.remove("hidden");
    if($("androidInstallHint")){
      $("androidInstallHint").textContent=state.appConfig.android_play_url
        ? "Google Play internal testing is active. Tap the button to open the tester install page."
        : configured
          ? "Android download is active. Tap the button to install the native LEMMIQ app."
          : "Android install is not configured yet. Add the Play internal-testing URL on Render.";
    }
    const playLabel=state.appConfig.android_play_url?"📱 Get LEMMIQ on Google Play":"📱 Get LEMMIQ for Android";
    if($("androidDownloadPublicBtn"))$("androidDownloadPublicBtn").textContent=playLabel;
    if($("androidBtnTop"))$("androidBtnTop").textContent=playLabel;
  }catch(e){console.warn("App config unavailable",e)}
}
function installAndroidApp(){
  if(state.appConfig?.android_download_configured){
    window.location.href=state.appConfig.android_install_url||"/download/android";
    return;
  }
  openModal(`<h3>📱 Android download setup</h3>
    <p>The LEMMIQ button is wired to <strong>/download/android</strong>, but no APK/Play destination is configured on the server yet.</p>
    <p>Publish your V2.8 app bundle to Google Play and set <strong>ANDROID_APK_URL</strong>/<strong>ANDROID_PLAY_URL</strong>, or place a built APK at <strong>backend/web/downloads/LEMMIQ.apk</strong> and redeploy.</p>
    <p class="micro">After Render redeploys, this same button becomes a direct user download link—no website code change is required.</p>`);
}

async function installHelp(){
  if(state.installPrompt){
    state.installPrompt.prompt();
    await state.installPrompt.userChoice;
    state.installPrompt=null;$("installBtn").classList.add("hidden");
  }else{
    openModal(`<h3>🌐 Install LEMMIQ Web App</h3><p>This installs the browser/PWA version, not the native Android APK.</p><p><strong>Android / Chrome:</strong> browser menu → <em>Install app</em> or <em>Add to Home screen</em>.</p><p><strong>iPhone / iPad:</strong> Safari → Share → <em>Add to Home Screen</em>.</p><p class="micro">The installed PWA uses the same cloud account. Android's native companion app is still required for cross-app notification intelligence.</p>`);
  }
}


// ---------------- LEMMIQ V2.4 Messenger + Social IQ ----------------

function setReplyPreview(m){
  state.replyTo=m;const el=$("replyPreview");el.classList.remove("hidden");
  el.innerHTML=`<div class="body"><strong>Replying</strong><p>${escapeHtml(m.text||"")}</p></div><button class="mini" id="cancelReply">×</button>`;
  $("cancelReply").onclick=clearReplyPreview;$("messageInput").focus();
}
function clearReplyPreview(){state.replyTo=null;if($("replyPreview")){$("replyPreview").classList.add("hidden");$("replyPreview").innerHTML=""}}
async function reactMessage(id,emoji){try{await api(`/v24/messages/${id}/reaction`,{method:"POST",body:JSON.stringify({emoji})});await openChat(state.activeChat.id,false)}catch(e){toast(e.message,true)}}
async function openMessageMenu(id){
  const m=state.messages.find(x=>x.id===id);if(!m)return;const mine=m.sender_id===state.user?.id;
  openModal(`<h3>Message actions</h3><div class="modal-actions">
    ${!m.deleted_for_everyone?`<button id="maCopy" class="ghost">📋 Copy message</button>`:""}<button id="maReply" class="ghost">↩ Reply</button><button id="maReact" class="ghost">❤️ React</button>${!m.deleted_for_everyone?`<button id="maTrust" class="ghost">Fact / Scam Check</button>`:""}<button id="maForward" class="ghost">↗ Forward</button>
    ${mine&&!m.deleted_for_everyone?`<button id="maEdit" class="ghost">✏ Edit</button><button id="maDeleteAll" class="danger">🗑 Delete for everyone</button>`:""}
    <button id="maDeleteMe" class="danger">Delete for me</button></div>`);
  if($("maCopy"))$("maCopy").onclick=async()=>{
    try{await navigator.clipboard.writeText(m.text||"");closeModal();toast("Message copied to clipboard")}
    catch(e){toast("Clipboard permission unavailable",true)}
  };
  if($("maTrust"))$("maTrust").onclick=()=>{closeModal();checkMessage(id)};
  $("maReply").onclick=()=>{closeModal();setReplyPreview(m)};
  $("maReact").onclick=()=>{closeModal();openModal(`<h3>React</h3><div class="reaction-picker">${["👍","❤️","😂","😮","😢","🙏"].map(x=>`<button class="ghost" data-react="${x}">${x}</button>`).join("")}</div>`);qsa("[data-react]").forEach(b=>b.onclick=async()=>{await reactMessage(id,b.dataset.react);closeModal()})};
  $("maForward").onclick=()=>{closeModal();openForwardDialog(m)};
  if($("maEdit"))$("maEdit").onclick=async()=>{const text=prompt("Edit message",m.text||"");if(text?.trim()&&safe5.allow(text)){try{await api(`/v24/messages/${id}`,{method:"PUT",body:JSON.stringify({text:text.trim()})});closeModal();await openChat(state.activeChat.id,false)}catch(e){toast(e.message,true)}}};
  if($("maDeleteAll"))$("maDeleteAll").onclick=async()=>{if(confirm("Delete this message for everyone?")){await api(`/v24/messages/${id}?scope=everyone`,{method:"DELETE"});closeModal();await openChat(state.activeChat.id,false)}};
  $("maDeleteMe").onclick=async()=>{await api(`/v24/messages/${id}?scope=me`,{method:"DELETE"});closeModal();await openChat(state.activeChat.id,false)};
}
async function openGroupMessageMenu(id){
  const g=state.activeGroup;if(!g)return;
  const m=(state.groupMessages||[]).find(x=>Number(x.id)===Number(id));if(!m)return;
  const mine=m.sender_id===state.user?.id,isAdmin=g.role==="ADMIN",canDeleteAll=(mine||isAdmin)&&!m.deleted_for_everyone;
  openModal(`<h3>Group message actions</h3>
    ${!m.deleted_for_everyone?`<div class="reaction-picker" style="margin-bottom:10px">${["👍","❤️","😂","🔥","👏","😮"].map(x=>`<button class="ghost" data-greact="${x}">${x}</button>`).join("")}</div>`:""}
    <div class="modal-actions">
    ${!m.deleted_for_everyone?`<button id="gmaReply" class="ghost">↩ Reply</button>`:""}
    ${!m.deleted_for_everyone&&m.text?`<button id="gmaCopy" class="ghost">📋 Copy message</button>`:""}
    ${!m.deleted_for_everyone?`<button id="gmaForward" class="ghost">↗ Forward</button>`:""}
    ${!m.deleted_for_everyone&&isAdmin?`<button id="gmaPin" class="ghost">📌 Pin to top</button>`:""}
    ${canDeleteAll?`<button id="gmaDeleteAll" class="danger">🗑 Delete for everyone</button>`:""}
    <button id="gmaDeleteMe" class="danger">🗑 Delete for me</button></div>`);
  qsa("[data-greact]").forEach(b=>b.onclick=async()=>{closeModal();if(window.v602GroupAction?.react)await window.v602GroupAction.react(m.id,b.dataset.greact)});
  if($("gmaReply"))$("gmaReply").onclick=()=>{closeModal();window.v602GroupAction?.reply?.(m.id)};
  if($("gmaPin"))$("gmaPin").onclick=async()=>{closeModal();if(window.v602GroupAction?.pin)await window.v602GroupAction.pin(m.id)};
  if($("gmaCopy"))$("gmaCopy").onclick=async()=>{
    try{await navigator.clipboard.writeText(m.text||"");closeModal();toast("Message copied to clipboard")}
    catch(e){toast("Clipboard permission unavailable",true)}
  };
  if($("gmaForward"))$("gmaForward").onclick=()=>{closeModal();openForwardDialog(m,"group")};
  if($("gmaDeleteAll"))$("gmaDeleteAll").onclick=async()=>{
    if(!confirm("Delete this message for everyone in the group?"))return;
    try{await api(`/v24/groups/${g.id}/messages/${id}?scope=everyone`,{method:"DELETE"});closeModal();await openGroup(g.id,false);toast("Deleted for everyone")}
    catch(e){toast(e.message||"Unable to delete",true)}
  };
  $("gmaDeleteMe").onclick=async()=>{
    try{await api(`/v24/groups/${g.id}/messages/${id}?scope=me`,{method:"DELETE"});closeModal();await openGroup(g.id,false);toast("Deleted for you")}
    catch(e){toast(e.message||"Unable to delete",true)}
  };
}
window.openGroupMessageMenu=openGroupMessageMenu;
async function openForwardDialog(m,sourceKind="direct"){
  if(m.deleted_for_everyone||String(m.text||"").includes("[[QCREATORS_"))return toast("This message cannot be forwarded",true);
  openModal(`<h3>Forward message</h3><p>${escapeHtml(m.text||m.attachment?.name||"Attachment")}</p><p class="micro">Choose up to 20 conversations.</p><div id="forwardTargets"></div><p id="forwardError" role="status"></p><button id="forwardNow" class="primary full">Forward</button>`);
  const chats=new Set(),groups=new Set();
  $("forwardTargets").innerHTML=(state.chats||[]).map(c=>`<label class="check-row"><input type="checkbox" data-fwd="${Number(c.id)}" data-kind="direct"> ${escapeHtml(c.other_user.display_name)}</label>`).join("")+(state.groups||[]).map(g=>`<label class="check-row"><input type="checkbox" data-fwd="${Number(g.id)}" data-kind="group"> ${escapeHtml(g.name)}</label>`).join("");
  qsa("[data-fwd]").forEach(x=>x.onchange=()=>{const set=x.dataset.kind==="group"?groups:chats,id=Number(x.dataset.fwd);if(!x.checked)set.delete(id);else if(chats.size+groups.size<20)set.add(id);else x.checked=false});
  $("forwardNow").onclick=async()=>{const button=$("forwardNow");if(button.disabled)return;if(!chats.size&&!groups.size)return toast("Choose at least one chat",true);button.disabled=true;try{const result=await api(`/v24/messages/${m.id}/forward-media`,{method:"POST",body:JSON.stringify({chat_ids:[...chats],group_ids:[...groups],source_kind:sourceKind})});if(!result.count)throw Error("No messages forwarded. Update the server first.");closeModal();toast(`Forwarded to ${result.count} conversation(s)`);scheduleChatListRefresh();}catch(e){const el=$("forwardError");if(el)el.textContent=e.message||"Forward failed";}finally{button.disabled=false}};
}
const drafts5=new Map();
async function saveDraft(text){
  if(!state.activeChat)return;
  const id=state.activeChat.id;
  if(text)drafts5.set(id,text);else drafts5.delete(id);
  const c=state.chats.find(x=>x.id===id);if(c)c.draft_text=text;
}
function openShield5(cid){
  location.assign('/web/shield/index.html'+(cid?'?chat='+Number(cid):''));
}
document.getElementById('shieldMore5').onclick=()=>openShield5(null);
async function openChatSearch(){
  if(!state.activeChat)return;
  openModal(`<h3>Search this chat</h3><input id="insideSearch" placeholder="Search messages"><div id="insideResults"></div>`);
  $("insideSearch").oninput=async e=>{
    const q=e.target.value.trim();if(q.length<2){$("insideResults").innerHTML="";return}
    const rows=await api(`/v24/chats/${state.activeChat.id}/search?q=${encodeURIComponent(q)}`);
    $("insideResults").innerHTML=rows.map(m=>`<div class="history-item"><p>${escapeHtml(m.text)}</p><span class="micro">${new Date(m.created_at).toLocaleString()}</span></div>`).join("")||`<p class="micro">No matches.</p>`;
  };
}
async function openChatMore(){
  const c=state.activeChat;if(!c)return;const p=await api(`/v24/chats/${c.id}/preferences`);
  openModal(`<h3>${escapeHtml(c.other_user.display_name)}</h3><div class="modal-actions">
    <button id="togglePin" class="ghost">${p.pinned?"Unpin":"📌 Pin"} chat</button>
    <button id="toggleFav" class="ghost">${p.favourite?"Remove favourite":"⭐ Favourite"}</button>
    <button id="toggleArchive" class="ghost">${p.archived?"Unarchive":"Archive"}</button>
    <button id="mute8h" class="ghost">🔕 Mute 8 hours</button>
    <button id="blockUser" class="danger">Block user</button><button id="reportUser" class="danger">Report</button></div>`);
  const update=async payload=>{await api(`/v24/chats/${c.id}/preferences`,{method:"PUT",body:JSON.stringify(payload)});closeModal();await loadChats()};
  $("togglePin").onclick=()=>update({pinned:!p.pinned});$("toggleFav").onclick=()=>update({favourite:!p.favourite});$("toggleArchive").onclick=()=>update({archived:!p.archived});$("mute8h").onclick=()=>update({muted_minutes:480});
  $("blockUser").onclick=async()=>{if(confirm("Block this user?")){await api(`/v24/users/${c.other_user.id}/block`,{method:"POST"});closeModal();toast("User blocked")}};
  $("reportUser").onclick=async()=>{const details=prompt("Optional report details","")||"";await api(`/v24/users/${c.other_user.id}/report`,{method:"POST",body:JSON.stringify({reason:"OTHER",details})});closeModal();toast("Report submitted")};
}
window.openMessageMenu=openMessageMenu;window.reactMessage=reactMessage;

async function showNewGroup(){
  openModal(`<h3>👥 New LEMMIQ group</h3><label>Group name<input id="ngName" placeholder="Weekend Crew"></label><label>Search usernames<input id="ngSearch" placeholder="Username or display name"></label><div id="ngResults"></div><div id="ngSelected" class="chips"></div><button id="ngCreate" class="primary full">Create group</button>`);
  const chosen=new Map();
  const redraw=()=>{$("ngSelected").innerHTML=[...chosen.values()].map(u=>`<span>@${escapeHtml(u.username)} <button class="mini" data-unpick="${u.id}">×</button></span>`).join("");qsa("[data-unpick]").forEach(b=>b.onclick=()=>{chosen.delete(Number(b.dataset.unpick));redraw()})};
  $("ngSearch").oninput=async e=>{const q=e.target.value.trim();if(q.length<2){$("ngResults").innerHTML="";return}const rows=await api(`/users/search?q=${encodeURIComponent(q)}`);$("ngResults").innerHTML=rows.map(u=>`<div class="user-result"><span>${escapeHtml(u.display_name)} @${escapeHtml(u.username)}</span><button class="mini" data-pick="${u.id}">Add</button></div>`).join("");qsa("[data-pick]").forEach(b=>b.onclick=()=>{const u=rows.find(x=>x.id===Number(b.dataset.pick));if(u){chosen.set(u.id,u);redraw()}})};
  $("ngCreate").onclick=async()=>{const name=$("ngName").value.trim();if(!name||!chosen.size)return toast("Add a group name and at least one member",true);const g=await api("/v24/groups",{method:"POST",body:JSON.stringify({name,member_ids:[...chosen.keys()]})});closeModal();await loadChats();await openGroup(g.id)};
}
async function openGroup(gid,pushHistory=true){
  rememberChatList305();
  const epoch=++conversationEpoch300,token=state.token;
  const known=state.groups.find(x=>x.id===gid)||null;
  const cached=state.groupCache.get(gid);
  state.activeChat=null;state.replyTo=null;state.activeGroup=known;state.groupMessages=cached?[...cached]:[];
  state.groupHasMore=cached?cached.length>=state.messagePageSize:false;
  $("globalQOrb")?.classList.add("q2106-hide-orb");
  $("emptyChat").classList.add("hidden");$("activeQThread")?.classList.add("hidden");$("activeChat").classList.add("hidden");$("activeGroup").classList.remove("hidden");
  document.querySelector(".chat-layout").classList.add("open-chat");
  document.body.classList.add("v300-conversation");
  document.body.classList.remove("v305-chat-list");
  if(known){
    $("groupName").textContent=known.name;$("groupMeta").textContent=`${known.member_count} members · Q ${known.ai_mode}`;
    $("groupAvatar").innerHTML=known.photo_url?`<span class="v2135-initial">${escapeHtml(initials(known.name))}</span><img data-group-photo="${escapeHtml(known.photo_url)}" alt="">`:escapeHtml(initials(known.name));
    $("groupAvatar").classList.toggle("v2135-avatar",Boolean(known.photo_url));
    window.v610GroupPhotos?.();
  }
  if(cached&&cached.length)renderGroupMessages(true);
  else $("groupMessageList").innerHTML=`<div class="empty-state" style="padding:28px"><p class="micro">Loading latest messages…</p></div>`;
  const [g,rows]=await Promise.all([
    api(`/v24/groups/${gid}`),
    api(`/v24/groups/${gid}/messages?limit=${state.messagePageSize}`)
  ]);
  if(epoch!==conversationEpoch300||token!==state.token)return;
  state.activeGroup=g;
  const received=new Map(rows.map(m=>[m.id,m]));
  state.groupMessages=[...received.values()].sort((a,b)=>a.id-b.id);state.groupHasMore=rows.length>=state.messagePageSize;
  state.groupCache.set(gid,state.groupMessages.slice(-state.messagePageSize));
  while(state.groupCache.size>25){state.groupCache.delete(state.groupCache.keys().next().value)}
  api(`/v24/groups/${gid}/read`,{method:"POST"}).catch(()=>{});
  $("groupName").textContent=g.name;$("groupMeta").textContent=`${g.member_count} members · Q ${g.ai_mode}`;
  $("groupAvatar").innerHTML=g.photo_url?`<span class="v2135-initial">${escapeHtml(initials(g.name))}</span><img data-group-photo="${escapeHtml(g.photo_url)}" alt="">`:escapeHtml(initials(g.name));
  $("groupAvatar").classList.toggle("v2135-avatar",Boolean(g.photo_url));
  window.v610GroupPhotos?.();
  $("groupSuggestionCard").classList.add("hidden");$("groupSuggestionCard").replaceChildren();
  $("groupAssistBar").classList.toggle("hidden",g.ai_mode!=="ASSIST");renderGroupMessages(true);renderChats();
  if(pushHistory&&location.hash!==`#group-${gid}`)history.pushState({view:"chats",groupId:gid},"",`#group-${gid}`);
}
function renderGroupMessages(scrollToBottom=true){
  const host306=$("groupMessageList"),snap306=v306Snapshot(host306);
  let day="",html="";const me=state.user?.id;
  for(const m of state.groupMessages){
    const d=friendlyDay(m.created_at);if(d!==day){html+=`<div class="date-separator"><span>${escapeHtml(d)}</span></div>`;day=d}
    const mine=m.sender_id===me,a=m.attachment,photo=Boolean(a?.media_id&&isImageAttachment(a));let attach="";
    if(a?.kind==="VOICE")attach=`<div class="voice-note"><button class="mini" onclick="loadVoice(${m.id},true,this)">▶ ${Math.round((a.duration_ms||0)/1000)}s</button></div>${a.transcript?`<div class="micro">Transcript: ${escapeHtml(a.transcript)}</div>`:""}`;
    else if(a?.media_id&&isImageAttachment(a))attach=state.activeGroup?.media_visible===false?fileCard300(m.id,a,"group"):mediaPreviewHtml(m.id,a,true);
    else if(a?.media_id)attach=fileCard300(m.id,a,"group");
    html+=`<div class="msg ${mine?"mine":"theirs"}${photo?" v318-photo-msg":""}" data-mid="${m.id}">${mine?"":`<div class="micro v653-sender">${escapeHtml(m.sender?.display_name||"Member")}</div>`}${m.forwarded?`<div class="v318-forwarded">↗ Forwarded</div>`:""}${photo?attach:""}${photo?"":attach}${(!photo)?`<span class="v653-body-flow">${escapeHtml(m.text)}</span>`:""}<div class="meta"><span>${timeOnly(m.created_at)}</span></div></div>`;
  }
  if(state.groupHasMore)html=`<div class="load-older-wrap"><button class="ghost load-older-btn" onclick="loadOlderGroupMessages()">↑ Load older messages</button></div>`+html;
  $("groupMessageList").innerHTML=html;hydrateMediaPreviews("groupMessageList");v306Restore(host306,snap306,scrollToBottom);
}
window.renderGroupMessages=renderGroupMessages;
async function loadOlderGroupMessages(){
  if(!state.activeGroup||!state.groupHasMore||!state.groupMessages.length)return;
  const epoch=conversationEpoch300,token=state.token,gid=state.activeGroup.id;
  const host=$("groupMessageList"),beforeHeight=host?.scrollHeight||0,before=state.groupMessages[0].id;
  const rows=await api(`/v24/groups/${state.activeGroup.id}/messages?limit=${state.messagePageSize}&before=${before}`);
  if(epoch!==conversationEpoch300||token!==state.token||state.activeGroup?.id!==gid)return;
  state.groupHasMore=rows.length>=state.messagePageSize;
  const known=new Set(state.groupMessages.map(x=>x.id));
  state.groupMessages=[...rows.filter(x=>!known.has(x.id)),...state.groupMessages];
  renderGroupMessages(false);

}
window.loadOlderGroupMessages=loadOlderGroupMessages;
async function sendGroupMessage(){
  if(typeof window.v602SendGroupMessage==="function"){const handled=await window.v602SendGroupMessage();if(handled)return;}
  const text=$("groupMessageInput").value.trim();if(!text||!state.activeGroup||!safe5.allow(text))return;
  const gid=state.activeGroup.id,token=state.token;
  $("groupMessageInput").value="";
  try{
    const sent=await api(`/v24/groups/${gid}/messages`,{method:"POST",body:JSON.stringify({text})});
    if(token===state.token&&state.activeGroup?.id===gid){if(sent?.id&&!state.groupMessages.some(x=>x.id===sent.id))state.groupMessages.push(sent);renderGroupMessages();}
    scheduleChatListRefresh();
  }catch(e){if(token===state.token&&state.activeGroup?.id===gid&&!$("groupMessageInput").value)$("groupMessageInput").value=text;toast(e.message,true)}
}
let groupSuggest303=false;
async function groupSuggestReply(){
  if(!state.activeGroup||state.activeGroup.ai_mode!=="ASSIST"||groupSuggest303)return;
  const gid=state.activeGroup.id,epoch=conversationEpoch300,token=state.token,btn=$("groupSuggestBtn");
  groupSuggest303=true;btn.disabled=true;btn.textContent="Q is thinking…";
  try{
  const r=await api(`/v24/groups/${gid}/suggest`,{method:"POST"});
  if(epoch!==conversationEpoch300||token!==state.token||state.activeGroup?.id!==gid||state.activeGroup.ai_mode!=="ASSIST")return;
  const el=$("groupSuggestionCard");
  el.classList.remove("hidden");el.innerHTML=`<strong>Q group suggestion</strong><p></p><div class="suggestion-actions"><button class="ghost" data-a="d">Discard</button><button class="ghost" data-a="e">Edit</button><button class="primary" data-a="s">Send</button></div>`;el.querySelector("p").textContent=r.reply;
  el.querySelector('[data-a="d"]').onclick=()=>el.classList.add("hidden");el.querySelector('[data-a="e"]').onclick=()=>{$("groupMessageInput").value=r.reply;el.classList.add("hidden")};el.querySelector('[data-a="s"]').onclick=async()=>{if(token!==state.token||state.activeGroup?.id!==gid)return;try{await api(`/v24/groups/${gid}/messages`,{method:"POST",body:JSON.stringify({text:r.reply})});el.classList.add("hidden");if(token===state.token&&state.activeGroup?.id===gid)await openGroup(gid)}catch(e){toast(e.message,true)}};
  }catch(e){if(token===state.token&&state.activeGroup?.id===gid)toast(e.message,true)}finally{groupSuggest303=false;btn.disabled=false;btn.textContent="✨ Suggest reply"}
}
async function groupCatchup(){try{const r=await api(`/v24/groups/${state.activeGroup.id}/summary`,{method:"POST"});openModal(`<h3>🧠 Catch me up</h3><p>${escapeHtml(r.summary||"")}</p>${(r.decisions||[]).map(x=>`<p>✓ ${escapeHtml(x)}</p>`).join("")}${(r.actions||[]).map(x=>`<p>→ ${escapeHtml(x)}</p>`).join("")}`)}catch(e){toast(e.message,true)}}
async function groupAsk(){openModal(`<h3>Q · ${escapeHtml(state.activeGroup.name)}</h3><textarea id="gqText" placeholder="What did everyone decide?"></textarea><button id="gqGo" class="primary full">Ask Q</button><div id="gqAns"></div>`);$("gqGo").onclick=async()=>{try{const r=await api(`/v24/groups/${state.activeGroup.id}/ask`,{method:"POST",body:JSON.stringify({question:$("gqText").value})});$("gqAns").innerHTML=`<div class="answer-box">${escapeHtml(r.answer)}</div>`}catch(e){$("gqAns").textContent=e.message}}}
async function groupSettings(){
  if(typeof window.openUpgradedGroupSettings==="function")return window.openUpgradedGroupSettings();
  const g=state.activeGroup;
  openModal(`<h3>👥 ${escapeHtml(g.name)}</h3><label>AI mode<select id="gMode"><option>OFF</option><option>ASSIST</option><option>SUMMARY</option></select></label><label>Tone<input id="gTone" value="${escapeHtml(g.tone)}"></label>
  ${g.role==="ADMIN"?`<label class="upload">🖼 Change group photo<input id="gPhoto" type="file" accept="image/*" hidden></label><label>Add member<input id="gAdd" placeholder="Search username"></label><div id="gAddResults"></div>`:""}
  <button id="gSave" class="primary">Save</button><div class="group-member-list">${g.members.map(m=>`<div class="group-member"><span>${avatarHtml(m)} ${escapeHtml(m.display_name)} @${escapeHtml(m.username)}</span><span><strong>${m.role}</strong>${g.role==="ADMIN"&&m.id!==state.user.id&&m.id!==g.created_by?` <button class="mini" data-role="${m.id}">${m.role==="ADMIN"?"Make member":"Make admin"}</button><button class="mini" data-remove="${m.id}">Remove</button>`:""}</span></div>`).join("")}</div><p class="micro">AUTO replies are disabled for groups.</p>`);
  $("gMode").value=g.ai_mode;
  $("gSave").onclick=async()=>{await api(`/v24/groups/${g.id}/settings`,{method:"PUT",body:JSON.stringify({ai_mode:$("gMode").value,tone:$("gTone").value})});closeModal();await openGroup(g.id)};
  if(g.role==="ADMIN"){
    $("gPhoto").onchange=async e=>{const f=e.target.files[0];if(!f)return;const fd=new FormData();fd.append("file",f);await api(`/v24/groups/${g.id}/photo`,{method:"POST",body:fd});closeModal();await openGroup(g.id);toast("Group photo updated")};
    $("gAdd").oninput=async e=>{const q=e.target.value.trim();if(q.length<2){$("gAddResults").innerHTML="";return}const rows=await api(`/users/search?q=${encodeURIComponent(q)}`);$("gAddResults").innerHTML=rows.filter(u=>!g.members.some(m=>m.id===u.id)).map(u=>`<div class="user-result"><span>${escapeHtml(u.display_name)} @${escapeHtml(u.username)}</span><button class="mini" data-add="${u.id}">Add</button></div>`).join("");qsa("[data-add]").forEach(b=>b.onclick=async()=>{await api(`/v24/groups/${g.id}/members`,{method:"POST",body:JSON.stringify({user_id:Number(b.dataset.add)})});closeModal();await openGroup(g.id);groupSettings()})};
    qsa("[data-role]").forEach(b=>b.onclick=async()=>{const uid=Number(b.dataset.role),m=g.members.find(x=>x.id===uid);await api(`/v24/groups/${g.id}/members/${uid}`,{method:"PUT",body:JSON.stringify({role:m.role==="ADMIN"?"MEMBER":"ADMIN"})});closeModal();await openGroup(g.id);groupSettings()});
    qsa("[data-remove]").forEach(b=>b.onclick=async()=>{if(!confirm("Remove this member?"))return;await api(`/v24/groups/${g.id}/members/${Number(b.dataset.remove)}`,{method:"DELETE"});closeModal();await openGroup(g.id);groupSettings()});
  }
}
window.openGroup=openGroup;

async function toggleVoice(target="direct"){
  if(state.mediaRecorder&&state.mediaRecorder.state==="recording"){state.mediaRecorder.stop();return}
  try{
    const stream=await navigator.mediaDevices.getUserMedia({audio:true});state.voiceChunks=[];state.voiceStartedAt=Date.now();state.voiceTarget=target;
    const mime=MediaRecorder.isTypeSupported("audio/webm;codecs=opus")?"audio/webm;codecs=opus":"audio/webm";
    const rec=new MediaRecorder(stream,{mimeType:mime});state.mediaRecorder=rec;const btn=target==="group"?$("groupVoiceBtn"):$("voiceBtn");btn.classList.add("recording");btn.textContent="■";
    rec.ondataavailable=e=>{if(e.data.size)state.voiceChunks.push(e.data)};
    rec.onstop=async()=>{stream.getTracks().forEach(t=>t.stop());btn.classList.remove("recording");btn.textContent="🎙";const blob=new Blob(state.voiceChunks,{type:mime}),fd=new FormData();fd.append("file",blob,"voice-note.webm");fd.append("duration_ms",String(Date.now()-state.voiceStartedAt));
      try{toast("Transcribing and sending voice note…");if(target==="group"&&state.activeGroup){await api(`/v24/groups/${state.activeGroup.id}/voice`,{method:"POST",body:fd});await openGroup(state.activeGroup.id)}else if(state.activeChat){await api(`/v24/chats/${state.activeChat.id}/voice`,{method:"POST",body:fd});await openChat(state.activeChat.id,false)}}catch(e){toast(e.message,true)}state.mediaRecorder=null};
    rec.start(250);
  }catch(e){toast("Microphone unavailable: "+e.message,true)}
}
async function loadVoice(id,isGroup,button){
  try{const url=isGroup?`/v24/group-media/${id}`:`/media/${id}`;const r=await fetch(url,{headers:authHeaders()});if(!r.ok)throw new Error(`Audio HTTP ${r.status}`);const blob=await r.blob(),src=URL.createObjectURL(blob),audio=document.createElement("audio");audio.controls=true;audio.src=src;
    const speed=document.createElement("button");speed.className="mini";speed.textContent="1×";speed.onclick=()=>{audio.playbackRate=audio.playbackRate===1?1.5:audio.playbackRate===1.5?2:1;speed.textContent=audio.playbackRate+"×"};button.replaceWith(audio);audio.parentElement?.appendChild(speed);audio.play().catch(()=>{})}
  catch(e){toast(e.message,true)}
}
async function voiceAI(id){try{const r=await api(`/v24/voice/${id}/ai`,{method:"POST"});openModal(`<h3>Q · Voice note</h3><p><strong>Transcript</strong></p><p>${escapeHtml(r.transcript)}</p><p><strong>Summary</strong></p><p>${escapeHtml(r.summary)}</p>${r.suggested_reply?`<div class="answer-box">${escapeHtml(r.suggested_reply)}</div><button id="vUse" class="primary">Use reply</button>`:""}`);if($("vUse"))$("vUse").onclick=()=>{$("messageInput").value=r.suggested_reply;closeModal();saveDraft(r.suggested_reply)}}catch(e){toast(e.message,true)}}
async function downloadGroupMedia(id,name){try{const r=await fetch(`/v24/group-media/${id}`,{headers:authHeaders()});if(!r.ok)throw new Error("Download failed");const b=await r.blob(),u=URL.createObjectURL(b),a=document.createElement("a");a.href=u;a.download=name||"group-file";a.click();setTimeout(()=>URL.revokeObjectURL(u),1000)}catch(e){toast(e.message,true)}}
window.downloadGroupMedia=downloadGroupMedia;window.loadVoice=loadVoice;window.voiceAI=voiceAI;

function startTone(kind){
  stopRing();
  try{
    const AC=window.AudioContext||window.webkitAudioContext,ctx=new AC();
    state.ringAudio={ctx,timer:null};
    const beep=()=>{const o=ctx.createOscillator(),g=ctx.createGain();o.frequency.value=kind==="incoming"?740:440;g.gain.value=.035;o.connect(g);g.connect(ctx.destination);o.start();o.stop(ctx.currentTime+.22)};
    beep();state.ringAudio.timer=setInterval(beep,kind==="incoming"?900:1600);
  }catch{}
}
function stopRing(){
  if(state.ringAudio){
    clearInterval(state.ringAudio.timer);
    try{state.ringAudio.ctx.close()}catch{}
    state.ringAudio=null;
  }
}
function cleanupRemoteAudio(){
  const host=$("remoteAudio");if(!host)return;
  [...host.querySelectorAll("audio,video")].forEach(el=>{
    try{el.pause()}catch{}
    try{el.srcObject=null}catch{}
    try{el.removeAttribute("src")}catch{}
    el.remove();
  });
  host.innerHTML="";
  clearVideoHost("remoteVideo");clearVideoHost("localVideo");
}
function startCallTimer(){
  clearInterval(state.callTimerHandle);state.callSeconds=0;$("callTimer").textContent="00:00";
  state.callTimerHandle=setInterval(()=>{$("callTimer").textContent=formatDuration(++state.callSeconds)},1000);
}
function friendlyCallMediaError(err,isVideo){
  const raw=String(err?.name||"")+" "+String(err?.message||err||"");
  if(/NotAllowedError|PermissionDeniedError|permission\s*denied/i.test(raw)){
    return isVideo
      ?"Microphone/camera permission denied. Tap the lock/site-settings icon in your browser address bar → Permissions → Allow Microphone & Camera, then try again."
      :"Microphone permission denied. Tap the lock/site-settings icon in your browser address bar → Permissions → Allow Microphone, then try again.";
  }
  if(/NotFoundError|DevicesNotFoundError|requested device not found/i.test(raw)){
    return "No microphone found on this device. Connect a mic/headset and try again.";
  }
  if(/NotReadableError|TrackStartError|could not start/i.test(raw)){
    return "Microphone is busy in another app or tab. Close the other call/recorder and try again.";
  }
  return err?.message||"Could not access microphone for call.";
}
async function requestCallMediaPermission(isVideo){
  if(!window.isSecureContext||!navigator.mediaDevices?.getUserMedia){
    throw new Error("Calling requires HTTPS and a browser that supports microphone access.");
  }
  // Request inside the user click gesture before async API calls so iOS Safari / Android Chrome never drop activation.
  try{
    const s=await navigator.mediaDevices.getUserMedia(isVideo?{audio:true,video:{facingMode:"user"}}:{audio:true});
    s.getTracks().forEach(t=>{try{t.stop()}catch{}});
    return {audio:true,video:!!isVideo};
  }catch(firstErr){
    if(isVideo){
      try{
        const audioOnly=await navigator.mediaDevices.getUserMedia({audio:true});
        audioOnly.getTracks().forEach(t=>{try{t.stop()}catch{}});
        toast("Camera permission denied or unavailable. Continuing with voice only.",true);
        return {audio:true,video:false};
      }catch(audioErr){
        throw new Error(friendlyCallMediaError(audioErr,true));
      }
    }
    throw new Error(friendlyCallMediaError(firstErr,false));
  }
}
async function beginCall(chatId,person,callType="VOICE"){
  if(state.callPhase!=="idle"){
    toast("You already have a call in progress.",true);return;
  }
  state.callPhase="starting";state.callType=String(callType||"VOICE").toUpperCase();state.cameraFacing="user";
  try{
    await requestCallMediaPermission(state.callType==="VIDEO");
    // V2132_BUSY_RECHECK: only retry if LiveKit confirms the old room is absent.
    const payload={method:"POST",body:JSON.stringify({chat_id:chatId,call_type:state.callType})};
    let join;
    try{join=await api("/v24/calls/start",payload)}
    catch(first){
      if(!/already active|already in another call/i.test(String(first?.message||"")))throw first;
      const found=await api("/v2132/calls/reconcile",{method:"POST",body:"{}"}).catch(()=>null);
      if(!found?.resolved_count)throw first;
      join=await api("/v24/calls/start",payload);
    }
    state.callType=String(join.call?.call_type||state.callType).toUpperCase();
    state.callPhase="ringing";prepareCallUi(person||state.activeChat?.other_user||{},"Ringing…");
    startTone("outgoing");
    await connectCallRoom(join,(person||state.activeChat?.other_user||{}).display_name||"LEMMIQ user",false);
    clearTimeout(state.callTimeoutHandle);
    state.callTimeoutHandle=setTimeout(()=>{
      if(state.callPhase==="ringing"){
        toast("No answer");
        endVoiceCall(true);
      }
    },45000);
  }catch(e){
    const strayId=state.callId;const strayRoom=state.callRoom;
    state.callPhase="idle";state.callId=null;state.callRoom=null;cleanupRemoteAudio();stopRing();
    try{strayRoom?.disconnect()}catch{}
    if(strayId)api(`/v24/calls/${strayId}/end`,{method:"POST"}).catch(()=>{});
    $("callOverlay")?.classList.add("hidden");
    toast(friendlyCallMediaError(e,state.callType==="VIDEO"),true);
  }
}
async function beginVoiceCall(chatId,person){return beginCall(chatId,person,"VOICE")}
async function beginVideoCall(chatId,person){return beginCall(chatId,person,"VIDEO")}
async function startVoiceCall(){if(state.activeChat)await beginVoiceCall(state.activeChat.id,state.activeChat.other_user)}
async function startVideoCall(){if(state.activeChat)await beginVideoCall(state.activeChat.id,state.activeChat.other_user)}
function prepareCallUi(user,stateText="Ringing…"){
  const video=state.callType==="VIDEO";
  $("callCard")?.classList.toggle("v602-video-call",video);
  $("callState").textContent=stateText;$("callTimer").textContent="";
  $("callOverlay").classList.remove("hidden");
  $("callPerson").textContent=user?.display_name||"LEMMIQ user";
  $("callAvatar").innerHTML=user?.avatar_url?`<img src="${escapeHtml(user.avatar_url)}">`:escapeHtml(initials(user?.display_name||"LEMMIQ"));
  $("callEyebrow").textContent=video?"LEMMIQ VIDEO":"LEMMIQ VOICE";
  $("callFoot").textContent="LEMMIQ V6.1.1";
  $("callVideoStage").classList.toggle("hidden",!video);
  $("callAvatar").classList.toggle("hidden",video);
  $("cameraCallBtn").classList.toggle("hidden",!video);
  $("flipCameraBtn").classList.toggle("hidden",!video);
}
async function loadCalls(){
  const rows=await api("/v24/calls");
  state.callHistory=rows;
  const el=$("callsList");if(!el)return;
  el.innerHTML=rows.length?rows.map(c=>{
    const status=(c.status||"").toUpperCase(),video=String(c.call_type||"VOICE").toUpperCase()==="VIDEO";
    const cls=status==="MISSED"?"missed":status==="RINGING"?"noanswer":"completed";
    const kind=video?"video call":"voice call";
    const label=status==="MISSED"?`Missed ${kind}`:status==="RINGING"?`No answer · ${kind}`:status==="DECLINED"?`Declined ${kind}`:(kind[0].toUpperCase()+kind.slice(1));
    const detail=c.duration_seconds?`${formatDuration(c.duration_seconds)} · ${new Date(c.started_at).toLocaleString()}`:new Date(c.started_at).toLocaleString();
    return `<div class="call-history-row">${avatarHtml(c.other_user)}
      <div class="body"><strong>${escapeHtml(c.other_user?.display_name||"LEMMIQ user")}</strong><small class="call-status ${cls}">${escapeHtml(label)} · ${escapeHtml(detail)}</small></div>
      <button class="ghost" data-callback="${c.chat_id}" data-call-type="${video?"VIDEO":"VOICE"}">${video?"🎥":"📞"} Call back</button></div>`;
  }).join(""):`<p class="micro">No LEMMIQ calls yet.</p>`;
  qsa("[data-callback]").forEach(b=>b.onclick=()=>{
    const c=rows.find(x=>x.chat_id===Number(b.dataset.callback));
    if(c)beginCall(c.chat_id,c.other_user,b.dataset.callType||c.call_type||"VOICE");
  });
}
function clearVideoHost(id){
  const host=$(id);if(!host)return;
  [...host.querySelectorAll("video")].forEach(el=>{try{el.pause()}catch{};try{el.srcObject=null}catch{};el.remove()});host.innerHTML="";
}
function attachVideoTrack(track,hostId,muted=false){
  const host=$(hostId);if(!host||!track)return;
  clearVideoHost(hostId);
  const el=track.attach();el.autoplay=true;el.playsInline=true;el.muted=muted;host.appendChild(el);
}
async function syncLocalVideoPreview(){
  if(state.callType!=="VIDEO"||!state.callRoom)return;
  const {Track}=LivekitClient;
  const pub=state.callRoom.localParticipant.getTrackPublication(Track.Source.Camera);
  const track=pub?.videoTrack||pub?.track;
  if(track)attachVideoTrack(track,"localVideo",true);else clearVideoHost("localVideo");
  $("cameraCallBtn").textContent=state.callRoom.localParticipant.isCameraEnabled?"📷":"🚫";
}
async function connectCallRoom(join,person,incoming){
  if(!window.LivekitClient)throw new Error("LiveKit client unavailable");
  if(state.callRoom){
    try{await state.callRoom.localParticipant?.setCameraEnabled(false)}catch{}
    try{await state.callRoom.localParticipant?.setMicrophoneEnabled(false)}catch{}
    try{state.callRoom.disconnect()}catch{}
    cleanupRemoteAudio();
  }
  state.callType=String(join.call?.call_type||state.callType||"VOICE").toUpperCase();
  const {Room,RoomEvent,Track}=LivekitClient,room=new Room();
  state.callRoom=room;state.callId=join.call.id;$("callPerson").textContent=person;
  room.on(RoomEvent.ParticipantConnected,()=>onRemoteAnswered());
  room.on(RoomEvent.TrackSubscribed,track=>{
    if(track.kind===Track.Kind.Audio){
      const el=track.attach();el.autoplay=true;el.dataset.callId=state.callId||"";$("remoteAudio").appendChild(el);
    }else if(track.kind===Track.Kind.Video){attachVideoTrack(track,"remoteVideo",false);onRemoteAnswered()}
  });
  if(RoomEvent.TrackUnsubscribed)room.on(RoomEvent.TrackUnsubscribed,track=>{try{track.detach().forEach?.(x=>x.remove())}catch{}});
  room.on(RoomEvent.Disconnected,()=>{
    if(state.callRoom!==room)return;
    if(state.callPhase==="connected"||state.callPhase==="connecting"){
      $("callState").textContent="Call ended";setTimeout(()=>endVoiceCall(false),300);
    }
  });
  await room.connect(join.ws_url,join.token);
  if(state.callRoom!==room){try{room.disconnect()}catch{};return}
  await room.localParticipant.setMicrophoneEnabled(true);
  if(state.callType==="VIDEO"){
    try{await room.localParticipant.setCameraEnabled(true);await syncLocalVideoPreview()}
    catch(e){toast("Camera unavailable. Continuing with camera off.",true)}
    const remote=[...(room.remoteParticipants?.values?.()||[])][0];
    const pub=remote?.getTrackPublication?.(Track.Source.Camera);const vt=pub?.videoTrack||pub?.track;if(vt)attachVideoTrack(vt,"remoteVideo",false);
  }
  if(incoming||room.remoteParticipants?.size>0)onRemoteAnswered();
}
function onRemoteAnswered(){
  if(state.callPhase==="connected")return;
  stopRing();clearTimeout(state.callTimeoutHandle);
  state.callPhase="connected";$("callState").textContent="Connected";$("callTimer").textContent="00:00";startCallTimer();
}
function showIncomingCall(p){
  if(state.callPhase!=="idle"){
    api(`/v24/calls/${p.call_id}/decline`,{method:"POST"}).catch(()=>{});toast("Incoming call declined because you are already in a call.");return;
  }
  state.callPhase="incoming";state.callId=p.call_id;state.callType=String(p.call_type||"VOICE").toUpperCase();
  const video=state.callType==="VIDEO";
  openModal(`<h3>${video?"🎥":"📞"} Incoming LEMMIQ ${video?"video":"voice"} call</h3><p><strong>${escapeHtml(p.caller_name||"LEMMIQ user")}</strong> is calling.</p><div class="suggestion-actions"><button id="incDecline" class="danger">Decline</button><button id="incAnswer" class="primary">${video?"Answer video":"Answer"}</button></div>`);
  startTone("incoming");
  $("incDecline").onclick=async()=>{
    const id=p.call_id;stopRing();state.callPhase="ending";
    try{await api(`/v24/calls/${id}/decline`,{method:"POST"})}catch(e){toast(e.message,true)}
    finally{state.callId=null;state.callPhase="idle";closeModal();cleanupRemoteAudio()}
  };
  $("incAnswer").onclick=async()=>{
    stopRing();
    try{
      await requestCallMediaPermission(video);
      const join=await api(`/v24/calls/${p.call_id}/join`,{method:"POST"});
      closeModal();state.callPhase="connecting";prepareCallUi({display_name:p.caller_name||"LEMMIQ user",avatar_url:p.caller_avatar_url},"Connecting…");
      await connectCallRoom(join,p.caller_name||"LEMMIQ user",true);
    }catch(e){
      const strayRoom=state.callRoom;state.callRoom=null;
      try{strayRoom?.disconnect()}catch{}
      state.callId=null;state.callPhase="idle";closeModal();$("callOverlay")?.classList.add("hidden");
      toast(friendlyCallMediaError(e,video),true);
    }
  };
}
async function endVoiceCall(notify=true){
  if(state.callPhase==="idle")return;
  const id=state.callId,room=state.callRoom;state.callPhase="ending";
  stopRing();clearInterval(state.callTimerHandle);clearTimeout(state.callTimeoutHandle);state.callTimerHandle=null;state.callTimeoutHandle=null;
  try{await room?.localParticipant?.setCameraEnabled(false)}catch{}
  try{await room?.localParticipant?.setMicrophoneEnabled(false)}catch{}
  try{room?.removeAllListeners?.()}catch{};try{room?.disconnect()}catch{}
  cleanupRemoteAudio();state.callRoom=null;
  if(notify&&id)try{await api(`/v24/calls/${id}/end`,{method:"POST"})}catch{}
  state.callId=null;state.callPhase="idle";state.callSeconds=0;state.callType="VOICE";
  $("callOverlay").classList.add("hidden");
  if(state.activeChat)openChat(state.activeChat.id,false).catch(()=>{});
}
async function toggleCallMute(){
  if(!state.callRoom)return;
  const enabled=state.callRoom.localParticipant.isMicrophoneEnabled;
  await state.callRoom.localParticipant.setMicrophoneEnabled(!enabled);$("muteCallBtn").textContent=enabled?"🔇":"🎙";
}
async function toggleCallCamera(){
  if(!state.callRoom||state.callType!=="VIDEO")return;
  try{await state.callRoom.localParticipant.setCameraEnabled(!state.callRoom.localParticipant.isCameraEnabled);await syncLocalVideoPreview()}
  catch(e){toast(e.message||"Could not change camera",true)}
}
async function flipCallCamera(){
  if(!state.callRoom||state.callType!=="VIDEO")return;
  try{
    const {Track}=LivekitClient,pub=state.callRoom.localParticipant.getTrackPublication(Track.Source.Camera),track=pub?.videoTrack||pub?.track;
    if(!track)return toast("Turn the camera on first.");
    state.cameraFacing=state.cameraFacing==="user"?"environment":"user";
    await track.restartTrack({facingMode:state.cameraFacing});await syncLocalVideoPreview();
  }catch(e){toast(e.message||"Could not switch camera",true)}
}

async function loadStatuses(){
  state.statuses=await api("/v24/status");
  renderStatuses();
}
function latestByUser(rows){
  const m=new Map();
  [...rows].sort((a,b)=>new Date(b.created_at)-new Date(a.created_at)).forEach(s=>{if(!m.has(s.user.id))m.set(s.user.id,s)});
  return [...m.values()];
}
function statusStoryTile(s,mine=false){
  const ring=s.viewed&&!mine?" viewed":"";
  return `<button class="status-story" data-status-id="${s.id}">
    <span class="status-story-ring${ring}">${avatarHtml(s.user)}</span>
    <span class="status-story-name">${escapeHtml(mine?"My status":s.user.display_name)}</span>
  </button>`;
}
function renderStatuses(){
  const mine=state.statuses.filter(s=>s.user.id===state.user.id).sort((a,b)=>new Date(b.created_at)-new Date(a.created_at));
  const other=latestByUser(state.statuses.filter(s=>s.user.id!==state.user.id));
  state.statusStoryIds=[...(mine[0]?[mine[0].id]:[]),...other.map(s=>s.id)];

  $("statusStories").innerHTML=`<button class="status-story add-story" id="addStatusStory">
      <span class="status-story-ring add">${avatarHtml(state.user)}<b>＋</b></span>
      <span class="status-story-name">Add status</span>
    </button>`+
    (mine[0]?statusStoryTile(mine[0],true):"")+
    other.map(s=>statusStoryTile(s,false)).join("");

  $("myStatusList").innerHTML=mine.length?mine.map(s=>`<button class="status-list-row" data-status-id="${s.id}">
      <span class="status-list-avatar">${avatarHtml(s.user)}</span>
      <span class="body"><strong>${escapeHtml(s.text||s.kind)}</strong><small>${timeOnly(s.created_at)} · ${s.view_count||0} views</small></span>
      <span>›</span>
    </button>`).join(""):`<p class="micro">No active status.</p>`;

  $("statusList").innerHTML=other.length?other.map(s=>`<button class="status-list-row" data-status-id="${s.id}">
      <span class="status-story-ring mini${s.viewed?" viewed":""}">${avatarHtml(s.user)}</span>
      <span class="body"><strong>${escapeHtml(s.user.display_name)}</strong><small>${s.viewed?"Viewed":"New"} · ${timeOnly(s.created_at)}</small></span>
      <span>›</span>
    </button>`).join(""):`<p class="micro">No recent updates.</p>`;

  $("addStatusStory").onclick=showStatusCreator;
  qsa("[data-status-id]").forEach(el=>el.onclick=()=>openStatus(Number(el.dataset.statusId)));
}
function showStatusCreator(){
  openModal(`<h3>Add status</h3><textarea id="stText" maxlength="1500" placeholder="Type a status…"></textarea>
    <p class="micro">Status disappears automatically after 24 hours.</p>
    <div class="suggestion-actions"><button id="stCancel" class="ghost">Cancel</button><button id="stPost" class="primary">Post text</button></div>`);
  $("stCancel").onclick=closeModal;
  $("stPost").onclick=async()=>{
    const text=$("stText").value.trim();if(!text)return;
    await api("/v24/status/text",{method:"POST",body:JSON.stringify({text})});
    closeModal();await loadStatuses();
  };
}
async function addTextStatus(){showStatusCreator()}
async function uploadStatusMedia(file){
  if(!file)return;
  const fd=new FormData();fd.append("file",file);fd.append("caption","");
  try{toast("Posting status…");await api("/v24/status/media",{method:"POST",body:fd});await loadStatuses();toast("Status posted")}
  catch(e){toast(e.message,true)}
}
function closeStatusViewer(){
  if(state.statusBlobUrl){URL.revokeObjectURL(state.statusBlobUrl);state.statusBlobUrl=null}
  $("statusViewer").classList.add("hidden");$("statusViewer").setAttribute("aria-hidden","true");
  $("statusViewerBody").innerHTML="";state.statusIndex=-1;
}
async function showStatusAt(index){
  if(!state.statusStoryIds.length)return;
  const i=Math.max(0,Math.min(index,state.statusStoryIds.length-1));
  const id=state.statusStoryIds[i];
  let s=state.statuses.find(x=>x.id===id);if(!s)return;
  state.statusIndex=i;
  try{s=await api(`/v24/status/${id}/view`,{method:"POST"});state.statuses=state.statuses.map(x=>x.id===id?s:x)}
  catch(e){toast(e.message,true);return}
  renderStatuses();

  if(state.statusBlobUrl){URL.revokeObjectURL(state.statusBlobUrl);state.statusBlobUrl=null}
  $("statusViewer").classList.remove("hidden");$("statusViewer").setAttribute("aria-hidden","false");
  $("statusViewerAvatar").innerHTML=s.user.avatar_url?`<img src="${escapeHtml(s.user.avatar_url)}" alt="">`:escapeHtml(initials(s.user.display_name));
  $("statusViewerName").textContent=s.user.display_name;
  $("statusViewerTime").textContent=timeOnly(s.created_at);
  $("statusDeleteBtn").classList.toggle("hidden",s.user.id!==state.user.id);
  $("statusReplyBtn").classList.toggle("hidden",s.user.id===state.user.id);
  $("statusPrevBtn").disabled=i===0;$("statusNextBtn").disabled=i===state.statusStoryIds.length-1;
  $("statusProgressBar").style.width="100%";

  let body="";
  if(s.media_url){
    try{
      const r=await fetch(s.media_url,{headers:authHeaders()});
      if(!r.ok)throw new Error("Could not load status media");
      const blob=await r.blob();state.statusBlobUrl=URL.createObjectURL(blob);
      body=s.kind==="VIDEO"
        ?`<video class="status-full-media" src="${state.statusBlobUrl}" controls autoplay playsinline></video>`
        :`<img class="status-full-media" src="${state.statusBlobUrl}" alt="Status">`;
    }catch(e){body=`<p class="status-error">${escapeHtml(e.message)}</p>`}
  }else{
    body=`<div class="status-text-story">${escapeHtml(s.text||"Status")}</div>`;
  }
  if(s.media_url&&s.text)body+=`<div class="status-caption">${escapeHtml(s.text)}</div>`;
  $("statusViewerBody").innerHTML=body;

  $("statusDeleteBtn").onclick=async()=>{await api(`/v24/status/${s.id}`,{method:"DELETE"});closeStatusViewer();await loadStatuses()};
  $("statusReplyBtn").onclick=async()=>{
    const c=await api("/chats/direct",{method:"POST",body:JSON.stringify({user_id:s.user.id})});
    closeStatusViewer();setView("chats");await loadChats();await openChat(c.id);
    $("messageInput").value=`Replied to your status: ${s.text||s.kind}`;await saveDraft($("messageInput").value);
  };
}
async function openStatus(id){
  let index=state.statusStoryIds.indexOf(id);
  if(index<0){state.statusStoryIds=[id,...state.statusStoryIds.filter(x=>x!==id)];index=0}
  await showStatusAt(index);
}
window.openStatus=openStatus;

async function runTrust(text,refresh=false){
  $("trustResult").classList.remove("hidden");$("trustResult").innerHTML="<h3>🛡 Checking…</h3><p>Analysing scam signals and available evidence.</p>";
  try{const r=await api(`/trust/check${refresh?"?refresh=true":""}`,{method:"POST",body:JSON.stringify({text})});renderTrustResult(r);await loadTrustHistory();setView("trust")}
  catch(e){$("trustResult").innerHTML=`<h3>Could not complete check</h3><p>${escapeHtml(e.message)}</p>`}
}
function renderTrustResult(r){
  const sources=(r.sources||[]).map(s=>`<a class="source" target="_blank" rel="noopener" href="${escapeHtml(s.url)}">↗ ${escapeHtml(s.title||s.url)}</a>`).join("");
  $("trustResult").innerHTML=`<span class="status">${escapeHtml(r.status||"UNVERIFIED")}</span><h3>${escapeHtml(r.summary||"Trust result")}</h3><p><strong>Evidence confidence: ${Number(r.confidence||0)}%</strong></p>${(r.reasons||[]).map(x=>`<p>• ${escapeHtml(x)}</p>`).join("")}${sources}${r.advice?`<p><strong>Advice:</strong> ${escapeHtml(r.advice)}</p>`:""}<p class="micro">${r.checked_at?`Checked ${new Date(r.checked_at).toLocaleString()} · `:""}${r.cached?"Saved result reused. ":""}Confidence reflects evidence strength, not certainty.</p>${r.checked_text?`<button id="refreshTrustResult" class="ghost">↻ Refresh check</button>`:""}`;
  if($("refreshTrustResult"))$("refreshTrustResult").onclick=()=>runTrust(r.checked_text,true);
}
async function loadTrustHistory(){
  const q=($("trustHistorySearch")?.value||"").trim();state.trustHistory=await api(`/trust/history${q?`?q=${encodeURIComponent(q)}`:""}`);
  $("trustHistoryList").innerHTML=state.trustHistory.length?state.trustHistory.map(h=>`<div class="history-item"><strong>${escapeHtml(h.status.replaceAll("_"," "))}</strong><p>${escapeHtml(h.checked_text).slice(0,240)}</p><p class="micro">${new Date(h.checked_at).toLocaleString()} · ${h.confidence}% evidence strength</p><button class="mini" onclick="openTrustHistory(${h.id})">Open</button><button class="mini" onclick="deleteTrustHistory(${h.id})">Delete</button></div>`).join(""):`<p class="micro">No saved Trust checks yet.</p>`;
}
function openTrustHistory(id){const h=state.trustHistory.find(x=>x.id===id);if(h)renderTrustResult(h)}
async function deleteTrustHistory(id){await api(`/trust/history/${id}`,{method:"DELETE"});await loadTrustHistory()}
window.openTrustHistory=openTrustHistory;window.deleteTrustHistory=deleteTrustHistory;

function runQStarter(prompt){
  setView("agent");
  $("agentQuestion").value=prompt;
  setTimeout(()=>askAgent(),30);
}
function askQFromChatSearch(){
  const q=$("chatFilter").value.trim();
  if(!q){setView("agent");$("agentQuestion").focus();return}
  runQStarter(q);
}

async function loadAgentV24(){
  try{
    const [home,vision,coord,social]=await Promise.all([
      api("/v27/q/home"),
      api("/v27/vision"),
      api("/v27/q/coordination"),
      api("/v24/social-iq/brief").catch(()=>({count:0,promises:0,follow_ups:0,items:[]}))
    ]);
    state.qHome=home;
    state.vision=vision;
    state.qCoordination=coord;
    state.socialBrief=social;
    renderQHome();
  }catch(e){toast(e.message,true)}
}
function renderQHome(){
  const h=state.qHome||{today:{},memory:{},q_to_q:{}};
  const t=h.today||{},m=h.memory||{},qq=h.q_to_q||{};
  if($("qTodayTitle")){
    const bits=[];
    if(t.needs_reply_count)bits.push(`${t.needs_reply_count} need reply`);
    if(t.follow_ups)bits.push(`${t.follow_ups} follow-up${t.follow_ups===1?"":"s"}`);
    if(t.promises)bits.push(`${t.promises} promise${t.promises===1?"":"s"}`);
    $("qTodayTitle").textContent=bits.length?bits.join(" · "):"You're caught up ✓";
    $("qTodayMeta").textContent=t.summary||"";
  }
  if($("qToQSummary"))$("qToQSummary").textContent=(qq.pending_count||0)?`${qq.pending_count} active plan${qq.pending_count===1?"":"s"}`:"No active plans";
  if($("qMemorySummary"))$("qMemorySummary").textContent=`${m.count||0} conversation memories`;
  const vc=m.vision_count||state.vision.length||0;
  if($("qVisionSummary"))$("qVisionSummary").textContent=`${vc} saved scan${vc===1?"":"s"}`;
  renderQPlans();
  renderVisionRecent();
}
function renderQPlans(){
  const card=$("qToQPlansCard"),host=$("qToQPlans");
  if(!card||!host)return;
  const groups=new Map();
  for(const r of (state.qCoordination?.outbox||[])){
    if(!["PENDING","RESPONDED"].includes(r.status))continue;
    if(!groups.has(r.request_key))groups.set(r.request_key,[]);
    groups.get(r.request_key).push(r);
  }
  const rows=[...groups.values()];
  card.classList.toggle("hidden",!rows.length);
  host.innerHTML=rows.map(g=>{
    const first=g[0];
    const names=[...new Set(g.map(x=>x.target?.display_name).filter(Boolean))].join(", ");
    const replied=g.filter(x=>x.status==="RESPONDED").length;
    const humanStatus=replied===0?`Waiting for ${names||"response"}`:replied<g.length?`${replied} replied · waiting for ${g.length-replied}`:"All responses received";
    return `<div class="q27-plan"><div><strong>${escapeHtml(first.prompt)}</strong><small>${escapeHtml(humanStatus)}</small></div><button class="mini" onclick="cancelQPlan('${escapeHtml(first.request_key)}')">Cancel</button></div>`;
  }).join("");
}
async function cancelQPlan(key){
  try{
    await api(`/v27/q/coordination/${encodeURIComponent(key)}`,{method:"DELETE"});
    await loadAgentV24();
    toast("Q-to-Q plan cancelled");
  }catch(e){toast(e.message,true)}
}
window.cancelQPlan=cancelQPlan;

function renderVisionRecent(){
  const card=$("qVisionRecentCard"),host=$("qVisionRecent");
  if(!card||!host)return;
  const rows=(state.vision||[]).slice(0,6);
  card.classList.toggle("hidden",!rows.length);
  host.innerHTML=rows.map(v=>`<button class="vision-row" onclick="openVisionMemory(${v.id})"><span>${escapeHtml(v.category||"PHOTO")}</span><strong>${escapeHtml(v.title||"Vision scan")}</strong><small>${escapeHtml(v.summary||"")}</small></button>`).join("");
}
async function uploadQVision(file){
  if(!file)return;
  const fd=new FormData();
  fd.append("file",file);
  fd.append("question",($("agentQuestion")?.value||"").trim()||"What is in this image? Give me the useful details.");
  fd.append("save","true");
  try{
    toast("Q Vision is analysing…");
    const v=await api("/v27/vision",{method:"POST",body:fd});
    await loadAgentV24();
    await openVisionMemory(v.id);
  }catch(e){toast(e.message,true)}
}
async function openVisionMemory(id){
  const v=(state.vision||[]).find(x=>x.id===Number(id))||await api(`/v27/vision/${id}`);
  if(state.visionBlobUrl){URL.revokeObjectURL(state.visionBlobUrl);state.visionBlobUrl=null}
  let imageHtml="";
  try{
    const r=await fetch(`/v27/vision/${v.id}/media`,{headers:authHeaders()});
    if(r.ok){
      const blob=await r.blob();
      state.visionBlobUrl=URL.createObjectURL(blob);
      imageHtml=`<img class="vision-preview" src="${state.visionBlobUrl}" alt="Q Vision image">`;
    }
  }catch{}
  const history=(v.history||[]).slice(-6).map(h=>`<p class="micro"><strong>${h.role==="q"?"Q":"You"}:</strong> ${escapeHtml(h.text)}</p>`).join("");
  openModal(`<h3>📷 ${escapeHtml(v.title||"Q Vision")}</h3>${imageHtml}<span class="tag">${escapeHtml(v.category||"OTHER")}</span><p>${escapeHtml(v.summary||"")}</p>${v.extracted_text?`<h4>Extracted text</h4><p class="vision-extracted">${escapeHtml(v.extracted_text)}</p>`:""}${history?`<h4>Conversation</h4>${history}`:""}<textarea id="visionFollow" placeholder="Ask another question about this image…"></textarea><div class="suggestion-actions"><button id="visionDelete" class="danger">Delete</button><button id="visionAsk" class="primary">Ask Q Vision</button></div>`);
  $("visionAsk").onclick=async()=>{
    const q=$("visionFollow").value.trim();
    if(!q)return;
    try{
      $("visionAsk").disabled=true;
      $("visionAsk").textContent="Analysing…";
      const updated=await api(`/v27/vision/${v.id}/ask`,{method:"POST",body:JSON.stringify({question:q})});
      state.vision=state.vision.map(x=>x.id===updated.id?updated:x);
      closeModal();
      await openVisionMemory(updated.id);
    }catch(e){toast(e.message,true)}
  };
  $("visionDelete").onclick=async()=>{
    if(confirm("Delete this Vision memory?")){
      await api(`/v27/vision/${v.id}`,{method:"DELETE"});
      closeModal();
      await loadAgentV24();
    }
  };
}
window.openVisionMemory=openVisionMemory;

function showVisionHistory(){
  const rows=state.vision||[];
  openModal(`<h3>Q Vision memory</h3><p class="micro">Saved scans can be reopened and questioned again without rescanning.</p><div class="vision-list">${rows.length?rows.map(v=>`<button class="vision-row" onclick="closeModal();openVisionMemory(${v.id})"><span>${escapeHtml(v.category||"PHOTO")}</span><strong>${escapeHtml(v.title||"Vision scan")}</strong><small>${escapeHtml(v.summary||"")}</small></button>`).join(""):"<p>No saved scans yet.</p>"}</div>`);
}

async function startQToQ(){
  const selected=new Map();
  openModal("<h3>Q-to-Q coordination</h3><p class='micro'>Only use this for shared plans, availability or polls. Private Q memory is not shared.</p><div id='qtqSelected' class='qtq-selected'></div><input id='qtqSearch' placeholder='Search and add contacts'><p class='micro'>Select a contact, then search again to add more.</p><div id='qtqUsers' class='modal-results'></div><textarea id='qtqPrompt' placeholder='What should Q coordinate?'></textarea><textarea id='qtqOptions' placeholder='Options / times — one per line'></textarea><button id='qtqSend' class='primary full'>Send Q request</button>");
  const renderSelected=()=>{
    const el=$("qtqSelected");
    if(!el)return;
    if(!selected.size){el.innerHTML="<p class='micro'>No contacts selected yet.</p>";return}
    el.innerHTML=`<div class="qtq-selected-head"><strong>${selected.size} selected</strong></div>${[...selected.values()].map(u=>`<span class="qtq-chip">${escapeHtml(u.display_name)} @${escapeHtml(u.username)} <button type="button" data-remove-uid="${u.id}" aria-label="Remove">×</button></span>`).join("")}`;
    qsa("#qtqSelected [data-remove-uid]").forEach(b=>b.onclick=()=>{selected.delete(Number(b.dataset.removeUid));renderSelected()});
  };
  renderSelected();
  $("qtqSearch").oninput=async()=>{
    const q=$("qtqSearch").value.trim();
    if(q.length<2){$("qtqUsers").innerHTML="";return}
    try{
      const users=await api(`/users/search?q=${encodeURIComponent(q)}`);
      $("qtqUsers").innerHTML=users.map(u=>`<label class="user-result"><span>${escapeHtml(u.display_name)} @${escapeHtml(u.username)}</span><input type="checkbox" data-uid="${u.id}" ${selected.has(u.id)?"checked":""}></label>`).join("");
      qsa("#qtqUsers input[data-uid]").forEach(x=>x.onchange=()=>{
        const id=Number(x.dataset.uid),u=users.find(v=>v.id===id);
        if(x.checked&&u){selected.set(id,u);$("qtqSearch").value="";$("qtqUsers").innerHTML=""}
        else selected.delete(id);
        renderSelected();
      });
    }catch(e){toast(e.message,true)}
  };
  $("qtqSend").onclick=async()=>{
    const prompt=$("qtqPrompt").value.trim();
    const options=$("qtqOptions").value.split("\n").map(x=>x.trim()).filter(Boolean);
    if(!selected.size||!prompt)return toast("Choose at least one contact and enter a shared plan.",true);
    try{
      await api("/v27/q/coordination",{method:"POST",body:JSON.stringify({target_user_ids:[...selected.keys()],kind:options.length?"AVAILABILITY":"PLAN",prompt,options})});
      closeModal();
      await loadAgentV24();
      toast(`Q-to-Q request sent to ${selected.size} contact${selected.size===1?"":"s"}`);
    }catch(e){toast(e.message,true)}
  };
}

async function askAgent(){
  const q=$("agentQuestion").value.trim();
  if(!q)return;
  $("agentAnswer").innerHTML="<div class='answer-box'>Q is thinking…</div>";
  try{
    const r=await api("/agent/ask",{method:"POST",body:JSON.stringify({question:q,days:30,external_context:[]})});
    $("agentAnswer").innerHTML=`<div class="answer-box"><strong>Q</strong><p>${escapeHtml(r.answer||"")}</p>${(r.references||[]).slice(0,3).map(x=>`<p class="micro">• ${escapeHtml(x.contact||"")}: ${escapeHtml(x.text||"")}</p>`).join("")}</div>`;
  }catch(e){
    $("agentAnswer").innerHTML=`<div class="answer-box">${escapeHtml(e.message)}</div>`;
  }
}
async function scanSocial(){
  try{
    toast("Refreshing Q memory…");
    await api("/v24/social-iq/scan",{method:"POST"});
    await loadAgentV24();
    toast("Q memory refreshed");
  }catch(e){toast(e.message,true)}
}

// V21351_PWA_PHOTO: resize camera photos to 1600px JPEG, verify upload with /me + storage status.
async function uploadProfilePhoto(file){
  if(!file)return;
  const note=$("profilePhotoStatus"),avatar=$("meAvatar");
  if(note){note.textContent="Preparing photo…";note.dataset.error="false"}
  avatar?.classList.add("v21351-busy");
  try{
    let payload=file;
    const mime=file.type.toLowerCase();
    if(!["image/jpeg","image/png","image/webp"].includes(mime)){
      throw Error("Choose JPG, PNG or WebP. For HEIC/HEIF photos, save as JPG first.");
    }
    const bmp=await createImageBitmap(file);
    try{
      const scale=Math.min(1,1600/Math.max(bmp.width,bmp.height));
      const canvas=document.createElement("canvas");
      canvas.width=Math.max(1,Math.round(bmp.width*scale));canvas.height=Math.max(1,Math.round(bmp.height*scale));
      const ctx=canvas.getContext("2d");
      if(!ctx)throw Error("Image conversion is unavailable in this browser");
      ctx.fillStyle="#fff";ctx.fillRect(0,0,canvas.width,canvas.height);
      ctx.drawImage(bmp,0,0,canvas.width,canvas.height);
      let q=.88;
      let blob=await new Promise(ok=>canvas.toBlob(ok,"image/jpeg",q));
      while(blob?.size>5*1024*1024 && q>.52){q-=.12;blob=await new Promise(ok=>canvas.toBlob(ok,"image/jpeg",q))}
      if(!blob||blob.size>5*1024*1024)throw Error("Unable to prepare photo below 5 MB");
      payload=new File([blob],"profile.jpg",{type:"image/jpeg"});
    }finally{bmp.close?.()}
    const fd=new FormData();fd.append("file",payload);
    if(note)note.textContent="Uploading and verifying…";
    await api("/v24/profile/avatar",{method:"POST",body:fd});
    const [fresh,diagnostic]=await Promise.all([api("/me"),api("/v24/profile/avatar/status")]);
    if(!fresh.avatar_url || diagnostic.stored_ok!==true)throw Error("Upload completed but photo could not be retrieved: "+(diagnostic.reason||"unknown"));
    state.user={...state.user,...fresh};localStorage.setItem("lemmiq_user",JSON.stringify(state.user));
    renderMeAvatar();await loadChats(true);
    if(note)note.textContent="Photo uploaded and verified. Your contacts will see it after refreshing.";
    toast("Profile photo saved");
  }catch(e){if(note){note.textContent=e.message;note.dataset.error="true"}toast(e.message,true)}
  finally{avatar?.classList.remove("v21351-busy")}
}
async function removeProfilePhoto(){try{const u=await api("/v24/profile/avatar",{method:"DELETE"});state.user={...state.user,...u};localStorage.setItem("lemmiq_user",JSON.stringify(state.user));renderMeAvatar();await loadChats();toast("Profile photo removed")}catch(e){toast(e.message,true)}}

document.addEventListener("DOMContentLoaded",()=>{
  $("androidDownloadPublicBtn").onclick=installAndroidApp;
  $("loginTab").onclick=()=>{$("loginTab").classList.add("active");$("registerTab").classList.remove("active");$("loginForm").classList.remove("hidden");$("registerForm").classList.add("hidden")};
  $("registerTab").onclick=()=>{$("registerTab").classList.add("active");$("loginTab").classList.remove("active");$("registerForm").classList.remove("hidden");$("loginForm").classList.add("hidden")};
  qsa("[data-pw-target]").forEach(btn=>btn.onclick=()=>{const inp=$(btn.dataset.pwTarget);if(!inp)return;const show=inp.type==="password";inp.type=show?"text":"password";btn.textContent=show?"🙈":"👁";});
  $("loginForm").onsubmit=async e=>{e.preventDefault();try{const r=await api("/login",{method:"POST",body:JSON.stringify({username:$("loginUsername").value,password:$("loginPassword").value})});saveSession(r);showApp()}catch(err){toast(err.message,true)}};
  $("registerForm").onsubmit=async e=>{e.preventDefault();try{
    const referral=($("regReferral")?.value||"").trim();
    const rawPass=$("regPassword").value;
    const payload={display_name:$("regName").value,username:$("regUsername").value,password:rawPass};
    if(referral)payload.referral_code=referral;
    const r=await api("/register",{method:"POST",body:JSON.stringify(payload)});
    saveSession(r);
    if(typeof window.v317ShowCredentialBackup==="function"){
      window.v317ShowCredentialBackup(
        {username:r?.user?.username||payload.username,displayName:r?.user?.display_name||payload.display_name,password:rawPass},
        ()=>{if($("regPassword"))$("regPassword").value="";showApp()}
      );
    }else{
      if($("regPassword"))$("regPassword").value="";
      showApp();
    }
  }catch(err){toast(err.message,true)}};

  qsa("#nav button").forEach(b=>b.onclick=()=>{
    const view=b.dataset.view;
    if(view==="chats"){
      chatsHome(false);
      setView("chats");
    }else{
      setView(view);
    }
    if(location.hash!==`#${view}`) history.pushState({view},"",`#${view}`);
  });
  qsa("[data-more-view]").forEach(b=>b.onclick=()=>setView(b.dataset.moreView));
  qsa("[data-q-prompt]").forEach(b=>b.onclick=()=>runQStarter(b.dataset.qPrompt));
  $("moreAndroidDownloadBtn").onclick=installAndroidApp;
  $("refreshCallsBtn").onclick=loadCalls;
  $("refreshBtn").onclick=refreshCurrent;$("logoutBtn").onclick=logout;
  if($("profileMenuBtn"))$("profileMenuBtn").onclick=()=>setView("more");
  if($("globalQOrb"))$("globalQOrb").onclick=()=>setView("agent");

  $("newChatBtn").onclick=showNewChat;$("newGroupBtn").onclick=showNewGroup;$("chatFilter").oninput=renderChats;$("chatAskQBtn").onclick=askQFromChatSearch;
  qsa("[data-chat-filter]").forEach(b=>b.onclick=()=>{state.chatFilterMode=b.dataset.chatFilter;qsa("[data-chat-filter]").forEach(x=>x.classList.toggle("active",x===b));renderChats()});

  $("sendBtn").onclick=sendMessage;$("suggestBtn").onclick=suggestReply;$("assistBarBtn").onclick=suggestReply;
  $("messageInput").addEventListener("keydown",e=>{if(e.key==="Enter"&&!e.shiftKey){e.preventDefault();sendMessage()}});
  $("messageInput").addEventListener("input",()=>{clearTimeout(window.__draftTimer);const cid=state.activeChat?.id,token=state.token,draft=$("messageInput").value;window.__draftTimer=setTimeout(()=>{if(token===state.token&&state.activeChat?.id===cid)saveDraft(draft)},500)});
  $("fileInput").onchange=e=>{uploadAttachment(e.target.files[0]);e.target.value=""};
  if($("cameraInput"))$("cameraInput").onchange=e=>{if(e.target.files[0])uploadAttachment(e.target.files[0]);e.target.value=""};
  v306Listen($("messageList"),false);v306Listen($("groupMessageList"),true);
  $("voiceBtn").onclick=()=>toggleVoice("direct");$("callBtn").onclick=startVoiceCall;$("videoCallBtn").onclick=startVideoCall;$("chatSearchBtn").onclick=openChatSearch;$("chatMoreBtn").onclick=openChatMore;
  $("chatAiBtn").onclick=personalChatSettings;$("summaryBtn").onclick=chatSummary;$("businessChatBtn").onclick=businessChatSettings;

  $("groupVoiceBtn").onclick=()=>toggleVoice("group");$("groupSendBtn").onclick=sendGroupMessage;
  $("groupMessageInput").addEventListener("keydown",e=>{if(e.key==="Enter"&&!e.shiftKey){e.preventDefault();sendGroupMessage()}});
  const sendGroupFile317=async f=>{if(!f||!state.activeGroup)return;const gid=state.activeGroup.id,token=state.token,isImg=(f.type||"").toLowerCase().startsWith("image/")||/\.(jpe?g|png|webp|gif)$/i.test(f.name||"");const opt=appendOptimisticUpload("groupMessageList",f,isImg);try{const ready=isImg?await compressPhotoForChat(f):f;const fd=new FormData();fd.append("file",ready);const sent=await uploadMediaWithProgress(`/v24/groups/${gid}/attachments`,fd,pct=>opt.update(pct));opt.remove();if(sent?.id&&opt.localUrl)state.mediaBlobUrls.set(`/v24/group-media/${sent.id}/thumb`,opt.localUrl);else if(opt.localUrl)URL.revokeObjectURL(opt.localUrl);if(token===state.token&&state.activeGroup?.id===gid){if(sent?.id&&!state.groupMessages.some(x=>x.id===sent.id))state.groupMessages.push(sent);renderGroupMessages(true)}scheduleChatListRefresh()}catch(err){opt.remove();if(opt.localUrl)URL.revokeObjectURL(opt.localUrl);toast(err.message,true)}};
  $("groupFileInput").onchange=async e=>{await sendGroupFile317(e.target.files[0]);e.target.value=""};
  if($("groupCameraInput"))$("groupCameraInput").onchange=async e=>{await sendGroupFile317(e.target.files[0]);e.target.value=""};
  $("groupSuggestBtn").onclick=groupSuggestReply;$("groupSuggestTop").onclick=groupSuggestReply;$("groupCatchupBtn").onclick=groupCatchup;$("groupQBtn").onclick=groupAsk;$("groupSettingsBtn").onclick=groupSettings;

  $("muteCallBtn").onclick=toggleCallMute;$("cameraCallBtn").onclick=toggleCallCamera;$("flipCameraBtn").onclick=flipCallCamera;$("endCallBtn").onclick=()=>endVoiceCall(true);$("speakerCallBtn").onclick=()=>toast("Browser speaker routing follows your device/browser audio output.");

  $("addTextStatusBtn").onclick=addTextStatus;
  $("statusMediaInput").onchange=e=>{uploadStatusMedia(e.target.files[0]);e.target.value=""};
  $("statusRefreshBtn").onclick=loadStatuses;
  $("statusCloseBtn").onclick=closeStatusViewer;
  $("statusPrevBtn").onclick=()=>{if(state.statusIndex>0)showStatusAt(state.statusIndex-1)};
  $("statusNextBtn").onclick=()=>{if(state.statusIndex<state.statusStoryIds.length-1)showStatusAt(state.statusIndex+1)};
  $("statusViewer").addEventListener("click",e=>{if(e.target===$("statusViewer"))closeStatusViewer()});

  $("askAgentBtn").onclick=askAgent;
  $("scanSocialBtn").onclick=scanSocial;
  $("qVisionInput").onchange=e=>{uploadQVision(e.target.files[0]);e.target.value=""};
  $("qVisionCameraInput").onchange=e=>{uploadQVision(e.target.files[0]);e.target.value=""};
  qsa(".q27-vision-inline").forEach(x=>x.onchange=e=>{uploadQVision(e.target.files[0]);e.target.value=""});
  $("qVisionHistoryBtn").onclick=showVisionHistory;
  $("qVisionHistoryBtn2").onclick=showVisionHistory;
  $("qToQStartBtn").onclick=startQToQ;
  $("trustBtn").onclick=()=>{const t=$("trustText").value.trim();if(t)runTrust(t)};
  $("trustHistorySearch").oninput=()=>{clearTimeout(window.__trustSearch);window.__trustSearch=setTimeout(loadTrustHistory,250)};
  $("clearTrustHistoryBtn").onclick=async()=>{if(confirm("Clear all saved Trust checks?")){await api("/trust/history",{method:"DELETE"});await loadTrustHistory()}};

  $("resetMoneyBtn").onclick=()=>resetInsights("MONEY");$("resetActivityBtn").onclick=()=>resetInsights("ACTIVITY");$("resetAllInsightsBtn").onclick=()=>resetInsights("ALL");
  $("saveBizBtn").onclick=saveBusiness;$("addKbBtn").onclick=addKnowledge;$("bizDocInput").onchange=e=>{uploadBizDoc(e.target.files[0]);e.target.value=""};

  $("profilePhotoInput").onchange=e=>{uploadProfilePhoto(e.target.files[0]);e.target.value=""};$("removeProfilePhotoBtn").onclick=removeProfilePhoto;

  $("closeModal").onclick=closeModal;$("modal").addEventListener("click",e=>{if(e.target===$("modal"))closeModal()});
  $("installBtn").onclick=installHelp;$("installBtn2").onclick=installHelp;$("androidDownloadBtn").onclick=installAndroidApp;$("androidBtnTop").onclick=installAndroidApp;
  window.addEventListener("beforeinstallprompt",e=>{e.preventDefault();state.installPrompt=e;$("installBtn").classList.remove("hidden")});
  if("serviceWorker" in navigator)navigator.serviceWorker.register("/web/sw.js?v=6.0.0").catch(()=>{});

  window.addEventListener("popstate",async e=>{
    const s=e.state||{};
    if(s.chatId){setView("chats");await loadChats();await openChat(Number(s.chatId),false);return}
    if(s.groupId){setView("chats");await loadChats();await openGroup(Number(s.groupId),false);return}
    if(s.qThread){setView("chats");await loadChats();await openQThread();return}
    chatsHome(false);
    setView(s.view||"chats");
  });
  if(!history.state)history.replaceState({view:"chats"},"",location.hash||"#chats");

  loadAppConfig();
  if(state.token&&state.user)showApp();
});

window.openChat=openChat;
window.LEMMIQV2137={state,connectSocket};
window.openGroup=openGroup;
window.openQThread=openQThread;
window.loadQThread=loadQThread;
window.renderQThread=renderQThread;
window.renderChats=renderChats;
window.loadChats=loadChats;
window.setView=setView;
window.askAgent=askAgent;
window.checkMessage=checkMessage;
// V21318_MEDIA_INSTALLED
// V300_INSTALLED
// V301_INSTALLED
// V302_INSTALLED
// V303_INSTALLED
// V304_INSTALLED
// V305_INSTALLED
