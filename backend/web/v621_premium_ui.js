/* LEMMIQ V6.2.1 — Dynamic UI Polish: tap-to-reveal bubble actions, tab-state sync, auto-scroll */
(() => {
  'use strict';

  function syncTopTabs() {
    const activeView = document.querySelector('.view.active')?.id || '';
    const map = {
      'view-chats': 'chats',
      'view-meetings': 'meetings',
      'view-updates': 'updates',
      'view-q-creators': 'q-creators',
      'view-professional-inbox': 'q-creators'
    };
    const target = map[activeView];
    if (!target) return;
    document.querySelectorAll('[data-home317-target]').forEach(btn => {
      btn.classList.toggle('active', btn.dataset.home317Target === target);
    });
  }

  function bindMessageTapReveal() {
    document.addEventListener('click', e => {
      const msg = e.target.closest('#messageList .msg, #groupMessageList .msg');
      if (!msg) {
        document.querySelectorAll('.msg.v621-msg-selected').forEach(el => el.classList.remove('v621-msg-selected'));
        return;
      }
      // Don't toggle off when clicking an interactive control inside the bubble
      if (e.target.closest('button, a, input, audio, video')) return;
      const already = msg.classList.contains('v621-msg-selected');
      document.querySelectorAll('.msg.v621-msg-selected').forEach(el => el.classList.remove('v621-msg-selected'));
      if (!already) msg.classList.add('v621-msg-selected');
    });
  }

  function autoScrollOnThreadOpen() {
    const scrollBottom = id => {
      const el = document.getElementById(id);
      if (el) el.scrollTop = el.scrollHeight;
    };
    const origOpenChat = window.openChat;
    if (typeof origOpenChat === 'function') {
      window.openChat = async function (...args) {
        const res = await origOpenChat.apply(this, args);
        requestAnimationFrame(() => scrollBottom('messageList'));
        setTimeout(() => scrollBottom('messageList'), 160);
        return res;
      };
    }
    const origOpenGroup = window.openGroup;
    if (typeof origOpenGroup === 'function') {
      window.openGroup = async function (...args) {
        const res = await origOpenGroup.apply(this, args);
        requestAnimationFrame(() => scrollBottom('groupMessageList'));
        setTimeout(() => scrollBottom('groupMessageList'), 160);
        return res;
      };
    }
  }

  function init() {
    bindMessageTapReveal();
    autoScrollOnThreadOpen();
    syncTopTabs();
    // Observe view switches so top tab highlight NEVER desyncs when returning to Personal
    const ws = document.querySelector('.workspace');
    if (ws) {
      new MutationObserver(syncTopTabs).observe(ws, { subtree: true, attributes: true, attributeFilter: ['class'] });
    }
    // Distinct sparkle icon on Direct Chat Q menu so it never looks like search
    document.querySelectorAll('.v300-qmenu').forEach(b => {
      b.textContent = '✨';
      b.title = 'Q Assistant tools';
    });
  }

  if (document.readyState === 'loading') document.addEventListener('DOMContentLoaded', init);
  else init();
})();
