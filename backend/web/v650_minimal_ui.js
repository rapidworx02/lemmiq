/* LEMMIQ V6.5.0 — Minimal Dropdown-First UI Engine
   Collapses heavy forms (Withdraw Q, Send Q, AI Rates, Weekly Active, Trading Schedule,
   Notifications & Appearance) into sleek single-line accordions while keeping all IDs & handlers live. */
(() => {
  'use strict';

  function makeDropdownCard(card, opts) {
    if (!card || card.dataset.v650Wrapped) return card;
    card.dataset.v650Wrapped = '1';
    const open = !!opts.open;
    card.classList.add('v650-dd');
    if (opts.extraClass) card.classList.add(opts.extraClass);
    card.dataset.v650Open = open ? '1' : '0';

    const body = document.createElement('div');
    body.className = 'v650-dd-body';
    while (card.firstChild) body.appendChild(card.firstChild);

    const head = document.createElement('button');
    head.type = 'button';
    head.className = 'v650-dd-head';
    head.setAttribute('aria-expanded', open ? 'true' : 'false');
    head.innerHTML =
      `<span class="v650-dd-ico ${opts.icoCls || ''}" aria-hidden="true">${opts.icon || '▾'}</span>` +
      `<span class="v650-dd-text">` +
      `<span class="v650-dd-title">${opts.title}</span>` +
      (opts.sub ? `<span class="v650-dd-sub">${opts.sub}</span>` : '') +
      `</span>` +
      (opts.badge ? `<span class="v650-dd-badge ${opts.badgeCls || ''}" data-v650-badge>${opts.badge}</span>` : '') +
      `<span class="v650-dd-chev" aria-hidden="true">▾</span>`;

    head.addEventListener('click', () => {
      const next = card.dataset.v650Open !== '1';
      card.dataset.v650Open = next ? '1' : '0';
      head.setAttribute('aria-expanded', next ? 'true' : 'false');
    });

    card.append(head, body);
    return card;
  }

  /* 1. Q Economy Wallet Tab — Compact Mining + Collapsible Dropdowns */
  function enhanceQEconomy() {
    const walletTab = document.getElementById('q28Tab-wallet');
    if (!walletTab) return;

    // Move Claim daily Q button inline inside the slim Obsidian Q Economy Hero (~74px strip!)
    const hero = document.querySelector('#view-q-economy .q28-hero');
    const claimBtn = document.getElementById('q28ClaimDaily');
    const dailyInfo = document.getElementById('q28DailyInfo');
    const miningCard = claimBtn?.closest('article.card');
    if (hero && claimBtn && !hero.querySelector('.v651-hero-claim-wrap')) {
      const wrap = document.createElement('div');
      wrap.className = 'v651-hero-claim-wrap';
      claimBtn.textContent = claimBtn.disabled ? '✓ Claimed' : '✨ Claim Q';
      wrap.appendChild(claimBtn);
      const sub = document.createElement('span');
      sub.className = 'v651-hero-claim-sub';
      sub.dataset.v651DailyMirror = '1';
      wrap.appendChild(sub);
      hero.appendChild(wrap);
      if (miningCard) miningCard.classList.add('v651-mining-hidden');
    }
    const mirror = hero?.querySelector('[data-v651-daily-mirror]');
    if (mirror && dailyInfo) {
      const txt = (dailyInfo.textContent || '').trim();
      if (txt) {
        const m = txt.match(/(\d+(?:\.\d+)?\s*Q)/i);
        mirror.textContent = /claimed/i.test(txt) ? 'Claimed today' : (m ? `Daily: +${m[1]}` : 'Daily reward');
      }
    }

    // Withdraw Q -> USDT dropdown (collapsed by default!)
    const withdrawCard = document.getElementById('q21074WithdrawCard');
    if (withdrawCard) {
      makeDropdownCard(withdrawCard, {
        icon: '↗',
        icoCls: 'green',
        title: 'Withdraw Q → USDT',
        sub: '10% fee · Min US$10 payout · TRC20 / BEP20',
        badge: 'ON',
        badgeCls: 'on',
        open: false
      });
      // Mirror live ON/OFF status from #q21074WithdrawState into dropdown badge
      const stateEl = document.getElementById('q21074WithdrawState');
      const badgeEl = withdrawCard.querySelector('[data-v650-badge]');
      if (stateEl && badgeEl) {
        const txt = (stateEl.textContent || '').trim();
        if (txt && txt !== '—') {
          badgeEl.textContent = txt;
          badgeEl.classList.toggle('on', txt.toUpperCase() === 'ON');
        }
      }
      // Wrap Recent withdrawals inside a clean nested <details> drawer
      const hist = document.getElementById('q21074WithdrawalHistory');
      if (hist && hist.children.length && !hist.querySelector('details.v650-sub-dd')) {
        const h4 = hist.querySelector('h4');
        const count = hist.querySelectorAll('.q21074-mini-row').length;
        if (h4 && count > 0) {
          const det = document.createElement('details');
          det.className = 'v650-sub-dd';
          const sum = document.createElement('summary');
          sum.textContent = `Recent withdrawals (${count})`;
          det.appendChild(sum);
          h4.remove();
          while (hist.firstChild) det.appendChild(hist.firstChild);
          hist.appendChild(det);
        }
      }
    }

    // Send Q -> collapsed dropdown
    const sendCard = document.getElementById('q28SendUser')?.closest('article.card');
    if (sendCard) {
      makeDropdownCard(sendCard, {
        icon: '⇄',
        title: 'Send Q to a LEMMIQ user',
        sub: 'Instant peer-to-peer transfer by @username',
        open: false
      });
    }

    // Weekly Active Q -> collapsed dropdown
    const weeklyCard = document.getElementById('q21074WeeklyCard');
    if (weeklyCard) {
      const infoTxt = (document.getElementById('q21074WeeklyInfo')?.textContent || '').trim();
      makeDropdownCard(weeklyCard, {
        icon: '★',
        title: 'Weekly active reward',
        sub: infoTxt || 'Qualifying weekly active Q bonus',
        open: false
      });
      const subEl = weeklyCard.querySelector('.v650-dd-sub');
      if (subEl && infoTxt && infoTxt !== 'Loading…') subEl.textContent = infoTxt;
    }

    // Partner Exchange & Q Card -> collapsed dropdown
    const quickCard = walletTab.querySelector('.v601-qeco-quick');
    if (quickCard) {
      makeDropdownCard(quickCard, {
        icon: '💳',
        title: 'Partner exchange & Q Card',
        sub: 'Payouts, swaps & cards via Q Services',
        open: false
      });
    }

    // AI feature Q rates (dynamically injected card) -> collapsed dropdown
    walletTab.querySelectorAll('article.card').forEach(c => {
      if (c.dataset.v650Wrapped || c.classList.contains('v650-mining-compact')) return;
      const h3 = (c.querySelector('h3')?.textContent || '').toLowerCase();
      if (h3.includes('ai feature') || h3.includes('q rate')) {
        makeDropdownCard(c, {
          icon: '⚡',
          title: 'AI feature Q rates',
          sub: 'View per-action Q pricing for Q Assistant tools',
          open: false
        });
      }
    });

    // Recent Q activity -> collapsed dropdown
    const ledgerCard = document.getElementById('q28Ledger')?.closest('article.card');
    if (ledgerCard) {
      makeDropdownCard(ledgerCard, {
        icon: '🕒',
        title: 'Recent Q activity',
        sub: 'Transfers, mining rewards & ledger history',
        open: false
      });
    }
  }

  /* 2. Q Predict & Q Exchange — Inline Verified Badge on Hero */
  function enhanceQPredict() {
    const root = document.getElementById('v21310PredictRoot');
    if (!root) return;
    const verifiedBox = root.querySelector('.pq12-access');
    const heroH2 = root.querySelector('.pq-hero h2');
    if (verifiedBox && heroH2 && !heroH2.querySelector('.v650-verified-inline')) {
      const pill = document.createElement('span');
      pill.className = 'v650-verified-inline';
      pill.textContent = '✓ Verified';
      heroH2.appendChild(pill);
    }
  }

  /* 3. Q Trading Pools — Collapsible 1-Line Schedule Dropdown + Sliding Tabs */
  function enhanceTradingPools() {
    const host = document.getElementById('v300Trading');
    if (!host) return;
    const banner = host.querySelector('.tp313-banner');
    if (banner && !banner.dataset.v650Sched) {
      banner.dataset.v650Sched = '1';
      banner.classList.add('v650-sched-dd');
      banner.dataset.v650Open = '0';

      const pillText = (banner.querySelector('.tp313-pill')?.textContent || 'Weekly Pool Schedule').trim();
      const body = document.createElement('div');
      body.className = 'v650-sched-body';
      while (banner.firstChild) body.appendChild(banner.firstChild);

      const head = document.createElement('button');
      head.type = 'button';
      head.className = 'v650-sched-head';
      head.setAttribute('aria-expanded', 'false');
      head.innerHTML =
        `<span class="v650-sched-tag"><span class="v650-sched-dot"></span><span>${pillText}</span></span>` +
        `<span class="v650-dd-chev" aria-hidden="true">▾</span>`;

      head.addEventListener('click', () => {
        const next = banner.dataset.v650Open !== '1';
        banner.dataset.v650Open = next ? '1' : '0';
        head.setAttribute('aria-expanded', next ? 'true' : 'false');
      });

      banner.append(head, body);
    }

    // Sync live countdown into collapsed header once rendered
    const cd = document.getElementById('tp313Countdown');
    const tagSpan = host.querySelector('.v650-sched-tag > span:last-child');
    if (cd && tagSpan && cd.textContent && cd.textContent !== '—') {
      const base = tagSpan.dataset.base || tagSpan.textContent;
      tagSpan.dataset.base = base;
      const shortBase = base.replace(/\s*\(Sydney\)/i, '').split('·')[0].trim();
      tagSpan.textContent = `${shortBase} · Next in ${cd.textContent}`;
    }
  }

  /* 4. More Hub — Inline Theme Toggle on Slim Obsidian Profile Bar + Collapsed Notifications/Appearance Dropdown */
  function enhanceMoreHub() {
    const grid = document.querySelector('#view-more .more-grid');
    if (!grid) return;

    // Add inline Dark/Light toggle button onto the slim Obsidian Profile Hero
    const profileHero = grid.querySelector('.v314-more-profile-hero');
    const themeBtnOrig = grid.querySelector('.v211-settings-card button');
    if (profileHero && themeBtnOrig && !profileHero.querySelector('.v650-theme-inline')) {
      const pill = document.createElement('button');
      pill.type = 'button';
      pill.className = 'v650-theme-inline';
      const syncLabel = () => {
        const isDark = document.documentElement.getAttribute('data-lemmiq-theme') === 'dark';
        pill.textContent = isDark ? '☀ Light' : '🌙 Dark';
      };
      syncLabel();
      pill.addEventListener('click', e => {
        e.preventDefault();
        e.stopPropagation();
        themeBtnOrig.click();
        setTimeout(syncLabel, 40);
      });
      profileHero.appendChild(pill);
    }

    // Combine Notification management (#v2137Panel / #v2138NotifOpen) & Appearance (.v211-settings-card) into ONE sleek collapsed dropdown
    const notifPanel = document.getElementById('v2137Panel');
    const notifBtn = document.getElementById('v2138NotifOpen');
    const appearCard = grid.querySelector('.v211-settings-card');
    let dd = grid.querySelector('.v650-more-dd');
    if ((notifPanel || appearCard || notifBtn) && !dd) {
      dd = document.createElement('section');
      dd.className = 'v650-more-dd';
      if (notifPanel) dd.appendChild(notifPanel);
      if (appearCard) dd.appendChild(appearCard);
      if (notifBtn) dd.appendChild(notifBtn);
      makeDropdownCard(dd, {
        icon: '🔔',
        title: 'Notifications & Appearance',
        sub: 'Theme, push alerts, sounds & preferences',
        open: false,
        extraClass: 'v650-more-dd'
      });
      if (profileHero && profileHero.nextSibling) {
        grid.insertBefore(dd, profileHero.nextSibling);
      } else {
        grid.prepend(dd);
      }
    } else if (dd) {
      const ddBody = dd.querySelector('.v650-dd-body');
      if (ddBody) {
        if (notifPanel && notifPanel.parentElement !== ddBody) ddBody.appendChild(notifPanel);
        if (appearCard && appearCard.parentElement !== ddBody) ddBody.appendChild(appearCard);
        if (notifBtn && notifBtn.parentElement !== ddBody) ddBody.appendChild(notifBtn);
      }
    }
  }

  /* 5. Chats Option A — Merge New Group / Join Link / New Chat into Topbar when on Chats */
  function enhanceChatsHeader() {
    const isChats = !!document.getElementById('view-chats')?.classList.contains('active');
    document.body.classList.toggle('v651-chats-active', isChats);
    const topActions = document.querySelector('.topbar .top-actions');
    const refreshBtn = document.getElementById('refreshBtn');
    if (!topActions) return;
    ['newGroupBtn', 'joinGroupLinkBtn', 'newChatBtn'].forEach(id => {
      const btn = document.getElementById(id);
      if (!btn || btn.dataset.v651Moved) return;
      btn.dataset.v651Moved = '1';
      btn.classList.add('v651-chat-top-btn');
      if (refreshBtn && refreshBtn.parentElement === topActions) {
        topActions.insertBefore(btn, refreshBtn);
      } else {
        topActions.appendChild(btn);
      }
    });
  }

  let raf = false;
  function runAll() {
    if (raf) return;
    raf = true;
    requestAnimationFrame(() => {
      raf = false;
      enhanceQEconomy();
      enhanceQPredict();
      enhanceTradingPools();
      enhanceMoreHub();
      enhanceChatsHeader();
    });
  }

  function init() {
    runAll();
    setTimeout(runAll, 200);
    setTimeout(runAll, 600);
    const obs = new MutationObserver(runAll);
    obs.observe(document.body, { subtree: true, childList: true, attributes: true, attributeFilter: ['class', 'disabled'] });
    window.addEventListener('hashchange', () => setTimeout(runAll, 80));
  }

  if (document.readyState === 'loading') document.addEventListener('DOMContentLoaded', init);
  else init();
})();
