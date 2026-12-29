'use strict';
const $=id=>document.getElementById(id), native=new URLSearchParams(location.search).has('native');
const group=Number(new URLSearchParams(location.search).get('group'))||null;
let token=native?'':localStorage.getItem('lemmiq_token')||'',config=null,current=null,m=null,room=null,timer=null,joining=false,lastAlert=-1,wake=null;
const notice=s=>$('notice').textContent=s;
function set(id,value){$(id).hidden=!value}
async function api(path,body){
 const t=token;if(!t)throw Error('Sign in to LEMMIQ first.');
 const r=await fetch('/v610'+path,{method:body===undefined?'GET':'POST',headers:{Authorization:'Bearer '+t,...(body!==undefined?{'Content-Type':'application/json'}:{})},body:body===undefined?undefined:JSON.stringify(body),cache:'no-store'});
 const d=await r.json().catch(()=>({}));if(t!==token)throw Error('Session changed');if(!r.ok)throw Error(typeof d.detail==='string'?d.detail:'Request failed ('+r.status+')');return d;
}
function text(id,s){$(id).textContent=s}
function make(tag,txt,parent){const e=document.createElement(tag);e.textContent=txt;parent.append(e);return e}
function link(mid){return location.origin+'/web/meet/index.html#'+mid}
function parse(s){try{if(s.startsWith('http')){const u=new URL(s);if(u.pathname!='/web/meet/index.html')return '';s=u.hash.slice(1)}}catch{return ''}return /^[A-Za-z0-9_-]{20,64}$/.test(s)?s:''}
function button(parent,label,fn){const b=make('button',label,parent);b.type='button';b.onclick=fn;return b}
async function init(){
 try{config=await api('/config');text('pricing',config.meetings?'Activation '+config.activation_q+' Q · '+config.minute_q+' Q per connected participant minute · max '+config.max_people+' participants / '+config.max_minutes+' minutes.':'Q Meetings are currently disabled by admin.');
 $('createBtn').disabled=!config.meetings;const id=parse(location.hash.slice(1));if(id)await open(id);else await home();
 }catch(e){notice(e.message);set('home',true);$('createBtn').disabled=true}
}
async function home(){await disconnect();clearInterval(timer);current=null;m=null;location.hash='';set('home',true);set('detail',false);
 try{const d=await api('/meetings');$('history').replaceChildren();for(const x of d.items){const b=button($('history'),x.title+' · '+x.status,()=>open(x.id));b.className='history'}notice('');}catch(e){notice(e.message)}
}
async function open(id){if(current!==id)await disconnect();clearInterval(timer);current=id;lastAlert=-1;location.hash=id;set('home',false);set('detail',true);
 await refresh();timer=setInterval(refresh,3000);
}
async function refresh(){const id=current;if(!id)return;try{const d=await api('/meetings/'+id);if(current!==id)return;m=d;draw();if(m.status==='ENDING'||m.status==='ENDED')await disconnect();
 }catch(e){notice(e.message)}}
function draw(){
 text('title',m.title);text('status',m.status+' · '+new Date(m.scheduled_at).toLocaleString()+' · '+m.connected+' connected');text('link',link(m.id));
 const n=m.budget_percent;let billing='';if(m.is_host){billing='Budget: '+m.budget_q+' Q · used: '+m.spent_q.toFixed(3)+' Q · '+(m.status==='ENDED'?'released: '+m.released_q+' Q':'remaining: '+m.remaining_q.toFixed(3)+' Q')+' · '+m.participant_minutes+' participant minutes';
  if(m.status==='OPEN'){const a=n>=90?90:n>=80?80:n>=50?50:-1;if(a>lastAlert){lastAlert=a;notice('Meeting has consumed '+a+'% of its Q budget. Add Q if needed.')}}}
 else billing='Joining is free. Host pays the meeting charge.';
 text('billing',billing);set('start',m.is_host&&m.status==='SCHEDULED');set('topup',m.is_host&&m.status==='OPEN');set('join',m.status==='OPEN'&&!room&&m.admission!=='REMOVED');$('join').textContent=m.admission==='WAITING'?'Check waiting-room approval':'Join meeting';
 set('end',m.is_host&&['OPEN','SCHEDULED'].includes(m.status));set('leave',!!room);
 if(m.status==='ENDING')notice('Ending meeting and reconciling held Q. No new joins.');
 if(m.status==='ENDED')notice(m.end_reason||'Meeting ended');
 $('participants').replaceChildren();
 for(const p of m.members||[]){const el=document.createElement('div');el.className='member';$('participants').append(el);make('span',p.name+' · '+p.status+' · '+p.role,el);
   if(p.user_id===m.host_id||m.status!=='OPEN')continue;
   if(p.status==='WAITING')button(el,'Admit',()=>action(p,'ADMIT'));
   if(p.status==='ADMITTED'){button(el,'Mute',()=>action(p,'MUTE'));if(m.is_host)button(el,p.role==='COHOST'?'Remove co-host':'Make co-host',()=>action(p,p.role==='COHOST'?'GUEST':'COHOST'))}
   if(p.status!=='REMOVED')button(el,'Remove',()=>action(p,'REMOVE'));
 }
 estimate();
}
function estimate(){const b=Number($('start').elements.budget.value),a=config?.activation_q??10,r=config?.minute_q??1;text('estimate',Math.max(0,(b-a)/r).toFixed(1)+' participant minutes (estimated). Unused Q is released after confirmed room closure. Usage measured from trusted server snapshots.')}
async function action(p,action){try{await api('/meetings/'+m.id+'/members/'+p.user_id,{action});await refresh()}catch(e){notice(e.message)}}
function runForm(id,fn){$(id).onsubmit=async e=>{e.preventDefault();const b=e.target.querySelector('button');b.disabled=true;try{await fn(e.target)}catch(err){notice(err.message)}finally{b.disabled=false}}}
runForm('create',async f=>{const d=await api('/meetings',{title:f.elements.title.value,scheduled_at:f.elements.scheduled.value?new Date(f.elements.scheduled.value).toISOString():null,group_id:group,waiting:f.elements.waiting.checked});await open(d.id)});
runForm('joinLink',async f=>{const id=parse(f.elements.code.value.trim());if(!id)throw Error('Invalid meeting link');await open(id)});
runForm('start',async f=>{if(!confirm('Place '+f.elements.budget.value+' Q on hold from Q Economy?'))return;await api('/meetings/'+m.id+'/start',{budget_q:Number(f.elements.budget.value)});await refresh();await connect()});
let topupRequest=null;
runForm('topup',async f=>{const amount=Number(f.elements.budget.value);if(!confirm('Hold an additional '+amount+' Q?'))return;if(!topupRequest||topupRequest.amount!==amount)topupRequest={amount,id:crypto.randomUUID()};await api('/meetings/'+m.id+'/topup',{budget_q:amount,request_id:topupRequest.id});topupRequest=null;await refresh()});
$('start').elements.budget.oninput=estimate;
$('copy').onclick=async()=>{try{await navigator.clipboard.writeText(link(current));notice('Meeting link copied')}catch{notice('Copy the link displayed above')}};
$('end').onclick=async()=>{if(!confirm('End meeting for everyone?'))return;try{await api('/meetings/'+current+'/end',{});await disconnect();await refresh()}catch(e){notice(e.message)}};
$('homeBtn').onclick=home;$('join').onclick=connect;$('leave').onclick=async()=>{await disconnect();await refresh()};
function renderTracks(){
 if(!room)return;const grid=$('grid');grid.replaceChildren();const list=[room.localParticipant,...room.remoteParticipants.values()];
 for(const p of list){const tile=document.createElement('div');tile.className='tile';grid.append(tile);make('p',p.name||'Participant',tile);
  for(const pub of p.trackPublications.values()){if(!pub.track)continue;if(pub.kind==='video'||(pub.kind==='audio'&&p!==room.localParticipant)){const e=pub.track.attach();if(e.tagName==='VIDEO'){e.playsInline=true;e.autoplay=true;if(p===room.localParticipant)e.muted=true}tile.append(e)}}
 }
}
async function connect(){
 if(joining||room||!current)return;joining=true;$('join').disabled=true;
 try{const id=current,d=await api('/meetings/'+id+'/join',{});if(d.admission!=='ADMITTED'){notice(d.admission==='WAITING'?'Waiting for host approval. Check again after admission.':'Admission not granted.');await refresh();return}
 if(!window.LivekitClient)throw Error('Meeting media unavailable.');
 const {Room,RoomEvent}=window.LivekitClient;const r=new Room({adaptiveStream:true,dynacast:true});room=r;
 for(const evt of [RoomEvent.TrackSubscribed,RoomEvent.TrackUnsubscribed,RoomEvent.LocalTrackPublished,RoomEvent.LocalTrackUnpublished,RoomEvent.ParticipantConnected,RoomEvent.ParticipantDisconnected])r.on(evt,renderTracks);
 r.on(RoomEvent.Disconnected,()=>{if(room===r){room=null;set('media',false);set('leave',false);set('join',true);notice('Disconnected from meeting');releaseWake()}});
 await r.connect(d.ws_url,d.token);if(current!==id){await r.disconnect();return}
 set('media',true);set('leave',true);set('join',false);await r.startAudio().catch(()=>{});
 renderTracks();notice('Connected. Microphone and camera are off until enabled.');
 try{wake=await navigator.wakeLock?.request('screen')}catch{}
 }catch(e){await disconnect();notice(e.message)}finally{joining=false;$('join').disabled=false}
}
function releaseWake(){wake?.release().catch(()=>{});wake=null}
async function disconnect(){const r=room;room=null;if(r)try{await r.disconnect()}catch{}$('grid').replaceChildren();set('media',false);set('leave',false);releaseWake()}
$('mic').onclick=async()=>{try{if(!room)return;const on=!room.localParticipant.isMicrophoneEnabled;await room.localParticipant.setMicrophoneEnabled(on);text('mic',on?'Mic on':'Mic off')}catch(e){notice(e.message)}};
$('cam').onclick=async()=>{try{if(!room)return;const on=!room.localParticipant.isCameraEnabled;await room.localParticipant.setCameraEnabled(on);text('cam',on?'Camera on':'Camera off')}catch(e){notice(e.message)}};
$('screen').onclick=async()=>{try{if(!room)return;const on=!room.localParticipant.isScreenShareEnabled;await room.localParticipant.setScreenShareEnabled(on);text('screen',on?'Stop sharing':'Share screen')}catch(e){notice('Screen sharing is not available on this device: '+e.message)}};
$('layout').onclick=()=>{const x=$('grid').classList.toggle('speaker');text('layout',x?'Gallery view':'Speaker view')};
window.addEventListener('pagehide',()=>{disconnect()});
window.addEventListener('storage',e=>{if(!native&&e.key==='lemmiq_token'&&e.newValue!==token){token='';disconnect();clearInterval(timer);notice('Session ended. Return to LEMMIQ.')}});
if(native){$('back').textContent='‹ Close';$('back').href='https://meeting-exit.invalid/';window.addEventListener('message',e=>{if(e.source===null&&typeof e.data==='string'&&e.data.startsWith('LEMMIQ610:')&&!token){token=e.data.slice(10);init()}});}
else {if(!token){const id=parse(location.hash.slice(1));if(id)sessionStorage.setItem('meeting610.pending',id);notice('Sign in to LEMMIQ using the link above. Your meeting invite will be retained.');set('home',false)}else init();}
