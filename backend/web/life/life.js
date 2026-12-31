'use strict';
const $ = (id) => document.getElementById(id);
const main = $('main'),
  sheet = $('sheet'),
  body = $('body'),
  native = new URLSearchParams(location.search).has('native');
let token = native ? '' : localStorage.getItem('lemmiq_token') || '',
  data = {},
  admin,
  tab = 0,
  busy = false,
  timer,
  activeTrip,
  state = 'home';
const escape = (x) =>
  String(x ?? '').replace(
    /[&<>"']/g,
    (c) => ({ '&': '&amp;', '<': '&lt;', '>': '&gt;', '"': '&quot;', "'": '&#39;' })[c],
  );
const paths = {
  clock: 'M12 3a9 9 0 1 1-8 5M3 3v5h5M12 7v5l4 2',
  settings: 'M4 6h16M4 17h16M8 3v6m8 5v6',
  go: 'M4 12h16m-7-7 7 7-7 7',
  arrow: 'm9 5 7 7-7 7',
  back: 'm15 5-7 7 7 7',
  tick: 'm5 12 5 5 10-11',
  planner: 'm3 5 6-2 6 3 6-2v15l-6 2-6-3-6 2zM9 3v15m6-12v15',
  flights: 'm3 7 8 2 6-6q4-3 4 1l-6 7 2 8-2 2-4-7-5 4v3l-3-3-1-2 3-1 4-5-7-2z',
  hotels: 'M3 4v16m0-4h18v4m0-4v-5q0-2-2-2h-7v7m-4-3a2.5 2.5 0 1 0-.01 0',
  tickets: 'M3 5h18v5a2 2 0 0 0 0 4v5H3v-5a2 2 0 0 0 0-4zM15 5v2m0 4v2m0 4v2',
  rides: 'm3 11 3-6h12l3 6v8h-3v-2H6v2H3zM3 11h18M7 14h1m8 0h1',
  esim: 'M6 3h8l5 5v13H6zM9 11h7v6H9zM12 11v6',
  recharge: 'M6 2h12v20H6zM12 7v6m-3-3h6m-4 8h2',
  bills: 'M5 3h14v18l-4-2-3 2-3-2-4 2zm4 5h6m-6 4h6m-6 4h3',
  shopping: 'M4 8h16l1 13H3zM8 10V7a4 4 0 0 1 8 0v3',
  giftcards: 'M2 8h20v4H2zm2 4v9h16v-9m-8-4v13m0-13q-1-8-6-5-4 5 6 5 1-8 6-5 4 5-6 5',
  deals: 'M3 3h9l9 9-9 9-9-9zm4 5a1 1 0 1 0 1-1',
  exchange: 'M3 8h17l-5-5M21 16H4l5 5',
  payout: 'M4 21h16M12 17V3M6 9l6-6 6 6',
  virtual: 'M3 5h18v14H3zM3 9h18M7 15h4',
  physical: 'M3 6h18v14H3zM7 15h4m5-5q3 3 0 6m-2-5q2 2 0 4',
};
const icon = (k, cls = '') =>
  `<svg class="${cls}" aria-hidden="true" viewBox="0 0 24 24"><path d="${paths[k]}"/></svg>`;
const items = {
  planner: [
    'Trip planner',
    'Itineraries and budgets',
    'Plan a route, divide your budget and save a daily itinerary. Ask Q for local ideas when you choose to share your plans.',
  ],
  flights: [
    'Flights',
    'Find a fare',
    'Search flights and review fares, baggage and cancellation terms at partner checkout.',
  ],
  hotels: [
    'Hotels & stays',
    'Find accommodation',
    'Compare rooms and places to stay. The booking partner confirms prices and availability.',
  ],
  tickets: [
    'Q Tickets',
    'Events and attractions',
    'Find upcoming events and choose your tickets through the ticketing partner.',
  ],
  rides: [
    'Rides & transfers',
    'Airport and local trips',
    'Review transport options and confirm pickup and fare with the transport partner.',
  ],
  esim: [
    'Travel eSIM',
    'Data for your trip',
    'Choose a destination, check phone compatibility and review data allowances before buying.',
  ],
  recharge: [
    'Mobile recharge',
    'Prepaid top-ups',
    'Top up your mobile with a supported network. Confirm your number and price with the provider.',
  ],
  bills: [
    'Bill payments',
    'Participating billers',
    'Review invoices and pay through a participating biller’s checkout.',
  ],
  shopping: [
    'Q Shopping',
    'Partner stores',
    'Browse partner shops. Only eligible, confirmed purchases can earn rewards.',
  ],
  giftcards: [
    'Q Gift Cards',
    'Digital gifts',
    'Choose a gift card. Check expiry, delivery and restrictions with the provider.',
  ],
  deals: [
    'Q Deals',
    'Member offers',
    'Discover offers from participating merchants and check the terms before you shop.',
  ],
  exchange: [
    'Partner exchange',
    'Redeem partner rewards',
    'Redeem verified partner rewards for benefits. Purchased Q, promotional Q and Q Predict stay separate. There is no guaranteed cash value or conversion rate.',
  ],
  payout: [
    'Earnings payout',
    'Eligible AUD earnings',
    'Request a payout of cleared partner earnings. The payment partner handles identity checks and bank details.',
  ],
  virtual: [
    'Virtual Q Card',
    'Issuer application',
    'Apply with a participating issuer. The issuer handles verification, approval, card details and the AUD account. Q points cannot fund a card.',
  ],
  physical: [
    'Physical Q Card',
    'Issuer and delivery',
    'Apply for a physical card through an approved issuer. Check eligibility, fees and delivery with the issuer.',
  ],
};
const groups = [
  ['Travel', ['planner', 'flights', 'hotels', 'tickets', 'rides', 'esim']],
  ['Everyday', ['recharge', 'bills', 'shopping', 'giftcards', 'deals']],
  ['Exchange', ['exchange', 'payout']],
  ['Cards', ['virtual', 'physical']],
];
const num = (x) => x.toLocaleString('en-AU');
const money = (x) =>
  '$' + (x / 100).toLocaleString('en-AU', { minimumFractionDigits: 2, maximumFractionDigits: 2 }) + ' AUD';
const date = (x) => new Date(x * 1000).toLocaleString('en-AU', { dateStyle: 'medium', timeStyle: 'short' });
const name = (k) => escape(items[k]?.[0] || k);
const isActive = (k) => data.services?.[k]?.active === true;
const btn = (act, label, cls = 'pill', attr = '') =>
  `<button type="button" class="${cls}" data-do="${act}" ${attr}>${label}</button>`;
const chip = (on, text = 'Available') =>
  `<span class="chip ${on ? 'live' : ''}">${icon(on ? 'tick' : 'clock')}${on ? text : 'Coming soon'}</span>`;
const heading = (label) =>
  `<div class="title"><h1>${label}</h1>${btn('home', icon('back') + 'Services')}</div>`;
const field = (label, key, type, attrs = '') =>
  `<label>${label}<input type="${type}" name="${key}" required ${attrs}></label>`;
const reasons = field(
  'Reason for the audit log',
  'reason',
  'text',
  'maxlength="180" minlength="5" placeholder="Explain this change"',
);
const submit = (t) => `<button class="btn block" type="submit">${t}</button>`;
function modal(title, content) {
  $('sheetTitle').textContent = title;
  body.innerHTML = content;
  if (!sheet.open) sheet.showModal();
}
function notice(text) {
  clearTimeout(timer);
  $('notice').textContent = text;
  $('notice').hidden = false;
  timer = setTimeout(() => ($('notice').hidden = true), 5400);
}
function theme() {
  document.documentElement.classList.toggle(
    'dark',
    native
      ? matchMedia('(prefers-color-scheme: dark)').matches
      : localStorage.getItem('lemmiq_theme') === 'dark',
  );
}
async function api(path, method = 'GET', payload) {
  const headers = { 'Content-Type': 'application/json' };
  if (token) headers.Authorization = 'Bearer ' + token;
  const r = await fetch('/v6/' + path, {
    method,
    headers,
    body: payload ? JSON.stringify(payload) : undefined,
    cache: 'no-store',
    redirect: 'error',
    credentials: 'omit',
  });
  const x = await r.json().catch(() => ({}));
  if (r.status === 401) {
    token = '';
    data = {};
    admin = null;
    main.replaceChildren();
    throw new Error('Session expired. Sign in again.');
  }
  if (!r.ok) throw new Error(typeof x.detail === 'string' ? x.detail : 'Check the details and try again.');
  return x;
}
async function refresh() {
  data = await api(token ? 'me' : 'catalogue');
  $('menu').innerHTML = token
    ? btn('activity', icon('clock') + '<span>Activity</span>', 'nav', 'aria-label="Activity"') +
      (data.master ? btn('admin', icon('settings') + '<span>Admin</span>', 'nav', 'aria-label="Admin"') : '')
    : '<a class="pill" href="/web/">Sign in</a>';
}
function show(html, page) {
  state = page;
  main.innerHTML = html;
  main.focus({ preventScroll: true });
  window.scrollTo(0, 0);
}
function service(k) {
  return `<button class="service" data-do="service:${k}"><span class="icon">${icon(k)}</span><span class="label"><strong>${name(k)}</strong><small>${escape(items[k][1])}</small></span>${chip(isActive(k))}${icon('arrow', 'arrow')}</button>`;
}
function tabs() {
  $('tabs').innerHTML = groups
    .map(([title], i) => `<button data-do="tab:${i}" aria-pressed="${tab === i}">${title}</button>`)
    .join('');
  $('list').innerHTML = groups[tab][1].map(service).join('');
}
function home() {
  show(
    `<button class="hero" data-do="travel">${chip(groups[0][1].some(isActive), 'Explore travel')}<strong>Q Travel</strong><span class="copy">Plan your trip, find flights and discover places to stay.</span><span class="go">${isActive('planner') ? 'Plan a trip' : 'Explore Q Travel'} ${icon('go')}</span></button>
 <section class="duo" aria-label="Featured services">
 <button class="exchange" data-do="service:exchange"><h2>Partner exchange</h2>${chip(isActive('exchange'))}</button>
 <button class="card" data-do="cards"><h2>Q Card</h2>${chip(isActive('virtual') || isActive('physical'))}</button></section>
 <h2 id="explore">Explore services</h2><div id="tabs" class="tabs" role="group" aria-label="Service type"></div><div id="list" class="services"></div>
 <footer>${Object.keys(items).some(isActive) ? 'Partner availability and eligibility may vary.' : 'Coming soon · No bookings, charges or applications are open.'}<br>LEMMIQ · V6.0</footer>`,
    'home',
  );
  tabs();
}
function choose(k) {
  const item = items[k],
    f = data.services[k];
  if (!item) return;
  if (!f.active)
    return modal(
      item[0],
      chip(false) +
        '<p>' +
        escape(item[2]) +
        '</p><small>This service opens after approval and setup. No action or payment is required.</small>' +
        btn('close', 'Got it', 'btn block'),
    );
  if (!token)
    return modal(
      item[0],
      '<p>Sign in to use this service.</p><a class="link block" href="/web/">Sign in to LEMMIQ</a>',
    );
  if (k === 'planner') return planner();
  if (k === 'tickets' && f.provider === 'Ticketmaster') return events();
  const cash = k === 'payout',
    amount = k === 'exchange' || cash;
  const available = cash ? data.earnings : data.rewards,
    limit = cash ? data.aud_limit : data.q_limit;
  const credit = (x) => (cash ? money(x) : num(x) + ' Q');
  const info = amount
    ? `<div class="panel">Confirmed balance <strong>${credit(available)}</strong><small>Daily limit ${credit(limit)} · resets at 00:00 UTC</small></div>`
    : '';
  const form = amount
    ? field(
        cash ? 'Amount in AUD' : 'Whole reward Q',
        'units',
        'number',
        `min="${cash ? 0.01 : 1}" max="${Math.min(limit, available) / (cash ? 100 : 1)}" step="${cash ? 0.01 : 1}"`,
      )
    : '';
  modal(
    item[0],
    `<p>${escape(item[2])}</p>${info}${amount && available < 1 ? '<small>No eligible balance available yet.</small>' : `<small>Continue to ${escape(f.provider)}. Your account password and Q Vault stay in LEMMIQ.</small><form data-form="review:${k}">${form}${submit('Review and continue')}</form>`}`,
  );
}
function review(k, values) {
  const units = k === 'payout' ? Math.round(Number(values.units) * 100) : Number(values.units || 0);
  const amount = units ? (k === 'exchange' ? num(units) + ' reward Q' : money(units)) : '';
  const provider = escape(data.services[k].provider);
  const msg = units
    ? `Reserve <b>${amount}</b> for ${provider}? The hold remains until the partner confirms the outcome.`
    : `Open a session with <b>${provider}</b>? Check fees, availability and terms there before confirming.`;
  const id = Array.from(crypto.getRandomValues(new Uint8Array(16)), (x) =>
    x.toString(16).padStart(2, '0'),
  ).join('');
  modal(
    items[k][0],
    `<p>${msg}</p><small>A unique reference goes to the partner. Check progress in Activity.</small>${btn('open:' + k + ':' + units + ':' + id, 'Confirm and continue', 'btn block')}`,
  );
}
function external(url, label) {
  if (!url.startsWith('https://')) return '';
  return `<a class="link block" target="${native ? '_self' : '_blank'}" href="${escape(url)}" rel="noopener noreferrer" referrerpolicy="no-referrer">${escape(label)} ${icon('go')}</a>`;
}
async function openPartner(k, units, id) {
  const result = await api('open/' + k, 'POST', {
    request_id: id,
    revision: data.revision,
    confirmed: true,
    units: Number(units),
  });
  const url = result.url ? new URL(result.url) : null;
  modal(
    items[k][0],
    url?.protocol === 'https:'
      ? `<p>Finish on <b>${escape(url.hostname)}</b>. Check the final price and terms on the provider’s site.</p>${external(url.href, 'Open ' + result.receipt.partner)}`
      : '<p>Check Activity for the latest status. Avoid submitting again. Contact support with your reference if needed.</p>' +
          btn('activity', 'Check activity', 'btn block'),
  );
}
function planner() {
  show(
    heading('Q Travel') +
      `<div class="panel"><h2>Plan a trip</h2><p>Divide a budget, save a daily plan and review travel options. No booking is made.</p><form data-form="plan"><div class="formgrid">
 ${field('From', 'origin', 'text', 'placeholder="Sydney" maxlength="60" minlength="2"')}
 ${field('To', 'destination', 'text', 'placeholder="Tokyo" maxlength="60" minlength="2"')}
 ${field('Depart', 'depart', 'date')}${field('Return', 'back', 'date')}
 ${field('Travellers', 'people', 'number', 'min="1" max="20" value="2"')}
 ${field('Total budget (AUD)', 'budget', 'number', 'min="1" max="1000000" placeholder="2500"')}
 <label class="full">Trip style<select name="focus">${['Culture', 'Food', 'Nature', 'Relaxation', 'Family'].map((t) => '<option>' + t + '</option>').join('')}</select></label></div>
 <small>Plans are saved to your LEMMIQ account. Leave personal documents and payment details out.</small>${submit('Create itinerary')}</form></div>` +
      saved(),
    'plan',
  );
}
function saved() {
  return data.trips?.length
    ? `<h2 class="group">Saved trips</h2><div class="cards">${data.trips.map((x) => btn('trip:' + x.id, `<b>${escape(x.origin)} → ${escape(x.destination)}</b><small>${x.depart} – ${x.back} · ${x.people} travellers</small>`, '')).join('')}</div>`
    : '';
}
function trip(id) {
  const t = (activeTrip = data.trips.find((x) => x.id === id));
  if (!t) return home();
  show(
    heading(escape(t.destination)) +
      `<p>From ${escape(t.origin)} · ${t.people} travellers · ${t.depart} – ${t.back}</p><section class="panel"><h2>Budget · ${money(t.budget * 100)}</h2><small>Suggested split for the whole group. Actual prices may differ.</small>${Object.entries(
        t.split,
      )
        .map(
          ([label, value]) =>
            `<div class="row"><span>${escape(label)}</span><b>${money(value * 100)}</b></div>`,
        )
        .join('')}</section>
 <section class="panel"><h2>${escape(t.focus)} itinerary</h2>${t.days.map((day) => `<div class="row"><div><strong>${day.date}</strong><small>${escape(day.idea)}</small></div></div>`).join('')}
 ${t.suggestion ? '<h3>Ideas from Q</h3><p class="pre">' + escape(t.suggestion) + '</p><small>Check opening hours and availability before booking.</small>' : ''}
 ${data.ai && isActive('planner') ? btn('ideas', 'Ask Q for local ideas', 'pill block') : ''}</section>
 <div class="services">${groups[0][1].slice(1).map(service).join('')}</div><div class="inline">${btn('activity', 'All my trips')}${btn('delete', 'Delete plan', 'pill danger')}</div>`,
    'trip',
  );
}
function events() {
  show(
    heading('Q Tickets') +
      `<div class="panel"><h2>Events in Australia</h2><form data-form="events">${field('City to share with Ticketmaster', 'city', 'text', 'maxlength="60" placeholder="Sydney"')}${submit('Search events')}</form></div><div id="results" class="cards"></div>`,
    'events',
  );
}
function orders(d, op = false) {
  const names = {
    creating: 'Opening session',
    pending: 'Awaiting partner',
    opened: 'Checkout link created',
    approved: 'Issuer approved',
    completed: 'Completed',
    cancelled: 'Cancelled',
    rejected: 'Declined',
    failed: 'Unsuccessful',
    refund_requested: 'Refund requested',
    refunded: 'Refunded',
  };
  return (
    (d.orders.length
      ? d.orders
          .map((o) => {
            const refundable =
              op && o.status === 'completed' && !['payout', 'virtual', 'physical'].includes(o.kind);
            return `<article class="panel"><div class="title"><b>${name(o.kind)} · ${escape(o.partner)}</b><span class="chip">${escape(names[o.status] || o.status)}</span></div>
  <small>${date(o.created)} · ${escape(o.ref)}</small>${o.units ? `<strong>${o.kind === 'payout' ? money(o.units) : num(o.units) + ' reward Q'}</strong>` : ''}
  ${o.amount && o.kind !== 'payout' ? `<p>${money(o.amount)} · ${o.rewards} Q · ${money(o.earnings)} earnings</p>` : ''}
  ${o.status === 'opened' ? '<p>Check your booking directly with the travel provider.</p>' : ''}
  ${refundable ? btn('refund:' + o.ref, 'Request full refund', 'pill danger') : ''}</article>`;
          })
          .join('')
      : '<p>No service requests yet.</p>') +
    (d.more ? btn('older:' + d.orders.at(-1).ref, 'Older requests') : '')
  );
}
function activity() {
  show(
    heading('My activity') +
      saved() +
      (data.rewards || data.earnings || isActive('exchange') || isActive('payout')
        ? `<section class="panel"><h2>Partner benefits</h2><div class="row">Available rewards<b>${num(data.rewards)} Q</b></div><div class="row">Cleared earnings<b>${money(data.earnings)}</b></div><small>Partner rewards are tracked separately from Q packages and Q Predict.</small></section>`
        : '') +
      `<h2 class="group">Requests</h2>${orders(data)}${btn('activity', 'Refresh activity')}`,
    'activity',
  );
}
async function controls(before = '') {
  if (!data.master) return home();
  admin = await api('admin' + (before ? '?before=' + encodeURIComponent(before) : ''));
  const t = admin.terms;
  const control = (k) => {
    const item = admin.ready[k],
      blocked = item.blocked;
    const label =
      blocked || (k === 'planner' ? 'Ready · saved itineraries' : escape(item.provider) + ' · ready');
    return `<label class="control"><div><strong>${name(k)}</strong><small>${escape(label)}</small></div><input type="checkbox" role="switch" name="${k}" ${t.enabled[k] && !blocked ? 'checked' : ''} ${blocked ? 'disabled' : ''}></label>`;
  };
  const limits = (label, k, v, max, step = 1) =>
    field(label, k, 'number', `value="${v}" min="0" max="${max}" step="${step}"`);
  show(
    heading('Service controls') +
      `<p>Master Admin · V6.3 · Revision ${admin.revision}</p>
 <form data-form="admin"><section class="panel"><h2>Public availability</h2><p>Disabled services show “Coming soon”. Provider services require approval and server configuration. A change applies to all members when saved.</p>
 <details><summary>How to activate services</summary><p>The trip planner can open on its own. For other services, secure the partner’s approval and have the server integration configured and tested. Keep all keys and identity documents outside this panel.</p><p>Confirm the provider shown here, set any required limits, then switch on only the approved service. Add a reason and review the changes. Turning it off later blocks new requests. Existing requests still need reconciliation with the partner.</p></details>
 ${groups.map(([title, ks]) => `<h3 class="group">${title}</h3><div class="grid">${ks.map(control).join('')}</div>`).join('')}</section>
 <section class="panel"><h2>Partner rewards & limits</h2><p>For verified partner orders only. Limits reset each day at 00:00 UTC. Save a positive limit first to unlock its switch.</p><div class="formgrid">
 ${limits('Reward Q per A$100 spent', 'rewards_per_100', t.rewards_per_100, 1000)}
 ${limits('Daily reward Q per member', 'daily_reward_limit', t.daily_reward_limit, 1000000)}
 ${limits('Daily AUD payout per member', 'daily_payout_cents', (t.daily_payout_cents / 100).toFixed(2), 10000, 0.01)}
 </div><small>These settings leave Q Vault pricing, existing Q Economy wallets and Q Predict unchanged.</small></section>
 <div class="panel">${reasons}${submit('Review changes')}</div></form>
 <h2 class="group" id="receipts">Service report</h2><small>Newest 50 requests per page. A checkout link alone never proves payment.</small>${orders(admin, true)}
 <h2 class="group">Recent changes</h2>
 ${
   admin.audit
     .map((x) => {
       const d = x.detail,
         changes = d.after
           ? Object.keys(items)
               .filter((k) => d.before.enabled[k] !== d.after.enabled[k])
               .map((k) => name(k) + (d.after.enabled[k] ? ' on' : ' off'))
               .concat(
                 ['rewards_per_100', 'daily_reward_limit', 'daily_payout_cents']
                   .filter((k) => d.after[k] !== d.before[k])
                   .map((k) => k.replaceAll('_', ' ') + ' ' + d.before[k] + ' → ' + d.after[k]),
               )
               .join(', ')
           : escape(d.reference);
       return `<div class="panel"><strong>${escape(x.action)} · #${x.actor}</strong><p>${escape(x.reason)}</p><small>${changes}</small><small>${date(x.at)}</small></div>`;
     })
     .join('') || '<p>No admin changes yet.</p>'
 }`,
    'admin',
  );
  if (before) $('receipts').scrollIntoView();
}
let pending;
function reviewSettings(v) {
  const t = admin.terms,
    enabled = Object.fromEntries(Object.keys(items).map((k) => [k, v[k] === 'on']));
  const terms = {
    enabled,
    rewards_per_100: Number(v.rewards_per_100),
    daily_reward_limit: Number(v.daily_reward_limit),
    daily_payout_cents: Math.round(Number(v.daily_payout_cents) * 100),
  };
  const diff = Object.keys(items)
    .filter((k) => enabled[k] !== t.enabled[k])
    .map((k) => name(k) + ' · ' + (enabled[k] ? 'On' : 'Coming soon'));
  for (const [k, title] of Object.entries({
    rewards_per_100: 'Q per A$100',
    daily_reward_limit: 'Daily Q limit',
    daily_payout_cents: 'Daily AUD limit',
  })) {
    const fmt = (x) => (k === 'daily_payout_cents' ? money(x) : num(x));
    if (terms[k] !== t[k]) diff.push(title + ' · ' + fmt(t[k]) + ' → ' + fmt(terms[k]));
  }
  if (!diff.length) return notice('No settings changed.');
  pending = { terms, revision: admin.revision, reason: v.reason.trim() };
  modal(
    'Apply to all members?',
    `<p>${diff.join('<br>')}</p><small>${escape(pending.reason)}</small>${btn('save', 'Confirm changes', 'btn block')}`,
  );
}
async function action(id, v) {
  const [cmd, a, b, c] = id.split(':');
  if (cmd === 'close') return sheet.close();
  if (cmd === 'home') {
    sheet.close();
    if (location.hash) history.replaceState(null, '', location.pathname + location.search);
    await refresh();
    return home();
  }
  if (cmd === 'travel' && isActive('planner')) return choose('planner');
  if (['tab', 'travel', 'cards'].includes(cmd)) {
    tab = cmd === 'travel' ? 0 : cmd === 'cards' ? 3 : Number(a);
    tabs();
    if (cmd !== 'tab') $('explore').scrollIntoView({ behavior: 'smooth' });
    return;
  }
  if (cmd === 'service') return choose(a);
  if (cmd === 'review') return review(a, v);
  if (cmd === 'open') return openPartner(a, b, c);
  if (cmd === 'activity') {
    sheet.close();
    await refresh();
    return activity();
  }
  if (cmd === 'admin') {
    if (v) return reviewSettings(v);
    return controls();
  }
  if (cmd === 'save') {
    await api('admin', 'PUT', pending);
    sheet.close();
    pending = null;
    await refresh();
    await controls();
    return notice('V6 settings saved.');
  }
  if (cmd === 'plan') {
    const created = await api('trips', 'POST', { ...v, budget: Number(v.budget), people: Number(v.people) });
    await refresh();
    return trip(created.id);
  }
  if (cmd === 'trip') return trip(a);
  if (cmd === 'ideas')
    return modal(
      'Ask Q for suggestions?',
      '<p>Share the destination, trip length, budget, group size and trip style with our AI provider. Your home city, dates, conversations and vault stay out of the request.</p>' +
        btn('ask', 'Share and ask Q', 'btn block'),
    );
  if (cmd === 'ask') {
    await api('trips/' + activeTrip.id + '/ideas', 'POST', { consent: true });
    sheet.close();
    await refresh();
    return trip(activeTrip.id);
  }
  if (cmd === 'delete')
    return modal(
      'Remove this trip?',
      `<p>Your saved plan and suggestions will be deleted. Partner bookings are unaffected.</p>${btn('remove', 'Delete itinerary', 'btn block')}`,
    );
  if (cmd === 'remove') {
    await api('trips/' + activeTrip.id, 'DELETE');
    sheet.close();
    activeTrip = null;
    await refresh();
    return activity();
  }
  if (cmd === 'events') {
    const results = await api('tickets?city=' + encodeURIComponent(v.city));
    $('results').innerHTML =
      results
        .map(
          (e) =>
            `<article class="panel"><strong>${escape(e.title)}</strong><small>${escape(e.day)}</small>${external(e.url, 'Ticketmaster')}</article>`,
        )
        .join('') || '<p>No events found in this city.</p>';
  }
  if (cmd === 'older') {
    if (state === 'admin') return controls(a);
    Object.assign(data, await api('activity?before=' + encodeURIComponent(a)));
    return activity();
  }
  if (cmd === 'refund')
    return modal(
      'Request full refund?',
      `<p>Ask the provider to reverse this transaction. Rewards are adjusted only after confirmation.</p><small>${escape(a)}</small><form data-form="reverse:${a}">${reasons}${submit('Send refund request')}</form>`,
    );
  if (cmd === 'reverse') {
    const d = await api('admin/refunds/' + a, 'POST', v);
    sheet.close();
    await controls();
    notice(
      d.accepted
        ? 'Requested. Awaiting provider confirmation.'
        : 'Delivery uncertain. Reconcile with the provider.',
    );
  }
}
async function run(el, act, values) {
  if (busy) return;
  busy = true;
  const prev = el?.innerHTML;
  try {
    if (el) {
      el.disabled = true;
      if (values || ['ask', 'open', 'save'].includes(act.split(':')[0])) el.textContent = 'Please wait…';
    }
    await action(act, values);
  } catch (e) {
    if (sheet.open) sheet.close();
    notice(e.message);
    if (!token && !main.childElementCount) {
      if (native) main.textContent = 'Reopen Q Services after signing in.';
      else await start();
    }
  } finally {
    if (el && el.isConnected) {
      el.disabled = false;
      el.innerHTML = prev;
    }
    busy = false;
  }
}
document.addEventListener('click', (e) => {
  const el = e.target.closest('[data-do]');
  if (el) run(el, el.dataset.do);
});
document.addEventListener('submit', (e) => {
  e.preventDefault();
  run(e.submitter, e.target.dataset.form, Object.fromEntries(new FormData(e.target)));
});
$('close').onclick = () => sheet.close();
async function start() {
  theme();
  try {
    await refresh();
    if (location.hash === '#admin' && data.master) await controls();
    else home();
    if (new URLSearchParams(location.search).has('return'))
      notice('Check the booking outcome with the travel provider.');
  } catch (e) {
    if (!native && !token && localStorage.getItem('lemmiq_token')) {
      await refresh()
        .then(home)
        .catch(() => {});
      notice(e.message);
      return;
    }
    main.innerHTML =
      '<p>Q Services is temporarily unavailable. Please reopen it from LEMMIQ.</p><a class="pill" href="/web/">Return to LEMMIQ</a>';
  }
}
if (native) {
  $('exit').href = 'https://life-exit.invalid/';
  window.addEventListener('message', (e) => {
    if (!token && e.source === null && e.data?.startsWith?.('LEMMIQ6:')) {
      token = e.data.slice(8);
      start();
    }
  });
} else {
  window.addEventListener('storage', (e) => {
    if (e.key === 'lemmiq_token' || e.key === null) location.reload();
  });
  window.addEventListener('pageshow', (e) => {
    if (e.persisted) location.reload();
  });
  start();
}
