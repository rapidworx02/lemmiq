/* Shared between the bundled vault page and the popup. No network or storage. */
'use strict';
window.PrivacyLink = Object.freeze({
  review(raw, removeTags = true) {
    const text = String(raw || '').trim();
    const invalid = () => {
      throw Error(
        'Enter an HTTPS website with a standard domain name. No logins, local addresses or custom ports.',
      );
    };
    if (!text || text.length > 4096 || /[\u0000-\u0020\u007f\\\u202a-\u202e\u2066-\u2069]/u.test(text))
      invalid();
    const address = /^https:\/\//i.test(text) ? text : 'https://' + text;
    const authority = address.slice(8).split(/[/?#]/)[0];
    if (!/^[a-zA-Z0-9.-]+(:443)?$/.test(authority)) invalid();
    let url;
    try {
      url = new URL(address);
    } catch {
      invalid();
    }
    const host = url.hostname;
    if (
      url.protocol !== 'https:' ||
      url.username ||
      url.password ||
      url.port ||
      host.length > 253 ||
      !host.includes('.') ||
      !/[a-z]$/.test(host) ||
      /\.(local|localhost|internal|lan|home)$/i.test(host) ||
      !host.split('.').every((label) => /^(?!xn--)[a-z0-9](?:[a-z0-9-]{0,61}[a-z0-9])?$/.test(label))
    )
      invalid();
    // Retain raw octets, ordering and repeated keys on all unrelated parameters.
    let removed = 0;
    const keep = url.search
      .slice(1)
      .split('&')
      .filter((pair) => {
        let name;
        try {
          name = decodeURIComponent(pair.split('=')[0]);
        } catch {
          return true;
        }
        if (
          removeTags &&
          /^(?:utm_[a-z0-9_]+|fbclid|gclid|dclid|msclkid|ttclid|mc_cid|mc_eid|igshid)$/i.test(name)
        ) {
          removed++;
          return false;
        }
        return true;
      });
    if (removed) url.search = keep.join('&');
    if (url.href.length > 4096) invalid();
    return Object.freeze({ host, href: url.href, removed });
  },
});
