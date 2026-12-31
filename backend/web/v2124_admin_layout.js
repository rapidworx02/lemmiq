/* LEMMIQ V2.12.4 — Organised Master Admin + independent secure password recovery.
 * All existing controls are MOVED (not cloned/replaced) to retain event handlers.
 * Delegated admin UI stays on the existing role-controlled implementation.
 */
(()=>{
  'use strict';
  const ROOT_ID='view-q-admin';
  const GROUPS=[
    ['overview','Overview','Dashboard and urgent actions'],
    ['users','Users & Support','Search, manage accounts and recovery'],
    ['networkers','Networker Management','Assign networkers, ranks, leaderboards and daily summary'],
    ['refer_earn','Refer & Earn Analytics','Referral performance, genuine sales, refunds and product policies'],
    ['financial_requests','Financial Requests','Master Admin approvals for Networker Q transfers and withdrawals'],
    ['creators','Q Creators','Applications, post review, Q earnings and commission'],
    ['economy','Q Economy','Packages, rewards, treasury and ledger'],
    ['payments','Payments & USDT','Incoming, withdrawals and wallets'],
    ['market','Q Market','Orders and disputes'],
    ['predict','Q Predict','Markets, drafts and settlements'],
    ['analytics','Reports & Activity','Usage, monitoring and audit history'],
    ['communication','Communication','Official announcements and broadcasts'],
    ['calling','Calling Controls','Voice and video policy'],
    ['connect','Q Meetings & Business','Meeting budgets, business partner reviews and group reports'],
    ['settings','Settings & Security','Q settings, pricing and admin permissions']
  ];
  const NAME=Object.fromEntries(GROUPS.map(x=>[x[0],x[1]]));
  const byId=id=>document.getElementById(id);
  const esc=t=>String(t??'').replace(/[&<>"']/g,ch=>({'&':'&amp;','<':'&lt;','>':'&gt;','"':'&quot;',"'":'&#39;'}[ch]));
  let current='overview', isMaster=false, resetUser=null, lastPassword='';
  let installing=false;
  function host(){return byId(ROOT_ID)}
  function selectGroup(group){
    if(!NAME[group])group='overview';
    if(group!=='users')clearPassword();
    current=group;
    document.querySelectorAll('[data-v2124-admin-panel]').forEach(e=>e.hidden=e.dataset.v2124AdminPanel!==group);
    document.querySelectorAll('[data-v2124-admin-nav]').forEach(e=>{
      const active=e.dataset.v2124AdminNav===group;
      e.classList.toggle('active',active);
      e.setAttribute('aria-current',active?'page':'false');
    });
    document.dispatchEvent(new CustomEvent('lemmiq:admin-section',{detail:group}));
    const dropdown=byId('v2124AdminMobileMenu');if(dropdown)dropdown.value=group;
    const h=byId('v2124ActiveHeading');if(h)h.textContent=NAME[group];
  }
  function makeShell(){
    let shell=byId('v2124AdminShell');if(shell)return shell;
    const view=host(),hero=view?.querySelector('.q28-hero');if(!view||!hero)return null;
    shell=document.createElement('div');shell.id='v2124AdminShell';shell.className='v2124-admin-shell';
    const categories=[
      ['Workspace',['overview','users','networkers','refer_earn','creators']],
      ['Finance & markets',['financial_requests','economy','payments','market','predict']],
      ['Operations',['analytics','communication','calling','connect','settings']]
    ];
    const menu=categories.map(([title,keys])=>`<div class="v630-admin-category"><h4>${esc(title)}</h4>${keys.map(key=>`<button class="v2124-admin-nav-btn" type="button" data-v2124-admin-nav="${key}">${esc(NAME[key])}</button>`).join('')}</div>`).join('');
    const options=categories.map(([title,keys])=>`<optgroup label="${esc(title)}">${keys.map(key=>`<option value="${key}">${esc(NAME[key])}</option>`).join('')}</optgroup>`).join('');
    shell.innerHTML=`<div class="v2124-admin-mobile"><label for="v2124AdminMobileMenu">Admin section</label><select id="v2124AdminMobileMenu">${options}</select></div>
      <div class="v2124-admin-layout"><nav class="v2124-admin-sidebar" aria-label="Q Admin sections"><label for="v630AdminSearch">Find admin section</label><input id="v630AdminSearch" type="search" placeholder="Search sections">${menu}<p id="v630NoAdminSections" class="micro" hidden>No matching section.</p></nav>
      <main class="v2124-admin-main"><div class="v2124-admin-heading"><h3 id="v2124ActiveHeading">Overview</h3>
        <p>Choose a category, then expand only the controls you need.</p></div>
        ${GROUPS.map(([key,title,desc])=>`<section class="v2124-admin-panel" data-v2124-admin-panel="${key}" aria-label="${esc(title)}" hidden>
          <p class="v2124-admin-panel-desc">${esc(desc)}</p></section>`).join('')}
      </main></div>`;
    hero.after(shell);
    shell.querySelectorAll('[data-v2124-admin-nav]').forEach(b=>b.addEventListener('click',()=>selectGroup(b.dataset.v2124AdminNav)));
    byId('v630AdminSearch')?.addEventListener('input',e=>{
      const query=e.target.value.trim().toLowerCase();let matches=0;
      shell.querySelectorAll('[data-v2124-admin-nav]').forEach(b=>{const item=GROUPS.find(x=>x[0]===b.dataset.v2124AdminNav);const show=!query||item.join(' ').toLowerCase().includes(query);b.hidden=!show;if(show)matches++});
      shell.querySelectorAll('.v630-admin-category').forEach(g=>g.hidden=!Array.from(g.querySelectorAll('button')).some(b=>!b.hidden));
      byId('v630NoAdminSections').hidden=matches>0;
    });
    byId('v2124AdminMobileMenu').addEventListener('change',e=>selectGroup(e.target.value));
    // Shortcuts are within Overview and survive future admin data refreshes.
    const shortcuts=document.createElement('div');shortcuts.className='v2124-admin-shortcuts';
    shortcuts.innerHTML='<button class="ghost" type="button" data-v2124-jump="users">User management / Reset password</button><button class="ghost" type="button" data-v2124-jump="payments">Pending USDT</button><button class="ghost" type="button" data-v2124-jump="predict">Q Predict</button><button class="ghost" type="button" data-v2124-jump="analytics">Activity & audits</button>';
    panel('overview').append(shortcuts);
    shortcuts.querySelectorAll('[data-v2124-jump]').forEach(b=>b.addEventListener('click',()=>{
      const g=b.dataset.v2124Jump;selectGroup(g);
      if(g==='users')openRecovery();
    }));
    return shell;
  }
  function panel(group){return document.querySelector(`[data-v2124-admin-panel="${group}"]`)}
  // Identify by stable element IDs, not the order of cards (which changes with feature modules).
  const CLASSIFY=[
    ['v610Admin','connect'],
    ['v315AdminCommand','overview'],['v314PredictAutoCard','predict'],['v313TradingAdminCard','predict'],['v306Admin','predict'],['v21314CricketAdmin','predict'],['v306Calling','calling'],['v301Communication','communication'],['v301SupportAdmin','users'],['v213CreatorAdminCard','creators'],['q28AdminOverview','overview'],['v29OperationsStats','overview'],
    ['q28AdminUsers','users'],
    ['q21074AdminEconomyCard','economy'],['q28PackageMasterRules','economy'],
    ['q28AdminTreasury','economy'],['q28AdminLedger','economy'],
    ['q28AdminPayments','payments'],['q21074WithdrawAdminCard','payments'],
    ['q28WalletMatrix','payments'],
    ['q28AdminMarketOrders','market'],
    ['v29PredictAdminStats','predict'],
    ['v29MonetisationStats','analytics'],['v29OperationsStats__duplicate','analytics'],
    ['v29QSimulation','analytics'],['q21072UsageCard','analytics'],
    ['q28AdminAudit','analytics'],
    ['q21074FeaturePricingCard','settings'],['q28AdminTeamCard','settings'],
    ['q28AdminPrice','settings'],['q28RefStarter','economy']
  ];
  function kind(node){
    for(const [id,g] of CLASSIFY)if(node.id===id || node.querySelector?.(`#${id}`))return g;
    return 'settings'; // no legacy card silently disappears
  }
  function titleOf(node){
    if(node.id==='q28AdminOverview')return 'Q overview';
    return node.querySelector?.('h3,h2')?.textContent?.trim() || node.querySelector?.('.eyebrow')?.textContent?.trim() || 'More controls';
  }
  function wrap(node){
    if(!node || node.id==='v2124AdminShell' || node.id==='v315AdminCommand' || node.classList.contains('q28-hero') || node.id==='rbacDelegated')return;
    const g=kind(node),dest=panel(g);if(!dest)return;
    if(['v306Calling','v301Communication','v301SupportAdmin','v610Admin'].includes(node.id)){dest.append(node);return;}
    if(node.id==='q28AdminOverview'){
      // Overview indicators are always visible.
      dest.insertBefore(node,dest.children[1]||null);
      return;
    }
    const detail=document.createElement('details');detail.className='v2124-admin-disclosure';
    detail.dataset.v2124Title=titleOf(node).toLowerCase();
    const summary=document.createElement('summary');summary.textContent=titleOf(node);
    const inside=document.createElement('div');inside.className='v2124-admin-disclosure-body';
    detail.append(summary,inside);inside.append(node);
    dest.append(detail);
    if(g==='users' && node.querySelector('#q28AdminUsers'))detail.open=true;
    if(g==='payments' && node.querySelector('#q28AdminPayments'))detail.open=true;
    addRecordFilter(detail,node);
  }
  function addRecordFilter(detail,node){
    const list=node.querySelector('#q28AdminLedger, #q28AdminAudit');if(!list)return;
    const label=document.createElement('label');label.className='v2124-local-filter';
    label.innerHTML='<span>Filter loaded records</span><input type="search" placeholder="Search user, action, amount or details" autocomplete="off"><small>Searches the records currently loaded. Full-history paging is a later backend enhancement.</small>';
    node.insertBefore(label,list);
    const input=label.querySelector('input');
    const apply=()=>{const text=input.value.toLowerCase().trim();list.querySelectorAll('.q28-row').forEach(r=>{r.hidden=!!text&&!r.textContent.toLowerCase().includes(text)})};
    input.addEventListener('input',apply);
    new MutationObserver(apply).observe(list,{childList:true});
  }
  const PREDICT_ORDER=[
    ['trading','v313TradingAdminCard','AI Trading Pools · Weekly % & Sequential Pools'],
    ['auto314','v314PredictAutoCard','7-Category Auto-Publish & Auto-Settlement'],
    ['treasury','pqAdmin','Q Predict Payments, Treasury & Cricket Disputes'],
    ['markets','v306Admin','Market Management (Publish, Edit, Resolve, Void)'],
    ['cricket','v21314CricketAdmin','Cricket Studio (Fixtures & Performance Markets)'],
    ['legacy','v29PredictAdminStats','Q Predict Automation, Stats & Refill']
  ];
  function predictSlotFor(node){
    for(const [key,id,label] of PREDICT_ORDER){
      if(node.id===id || node.querySelector?.(`#${id}`))return {key,label};
    }
    return {key:'other',label:titleOf(node)};
  }
  function organisePredictPanel(){
    const dest=panel('predict');if(!dest)return;
    // Ensure top dropdown toolbar exists once
    let bar=byId('v313PredictToolbar');
    if(!bar){
      bar=document.createElement('div');bar.id='v313PredictToolbar';bar.className='tp313-predict-toolbar';
      bar.innerHTML=`<label class="tp313-toolbar-select"><span>Q Predict section</span><select id="v313PredictSectionMenu"><option value="ALL">All sections</option></select></label>
        <div class="tp313-toolbar-btns"><button type="button" class="ghost" id="v313PredictExpandAll">Expand all</button><button type="button" class="ghost" id="v313PredictCollapseAll">Collapse all</button></div>`;
      const desc=dest.querySelector('.v2124-admin-panel-desc');
      if(desc)desc.after(bar);else dest.prepend(bar);
      byId('v313PredictSectionMenu').addEventListener('change',e=>{
        const chosen=e.target.value;
        const drops=[...dest.querySelectorAll(':scope > details.v2124-admin-disclosure')];
        if(chosen==='ALL'){drops.forEach(d=>{d.hidden=false});return;}
        let target=null;
        for(const d of drops){
          const match=d.dataset.v313PredictKey===chosen;
          d.hidden=!match;
          if(match){d.open=true;target=d;}
        }
        target?.scrollIntoView({behavior:'smooth',block:'start'});
      });
      byId('v313PredictExpandAll').addEventListener('click',()=>{
        const sel=byId('v313PredictSectionMenu');if(sel)sel.value='ALL';
        dest.querySelectorAll(':scope > details.v2124-admin-disclosure').forEach(d=>{d.hidden=false;d.open=true});
      });
      byId('v313PredictCollapseAll').addEventListener('click',()=>{
        const sel=byId('v313PredictSectionMenu');if(sel)sel.value='ALL';
        dest.querySelectorAll(':scope > details.v2124-admin-disclosure').forEach(d=>{d.hidden=false;d.open=false});
      });
    }
    // Wrap any unwrapped direct child cards inside predict panel into collapsible disclosures
    for(const child of [...dest.children]){
      if(child.id==='v313PredictToolbar' || child.classList.contains('v2124-admin-panel-desc'))continue;
      if(child.tagName==='DETAILS' && child.classList.contains('v2124-admin-disclosure')){
        const slot=predictSlotFor(child);
        child.dataset.v313PredictKey=slot.key;
        const sum=child.querySelector(':scope > summary');if(sum)sum.textContent=slot.label;
        continue;
      }
      const slot=predictSlotFor(child);
      const detail=document.createElement('details');detail.className='v2124-admin-disclosure';
      detail.dataset.v313PredictKey=slot.key;
      const summary=document.createElement('summary');summary.textContent=slot.label;
      const inside=document.createElement('div');inside.className='v2124-admin-disclosure-body';
      detail.append(summary,inside);inside.append(child);
      dest.append(detail);
    }
    // Sort disclosures in predictable priority order & refresh dropdown menu options
    const orderIdx=k=>{const i=PREDICT_ORDER.findIndex(x=>x[0]===k);return i===-1?99:i};
    const drops=[...dest.querySelectorAll(':scope > details.v2124-admin-disclosure')];
    drops.sort((a,b)=>orderIdx(a.dataset.v313PredictKey)-orderIdx(b.dataset.v313PredictKey));
    const sel=byId('v313PredictSectionMenu'),prev=sel?.value||'ALL';
    if(sel){
      sel.innerHTML='<option value="ALL">All sections (dropdown list)</option>';
      for(const d of drops){
        dest.append(d);
        const opt=document.createElement('option');
        opt.value=d.dataset.v313PredictKey||'other';
        opt.textContent=d.querySelector(':scope > summary')?.textContent||'Section';
        sel.append(opt);
      }
      if([...sel.options].some(o=>o.value===prev))sel.value=prev;
    }
  }
  window.v313OrganisePredictAdmin=organisePredictPanel;

  async function loadVerifiedUsersCard(){
    const list=byId('v313VerifiedList');if(!list||!isMaster)return;
    const reqBox=byId('v317PendingVerifyRequests');
    list.textContent='Loading verified users…';
    if(reqBox)reqBox.textContent='Loading pending requests…';
    try{
      const [data,reqData]=await Promise.all([
        api('/v21310/predict/admin/verified-users'),
        api('/v21310/predict/admin/verification-requests?status=PENDING').catch(()=>({pending_count:0,items:[]}))
      ]);
      if(reqBox){
        const reqs=reqData?.items||[];
        if(!reqs.length){
          reqBox.innerHTML='<p class="micro">No pending zero-PII verification requests.</p>';
        }else{
          reqBox.innerHTML=reqs.map(r=>`<div class="v317-admin-req-row"><div><strong>User #${Number(r.user_id)} · ${esc(r.display_name||'')} · @${esc(r.username||'')}</strong><div class="micro">🔒 Zero-PII 4/4 declarations accepted${r.invite_ref?` · Ref: <strong>${esc(r.invite_ref)}</strong>`:''}${r.updated_at?` · ${esc(new Date(r.updated_at).toLocaleString())}`:''}</div></div><div class="v317-admin-req-actions"><button type="button" class="primary" data-v317-approve="${Number(r.user_id)}">✓ Approve</button><button type="button" class="ghost" data-v317-reject="${Number(r.user_id)}">✕ Decline</button></div></div>`).join('');
          reqBox.querySelectorAll('[data-v317-approve]').forEach(b=>b.onclick=async()=>{
            const uid=Number(b.dataset.v317Approve);
            b.disabled=true;
            try{
              await api(`/v21310/predict/admin/verification-requests/${uid}/review`,{method:'POST',body:JSON.stringify({decision:'APPROVE',note:'Approved via Q Admin'})});
              if(typeof toast==='function')toast(`User #${uid} approved for Q Predict & AI Trading Pools`);
              await loadVerifiedUsersCard();
              window.v307LoadCore?.('users');
            }catch(e){if(typeof toast==='function')toast(e.message||'Approve failed',true)}finally{b.disabled=false}
          });
          reqBox.querySelectorAll('[data-v317-reject]').forEach(b=>b.onclick=async()=>{
            const uid=Number(b.dataset.v317Reject);
            const reason=window.prompt('Optional short reason for declining (do not include personal info):','') ?? '';
            b.disabled=true;
            try{
              await api(`/v21310/predict/admin/verification-requests/${uid}/review`,{method:'POST',body:JSON.stringify({decision:'REJECT',note:reason.trim()})});
              if(typeof toast==='function')toast(`Request for User #${uid} declined`);
              await loadVerifiedUsersCard();
            }catch(e){if(typeof toast==='function')toast(e.message||'Decline failed',true)}finally{b.disabled=false}
          });
        }
      }
      const users=data?.users||[];
      if(!users.length){list.innerHTML='<p class="micro">No verified users yet. Use the form above or click Manage on any user below.</p>';return;}
      list.innerHTML=users.map(u=>`<div class="tp313-verified-row"><div><strong>User #${Number(u.user_id)} · ${esc(u.display_name)} · @${esc(u.username)}</strong><div class="micro"><span class="tp313-badge-verified">✓ Verified</span> · Source: ${esc(u.source)}${u.note?` · ${esc(u.note)}`:''}</div></div>${u.env_pinned?'<span class="micro">Pinned in Render env</span>':`<button type="button" class="ghost" data-v313-unverify="${Number(u.user_id)}">Revoke</button>`}</div>`).join('');
      list.querySelectorAll('[data-v313-unverify]').forEach(b=>b.onclick=async()=>{
        const uid=Number(b.dataset.v313Unverify);
        if(!window.confirm(`Revoke verified user access for User #${uid}?`))return;
        b.disabled=true;
        try{
          await api(`/v21310/predict/admin/users/${uid}/verify`,{method:'POST',body:JSON.stringify({verified:false,note:'Revoked from Q Admin'})});
          if(typeof toast==='function')toast(`User #${uid} verification revoked`);
          await loadVerifiedUsersCard();
          window.v307LoadCore?.('users');
        }catch(e){if(typeof toast==='function')toast(e.message||'Revoke failed',true)}finally{b.disabled=false}
      });
    }catch(e){list.innerHTML=`<p class="micro">Unable to load verified users: ${esc(e.message||'Error')}</p>`}
  }
  window.v313LoadVerifiedUsers=loadVerifiedUsersCard;

  function buildVerifiedUsersCard(){
    if(byId('v313VerifiedUsersCard'))return;
    const dest=panel('users');if(!dest)return;
    const detail=document.createElement('details');
    detail.id='v313VerifiedUsersCard';
    detail.className='v2124-admin-disclosure';
    detail.open=true;
    detail.innerHTML=`<summary>✓ Verified User Access (Q Predict &amp; AI Trading Pools)</summary>
      <div class="v2124-admin-disclosure-body">
        <article class="card glass">
          <p class="micro">Make any user a Verified User to unlock real Q Predict wallet, AI Trading Pools, and verified announcements — no Render restart needed.</p>
          <form id="v313QuickVerifyForm" class="tp313-entry-row" autocomplete="off">
            <input id="v313VerifyQuery" placeholder="@username or numeric User ID" required>
            <input id="v313VerifyNote" placeholder="Optional verification note" maxlength="200">
            <button type="submit" class="primary">Make Verified User</button>
            <button type="button" class="ghost" id="v313VerifiedReload">↻ Refresh</button>
          </form>
          <p id="v313VerifyStatus" class="micro" role="status"></p>
          <h4 style="margin:12px 0 6px;font-size:13px">⏳ Pending Zero-PII Verification Requests</h4>
          <div id="v317PendingVerifyRequests" style="margin-bottom:12px"></div>
          <h4 style="margin:10px 0 6px;font-size:13px">✓ Currently Verified Users</h4>
          <div id="v313VerifiedList" style="margin-top:6px"></div>
        </article>
      </div>`;
    const rec=byId('v2124RecoveryCard');
    if(rec)rec.after(detail);else dest.insertBefore(detail,dest.children[1]||null);
    byId('v313VerifiedReload')?.addEventListener('click',loadVerifiedUsersCard);
    byId('v313QuickVerifyForm')?.addEventListener('submit',async e=>{
      e.preventDefault();
      const q=byId('v313VerifyQuery')?.value.trim()||'';
      const note=byId('v313VerifyNote')?.value.trim()||'Verified via Q Admin';
      const statusEl=byId('v313VerifyStatus');
      if(!q)return;
      if(statusEl)statusEl.textContent='Looking up user…';
      try{
        let uid=null;
        if(/^\d+$/.test(q)){uid=Number(q);}
        else{
          const uname=q.replace(/^@/,'').toLowerCase();
          const list=await api(`/v28/admin/users?q=${encodeURIComponent(uname)}`);
          const match=(list||[]).find(x=>String(x.user?.username||'').toLowerCase()===uname);
          if(!match)throw new Error('No exact username match found. Try numeric User ID.');
          uid=match.user.id;
        }
        const res=await api(`/v21310/predict/admin/users/${uid}/verify`,{method:'POST',body:JSON.stringify({verified:true,note})});
        if(statusEl)statusEl.textContent=`Verified User #${res.user_id} (@${res.username}).`;
        byId('v313VerifyQuery').value='';byId('v313VerifyNote').value='';
        if(typeof toast==='function')toast(`User #${res.user_id} is now a Verified User`);
        await loadVerifiedUsersCard();
        window.v307LoadCore?.('users');
      }catch(err){
        if(statusEl)statusEl.textContent=err.message||'Verification failed';
        if(typeof toast==='function')toast(err.message||'Verification failed',true);
      }
    });
  }

  function organiseCards(){
    const view=host();if(!view)return;
    // Hide redundant legacy jump <select> injected directly under #view-q-admin by v300.js
    for(const s of view.querySelectorAll(':scope > select')){s.hidden=true;}
    // Some existing cards are grouped two per row. Separate the cards without recreating them.
    for(const item of [...view.children]){
      if(['v307Gate','v2124AdminShell','rbacDelegated'].includes(item.id)||item.classList.contains('q28-hero')||item.tagName==='SELECT')continue;
      if(item.classList.contains('grid')){
        for(const child of [...item.children])wrap(child);
        if(!item.children.length)item.remove();
      }else wrap(item);
    }
    organisePredictPanel();
  }
  function clearPassword(){lastPassword='';const out=byId('v2124ResetResult');if(out)out.replaceChildren()}
  function showError(value){const box=byId('v2124RecoveryStatus');if(box){box.textContent=value;box.classList.add('error')}}
  function showStatus(value){const box=byId('v2124RecoveryStatus');if(box){box.textContent=value;box.classList.remove('error')}}
  function buildRecovery(){
    if(byId('v2124RecoveryCard'))return;
    const card=document.createElement('article');card.className='card glass v2124-recovery-card';card.id='v2124RecoveryCard';
    card.innerHTML=`<div class="section-head"><div><span class="eyebrow">MASTER ADMIN ONLY</span><h3>Account Recovery</h3>
      <p class="micro">Reset a verified user's password without collecting email addresses. Old passwords cannot be retrieved.</p></div></div>
      <div class="v2124-recovery-find"><label>Exact @username or numeric user ID<input id="v2124RecoveryQuery" type="text" autocomplete="off" placeholder="@username or 28"></label><button id="v2124FindUser" class="ghost" type="button">Find user</button></div>
      <p id="v2124RecoveryStatus" class="micro" role="status" aria-live="polite">Look up a user before resetting.</p>
      <form id="v2124RecoveryForm" class="v2124-recovery-form" hidden autocomplete="off">
        <div id="v2124RecoveryIdentity" class="v2124-recovery-identity"></div>
        <label>Verification reason (required)<textarea id="v2124ResetReason" minlength="8" maxlength="300" required rows="2" placeholder="Describe how you verified the account owner. Do not write passwords here."></textarea></label>
        <label>Confirm target @username<input id="v2124ConfirmTarget" required autocomplete="off" placeholder="Enter exact @username"></label>
        <label>Your Master Admin password<input id="v2124MasterPassword" type="password" minlength="6" required autocomplete="new-password" placeholder="Your password (not the user's)"></label>
        <button id="v2124ResetSubmit" type="submit" class="primary">Reset password and revoke sessions</button>
      </form><div id="v2124ResetResult" role="status" aria-live="polite"></div>`;
    // Recovery is first in Users & Support, the existing user directory stays below.
    const dest=panel('users');dest.insertBefore(card,dest.children[1]||null);
    byId('v2124FindUser').addEventListener('click',findUser);
    byId('v2124RecoveryQuery').addEventListener('keydown',e=>{if(e.key==='Enter'){e.preventDefault();findUser()}});
    byId('v2124RecoveryForm').addEventListener('submit',submitReset);
  }
  async function findUser(){
    const q=byId('v2124RecoveryQuery')?.value.trim()||'';
    resetUser=null;clearPassword();
    const form=byId('v2124RecoveryForm');if(form)form.hidden=true;
    if(!q){showError('Enter the exact username or user ID.');return}
    const btn=byId('v2124FindUser');btn.disabled=true;showStatus('Looking up account…');
    try{
      let d;
      if(/^\d+$/.test(q)){
        d=await api(`/v28/admin/users/${Number(q)}`);
      }else{
        const username=q.replace(/^@/,'').toLowerCase();
        const users=await api(`/v28/admin/users?q=${encodeURIComponent(username)}`);
        const match=(users||[]).find(x=>String(x.user?.username||'').toLowerCase()===username);
        if(!match)throw new Error('No exact matching username. Check spelling or search by user ID.');
        d=await api(`/v28/admin/users/${match.user.id}`);
      }
      if(!d?.user?.id)throw new Error('Unable to load the selected user.');
      resetUser=d.user;
      byId('v2124RecoveryIdentity').textContent=`Selected: User #${d.user.id} · ${d.user.display_name} · @${d.user.username}`;
      byId('v2124ConfirmTarget').value='';byId('v2124MasterPassword').value='';byId('v2124ResetReason').value='';
      form.hidden=false;showStatus('Confirm identity independently before issuing a replacement password.');
    }catch(e){showError(e.message||'Unable to find user.');}
    finally{btn.disabled=false}
  }
  async function submitReset(event){
    event.preventDefault();clearPassword();
    if(!isMaster){showError('Master Admin access is required.');return}
    if(!resetUser){showError('Find a user first.');return}
    const reason=byId('v2124ResetReason').value.trim();
    const confirmName=byId('v2124ConfirmTarget').value.trim().replace(/^@/,'').toLowerCase();
    const masterPass=byId('v2124MasterPassword').value;
    if(reason.length<8){showError('Verification reason must contain at least 8 characters.');return}
    if(confirmName!==resetUser.username.toLowerCase()){
      showError('Confirmation username does not match selected user.');return;
    }
    if(masterPass.length<6){showError('Enter your Master Admin password.');return}
    if(!window.confirm(`Reset User #${resetUser.id} @${resetUser.username}? All existing sessions will be revoked.`))return;
    const btn=byId('v2124ResetSubmit');btn.disabled=true;btn.textContent='Resetting…';
    byId('v2124MasterPassword').value='';
    try{
      const result=await api(`/v2123/admin/users/${resetUser.id}/reset-password`,{
        method:'POST',body:JSON.stringify({admin_password:masterPass,reason,confirm_username:resetUser.username})
      });
      if(!result?.temporary_password)throw new Error('Server did not return the one-time replacement password.');
      lastPassword=result.temporary_password;
      const out=byId('v2124ResetResult');
      const p=document.createElement('p');p.textContent='Password reset successful. Share the temporary password only with the verified account owner.';
      const code=document.createElement('code');code.className='v2124-once-password';code.textContent=lastPassword;
      const copy=document.createElement('button');copy.type='button';copy.className='ghost';copy.textContent='Copy temporary password';
      copy.onclick=async()=>{
        try{await navigator.clipboard.writeText(lastPassword);showStatus('Temporary password copied. Clear your clipboard after sharing.');}
        catch{showError('Clipboard unavailable. Select and copy the password manually.')}
      };
      out.append(p,code,copy);showStatus('Password reset recorded. Previous account sessions were revoked.');
      byId('v2124RecoveryForm').hidden=true;
    }catch(e){
      const msg=String(e.message||'Unable to reset password');
      showError(/Not Found|HTTP 404/i.test(msg)?'Password reset endpoint missing. Deploy backend V2.12.3 or later to Render.':msg);
    }finally{btn.disabled=false;btn.textContent='Reset password and revoke sessions'}
  }
  function openRecovery(query){
    if(!isMaster){if(typeof toast==='function')toast('Master Admin access required',true);return}
    selectGroup('users');
    const input=byId('v2124RecoveryQuery');
    if(query&&input){input.value=String(query).replace(/^@/,'');findUser()}
    else if(input)input.focus();
  }
  window.lemmiqAdminOpenRecovery=openRecovery;
  window.v307MountLayout=function(access){
    isMaster=access?.role==='MASTER_ADMIN';if(!isMaster)throw new Error('Master Admin required');
    const shell=makeShell();if(!shell)throw new Error('Admin layout unavailable');
    shell.hidden=false;shell.style.display='';host()?.querySelector('#rbacDelegated')?.remove();for(const n of host().querySelectorAll('[data-rbac-hidden="1"]')){n.style.display='';delete n.dataset.rbacHidden}organiseCards();buildRecovery();buildVerifiedUsersCard();
    for(const id of ['q28AdminUsers','q28WalletMatrix','q28AdminPayments','q28PackageMasterRules','q28AdminTreasury','q28AdminLedger','q28RefStarter','q28AdminAudit','q28AdminMarketOrders','q28AdminPrice']){const card=byId(id)?.closest('article');if(card)card.inert=true;}
    selectGroup(current);
    const hero=host()?.querySelector('.q28-hero');if(hero){hero.querySelector('h2').textContent='Q Admin';hero.querySelector('.eyebrow').textContent='LEMMIQ · MANAGEMENT CONSOLE';}
    byId('q28AdminRole').textContent='MASTER ADMIN';
  };
  window.v307Organise=organiseCards;
  window.v307CurrentGroup=()=>current;
  window.v307SelectGroup=selectGroup;
})();
