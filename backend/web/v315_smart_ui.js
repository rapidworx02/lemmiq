/* LEMMIQ V3.1.5 — Q Admin AI Command Centre & Interactive Smart User Q Assistant */
(()=>{
  'use strict';
  const $=id=>document.getElementById(id);
  const esc=s=>String(s??'').replace(/[&<>"']/g,c=>({'&':'&amp;','<':'&lt;','>':'&gt;','"':'&quot;',"'":'&#39;'}[c]));
  const toast=(m,e=false)=>typeof window.toast==='function'?window.toast(m,e):alert(m);

  /* =========================================================================
   * PART 1: Q ADMIN OVERVIEW — UNIFIED COMMAND CENTRE & AI COPILOT
   * ========================================================================= */
  let adminSnap=null;
  let adminFilter='ALL';
  let adminBrief=null;
  let adminAskResult=null;

  function updateAdminBadges(badges,urgentCount){
    if(!badges)return;
    document.querySelectorAll('[data-v2124-admin-nav]').forEach(btn=>{
      const sec=btn.dataset.v2124AdminNav;
      const n=Number(badges[sec]||0);
      let pill=btn.querySelector('.v315-nav-badge');
      if(n>0){
        if(!pill){pill=document.createElement('span');pill.className='v315-nav-badge';btn.appendChild(pill);}
        pill.textContent=n>99?'99+':String(n);
        pill.classList.toggle('urgent',sec==='overview'?urgentCount>0:true);
      }else if(pill){
        pill.remove();
      }
    });
    const sel=$('v2124AdminMobileMenu');
    if(sel){
      [...sel.options].forEach(opt=>{
        const base=opt.dataset.baseLabel||opt.textContent.replace(/\s*\(\d+\+?\)$/,'');
        opt.dataset.baseLabel=base;
        const n=Number(badges[opt.value]||0);
        opt.textContent=n>0?`${base} (${n>99?'99+':n})`:base;
      });
    }
  }

  function ensureAdminCommandHost(){
    let host=$('v315AdminCommand');
    if(host)return host;
    const panel=document.querySelector('[data-v2124-admin-panel="overview"]');
    if(!panel)return null;
    host=document.createElement('section');
    host.id='v315AdminCommand';
    host.dataset.v2124Group='overview';
    const desc=panel.querySelector('.v2124-admin-panel-desc');
    if(desc)desc.after(host);else panel.prepend(host);
    return host;
  }

  function renderAdminCommand(){
    const host=ensureAdminCommandHost();
    if(!host||!adminSnap)return;
    const c=adminSnap.counts||{};
    const sch=adminSnap.schedule||{};
    const items=(adminSnap.items||[]).filter(it=>{
      if(adminFilter==='ALL')return true;
      if(adminFilter==='URGENT')return it.priority==='URGENT';
      if(adminFilter==='PREDICT_POOLS')return it.category==='PREDICT'||it.category==='POOLS';
      if(adminFilter==='CREATORS_MARKET')return it.category==='CREATORS'||it.category==='MARKET';
      return it.category===adminFilter;
    });

    const filters=[
      ['ALL',`All (${c.total||0})`],
      ['URGENT',`Urgent (${c.urgent||0})`],
      ['PAYMENTS',`Payments (${c.payments||0})`],
      ['SUPPORT',`Users & Support (${c.support||0})`],
      ['PREDICT_POOLS',`Predict & Pools (${c.predict_pools||0})`],
      ['CREATORS_MARKET',`Creators & Market (${c.creators_market||0})`],
      ['RISK',`Risks (${c.risk||0})`]
    ];

    host.innerHTML=`
      <div class="v315-kpi-grid">
        <div class="v315-kpi ${c.urgent?'urgent':''}"><strong>${c.urgent||0}</strong><span>Urgent Actions</span></div>
        <div class="v315-kpi"><strong>${c.payments||0}</strong><span>Payments &amp; Withdrawals</span></div>
        <div class="v315-kpi"><strong>${c.support||0}</strong><span>Tickets &amp; Reports</span></div>
        <div class="v315-kpi"><strong>${c.predict_pools||0}</strong><span>Predict &amp; AI Pools</span></div>
      </div>

      <article class="v315-card">
        <div class="v315-head">
          <h4>✨ Q Admin AI Copilot</h4>
          <div style="display:flex;gap:6px;flex-wrap:wrap">
            <button type="button" class="primary" id="v315GenBrief">Generate AI Brief</button>
            <button type="button" class="ghost" id="v315DraftBroadcast">Draft Broadcast</button>
            <button type="button" class="ghost" id="v315CmdReload">↻ Refresh</button>
          </div>
        </div>
        <p class="micro">Sydney AI Pool phase: <b>${esc(sch.phase||'—')}</b> (${esc(sch.sydney_time||'')}) · Read-only &amp; draft-only AI (never moves funds automatically).</p>
        ${adminBrief?`<div class="v315-brief-box"><strong>${adminBrief.ai_powered?'✨ AI Brief':'📋 Live Brief'}: ${esc(adminBrief.summary)}</strong>${(adminBrief.bullets||[]).length?`<ul>${adminBrief.bullets.map(b=>`<li>${esc(b)}</li>`).join('')}</ul>`:''}</div>`:''}
        <form id="v315AskForm" class="v315-ask-bar">
          <input id="v315AskInput" placeholder="Ask Q Admin (e.g. @username status, pending USDT, pool schedule, risks…)" maxlength="500">
          <button type="submit" class="primary" id="v315AskBtn">Ask</button>
        </form>
        <div class="v315-chips">
          <button type="button" class="v315-chip" data-v315-ask="Show all pending USDT payments and withdrawals">Pending payments</button>
          <button type="button" class="v315-chip" data-v315-ask="Which AI Trading Pools need settlement this week?">Pool schedule</button>
          <button type="button" class="v315-chip" data-v315-ask="Summarise open support tickets and user reports">Open tickets</button>
          <button type="button" class="v315-chip" data-v315-ask="Show any risk or anomaly alerts">Risk scan</button>
        </div>
        ${adminAskResult?`<div class="v315-brief-box"><strong>${adminAskResult.ai_powered?'✨ Q Admin Copilot':'📋 Live DB Lookup'}</strong><div style="margin-top:4px">${esc(adminAskResult.answer)}</div>${(adminAskResult.cards||[]).length?`<div class="v315-queue" style="margin-top:8px">${adminAskResult.cards.map(k=>`<div class="v315-item"><div class="v315-item-body"><span class="v315-pill ${esc(k.badge)}">${esc(k.badge)}</span><strong>${esc(k.title)}</strong><small>${esc(k.subtitle)}</small></div><div class="v315-item-actions"><button type="button" class="ghost" data-v315-jump="${esc(k.section)}">Open</button></div></div>`).join('')}</div>`:''}</div>`:''}
      </article>

      <article class="v315-card">
        <div class="v315-head">
          <h4>🔔 Unified Notifications &amp; Requests (${items.length})</h4>
          ${c.dismissed?`<button type="button" class="ghost" id="v315RestoreDismissed">Restore dismissed (${c.dismissed})</button>`:''}
        </div>
        <div class="v315-chips">
          ${filters.map(([k,lbl])=>`<button type="button" class="v315-chip ${adminFilter===k?'active':''}" data-v315-filter="${k}">${esc(lbl)}</button>`).join('')}
        </div>
        <div class="v315-queue">
          ${items.length?items.map(it=>`<div class="v315-item">
            <div class="v315-item-body">
              <span class="v315-pill ${esc(it.priority)}">${esc(it.priority)} · ${esc(it.category)}</span>
              <strong>${esc(it.title)}</strong>
              <small>${esc(it.detail)}</small>
            </div>
            <div class="v315-item-actions">
              <button type="button" class="primary" data-v315-jump="${esc(it.section)}">${esc(it.action_label||'Open')}</button>
              ${it.can_draft?`<button type="button" class="ghost" data-v315-draft-ticket="${esc(it.meta?.ticket_id||'')}">✨ Draft reply</button>`:''}
              <button type="button" class="ghost" data-v315-dismiss="${esc(it.key)}" title="Dismiss from Overview">✓</button>
            </div>
          </div>`).join(''):'<p class="micro">🎉 All clear in this view — no pending requests or alerts.</p>'}
        </div>
      </article>`;

    $('v315CmdReload')?.addEventListener('click',()=>loadAdminCommand(true));
    $('v315GenBrief')?.addEventListener('click',async e=>{
      const b=e.currentTarget;b.disabled=true;b.textContent='Generating…';
      try{
        adminBrief=await window.api('/v315/admin/copilot/brief',{method:'POST',body:JSON.stringify({force:true})});
        renderAdminCommand();
      }catch(err){toast(err.message||'Brief failed',true)}finally{b.disabled=false;b.textContent='Generate AI Brief'}
    });
    $('v315DraftBroadcast')?.addEventListener('click',()=>{
      const note=prompt('Enter a short rough note for your official announcement:');
      if(!note||note.trim().length<4)return;
      window.api('/v315/admin/copilot/draft-reply',{method:'POST',body:JSON.stringify({kind:'broadcast',prompt:note.trim()})})
        .then(r=>{
          window.openModal?.(`<h3>✨ AI Broadcast Draft</h3><textarea id="v315DraftBox" rows="5">${esc(r.draft)}</textarea><div class="suggestion-actions"><button type="button" class="ghost" id="v315CopyDraft">Copy draft</button><button type="button" class="primary" id="v315GoComm">Open Communication</button></div>`);
          $('v315CopyDraft')?.addEventListener('click',()=>{navigator.clipboard?.writeText($('v315DraftBox').value).catch(()=>{});toast('Copied draft')});
          $('v315GoComm')?.addEventListener('click',()=>{window.closeModal?.();window.v307SelectGroup?.('communication')});
        })
        .catch(err=>toast(err.message||'Draft failed',true));
    });
    $('v315AskForm')?.addEventListener('submit',async e=>{
      e.preventDefault();
      const q=($('v315AskInput')?.value||'').trim();if(!q)return;
      await runAdminAsk(q);
    });
    host.querySelectorAll('[data-v315-ask]').forEach(btn=>btn.onclick=()=>runAdminAsk(btn.dataset.v315Ask));
    host.querySelectorAll('[data-v315-filter]').forEach(btn=>btn.onclick=()=>{adminFilter=btn.dataset.v315Filter;renderAdminCommand()});
    host.querySelectorAll('[data-v315-jump]').forEach(btn=>btn.onclick=()=>window.v307SelectGroup?.(btn.dataset.v315Jump));
    host.querySelectorAll('[data-v315-dismiss]').forEach(btn=>btn.onclick=async()=>{
      try{
        await window.api('/v315/admin/command-center/dismiss',{method:'POST',body:JSON.stringify({item_key:btn.dataset.v315Dismiss})});
        await loadAdminCommand(true);
      }catch(err){toast(err.message||'Dismiss failed',true)}
    });
    $('v315RestoreDismissed')?.addEventListener('click',async()=>{
      try{
        await window.api('/v315/admin/command-center/clear-dismissed',{method:'POST',body:'{}'});
        toast('Dismissed notices restored');
        await loadAdminCommand(true);
      }catch(err){toast(err.message||'Failed',true)}
    });
    host.querySelectorAll('[data-v315-draft-ticket]').forEach(btn=>btn.onclick=async()=>{
      const tid=btn.dataset.v315DraftTicket;if(!tid)return;
      btn.disabled=true;btn.textContent='Drafting…';
      try{
        const r=await window.api('/v315/admin/copilot/draft-reply',{method:'POST',body:JSON.stringify({kind:'ticket',ticket_id:tid})});
        window.openModal?.(`<h3>✨ Support Reply Draft</h3><p class="micro">Review and edit before sending in Users &amp; Support.</p><textarea id="v315TicketDraft" rows="5">${esc(r.draft)}</textarea><div class="suggestion-actions"><button type="button" class="ghost" id="v315CopyTDraft">Copy reply</button><button type="button" class="primary" id="v315GoUsers">Open Users &amp; Support</button></div>`);
        $('v315CopyTDraft')?.addEventListener('click',()=>{navigator.clipboard?.writeText($('v315TicketDraft').value).catch(()=>{});toast('Reply copied')});
        $('v315GoUsers')?.addEventListener('click',()=>{window.closeModal?.();window.v307SelectGroup?.('users')});
      }catch(err){toast(err.message||'Draft failed',true)}finally{btn.disabled=false;btn.textContent='✨ Draft reply'}
    });
  }

  async function runAdminAsk(question){
    const btn=$('v315AskBtn');if(btn){btn.disabled=true;btn.textContent='…';}
    try{
      adminAskResult=await window.api('/v315/admin/copilot/ask',{method:'POST',body:JSON.stringify({question})});
      renderAdminCommand();
    }catch(err){toast(err.message||'Lookup failed',true)}finally{if(btn){btn.disabled=false;btn.textContent='Ask';}}
  }

  async function loadAdminCommand(force=false){
    if(!window.lemmiqState?.token)return;
    try{
      adminSnap=await window.api('/v315/admin/command-center');
      updateAdminBadges(adminSnap.badges,adminSnap.counts?.urgent||0);
      renderAdminCommand();
    }catch{/* non-master ignored */}
  }
  window.v315LoadAdminCommand=loadAdminCommand;

  /* =========================================================================
   * PART 2: INTERACTIVE SMART USER Q ASSISTANT + Q ORB QUICK SHEET
   * ========================================================================= */
  let qPulse=null;
  let qMode='AUTO';
  let qTurns=[]; // {role:'user'|'assistant', text, actions?, followups?}
  let qBusy=false;

  function runQAction(act){
    if(!act)return;
    closeQOrbSheet();
    if(act.type==='chat'&&act.target){
      window.setView?.('chats');
      window.openChat?.(Number(act.target));
      return;
    }
    if(act.type==='trust'){
      window.setView?.('trust');
      const inp=$('trustText');
      if(inp&&act.payload)inp.value=act.payload;
      return;
    }
    if(act.type==='view'&&act.target){
      window.setView?.(act.target);
      if(act.payload==='trading'){
        setTimeout(()=>{document.querySelector('[data-v300-switch="trading"], .v300-predict-switch button:last-child')?.click()},150);
      }
      return;
    }
    if(act.type==='prompt'&&act.target){
      sendQAssist(act.target);
    }
  }

  function ensureQWorkspace(){
    let box=$('v315QWorkspace');
    if(box)return box;
    const view=$('view-agent');
    if(!view)return null;
    box=document.createElement('article');
    box.id='v315QWorkspace';
    box.className='card glass';
    view.prepend(box);
    return box;
  }

  function renderQWorkspace(){
    const box=ensureQWorkspace();
    if(!box)return;
    const p=qPulse||{unread_total:0,wallet:{economy_q:0,predict_q:0,verified:false},pools:{phase:'—',active_count:0,entry_open:false},predict:{live_count:0},suggested_prompts:[]};
    const modes=[['AUTO','All Q'],['CHATS','Chats'],['WALLET','Wallets'],['POOLS','AI Pools'],['PREDICT','Q Predict'],['TRUST','Scam Check']];
    const lastAssistant=[...qTurns].reverse().find(t=>t.role==='assistant');
    const pills=lastAssistant?.followups?.length?lastAssistant.followups:(p.suggested_prompts||[]);

    box.innerHTML=`
      <div class="v315-head">
        <div><span class="eyebrow">Q INSIGHTS</span><h3 style="margin:2px 0 0">Your Q overview</h3></div>
        <div style="display:flex;gap:6px">
          <button type="button" class="ghost" id="v315QRefresh">↻ Pulse</button>
          ${qTurns.length?'<button type="button" class="ghost" id="v315QClear">Clear</button>':''}
        </div>
      </div>

      <div class="v315-q-pulse">
        <button type="button" class="v315-q-tile" data-v315-qprompt="Catch me up on my unread chats and suggest replies">
          <strong>${p.unread_total||0} unread</strong><small>Chats needing reply</small>
        </button>
        <button type="button" class="v315-q-tile" data-v315-qprompt="Show my Q Economy and Q Predict wallet summary">
          <strong>${Number(p.wallet?.economy_q||0).toLocaleString(undefined,{maximumFractionDigits:2})} Q</strong><small>Q Economy${p.wallet?.verified?' · Verified ✓':''}</small>
        </button>
        <button type="button" class="v315-q-tile" data-v315-qprompt="Tell me my AI Trading Pool status and next Sunday window">
          <strong>${p.pools?.active_count||0} pool${p.pools?.active_count===1?'':'s'}</strong><small>${p.pools?.entry_open?'Sunday entry OPEN':esc(String(p.pools?.phase||'Weekly schedule').replaceAll('_',' ').toLowerCase().replace(/^./,c=>c.toUpperCase()))}</small>
        </button>
        <button type="button" class="v315-q-tile" data-v315-qprompt="What are the top live Q Predict markets right now?">
          <strong>${p.predict?.live_count||0} live</strong><small>Q Predict markets</small>
        </button>
      </div>

      <div class="v315-chips">
        ${modes.map(([k,lbl])=>`<button type="button" class="v315-chip ${qMode===k?'active':''}" data-v315-qmode="${k}">${lbl}</button>`).join('')}
      </div>

      <div class="v315-q-thread" id="v315QThread">
        ${qTurns.length?qTurns.map((t,idx)=>`<div class="v315-q-msg ${t.role}">
          <div>${esc(t.text)}</div>
          ${t.actions?.length?`<div class="v315-q-actions">${t.actions.map((a,ai)=>`<button type="button" class="primary" data-v315-qact="${idx}:${ai}">${esc(a.label)}</button>`).join('')}</div>`:''}
        </div>`).join(''):`<div class="v315-q-msg assistant">Hi ${esc(p.user?.display_name||'there')}! Tap any card or suggestion below, or ask me about your chats, wallets, Q Predict markets, AI Trading Pools, or scam checks.</div>`}
      </div>

      ${pills.length?`<div class="v315-chips">${pills.map(pr=>`<button type="button" class="v315-chip" data-v315-qprompt="${esc(pr)}">${esc(pr)}</button>`).join('')}</div>`:''}

      <p class="micro">Use the Ask Q box below. Choose “Ask with insights” for wallet, chat and activity context.</p>`;

    const thr=$('v315QThread');if(thr)thr.scrollTop=thr.scrollHeight;
    $('v315QRefresh')?.addEventListener('click',loadQPulse);
    $('v315QClear')?.addEventListener('click',()=>{qTurns=[];renderQWorkspace()});
    box.querySelectorAll('[data-v315-qmode]').forEach(b=>b.onclick=()=>{qMode=b.dataset.v315Qmode;renderQWorkspace()});
    box.querySelectorAll('[data-v315-qprompt]').forEach(b=>b.onclick=()=>sendQAssist(b.dataset.v315Qprompt));
    box.querySelectorAll('[data-v315-qact]').forEach(b=>b.onclick=()=>{
      const [ti,ai]=b.dataset.v315Qact.split(':').map(Number);
      runQAction(qTurns[ti]?.actions?.[ai]);
    });
    const ask=$('v630InsightsAsk');
    if(ask){ask.disabled=qBusy;ask.textContent=qBusy?'Working…':'Ask with insights';
      ask.onclick=()=>{const input=$('agentQuestion'),v=(input?.value||'').trim();if(!v){input?.focus();return}if(v.length>1500){toast('Insights supports up to 1500 characters.',true);return}sendQAssist(v);};}

  }

  async function sendQAssist(text){
    if(qBusy||!text)return;
    qBusy=true;
    const history=qTurns.slice(-6).map(t=>({role:t.role,text:t.text}));
    qTurns.push({role:'user',text});
    renderQWorkspace();
    try{
      const r=await window.api('/v315/q/assist',{
        method:'POST',
        body:JSON.stringify({message:text,history,mode:qMode})
      });
      qTurns.push({role:'assistant',text:r.answer,actions:r.actions||[],followups:r.followups||[]});
      if(qTurns.length>20)qTurns=qTurns.slice(-20);
    }catch(err){
      qTurns.push({role:'assistant',text:'Could not reach Q right now: '+(err.message||'try again')});
    }finally{
      qBusy=false;
      renderQWorkspace();
    }
  }

  async function loadQPulse(){
    if(!window.lemmiqState?.token)return;
    try{
      qPulse=await window.api('/v315/q/pulse');
      renderQWorkspace();
    }catch{}
  }
  window.v315LoadQAssist=loadQPulse;

  /* Quick Q Orb Bottom Sheet (replaces abrupt page jump on Chats) */
  function closeQOrbSheet(){$('v315QOrbSheet')?.classList.add('hidden')}
  async function openQOrbSheet(){
    let sheet=$('v315QOrbSheet');
    if(!sheet){
      sheet=document.createElement('div');
      sheet.id='v315QOrbSheet';
      sheet.className='hidden';
      sheet.addEventListener('click',e=>{if(e.target===sheet)closeQOrbSheet()});
      document.body.appendChild(sheet);
    }
    sheet.classList.remove('hidden');
    sheet.innerHTML=`<div class="v315-q-sheet-card"><div class="v315-head"><h4>✨ Q · Personal Assistant</h4><button type="button" class="ghost" id="v315CloseSheet">✕</button></div><p class="micro">Loading your live LEMMIQ pulse…</p></div>`;
    $('v315CloseSheet')?.addEventListener('click',closeQOrbSheet);
    if(!qPulse)await loadQPulse();
    const p=qPulse||{unread_total:0,wallet:{economy_q:0},pools:{phase:'—'},suggested_prompts:['Catch me up on my chats','Show my wallets & AI Pools','Top live Q Predict markets']};
    sheet.innerHTML=`<div class="v315-q-sheet-card">
      <div class="v315-head"><h4>✨ Q · Personal Assistant</h4><button type="button" class="ghost" id="v315CloseSheet">✕</button></div>
      <p class="micro">${p.unread_total||0} unread message(s) · ${Number(p.wallet?.economy_q||0).toLocaleString(undefined,{maximumFractionDigits:2})} Q · Pools: ${esc(p.pools?.phase||'—')}</p>
      <div class="v315-chips">${(p.suggested_prompts||[]).map(pr=>`<button type="button" class="v315-chip" data-v315-sprompt="${esc(pr)}">${esc(pr)}</button>`).join('')}</div>
      <form id="v315SheetForm" class="v315-q-composer">
        <input id="v315SheetInput" placeholder="Ask Q anything…" maxlength="1000">
        <button type="submit" class="primary">Ask</button>
      </form>
      <div style="margin-top:10px;display:flex;gap:8px">
        <button type="button" class="primary full" id="v315OpenFullQ">Open full Q workspace</button>
      </div>
    </div>`;
    $('v315CloseSheet')?.addEventListener('click',closeQOrbSheet);
    $('v315OpenFullQ')?.addEventListener('click',()=>{closeQOrbSheet();window.setView?.('agent');loadQPulse()});
    sheet.querySelectorAll('[data-v315-sprompt]').forEach(b=>b.onclick=()=>{
      const pr=b.dataset.v315Sprompt;closeQOrbSheet();window.setView?.('agent');sendQAssist(pr);
    });
    $('v315SheetForm')?.addEventListener('submit',e=>{
      e.preventDefault();
      const v=($('v315SheetInput')?.value||'').trim();if(!v)return;
      closeQOrbSheet();window.setView?.('agent');sendQAssist(v);
    });
  }

  function boot(){
    const orb=$('globalQOrb');
    if(orb){
      orb.addEventListener('click',e=>{
        e.preventDefault();e.stopImmediatePropagation();
        openQOrbSheet();
      },true);
    }
    const agentView=$('view-agent');
    if(agentView){
      new MutationObserver(()=>{
        if(agentView.classList.contains('active'))loadQPulse();
      }).observe(agentView,{attributes:true,attributeFilter:['class']});
      if(agentView.classList.contains('active'))loadQPulse();
    }
  }
  if(document.readyState==='loading')document.addEventListener('DOMContentLoaded',boot);else boot();
})();
