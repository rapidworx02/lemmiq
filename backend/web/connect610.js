(()=>{'use strict';
const $=id=>document.getElementById(id);
const esc=s=>String(s??'').replace(/[&<>"']/g,c=>({'&':'&amp;','<':'&lt;','>':'&gt;','"':'&quot;',"'":'&#39;'}[c]));
const api=(path,body,method='POST')=>window.api('/v610'+path,body===undefined?{}:{method,body:JSON.stringify(body)});
const msg=(x,e=false)=>window.toast?.(String(x),e);
const objects=new Map();
const photoCache=new Map();
function photos(){
  const token=window.lemmiqState?.token||localStorage.getItem('lemmiq_token')||'';
  for(const [im,ref] of objects){if(!im.isConnected||!token||ref.token!==token){objects.delete(im)}}
  for(const [key,entry] of photoCache){if(!token||entry.token!==token){if(entry.url)URL.revokeObjectURL(entry.url);photoCache.delete(key)}}
  if(!token)return;
  document.querySelectorAll('img[data-group-photo]').forEach(async im=>{
    let path=im.dataset.groupPhoto;
    if(!path||!/^\/v24\/groups\/\d+\/photo(?:\?v=[A-Za-z0-9_-]+)?$/.test(path))return;
    const prev=objects.get(im);
    if(prev&&prev.path===path&&prev.token===token)return;
    objects.set(im,{token,path});
    im.style.opacity='0';
    im.style.transition='opacity .15s ease';
    const attach=(url)=>{
      if(!im.isConnected)return;
      im.src=url;
      im.style.opacity='1';
      if(im.closest('.v602-gi-head')||im.closest('#groupAvatar'))im.onclick=()=>{const overlay=document.createElement('div');overlay.className='v610-photo-view';const pic=document.createElement('img');pic.src=url;pic.alt='Group photo';const close=document.createElement('button');close.textContent='Close';close.onclick=()=>overlay.remove();overlay.append(pic,close);document.body.append(overlay)};
    };
    const cached=photoCache.get(path);
    if(cached&&cached.token===token&&cached.url){attach(cached.url);return;}
    try{
      const r=await fetch(path,{headers:{Authorization:'Bearer '+token},cache:'no-store'});
      if(!r.ok)throw Error('Photo unavailable');
      const b=await r.blob();
      if(!b||!b.size||!im.isConnected)return;
      const mime=(b.type||'').split(';')[0].toLowerCase();
      if(mime&&!mime.startsWith('image/')&&mime!=='application/octet-stream')return;
      const url=URL.createObjectURL(b);
      photoCache.set(path,{token,url});
      attach(url);
    }catch{
      objects.delete(im);
      im.removeAttribute('src');
      im.style.opacity='0';
    }
  })
}
window.v610GroupPhotos=photos;
window.v610GroupInfo=async g=>{
  photos();
  $('v610GroupMeeting')?.addEventListener('click',()=>window.open('/web/meet/index.html?group='+Number(g.id),'_blank','noopener'));
  $('v610MemberSearch')?.addEventListener('input',e=>document.querySelectorAll('.v602-member-card').forEach(x=>x.hidden=!x.textContent.toLowerCase().includes(e.target.value.toLowerCase())));
  const media=$('v610GroupMedia'),prefs=$('v610GroupPrefs');
  if(media){
    const token=window.lemmiqState?.token||localStorage.getItem('lemmiq_token')||'';
    const isPhoto=r=>String(r.kind||'').toUpperCase()==='PHOTO'||String(r.mime||'').toLowerCase().startsWith('image/')||/\.(jpe?g|png|webp|gif)$/i.test(String(r.name||''));
    async function load(before=0){try{const d=await api('/groups/'+g.id+'/media?before='+before);if(!media.isConnected)return;
      if(!before){media.innerHTML='<strong>Shared media &amp; documents</strong><div id="v612PhotoGrid" class="v612-media-grid"></div><div id="v612FileList"></div>';}
      const pGrid=$('v612PhotoGrid'),fList=$('v612FileList');
      const more=media.querySelector('[data-more]');more?.remove();
      for(const r of d.items){
        if(isPhoto(r)&&pGrid){
          const tile=document.createElement('button');tile.type='button';tile.className='v612-media-thumb';tile.title=r.name||'Photo';
          tile.innerHTML='<small>🖼</small>';pGrid.append(tile);
          if(token){
            fetch('/v24/group-media/'+r.id,{headers:{Authorization:'Bearer '+token}}).then(resp=>resp.ok?resp.blob():null).then(blob=>{
              if(!blob||!tile.isConnected)return;
              const url=URL.createObjectURL(blob);
              const img=document.createElement('img');img.src=url;img.alt=r.name||'Photo';
              tile.replaceChildren(img);
              tile.onclick=()=>{const ov=document.createElement('div');ov.className='v610-photo-view';const pic=document.createElement('img');pic.src=url;pic.alt=r.name||'Photo';const close=document.createElement('button');close.textContent='Close';close.onclick=()=>ov.remove();ov.append(pic,close);document.body.append(ov)};
            }).catch(()=>{tile.onclick=()=>window.downloadGroupMedia?.(r.id,r.name)});
          }
        }else if(fList){
          const b=document.createElement('button');b.type='button';b.className='v612-media-row';
          b.innerHTML=`<span>📎 ${esc(r.name||'Attachment')}</span><small>${esc(r.kind||'File')}</small>`;
          b.onclick=()=>window.downloadGroupMedia?.(r.id,r.name);
          fList.append(b);
        }
      }
      if(pGrid&&!pGrid.children.length)pGrid.hidden=true;
      if(!d.items.length&&!before)fList.innerHTML='<p class="micro" style="margin-top:6px">No shared attachments yet.</p>';
      if(d.next_before){const b=document.createElement('button');b.dataset.more='1';b.className='ghost full';b.textContent='Load more';b.onclick=()=>load(d.next_before);media.append(b)}
    }catch(e){media.textContent=e.message}}
    await load();
    try{const d=await api('/groups/'+g.id+'/links');if(media.isConnected&&d.items.length){const h=document.createElement('strong');h.style.display='block';h.style.marginTop='12px';h.textContent='Shared links';media.append(h);for(const x of d.items){const b=document.createElement('button');b.type='button';b.className='v612-media-row';b.innerHTML=`<span>🔗 ${esc(x.url)}</span><small>Copy</small>`;b.onclick=async()=>{try{await navigator.clipboard.writeText(x.url);msg('Link copied')}catch{msg('Copy link unavailable',true)}};media.append(b)}}}catch{}
  }
  if(prefs){
    try{const p=await api('/groups/'+g.id+'/prefs');if(!prefs.isConnected)return;
      prefs.innerHTML='<strong>Personal group settings</strong>'+[['muted','Mute push notifications'],['favourite','Favourite'],['media_visible','Show shared media preference']].map(([k,v])=>'<label class="v602-toggle"><span>'+v+'</span><input type="checkbox" data-pref="'+k+'" '+(p[k]?'checked':'')+'></label>').join('')+'<button class="ghost" id="v610SavePrefs">Save preferences</button><button class="ghost" id="v610MemberHistory">Member changes</button><div id="v610MemberHistoryList"></div><button class="danger" id="v610Report">Report group</button>';
      $('v610SavePrefs').onclick=async()=>{try{const d={};prefs.querySelectorAll('[data-pref]').forEach(x=>d[x.dataset.pref]=x.checked);await api('/groups/'+g.id+'/prefs',d,'PUT');msg('Preferences saved');if(window.lemmiqState?.activeGroup?.id===g.id){window.lemmiqState.activeGroup={...window.lemmiqState.activeGroup,...d};window.renderGroupMessages?.(false)}window.loadChats?.(true)}catch(e){msg(e.message,true)}};
      $('v610MemberHistory').onclick=async()=>{try{const d=await api('/groups/'+g.id+'/members');$('v610MemberHistoryList').textContent=[...d.items.map(x=>x.name+' · joined '+x.joined_at.slice(0,10)),...(d.changes||[]).map(x=>x.name+' · '+x.action+' · '+x.at.slice(0,10))].join('\n')}catch(e){msg(e.message,true)}};
      $('v610Report').onclick=async()=>{const reason=prompt('Reason for reporting this group');if(!reason||reason.trim().length<3)return;try{await api('/groups/'+g.id+'/report',{reason});msg('Report submitted')}catch(e){msg(e.message,true)}};
    }catch(e){prefs.textContent=e.message}
  }
};
window.v610LoadMeetingsTab=async()=>{
  const host=$('v611MeetingsHub');if(!host)return;
  if(!host.dataset.loaded)host.innerHTML='<div class="v610-card">Loading Q Meetings…</div>';
  try{
    const [cfg,list]=await Promise.all([api('/config'),api('/meetings')]);
    const items=list?.items||[];
    const qBal=typeof cfg.q_balance==='number'?` · Your balance: ${cfg.q_balance.toLocaleString()} Q`:'';
    host.dataset.loaded='1';
    host.innerHTML=`
      <div class="section-head">
        <div><span class="eyebrow">LEMMIQ Q MEETINGS</span><h3>Meet together</h3><p class="micro">${cfg.meetings?`Host pays from Q Economy (${cfg.activation_q} Q activation · ${cfg.minute_q} Q/participant-minute)${qBal}. Joining is free.`:'Q Meetings are currently turned off by Admin.'}</p></div>
        <a class="primary" style="text-decoration:none;display:inline-flex;align-items:center;padding:10px 14px;border-radius:12px;white-space:nowrap;flex-shrink:0" href="/web/meet/index.html">+ New Meeting</a>
      </div>
      <div class="v610-card">
        <label>Join with meeting link or code
          <div class="v610-row" style="margin-top:6px">
            <input id="v611MeetJoinIn" placeholder="Paste meeting invite link or code" style="flex:1">
            <button type="button" id="v611MeetJoinBtn" class="primary">Join</button>
          </div>
        </label>
      </div>
      <div class="v610-card">
        <div class="section-head"><strong>Your meetings (${items.length})</strong><button type="button" id="v611MeetRefresh" class="ghost">↻</button></div>
        ${items.length?items.map(x=>`<a class="v610-row" style="justify-content:space-between;padding:10px;border:1px solid var(--line);border-radius:12px;margin-top:8px;text-decoration:none;color:inherit" href="/web/meet/index.html#${esc(x.id)}">
          <span><strong>${esc(x.title)}</strong><br><small>${esc(new Date(x.scheduled_at).toLocaleString())}</small></span>
          <span class="v602-pill ${x.status==='OPEN'?'v602-pill-on':x.status==='SCHEDULED'?'v602-pill-warn':'v602-pill-off'}">${esc(x.status)}</span>
        </a>`).join(''):'<p class="micro" style="margin-top:8px">No meetings yet. Start an instant meeting or paste an invite link above.</p>'}
      </div>`;
    $('v611MeetRefresh')?.addEventListener('click',()=>window.v610LoadMeetingsTab());
    $('v611MeetJoinBtn')?.addEventListener('click',()=>{
      const raw=($('v611MeetJoinIn')?.value||'').trim();
      let code=raw;
      try{if(raw.startsWith('http')){const u=new URL(raw);code=u.hash.replace(/^#/,'')}}catch{}
      if(!/^[A-Za-z0-9_-]{20,64}$/.test(code))return msg('Enter a valid meeting link or code',true);
      location.href='/web/meet/index.html#'+encodeURIComponent(code);
    });
  }catch(e){
    host.innerHTML=`<div class="v610-card"><p>${esc(e.message||'Unable to load Q Meetings')}</p><a class="primary" style="text-decoration:none;display:inline-flex;padding:10px 14px;border-radius:12px" href="/web/meet/index.html">Open Q Meetings</a></div>`;
  }
};
let businessTab='discover', businessEpoch=0;
window.v610Business=async()=>{
  const epoch=++businessEpoch;
  const el=$('v610Business');if(!el)return;
  el.innerHTML='<div class="v610-card">Loading Business Packages…</div>';
  try{
    const data=await api('/partners');if(el.hidden||epoch!==businessEpoch)return;
    const cards=(items)=>items.map(p=>
      `<article class="v610-card"><h3>${esc(p.name)}</h3><small>${esc(p.category)} · ${esc(p.country)}</small><p>${esc(p.description)}</p>${p.report?'<h4>Business update</h4><p>'+esc(p.report)+'</p><small>Published '+esc(p.report_date?.slice(0,10))+' · Not an investment recommendation</small>':''}<div class="v610-row"><button data-follow="${p.id}" data-action="${p.following?'UNFOLLOW':'FOLLOW'}">${p.following?'Unfollow':'Follow'}</button><button data-contact="${p.owner_id}">Contact business</button></div></article>`).join('');
    const owned=new Set(data.mine.map(p=>p.id));
    const discover=cards(data.items)||'<div class="v610-card">No approved businesses yet.</div>';
    const my=cards(data.items.filter(p=>p.following||owned.has(p.id)))||'<div class="v610-card">Follow an approved company to see its updates here.</div>';
    const applications=
      data.mine.map(p=>`<div class="v610-card"><strong>${esc(p.name)}</strong><p>Application: ${esc(p.status)}</p><small>${esc(p.requirements)}</small></div>`).join('')||'<p class="micro">You have no business applications yet.</p>';
    const apply=(data.enabled?`<div class="v610-card"><h3>Become a Business Partner</h3><form id="v610Apply">${[['name','Company name'],['country','Country'],['category','Category'],['registration','Registration / licences'],['contact','Contact email or phone'],['website','Website / supporting documents link']].map(([n,l])=>`<label>${l}<input name="${n}" ${['name','country','category','contact'].includes(n)?'required':''} maxlength="180"></label>`).join('')}<label>Business model and custom development requirements<textarea name="requirements" required minlength="10" maxlength="5000" rows="5"></textarea></label><button class="primary">Submit application</button></form></div>`:'');
    el.innerHTML='<div class="v610-card"><h2>Business Packages</h2><p>Independent businesses. No Q or USDT purchases, balances or withdrawals are supported here. LEMMIQ does not guarantee third-party performance.</p></div>'+ (data.enabled?'<div class="v630-business-tabs" role="group" aria-label="Business directory">'+[['discover','Discover'],['mine','My businesses'],['applications','Applications']].map(([key,label])=>'<button type="button" data-v630-business="'+key+'" aria-pressed="'+(businessTab===key)+'" class="'+(businessTab===key?'active':'')+'">'+label+'</button>').join('')+'</div>':'<p>Marketplace is not open yet.</p>')+(businessTab==='applications'||!data.enabled?applications+apply:businessTab==='mine'?my:discover);
    el.querySelectorAll('[data-v630-business]').forEach(b=>b.onclick=()=>{businessTab=b.dataset.v630Business;window.v610Business()});
    el.querySelectorAll('[data-follow]').forEach(b=>b.onclick=async()=>{try{await api('/partners/'+b.dataset.follow+'/follow',{action:b.dataset.action});window.v610Business()}catch(e){msg(e.message,true)}});
    el.querySelectorAll('[data-contact]').forEach(b=>b.onclick=async()=>{try{if(window.lemmiqState?.user?.id===Number(b.dataset.contact))return msg('This is your own business');const r=await window.api('/chats/direct',{method:'POST',body:JSON.stringify({user_id:Number(b.dataset.contact)})});await window.loadChats?.();document.querySelector('[data-view="chats"]')?.click();window.openChat?.(r.id)}catch(e){msg(e.message,true)}});
    $('v610Apply')?.addEventListener('submit',async e=>{e.preventDefault();const b=e.target.querySelector('button');b.disabled=true;try{await api('/partners',Object.fromEntries(new FormData(e.target)));msg('Application sent');businessTab='applications';window.v610Business()}catch(err){msg(err.message,true);b.disabled=false}});
  }catch(e){if(epoch===businessEpoch&&!el.hidden)el.textContent=e.message}
};
async function admin(){
  const el=$('v610AdminContent');if(!el)return;
  try{
    const d=await api('/admin'),c=d.settings;
    el.innerHTML=`<div class="v610-card"><h3>Feature settings</h3><form id="v610Config"><label>Meetings enabled<input name="meetings" type="checkbox" ${c.meetings?'checked':''}></label><label>Business marketplace enabled<input name="marketplace" type="checkbox" ${c.marketplace?'checked':''}></label>${[['activation_q','Activation Q'],['minute_q','Q / participant minute'],['max_people','Max participants'],['max_minutes','Max minutes']].map(([k,l])=>`<label>${l}<input name="${k}" type="number" min="0" required value="${Number(c[k])}"></label>`).join('')}<small>Meeting provider: ${c.provider_ready?'configured':'not configured'}. All third-party financial operations remain disabled.</small><button class="primary">Save</button></form></div><h3>Recent meetings</h3>`+
      d.meetings.map(m=>`<div class="v610-card"><strong>${esc(m.title)} · ${esc(m.status)}</strong><p>Host #${m.host_id} | Held: ${m.budget_q} Q | Charged: ${m.spent_q} Q | Released: ${m.released_q} Q</p>${m.status==='OPEN'?'<button data-stop="'+esc(m.id)+'" class="danger">Stop</button>':''}</div>`).join('')+'<h3>Business applications</h3>'+
      d.partners.map(p=>`<form class="v610-card" data-review="${p.id}"><strong>${esc(p.name)} · ${esc(p.status)}</strong><p>${esc(p.country)} · ${esc(p.category)} · ${esc(p.registration)}</p><p>${esc(p.contact)} · ${esc(p.website)}</p><p>${esc(p.requirements)}</p><label>Listing status<select name="status">${['PENDING','APPROVED','REJECTED','SUSPENDED'].map(x=>'<option '+(x===p.status?'selected':'')+'>'+x+'</option>').join('')}</select></label><label>Public description<textarea name="description" maxlength="2000">${esc(p.description)}</textarea></label><label>Reviewed business progress<textarea name="report" maxlength="5000">${esc(p.report)}</textarea></label><label>Reason<input name="reason" required minlength="3" maxlength="500"></label><button>Save review</button></form>`).join('')+
      '<h3>Group reports</h3>'+d.group_reports.map(r=>'<p>Group #'+Number(r.group_id)+' · '+esc(r.reason)+' · '+esc(r.at)+'</p>').join('')+'<details><summary>Audit events</summary>'+d.audit.map(a=>'<p>'+esc(a.at)+' · '+esc(a.action)+' · '+esc(a.target)+' · '+esc(a.detail)+'</p>').join('')+'</details>';
    $('v610Config').onsubmit=async e=>{e.preventDefault();try{const f=e.target,d=Object.fromEntries(new FormData(f));for(const k of ['meetings','marketplace'])d[k]=f.elements[k].checked;for(const k of ['activation_q','minute_q','max_people','max_minutes'])d[k]=Number(d[k]);await api('/admin/settings',d,'PUT');msg('Settings saved');admin()}catch(e){msg(e.message,true)}};
    el.querySelectorAll('[data-stop]').forEach(b=>b.onclick=async()=>{if(!confirm('Stop this meeting?'))return;try{await api('/admin/meetings/'+b.dataset.stop+'/stop',{});admin()}catch(e){msg(e.message,true)}});
    el.querySelectorAll('[data-review]').forEach(f=>f.onsubmit=async e=>{e.preventDefault();try{await api('/admin/partners/'+f.dataset.review,Object.fromEntries(new FormData(f)),'PUT');msg('Review saved');admin()}catch(e){msg(e.message,true)}});
  }catch(e){el.textContent=e.message}
}
function startConnect610(){
  let queued=false;new MutationObserver(()=>{if(!queued){queued=true;requestAnimationFrame(()=>{queued=false;photos()})}}).observe(document.body,{childList:true,subtree:true});photos();
  $('v610Admin')?.addEventListener('toggle',e=>{if(e.target.open)admin()});
}
if(document.readyState==='loading')document.addEventListener('DOMContentLoaded',startConnect610);else startConnect610();
})();
