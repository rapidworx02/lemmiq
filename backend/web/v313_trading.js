/* LEMMIQ V3.1.3 — AI Trading Pools (Sydney weekly schedule, user history & admin panel) */
(()=>{
  'use strict';
  const $=id=>document.getElementById(id);
  const esc=s=>String(s??'').replace(/[&<>"']/g,c=>({'&':'&amp;','<':'&lt;','>':'&gt;','"':'&quot;',"'":'&#39;'}[c]));
  const fmt=(n,max=4)=>{const hi=Math.max(0,Math.min(20,Number(max)));return Number(n||0).toLocaleString(undefined,{minimumFractionDigits:Math.min(2,hi),maximumFractionDigits:hi})};
  const tapi=(path,opts)=>window.api('/v313/trading'+path,opts);
  const toast=(m,e=false)=>typeof window.toast==='function'?window.toast(m,e):alert(m);
  const reqKey=()=>'tp313_'+Date.now().toString(36)+'_'+Math.random().toString(36).slice(2,12);

  const st={tab:'pools',tier:'ALL',home:null,history:null,admin:null,preview:null,timer:null};

  function countdownLabel(sec){
    const s=Math.max(0,Math.floor(sec||0));
    const d=Math.floor(s/86400),h=Math.floor((s%86400)/3600),m=Math.floor((s%3600)/60),r=s%60;
    if(d>0)return `${d}d ${h}h ${m}m`;
    if(h>0)return `${h}h ${m}m ${r}s`;
    return `${m}m ${r}s`;
  }

  function startTicker(endsIso){
    if(st.timer){clearInterval(st.timer);st.timer=null}
    const endMs=Date.parse(endsIso||'');
    if(!Number.isFinite(endMs))return;
    const tick=()=>{
      const el=$('tp313Countdown');
      if(!el){clearInterval(st.timer);st.timer=null;return}
      const rem=Math.max(0,Math.floor((endMs-Date.now())/1000));
      el.textContent=rem>0?countdownLabel(rem):'Window transitioning — tap Refresh';
    };
    tick();
    st.timer=setInterval(tick,1000);
  }

  function phaseMeta(sched){
    if(!sched)return {cls:'',pill:'Schedule unavailable',desc:''};
    if(sched.phase==='ENTRY_OPEN')return {cls:'open',pill:'Sunday · Direct Entry Open (Sydney)',desc:`Direct entries open for Mon–Fri week ${sched.upcoming_week_key}. Queued entries are now ACTIVE.`};
    if(sched.phase==='SETTLEMENT_WINDOW')return {cls:'settle',pill:'Saturday · Profit Distribution (Sydney)',desc:`Distributing week ${sched.settlement_week_key}. You can join the Sunday queue now for week ${sched.upcoming_week_key}.`};
    return {cls:'open',pill:'Mon–Fri · Trading Live · Queue Open for Sunday',desc:`Week ${sched.active_week_key} is actively trading. Join any pool queue today — your entry activates automatically Sunday for week ${sched.upcoming_week_key}.`};
  }

  function renderPoolsTab(h){
    const sched=h.schedule||{};
    const canEnter=!!h.can_enter_now;
    const isQueue=h.entry_mode==='QUEUE_FOR_SUNDAY'||!sched.effective_entry_open;
    const rate=h.reference_usdt_per_q;
    return (h.pools||[]).map(p=>{
      const full=p.remaining_usdt<=0||p.status!=='OPEN';
      const lockReason=!h.enabled?'Pools are currently in preview mode (disabled by admin)'
        :!h.verified_access?'Approved verified account required to allocate'
        :p.status!=='OPEN'?`Pool status: ${p.status}`
        :p.remaining_usdt<=0?'Pool capacity filled — wait for next sequential pool':'';
      const queuedInfo=Number(p.queued_q||0)>0?` · ${fmt(p.queued_q,2)} Q queued (${Number(p.queued_participants||0)})`:'';
      const ctaLabel=isQueue?`Join Queue · Activates Sun (${esc(sched.upcoming_week_key||'next wk')})`:`Enter Pool · Starts Mon (${esc(sched.upcoming_week_key||'next wk')})`;
      return `<article class="v300-pool">
        <div class="tp313-row"><h3>${esc(p.name)}</h3><span class="tp313-pill">${esc(p.status)} · ${fmt(p.fill_percent,1)}% filled</span></div>
        <div class="tp313-bar"><span style="width:${Math.min(100,Number(p.fill_percent||0))}%"></span></div>
        <dl>
          <div><dt>Minimum allocation</dt><dd>${fmt(p.min_usdt,2)} USDT</dd><small>${p.min_q_approx!=null?`≈ ${fmt(p.min_q_approx,2)} Q`:'—'}</small></div>
          <div><dt>Pool capacity</dt><dd>${fmt(p.filled_usdt,2)} / ${fmt(p.capacity_usdt,2)} USDT</dd><small>${p.remaining_q_approx!=null?`Remaining ≈ ${fmt(p.remaining_q_approx,2)} Q`:'—'}</small></div>
          <div><dt>Member / Admin share</dt><dd>${fmt(p.member_share_percent,0)}% / ${fmt(p.fee_percent,0)}%</dd><small>HWM protected fee</small></div>
          <div><dt>Active capital</dt><dd>${fmt(p.active_q,2)} Q</dd><small>${Number(p.participants||0)} active${queuedInfo} · ${p.total_months} monthly unlocks</small></div>
        </dl>
        ${canEnter&&!full?`<form class="tp313-entry-row" data-tp313-enter="${p.id}">
          <input type="number" step="0.01" min="0.01" placeholder="Amount in Q${p.min_q_approx!=null?` (min ~${Math.ceil(p.min_q_approx)} Q)`:''}" required>
          <button class="primary" type="submit">${ctaLabel}</button>
        </form>${isQueue?'<div class="micro" style="margin-top:4px">Reserves your Q now &amp; activates automatically Sunday · Cancel free anytime before Sun 11:59 PM Sydney.</div>':''}`:`<div class="v300-soon">${esc(lockReason)}</div>`}
      </article>`;
    }).join('')+(rate?`<p class="v300-preview-note">Reference rate: ${fmt(rate,6)} USDT/Q · ${esc(h.disclosure||'')}</p>`:'');
  }

  function renderHistoryTab(){
    const hist=st.history;
    const filters=['ALL','SHIELD','PULSE','SURGE'].map(k=>`<button type="button" class="ghost ${st.tier===k?'on':''}" data-tp313-tier="${k}">${k==='ALL'?'All Tiers':k}</button>`).join('');
    if(!hist)return `<div class="tp313-tabs">${filters}</div><p>Loading pool history…</p>`;
    const s=hist.summary||{};
    const cards=(hist.items||[]).map(item=>{
      const cls=item.gross_percent>0?'tp313-pos':item.gross_percent<0?'tp313-neg':'tp313-zero';
      return `<article class="tp313-hist-card">
        <div class="tp313-row"><strong>${esc(item.pool_name)} · ${esc(item.week_key)}</strong><span class="${cls}">${item.gross_percent>=0?'+':''}${fmt(item.gross_percent,2)}% gross</span></div>
        <small>Mon ${esc(item.week_start_date)} – Fri ${esc(item.week_end_date)} · Settled ${esc(new Date(item.settled_at).toLocaleString())}</small>
        <div class="tp313-row" style="margin-top:6px">
          <span>Net member: <b>${item.net_member_percent>=0?'+':''}${fmt(item.net_member_percent,2)}%</b> (fee ${fmt(item.fee_percent,0)}%)</span>
          <span>Active: <b>${fmt(item.active_capital_q,2)} Q</b> · ${Number(item.participants||0)} users</span>
        </div>
        <small>Distributed: ${fmt(item.member_profit_q,4)} Q profit · ${fmt(item.principal_unlocked_q,4)} Q unlocked</small>
        ${item.statement_note?`<p style="margin:6px 0 0;font-size:12px;opacity:.85">${esc(item.statement_note)}</p>`:''}
      </article>`;
    }).join('')||'<p class="v300-preview-note">No settled weekly pool history yet. Completed Saturday distributions appear here automatically.</p>';
    return `<div class="tp313-tabs">${filters}</div>
      <div class="tp313-wallet-grid" style="margin-bottom:10px">
        <div class="tp313-stat"><small>Settled weeks</small><strong>${Number(s.weeks_settled||0)}</strong></div>
        <div class="tp313-stat"><small>Avg / Best / Worst</small><strong>${fmt(s.avg_gross_percent,2)}%</strong><small>${fmt(s.best_week_percent,2)}% / ${fmt(s.worst_week_percent,2)}%</small></div>
      </div>${cards}`;
  }

  function renderMineTab(h){
    const allocs=(h.my_allocations||[]).map(a=>{
      const pct=Math.min(100,Math.round((Number(a.months_unlocked||0)/Number(a.total_months||12))*100));
      const statusLbl=a.status==='QUEUED'?`QUEUED · activates Sunday (${a.entry_week_key})`:`${a.status} · starts ${a.entry_week_key}`;
      return `<article class="tp313-alloc-card">
        <div class="tp313-row"><strong>${esc(a.pool_name)}</strong><span class="tp313-pill">${esc(statusLbl)}</span></div>
        <div class="tp313-row" style="margin-top:6px"><span>${a.status==='QUEUED'?'Reserved':'Active'}: <b>${fmt(a.active_q,4)} Q</b></span><span>Initial: ${fmt(a.initial_q,4)} Q</span></div>
        <small>Profit earned: ${fmt(a.total_profit_q,4)} Q · Unlocked: ${fmt(a.total_unlocked_q,4)} Q · Unlocks: ${a.months_unlocked}/${a.total_months} months (${a.weeks_completed} wks)</small>
        <div class="tp313-bar"><span style="width:${pct}%"></span></div>
        ${a.can_cancel_sunday?`<button type="button" class="ghost" data-tp313-cancel="${a.id}">${a.status==='QUEUED'?'Cancel Queued Entry (100% Refund)':'Cancel Sunday Entry (100% Refund)'}</button>`:''}
      </article>`;
    }).join('')||'<p class="v300-preview-note">You have no pool allocations yet.</p>';

    const payouts=(h.my_payouts||[]).map(p=>`<article class="tp313-hist-card">
      <div class="tp313-row"><strong>${esc(p.pool_name)} · ${esc(p.week_key)}</strong><span class="${p.net_profit_q>0?'tp313-pos':p.gross_pnl_q<0?'tp313-neg':'tp313-zero'}">+${fmt(p.net_profit_q,4)} Q profit</span></div>
      <small>Opening ${fmt(p.opening_active_q,4)} Q · Fee ${fmt(p.admin_fee_q,4)} Q · Monthly unlock ${fmt(p.principal_unlock_q,4)} Q · Closing ${fmt(p.closing_active_q,4)} Q</small>
    </article>`).join('')||'<p class="v300-preview-note">No Saturday profit distributions received yet.</p>';

    return `<h3>My Pool Allocations</h3>${allocs}<h3 style="margin-top:14px">My Saturday Distributions</h3>${payouts}`;
  }

  function renderUser(){
    const host=$('v300Trading');if(!host)return;
    const h=st.home;
    if(!h){host.innerHTML='<p role="status">Loading AI Trading Pools…</p>';return}
    const sched=h.schedule||{};
    const meta=phaseMeta(sched);
    host.innerHTML=`
      <section class="v302-preview-wallet">
        <div class="tp313-row"><small>Q Predict Wallet · Shared for AI Trading Pools</small><button type="button" class="ghost" id="tp313Refresh">↻ Refresh</button></div>
        <div class="tp313-wallet-grid">
          <div class="tp313-stat"><small>Available Q</small><strong>${fmt(h.available_q,4)} Q</strong></div>
          <div class="tp313-stat"><small>Locked in Pools</small><strong>${fmt(h.locked_in_pools_q,4)} Q</strong></div>
        </div>
      </section>
      <section class="tp313-banner ${meta.cls}">
        <span class="tp313-pill">${esc(meta.pill)}</span>
        <p style="margin:4px 0">${esc(meta.desc)}</p>
        <small>${esc(sched.next_label||'')}: <strong id="tp313Countdown">—</strong></small>
        <div style="font-size:11px;opacity:.75;margin-top:4px">${esc(sched.schedule_summary||'')}</div>
      </section>
      <div class="tp313-tabs">
        <button type="button" class="ghost ${st.tab==='pools'?'on':''}" data-tp313-tab="pools">Pools</button>
        <button type="button" class="ghost ${st.tab==='history'?'on':''}" data-tp313-tab="history">Pool History</button>
        <button type="button" class="ghost ${st.tab==='mine'?'on':''}" data-tp313-tab="mine">My Allocations</button>
      </div>
      <div id="tp313Body">
        ${st.tab==='pools'?renderPoolsTab(h):st.tab==='history'?renderHistoryTab():renderMineTab(h)}
      </div>`;

    startTicker(sched.phase_ends_at);
    $('tp313Refresh')?.addEventListener('click',()=>loadUser(true));
    host.querySelectorAll('[data-tp313-tab]').forEach(b=>b.onclick=()=>{
      st.tab=b.dataset.tp313Tab;
      if(st.tab==='history'&&!st.history)loadHistory();
      renderUser();
    });
    host.querySelectorAll('[data-tp313-tier]').forEach(b=>b.onclick=()=>{
      st.tier=b.dataset.tp313Tier;
      loadHistory();
    });
    host.querySelectorAll('[data-tp313-enter]').forEach(form=>form.onsubmit=async e=>{
      e.preventDefault();
      const pid=Number(form.dataset.tp313Enter);
      const inp=form.querySelector('input');
      const btn=form.querySelector('button');
      const amt=inp?.value?.trim();
      if(!amt||Number(amt)<=0)return toast('Enter a valid Q amount',true);
      const isQ=h.entry_mode==='QUEUE_FOR_SUNDAY'||!sched.effective_entry_open;
      const msg=isQ
        ?`Join queue for Pool #${pid} with ${amt} Q? Your Q is reserved now, activates automatically Sunday for week ${sched.upcoming_week_key}, and can be cancelled free before Sun 11:59 PM Sydney.`
        :`Confirm entering Pool #${pid} with ${amt} Q? Funds lock Monday–Friday (Australia/Sydney) with 12 monthly unit unlocks.`;
      if(!confirm(msg))return;
      btn.disabled=true;
      try{
        const res=await tapi(`/pools/${pid}/enter`,{method:'POST',body:JSON.stringify({amount_q:amt,request_key:reqKey()})});
        toast(res.queued_for_sunday?'Queued for Sunday activation! Q Assistant sent an update to your Chats.':'Entered trading pool! Q Assistant sent an update to your Chats.');
        await loadUser(true);
        window.loadQThread?.().then(()=>window.renderChats?.()).catch(()=>{});
      }catch(err){toast(err.message||'Entry failed',true)}finally{btn.disabled=false}
    });
    host.querySelectorAll('[data-tp313-cancel]').forEach(b=>b.onclick=async()=>{
      const aid=Number(b.dataset.tp313Cancel);
      if(!confirm('Cancel this pending/queued entry and refund 100% to your Q Predict wallet?'))return;
      b.disabled=true;
      try{
        await tapi(`/allocations/${aid}/cancel`,{method:'POST',body:'{}'});
        toast('Entry cancelled and 100% refunded.');
        await loadUser(true);
        window.loadQThread?.().then(()=>window.renderChats?.()).catch(()=>{});
      }catch(err){toast(err.message||'Cancel failed',true);b.disabled=false}
    });
  }

  async function loadHistory(){
    const q=st.tier==='ALL'?'':`?tier=${encodeURIComponent(st.tier)}`;
    try{st.history=await tapi('/history'+q);renderUser()}catch(e){toast(e.message||'History unavailable',true)}
  }

  async function loadUser(force=false){
    const host=$('v300Trading');if(!host||!window.lemmiqState?.token)return;
    if(!st.home||force)host.innerHTML='<p role="status">Loading AI Trading Pools…</p>';
    try{
      st.home=await tapi('/home');
      renderUser();
      if(st.tab==='history')await loadHistory();
    }catch(e){
      host.innerHTML=`<p class="v300-preview-note">Trading Pools unavailable: ${esc(e.message||'Error')}</p>`;
    }
  }
  window.v313LoadTrading=loadUser;

  /* ---------------- Master Admin Panel Controls ---------------- */
  function ensureAdminCard(){
    let card=$('v313TradingAdminCard');
    if(card)return card;
    const predictPanel=document.querySelector('[data-v2124-admin-panel="predict"]');
    const target=predictPanel||$('view-q-admin');
    if(!target)return null;
    card=document.createElement('article');
    card.id='v313TradingAdminCard';
    card.className='card glass tp313-admin-box';
    card.dataset.v2124Group='predict';
    target.appendChild(card);
    if(typeof window.v313OrganisePredictAdmin==='function')window.v313OrganisePredictAdmin();
    return card;
  }

  function renderAdmin(){
    const card=ensureAdminCard();if(!card||!st.admin)return;
    const d=st.admin,sched=d.schedule||{};
    const poolOptions=(d.pools||[]).map(p=>`<option value="${p.id}">${esc(p.name)} (${esc(p.status)} · ${fmt(p.active_q,2)} Q active)</option>`).join('');
    const pv=st.preview;
    card.innerHTML=`
      <div class="tp313-row"><h3>AI Trading Pools · Weekly % Control</h3><button type="button" class="ghost" id="tp313AdminReload">↻ Reload</button></div>
      <p class="micro">Pools enabled: <b>${d.enabled?'ON':'OFF (set LEMMIQ_TRADING_POOLS_ENABLED=true)'}</b> · Sydney now: <b>${esc(sched.day_name||'')} · ${esc(sched.phase||'')}</b> · Default settlement week: <b>${esc(sched.settlement_week_key||'')}</b></p>
      <form id="tp313DistForm">
        <div class="tp313-admin-grid">
          <label>Pool<select id="tp313PoolSel">${poolOptions}</select></label>
          <label>Week Key (YYYY-Www)<input id="tp313WeekKey" value="${esc(pv?.week_key||sched.settlement_week_key||'')}" required></label>
          <label>Weekly % (-25 to +25)<input id="tp313Pct" type="number" step="0.01" min="-25" max="25" value="${pv?pv.gross_percent:''}" placeholder="e.g. 3.50" required></label>
        </div>
        <label style="display:block;margin:6px 0">RapidTradeX / Statement Note<input id="tp313Note" style="width:100%" value="${esc(pv?.note||'')}" placeholder="Verified weekly trading statement reference (min 8 chars)" required></label>
        <div class="tp313-entry-row">
          <button type="submit" class="ghost">1. Preview Saturday Distribution</button>
          <button type="button" class="ghost" id="tp313NewPoolBtn">+ Open Next Sequential Pool</button>
        </div>
      </form>
      ${pv?`<div class="tp313-preview-box">
        <strong>Preview · ${esc(pv.pool_name)} (${esc(pv.week_key)}: ${esc(pv.week_start_date)} to ${esc(pv.week_end_date)})</strong>
        <p style="margin:6px 0;font-size:13px">Gross: <b>${pv.gross_percent>=0?'+':''}${fmt(pv.gross_percent,2)}%</b> · Active Capital: <b>${fmt(pv.active_capital_q,4)} Q</b> (${pv.participants} users)<br>
        Admin Fee (${fmt(pv.fee_percent,0)}%): <b>${fmt(pv.admin_fee_q,4)} Q</b> · Net Profit to Users: <b>${fmt(pv.member_profit_q,4)} Q</b> · Monthly Unlocks: <b>${fmt(pv.principal_unlocked_q,4)} Q</b><br>
        Total Q Credited to Q Wallets: <b>${fmt(pv.total_q_to_credit_users,4)} Q</b></p>
        <button type="button" class="primary" id="tp313ConfirmDist">2. Confirm &amp; Distribute to Q Wallets</button>
      </div>`:''}
      <details style="margin-top:10px"><summary>Pools &amp; Status (${(d.pools||[]).length})</summary>
        ${(d.pools||[]).map(p=>`<div class="tp313-row" style="padding:6px 0;border-bottom:1px solid rgba(255,255,255,.07)">
          <span><b>${esc(p.name)}</b> · ${esc(p.status)} · ${fmt(p.filled_usdt,2)}/${fmt(p.capacity_usdt,2)} USDT · ${fmt(p.active_q,2)} Q active</span>
          <button type="button" class="ghost" data-tp313-toggle="${p.id}" data-next="${p.status==='OPEN'?'PAUSED':'OPEN'}">${p.status==='OPEN'?'Pause':'Re-open'}</button>
        </div>`).join('')}
      </details>
      <details style="margin-top:8px"><summary>Recent Weekly Settlements (${(d.recent_settlements||[]).length})</summary>
        ${(d.recent_settlements||[]).map(s=>`<div style="padding:5px 0;font-size:12px;border-bottom:1px solid rgba(255,255,255,.06)">
          <b>${esc(s.pool_name)} · ${esc(s.week_key)}</b>: ${s.gross_percent>=0?'+':''}${fmt(s.gross_percent,2)}% · Profit ${fmt(s.member_profit_q,4)} Q · Fee ${fmt(s.admin_fee_q,4)} Q · Unlocks ${fmt(s.principal_unlocked_q,4)} Q
        </div>`).join('')||'<p class="micro">None settled yet.</p>'}
      </details>`;

    $('tp313AdminReload')?.addEventListener('click',loadAdmin);
    $('tp313DistForm')?.addEventListener('submit',async e=>{
      e.preventDefault();
      const pid=Number($('tp313PoolSel')?.value);
      const wk=$('tp313WeekKey')?.value?.trim();
      const pct=$('tp313Pct')?.value?.trim();
      const note=$('tp313Note')?.value?.trim();
      try{
        const res=await tapi(`/admin/pools/${pid}/preview-week`,{method:'POST',body:JSON.stringify({week_key:wk,gross_percent:pct,statement_note:note})});
        st.preview={...res,note};
        renderAdmin();
        toast('Preview calculated. Review totals before confirming.');
      }catch(err){toast(err.message||'Preview failed',true)}
    });
    $('tp313ConfirmDist')?.addEventListener('click',async()=>{
      if(!st.preview)return;
      const typed=prompt(`Type CONFIRM_DISTRIBUTE_WEEK to credit ${fmt(st.preview.total_q_to_credit_users,4)} Q for ${st.preview.pool_name} (${st.preview.week_key}):`);
      if(typed!=='CONFIRM_DISTRIBUTE_WEEK')return toast('Distribution cancelled.',true);
      try{
        await tapi(`/admin/pools/${st.preview.pool_id}/distribute-week`,{method:'POST',body:JSON.stringify({
          week_key:st.preview.week_key,
          gross_percent:String(st.preview.gross_percent),
          statement_note:st.preview.note,
          confirmation:'CONFIRM_DISTRIBUTE_WEEK'
        })});
        st.preview=null;
        toast('Weekly distribution completed and credited to user Q wallets.');
        await loadAdmin();
      }catch(err){toast(err.message||'Distribution failed',true)}
    });
    $('tp313NewPoolBtn')?.addEventListener('click',async()=>{
      const tier=prompt('Enter tier code to open next sequential pool: SHIELD, PULSE, or SURGE','SHIELD');
      if(!tier)return;
      try{
        const p=await tapi('/admin/pools',{method:'POST',body:JSON.stringify({tier_code:tier.trim().toUpperCase()})});
        toast(`Opened ${p.name}`);
        await loadAdmin();
      }catch(err){toast(err.message||'Failed to open pool',true)}
    });
    card.querySelectorAll('[data-tp313-toggle]').forEach(b=>b.onclick=async()=>{
      try{
        await tapi(`/admin/pools/${Number(b.dataset.tp313Toggle)}`,{method:'PATCH',body:JSON.stringify({status:b.dataset.next})});
        toast(`Pool status updated to ${b.dataset.next}`);
        await loadAdmin();
      }catch(err){toast(err.message||'Update failed',true)}
    });
  }

  async function loadAdmin(){
    if(!window.lemmiqState?.token)return;
    try{st.admin=await tapi('/admin/overview');renderAdmin()}catch(e){/* non-master admin ignored */}
  }
  window.v313LoadTradingAdmin=loadAdmin;

  /* ---------------- Me / Profile Enhancements (Verified badge, Privacy, Logout confirmation) ---------------- */
  let meBound=false;
  async function refreshMeExtras(){
    if(!window.lemmiqState?.token)return;
    try{
      const me=await window.api('/me');
      const wrap=$('meVerifiedWrap');
      if(wrap)wrap.hidden=!me?.verified_user;
    }catch{}
    try{
      const p=await window.api('/v24/privacy');
      if($('mePrivPhoto'))$('mePrivPhoto').value=p.profile_photo||'EVERYONE';
      if($('mePrivSeen'))$('mePrivSeen').value=p.last_seen||'EVERYONE';
      if($('mePrivStatus'))$('mePrivStatus').value=p.status_visibility||'EVERYONE';
    }catch{}
  }
  function bindMeExtras(){
    if(meBound)return;meBound=true;
    $('mePrivSaveBtn')?.addEventListener('click',async()=>{
      const btn=$('mePrivSaveBtn');btn.disabled=true;
      try{
        await window.api('/v24/privacy',{method:'PUT',body:JSON.stringify({
          profile_photo:$('mePrivPhoto')?.value||'EVERYONE',
          last_seen:$('mePrivSeen')?.value||'EVERYONE',
          status_visibility:$('mePrivStatus')?.value||'EVERYONE'
        })});
        toast('Privacy settings saved');
      }catch(e){toast(e.message||'Unable to save privacy',true)}finally{btn.disabled=false}
    });
    const logoutBtn=$('logoutBtn');
    if(logoutBtn){
      logoutBtn.addEventListener('click',e=>{
        if(!window.confirm('Log out of LEMMIQ on this device?')){e.preventDefault();e.stopImmediatePropagation();}
      },true);
    }
    const meView=$('view-me');
    if(meView){
      new MutationObserver(()=>{if(meView.classList.contains('active'))refreshMeExtras()}).observe(meView,{attributes:true,attributeFilter:['class']});
      if(meView.classList.contains('active'))refreshMeExtras();
    }
  }
  if(document.readyState==='loading')document.addEventListener('DOMContentLoaded',bindMeExtras);else bindMeExtras();
})();
