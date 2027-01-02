/* LEMMIQ V6.0.2 — WhatsApp / Telegram-style Group Invite Links, Polls, Pins, Replies, Reactions, Search & Permissions */
(()=>{
  'use strict';
  const QUICK_EMOJIS = ['👍','❤️','😂','🔥','👏','😮'];
  const PENDING_KEY = 'lemmiq_v602_pending_invite';
  let groupMeta = null;
  let replyTarget = null;

  const byId = id => document.getElementById(id);
  const esc = v => typeof escapeHtml === 'function' ? escapeHtml(v) : String(v ?? '').replace(/[&<>"']/g, c => ({'&':'&amp;','<':'&lt;','>':'&gt;','"':'&quot;',"'":'&#39;'}[c]));

  function extractCodeFromUrlOrHash(){
    const h = String(location.hash || '');
    const m1 = h.match(/join-group=([A-Za-z0-9_-]{4,40})/);
    if (m1) return m1[1];
    const sp = new URLSearchParams(location.search || '');
    const q = sp.get('join_group') || sp.get('join-group') || '';
    if (q) return q.replace(/[^A-Za-z0-9_-]/g, '').slice(0, 40);
    return '';
  }

  function extractCodeFromText(raw){
    const s = String(raw || '').trim();
    const m = s.match(/(?:join-group=|join_group=|\/join-group\/)([A-Za-z0-9_-]{4,40})/);
    if (m) return m[1];
    return s.replace(/[^A-Za-z0-9_-]/g, '').slice(0, 40);
  }

  function clearReply(){
    replyTarget = null;
    const el = byId('groupReplyPreview');
    if (el){ el.classList.add('hidden'); el.innerHTML = ''; }
  }

  function setReply(msg){
    replyTarget = msg;
    const el = byId('groupReplyPreview');
    if (!el) return;
    const sender = msg.sender?.display_name || msg.sender_name || 'Member';
    el.classList.remove('hidden');
    el.innerHTML = `<div><strong>Replying to ${esc(sender)}</strong><div class="micro">${esc((msg.text || '').slice(0, 110))}</div></div><button type="button" class="ghost" id="v602CancelReply">✕</button>`;
    byId('v602CancelReply').onclick = clearReply;
    byId('groupMessageInput')?.focus();
  }

  function jumpToGroupMsg(mid){
    const el = byId('groupMessageList')?.querySelector(`[data-mid="${mid}"]`);
    if (!el) return;
    el.scrollIntoView({ behavior: 'smooth', block: 'center' });
    el.classList.remove('v602-highlight');
    void el.offsetWidth;
    el.classList.add('v602-highlight');
  }

  function renderPinnedBanner(){
    const el = byId('groupPinnedBanner');
    if (!el) return;
    const pin = groupMeta?.pinned;
    if (!pin){
      el.classList.add('hidden');
      el.innerHTML = '';
      return;
    }
    const isAdmin = state.activeGroup?.role === 'ADMIN';
    el.classList.remove('hidden');
    el.innerHTML = `<span>📌</span><div class="v602-pin-body"><strong>Pinned · ${esc(pin.sender_name || 'Member')}</strong><span>${esc(pin.text || '')}</span></div>${isAdmin ? '<button type="button" class="v602-pin-unpin" id="v602UnpinBtn" title="Unpin">✕</button>' : ''}`;
    el.onclick = e => {
      if (e.target.closest('#v602UnpinBtn')) return;
      jumpToGroupMsg(pin.message_id);
    };
    const unpinBtn = byId('v602UnpinBtn');
    if (unpinBtn){
      unpinBtn.onclick = async e => {
        e.stopPropagation();
        try{
          groupMeta = await api(`/v602/groups/${state.activeGroup.id}/pin`, { method:'POST', body:JSON.stringify({ message_id:null }) });
          renderPinnedBanner();
          toast('Message unpinned');
        }catch(err){ toast(err.message, true); }
      };
    }
  }

  function applyAdminsOnlyState(){
    const banner = byId('groupAdminsOnlyBanner');
    const comp = byId('activeGroup')?.querySelector('.composer');
    const pollBtn = byId('groupPollBtn');
    const canSend = !groupMeta || groupMeta.can_send !== false;
    if (banner) banner.classList.toggle('hidden', canSend);
    if (comp) comp.classList.toggle('hidden', !canSend);
    if (pollBtn) pollBtn.disabled = !canSend;
    if (state.activeGroup && groupMeta){
      const desc = groupMeta.description ? ` · ${groupMeta.description.slice(0, 48)}` : '';
      const modeTag = groupMeta.admins_only_send ? ' · 📣 Admins only' : '';
      const metaEl = byId('groupMeta');
      if (metaEl) metaEl.textContent = `${groupMeta.member_count || state.activeGroup.member_count} members · Q ${state.activeGroup.ai_mode}${modeTag}${desc}`;
    }
  }

  function renderPollHtml(poll){
    const opts = (poll.options || []).map(o => `
      <button type="button" class="v602-poll-opt ${o.mine ? 'mine' : ''}" data-v602-poll="${poll.id}" data-v602-opt="${o.index}" ${poll.closed ? 'disabled' : ''}>
        <div class="v602-poll-fill" style="width:${Math.min(100, Number(o.percent || 0))}%"></div>
        <span>${o.mine ? '✓ ' : ''}${esc(o.text)}</span>
        <strong>${o.votes} (${Math.round(o.percent || 0)}%)</strong>
      </button>`).join('');
    return `<div class="v602-poll-card">
      <div class="v602-poll-q">📊 ${esc(poll.question)}</div>
      <div class="v602-poll-sub">${poll.closed ? 'Poll closed' : (poll.allows_multiple ? 'Select one or more' : 'Select one option')} · ${poll.total_votes} vote(s)</div>
      ${opts}
      <div class="v602-poll-foot">
        <span>By ${esc(poll.creator_name || 'Member')}</span>
        ${(!poll.closed && poll.can_close) ? `<button type="button" class="mini" data-v602-close-poll="${poll.id}">Close poll</button>` : ''}
      </div>
    </div>`;
  }

  function decorateGroupMessages(){
    const host = byId('groupMessageList');
    if (!host || !state.activeGroup) return;
    const isAdmin = state.activeGroup.role === 'ADMIN';
    const replies = groupMeta?.replies || {};
    const reactions = groupMeta?.reactions || {};
    const polls = groupMeta?.polls || {};
    const msgById = new Map((state.groupMessages || []).map(m => [String(m.id), m]));

    host.querySelectorAll('.msg[data-mid]').forEach(node => {
      const mid = String(node.dataset.mid || '');
      const msg = msgById.get(mid);
      if (!msg) return;

      // 1. Quote-reply snippet
      const rep = replies[mid];
      if (rep && !node.querySelector('.v602-reply-quote')){
        const qEl = document.createElement('div');
        qEl.className = 'v602-reply-quote';
        qEl.innerHTML = `<strong>${esc(rep.sender_name || 'Member')}</strong><span>${esc(rep.text || '')}</span>`;
        qEl.onclick = () => jumpToGroupMsg(rep.reply_to_id);
        const firstMicro = node.querySelector('.micro');
        if (firstMicro && firstMicro.nextSibling) node.insertBefore(qEl, firstMicro.nextSibling);
        else node.prepend(qEl);
      }

      // 2. Inline Poll card
      const poll = polls[mid];
      if (poll && !node.querySelector('.v602-poll-card')){
        const wrap = document.createElement('div');
        wrap.innerHTML = renderPollHtml(poll);
        const metaDiv = node.querySelector('.meta');
        if (metaDiv) node.insertBefore(wrap.firstElementChild, metaDiv);
        else node.appendChild(wrap.firstElementChild);
      }

      // 3. Emoji reactions row
      const rxList = reactions[mid] || [];
      if (rxList.length && !node.querySelector('.v602-reactions')){
        const rxDiv = document.createElement('div');
        rxDiv.className = 'v602-reactions';
        rxDiv.innerHTML = rxList.map(r => `<button type="button" class="v602-rx-pill ${r.mine ? 'mine' : ''}" data-v602-rx-mid="${mid}" data-v602-rx="${esc(r.emoji)}">${esc(r.emoji)} <span>${r.count}</span></button>`).join('');
        node.appendChild(rxDiv);
      }

      // 4. Compact action buttons (Reply, React, Pin for Admin, Delete)
      if (!node.querySelector('.v602-msg-actions')){
        const msgObj = msgById.get(String(mid));
        const act = document.createElement('div');
        act.className = 'v602-msg-actions';
        act.innerHTML = `${!msgObj?.deleted_for_everyone ? `<button type="button" data-v602-reply="${mid}" title="Reply">↩</button><button type="button" data-v602-react-open="${mid}" title="React">☺</button>${isAdmin ? `<button type="button" data-v602-pin="${mid}" title="Pin message">📌</button>` : ''}` : ''}<button type="button" data-v602-delete="${mid}" title="Delete">🗑</button>`;
        node.appendChild(act);
      }
    });

    // Bind interactive poll votes, close, reactions, reply, pin
    host.querySelectorAll('[data-v602-poll]').forEach(btn => {
      btn.onclick = async () => {
        try{
          const updated = await api(`/v602/groups/${state.activeGroup.id}/polls/${btn.dataset.v602Poll}/vote`, {
            method:'POST', body:JSON.stringify({ option_index: Number(btn.dataset.v602Opt) })
          });
          if (groupMeta && updated.message_id) groupMeta.polls[String(updated.message_id)] = updated;
          renderGroupMessages(false);
        }catch(err){ toast(err.message, true); }
      };
    });
    host.querySelectorAll('[data-v602-close-poll]').forEach(btn => {
      btn.onclick = async () => {
        if (!confirm('Close this poll? Members will no longer be able to vote.')) return;
        try{
          const updated = await api(`/v602/groups/${state.activeGroup.id}/polls/${btn.dataset.v602ClosePoll}/close`, { method:'POST' });
          if (groupMeta && updated.message_id) groupMeta.polls[String(updated.message_id)] = updated;
          renderGroupMessages(false);
          toast('Poll closed');
        }catch(err){ toast(err.message, true); }
      };
    });
    host.querySelectorAll('[data-v602-rx-mid]').forEach(btn => {
      btn.onclick = async () => toggleReaction(Number(btn.dataset.v602RxMid), btn.dataset.v602Rx);
    });
    host.querySelectorAll('[data-v602-reply]').forEach(btn => {
      btn.onclick = () => {
        const msg = msgById.get(String(btn.dataset.v602Reply));
        if (msg) setReply(msg);
      };
    });
    host.querySelectorAll('[data-v602-pin]').forEach(btn => {
      btn.onclick = async () => {
        try{
          groupMeta = await api(`/v602/groups/${state.activeGroup.id}/pin`, { method:'POST', body:JSON.stringify({ message_id: Number(btn.dataset.v602Pin) }) });
          renderPinnedBanner();
          toast('Message pinned to top');
        }catch(err){ toast(err.message, true); }
      };
    });
    host.querySelectorAll('[data-v602-delete]').forEach(btn => {
      btn.onclick = () => {
        const mid = Number(btn.dataset.v602Delete);
        if (typeof window.openGroupMessageMenu === 'function') window.openGroupMessageMenu(mid);
      };
    });
    host.querySelectorAll('[data-v602-react-open]').forEach(btn => {
      btn.onclick = () => {
        const mid = Number(btn.dataset.v602ReactOpen);
        const card = btn.closest('.msg');
        if (!card) return;
        const existing = card.querySelector('.v602-emoji-bar');
        if (existing){ existing.remove(); return; }
        const bar = document.createElement('div');
        bar.className = 'v602-emoji-bar';
        bar.innerHTML = QUICK_EMOJIS.map(e => `<button type="button">${e}</button>`).join('');
        bar.querySelectorAll('button').forEach(eb => {
          eb.onclick = async () => { bar.remove(); await toggleReaction(mid, eb.textContent); };
        });
        card.appendChild(bar);
      };
    });
  }

  async function toggleReaction(mid, emoji){
    if (!state.activeGroup) return;
    try{
      const r = await api(`/v602/groups/${state.activeGroup.id}/messages/${mid}/react`, {
        method:'POST', body:JSON.stringify({ emoji })
      });
      if (groupMeta) groupMeta.reactions[String(mid)] = r.reactions || [];
      renderGroupMessages(false);
    }catch(err){ toast(err.message, true); }
  }

  async function refreshGroupMeta(gid){
    if (!gid || !state.token) return;
    try{
      const meta = await api(`/v602/groups/${gid}/meta`);
      if (state.activeGroup?.id === gid){
        groupMeta = meta;
        renderPinnedBanner();
        applyAdminsOnlyState();
        decorateGroupMessages();
      }
    }catch{}
  }

  function openCreatePollModal(){
    if (!state.activeGroup) return;
    openModal(`<h3>📊 Create Group Poll</h3>
      <label>Question<input id="v602PollQ" maxlength="240" placeholder="Ask a question…"></label>
      <div id="v602PollOpts">
        <label>Option 1<input class="v602-poll-in" maxlength="120" placeholder="First choice"></label>
        <label>Option 2<input class="v602-poll-in" maxlength="120" placeholder="Second choice"></label>
        <label>Option 3 (optional)<input class="v602-poll-in" maxlength="120" placeholder="Third choice"></label>
        <label>Option 4 (optional)<input class="v602-poll-in" maxlength="120" placeholder="Fourth choice"></label>
      </div>
      <label class="v602-toggle"><span>Allow multiple answers</span><input type="checkbox" id="v602PollMulti"></label>
      <div class="v602-row"><button type="button" id="v602PollSubmit" class="primary">Publish Poll</button><button type="button" id="v602PollAddOpt" class="ghost">+ Option</button></div>`);
    byId('v602PollAddOpt').onclick = () => {
      const box = byId('v602PollOpts');
      const count = box.querySelectorAll('.v602-poll-in').length;
      if (count >= 6) return toast('Up to 6 poll options allowed', true);
      const lbl = document.createElement('label');
      lbl.innerHTML = `Option ${count + 1}<input class="v602-poll-in" maxlength="120" placeholder="Choice ${count + 1}">`;
      box.appendChild(lbl);
    };
    byId('v602PollSubmit').onclick = async () => {
      const question = byId('v602PollQ').value.trim();
      const options = [...document.querySelectorAll('.v602-poll-in')].map(i => i.value.trim()).filter(Boolean);
      if (question.length < 2 || options.length < 2) return toast('Enter a question and at least 2 options', true);
      try{
        const res = await api(`/v602/groups/${state.activeGroup.id}/polls`, {
          method:'POST',
          body:JSON.stringify({ question, options, allows_multiple: !!byId('v602PollMulti').checked })
        });
        closeModal();
        if (res.message && !state.groupMessages.some(x => x.id === res.message.id)) state.groupMessages.push(res.message);
        await refreshGroupMeta(state.activeGroup.id);
        renderGroupMessages(true);
        toast('Poll published');
      }catch(err){ toast(err.message, true); }
    };
  }

  function openGroupSearchModal(){
    if (!state.activeGroup) return;
    openModal(`<h3>🔎 Search in ${esc(state.activeGroup.name)}</h3>
      <div class="v602-row"><input id="v602SearchIn" placeholder="Type keywords…" style="flex:1"><button type="button" id="v602SearchGo" class="primary">Search</button></div>
      <div id="v602SearchList" style="margin-top:10px;max-height:320px;overflow:auto"></div>`);
    const run = async () => {
      const q = byId('v602SearchIn').value.trim();
      if (!q) return;
      try{
        const rows = await api(`/v602/groups/${state.activeGroup.id}/search?q=${encodeURIComponent(q)}`);
        const list = byId('v602SearchList');
        list.innerHTML = rows.length
          ? rows.map(r => `<div class="v602-search-res" data-jump="${r.id}"><strong>${esc(r.sender_name || 'Member')}</strong><div class="micro">${esc(r.text || '')}</div></div>`).join('')
          : '<p class="micro">No matching messages found.</p>';
        list.querySelectorAll('[data-jump]').forEach(el => {
          el.onclick = () => { closeModal(); jumpToGroupMsg(Number(el.dataset.jump)); };
        });
      }catch(err){ toast(err.message, true); }
    };
    byId('v602SearchGo').onclick = run;
    byId('v602SearchIn').onkeydown = e => { if (e.key === 'Enter') run(); };
    byId('v602SearchIn').focus();
  }

  async function openInvitePreviewModal(rawCode){
    const code = extractCodeFromText(rawCode);
    if (!code) return toast('Enter a valid group invite link or code', true);
    if (!state.token){
      try{ sessionStorage.setItem(PENDING_KEY, code); }catch{}
      return;
    }
    try{
      const p = await api(`/v602/groups/invite/${encodeURIComponent(code)}`);
      const av = p.photo_url ? `<img data-group-photo="${esc(p.photo_url)}" style="width:68px;height:68px;border-radius:50%;object-fit:cover">` : `<div class="avatar big" style="margin:0 auto">${esc(initials(p.name))}</div>`;
      const actionBtn = p.already_member
        ? `<button type="button" id="v602JoinGo" class="primary full">Open Group</button>`
        : p.pending_request
          ? `<button type="button" class="ghost full" disabled>⏳ Join request pending admin approval</button>`
          : `<button type="button" id="v602JoinGo" class="primary full">${p.approval_required ? 'Request to Join Group' : 'Join Group'}</button>`;
      openModal(`<div style="text-align:center">${av}<h3 style="margin-top:10px">${esc(p.name)}</h3>
        <p class="micro">${p.member_count} member(s)${p.admins_only_send ? ' · 📣 Announcements' : ''}${p.approval_required ? ' · 🔒 Admin approval' : ''}</p>
        ${p.description ? `<p style="margin:8px 0">${esc(p.description)}</p>` : ''}
        <div style="margin-top:14px">${actionBtn}</div></div>`);
      const go = byId('v602JoinGo');
      if (go){
        go.onclick = async () => {
          if (p.already_member){
            closeModal();
            setView('chats');
            await loadChats();
            await openGroup(p.group_id);
            return;
          }
          try{
            go.disabled = true;
            const res = await api(`/v602/groups/invite/${encodeURIComponent(code)}/join`, { method:'POST' });
            closeModal();
            if (res.status === 'PENDING_APPROVAL'){
              toast('Join request sent! Waiting for group admin approval.');
            } else {
              toast(`Joined ${res.group_name}!`);
              setView('chats');
              await loadChats();
              await openGroup(res.group_id);
            }
          }catch(err){ go.disabled = false; toast(err.message, true); }
        };
      }
    }catch(err){
      toast(err.message || 'Invalid or expired group invite link', true);
    }
  }

  function openJoinByLinkPrompt(){
    openModal(`<h3>🔗 Join Group by Link or Code</h3>
      <p class="micro">Paste a LEMMIQ group invite link or invite code shared by a group admin.</p>
      <input id="v602JoinInput" placeholder="https://app.lemmiq.com/web/#join-group=... or code">
      <div class="v602-row" style="margin-top:10px"><button type="button" id="v602JoinPreviewBtn" class="primary full">Preview Group</button></div>`);
    byId('v602JoinPreviewBtn').onclick = () => {
      const val = byId('v602JoinInput').value.trim();
      if (!val) return toast('Paste an invite link or code', true);
      closeModal();
      openInvitePreviewModal(val);
    };
    byId('v602JoinInput').focus();
  }

  async function openUpgradedGroupSettings(initialTab = 'members'){
    const g = state.activeGroup;
    if (!g) return;
    const isAdmin = g.role === 'ADMIN';
    let meta = groupMeta;
    let metaErr = '';
    try{
      meta = await api(`/v602/groups/${g.id}/meta`);
      groupMeta = meta;
    }catch(err){
      metaErr = err?.message || 'Unable to load group invite details';
    }
    const invUrl = meta?.invite_url || '';
    const reqs = meta?.pending_requests || [];
    const displayName = meta?.name || g.name;
    const mCount = meta?.member_count || g.member_count || (g.members || []).length;
    const avHtml = g.photo_url
      ? `<div class="avatar v2135-avatar"><span class="v2135-initial">${esc(initials(displayName))}</span><img data-group-photo="${esc(g.photo_url)}" alt=""></div>`
      : `<div class="avatar">${esc(initials(displayName))}</div>`;
    const linkStatusPill = metaErr
      ? '<span class="v602-pill v602-pill-warn">Retry needed</span>'
      : !invUrl
        ? '<span class="v602-pill v602-pill-off">Disabled</span>'
        : meta?.approval_required
          ? '<span class="v602-pill v602-pill-warn">🔒 Approval On</span>'
          : '<span class="v602-pill v602-pill-on">● Active</span>';

    openModal(`
      <div class="v602-gi-head">
        ${avHtml}
        <div class="v602-gi-head-txt">
          <h3>${esc(displayName)}</h3>
          <p>${mCount} member(s) · Your role: <strong>${esc(g.role)}</strong>${meta?.admins_only_send ? ' · 📣 Announcements' : ''}</p>
          ${meta?.description ? `<p style="opacity:.92;margin-top:4px">${esc(meta.description)}</p>` : ''}
        </div>
      </div>

      <div class="v602-gi-tabs">
        <button type="button" data-gi-tab="overview" class="${initialTab==='overview'?'active':''}">Invite${reqs.length ? ` (${reqs.length})` : ''}</button>
        <button type="button" data-gi-tab="members" class="${initialTab==='members'?'active':''}">Members (${mCount})</button>
        <button type="button" data-gi-tab="perms" class="${initialTab==='perms'?'active':''}">Settings</button>
        <button type="button" data-gi-tab="media" class="${initialTab==='media'?'active':''}">Media</button>
      </div>

      <div class="v602-gi-panel ${initialTab==='overview'?'active':''}" id="v602Gi-overview">
        <div class="v602-box">
          <div style="display:flex;align-items:center;justify-content:space-between;gap:8px">
            <strong>🔗 Group Invite Link</strong>
            ${linkStatusPill}
          </div>
          ${metaErr
            ? `<p class="micro" style="margin-top:6px;color:#e11d48">${esc(metaErr)}</p>
               <button type="button" id="v602RetryMeta" class="ghost" style="margin-top:6px">↻ Retry loading invite link</button>`
            : invUrl
              ? `<p class="micro" style="margin-top:4px">Anyone with this link can ${meta?.approval_required ? 'request to join' : 'join'} this group on LEMMIQ.</p>
                 <div class="v602-invite-url" id="v602InvUrlText">${esc(invUrl)}</div>
                 <div class="v602-row">
                   <button type="button" id="v602CopyInv" class="primary">📋 Copy Link</button>
                   ${navigator.share ? '<button type="button" id="v602ShareInv" class="ghost">📤 Share</button>' : ''}
                   ${isAdmin ? '<button type="button" id="v602ResetInv" class="ghost">↻ Reset Link</button>' : ''}
                 </div>`
              : `<p class="micro" style="margin-top:6px">Invite link is turned off. ${isAdmin ? 'Enable it in the <strong>Settings</strong> tab.' : 'Ask a group admin to enable it.'}</p>`}
        </div>

        ${isAdmin && reqs.length ? `<div class="v602-box">
          <strong>⏳ Pending Join Requests (${reqs.length})</strong>
          ${reqs.map(r => `<div class="v602-req-item">
            <span><strong>${esc(r.display_name)}</strong> <small>@${esc(r.username)}</small></span>
            <span><button type="button" class="mini" data-v602-req="${r.id}" data-act="APPROVE">✓ Approve</button> <button type="button" class="mini" data-v602-req="${r.id}" data-act="DECLINE">✕</button></span>
          </div>`).join('')}
        </div>` : ''}

        <div class="v602-box">
          <strong>Quick Group Tools</strong>
          <div class="v602-gi-quick">
            <button type="button" id="v602QuickPoll" class="ghost" ${meta?.can_send === false ? 'disabled' : ''}>📊 Poll</button>
            <button type="button" id="v602QuickSearch" class="ghost">🔎 Search</button>
            <button type="button" id="v610GroupMeeting" class="ghost">🎥 Q Meeting</button>
          </div>
        </div>

        <div style="margin-top:12px">
          <button type="button" id="v602LeaveGroup" class="danger full">🚪 Leave Group</button>
        </div>
      </div>

      <div class="v602-gi-panel ${initialTab==='members'?'active':''}" id="v602Gi-members">
        ${isAdmin ? `<div class="v602-box">
          <strong>➕ Add Member Directly</strong>
          <input id="gAdd" placeholder="Search LEMMIQ username…" style="margin-top:6px">
          <div id="gAddResults" style="margin-top:6px"></div>
        </div>` : ''}
        <input id="v610MemberSearch" placeholder="Search group members"><div class="group-member-list">${(g.members || []).map(m => `<div class="v602-member-card">
          <div class="v602-member-left">${avatarHtml(m)}<span><strong>${esc(m.display_name)}</strong> <small>@${esc(m.username)}</small></span></div>
          <div class="v602-member-actions">
            <span class="v602-pill ${m.role === 'ADMIN' ? 'v602-pill-on' : 'v602-pill-off'}">${m.id === g.created_by ? 'Owner' : m.role}</span>
            ${isAdmin && m.id !== state.user.id && m.id !== g.created_by ? `<button class="mini" data-role="${m.id}">${m.role === 'ADMIN' ? 'Demote' : 'Make admin'}</button><button class="mini" data-remove="${m.id}">Remove</button>` : ''}
          </div>
        </div>`).join('')}</div>
      </div>

      <div class="v602-gi-panel ${initialTab==='media'?'active':''}" id="v602Gi-media"><div id="v610GroupMedia">Loading shared media…</div></div>
      <div class="v602-gi-panel ${initialTab==='perms'?'active':''}" id="v602Gi-perms">
        ${isAdmin ? `<div class="v602-box">
          <strong>Group Info &amp; Permissions</strong>
          <label style="margin-top:6px">Group name<input id="v602EditName" maxlength="100" value="${esc(displayName)}"></label>
          <label>Description / Rules<textarea id="v602EditDesc" rows="2" maxlength="500" placeholder="Add group description or rules…">${esc(meta?.description || '')}</textarea></label>
          <label class="v602-toggle"><span>📣 Only admins can send messages</span><input type="checkbox" id="v602AdminsOnly" ${meta?.admins_only_send ? 'checked' : ''}></label>
          <label class="v602-toggle"><span>🔒 Approve new members joining via link</span><input type="checkbox" id="v602ApprovalReq" ${meta?.approval_required ? 'checked' : ''}></label>
          <label class="v602-toggle"><span>🔗 Enable group invite link</span><input type="checkbox" id="v602InviteEnabled" ${meta?.invite_enabled !== false ? 'checked' : ''}></label>
          <button type="button" id="v602SaveMeta" class="primary full" style="margin-top:10px">Save Group Info &amp; Permissions</button>
          <div class="v602-photo-actions">
            <label class="ghost v602-photo-btn">🖼 Change photo<input id="gPhoto" type="file" accept="image/*" hidden></label>
            <button type="button" id="v610RemovePhoto" class="ghost v602-photo-btn">🗑 Remove photo</button>
          </div>
        </div>` : `<div class="v602-box"><p class="micro">Only group admins can edit group info, invite link permissions, and photo.</p></div>`}

        <div class="v602-box" id="v610GroupPrefs"></div>
        <div class="v602-box">
          <strong>Q Assistant in Group</strong>
          <label style="margin-top:6px">AI mode<select id="gMode"><option>OFF</option><option>ASSIST</option><option>SUMMARY</option></select></label>
          <label>Tone<input id="gTone" value="${esc(g.tone || 'Natural')}"></label>
          <button type="button" id="gSave" class="ghost" style="margin-top:6px">Save AI settings</button>
        </div>
      </div>`);

    // Bind inner tabs
    window.v610GroupInfo?.(g);
    document.querySelectorAll('[data-gi-tab]').forEach(btn => {
      btn.onclick = () => {
        const t = btn.dataset.giTab;
        document.querySelectorAll('[data-gi-tab]').forEach(x => x.classList.toggle('active', x === btn));
        document.querySelectorAll('.v602-gi-panel').forEach(p => p.classList.toggle('active', p.id === `v602Gi-${t}`));
      };
    });

    if (byId('v602RetryMeta')) byId('v602RetryMeta').onclick = () => openUpgradedGroupSettings('overview');
    if (byId('v602QuickPoll')) byId('v602QuickPoll').onclick = () => { closeModal(); openCreatePollModal(); };
    if (byId('v602QuickSearch')) byId('v602QuickSearch').onclick = () => { closeModal(); openGroupSearchModal(); };

    byId('gMode').value = g.ai_mode;
    byId('gSave').onclick = async () => {
      await api(`/v24/groups/${g.id}/settings`, { method:'PUT', body:JSON.stringify({ ai_mode: byId('gMode').value, tone: byId('gTone').value }) });
      closeModal(); await openGroup(g.id);
    };

    if (byId('v602CopyInv')){
      byId('v602CopyInv').onclick = async () => {
        try{ await navigator.clipboard.writeText(invUrl); toast('Invite link copied!'); }
        catch{ prompt('Copy invite link:', invUrl); }
      };
    }
    if (byId('v602ShareInv')){
      byId('v602ShareInv').onclick = () => navigator.share({ title: displayName, text: `Join "${displayName}" on LEMMIQ`, url: invUrl }).catch(() => {});
    }
    if (byId('v602ResetInv')){
      byId('v602ResetInv').onclick = async () => {
        if (!confirm('Reset the invite link? Anyone using the previous link will no longer be able to join.')) return;
        try{
          groupMeta = await api(`/v602/groups/${g.id}/invite/reset`, { method:'POST' });
          toast('Invite link reset');
          openUpgradedGroupSettings('overview');
        }catch(err){ toast(err.message, true); }
      };
    }

    if (isAdmin){
      byId('v602SaveMeta').onclick = async () => {
        try{
          groupMeta = await api(`/v602/groups/${g.id}/meta`, {
            method:'PUT',
            body:JSON.stringify({
              name: byId('v602EditName').value.trim(),
              description: byId('v602EditDesc').value.trim(),
              admins_only_send: !!byId('v602AdminsOnly').checked,
              approval_required: !!byId('v602ApprovalReq').checked,
              invite_enabled: !!byId('v602InviteEnabled').checked,
            })
          });
          toast('Group settings updated');
          closeModal();
          await loadChats();
          await openGroup(g.id);
        }catch(err){ toast(err.message, true); }
      };
      document.querySelectorAll('[data-v602-req]').forEach(btn => {
        btn.onclick = async () => {
          try{
            groupMeta = await api(`/v602/groups/${g.id}/requests/${btn.dataset.v602Req}/decide`, {
              method:'POST', body:JSON.stringify({ action: btn.dataset.act })
            });
            toast(btn.dataset.act === 'APPROVE' ? 'Member approved!' : 'Request declined');
            await openGroup(g.id);
            openUpgradedGroupSettings('overview');
          }catch(err){ toast(err.message, true); }
        };
      });
      byId('v610RemovePhoto').onclick=async()=>{if(!confirm('Remove group photo?'))return;try{await api('/v24/groups/'+g.id+'/photo',{method:'DELETE'});closeModal();await openGroup(g.id);toast('Group photo removed')}catch(e){toast(e.message,true)}};
      byId('gPhoto').onchange = async e => {
        const f = e.target.files[0]; if (!f) return;
        const fd = new FormData(); fd.append('file', f);
        try{
          await api(`/v24/groups/${g.id}/photo`, { method:'POST', body:fd });
          closeModal(); await loadChats(); await openGroup(g.id); window.v610GroupPhotos?.(); toast('Group photo updated');
        }catch(err){ toast(err.message || 'Could not upload group photo', true); }
      };
      byId('gAdd').oninput = async e => {
        const q = e.target.value.trim();
        if (q.length < 2){ byId('gAddResults').innerHTML = ''; return; }
        const rows = await api(`/users/search?q=${encodeURIComponent(q)}`);
        byId('gAddResults').innerHTML = rows.filter(u => !g.members.some(m => m.id === u.id))
          .map(u => `<div class="user-result"><span>${esc(u.display_name)} @${esc(u.username)}</span><button class="mini" data-add="${u.id}">Add</button></div>`).join('');
        document.querySelectorAll('[data-add]').forEach(b => b.onclick = async () => {
          await api(`/v24/groups/${g.id}/members`, { method:'POST', body:JSON.stringify({ user_id: Number(b.dataset.add) }) });
          closeModal(); await openGroup(g.id); openUpgradedGroupSettings('members');
        });
      };
      document.querySelectorAll('[data-role]').forEach(b => b.onclick = async () => {
        const uid = Number(b.dataset.role), m = g.members.find(x => x.id === uid);
        await api(`/v24/groups/${g.id}/members/${uid}`, { method:'PUT', body:JSON.stringify({ role: m.role === 'ADMIN' ? 'MEMBER' : 'ADMIN' }) });
        closeModal(); await openGroup(g.id); openUpgradedGroupSettings('members');
      });
      document.querySelectorAll('[data-remove]').forEach(b => b.onclick = async () => {
        if (!confirm('Remove this member?')) return;
        await api(`/v24/groups/${g.id}/members/${Number(b.dataset.remove)}`, { method:'DELETE' });
        closeModal(); await openGroup(g.id); openUpgradedGroupSettings('members');
      });
    }

    byId('v602LeaveGroup').onclick = async () => {
      if (!confirm(`Leave "${displayName}"?`)) return;
      try{
        await api(`/v602/groups/${g.id}/leave`, { method:'POST' });
        closeModal();
        state.activeGroup = null;
        groupMeta = null;
        clearReply();
        byId('activeGroup')?.classList.add('hidden');
        byId('emptyChat')?.classList.remove('hidden');
        await loadChats();
        toast('You left the group');
      }catch(err){ toast(err.message, true); }
    };
  }
  window.openUpgradedGroupSettings = openUpgradedGroupSettings;

  function checkPendingInvite(){
    const code = extractCodeFromUrlOrHash() || (()=>{ try{ return sessionStorage.getItem(PENDING_KEY) || ''; }catch{ return ''; } })();
    if (!code) return;
    if (!state?.token){
      try{ sessionStorage.setItem(PENDING_KEY, code); }catch{}
      return;
    }
    try{ sessionStorage.removeItem(PENDING_KEY); }catch{}
    if (location.hash.includes('join-group=')) history.replaceState(null, '', '#chats');
    setTimeout(() => openInvitePreviewModal(code), 250);
  }

  function installHooks(){
    // Wire buttons
    const jBtn = byId('joinGroupLinkBtn');
    if (jBtn) jBtn.onclick = openJoinByLinkPrompt;
    const pBtn = byId('groupPollBtn');
    if (pBtn) pBtn.onclick = openCreatePollModal;
    const sBtn = byId('groupSearchBtn');
    if (sBtn) sBtn.onclick = openGroupSearchModal;
    const setBtn = byId('groupSettingsBtn');
    if (setBtn) setBtn.onclick = () => openUpgradedGroupSettings('overview');
    const grpPerson = byId('activeGroup')?.querySelector('.chat-person');
    if (grpPerson) grpPerson.onclick = () => openUpgradedGroupSettings('overview');

    // Wrap openGroup
    const origOpenGroup = window.openGroup;
    if (typeof origOpenGroup === 'function'){
      window.openGroup = async function(gid, pushHistory = true){
        clearReply();
        groupMeta = null;
        await origOpenGroup(gid, pushHistory);
        await refreshGroupMeta(gid);
      };
    }

    // Wrap renderGroupMessages
    const origRender = window.renderGroupMessages;
    if (typeof origRender === 'function'){
      window.renderGroupMessages = function(scrollToBottom = true){
        origRender(scrollToBottom);
        decorateGroupMessages();
      };
    }

    // Hook quote-reply into group send button & Enter key
    window.v602SendGroupMessage = async function(){
      const input = byId('groupMessageInput');
      const text = input?.value.trim();
      if (!text || !state.activeGroup || (typeof safe5 !== 'undefined' && !safe5.allow(text))) return;
      if (!replyTarget) return false; // let normal sendGroupMessage run
      const gid = state.activeGroup.id, rid = replyTarget.id, token = state.token;
      input.value = '';
      clearReply();
      try{
        const sent = await api(`/v602/groups/${gid}/messages/reply`, {
          method:'POST', body:JSON.stringify({ text, reply_to_id: rid })
        });
        if (token === state.token && state.activeGroup?.id === gid){
          if (sent?.id && !state.groupMessages.some(x => x.id === sent.id)) state.groupMessages.push(sent);
          await refreshGroupMeta(gid);
          renderGroupMessages(true);
        }
        scheduleChatListRefresh();
      }catch(e){
        if (token === state.token && state.activeGroup?.id === gid && !input.value) input.value = text;
        toast(e.message, true);
      }
      return true;
    };

    window.v602OnGroupMetaUpdated = function(gid){
      if (state.activeGroup?.id === gid) refreshGroupMeta(gid);
    };

    window.v602GroupAction = {
      reply(mid){
        const msg = (state.groupMessages || []).find(x => Number(x.id) === Number(mid));
        if (msg) setReply(msg);
      },
      async react(mid, emoji){
        await toggleReaction(Number(mid), emoji);
      },
      async pin(mid){
        if (!state.activeGroup) return;
        try{
          groupMeta = await api(`/v602/groups/${state.activeGroup.id}/pin`, { method:'POST', body:JSON.stringify({ message_id: Number(mid) }) });
          renderPinnedBanner();
          toast('Message pinned to top');
        }catch(err){ toast(err.message, true); }
      }
    };

    window.v602CheckPendingInvite = checkPendingInvite;
    window.addEventListener('hashchange', checkPendingInvite);
    checkPendingInvite();
    setInterval(() => {
      if (state?.token && sessionStorage.getItem(PENDING_KEY)) checkPendingInvite();
    }, 1500);
  }

  if (document.readyState === 'loading') document.addEventListener('DOMContentLoaded', installHooks);
  else installHooks();
})();
