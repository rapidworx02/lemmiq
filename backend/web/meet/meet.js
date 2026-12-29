'use strict';
const $ = id => document.getElementById(id);
const params = new URLSearchParams(location.search);
const native = params.has('native');
const group = Number(params.get('group')) || null;

let token = native ? '' : (localStorage.getItem('lemmiq_token') || '');
let config = null, current = null, m = null, room = null, timer = null;
let joining = false, lastAlert = -1, wake = null, noticeTimer = null;
let screenPub = null, screenStream = null, screenMode = null; // 'display' | 'canvas'
let canvasHeartbeat = null, boardImage = null, presentTab = 'slide', penColor = '#ffffff';
let drawing = false, lastPt = null;

function notice(msg, sticky) {
  const el = $('notice');
  if (!el) return;
  clearTimeout(noticeTimer);
  el.textContent = msg || '';
  if (msg && !sticky && document.body.classList.contains('in-call')) {
    noticeTimer = setTimeout(() => { if (el.textContent === msg) el.textContent = ''; }, 4200);
  }
}

function set(id, visible) {
  const el = $(id);
  if (el) el.hidden = !visible;
}
function text(id, val) {
  const el = $(id);
  if (el) el.textContent = val;
}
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
  const b = make('button', label, parent, cls || 'btn ghost sm');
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

async function api(path, body) {
  const t = token;
  if (!t) throw Error('Sign in to LEMMIQ first.');
  const r = await fetch('/v610' + path, {
    method: body === undefined ? 'GET' : 'POST',
    headers: { Authorization: 'Bearer ' + t, ...(body !== undefined ? { 'Content-Type': 'application/json' } : {}) },
    body: body === undefined ? undefined : JSON.stringify(body),
    cache: 'no-store'
  });
  const d = await r.json().catch(() => ({}));
  if (t !== token) throw Error('Session changed');
  if (!r.ok) throw Error(typeof d.detail === 'string' ? d.detail : 'Request failed (' + r.status + ')');
  return d;
}

async function init() {
  try {
    config = await api('/config');
    const bal = typeof config.q_balance === 'number' ? ' · Your Q balance: ' + config.q_balance.toLocaleString() + ' Q' : '';
    text('pricing', config.meetings
      ? 'Host rate: ' + config.activation_q + ' Q activation · ' + config.minute_q + ' Q/min per participant (up to ' + config.max_people + ' people / ' + config.max_minutes + ' min)' + bal + '. Unused Q budget is released automatically when the meeting ends.'
      : 'Q Meetings are currently disabled by admin.');
    $('createBtn').disabled = !config.meetings;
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
        make('span', x.title || 'LEMMIQ meeting', main, 'history-title');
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
  location.hash = id;
  text('title', 'Loading meeting…');
  text('status', '');
  text('link', link(id));
  text('billing', '');
  set('statusBadge', false);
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
    m = d;
    draw();
    if (m.status === 'ENDING' || m.status === 'ENDED') await disconnect();
  } catch (e) {
    notice(e.message);
  }
}

function renderMemberList(container) {
  container.replaceChildren();
  const members = m.members || [];
  if (!members.length) {
    make('p', 'No participants have joined yet.', container, 'muted');
    return;
  }
  for (const p of members) {
    const el = make('div', '', container, 'member');
    const info = make('div', '', el, 'member-info');
    make('div', initials(p.name), info, 'member-av');
    const metaWrap = make('div', '', info);
    make('div', p.name || 'Participant', metaWrap, 'member-name');
    make('div', p.role + ' · ' + p.status, metaWrap, 'member-meta');
    if (p.user_id === m.host_id || m.status !== 'OPEN') continue;
    const acts = make('div', '', el, 'member-actions');
    if (p.status === 'WAITING') button(acts, 'Admit', () => action(p, 'ADMIT'), 'btn primary sm');
    if (p.status === 'ADMITTED') {
      button(acts, 'Mute', () => action(p, 'MUTE'), 'btn ghost sm');
      if (m.is_host) button(acts, p.role === 'COHOST' ? 'Remove co-host' : 'Co-host', () => action(p, p.role === 'COHOST' ? 'GUEST' : 'COHOST'), 'btn ghost sm');
    }
    if (p.status !== 'REMOVED') button(acts, 'Remove', () => action(p, 'REMOVE'), 'btn danger sm');
  }
}

function draw() {
  const st = String(m.status || '').toUpperCase();
  text('title', m.title || 'LEMMIQ meeting');
  text('roomTitle', m.title || 'LEMMIQ meeting');
  const badge = $('statusBadge');
  badge.textContent = st;
  badge.className = 'status-pill ' + (st === 'OPEN' ? 'open' : st === 'ENDED' ? 'ended' : '');
  set('statusBadge', true);
  const when = m.scheduled_at ? new Date(m.scheduled_at).toLocaleString([], { dateStyle: 'medium', timeStyle: 'short' }) : '';
  text('status', when + ' · ' + m.connected + ' connected');
  text('link', link(m.id));
  set('shareLink', typeof navigator.share === 'function');

  const n = m.budget_percent;
  let billing = '';
  if (m.is_host) {
    billing = 'Budget ' + m.budget_q + ' Q · Used ' + m.spent_q.toFixed(2) + ' Q · ' +
      (m.status === 'ENDED' ? 'Released ' + m.released_q + ' Q' : 'Remaining ' + m.remaining_q.toFixed(2) + ' Q') +
      ' · ' + m.participant_minutes + ' min';
    if (m.status === 'OPEN') {
      const a = n >= 90 ? 90 : n >= 80 ? 80 : n >= 50 ? 50 : -1;
      if (a > lastAlert) {
        lastAlert = a;
        notice('Meeting has used ' + a + '% of its Q budget. Open People to add Q if needed.');
      }
    }
  } else {
    billing = 'Joining is free. Host covers the Q meeting budget.';
  }
  text('billing', billing);
  text('drawerBilling', billing);
  text('roomMeta', m.connected + ' in call' + (m.is_host ? ' · ' + m.remaining_q.toFixed(1) + ' Q left' : ''));

  set('start', m.is_host && m.status === 'SCHEDULED');
  set('topup', m.is_host && m.status === 'OPEN');
  set('join', m.status === 'OPEN' && !room && m.admission !== 'REMOVED');
  $('join').textContent = m.admission === 'WAITING' ? 'Check waiting-room approval' : 'Join meeting';
  set('end', m.is_host && ['OPEN', 'SCHEDULED'].includes(m.status));
  set('roomEnd', m.is_host && m.status === 'OPEN' && !!room);
  set('leave', !!room);

  if (m.status === 'ENDING') notice('Ending meeting and reconciling held Q…', true);
  if (m.status === 'ENDED') notice(m.end_reason || 'Meeting ended', true);

  const waitingCount = (m.members || []).filter(p => p.status === 'WAITING').length;
  text('waitBadge', String(waitingCount));
  set('waitBadge', waitingCount > 0);
  set('lobbyPeopleCard', (m.members || []).length > 0);
  renderMemberList($('participantsLobby'));
  renderMemberList($('participants'));
  estimate();
}

function estimate() {
  const b = Number($('start').elements.budget.value);
  const a = config?.activation_q ?? 10;
  const r = config?.minute_q ?? 1;
  text('estimate', 'Estimated ' + Math.max(0, (b - a) / r).toFixed(1) + ' participant-minutes. Unused Q is automatically returned after closure.');
}

async function action(p, act) {
  try {
    await api('/meetings/' + m.id + '/members/' + p.user_id, { action: act });
    await refresh();
  } catch (e) {
    notice(e.message);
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
  const d = await api('/meetings', {
    title: f.elements.title.value,
    scheduled_at: f.elements.scheduled.value ? new Date(f.elements.scheduled.value).toISOString() : null,
    group_id: group,
    waiting: f.elements.waiting.checked
  });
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
runForm('topup', async f => {
  const amount = Number(f.elements.budget.value);
  if (!confirm('Hold an additional ' + amount + ' Q?')) return;
  if (!topupRequest || topupRequest.amount !== amount) topupRequest = { amount, id: crypto.randomUUID() };
  await api('/meetings/' + m.id + '/topup', { budget_q: amount, request_id: topupRequest.id });
  topupRequest = null;
  notice('Added ' + amount + ' Q to budget hold');
  await refresh();
});
$('start').elements.budget.oninput = estimate;

async function copyInvite() {
  if (!current) return;
  try {
    await navigator.clipboard.writeText(link(current));
    notice('Meeting invite link copied');
  } catch {
    notice('Copy the link displayed in the invite box');
  }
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
    await disconnect();
    await refresh();
  } catch (e) {
    notice(e.message);
  }
}
$('end').onclick = endMeeting;
$('roomEnd').onclick = endMeeting;
$('homeBtn').onclick = home;
$('join').onclick = connect;
$('leave').onclick = async () => { await disconnect(); await refresh(); };

$('peopleBtn').onclick = () => set('peopleDrawer', true);
$('dockPeople').onclick = () => set('peopleDrawer', true);
$('closeDrawer').onclick = () => set('peopleDrawer', false);
$('peopleDrawer').onclick = e => { if (e.target === $('peopleDrawer')) set('peopleDrawer', false); };

function setDockBtn(id, active, label, activeClass) {
  const b = $(id);
  if (!b) return;
  b.classList.remove('on', 'sharing');
  if (active) b.classList.add(activeClass || 'on');
  b.setAttribute('aria-pressed', active ? 'true' : 'false');
  const lbl = b.querySelector('.dock-lbl');
  if (lbl) lbl.textContent = label;
}

function isScreenPub(pub) {
  const srcEnum = window.LivekitClient?.Track?.Source?.ScreenShare;
  return pub.source === srcEnum || pub.source === 'screen_share' || pub.trackName === 'screen';
}

function renderTracks() {
  if (!room) return;
  const grid = $('grid');
  const stage = $('stage');
  const stageVideo = $('stageVideo');
  const audioSink = $('audioSink');
  grid.replaceChildren();
  stageVideo.replaceChildren();
  audioSink.replaceChildren();

  const participants = [room.localParticipant, ...room.remoteParticipants.values()];
  grid.classList.toggle('single', participants.length === 1);

  let activeScreen = null;

  for (const p of participants) {
    const isLocal = p === room.localParticipant;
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

    const tile = make('div', '', grid, 'tile' + (isLocal ? ' local' : ''));
    if (camTrack) {
      const v = camTrack.attach();
      v.playsInline = true;
      v.autoplay = true;
      if (isLocal) v.muted = true;
      tile.append(v);
    } else {
      make('div', initials(p.name || (isLocal ? 'You' : 'Guest')), tile, 'tile-av');
    }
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
    set('stopPresentBtn', activeScreen.isLocal);
    set('changeSlideBtn', activeScreen.isLocal && screenMode === 'canvas');
    set('stage', true);
    $('media').classList.add('presenting');
  } else {
    set('stage', false);
    $('media').classList.remove('presenting');
  }

  setDockBtn('mic', !!room.localParticipant.isMicrophoneEnabled, room.localParticipant.isMicrophoneEnabled ? 'Mic on' : 'Mic off', 'on');
  setDockBtn('cam', !!room.localParticipant.isCameraEnabled, room.localParticipant.isCameraEnabled ? 'Cam on' : 'Cam off', 'on');
  const sharing = !!(screenPub || room.localParticipant.isScreenShareEnabled);
  setDockBtn('screen', sharing, sharing ? 'Stop' : 'Share', 'sharing');
}

async function connect() {
  if (joining || room || !current) return;
  joining = true;
  $('join').disabled = true;
  try {
    const id = current;
    const d = await api('/meetings/' + id + '/join', {});
    if (d.admission !== 'ADMITTED') {
      notice(d.admission === 'WAITING' ? 'Waiting for host approval. Check again after admission.' : 'Admission not granted.');
      await refresh();
      return;
    }
    if (!window.LivekitClient) throw Error('Meeting media unavailable.');
    const { Room, RoomEvent } = window.LivekitClient;
    const r = new Room({ adaptiveStream: true, dynacast: true });
    room = r;

    const events = [
      RoomEvent.TrackSubscribed,
      RoomEvent.TrackUnsubscribed,
      RoomEvent.TrackMuted,
      RoomEvent.TrackUnmuted,
      RoomEvent.LocalTrackPublished,
      RoomEvent.LocalTrackUnpublished,
      RoomEvent.ParticipantConnected,
      RoomEvent.ParticipantDisconnected
    ];
    for (const evt of events) {
      if (evt) r.on(evt, renderTracks);
    }
    r.on(RoomEvent.LocalTrackUnpublished, pub => {
      if (pub && isScreenPub(pub)) cleanupLocalScreen();
      renderTracks();
    });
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

function releaseWake() {
  wake?.release().catch(() => {});
  wake = null;
}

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
  try {
    if (screenPub?.track) {
      await room.localParticipant.unpublishTrack(screenPub.track, true);
    } else if (room.localParticipant.isScreenShareEnabled) {
      await room.localParticipant.setScreenShareEnabled(false);
    }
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
  if (tab === 'board') {
    boardImage = null;
    resetCanvasBackground('');
  } else if (!boardImage) {
    resetCanvasBackground('Choose a photo or slide above — or draw here');
  }
}

function canvasPoint(e) {
  const rect = canvas.getBoundingClientRect();
  return {
    x: (e.clientX - rect.left) * (canvas.width / rect.width),
    y: (e.clientY - rect.top) * (canvas.height / rect.height)
  };
}
canvas.addEventListener('pointerdown', e => {
  drawing = true;
  lastPt = canvasPoint(e);
  canvas.setPointerCapture(e.pointerId);
});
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
  img.onload = () => {
    boardImage = img;
    resetCanvasBackground('');
    URL.revokeObjectURL(url);
  };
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
  if (typeof canvas.captureStream !== 'function') {
    notice('Live presentation is not supported in this browser.');
    return;
  }
  set('presentModal', false);
  if (screenMode === 'canvas' && screenPub) {
    notice('Presentation updated');
    return;
  }
  await stopScreenShare();
  const stream = canvas.captureStream(15);
  const vTrack = stream.getVideoTracks()[0];
  if (!vTrack) throw Error('Could not start presentation stream');
  vTrack.addEventListener('ended', () => stopScreenShare());
  const src = window.LivekitClient?.Track?.Source?.ScreenShare || 'screen_share';
  screenStream = stream;
  screenMode = 'canvas';
  screenPub = await room.localParticipant.publishTrack(vTrack, { name: 'screen', source: src, simulcast: false });
  // Keep video encoder emitting fresh frames for late joiners
  canvasHeartbeat = setInterval(() => {
    ctx.fillStyle = 'rgba(255,255,255,0.004)';
    ctx.fillRect(0, 0, 1, 1);
  }, 1000);
  renderTracks();
  notice('Presenting live to the meeting');
}

$('startPresentBtn').onclick = async () => {
  try { await startCanvasPresent(); }
  catch (e) { cleanupLocalScreen(); renderTracks(); notice('Could not start presenting: ' + e.message); }
};

async function startScreenShare() {
  if (!room) return;
  if (screenPub || room.localParticipant.isScreenShareEnabled) {
    await stopScreenShare();
    return;
  }
  const canDisplay = !native && !!(navigator.mediaDevices && typeof navigator.mediaDevices.getDisplayMedia === 'function');
  if (!canDisplay) {
    openPresentModal();
    return;
  }
  try {
    const stream = await navigator.mediaDevices.getDisplayMedia({
      video: { cursor: 'always', frameRate: { ideal: 15, max: 30 } },
      audio: false
    });
    const vTrack = stream.getVideoTracks()[0];
    if (!vTrack) {
      stream.getTracks().forEach(t => t.stop());
      throw Error('No screen video track selected');
    }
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
    if (name === 'NotAllowedError' || name === 'AbortError') {
      notice('Screen share cancelled');
    } else if (name === 'NotSupportedError' || name === 'TypeError') {
      openPresentModal();
    } else {
      notice('Screen share unavailable (' + (e?.message || name) + ') — opening slide presenter');
      openPresentModal();
    }
  }
}

$('mic').onclick = async () => {
  try {
    if (!room) return;
    const on = !room.localParticipant.isMicrophoneEnabled;
    await room.localParticipant.setMicrophoneEnabled(on);
    renderTracks();
  } catch (e) { notice(e.message); }
};
$('cam').onclick = async () => {
  try {
    if (!room) return;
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
