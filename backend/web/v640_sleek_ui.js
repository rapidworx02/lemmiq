/* LEMMIQ V6.4.0 — Rapivo-Inspired Animated Sliding Segmented Tabs, Horizontal Pill Rails & Mobile Package Swipe Rail */
(() => {
  'use strict';

  const SEG_SELECTORS = [
    '.segmented',
    '#appView .home317-tabs',
    '#view-chats .chat-filters',
    '#v21310PredictRoot .pq-tabs',
    '#v21310PredictRoot .pq-mode-bar',
    '#v21310PredictRoot .pq311-tabs',
    '#v300Trading .tp313-tabs',
    '.v630-business-tabs',
    '.v602-gi-tabs'
  ];

  const RAIL_SELECTORS = [
    '#view-q-economy .q28-tabs',
    '#view-q-economy .v300-wallet-tabs',
    '#v21310PredictRoot .v300-predict-switch',
    '#v21310PredictRoot .pq319-chips'
  ];

  function findActiveButton(track) {
    const btns = Array.from(track.children).filter(el => el.tagName === 'BUTTON' && !el.hidden && el.offsetParent !== null);
    if (!btns.length) return null;
    return (
      btns.find(b => b.classList.contains('active') || b.classList.contains('on') || b.getAttribute('aria-pressed') === 'true' || b.getAttribute('aria-selected') === 'true') ||
      btns[0]
    );
  }

  const observedTracks = new WeakSet();
  const trackResizeObserver = typeof ResizeObserver !== 'undefined'
    ? new ResizeObserver(entries => {
        for (const entry of entries) positionSlider(entry.target);
      })
    : null;

  function positionSlider(track) {
    if (!track || track.offsetParent === null) return;
    if (trackResizeObserver && !observedTracks.has(track)) {
      observedTracks.add(track);
      trackResizeObserver.observe(track);
    }
    let slider = track.querySelector(':scope > .v640-slider');
    if (!slider) {
      slider = document.createElement('span');
      slider.className = 'v640-slider';
      slider.setAttribute('aria-hidden', 'true');
      track.prepend(slider);
    }
    const active = findActiveButton(track);
    if (!active) {
      slider.classList.remove('ready');
      return;
    }
    const tr = track.getBoundingClientRect();
    const ar = active.getBoundingClientRect();
    if (!tr.width || !ar.width || tr.width < 40) return;
    const clampedW = Math.max(0, Math.min(ar.width, tr.width - 8));
    const x = Math.max(4, Math.min(ar.left - tr.left + track.scrollLeft, tr.width - clampedW - 4));
    const y = Math.max(4, ar.top - tr.top + track.scrollTop);
    slider.style.width = `${Math.round(clampedW)}px`;
    slider.style.height = `${Math.round(ar.height)}px`;
    slider.style.top = `${Math.round(y)}px`;
    slider.style.transform = `translate3d(${Math.round(x)}px, 0, 0)`;
    track.classList.add('v640-seg-ready');
    slider.classList.add('ready');
  }

  function enhanceTrustIcon() {
    const ic = document.querySelector('#view-more [data-more-view="trust"] > span:first-child');
    if (!ic || ic.dataset.v640Svg) return;
    ic.dataset.v640Svg = '1';
    ic.innerHTML = '<svg width="20" height="20" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2.1" stroke-linecap="round" stroke-linejoin="round" aria-hidden="true"><path d="M12 22s8-4 8-10V5l-8-3-8 3v7c0 6 8 10 8 10z"/><path d="m9 12 2 2 4-4"/></svg>';
  }

  let rafPending = false;
  function scheduleSync() {
    if (rafPending) return;
    rafPending = true;
    requestAnimationFrame(() => {
      rafPending = false;
      for (const sel of SEG_SELECTORS) {
        document.querySelectorAll(sel).forEach(positionSlider);
      }
      enhancePackageRail();
      enhanceTrustIcon();
    });
  }

  function centerActiveRailPill(rail, btn) {
    if (!rail || !btn || typeof btn.scrollIntoView !== 'function') return;
    try {
      btn.scrollIntoView({ behavior: 'smooth', inline: 'center', block: 'nearest' });
    } catch {
      /* fallback no-op */
    }
  }

  /* Rapivo-style Mobile Swipe Rail for Q Economy Packages (#q28Plans) */
  function enhancePackageRail() {
    const grid = document.getElementById('q28Plans');
    if (!grid) return;
    const cards = Array.from(grid.querySelectorAll(':scope > .q28-plan'));
    if (cards.length < 2) return;
    grid.classList.add('v640-rail-track');
    if (grid.dataset.v640RailCount === String(cards.length)) return;
    grid.dataset.v640RailCount = String(cards.length);

    const parent = grid.parentElement;
    if (!parent) return;
    parent.querySelector('.v640-rail-bar')?.remove();
    parent.querySelector('.v640-rail-dots')?.remove();

    const bar = document.createElement('div');
    bar.className = 'v640-rail-bar';
    bar.innerHTML =
      `<span class="v640-rail-counter"><b>1</b> of ${cards.length} · Swipe</span>` +
      `<div class="v640-rail-arrows">` +
      `<button type="button" class="v640-rail-arrow" data-dir="-1" aria-label="Previous package">‹</button>` +
      `<button type="button" class="v640-rail-arrow" data-dir="1" aria-label="Next package">›</button>` +
      `</div>`;

    const dotsWrap = document.createElement('div');
    dotsWrap.className = 'v640-rail-dots';
    dotsWrap.setAttribute('aria-label', 'Package slides');
    dotsWrap.innerHTML = cards
      .map((_, i) => `<button type="button" class="v640-rail-dot${i === 0 ? ' on' : ''}" data-idx="${i}" aria-label="Package ${i + 1}"></button>`)
      .join('');

    parent.insertBefore(bar, grid);
    grid.insertAdjacentElement('afterend', dotsWrap);

    const counterNum = bar.querySelector('b');
    const prevBtn = bar.querySelector('[data-dir="-1"]');
    const nextBtn = bar.querySelector('[data-dir="1"]');
    const dots = Array.from(dotsWrap.querySelectorAll('.v640-rail-dot'));

    const currentIndex = () => {
      const gl = grid.getBoundingClientRect().left;
      let best = 0;
      let bestDist = Infinity;
      cards.forEach((c, i) => {
        const d = Math.abs(c.getBoundingClientRect().left - gl);
        if (d < bestDist) {
          bestDist = d;
          best = i;
        }
      });
      return best;
    };

    const syncRailUi = () => {
      const idx = currentIndex();
      if (counterNum) counterNum.textContent = String(idx + 1);
      dots.forEach((d, i) => d.classList.toggle('on', i === idx));
      if (prevBtn) prevBtn.disabled = idx <= 0;
      if (nextBtn) nextBtn.disabled = idx >= cards.length - 1;
    };

    const goTo = idx => {
      const clamped = Math.max(0, Math.min(cards.length - 1, idx));
      cards[clamped]?.scrollIntoView({ behavior: 'smooth', inline: 'start', block: 'nearest' });
    };

    prevBtn?.addEventListener('click', () => goTo(currentIndex() - 1));
    nextBtn?.addEventListener('click', () => goTo(currentIndex() + 1));
    dots.forEach((d, i) => d.addEventListener('click', () => goTo(i)));
    grid.addEventListener('scroll', () => requestAnimationFrame(syncRailUi), { passive: true });
    syncRailUi();
  }

  function init() {
    scheduleSync();
    setTimeout(scheduleSync, 150);
    setTimeout(scheduleSync, 450);

    document.addEventListener('click', e => {
      const btn = e.target.closest('button');
      if (!btn) return;
      for (const sel of RAIL_SELECTORS) {
        const rail = btn.closest(sel);
        if (rail) {
          centerActiveRailPill(rail, btn);
          break;
        }
      }
      scheduleSync();
      setTimeout(scheduleSync, 90);
      setTimeout(scheduleSync, 280);
    });

    window.addEventListener('resize', scheduleSync, { passive: true });
    window.addEventListener('hashchange', () => setTimeout(scheduleSync, 60));

    const observer = new MutationObserver(scheduleSync);
    observer.observe(document.body, {
      subtree: true,
      childList: true,
      attributes: true,
      attributeFilter: ['class', 'aria-pressed', 'aria-selected', 'hidden']
    });
  }

  if (document.readyState === 'loading') document.addEventListener('DOMContentLoaded', init);
  else init();
})();
