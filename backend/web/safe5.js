/* Runs before send. No logging, telemetry or remote model. */
window.safe5 = (() => {
  const checks = [
    ['recovery phrase', /\b(?:seed phrase|recovery phrase|private key|mnemonic)\b/i],
    [
      'password or code',
      /\b(?:password|passphrase|otp|pin|verification code|one[- ]time (?:code|password))\s*(?::|=|is)?\s*\S{3,}|\b\d{4,8} (?:is your|is the) (?:code|otp)/i,
    ],
    ['payment card', /\b(?:\d[ -]?){13,19}\b/],
    [
      'account details',
      /\b(?:bsb|account (?:no|number)|iban|passport|medicare|licen[sc]e)\s*[:#-]?\s*[a-z\d -]{5,}/i,
    ],
    ['email', /[\w.+-]+@[\w.-]+\.[a-z]{2,}/i],
    ['phone', /(?:\+?61|0)[23478](?:[. -]?\d){8}\b/],
    [
      'street address',
      /\b\d{1,5}\s+[A-Za-z ]{2,40}\s+(street|st|avenue|ave|road|rd|drive|dr|lane|ln|place|pl|way)\b/i,
    ],
    ['unusual link', /https?:\/\/(?:[^/\s]+@|xn--|(?:\d{1,3}\.){3}\d{1,3}|(?:bit\.ly|tinyurl\.com)\/)/i],
  ];
  const detect = (t) => checks.filter(([, r]) => r.test(t)).map(([k]) => k);
  function allow(t) {
    const a = detect(t);
    if (!a.length) return true;
    return confirm(
      'Q Shield spotted ' +
        a.join(', ') +
        '.\n\nNever send passwords, verification codes or recovery phrases. Cancel to review or share a detail from Q Shield. Send anyway?',
    );
  }
  function redact(t) {
    if (checks[0][1].test(t) || checks[1][1].test(t)) return { text: '', blocked: true, restore: (v) => v };
    const map = new Map();
    for (const [label, r] of checks)
      t = t.replace(new RegExp(r.source, 'gi'), (v) => {
        const key = '[hidden ' + (map.size + 1) + ']';
        map.set(key, v);
        return key;
      });
    return { text: t, restore: (s) => s.replace(/\[hidden \d+\]/g, (k) => map.get(k) ?? k) };
  }
  return { detect, allow, redact };
})();
