/* LEMMIQ V3.1.4 — PWA More Screen Fix, Floating Q Orb Visibility, Call UI & 7-Category Auto-Market Admin */
(()=>{
  'use strict';
  const $=id=>document.getElementById(id);
  const esc=s=>String(s??'').replace(/[&<>"']/g,c=>({'&':'&amp;','<':'&lt;','>':'&gt;','"':'&quot;',"'":'&#39;'}[c]));
  const toast=(m,e=false)=>typeof window.toast==='function'?window.toast(m,e):alert(m);

  /* 1. Keep floating Q Orb ONLY on Chats list (WhatsApp/Telegram style) */
  function syncQOrbVisibility(){
    const onChats=$('view-chats')?.classList.contains('active') && !document.querySelector('.chat-layout.open-chat');
    document.body.classList.toggle('v314-on-chats',!!onChats);
  }

  /* 2. Reorganise PWA More screen cleanly:
   *    - Me / Profile pinned FIRST at top with avatar + name + @username
   *    - Appearance / Dark mode + Notification management grouped neatly below Profile
   *    - Q Admin moved cleanly to the bottom (Master Admin only)
   */
  let moreOrganising=false;
  let moreTimer=null;
  function scheduleMoreOrganise(delay=80){
    if(moreTimer)clearTimeout(moreTimer);
    moreTimer=setTimeout(()=>{moreTimer=null;organiseMoreScreen();},delay);
  }
  function organiseMoreScreen(){
    if(moreOrganising)return;
    const view=$('view-more');
    const grid=view?.querySelector('.more-grid');
    if(!view||!grid)return;
    moreOrganising=true;
    try{
      const appearanceCard=view.querySelector('.v211-settings-card');
      const notifBtn=$('v2138NotifOpen');
      const meCard=grid.querySelector('[data-more-view="me"]');
      const adminCard=$('qAdminMoreCard');
      const downloadCard=$('moreAndroidDownloadBtn');
      const supportCard=$('v2123SupportMore');
      const creatorInbox=grid.querySelector('[data-more-view="professional-inbox"], #v2134InboxMoreBtn');

      if(meCard){
        if(!meCard.classList.contains('v314-more-profile-hero'))meCard.classList.add('v314-more-profile-hero');
        const u=window.lemmiqState?.user;
        if(u && meCard.dataset.v314Hydrated!==String(u.id||u.username||'')){
          meCard.dataset.v314Hydrated=String(u.id||u.username||'1');
          const av=u.avatar_url?`<img src="${esc(u.avatar_url)}" alt="">`:esc((u.display_name||u.username||'U').slice(0,1).toUpperCase());
          meCard.innerHTML=`<div class="v314-more-profile-avatar">${av}</div><div><strong>${esc(u.display_name||'Me / Profile')}</strong><small>@${esc(u.username||'')} · Photo, privacy &amp; sign out</small></div>`;
        }
        if(grid.firstElementChild!==meCard)grid.prepend(meCard);
      }

      let anchor=meCard||grid.firstElementChild;
      const placeAfter=(node)=>{
        if(!node||node===anchor)return;
        if(anchor&&anchor.parentNode===grid){
          if(anchor.nextElementSibling!==node)anchor.after(node);
          anchor=node;
        }else{
          if(grid.lastElementChild!==node)grid.append(node);
          anchor=node;
        }
      };
      if(notifBtn && !notifBtn.closest('.v650-more-dd'))placeAfter(notifBtn);
      if(appearanceCard && !appearanceCard.closest('.v650-more-dd'))placeAfter(appearanceCard);
      if(creatorInbox)placeAfter(creatorInbox);
      if(supportCard && supportCard.parentNode===grid && grid.lastElementChild!==supportCard)grid.append(supportCard);
      if(downloadCard && downloadCard.parentNode===grid && grid.lastElementChild!==downloadCard)grid.append(downloadCard);

      if(adminCard){
        let lbl=$('v314AdminMoreLabel');
        if(!adminCard.classList.contains('hidden')){
          if(!lbl){lbl=document.createElement('div');lbl.id='v314AdminMoreLabel';lbl.className='v314-more-section-label';lbl.textContent='ADMIN';}
          if(lbl.parentNode!==grid || lbl.nextElementSibling!==adminCard)grid.append(lbl,adminCard);
        }else if(lbl){
          lbl.remove();
        }
      }
    }finally{
      moreOrganising=false;
    }
  }

  /* 3. Update Minimise button label & allow tapping top bar to expand */
  function enhanceCallUi(){
    const overlay=$('callOverlay'),minBtn=$('v306MinCall'),card=$('callCard');
    if(!overlay||!minBtn||minBtn.dataset.v314Bound)return;
    minBtn.dataset.v314Bound='1';
    const syncLabel=()=>{
      const small=overlay.classList.contains('v306-min-call');
      minBtn.textContent=small?'Expand':'‹ Minimise';
    };
    syncLabel();
    new MutationObserver(syncLabel).observe(overlay,{attributes:true,attributeFilter:['class']});
    card?.addEventListener('click',e=>{
      if(!overlay.classList.contains('v306-min-call'))return;
      if(e.target.closest('button'))return;
      overlay.classList.remove('v306-min-call');
      syncLabel();
    });
  }

  /* 4. Q Admin -> Q Predict: 7-Category Auto-Publish & Auto-Settlement Control Card */
  let autoData=null;
  function ensureAutoCard(){
    let card=$('v314PredictAutoCard');
    if(card)return card;
    const panel=document.querySelector('[data-v2124-admin-panel="predict"]')||$('view-q-admin');
    if(!panel)return null;
    card=document.createElement('article');
    card.id='v314PredictAutoCard';
    card.className='card glass tp313-admin-box';
    card.dataset.v2124Group='predict';
    panel.appendChild(card);
    if(typeof window.v313OrganisePredictAdmin==='function')window.v313OrganisePredictAdmin();
    return card;
  }

  function renderAutoCard(){
    const card=ensureAutoCard();if(!card||!autoData)return;
    const cats=autoData.categories||[];
    const issues=autoData.open_issues||[];
    card.innerHTML=`
      <div class="tp313-row"><h3>⚡ 10-Category Auto-Publish &amp; Auto-Settlement</h3><button type="button" class="ghost" id="v314AutoReload">↻ Refresh</button></div>
      <p class="micro">Polymarket Trending · India Cricket · IPL + 7 global categories · Background 15-min loop: <b>${autoData.background_loop_enabled?'ON':'OFF (set LEMMIQ_PREDICT_AUTO_ENABLED=true in Render)'}</b> · CricketData API: <b>${autoData.cricket_api_configured?'Configured':'Not set (LEMMIQ_CRICKET_API_KEY)'}</b> · Dual-wallet atomic settlement.</p>
      <div class="tp313-entry-row" style="margin-bottom:10px">
        <button type="button" class="primary" id="v314RunPublish">Auto-Publish All Now</button>
        <button type="button" class="ghost" id="v314RunSettle">Auto-Settle Due Now</button>
      </div>
      <div>
        ${cats.map(c=>`<div class="v314-auto-cat-row" data-v314-cat="${esc(c.category)}">
          <div><strong>${esc(c.label)}</strong> <small>(${c.published_today}/${c.daily_limit} today)</small><div class="micro">${esc(c.source)}${c.last_error?` · <span class="tp313-neg">${esc(c.last_error)}</span>`:''}</div></div>
          <label class="micro"><input type="checkbox" data-f="pub" ${c.auto_publish?'checked':''}> Publish</label>
          <label class="micro"><input type="checkbox" data-f="settle" ${c.auto_settle?'checked':''}> Settle</label>
          <label class="micro">Daily <input type="number" data-f="lim" min="0" max="30" value="${Number(c.daily_limit||0)}" style="width:56px"></label>
          <button type="button" class="ghost" data-v314-save="${esc(c.category)}">Save</button>
        </div>`).join('')}
      </div>
      ${issues.length?`<details style="margin-top:10px" open><summary>Open Automation Issues (${issues.length})</summary>${issues.map(i=>`<div class="tp313-row" style="padding:6px 0;border-bottom:1px solid rgba(255,255,255,.07)"><span><b>Market #${i.market_id} (${esc(i.category)})</b>: ${esc(i.reason)}</span><button type="button" class="ghost" data-v314-close-issue="${i.id}">Mark resolved</button></div>`).join('')}</details>`:'<p class="micro" style="margin-top:8px">No open automation issues.</p>'}`;

    $('v314AutoReload')?.addEventListener('click',loadAutoAdmin);
    $('v314RunPublish')?.addEventListener('click',async e=>{
      const b=e.currentTarget;b.disabled=true;
      try{
        const r=await window.api('/v314/predict/auto/admin/run?mode=publish',{method:'POST',body:'{}'});
        toast(`Published ${r.publish?.published||0} market(s) across enabled categories`);
        await loadAutoAdmin();
      }catch(err){toast(err.message||'Auto-publish failed',true)}finally{b.disabled=false}
    });
    $('v314RunSettle')?.addEventListener('click',async e=>{
      const b=e.currentTarget;b.disabled=true;
      try{
        const r=await window.api('/v314/predict/auto/admin/run?mode=settle',{method:'POST',body:'{}'});
        toast(`Closed ${r.settle?.closed||0} · Auto-settled ${r.settle?.settled||0} · Issues ${r.settle?.issues||0}`);
        await loadAutoAdmin();
      }catch(err){toast(err.message||'Auto-settle failed',true)}finally{b.disabled=false}
    });
    card.querySelectorAll('[data-v314-save]').forEach(btn=>btn.onclick=async()=>{
      const cat=btn.dataset.v314Save;
      const row=card.querySelector(`[data-v314-cat="${cat}"]`);
      if(!row)return;
      btn.disabled=true;
      try{
        await window.api(`/v314/predict/auto/admin/categories/${cat}`,{
          method:'PUT',
          body:JSON.stringify({
            auto_publish:!!row.querySelector('[data-f="pub"]')?.checked,
            auto_settle:!!row.querySelector('[data-f="settle"]')?.checked,
            daily_limit:Number(row.querySelector('[data-f="lim"]')?.value||0)
          })
        });
        toast(`Saved ${cat} automation settings`);
        await loadAutoAdmin();
      }catch(err){toast(err.message||'Save failed',true)}finally{btn.disabled=false}
    });
    card.querySelectorAll('[data-v314-close-issue]').forEach(btn=>btn.onclick=async()=>{
      try{
        await window.api(`/v314/predict/auto/admin/issues/${Number(btn.dataset.v314CloseIssue)}/close`,{method:'POST',body:'{}'});
        toast('Issue closed');
        await loadAutoAdmin();
      }catch(err){toast(err.message||'Failed',true)}
    });
  }

  async function loadAutoAdmin(){
    if(!window.lemmiqState?.token)return;
    try{autoData=await window.api('/v314/predict/auto/admin/status');renderAutoCard()}catch{/* non-master ignored */}
  }
  window.v314LoadPredictAuto=loadAutoAdmin;

  function boot(){
    syncQOrbVisibility();
    enhanceCallUi();
    scheduleMoreOrganise(150);
    setTimeout(()=>scheduleMoreOrganise(50),1200);
    const obs=new MutationObserver(()=>{
      syncQOrbVisibility();
      if($('view-more')?.classList.contains('active'))scheduleMoreOrganise(80);
    });
    for(const el of [$('view-chats'),$('view-more'),document.querySelector('.chat-layout'),$('qAdminMoreCard')]){
      if(el)obs.observe(el,{attributes:true,attributeFilter:['class']});
    }
    window.addEventListener('hashchange',()=>{syncQOrbVisibility();scheduleMoreOrganise(100);});
    document.addEventListener('click',e=>{
      if(e.target?.closest?.('#nav, [data-view], [data-more-view], #profileMenuBtn')){
        setTimeout(()=>{syncQOrbVisibility();if($('view-more')?.classList.contains('active'))scheduleMoreOrganise(60);},90);
      }
    });
  }
  if(document.readyState==='loading')document.addEventListener('DOMContentLoaded',boot);else boot();
})();
