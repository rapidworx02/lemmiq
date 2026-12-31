'use strict';
const $ = id => document.getElementById(id);
const params = new URLSearchParams(location.search);
const native = params.has('native');
const group = Number(params.get('group')) || null;

// Sync Light/Dark theme with LEMMIQ preference
function applyTheme(t) {
  const mode = t === 'light' ? 'light' : 'dark';
  document.documentElement.dataset.theme = mode;
  try { if (!native) localStorage.setItem('lemmiq_theme', mode); } catch {}
  const tb = $('themeBtn');
  if (tb) tb.textContent = mode === 'dark' ? '☀' : '🌙';
}
applyTheme(native ? 'dark' : (localStorage.getItem('lemmiq_theme') || 'light'));
$('themeBtn')?.addEventListener('click', () => {
  applyTheme(document.documentElement.dataset.theme === 'dark' ? 'light' : 'dark');
});

let token = native ? '' : (localStorage.getItem('lemmiq_token') || '');
let config = null, current = null, m = null, room = null, timer = null;
let joining = false, lastAlert = -1, wake = null, noticeTimer = null;
let screenPub = null, screenStream = null, screenMode = null;
let canvasHeartbeat = null, boardImage = null, presentTab = 'slide', penColor = '#ffffff';
let drawing = false, lastPt = null;
let activeDrawerTab = 'people', seenChatCount = 0, wasWaiting = false;
let attendanceLoadedId = null;

function notice(msg, sticky) {
  const el = $('notice');
  if (!el) return;
  clearTimeout(noticeTimer);
  el.textContent = msg || '';
  if (msg && !sticky && document.body.classList.contains('in-call')) {
    noticeTimer = setTimeout(() => { if (el.textContent === msg) el.textContent = ''; }, 4200);
  }
}

function set(id, visible) { const el = $(id); if (el) el.hidden = !visible; }
function text(id, val) { const el = $(id); if (el) el.textContent = val; }
function make(tag, txt, parent, cls) {
  const e = document.createElement(tag);
  if (cls) e.className = cls;
  if (txt !== undefined && txt !== null) e.textContent = txt;
  if (parent) parent.append(e);
  return e;
}
function initials(name) {
  const parts = String(name || 'P').trim().split(/\s+/).filter(Boolean);
  return ((parts[0]?.[0] || 'P') + (parts[1]?.[0] || '')).toUpperCase();
}
function button(parent, label, fn, cls) {
  const b = make('button', label, parent, cls || 'btn ghost xs');
  b.type = 'button';
  b.onclick = fn;
  return b;
}
function link(mid) { return location.origin + '/web/meet/index.html#' + mid; }
function parse(s) {
  try {
    if (s.startsWith('http')) {
      const u = new URL(s);
      if (u.pathname !== '/web/meet/index.html') return '';
      s = u.hash.slice(1);
    }
  } catch { return ''; }
  return /^[A-Za-z0-9_-]{20,64}$/.test(s) ? s : '';
}

async function api(path, body, method) {
  const t = token;
  if (!t) throw Error('Sign in to LEMMIQ first.');
  const mth = method || (body === undefined ? 'GET' : 'POST');
  const r = await fetch('/v610' + path, {
    method: mth,
    headers: { Authorization: 'Bearer ' + t, ...(body !== undefined ? { 'Content-Type': 'application/json' } : {}) },
    body: body === undefined ? undefined : JSON.stringify(body),
    cache: 'no-store'
  });
  const d = await r.json().catch(() => ({}));
  if (t !== token) throw Error('Session changed');
  if (!r.ok) throw Error(typeof d.detail === 'string' ? d.detail : 'Request failed (' + r.status + ')');
  return d;
}

function sendRoomSignal(payload) {
  if (!room?.localParticipant) return;
  try {
    const bytes = new TextEncoder().encode(JSON.stringify(payload));
    room.localParticipant.publishData(bytes, { reliable: true }).catch(() => {});
  } catch {}
}

function showFloatingReaction(emoji, senderName) {
  const layer = $('reactionLayer');
  if (!layer) return;
  const slot = Math.floor(Math.random() * 5);
  const el = make('div', '', layer, 'float-react r-pos-' + slot);
  make('span', emoji, el);
  if (senderName) make('small', senderName, el);
  setTimeout(() => el.remove(), 2700);
}

async function init() {
  try {
    config = await api('/config');
    const bal = typeof config.q_balance === 'number' ? ' · Your Q balance: ' + config.q_balance.toLocaleString() + ' Q' : '';
    text('pricing', config.meetings
      ? 'Host rate: ' + config.activation_q + ' Q activation · ' + config.minute_q + ' Q/min per participant (up to ' + config.max_people + ' people / ' + config.max_minutes + ' min)' + bal + '. Unused Q budget is released automatically when the meeting ends.'
      : 'Q Meetings are currently disabled by admin.');
    $('createBtn').disabled = !config.meetings;
    previewCreate630();
    const id = parse(location.hash.slice(1));
    if (id) await open(id);
    else await home();
  } catch (e) {
    notice(e.message, true);
    set('home', true);
    $('createBtn').disabled = true;
  }
}

async function home() {
  await disconnect();
  clearInterval(timer);
  current = null;
  m = null;
  wasWaiting = false;
  attendanceLoadedId = null;
  location.hash = '';
  set('home', true);
  set('detail', false);
  set('peopleDrawer', false);
  set('presentModal', false);
  try {
    const d = await api('/meetings');
    const list = $('history');
    list.replaceChildren();
    if (!d.items || !d.items.length) {
      make('p', 'No meetings yet. Create one above to get a shareable invite link.', list, 'muted');
    } else {
      for (const x of d.items) {
        const row = make('button', '', list, 'history-item');
        row.type = 'button';
        row.onclick = () => open(x.id);
        const main = make('div', '', row, 'history-main');
        make('span', (x.locked ? '🔒 ' : '') + (x.title || 'LEMMIQ meeting'), main, 'history-title');
        const when = x.scheduled_at ? new Date(x.scheduled_at).toLocaleString([], { dateStyle: 'medium', timeStyle: 'short' }) : '';
        make('span', when, main, 'history-sub');
        const st = String(x.status || '').toUpperCase();
        make('span', st, row, 'status-pill ' + (st === 'OPEN' ? 'open' : st === 'ENDED' ? 'ended' : ''));
      }
    }
    notice('');
  } catch (e) {
    notice(e.message, true);
  }
}

async function open(id) {
  if (current !== id) await disconnect();
  clearInterval(timer);
  current = id;
  lastAlert = -1;
  wasWaiting = false;
  seenChatCount = 0;
  attendanceLoadedId = null;
  location.hash = id;
  text('title', 'Loading meeting…');
  text('status', '');
  text('link', link(id));
  text('billing', '');
  set('v630Receipt',false);set('v630BudgetMeter',false);set('v630PrejoinNote',false);
  set('statusBadge', false);
  set('lockBadge', false);
  set('passBadge', false);
  set('waitingBanner', false);
  set('postMeetingCard', false);
  set('home', false);
  set('detail', true);
  await refresh();
  timer = setInterval(refresh, 3000);
}

async function refresh() {
  const id = current;
  if (!id) return;
  try {
    const d = await api('/meetings/' + id);
    if (current !== id) return;
    const prevAdmission = m?.admission;
    m = d;
    draw();
    // Auto-join the instant host admits a waiting guest!
    if ((wasWaiting || prevAdmission === 'WAITING') && m.status === 'OPEN' && m.admission === 'ADMITTED' && !room && !joining) {
      wasWaiting = false;
      notice('Host admitted you — joining meeting…');
      await connect();
    }
    if (m.admission === 'DENIED' && wasWaiting) {
      wasWaiting = false;
      notice('Host declined your request to join this meeting.', true);
    }
    if (room) await enforceGuestLocks();
    if (m.status === 'ENDING' || m.status === 'ENDED') await disconnect();
  } catch (e) {
    notice(e.message);
  }
}

async function enforceGuestLocks() {
  if (!room || !m || m.is_mod) return;
  if (!m.allow_unmute && !m.can_speak && room.localParticipant.isMicrophoneEnabled) {
    await room.localParticipant.setMicrophoneEnabled(false).catch(() => {});
    notice('Host muted guests — raise your hand to request speaking');
  }
  if (!m.allow_video && room.localParticipant.isCameraEnabled) {
    await room.localParticipant.setCameraEnabled(false).catch(() => {});
    notice('Host turned off guest cameras');
  }
  if (!m.allow_screen_share && (screenPub || room.localParticipant.isScreenShareEnabled)) {
    await stopScreenShare();
    notice('Host disabled guest screen sharing');
  }
  renderTracks();
}

function renderMemberList(container) {
  container.replaceChildren();
  const members = m.members || [];
  if (!members.length) {
    make('p', 'No participants have joined yet.', container, 'muted');
    return;
  }
  const sorted = [...members].sort((a, b) => {
    const rank = s => s === 'WAITING' ? 0 : s === 'ADMITTED' ? 1 : 2;
    return rank(a.status) - rank(b.status);
  });
  for (const p of sorted) {
    const el = make('div', '', container, 'member');
    const info = make('div', '', el, 'member-info');
    make('div', initials(p.name), info, 'member-av');
    const metaWrap = make('div', '', info);
    const flags = (p.hand_raised ? ' ✋' : '') + (m.spotlight_user_id === p.user_id ? ' 📌' : '') + (p.can_speak && p.role === 'GUEST' ? ' 🎙️' : '');
    make('div', (p.name || 'Participant') + flags, metaWrap, 'member-name');
    const mins = p.attendance_seconds ? ' · ' + (p.attendance_seconds / 60).toFixed(1) + 'm' : '';
    make('div', p.role + ' · ' + p.status + mins, metaWrap, 'member-meta');
    if (m.status !== 'OPEN' || !m.is_mod) continue;
    const acts = make('div', '', el, 'member-actions');
    if (p.status === 'ADMITTED') {
      const isSpot = m.spotlight_user_id === p.user_id;
      button(acts, isSpot ? 'Unpin' : '📌 Spotlight', () => memberAction(p.user_id, isSpot ? 'UNSPOTLIGHT' : 'SPOTLIGHT'), isSpot ? 'btn primary xs' : 'btn ghost xs');
    }
    if (p.user_id === m.host_id) continue;
    if (p.status === 'WAITING') {
      button(acts, '✓ Admit', () => memberAction(p.user_id, 'ADMIT'), 'btn primary xs');
      button(acts, '✕ Deny', () => memberAction(p.user_id, 'DENY'), 'btn danger xs');
    }
    if (p.status === 'ADMITTED') {
      button(acts, '🔇 Mic', () => memberAction(p.user_id, 'MUTE'));
      button(acts, '📷 Off', () => memberAction(p.user_id, 'MUTE_VIDEO'));
      button(acts, '🛑 Share', () => memberAction(p.user_id, 'STOP_SHARE'));
      if (!m.allow_unmute && p.role === 'GUEST') {
        button(acts, p.can_speak ? 'Revoke mic' : 'Allow speak', () => memberAction(p.user_id, p.can_speak ? 'REVOKE_SPEAK' : 'ALLOW_SPEAK'), 'btn secondary xs');
      }
      if (m.is_host) button(acts, p.role === 'COHOST' ? 'Remove co-host' : 'Co-host', () => memberAction(p.user_id, p.role === 'COHOST' ? 'GUEST' : 'COHOST'));
    }
    if (p.status !== 'REMOVED' && p.status !== 'DENIED') button(acts, 'Remove', () => memberAction(p.user_id, 'REMOVE'), 'btn danger xs');
  }
}

function renderHandsQueue() {
  const hands = m.raised_hands || [];
  set('handsSection', hands.length > 0);
  set('lowerAllHandsBtn', !!m.is_mod && hands.length > 0);
  const list = $('handsList');
  list.replaceChildren();
  for (let i = 0; i < hands.length; i++) {
    const h = hands[i];
    const row = make('div', '', list, 'member');
    make('span', '#' + (i + 1) + ' ✋ ' + h.name, row, 'member-name');
    if (m.is_mod) {
      const acts = make('div', '', row, 'member-actions');
      button(acts, '🎙️ Allow speak', () => memberAction(h.user_id, 'ALLOW_SPEAK'), 'btn primary xs');
      button(acts, 'Lower', () => memberAction(h.user_id, 'LOWER_HAND'), 'btn ghost xs');
    }
  }
}

function renderChat() {
  const msgs = m.chat || [];
  const feed = $('chatList');
  feed.replaceChildren();
  const mode = m.chat_mode || 'ALL';
  text('chatModeHint', mode === 'OFF'
    ? (m.is_mod ? 'Chat is OFF for guests (host/co-hosts can still post announcements).' : 'Chat is turned off by the host.')
    : mode === 'HOST_ONLY'
      ? (m.is_mod ? 'Host-only chat mode: guest messages are private to host & co-hosts.' : 'Messages here go privately to the host.')
      : 'Everyone in the meeting can see these messages.');
  const canSend = m.status === 'OPEN' && (m.is_mod || mode !== 'OFF');
  $('chatInput').disabled = !canSend;
  $('chatSendBtn').disabled = !canSend;
  if (!msgs.length) {
    make('p', 'No messages yet.', feed, 'muted');
  } else {
    for (const cm of msgs) {
      const b = make('div', '', feed, 'chat-bubble' + (cm.sender_id === m.my_user_id ? ' mine' : ''));
      const head = make('div', '', b, 'chat-bubble-head');
      make('strong', cm.sender_name + (cm.host_only ? ' · Private to Host' : ''), head);
      make('span', new Date(cm.created_at).toLocaleTimeString([], { hour: '2-digit', minute: '2-digit' }), head);
      make('div', cm.text, b, 'chat-bubble-txt');
    }
    feed.scrollTop = feed.scrollHeight;
  }
  const drawerOpen = !$('peopleDrawer').hidden && activeDrawerTab === 'chat';
  if (drawerOpen) seenChatCount = msgs.length;
  const unread = Math.max(0, msgs.length - seenChatCount);
  text('chatBadge', String(unread));
  set('chatBadge', unread > 0);
}

function renderPolls() {
  set('pollForm', !!m.is_mod && m.status === 'OPEN');
  const list = $('pollsList');
  list.replaceChildren();
  const polls = m.polls || [];
  if (!polls.length) {
    make('p', m.is_mod ? 'No polls yet. Launch a quick live poll above.' : 'No live polls right now.', list, 'muted');
    return;
  }
  for (const pl of polls) {
    const card = make('div', '', list, 'poll-card');
    make('strong', '📊 ' + pl.question, card);
    for (const o of pl.options) {
      const btn = make('button', '', card, 'poll-opt' + (pl.my_vote === o.index ? ' mine' : ''));
      btn.type = 'button';
      btn.disabled = pl.closed || m.status !== 'OPEN';
      make('span', (pl.my_vote === o.index ? '✓ ' : '') + o.text, btn);
      make('strong', o.votes + ' (' + o.percent + '%)', btn);
      btn.onclick = async () => {
        try {
          await api('/meetings/' + m.id + '/polls/' + pl.id + '/vote', { option_index: o.index });
          sendRoomSignal({ type: 'sync' });
          await refresh();
        } catch (e) { notice(e.message); }
      };
    }
    const foot = make('div', '', card, 'poll-foot');
    make('span', (pl.closed ? 'Closed · ' : 'Live · ') + pl.total_votes + ' vote(s)', foot);
    if (m.is_mod && !pl.closed && m.status === 'OPEN') {
      button(foot, 'Close poll', async () => {
        try {
          await api('/meetings/' + m.id + '/polls/' + pl.id + '/close', {});
          sendRoomSignal({ type: 'sync' });
          await refresh();
        } catch (e) { notice(e.message); }
      }, 'btn ghost xs');
    }
  }
}

function syncHostControlInputs() {
  if (!m?.is_mod) return;
  $('ctlLocked').checked = !!m.locked;
  $('ctlWaiting').checked = !!m.waiting;
  $('ctlUnmute').checked = !!m.allow_unmute;
  $('ctlVideo').checked = !!m.allow_video;
  $('ctlShare').checked = !!m.allow_screen_share;
  $('ctlChatMode').value = m.chat_mode || 'ALL';
  $('ctlAiSummary').checked = !!m.ai_summary_enabled;
  set('ctlAiRow', !!m.is_host);
  set('ctlPassRow', !!m.is_host);
  set('hostQCard', !!m.is_host && m.status === 'OPEN');
  set('clearSpotlightBtn', !!m.spotlight_user_id);
}

async function loadAttendanceIntoLobby() {
  if (!m?.is_mod || attendanceLoadedId === m.id) return;
  attendanceLoadedId = m.id;
  try {
    const d = await api('/meetings/' + m.id + '/attendance');
    const tbl = $('attendanceTable');
    tbl.replaceChildren();
    if (!d.items.length) {
      make('p', 'No attendance records.', tbl, 'muted');
      return;
    }
    for (const row of d.items) {
      const el = make('div', '', tbl, 'member');
      make('span', row.name + ' (' + row.role + ')', el, 'member-name');
      make('span', row.status + ' · ' + row.duration_minutes + ' min', el, 'member-meta');
    }
  } catch {}
}

function draw() {
  const st = String(m.status || '').toUpperCase();
  text('title', m.title || 'LEMMIQ meeting');
  text('roomTitle', m.title || 'LEMMIQ meeting');
  const badge = $('statusBadge');
  badge.textContent = st;
  badge.className = 'status-pill ' + (st === 'OPEN' ? 'open' : st === 'ENDED' ? 'ended' : '');
  set('statusBadge', true);
  set('lockBadge', !!m.locked);
  set('roomLockChip', !!m.locked);
  set('passBadge', !!m.has_passcode);

  const when = m.scheduled_at ? new Date(m.scheduled_at).toLocaleString([], { dateStyle: 'medium', timeStyle: 'short' }) : '';
  text('status', when + ' · ' + m.connected + ' connected · max ' + m.max_people + ' people / ' + m.max_minutes + 'm');
  text('link', link(m.id));
  set('shareLink', typeof navigator.share === 'function');

  const n = m.budget_percent;
  let billing = '';
  if (m.is_host) {
    billing = 'Budget ' + m.budget_q + ' Q · Used ' + m.spent_q.toFixed(2) + ' Q · ' +
      (m.status === 'ENDED' ? 'Released ' + m.released_q + ' Q' : 'Remaining ' + m.remaining_q.toFixed(2) + ' Q (~' + m.estimated_minutes_left + 'm left)') +
      ' · ' + m.participant_minutes + ' min';
    if (m.status === 'OPEN') {
      const a = n >= 90 ? 90 : n >= 80 ? 80 : n >= 50 ? 50 : -1;
      if (a > lastAlert) {
        lastAlert = a;
        notice('Meeting has used ' + a + '% of its Q budget. Tap Host to top up Q if needed.');
      }
    }
  } else {
    billing = 'Joining is free. Host covers the Q meeting budget.';
  }
  text('billing', billing);
  text('drawerBilling', billing);
  const endedHost=m.is_host&&m.status==='ENDED';
  set('v630BudgetMeter',m.is_host&&m.status==='OPEN');
  $('v630BudgetProgress').value=Math.max(0,Math.min(100,Number(n)||0));
  text('v630BudgetPercent',String(Math.round(Number(n)||0))+'% used');
  set('v630Receipt',endedHost);
  if(endedHost){
    text('v630Held',m.budget_q+' Q');
    text('v630Charged',m.spent_q+' Q');
    text('v630Released',m.released_q+' Q');
    text('v630Minutes',String(m.participant_minutes));
  }
  set('v630PrejoinNote',m.status==='OPEN'&&!room&&!['REMOVED','DENIED','WAITING'].includes(m.admission));

  const qHint = m.is_host ? ' · ~' + m.estimated_minutes_left + 'm (' + m.remaining_q.toFixed(1) + ' Q)' : '';
  text('roomMeta', m.connected + ' in call' + qHint);

  set('start', m.is_host && m.status === 'SCHEDULED');
  set('passcodeBox', !m.is_host && m.has_passcode && m.status === 'OPEN' && !room && m.admission === 'NONE');
  set('waitingBanner', m.status === 'OPEN' && !room && m.admission === 'WAITING');
  set('join', m.status === 'OPEN' && !room && !['REMOVED', 'DENIED', 'WAITING'].includes(m.admission));
  $('join').textContent = m.locked && m.admission === 'NONE' && !m.is_host ? '🔒 Meeting locked' : 'Join meeting';
  $('join').disabled = !!(m.locked && m.admission === 'NONE' && !m.is_host);

  set('end', m.is_host && ['OPEN', 'SCHEDULED'].includes(m.status));
  set('roomEnd', m.is_host && m.status === 'OPEN' && !!room);
  set('leave', !!room);
  set('hostBtn', !!m.is_mod);
  set('dTabHost', !!m.is_mod);

  if (m.status === 'ENDING') notice('Ending meeting and reconciling held Q…', true);
  if (m.status === 'ENDED') notice(m.end_reason || 'Meeting ended', true);

  const waitingCount = (m.members || []).filter(p => p.status === 'WAITING').length;
  const handCount = (m.raised_hands || []).length;
  const alertCount = waitingCount + handCount;
  text('waitBadge', String(alertCount));
  set('waitBadge', alertCount > 0);
  set('waitingBulkRow', !!m.is_mod && waitingCount > 0);
  set('lobbyAdmitAll', !!m.is_mod && waitingCount > 0 && m.status === 'OPEN');
  set('lobbyPeopleCard', !!m.is_mod && (m.members || []).length > 0 && m.status !== 'ENDED');

  // Post-meeting Summary & Attendance card for Host/Co-host
  const showPost = !!m.is_mod && m.status === 'ENDED';
  set('postMeetingCard', showPost);
  if (showPost) {
    set('postSummaryGroupBtn', !!m.group_id);
    if (m.ai_summary_text) {
      text('summaryOutput', m.ai_summary_text);
      set('summaryOutput', true);
    }
    loadAttendanceIntoLobby();
  }

  renderMemberList($('participantsLobby'));
  renderMemberList($('participants'));
  renderHandsQueue();
  renderChat();
  renderPolls();
  syncHostControlInputs();
  setDockBtn('handBtn', !!m.hand_raised, m.hand_raised ? 'Lower' : 'Hand', 'hand-on');
  if (room) renderTracks();
  estimate();
}

function previewCreate630() {
  const f=$('create'); if(!f||!config)return;
  const cap=(el,fallback)=>Math.min(Number(fallback),Math.max(0,Number(el.value)||Number(fallback)));
  const people=cap(f.elements.max_people,config.max_people), minutes=cap(f.elements.max_minutes,config.max_minutes);
  const a=Number(config.activation_q), r=Number(config.minute_q);
  const format=x=>x.toLocaleString(undefined,{maximumFractionDigits:2});
  const scheduled=f.elements.scheduled.required||!!f.elements.scheduled.value;
  text('v630CreateEstimate', (scheduled?'Scheduled meeting':'Instant room')+' · '+people+' people × '+minutes+' min = '+format(people*minutes)+' participant-minutes. Estimated maximum at full attendance: '+format(a+people*minutes*r)+' Q ('+format(a)+' activation + '+format(people*minutes*r)+' usage). Choose a hold budget when starting; actual charges follow the server meter.');
  $('createBtn').textContent=scheduled?'Create scheduled meeting':'Create instant room';
}
$('create')?.addEventListener('input',previewCreate630);
document.querySelectorAll('[data-v630-meeting]').forEach(btn=>btn.addEventListener('click',()=>{
  const scheduled=btn.dataset.v630Meeting==='scheduled',input=$('create').elements.scheduled;
  $('v630ScheduleField').hidden=!scheduled;input.required=scheduled;
  if(!scheduled)input.value='';
  document.querySelectorAll('[data-v630-meeting]').forEach(b=>b.setAttribute('aria-pressed',String(b===btn)));
  previewCreate630();
}));
function estimate() {
  const b = Number($('start').elements.budget.value);
  const a = config?.activation_q ?? 10;
  const r = config?.minute_q ?? 1;
  text('estimate', b<=a?'Budget must exceed the activation charge of '+a+' Q.':(r>0?'Activation: '+a+' Q · Usage budget: '+Math.max(0,b-a)+' Q · Estimated '+Math.max(0,(b-a)/r).toFixed(1)+' participant-minutes.':'Activation: '+a+' Q · No per-minute charge configured.')+' Unused Q is automatically returned after closure.');
}

async function memberAction(uid, act) {
  try {
    await api('/meetings/' + m.id + '/members/' + uid, { action: act });
    sendRoomSignal({ type: 'sync' });
    await refresh();
  } catch (e) { notice(e.message); }
}

async function runBulk(act, lockUnmute) {
  try {
    await api('/meetings/' + m.id + '/bulk', { action: act, lock_unmute: !!lockUnmute });
    sendRoomSignal({ type: 'sync' });
    notice(act === 'ADMIT_ALL' ? 'Admitted all waiting guests' : act === 'MUTE_ALL' ? (lockUnmute ? 'Muted all & locked guest mics' : 'Muted all guests') : 'Updated room');
    await refresh();
  } catch (e) { notice(e.message); }
}

async function saveControls(patch) {
  try {
    await api('/meetings/' + m.id + '/controls', patch, 'PUT');
    sendRoomSignal({ type: 'sync' });
    await refresh();
  } catch (e) {
    notice(e.message);
    syncHostControlInputs();
  }
}

function runForm(id, fn) {
  $(id).onsubmit = async e => {
    e.preventDefault();
    const b = e.target.querySelector('button[type="submit"], button:not([type])');
    if (b) b.disabled = true;
    try { await fn(e.target); }
    catch (err) { notice(err.message); }
    finally { if (b) b.disabled = false; }
  };
}

runForm('create', async f => {
  const payload = {
    title: f.elements.title.value,
    scheduled_at: f.elements.scheduled.value ? new Date(f.elements.scheduled.value).toISOString() : null,
    group_id: group,
    waiting: f.elements.waiting.checked,
    passcode: (f.elements.passcode.value || '').trim(),
    max_people: f.elements.max_people.value ? Number(f.elements.max_people.value) : null,
    max_minutes: f.elements.max_minutes.value ? Number(f.elements.max_minutes.value) : null,
    chat_mode: f.elements.chat_mode.value || 'ALL',
    allow_unmute: f.elements.allow_unmute.checked,
    allow_video: f.elements.allow_video.checked,
    allow_screen_share: f.elements.allow_screen_share.checked,
    ai_summary_enabled: f.elements.ai_summary_enabled.checked
  };
  const d = await api('/meetings', payload);
  await open(d.id);
});
runForm('joinLink', async f => {
  const id = parse(f.elements.code.value.trim());
  if (!id) throw Error('Invalid meeting link or code');
  await open(id);
});
runForm('start', async f => {
  if (!confirm('Place ' + f.elements.budget.value + ' Q on hold from Q Economy?')) return;
  await api('/meetings/' + m.id + '/start', { budget_q: Number(f.elements.budget.value) });
  await refresh();
  await connect();
});

let topupRequest = null;
async function doTopup(amount) {
  if (!confirm('Hold an additional ' + amount + ' Q?')) return;
  if (!topupRequest || topupRequest.amount !== amount) topupRequest = { amount, id: crypto.randomUUID() };
  await api('/meetings/' + m.id + '/topup', { budget_q: amount, request_id: topupRequest.id });
  topupRequest = null;
  notice('Added ' + amount + ' Q to budget hold');
  await refresh();
}
runForm('topup', async f => { await doTopup(Number(f.elements.budget.value)); });
$('quickTop50').onclick = () => doTopup(50).catch(e => notice(e.message));
$('quickTop100').onclick = () => doTopup(100).catch(e => notice(e.message));

runForm('chatForm', async f => {
  const inp = $('chatInput');
  const txt = inp.value.trim();
  if (!txt) return;
  inp.value = '';
  await api('/meetings/' + m.id + '/chat', { text: txt });
  sendRoomSignal({ type: 'sync' });
  await refresh();
});

runForm('pollForm', async f => {
  const opts = [f.elements.opt1.value, f.elements.opt2.value, f.elements.opt3.value, f.elements.opt4.value].map(s => s.trim()).filter(Boolean);
  await api('/meetings/' + m.id + '/polls', { question: f.elements.question.value.trim(), options: opts });
  f.reset();
  sendRoomSignal({ type: 'sync' });
  notice('Live poll launched');
  await refresh();
});

$('start').elements.budget.oninput = estimate;

// Host Controls bindings
$('ctlLocked').onchange = e => saveControls({ locked: e.target.checked });
$('ctlWaiting').onchange = e => saveControls({ waiting: e.target.checked });
$('ctlUnmute').onchange = e => saveControls({ allow_unmute: e.target.checked });
$('ctlVideo').onchange = e => saveControls({ allow_video: e.target.checked });
$('ctlShare').onchange = e => saveControls({ allow_screen_share: e.target.checked });
$('ctlChatMode').onchange = e => saveControls({ chat_mode: e.target.value });
$('ctlAiSummary').onchange = e => saveControls({ ai_summary_enabled: e.target.checked });
$('ctlPassSave').onclick = () => saveControls({ passcode: $('ctlPassInput').value.trim() }).then(() => { $('ctlPassInput').value = ''; notice('Passcode updated'); });

$('admitAllBtn').onclick = () => runBulk('ADMIT_ALL');
$('lobbyAdmitAll').onclick = () => runBulk('ADMIT_ALL');
$('denyAllBtn').onclick = () => runBulk('DENY_ALL');
$('muteAllBtn').onclick = () => runBulk('MUTE_ALL', false);
$('muteLockBtn').onclick = () => runBulk('MUTE_ALL', true);
$('stopSharesBtn').onclick = () => runBulk('STOP_GUEST_SHARES');
$('lowerAllHandsBtn').onclick = () => runBulk('LOWER_ALL_HANDS');
$('clearSpotlightBtn').onclick = () => saveControls({ spotlight_user_id: 0 });

// Summary & CSV Export
async function runSummary(postToGroup, targetOutId) {
  try {
    notice('Generating Q Meeting summary…');
    const d = await api('/meetings/' + m.id + '/summary', { post_to_group: !!postToGroup });
    text(targetOutId, d.summary);
    set(targetOutId, true);
    notice(d.posted_to_group ? 'Q Summary generated and posted to Group!' : 'Q Summary ready');
    await refresh();
  } catch (e) { notice(e.message); }
}
async function downloadCsv() {
  try {
    const d = await api('/meetings/' + m.id + '/attendance');
    if (native && navigator.clipboard) {
      await navigator.clipboard.writeText(d.csv);
      notice('Attendance CSV copied to clipboard');
      return;
    }
    const blob = new Blob([d.csv], { type: 'text/csv;charset=utf-8' });
    const url = URL.createObjectURL(blob);
    const a = document.createElement('a');
    a.href = url;
    a.download = 'lemmiq-attendance-' + m.id.slice(0, 8) + '.csv';
    document.body.append(a);
    a.click();
    a.remove();
    setTimeout(() => URL.revokeObjectURL(url), 1000);
    notice('Attendance CSV downloaded');
  } catch (e) { notice(e.message); }
}
$('genSummaryBtn').onclick = () => runSummary(false, 'summaryOutput');
$('postSummaryGroupBtn').onclick = () => runSummary(true, 'summaryOutput');
$('liveSummaryBtn').onclick = () => runSummary(false, 'liveSummaryOut');
$('exportCsvBtn').onclick = downloadCsv;
$('liveCsvBtn').onclick = downloadCsv;

async function copyInvite() {
  if (!current) return;
  try {
    await navigator.clipboard.writeText(link(current));
    notice('Meeting invite link copied');
  } catch { notice('Copy the link displayed in the invite box'); }
}
$('copy').onclick = copyInvite;
$('roomCopy').onclick = copyInvite;
$('shareLink').onclick = async () => {
  if (!current || typeof navigator.share !== 'function') return;
  try { await navigator.share({ title: m?.title || 'LEMMIQ Q Meeting', url: link(current) }); } catch {}
};

async function endMeeting() {
  if (!confirm('End meeting for everyone?')) return;
  try {
    await api('/meetings/' + current + '/end', {});
    sendRoomSignal({ type: 'sync' });
    await disconnect();
    await refresh();
  } catch (e) { notice(e.message); }
}
$('end').onclick = endMeeting;
$('roomEnd').onclick = endMeeting;
$('homeBtn').onclick = home;
$('join').onclick = connect;
$('leave').onclick = async () => { await disconnect(); await refresh(); };

// Unified Tabbed Room Drawer
function openDrawer(tab) {
  activeDrawerTab = tab || 'people';
  if (activeDrawerTab === 'host' && !m?.is_mod) activeDrawerTab = 'people';
  document.querySelectorAll('[data-dtab]').forEach(b => b.classList.toggle('active', b.dataset.dtab === activeDrawerTab));
  set('panelPeople', activeDrawerTab === 'people');
  set('panelHost', activeDrawerTab === 'host');
  set('panelChat', activeDrawerTab === 'chat');
  set('panelPolls', activeDrawerTab === 'polls');
  if (activeDrawerTab === 'chat' && m) {
    seenChatCount = (m.chat || []).length;
    set('chatBadge', false);
  }
  set('peopleDrawer', true);
}
document.querySelectorAll('[data-dtab]').forEach(b => { b.onclick = () => openDrawer(b.dataset.dtab); });
$('peopleBtn').onclick = () => openDrawer('people');
$('dockPeople').onclick = () => openDrawer('people');
$('hostBtn').onclick = () => openDrawer('host');
$('chatBtn').onclick = () => openDrawer('chat');
$('pollsBtn').onclick = () => openDrawer('polls');
$('closeDrawer').onclick = () => set('peopleDrawer', false);
$('peopleDrawer').onclick = e => { if (e.target === $('peopleDrawer')) set('peopleDrawer', false); };

// Raise Hand & Emoji Reactions
$('handBtn').onclick = async () => {
  if (!room || !m) return;
  try {
    const next = !m.hand_raised;
    await api('/meetings/' + m.id + '/hand', { raised: next });
    sendRoomSignal({ type: 'sync' });
    notice(next ? '✋ Hand raised — host notified' : 'Hand lowered');
    await refresh();
  } catch (e) { notice(e.message); }
};
$('reactBtn').onclick = () => set('reactPopover', $('reactPopover').hidden);
document.querySelectorAll('.react-pick').forEach(btn => {
  btn.onclick = () => {
    const em = btn.dataset.emoji || '👍';
    set('reactPopover', false);
    const myName = room?.localParticipant?.name || 'You';
    showFloatingReaction(em, myName);
    sendRoomSignal({ type: 'react', emoji: em, name: myName });
  };
});

function setDockBtn(id, active, label, activeClass) {
  const b = $(id);
  if (!b) return;
  b.classList.remove('on', 'sharing', 'hand-on');
  if (active) b.classList.add(activeClass || 'on');
  b.setAttribute('aria-pressed', active ? 'true' : 'false');
  const lbl = b.querySelector('.dock-lbl');
  if (lbl) lbl.textContent = label;
}

function isScreenPub(pub) {
  const srcEnum = window.LivekitClient?.Track?.Source?.ScreenShare;
  return pub.source === srcEnum || pub.source === 'screen_share' || pub.trackName === 'screen';
}

function participantUid(p) {
  const id = String(p?.identity || '');
  return id.startsWith('u:') ? Number(id.slice(2)) : 0;
}

function renderTracks() {
  if (!room) return;
  const grid = $('grid');
  const stageVideo = $('stageVideo');
  const audioSink = $('audioSink');
  grid.replaceChildren();
  stageVideo.replaceChildren();
  audioSink.replaceChildren();

  const participants = [room.localParticipant, ...room.remoteParticipants.values()];
  // Move spotlighted participant first in grid so spotlight takes hero span!
  const spotId = m?.spotlight_user_id || 0;
  if (spotId) {
    participants.sort((a, b) => (participantUid(b) === spotId ? 1 : 0) - (participantUid(a) === spotId ? 1 : 0));
  }
  grid.classList.toggle('single', participants.length === 1);

  const raisedSet = new Set((m?.raised_hands || []).map(h => h.user_id));
  let activeScreen = null;

  for (const p of participants) {
    const isLocal = p === room.localParticipant;
    const uid = participantUid(p);
    let camTrack = null;
    for (const pub of p.trackPublications.values()) {
      if (!pub.track) continue;
      if (pub.kind === 'audio' && !isLocal) {
        const audioEl = pub.track.attach();
        audioEl.autoplay = true;
        audioSink.append(audioEl);
        continue;
      }
      if (pub.kind === 'video') {
        if (isScreenPub(pub)) {
          if (!pub.isMuted) activeScreen = { pub, participant: p, isLocal };
        } else if (!pub.isMuted) {
          camTrack = pub.track;
        }
      }
    }

    const isSpot = spotId && uid === spotId;
    const tile = make('div', '', grid, 'tile' + (isLocal ? ' local' : '') + (isSpot ? ' spotlight' : ''));
    if (camTrack) {
      const v = camTrack.attach();
      v.playsInline = true;
      v.autoplay = true;
      if (isLocal) v.muted = true;
      tile.append(v);
    } else {
      make('div', initials(p.name || (isLocal ? 'You' : 'Guest')), tile, 'tile-av');
    }
    if (isSpot) make('div', '📌 Spotlight', tile, 'tile-top-badge');
    else if (raisedSet.has(uid)) make('div', '✋ Hand raised', tile, 'tile-top-badge');
    const micState = p.isMicrophoneEnabled ? '🎙️' : '🔇';
    make('div', micState + ' ' + (p.name || 'Participant') + (isLocal ? ' (You)' : ''), tile, 'tile-tag');
  }

  if (activeScreen) {
    const v = activeScreen.pub.track.attach();
    v.playsInline = true;
    v.autoplay = true;
    v.muted = true;
    stageVideo.append(v);
    text('stageLabel', '🖥️ ' + (activeScreen.isLocal ? 'You are presenting' : (activeScreen.participant.name || 'Participant') + ' is presenting'));
    set('stopPresentBtn', activeScreen.isLocal || !!m?.is_mod);
    set('changeSlideBtn', activeScreen.isLocal && screenMode === 'canvas');
    set('stage', true);
    $('media').classList.add('presenting');
  } else {
    set('stage', false);
    $('media').classList.remove('presenting');
  }

  const micLocked = !!(m && !m.is_mod && !m.allow_unmute && !m.can_speak);
  const camLocked = !!(m && !m.is_mod && !m.allow_video);
  const shareLocked = !!(m && !m.is_mod && !m.allow_screen_share);
  $('mic').disabled = micLocked && !room.localParticipant.isMicrophoneEnabled;
  $('cam').disabled = camLocked && !room.localParticipant.isCameraEnabled;
  $('screen').disabled = shareLocked && !(screenPub || room.localParticipant.isScreenShareEnabled);

  setDockBtn('mic', !!room.localParticipant.isMicrophoneEnabled, micLocked ? 'Locked' : (room.localParticipant.isMicrophoneEnabled ? 'Mic on' : 'Mic off'), 'on');
  setDockBtn('cam', !!room.localParticipant.isCameraEnabled, camLocked ? 'Locked' : (room.localParticipant.isCameraEnabled ? 'Cam on' : 'Cam off'), 'on');
  const sharing = !!(screenPub || room.localParticipant.isScreenShareEnabled);
  setDockBtn('screen', sharing, shareLocked ? 'Host only' : (sharing ? 'Stop' : 'Share'), 'sharing');
}

async function connect() {
  if (joining || room || !current) return;
  joining = true;
  $('join').disabled = true;
  try {
    const id = current;
    const passcode = ($('joinPasscode')?.value || '').trim();
    const d = await api('/meetings/' + id + '/join', { passcode });
    if (d.admission !== 'ADMITTED') {
      if (d.admission === 'WAITING') {
        wasWaiting = true;
        notice('Waiting for host approval — you will join automatically once admitted.', true);
      } else {
        notice('Admission not granted.');
      }
      await refresh();
      return;
    }
    wasWaiting = false;
    if (!window.LivekitClient) throw Error('Meeting media unavailable.');
    const { Room, RoomEvent } = window.LivekitClient;
    const r = new Room({ adaptiveStream: true, dynacast: true });
    room = r;

    const events = [
      RoomEvent.TrackSubscribed, RoomEvent.TrackUnsubscribed,
      RoomEvent.TrackMuted, RoomEvent.TrackUnmuted,
      RoomEvent.LocalTrackPublished, RoomEvent.LocalTrackUnpublished,
      RoomEvent.ParticipantConnected, RoomEvent.ParticipantDisconnected
    ];
    for (const evt of events) { if (evt) r.on(evt, renderTracks); }
    r.on(RoomEvent.LocalTrackUnpublished, pub => {
      if (pub && isScreenPub(pub)) cleanupLocalScreen();
      renderTracks();
    });
    if (RoomEvent.DataReceived) {
      r.on(RoomEvent.DataReceived, payload => {
        try {
          const msg = JSON.parse(new TextDecoder().decode(payload));
          if (msg.type === 'react' && msg.emoji) showFloatingReaction(msg.emoji, msg.name || '');
          else if (msg.type === 'sync') refresh();
        } catch {}
      });
    }
    r.on(RoomEvent.Disconnected, () => {
      if (room === r) {
        cleanupLocalScreen();
        room = null;
        document.body.classList.remove('in-call');
        set('media', false);
        set('leave', false);
        set('roomEnd', false);
        set('peopleDrawer', false);
        set('presentModal', false);
        set('reactPopover', false);
        set('join', m?.status === 'OPEN');
        notice('Disconnected from meeting');
        releaseWake();
      }
    });

    await r.connect(d.ws_url, d.token);
    if (current !== id) { await r.disconnect(); return; }
    document.body.classList.add('in-call');
    set('media', true);
    set('leave', true);
    set('roomEnd', m?.is_host && m?.status === 'OPEN');
    set('join', false);
    await r.startAudio().catch(() => {});
    renderTracks();
    notice('Connected · Mic and camera are off until enabled');
    try { wake = await navigator.wakeLock?.request('screen'); } catch {}
  } catch (e) {
    await disconnect();
    notice(e.message, true);
  } finally {
    joining = false;
    $('join').disabled = false;
  }
}

function releaseWake() { wake?.release().catch(() => {}); wake = null; }

function cleanupLocalScreen() {
  clearInterval(canvasHeartbeat);
  canvasHeartbeat = null;
  if (screenStream) {
    try { screenStream.getTracks().forEach(t => t.stop()); } catch {}
    screenStream = null;
  }
  screenPub = null;
  screenMode = null;
}

async function stopScreenShare() {
  if (!room) { cleanupLocalScreen(); return; }
  // If host clicks Stop sharing on a guest's presentation
  if (!screenPub && !room.localParticipant.isScreenShareEnabled && m?.is_mod) {
    await runBulk('STOP_GUEST_SHARES');
    return;
  }
  try {
    if (screenPub?.track) await room.localParticipant.unpublishTrack(screenPub.track, true);
    else if (room.localParticipant.isScreenShareEnabled) await room.localParticipant.setScreenShareEnabled(false);
  } catch {}
  cleanupLocalScreen();
  renderTracks();
  notice('Screen sharing stopped');
}

async function disconnect() {
  cleanupLocalScreen();
  const r = room;
  room = null;
  if (r) { try { await r.disconnect(); } catch {} }
  document.body.classList.remove('in-call');
  $('grid').replaceChildren();
  $('stageVideo').replaceChildren();
  $('audioSink').replaceChildren();
  set('stage', false);
  set('media', false);
  set('leave', false);
  set('roomEnd', false);
  set('peopleDrawer', false);
  set('presentModal', false);
  set('reactPopover', false);
  releaseWake();
}

/* --- Presentation Canvas (Photo / Slide / Live Whiteboard for Mobile & Android) --- */
const canvas = $('presentCanvas');
const ctx = canvas.getContext('2d');

function resetCanvasBackground(labelText) {
  ctx.fillStyle = '#0d1122';
  ctx.fillRect(0, 0, canvas.width, canvas.height);
  if (boardImage) {
    const scale = Math.min(canvas.width / boardImage.width, canvas.height / boardImage.height);
    const w = boardImage.width * scale;
    const h = boardImage.height * scale;
    ctx.drawImage(boardImage, (canvas.width - w) / 2, (canvas.height - h) / 2, w, h);
  } else if (labelText) {
    ctx.fillStyle = '#9ea6c4';
    ctx.font = '600 32px system-ui, -apple-system, sans-serif';
    ctx.textAlign = 'center';
    ctx.textBaseline = 'middle';
    ctx.fillText(labelText, canvas.width / 2, canvas.height / 2);
  }
}

function setPresentTab(tab) {
  presentTab = tab;
  $('tabSlide').classList.toggle('active', tab === 'slide');
  $('tabBoard').classList.toggle('active', tab === 'board');
  set('slideBar', tab === 'slide');
  set('boardBar', tab === 'board');
  if (tab === 'board') { boardImage = null; resetCanvasBackground(''); }
  else if (!boardImage) resetCanvasBackground('Choose a photo or slide above — or draw here');
}

function canvasPoint(e) {
  const rect = canvas.getBoundingClientRect();
  return { x: (e.clientX - rect.left) * (canvas.width / rect.width), y: (e.clientY - rect.top) * (canvas.height / rect.height) };
}
canvas.addEventListener('pointerdown', e => { drawing = true; lastPt = canvasPoint(e); canvas.setPointerCapture(e.pointerId); });
canvas.addEventListener('pointermove', e => {
  if (!drawing || !lastPt) return;
  const pt = canvasPoint(e);
  ctx.strokeStyle = penColor;
  ctx.lineWidth = 5;
  ctx.lineCap = 'round';
  ctx.lineJoin = 'round';
  ctx.beginPath();
  ctx.moveTo(lastPt.x, lastPt.y);
  ctx.lineTo(pt.x, pt.y);
  ctx.stroke();
  lastPt = pt;
});
const endDraw = () => { drawing = false; lastPt = null; };
canvas.addEventListener('pointerup', endDraw);
canvas.addEventListener('pointercancel', endDraw);

$('tabSlide').onclick = () => setPresentTab('slide');
$('tabBoard').onclick = () => setPresentTab('board');
$('clearSlide').onclick = () => { boardImage = null; resetCanvasBackground('Choose a photo or slide above — or draw here'); };
$('clearBoard').onclick = () => { boardImage = null; resetCanvasBackground(''); };
document.querySelectorAll('.pen-dot').forEach(dot => {
  dot.onclick = () => {
    penColor = dot.dataset.pen || '#ffffff';
    document.querySelectorAll('.pen-dot').forEach(d => d.classList.toggle('active', d === dot));
  };
});

$('presentFile').onchange = e => {
  const file = e.target.files?.[0];
  if (!file) return;
  const url = URL.createObjectURL(file);
  const img = new Image();
  img.onload = () => { boardImage = img; resetCanvasBackground(''); URL.revokeObjectURL(url); };
  img.onerror = () => { URL.revokeObjectURL(url); notice('Could not load that image'); };
  img.src = url;
  e.target.value = '';
};

function openPresentModal() {
  if (!boardImage && presentTab === 'slide') resetCanvasBackground('Choose a photo or slide above — or draw here');
  set('presentModal', true);
}
$('closePresent').onclick = () => set('presentModal', false);
$('cancelPresentBtn').onclick = () => set('presentModal', false);
$('changeSlideBtn').onclick = openPresentModal;
$('stopPresentBtn').onclick = stopScreenShare;

async function startCanvasPresent() {
  if (!room) return;
  if (typeof canvas.captureStream !== 'function') { notice('Live presentation is not supported in this browser.'); return; }
  set('presentModal', false);
  if (screenMode === 'canvas' && screenPub) { notice('Presentation updated'); return; }
  await stopScreenShare();
  const stream = canvas.captureStream(15);
  const vTrack = stream.getVideoTracks()[0];
  if (!vTrack) throw Error('Could not start presentation stream');
  vTrack.addEventListener('ended', () => stopScreenShare());
  const src = window.LivekitClient?.Track?.Source?.ScreenShare || 'screen_share';
  screenStream = stream;
  screenMode = 'canvas';
  screenPub = await room.localParticipant.publishTrack(vTrack, { name: 'screen', source: src, simulcast: false });
  canvasHeartbeat = setInterval(() => { ctx.fillStyle = 'rgba(255,255,255,0.004)'; ctx.fillRect(0, 0, 1, 1); }, 1000);
  renderTracks();
  notice('Presenting live to the meeting');
}

$('startPresentBtn').onclick = async () => {
  try { await startCanvasPresent(); }
  catch (e) { cleanupLocalScreen(); renderTracks(); notice('Could not start presenting: ' + e.message); }
};

async function startScreenShare() {
  if (!room) return;
  if (screenPub || room.localParticipant.isScreenShareEnabled) { await stopScreenShare(); return; }
  if (m && !m.is_mod && !m.allow_screen_share) { notice('Only the host and co-hosts can share screen in this meeting.'); return; }
  const canDisplay = !native && !!(navigator.mediaDevices && typeof navigator.mediaDevices.getDisplayMedia === 'function');
  if (!canDisplay) { openPresentModal(); return; }
  try {
    const stream = await navigator.mediaDevices.getDisplayMedia({ video: { cursor: 'always', frameRate: { ideal: 15, max: 30 } }, audio: false });
    const vTrack = stream.getVideoTracks()[0];
    if (!vTrack) { stream.getTracks().forEach(t => t.stop()); throw Error('No screen video track selected'); }
    vTrack.addEventListener('ended', () => { stopScreenShare(); });
    const src = window.LivekitClient?.Track?.Source?.ScreenShare || 'screen_share';
    screenStream = stream;
    screenMode = 'display';
    screenPub = await room.localParticipant.publishTrack(vTrack, { name: 'screen', source: src, simulcast: false });
    renderTracks();
    notice('Sharing your screen');
  } catch (e) {
    cleanupLocalScreen();
    renderTracks();
    const name = e?.name || '';
    if (name === 'NotAllowedError' || name === 'AbortError') notice('Screen share cancelled');
    else openPresentModal();
  }
}

$('mic').onclick = async () => {
  try {
    if (!room) return;
    if (m && !m.is_mod && !m.allow_unmute && !m.can_speak && !room.localParticipant.isMicrophoneEnabled) {
      notice('Host locked guest mics — tap ✋ Hand to request speaking');
      return;
    }
    const on = !room.localParticipant.isMicrophoneEnabled;
    await room.localParticipant.setMicrophoneEnabled(on);
    renderTracks();
  } catch (e) { notice(e.message); }
};
$('cam').onclick = async () => {
  try {
    if (!room) return;
    if (m && !m.is_mod && !m.allow_video && !room.localParticipant.isCameraEnabled) {
      notice('Host turned off guest cameras for this meeting');
      return;
    }
    const on = !room.localParticipant.isCameraEnabled;
    await room.localParticipant.setCameraEnabled(on);
    renderTracks();
  } catch (e) { notice(e.message); }
};
$('screen').onclick = startScreenShare;
$('layout').onclick = () => {
  const speaker = $('grid').classList.toggle('speaker');
  setDockBtn('layout', speaker, speaker ? 'Gallery' : 'Speaker', 'on');
};

window.addEventListener('pagehide', () => { disconnect(); });
window.addEventListener('storage', e => {
  if (!native && e.key === 'lemmiq_token' && e.newValue !== token) {
    token = '';
    disconnect();
    clearInterval(timer);
    notice('Session ended. Return to LEMMIQ.', true);
  }
});

if (native) {
  $('back').textContent = '‹ Close';
  $('back').href = 'https://meeting-exit.invalid/';
  window.addEventListener('message', e => {
    if (e.source === null && typeof e.data === 'string' && e.data.startsWith('LEMMIQ610:') && !token) {
      token = e.data.slice(10);
      init();
    }
  });
} else {
  if (!token) {
    const id = parse(location.hash.slice(1));
    if (id) sessionStorage.setItem('meeting610.pending', id);
    notice('Sign in to LEMMIQ using the link above. Your meeting invite will be retained.', true);
    set('home', false);
  } else {
    init();
  }
}
