'use strict';
const el = (id) => document.getElementById(id),
  V = CryptoVault,
  main = el('main'),
  modal = el('modal');
const escapeText = (value) =>
  String(value ?? '').replace(
    /[&<>"']/g,
    (c) => ({ '&': '&amp;', '<': '&lt;', '>': '&gt;', '"': '&quot;', "'": '&#39;' })[c],
  );
const esc = escapeText,
  when = (t) =>
    new Date(t * 1000).toLocaleString([], {
      day: 'numeric',
      month: 'short',
      hour: '2-digit',
      minute: '2-digit',
    });
const qs = new URLSearchParams(location.search),
  native = qs.has('native');
const direct = Number(qs.get('chat')) || null;
let invite = location.hash.match(/^#join=([a-zA-Z0-9_-]{25,90})$/)?.[1] || '';
if (invite) {
  sessionStorage.setItem('q5.join', invite);
  history.replaceState(null, '', location.pathname + location.search);
}
invite = invite || sessionStorage.getItem('q5.join') || '';
let token = native ? '' : localStorage.getItem('lemmiq_token'),
  me,
  pref,
  chats = [],
  rooms = [],
  selected = null;
let features = { browser: false, vault: false };
let before = 0,
  feedVersion = 0,
  poll,
  alertTimer,
  lastActive = Date.now(),
  generation = 0,
  objectURL,
  sessionCall,
  activePage = 'home',
  autoLock = null;
const icons = {
  globe: 'M22 12a10 10 0 1 1-20 0 10 10 0 1 1 20 0M2 12h20M12 2c-6 5-6 15 0 20 6-5 6-15 0-20Z',
  shield: 'M12 2 3 6v5c0 5 4 9 9 11 5-2 9-6 9-11V6L12 2ZM8 12l3 3 5-6',
  vault: 'M6 10V8a6 6 0 0 1 12 0v2M5 10h14v11H5zM12 14v3',
  room: 'M5 4h14a2 2 0 0 1 2 2v10a2 2 0 0 1-2 2h-9l-6 4v-4H3V6a2 2 0 0 1 2-2Zm3 7h.1m4 0h.1m4 0h.1',
  mail: 'M3 5h18v14H3zM3 6l9 7 9-7',
  control: 'M3 6h6m4 0h8M3 12h12m4 0h2M3 18h3m4 0h11M9 4v4m6 2v4m-6 2v4',
  device: 'M4 3h11v14H2V3h2M8 17v4M4 21h8m4-12h6v12h-6z',
  scan: 'M9 3H3v6m12-6h6v6M3 15v6h6m6 0h6v-6M8 12l3 3 5-6',
  link: 'M10 13a5 5 0 0 0 7 0l3-3a5 5 0 0 0-7-7l-2 2M14 11a5 5 0 0 0-7 0l-3 3a5 5 0 0 0 7 7l2-2',
};
function icon(i) {
  return (
    '<svg aria-hidden="true" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="1.7" stroke-linecap="round" stroke-linejoin="round"><path d="' +
    icons[i] +
    '"/></svg>'
  );
}
function toast(text) {
  const t = el('toast');
  clearTimeout(alertTimer);
  if (modal.open) {
    const p = el('err');
    if (p) {
      p.textContent = text;
      return;
    }
  }
  t.textContent = text;
  t.hidden = false;
  alertTimer = setTimeout(() => (t.hidden = true), 4800);
}
async function action(fn, b) {
  if (b?.disabled) return;
  if (b) b.disabled = true;
  try {
    await fn();
  } catch (e) {
    toast(e.message || 'Try again');
  } finally {
    if (b) b.disabled = false;
  }
}
function on(id, fn) {
  const b = el(id);
  if (b) b.onclick = () => action(fn, b);
}
function many(attr, fn) {
  document
    .querySelectorAll('[data-' + attr + ']')
    .forEach((b) => (b.onclick = () => action(() => fn(b.dataset[attr]), b)));
}
const btn = (id, label, cls = '') =>
  '<button id="' + id + '" type="button" class="' + cls + '">' + esc(label) + '</button>';
const input = (id, label, placeholder = '', type = 'text') =>
  '<label>' +
  esc(label) +
  '<input id="' +
  id +
  '" type="' +
  type +
  '" autocomplete="off" spellcheck="false" placeholder="' +
  esc(placeholder) +
  '"></label>';
const field = (id, heading, text = '') =>
  '<label>' +
  heading +
  '<textarea rows="3" id="' +
  id +
  '" spellcheck="false">' +
  esc(text) +
  '</textarea></label>';
const check = (id, name, detail, v) =>
  '<label class="switch"><span><strong>' +
  esc(name) +
  '</strong><small>' +
  esc(detail) +
  '</small></span><input id="' +
  id +
  '" type="checkbox" ' +
  (v ? 'checked' : '') +
  '></label>';
const pick = (id, label, list, value) =>
  '<label>' +
  label +
  '<select id="' +
  id +
  '">' +
  list
    .map(
      ([v, t]) =>
        '<option value="' + esc(v) + '" ' + (v === value ? 'selected' : '') + '>' + esc(t) + '</option>',
    )
    .join('') +
  '</select></label>';
const card = (id, i, title, desc) =>
  '<button class="card" id="' +
  id +
  '"><span class="ico">' +
  icon(i) +
  '</span><span>' +
  esc(title) +
  '<small>' +
  esc(desc) +
  '</small></span><span>›</span></button>';
function closeModal() {
  delete modal.dataset.mid;
  delete modal.dataset.expiry;
  if (objectURL) URL.revokeObjectURL(objectURL);
  objectURL = null;
  modal.close();
  modal.replaceChildren();
}
function dialog(title, body) {
  closeModal();
  modal.innerHTML =
    btn('close', '×', 'close') +
    '<h2>' +
    esc(title) +
    '</h2>' +
    body +
    '<p id="err" role="alert" class="warn"></p>';
  on('close', closeModal);
  modal.showModal();
}
modal.oncancel = (e) => {
  e.preventDefault();
  closeModal();
};
function page(name, title, info, body, back = home) {
  closeModal();
  clearTimeout(poll);
  generation++;
  selected = null;
  activePage = name;
  el('lock').hidden = !V.isOpen();
  main.innerHTML =
    (name === 'home'
      ? ''
      : '<div class="nav">' + btn('back', '‹  Back', 'flat') + '<span class="tag">Q Shield</span></div>') +
    (title ? '<h1>' + esc(title) + '</h1><p>' + esc(info) + '</p>' : '') +
    body;
  on('back', back);
  window.scrollTo(0, 0);
}
async function api(path, body, method = '', raw = false) {
  if (!token) throw Error('Sign into LEMMIQ first.');
  let res;
  try {
    res = await fetch((raw ? '' : '/v5/shield') + path, {
      method: method || (body ? 'POST' : 'GET'),
      cache: 'no-store',
      redirect: 'error',
      headers: { Authorization: 'Bearer ' + token, ...(body ? { 'Content-Type': 'application/json' } : {}) },
      body: body ? JSON.stringify(body) : undefined,
    });
  } catch {
    throw Error('Connection unavailable. Check your network and try again.');
  }
  if (res.status === 401) {
    signIn();
    throw Error('Sign in again to continue.');
  }
  if (!res.ok) {
    const err = await res.json().catch(() => null);
    throw Error(
      typeof err?.detail === 'string'
        ? err.detail
        : 'Please check your input. Only letters, numbers, spaces and simple punctuation are allowed for names.',
    );
  }
  return res.json();
}
function signIn() {
  token = '';
  V.lock();
  endCall();
  page(
    'home',
    'Q Shield',
    'Sign in to LEMMIQ and choose More → Q Shield to open your privacy centre.',
    '<section class="hero"><div class="row"><div><div class="kicker">Q Vault</div><h2>Keep a private copy</h2></div>' +
      icon('vault') +
      '</div><p>Vault access, encrypted sync and recovery are free.</p><div id="publicOffer" aria-live="polite"></div></section>' +
      '<div class="pane"><a href="/web/">Open messenger →</a><p>Keep your vault passphrase safe. LEMMIQ cannot recover it for you.</p></div>',
  );
  if (!native) showPublicOffer(el('publicOffer'));
}
async function showPublicOffer(target) {
  try {
    const r = await fetch('/v5/shield/backup-offer', {
      credentials: 'omit',
      cache: 'no-store',
      redirect: 'error',
      referrerPolicy: 'no-referrer',
    });
    if (!r.ok) return;
    const offer = await r.json();
    if (!target.isConnected || !Number.isSafeInteger(offer.fee_micros) || !Number.isSafeInteger(offer.days))
      return;
    if (!offer.available) {
      target.textContent = 'New extra backups are paused.';
      return;
    }
    const heading = document.createElement('h2'),
      details = document.createElement('p');
    heading.textContent = offer.fee_micros
      ? amountQ(offer.fee_micros) + ' per extra backup'
      : 'Extra backups are free';
    details.textContent =
      'Each optional encrypted copy lasts ' +
      offer.days +
      ' days.' +
      (offer.fee_micros ? ' Pay once from Q Economy after confirmation.' : '') +
      ' No automatic renewal.';
    target.replaceChildren(heading, details);
  } catch {
    /* Account access must keep working when the price cannot load. */
  }
}
async function start(t) {
  token = t;
  if (!token) return signIn();
  try {
    me = await api('/me', null, 'GET', true);
    pref = await api('/settings');
    features = await api('/features');
    rooms = await api('/rooms');
    if (location.hash === '#vault') await gate(vault);
    else if (location.hash === '#email') await gate(mail);
    else home();
  } catch (e) {
    if (token) {
      page('home', 'Q Shield unavailable', e.message, btn('retry', 'Try again'));
      on('retry', () => start(token));
    }
  }
}
function home() {
  const open = V.isOpen(),
    active = rooms.filter((r) => r.state === 'active').length,
    pending = rooms.filter((r) => ['invited', 'approve'].includes(r.state)).length;
  page(
    'home',
    '',
    '',
    '<section class="hero"><div class="row"><div><div class="kicker">Your privacy centre</div><h1>Q Shield</h1><p>' +
      (open ? 'Vault unlocked on this device.' : 'Your vault is locked. You choose what Q can use.') +
      '</p></div>' +
      icon('shield') +
      '</div>' +
      btn('key', open ? 'Open vault' : 'Unlock or set up vault', 'primary') +
      '</section>' +
      (invite || direct
        ? '<div class="pane"><h2>' +
          (invite ? 'You have an invitation' : 'Start a private conversation') +
          '</h2><p>Your regular chat and history stay separate.</p><br>' +
          btn('focus', invite ? 'Join with a private name' : 'Create a private chat', 'alt') +
          '</div>'
        : '') +
      '<div class="grid">' +
      (features.browser
        ? card('browser', 'globe', 'Private browser', 'Review links and remove tracking tags')
        : '') +
      card('rooms', 'room', 'Private chats', active + ' active · ' + pending + ' requests') +
      card('make', 'link', 'Temporary identity', 'Create a one-use invitation or QR code') +
      card('files', 'vault', 'Personal vault', 'Notes, details and secure shares') +
      card(
        'ai',
        'control',
        'Q permissions',
        pref.chat_ai ? 'Choose which chats Q can use' : 'Chat access is off',
      ) +
      card('mail', 'mail', 'Private email', 'Manage aliases for websites') +
      card('scan', 'scan', 'Safe Send', 'Check and mask text on this device') +
      card('devices', 'device', 'Connected devices', 'Review sessions and revoke access') +
      card('info', 'shield', 'Protection details', 'What stays private and what is visible') +
      '</div>',
  );
  on('key', () => gate(vault));
  on('files', () => gate(vault));
  on('browser', async () => {
    V.lock();
    el('lock').hidden = true;
    const current = generation;
    features = await api('/features');
    if (generation !== current) return;
    if (!features.browser) {
      home();
      toast('Private browsing is paused.');
      return;
    }
    privateBrowser();
  });
  on('rooms', () => gate(listRooms));
  on('focus', () => gate(() => identity(invite ? 'join' : 'direct')));
  on('make', () => gate(() => identity('new')));
  on('ai', permissions);
  on('mail', () => gate(mail));
  on('scan', safeSend);
  on('devices', devices);
  on('info', () =>
    dialog(
      'Protection details',
      '<p>Standard chats are cloud synced and can be read by the LEMMIQ server. Private chats encrypt text, files and call secrets on your device. Verify safety numbers before sending.</p><p>Participants, selected private names, dates, item types, access times and approximate sizes are visible to the service. Users can save what they see. Deleting access cannot recall copies or stop an active call.</p><p>Keep your vault phrase safe. Room keys do not rotate after each message. This build has not been independently audited.</p>',
    ),
  );
}
async function gate(next) {
  if (V.isOpen()) return next();
  const existing = await V.source(me.id, api);
  page(
    'unlock',
    existing ? 'Unlock your vault' : 'Set up your vault',
    existing
      ? 'Enter your separate vault passphrase.'
      : 'Use 16+ characters. We cannot recover this phrase. This public beta awaits independent review. Keep high-risk secrets out of the vault.',
    '<form id="open" class="pane">' +
      input('pass', 'Vault passphrase', '', 'password') +
      (existing
        ? ''
        : input('repeat', 'Confirm passphrase', '', 'password') +
          (features.vault
            ? check(
                'sync',
                'Encrypted sync',
                'Share this encrypted vault with your other devices. Without sync, clearing app data loses local keys.',
                false,
              )
            : '<p>Encrypted sync is paused. This vault will be local.</p>')) +
      '<button class="primary full" id="ok">' +
      (existing ? 'Unlock' : 'Create vault') +
      '</button></form>',
  );
  el('pass').autocomplete = existing ? 'current-password' : 'new-password';
  el('open').onsubmit = (e) => {
    e.preventDefault();
    action(async () => {
      let pass = el('pass').value;
      if (!existing && (pass.length < 16 || pass !== el('repeat').value))
        throw Error('Use 16+ characters and matching passphrases.');
      const sync = el('sync')?.checked;
      el('pass').value = '';
      if (el('repeat')) el('repeat').value = '';
      await V.unlock(pass, api);
      pass = '';
      lastActive = Date.now();
      el('lock').hidden = false;
      if (sync) await save(true);
      await next();
    }, el('ok'));
  };
}
async function save(sync = false) {
  try {
    await V.write(api, sync);
  } catch (e) {
    lock();
    throw e;
  }
}
function lock() {
  generation++;
  V.lock();
  endCall();
  if (token && me && pref) home();
  else signIn();
}
on('lock', lock);
function vault() {
  const box = V.ready();
  page(
    'vault',
    'Personal vault',
    V.revision()
      ? 'Encrypted sync is on. Changes use revision checks.'
      : 'Stored on this device. Clearing site or app data will remove these keys.',
    '<div class="pane"><div class="row">' +
      btn('add', 'Add item', 'primary') +
      (!V.revision() && features.vault ? btn('syncOn', 'Enable free sync') : '') +
      '</div>' +
      btn('backups', 'Extra backups · 30 days', 'full') +
      (features.vault ? '' : '<small>Cloud changes are paused. You can still open saved copies.</small>') +
      '</div>' +
      '<h2>Saved items</h2><div class="pane">' +
      (box.items
        .map(
          (x, i) =>
            '<div class="line"><span><strong>' +
            esc(x.label) +
            '</strong><small>' +
            esc(x.kind) +
            '</small></span><button data-view="' +
            i +
            '">View</button><button data-share="' +
            i +
            '">Share</button></div>',
        )
        .join('') || '<p>Add an address, private note or a small file to get started.</p>') +
      '</div>' +
      '<h2>Sharing activity</h2><p>Open a private chat to review timestamps, one-time views or revoke an item.</p><br>' +
      btn('roomList', 'View private chats'),
  );
  on('roomList', listRooms);
  on('backups', backups);
  on('syncOn', async () => {
    if (
      confirm(
        'Sync the latest encrypted vault to your LEMMIQ account for free? Your passphrase stays on this device.',
      )
    ) {
      await save(true);
      vault();
    }
  });
  on('add', () => {
    dialog(
      'New vault item',
      pick(
        'kind',
        'Category',
        [
          'Address',
          'Contact',
          'Personal identity',
          'Business identity',
          'Emergency contact',
          'Website login',
          'Secure note',
          'Document',
        ].map((x) => [x, x]),
      ) +
        input('label', 'Item name', 'Home address') +
        field('value', 'Details') +
        '<label>Optional file · up to 2 MB<input id="file" type="file"></label>' +
        btn('store', 'Save encrypted item', 'primary full'),
    );
    on('store', async () => {
      const label = el('label').value.trim().slice(0, 72),
        value = el('value').value.trim(),
        kind = el('kind').value;
      const file = await selectedFile();
      if (!label || (!value && !file) || value.length > 12000)
        throw Error('Enter a name and up to 12,000 characters or a file.');
      V.ready().items.push({ label, value, kind, file });
      await save();
      vault();
    });
  });
  many('view', (i) => {
    const x = box.items[i];
    showItem(x, true);
    on('remove', async () => {
      if (confirm('Delete this vault item? Existing shares remain separate.')) {
        box.items.splice(+i, 1);
        await save();
        vault();
      }
    });
  });
  many('share', async (i) => {
    rooms = await api('/rooms');
    const list = rooms.filter((r) => r.state === 'active' && box.pins[r.id]);
    if (!list.length) {
      dialog(
        'Verify a chat first',
        '<p>Start a private chat and compare safety numbers before sharing.</p><br>' +
          btn('startChat', 'Private chats'),
      );
      on('startChat', listRooms);
      return;
    }
    dialog(
      'Share ' + box.items[i].label,
      pick(
        'recipient',
        'Verified room',
        list.map((r) => [r.id, r.peer + ' · ' + r.id.slice(0, 6)]),
      ) +
        shareOptions() +
        btn('sendCard', 'Send secure card', 'primary full'),
    );
    on('sendCard', async () => {
      const r = list.find((x) => x.id === el('recipient').value);
      await shareItem(r, box.items[i]);
      openRoom(r);
    });
  });
}
const amountQ = (n) => (n / 1e6).toLocaleString(undefined, { maximumFractionDigits: 6 }) + ' Q';
async function backups() {
  const current = generation;
  const quote = await api('/backups');
  if (current !== generation || !V.isOpen()) return;
  features = quote;
  const enabled = quote.vault && quote.backups;
  const full = quote.copies.length >= quote.limit;
  const fee = quote.fee_micros;
  page(
    'backups',
    'Extra backups',
    'Each encrypted copy lasts 30 days. Your current vault and encrypted sync stay free.',
    '<div class="pane"><div class="row"><div><small>Q Economy balance</small><h2>' +
      amountQ(quote.balance_micros) +
      '</h2></div><div><small>Per copy</small><h2>' +
      amountQ(fee) +
      '</h2></div></div>' +
      (!enabled
        ? '<p>New backups are paused. Existing copies are still available.</p>'
        : full
          ? '<p>All backup slots are in use.</p>'
          : quote.balance_micros < fee
            ? '<p>You need more Q in Q Economy for another backup.</p>'
            : btn('reviewBackup', fee ? 'Review purchase' : 'Review free backup', 'primary full')) +
      '<small>One-time payment only. No automatic renewal. You need the original vault passphrase to recover a copy.</small></div>' +
      '<h2>Available copies · ' +
      quote.copies.length +
      ' of ' +
      quote.limit +
      '</h2><div class="pane">' +
      (quote.copies
        .map(
          (c) =>
            '<div class="line"><span><strong>' +
            esc(when(c.created)) +
            '</strong><small>Expires ' +
            esc(when(c.expires)) +
            ' · ' +
            amountQ(c.fee_micros) +
            '</small></span><button data-recover="' +
            esc(c.id) +
            '">Open</button><button class="warn" data-discard="' +
            esc(c.id) +
            '">Delete</button></div>',
        )
        .join('') || '<p>No extra backups yet.</p>') +
      '</div>' +
      btn('refreshBackups', 'Refresh', 'flat full'),
    vault,
  );
  on('refreshBackups', backups);
  on('reviewBackup', () => {
    const body = {
      request_id: V.id(),
      data: V.snapshot(),
      price_micros: fee,
      revision: quote.revision,
      confirmed: true,
    };
    dialog(
      'Confirm encrypted backup',
      '<p>Save one extra copy of this vault for 30 days, including saved items, email aliases and private chat keys. Messages are excluded.</p>' +
        '<div class="pane"><small>Q Economy · one payment</small><h2>' +
        amountQ(fee) +
        '</h2><p>Balance now ' +
        amountQ(quote.balance_micros) +
        '<br>After purchase ' +
        amountQ(quote.balance_micros - fee) +
        '</p></div><p>No renewal. Deleting a copy early does not automatically refund the payment.</p>' +
        btn('payBackup', fee ? 'Pay ' + amountQ(fee) + ' and save' : 'Save for free', 'primary full') +
        btn('cancelBackup', 'Cancel', 'flat full'),
    );
    on('cancelBackup', closeModal);
    on('payBackup', async () => {
      const v = generation;
      if (body.data !== V.snapshot()) throw Error('Your vault changed. Review your backup again.');
      const receipt = await api('/backups', body);
      if (v !== generation || !V.isOpen()) return;
      closeModal();
      toast((receipt.replayed ? 'Already saved' : 'Backup saved') + ' · Expires ' + when(receipt.expires));
      await backups();
    });
  });
  many('discard', async (id) => {
    if (
      !confirm(
        'Permanently delete this extra copy? Your current vault stays intact. No automatic refund applies.',
      )
    )
      return;
    const v = generation;
    await api('/backups/' + encodeURIComponent(id), null, 'DELETE');
    if (v === generation && V.isOpen()) await backups();
  });
  many('recover', async (id) => {
    const v = generation;
    const point = await api('/backups/' + encodeURIComponent(id));
    if (v !== generation || !V.isOpen()) return;
    dialog(
      'Open backup',
      '<p>Enter the original passphrase for the copy from ' +
        esc(when(point.created)) +
        '. This is free.</p>' +
        input('restorePass', 'Original vault passphrase', '', 'password') +
        btn('openCopy', 'View contents', 'primary full'),
    );
    on('openCopy', () => {
      const pass = el('restorePass').value;
      el('restorePass').value = '';
      const old = V.readCopy(point.data, pass);
      const canMerge = features.vault || !V.revision();
      dialog(
        'Backup contents',
        '<p>' +
          old.items.length +
          ' items · ' +
          old.aliases.length +
          ' aliases · ' +
          Object.keys(old.pairs).length +
          ' private keys</p>' +
          '<div class="pane">' +
          (old.items
            .map(
              (item, i) =>
                '<div class="line"><span>' +
                esc(item.label) +
                '</span><button data-peek="' +
                i +
                '">View</button></div>',
            )
            .join('') || '<p>No saved items.</p>') +
          '</div>' +
          (canMerge
            ? '<p>Restore missing items, aliases and keys. Current entries stay in place. Verify any recovered chats again.</p>' +
              btn('mergeCopy', 'Restore missing entries', 'primary full')
            : '<p>Cloud changes are paused. You can still view your items here.</p>'),
      );
      many('peek', (i) => showItem(old.items[i]));
      on('mergeCopy', async () => {
        if (!confirm('Add missing entries to your current vault for free?')) return;
        V.mergeCopy(old);
        await save();
        if (v !== generation || !V.isOpen()) return;
        vault();
        toast('Backup restored. Your existing entries were kept.');
      });
    });
  });
}

function showItem(item, own = false) {
  dialog(
    item.label || 'Secure share',
    '<small>' +
      esc(item.kind) +
      '</small><div class="secret">' +
      esc(item.value) +
      '</div><div id="asset"></div>' +
      (own
        ? btn('remove', 'Delete item', 'warn')
        : '<small>Closing this window removes the open copy from view. Content may be saved by its recipient.</small>'),
  );
  if (item.file) {
    const file = item.file,
      bytes = sodium.from_base64(file.data, sodium.base64_variants.URLSAFE_NO_PADDING);
    const type = /^(image\/(jpeg|png|webp)|audio\/(ogg|mpeg|webm|mp4)|video\/(mp4|webm))$/.test(file.type)
      ? file.type
      : 'application/octet-stream';
    objectURL = URL.createObjectURL(new Blob([bytes], { type }));
    if (type !== 'application/octet-stream') {
      const media = document.createElement(type.startsWith('image') ? 'img' : type.split('/')[0]);
      media.controls = true;
      media.id = 'media';
      media.src = objectURL;
      el('asset').append(media);
    } else {
      if (native) {
        el('asset').textContent =
          'Open this file in a synced browser to save it. Use timed access for documents.';
        return;
      }
      const a = document.createElement('a');
      a.download = file.name.replace(/[^a-zA-Z0-9 ._-]/g, '_') + '.bin';
      a.href = objectURL;
      a.textContent = 'Save encrypted-chat attachment · ' + file.name;
      el('asset').append(a);
    }
  }
}
async function selectedFile() {
  const f = el('file')?.files[0];
  if (!f) return;
  if (f.size > 2097152) throw Error('Choose a file up to 2 MB.');
  return {
    name: f.name.slice(0, 100),
    type: f.type,
    data: sodium.to_base64(new Uint8Array(await f.arrayBuffer()), sodium.base64_variants.URLSAFE_NO_PADDING),
  };
}
async function listRooms() {
  rooms = await api('/rooms');
  if (!V.isOpen()) return;
  const status = {
    waiting: 'Waiting for the other person',
    invited: 'Private invitation',
    approve: 'Review request',
    active: 'Open private chat',
  };
  page(
    'rooms',
    'Private chats',
    'Only your selected name is shown in this room. Contact names are unverified.',
    '<div class="row pane">' +
      btn('new', 'New invitation', 'primary') +
      btn('join', 'Enter invite') +
      btn('refresh', 'Refresh') +
      '</div>' +
      '<div id="roomsList">' +
      (rooms
        .map(
          (r, i) =>
            '<div class="line"><span><strong>' +
            esc(r.peer || r.label) +
            '</strong><small>' +
            status[r.state] +
            ' · Ends ' +
            when(r.expires) +
            '</small></span><button data-open="' +
            i +
            '">' +
            (r.state === 'invited' ? 'Review' : 'Open') +
            '</button></div>',
        )
        .join('') || '<p>No private chats yet. Share an invitation to get started.</p>') +
      '</div>',
  );
  on('new', () => identity('new'));
  on('join', () => identity('join'));
  on('refresh', listRooms);
  many('open', (i) => openRoom(rooms[i]));
}
function identity(type, r = null) {
  const expiry = [
    [3600, '1 hour'],
    [86400, '24 hours'],
    [604800, '7 days'],
    [0, '1 year'],
  ];
  const joining = type === 'join' || type === 'accept';
  page(
    'identity',
    joining ? 'Accept invitation' : 'Private identity',
    'Use a different name for each conversation. A new room has separate keys and does not share your profile.',
    '<div class="pane">' +
      (joining && r ? '<p>Invitation from ' + esc(r.peer) + '</p>' : '') +
      (type === 'join' ? input('code', 'Paste invitation link or code') : '') +
      pick(
        'persona',
        'Profile',
        ['Private', 'Personal', 'Professional', 'Business', 'Creator'].map((n) => [n, n]),
      ) +
      input('alias', 'Name visible in this chat', 'Choose a name') +
      (joining ? '' : pick('duration', 'Close this chat after', expiry, 86400)) +
      '<p>' +
      (type === 'direct'
        ? 'Only the person in the selected standard chat can accept.'
        : joining
          ? 'The creator must approve you before messaging.'
          : 'Use the invitation once within 24 hours or before the room expires.') +
      '</p><br>' +
      btn(
        'create',
        joining ? 'Request access' : type === 'direct' ? 'Invite contact' : 'Make invitation',
        'primary full',
      ) +
      '</div>',
    listRooms,
  );
  if (el('code')) el('code').value = invite;
  el('persona').onchange = () => {
    const x = V.ready().items.find((x) => x.kind === el('persona').value + ' identity');
    el('alias').value = x?.label || '';
  };
  on('create', async () => {
    const label = el('alias').value.trim();
    if (!label || label.length > 42) throw Error('Enter a private name up to 42 characters.');
    const code = el('code')?.value.trim().split('#join=').pop(),
      duration = Number(el('duration')?.value);
    const data = { label, public: V.newPair() };
    await save();
    let created;
    if (type === 'accept') created = await api('/rooms/' + r.id + '/accept', data);
    else if (type === 'join') {
      created = await api('/join', { ...data, code });
      sessionStorage.removeItem('q5.join');
      invite = '';
    } else created = await api('/rooms', { ...data, duration, chat: type === 'direct' ? direct : null });
    rooms = await api('/rooms');
    await openRoom(created);
    if (created.code) {
      const link = location.origin + '/web/shield/index.html#join=' + created.code;
      dialog(
        'One-use invitation',
        '<p>Send this link privately. It is only shown now. Check who joins before approving them.</p><br><canvas id="qr"></canvas><output id="inviteLink">' +
          esc(link) +
          '</output>' +
          btn('copy', 'Copy invitation', 'primary full'),
      );
      on('copy', () => copyText(link));
      await QRCode.toCanvas(el('qr'), link, { width: 222, margin: 3 });
    }
  });
}
async function copyText(text) {
  try {
    await navigator.clipboard.writeText(text);
    toast('Copied');
  } catch {
    toast('Select the displayed text and copy it.');
  }
}
async function reopen(id) {
  rooms = await api('/rooms');
  const r = rooms.find((x) => x.id === id);
  if (!r) return listRooms();
  await openRoom(r);
}
function verifyPane(r) {
  return (
    '<div class="pane"><h2>Verify the safety number</h2><p>Compare all eight groups directly with the other person in person or through a separate trusted channel. Do not rely on a display name.</p>' +
    '<output class="verify" id="number">' +
    V.pinCode(r) +
    '</output>' +
    btn('verified', 'Numbers match', 'primary') +
    '</div>'
  );
}
async function openRoom(r) {
  const active = r.state === 'active';
  const needsVerification = active && !V.pinned(r);
  const stateDisplay = {
    waiting: 'Waiting for confirmation. Refresh after your contact responds.',
    invited: 'Accept this request only if you recognise the invitation.',
    approve: 'Check who accepted the invitation before you approve access.',
    active: 'Compare safety numbers before chatting.',
  };
  page(
    'room',
    r.peer || 'Invitation sent',
    'As ' + (r.label || 'a new identity') + ' · Ends ' + when(r.expires),
    (active && !needsVerification
      ? '<div class="line"><span class="tag">Encrypted · Q excluded</span>' +
        btn('verify', 'Safety number', 'flat') +
        '</div><div id="feed" aria-live="polite"></div>' +
        '<div class="pane"><textarea id="privateText" rows="2" placeholder="Private message" aria-label="Private message" maxlength="8000"></textarea>' +
        pick(
          'expire',
          'Message lifetime',
          [
            [600, '10 minutes'],
            [3600, '1 hour'],
            [86400, '1 day'],
            [604800, '7 days'],
            [2592000, '30 days'],
          ],
          86400,
        ) +
        '<div class="row">' +
        btn('send', 'Send', 'primary') +
        btn('share', 'Secure share') +
        (r.calls ? btn('audio', 'Voice') + btn('video', 'Video') : '') +
        '</div></div>'
      : '<div class="pane"><p>' +
        stateDisplay[r.state] +
        '</p><br><div class="row">' +
        (r.state === 'invited' ? btn('accept', 'Choose a name', 'primary') : '') +
        (r.state === 'approve' ? btn('approve', 'Approve contact', 'primary') : '') +
        btn('refresh', 'Refresh') +
        '</div></div>' +
        (needsVerification
          ? verifyPane(r)
          : r.guest_key || (r.peer_key && r.own_key)
            ? '<div class="pane">Safety number<output class="verify">' + V.pinCode(r) + '</output></div>'
            : '')) +
      '<div class="row">' +
      btn('end', 'Close this room', 'flat warn') +
      '</div>',
    listRooms,
  );
  selected = r;
  before = 0;
  on('end', async () => {
    if (
      !confirm(
        'Delete the room and all remaining deliveries for both people? Saved copies cannot be recalled.',
      )
    )
      return;
    await api('/rooms/' + r.id, null, 'DELETE');
    const box = V.ready();
    delete box.pairs[r.own_key];
    delete box.pins[r.id];
    await save();
    await listRooms();
  });
  on('refresh', () => reopen(r.id));
  on('approve', async () => openRoom(await api('/rooms/' + r.id + '/approve', {})));
  on('accept', () => identity('accept', r));
  on('verified', async () => {
    V.ready().pins[r.id] = V.pinCode(r);
    await save();
    await openRoom(r);
  });
  on('verify', () =>
    dialog(
      'Safety number',
      '<output class="verify">' +
        V.pinCode(r) +
        '</output><p>Each room uses a different key pair. Messages expire by the selected time or the end of the room, whichever comes first.</p>',
    ),
  );
  on('send', async () => {
    const t = el('privateText').value.trim();
    if (!t || !safe5.allow(t)) return;
    await sendItem(r, { text: t }, 'chat', +el('expire').value, false);
    if (selected === r) {
      before = 0;
      el('privateText').value = '';
      await feed(r, true);
    }
  });
  on('share', () => shareDialog(r));
  on('audio', () => call(r, false));
  on('video', () => call(r, true));
  if (active && !needsVerification) await feed(r, true);
}
async function sendItem(r, v, k, ttl, once) {
  return api('/rooms/' + r.id + '/items', V.encrypt(r, v, k, ttl, once));
}
function shareOptions() {
  return (
    pick(
      'ttl',
      'Access window',
      [
        [600, '10 minutes'],
        [3600, '1 hour'],
        [86400, '24 hours'],
      ],
      600,
    ) +
    check(
      'once',
      'One opening',
      'Server access ends on the first successful retrieval. Screenshots remain possible.',
      true,
    )
  );
}
function shareDialog(r) {
  dialog(
    'Secure share',
    field('value', 'Text or detail') +
      '<label>Photo, audio, video or file · 2 MB max<input type="file" id="file"></label>' +
      '<small>For documents, use a browser and turn off One opening. Android previews common photo, audio and video types only.</small>' +
      shareOptions() +
      btn('sendCard', 'Send to ' + r.peer, 'primary full'),
  );
  on('sendCard', async () => {
    const value = el('value').value.trim();
    const file = await selectedFile();
    if (!value && !file) throw Error('Add text or select a file.');
    if (value.length > 12000) throw Error('Keep the text under 12,000 characters.');
    if (!safe5.allow(value)) return;
    await shareItem(r, { value, file, label: file?.name || 'Private detail', kind: 'Encrypted share' });
    await feed(r, true);
  });
}
async function shareItem(r, x) {
  if (
    x.file &&
    !/^(image\/(jpeg|png|webp)|audio\/(ogg|mpeg|webm|mp4)|video\/(mp4|webm))$/.test(x.file.type) &&
    el('once').checked
  )
    throw Error('For documents, turn off One opening so the recipient can use a browser.');
  await sendItem(r, x, 'share', +el('ttl').value, el('once').checked);
  before = 0;
  closeModal();
  toast('Shared. Open the room to check access.');
}
async function feed(r, force = false) {
  clearTimeout(poll);
  const epoch = generation,
    version = ++feedVersion;
  if (!V.isOpen() || selected !== r) return;
  try {
    const list = await api('/rooms/' + r.id + '/items' + (before ? '?before=' + before : ''));
    if (selected !== r || epoch !== generation || version !== feedVersion) return;
    const host = el('feed'),
      old = host.scrollHeight - host.scrollTop - host.clientHeight;
    const signature = list.map((x) => [x.id, x.revoked, x.opened].join('.')).join('/');
    if (force || host.dataset.snapshot !== signature) {
      host.dataset.snapshot = signature;
      const navigation =
        (list.length === 60 ? btn('older', 'Older messages', 'flat') : '') +
        (before ? btn('latest', 'Back to latest', 'flat') : '');
      host.innerHTML =
        navigation +
        (list
          .map((m, i) => {
            let body = '';
            if (m.revoked) body = '<small>Access revoked</small>';
            else if (m.kind === 'share') {
              body =
                '<strong>' +
                (m.once ? 'View once' : 'Protected share') +
                '</strong><small>' +
                (m.opened ? 'Opened ' + when(m.opened) : 'Unopened') +
                '</small>';
              if (!m.mine && (!m.once || !m.opened))
                body += '<button data-reveal="' + i + '">Open item</button>';
            } else
              try {
                const z = V.decrypt(r, m);
                body =
                  m.kind === 'call'
                    ? '<p>Encrypted ' +
                      (z.video ? 'video' : 'voice') +
                      ' call</p><button data-call="' +
                      i +
                      '">Join call</button>'
                    : '<p>' + esc(z.text) + '</p>';
              } catch {
                body = '<small>Could not authenticate this message.</small>';
              }
            return (
              '<article class="bubble ' +
              (m.mine ? 'mine' : '') +
              '">' +
              body +
              '<small>' +
              (m.mine ? 'You' : esc(r.peer)) +
              ' · Expires ' +
              when(m.expires) +
              '</small>' +
              (m.mine && !m.revoked ? '<button data-revoke="' + i + '">Revoke</button>' : '') +
              '</article>'
            );
          })
          .join('') ||
          (before
            ? '<p>No earlier messages remain.</p>'
            : '<p>No messages yet. This room is separate from standard chats.</p>'));
      on('older', async () => {
        before = list[0].id;
        await feed(r, true);
      });
      on('latest', async () => {
        before = 0;
        await feed(r, true);
      });
      if (force || old < 65) host.scrollTop = host.scrollHeight;
      many('revoke', async (i) => {
        await api('/rooms/' + r.id + '/items/' + list[i].id, null, 'DELETE');
        await feed(r, true);
      });
      many('reveal', async (i) => {
        const m = list[i],
          part = await api('/rooms/' + r.id + '/items/' + m.id + '/open', {});
        if (selected !== r || epoch !== generation) return;
        showItem(V.decrypt(r, { ...m, ...part }));
        modal.dataset.expiry = String(m.expires);
        modal.dataset.mid = String(m.id);
        await feed(r);
      });
      many('call', (i) => joinCall(r, list[i].id, V.decrypt(r, list[i])));
    }
    if (modal.open && modal.dataset.mid && !list.some((x) => x.id === +modal.dataset.mid && !x.revoked))
      closeModal();
  } catch (e) {
    if (selected === r && version === feedVersion) {
      el('feed').textContent = 'Chat unavailable. ' + e.message;
      delete el('feed').dataset.snapshot;
      closeModal();
    }
  } finally {
    if (selected === r && epoch === generation && version === feedVersion)
      poll = setTimeout(() => feed(r), 4500);
  }
}
async function call(r, video) {
  await requireCall();
  const data = { secret: V.secret(), video };
  const invitation = await sendItem(r, data, 'call', 120, false);
  await joinCall(r, invitation.id, data);
}
async function requireCall() {
  if (!window.LivekitClient)
    await new Promise((resolve, reject) => {
      const sc = document.createElement('script');
      sc.src = 'vendor/livekit-client.umd.js';
      sc.onload = resolve;
      sc.onerror = () => reject(Error('Unable to load call module'));
      document.head.append(sc);
    });
  if (!LivekitClient.isE2EESupported() || !navigator.mediaDevices)
    throw Error('This browser cannot encrypt calls. Use an updated compatible browser.');
}
async function joinCall(r, id, data) {
  await requireCall();
  const access = await api('/rooms/' + r.id + '/calls/' + id, {});
  if (!V.isOpen() || selected !== r || r.expires * 1000 <= Date.now()) return;
  const { Room, RoomEvent, ExternalE2EEKeyProvider } = LivekitClient;
  const keyProvider = new ExternalE2EEKeyProvider();
  const worker = new Worker('vendor/livekit-client.e2ee.worker.js');
  const room = new Room({ encryption: { keyProvider, worker } });
  page(
    'call',
    r.peer,
    'Opening an encrypted call. Have your contact open this private chat within two minutes.',
    '<div id="stage" class="pane"></div><div class="row">' +
      btn('hang', 'End call', 'warn') +
      btn('mute', 'Mute') +
      '</div>',
  );
  sessionCall = { room, worker, until: r.expires };
  const finish = () => {
    if (sessionCall?.room === room) {
      endCall();
      if (V.isOpen()) action(() => reopen(r.id));
    }
  };
  on('back', finish);
  on('hang', finish);
  on('mute', async () => {
    const enable = !room.localParticipant.isMicrophoneEnabled;
    await room.localParticipant.setMicrophoneEnabled(enable);
    el('mute').textContent = enable ? 'Mute' : 'Unmute';
  });
  room.on(RoomEvent.TrackSubscribed, (track, publication) => {
    if (!publication.isEncrypted || sessionCall?.room !== room) return finish();
    const node = track.attach();
    node.playsInline = true;
    el('stage').append(node);
  });
  room.on(RoomEvent.Disconnected, finish);
  room.on(RoomEvent.EncryptionError, finish);
  try {
    await keyProvider.setKey(data.secret);
    await room.setE2EEEnabled(true);
    if (!room.localParticipant.isE2EEEnabled || sessionCall?.room !== room)
      throw Error('Encryption unavailable');
    await room.connect(access.url, access.token);
    if (!room.localParticipant.isE2EEEnabled || sessionCall?.room !== room) {
      await room.disconnect();
      throw Error('Encryption unavailable');
    }
    await room.localParticipant.setMicrophoneEnabled(true);
    if (data.video) await room.localParticipant.setCameraEnabled(true);
  } catch {
    finish();
    throw Error('Encrypted call could not start. Check device permissions and call configuration.');
  }
}
function endCall() {
  const c = sessionCall;
  sessionCall = null;
  if (c) {
    c.room.disconnect().catch(() => {});
    c.worker.terminate();
  }
}
async function permissions() {
  [pref, chats] = await Promise.all([api('/settings'), api('/chats', null, 'GET', true)]);
  const toggles = [
    [
      'chat_ai',
      'Q access to standard chats',
      'Covers summaries, suggestions, automatic replies, group assistance and Social IQ. Either participant can exclude a direct chat.',
    ],
    [
      'voice',
      'Voice transcription',
      'Requires every participant to allow transcription and chat AI. Existing transcripts are preserved.',
    ],
    [
      'wallet_ai',
      'Financial context for cloud Q',
      'Only include relevant wallet, prediction or pool details when answering related questions. Otherwise show account figures without sending them to a model.',
    ],
    [
      'files_ai',
      'Q Vision',
      'Allow images you deliberately submit to Q Vision. Vault files are never included.',
    ],
    [
      'hide_previews',
      'Hide push previews',
      'Send a generic alert for normal chat, group and incoming call notifications.',
    ],
    ['discoverable', 'Show in people search', 'Allow others to find this account by name and username.'],
    [
      'new_chats',
      'Allow new direct chats',
      'When off, new contacts need a one-time invitation to a private room. Existing chats stay available.',
    ],
    ['calls', 'Receive calls', 'Allow regular incoming calls and private room calls.'],
  ];
  page(
    'controls',
    'Q permissions',
    'Private rooms and vault items always stay outside Q. Standard chats are still synced to LEMMIQ.',
    '<div class="pane">' +
      toggles.map(([id, name, note]) => check(id, name, note, pref[id])).join('') +
      pick(
        'days',
        'Social IQ and summary retention',
        [
          [-1, 'Until I clear them'],
          [0, 'Off'],
          [7, '7 days'],
          [30, '30 days'],
          [90, '90 days'],
        ],
        pref.memory_days,
      ) +
      '<small>Shortening retention removes older saved memories. Turning off chat AI or memory clears your saved Social IQ items and summaries.</small></div>' +
      '<h2>Exclude standard chats</h2><p>A checked conversation stays out of Q, including the Business Agent. Other AI settings may also exclude chats.</p><div class="pane">' +
      (chats
        .map((c) =>
          check(
            'x' + c.id,
            c.other_user.display_name,
            '@' + c.other_user.username,
            pref.exclude.includes(c.id),
          ),
        )
        .join('') || '<p>No standard chats yet.</p>') +
      '</div><div class="row">' +
      btn('save', 'Save permissions', 'primary') +
      btn('delete', 'Clear my memories', 'warn') +
      '</div>',
  );
  on('save', async () => {
    const data = {
      ...pref,
      memory_days: Number(el('days').value),
      exclude: [
        ...new Set([
          ...pref.exclude.filter((id) => !chats.some((c) => c.id === id)),
          ...chats.filter((c) => el('x' + c.id).checked).map((c) => c.id),
        ]),
      ],
    };
    for (const [k] of toggles) data[k] = el(k).checked;
    if (
      ((!data.chat_ai && pref.chat_ai) ||
        data.exclude.some((id) => !pref.exclude.includes(id)) ||
        (data.memory_days >= 0 && (pref.memory_days < 0 || data.memory_days < pref.memory_days))) &&
      !confirm('Clear saved Social IQ items and summaries outside this policy?')
    )
      return;
    pref = await api('/settings', data, 'PUT');
    home();
    toast('Permissions saved');
  });
  on('delete', async () => {
    if (confirm('Permanently remove your Social IQ memories and cached summaries?')) {
      await api('/memories', null, 'DELETE');
      toast('Memories cleared');
    }
  });
}
async function devices() {
  const rows = await api('/devices');
  page(
    'devices',
    'Connected devices',
    'Sessions seen since V5. Revoking access signs this session out on its next request. It cannot erase locally saved copies.',
    '<div class="pane">' +
      rows
        .map(
          (x, i) =>
            '<div class="line"><span><strong>' +
            esc(x.label) +
            '</strong><small>' +
            when(x.seen) +
            '</small></span>' +
            (x.current
              ? '<span class="tag">This session</span>'
              : '<button data-signout="' + i + '">Sign out</button>') +
            '</div>',
        )
        .join('') +
      '</div>',
  );
  many('signout', async (i) => {
    if (
      confirm(
        'Revoke this session and clear old push registrations? Reopen LEMMIQ on trusted devices to refresh notifications.',
      )
    ) {
      await api('/devices/' + rows[i].id, null, 'DELETE');
      await devices();
    }
  });
}
function safeSend() {
  page(
    'scan',
    'Safe Send',
    'Check a message on this device. Detection can miss details. Review names, addresses and numbers yourself before sharing.',
    '<div class="pane">' +
      field('checkText', 'Draft message') +
      btn('analyse', 'Check locally', 'primary') +
      '<section id="review"></section></div>',
  );
  on('analyse', () => {
    const t = el('checkText').value.trim();
    if (!t || t.length > 3500) throw Error('Enter up to 3,500 characters.');
    const found = safe5.detect(t),
      masked = safe5.redact(t);
    if (masked.blocked) {
      el('review').innerHTML =
        '<br><h2>Keep this draft on your device</h2><p>Remove passwords, recovery details and verification codes before asking Q. Check again after editing.</p>';
      return;
    }
    el('review').innerHTML =
      '<br><h2>' +
      esc(found.length ? 'Review ' + found.join(', ') : 'No common pattern detected') +
      '</h2>' +
      field('masked', 'Text to share with Q', masked.text) +
      '<small>Only the text in this box will be sent for rewriting. The same Q charge as a suggested reply applies.</small><br>' +
      btn('rewrite', 'Ask Q to rewrite') +
      '<output id="result" hidden></output>';
    on('rewrite', async () => {
      const value = el('masked').value.trim();
      if (safe5.redact(value).blocked) throw Error('Remove private credentials first.');
      if (!confirm('Send the reviewed text to cloud Q?')) return;
      const data = await api('/rewrite', { text: value });
      if (!el('result')) return;
      el('result').hidden = false;
      el('result').textContent = masked.restore(data.reply);
    });
  });
}
async function provider(path, method, token, body) {
  if (!token) throw Error('Enter an addy.io API token.');
  const res = await fetch('https://app.addy.io/api/v1/' + path, {
    method,
    redirect: 'error',
    credentials: 'omit',
    referrerPolicy: 'no-referrer',
    cache: 'no-store',
    headers: {
      Accept: 'application/json',
      Authorization: 'Bearer ' + token,
      'Content-Type': 'application/json',
    },
    body: body ? JSON.stringify(body) : undefined,
  });
  if (!res.ok) throw Error('Alias provider rejected this request. Check your token, domain and plan.');
  if (method === 'POST') return (await res.json()).data;
}
function privateBrowser(initial = '') {
  V.lock();
  page(
    'browser',
    'Private browser',
    'Review the destination on this device before opening a website.',
    '<div class="pane">' +
      input('webAddress', 'Website address', 'shop.example.com', 'url') +
      check(
        'stripTags',
        'Remove tracking tags',
        'Removes common campaign parameters. Turn this off if a signed link needs them.',
        true,
      ) +
      btn('reviewLink', 'Review website', 'primary full') +
      '<section id="destination" aria-live="polite"></section></div>' +
      '<div class="pane"><span class="tag">What stays visible</span><p>Websites can still see your IP address and save details you submit. Use the website’s own sign-in. Never paste passwords or reset links here.</p>' +
      '<p>Close private tabs when finished. Downloads and copied text can remain on the device.</p></div>',
  );
  const address = el('webAddress'),
    dest = el('destination');
  address.autocapitalize = 'off';
  address.inputMode = 'url';
  address.maxLength = 4096;
  address.value = initial;
  const reset = () => {
    dest.replaceChildren();
    clearTimeout(alertTimer);
    el('toast').hidden = true;
  };
  address.oninput = reset;
  el('stripTags').onchange = reset;
  address.onkeydown = (e) => {
    if (e.key === 'Enter') {
      e.preventDefault();
      el('reviewLink').click();
    }
  };
  on('reviewLink', () => {
    reset();
    const link = PrivacyLink.review(address.value, el('stripTags').checked);
    dest.innerHTML =
      '<h2 id="reviewHost">' +
      esc(link.host) +
      '</h2>' +
      '<small>' +
      (link.removed
        ? link.removed + ' tracking tag' + (link.removed > 1 ? 's' : '') + ' removed'
        : 'No changes to the query') +
      '</small>' +
      '<output id="privateDestUrl" dir="ltr">' +
      esc(link.href) +
      '</output>' +
      (native
        ? '<p>Opens a temporary Chrome tab on supported phones. Your vault stays locked.</p>' +
          btn('temporaryTab', 'Open private tab', 'primary full')
        : '<p>On desktop, open the Q Shield extension and select “Use reviewed link”. Or copy the address and paste it in a private window.</p>' +
          btn('copyLink', 'Copy address', 'primary full')) +
      btn('websiteAlias', 'Private email for this site', 'full') +
      btn('clearLink', 'Clear address', 'flat full');
    on('temporaryTab', () => {
      V.lock();
      location.href = 'lemmiq-private://open?url=' + encodeURIComponent(link.href);
    });
    on('copyLink', () => copyText(link.href));
    on('clearLink', () => {
      address.value = '';
      reset();
      address.focus();
    });
    on('websiteAlias', () => gate(() => mail(link.host)));
  });
}

function mail(site = '') {
  const list = V.ready().aliases;
  page(
    'mail',
    'Private email',
    'Create an address per website. Delivery goes to your verified default inbox at addy.io. No Gmail password is needed.',
    '<div class="pane"><p>Requests go directly to addy.io. Your provider token is used for this screen only. Addresses and your site labels are stored in your vault.</p>' +
      input('addy', 'addy.io API token', '', 'password') +
      input('domain', 'Provider domain', 'anonaddy.me') +
      input('for', 'Website label', 'shop.example.com') +
      btn('generate', 'Generate alias', 'primary') +
      '</div><h2>Saved aliases</h2><div class="pane">' +
      (list
        .map(
          (x, i) =>
            '<div class="line"><span><strong>' +
            esc(x.label) +
            '</strong><small>' +
            esc(x.address) +
            '</small></span>' +
            (x.disabled
              ? 'Disabled'
              : '<button data-copy="' + i + '">Copy</button><button data-stop="' + i + '">Disable</button>') +
            '</div>',
        )
        .join('') || '<p>Generated aliases will appear here.</p>') +
      '</div>',
  );
  el('domain').value = 'anonaddy.me';
  el('for').value = site || qs.get('site')?.slice(0, 120) || '';
  if (site) {
    const back = document.createElement('button');
    back.id = 'backToBrowser';
    back.className = 'full';
    back.textContent = 'Return to ' + site;
    main.append(back);
    on('backToBrowser', () => {
      privateBrowser(site);
      el('reviewLink').click();
    });
  }
  on('generate', async () => {
    const label = el('for').value.trim().slice(0, 120);
    if (!label) throw Error('Enter the website label.');
    const data = await provider('aliases', 'POST', el('addy').value.trim(), {
      domain: el('domain').value.trim(),
      format: 'uuid',
    });
    if (!data?.email || !data?.id) throw Error('Check your provider dashboard before trying again.');
    V.ready().aliases.push({ label, address: data.email, id: data.id });
    await save();
    mail(site);
  });
  many('copy', (i) => copyText(list[i].address));
  many('stop', async (i) => {
    if (!confirm('Stop forwarding this alias? Update logins and recovery addresses first.')) return;
    await provider('active-aliases/' + encodeURIComponent(list[i].id), 'DELETE', el('addy').value.trim());
    list[i].disabled = true;
    await save();
    mail(site);
  });
}
for (const event of ['pointerdown', 'keydown', 'input', 'touchstart'])
  document.addEventListener(event, () => (lastActive = Date.now()), { passive: true });
document.addEventListener('visibilitychange', () => {
  if (document.hidden && V.isOpen() && !sessionCall) autoLock = setTimeout(lock, 30000);
  else clearTimeout(autoLock);
});
window.addEventListener('storage', (e) => {
  if (e.key === 'lemmiq_token' && !native && e.newValue !== token) signIn();
});
window.addEventListener('pagehide', () => {
  V.lock();
  endCall();
  closeModal();
  main.replaceChildren();
});
window.addEventListener('pageshow', (e) => {
  if (e.persisted) location.reload();
});
setInterval(() => {
  if (sessionCall && sessionCall.until * 1000 <= Date.now()) lock();
  if (V.isOpen() && !sessionCall && Date.now() - lastActive > 120000) lock();
  if (modal.open && modal.dataset.expiry && +modal.dataset.expiry * 1000 <= Date.now()) closeModal();
  if (selected && selected.expires * 1000 <= Date.now()) lock();
}, 1000);
if (native) {
  el('exit').href = '#exit';
  el('exit').onclick = (e) => {
    e.preventDefault();
    lock();
    location.href = 'https://shield-exit.invalid/';
  };
  window.addEventListener('message', (e) => {
    if (e.data?.startsWith?.('LEMMIQ5:') && !token && e.source === null) start(e.data.slice(8));
  });
  el('main').textContent = 'Waiting for your LEMMIQ session…';
} else start(token);
window.addEventListener('hashchange', () => {
  const next = location.hash.match(/^#join=([a-zA-Z0-9_-]{25,90})$/)?.[1];
  if (!next) return;
  invite = next;
  sessionStorage.setItem('q5.join', invite);
  history.replaceState(null, '', location.pathname + location.search);
  if (token && me && pref) home();
});
