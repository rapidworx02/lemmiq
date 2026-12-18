'use strict';
const by = (id) => document.getElementById(id);
const feedback = (t) => (by('feedback').textContent = t);
function privateWindows(tab, url) {
  let reviewed = null;
  const status = by('target'),
    field = by('link'),
    launch = by('incognito');
  const clear = () => {
    reviewed = null;
    launch.hidden = true;
    status.textContent = '';
  };
  field.oninput = clear;
  by('strip').onchange = clear;
  by('checkLink').onsubmit = (event) => {
    event.preventDefault();
    clear();
    try {
      reviewed = PrivacyLink.review(field.value, by('strip').checked);
      status.textContent = reviewed.host + ' · ' + reviewed.removed + ' tags removed\n' + reviewed.href;
      launch.hidden = false;
    } catch (e) {
      status.textContent = e.message;
    }
  };
  if (url?.pathname === '/web/shield/index.html') {
    by('useLink').hidden = false;
    by('useLink').onclick = async () => {
      clear();
      try {
        const [item] = await chrome.scripting.executeScript({
          target: { tabId: tab.id },
          args: [url.origin],
          func: (origin) =>
            location.origin === origin && location.pathname === '/web/shield/index.html'
              ? document.getElementById('privateDestUrl')?.textContent
              : null,
        });
        if (!item?.result) throw Error();
        field.value = PrivacyLink.review(item.result, false).href;
        by('strip').checked = false;
        by('checkLink').requestSubmit();
      } catch {
        status.textContent = 'First review the website in Q Shield, or paste the address here.';
      }
    };
  }
  launch.onclick = async () => {
    if (!reviewed || launch.disabled) return;
    const link = reviewed;
    launch.disabled = true;
    try {
      if (!(await chrome.extension.isAllowedIncognitoAccess())) {
        status.textContent =
          'Allow Q Shield in private windows in your browser’s extension settings. No website was opened.';
        return;
      }
      if (reviewed !== link) return;
      const policy = await fetch('https://app.lemmiq.com/v5/shield/browser-policy', {
        credentials: 'omit',
        referrerPolicy: 'no-referrer',
        cache: 'no-store',
        redirect: 'error',
      });
      if (!policy.ok || (await policy.json()).browser !== true) {
        status.textContent = 'Private browsing is paused. No website was opened.';
        return;
      }
      if (reviewed !== link) return;
      const win = await chrome.windows.create({ incognito: true, focused: true, url: link.href });
      if (!win?.incognito) throw Error();
      clear();
      field.value = '';
      status.textContent = 'Private window opened.';
    } catch {
      status.textContent = 'Private browsing unavailable. No ordinary window was requested.';
    } finally {
      launch.disabled = false;
    }
  };
}

async function init() {
  const [tab] = await chrome.tabs.query({ active: true, currentWindow: true });
  const url = tab?.url?.startsWith('https://') ? new URL(tab.url) : null;
  privateWindows(tab, url);
  by('site').textContent = url
    ? 'Current site · ' + url.hostname
    : 'Open an HTTPS registration page to fill an alias.';
  by('fill').disabled = !url;
  by('generate').onclick = () =>
    chrome.tabs.create({
      url: 'https://app.lemmiq.com/web/shield/index.html#email',
    });
  by('fill').onclick = async () => {
    const address = by('email').value.trim();
    if (!address || !by('email').checkValidity() || address.length > 254)
      return feedback('Enter a valid alias.');
    try {
      const [run] = await chrome.scripting.executeScript({
        target: { tabId: tab.id },
        args: [url.origin, address],
        func: (expected, alias) => {
          if (location.origin !== expected || location.protocol !== 'https:')
            return 'Tab changed. Reopen Q Shield.';
          const fields = [
            ...document.querySelectorAll('input[type=email],input[type=text][autocomplete=email]'),
          ].filter(
            (x) =>
              x.getClientRects().length &&
              getComputedStyle(x).visibility === 'visible' &&
              getComputedStyle(x).opacity !== '0' &&
              !x.disabled &&
              !x.readOnly &&
              !x.value,
          );
          if (fields.length !== 1)
            return 'Choose a page with one visible empty email field or paste manually.';
          const target = fields[0];
          if (target.form && new URL(target.form.action, location.href).origin !== expected)
            return 'This form goes to a different origin. Review the page first.';
          Object.getOwnPropertyDescriptor(HTMLInputElement.prototype, 'value').set.call(target, alias);
          target.dispatchEvent(new Event('input', { bubbles: true }));
          target.dispatchEvent(new Event('change', { bubbles: true }));
          return 'Email filled. Review the form before submitting.';
        },
      });
      feedback(run.result);
    } catch {
      feedback('This browser page does not allow filling. Paste manually.');
    }
  };
  by('scan').onclick = () => {
    const result = safe5.detect(by('text').value);
    by('result').textContent = result.length
      ? 'Review ' + result.join(', ')
      : 'No common pattern found. Check manually before sending.';
  };
}
init().catch(() => feedback('Open Q Shield on an HTTPS page.'));
