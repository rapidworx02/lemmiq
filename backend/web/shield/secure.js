/* LEMMIQ V5. Only encrypted, versioned bytes travel through the vault API.
   Room keys are random per invitation. Verify the safety number independently. */
const CryptoVault = (() => {
  const s = window.sodium;
  let key,
    salt,
    box,
    revision = 0,
    copy,
    storeKey,
    account;
  const b64 = (b) => s.to_base64(b, s.base64_variants.URLSAFE_NO_PADDING);
  const bytes = (t) => s.from_base64(t, s.base64_variants.URLSAFE_NO_PADDING);
  const json = (v) => s.from_string(JSON.stringify(v));
  const read = (v) => JSON.parse(s.to_string(v));
  const random = (n) => s.randombytes_buf(n);
  const aad = () => s.from_string('LEMMIQ:v5:vault:' + account);
  function lock() {
    if (key) s.memzero(key);
    key = null;
    box = null;
    copy = null;
    salt = null;
  }
  function ready() {
    if (!key || !box) throw Error('Please unlock your vault.');
    return box;
  }
  async function source(uid, request) {
    await s.ready;
    account = uid;
    storeKey = 'q5.box.' + uid;
    const remote = await request('/vault');
    const local = JSON.parse(localStorage.getItem(storeKey) || 'null');
    if (remote.data && local && !local.rev && local.data !== remote.data)
      throw Error(
        'There is a different local vault here. Unlock from the device that enabled sync first. Back up local storage before changing devices.',
      );
    if (local?.rev > remote.rev)
      throw Error('Cloud copy missing or older. This device will not overwrite either copy.');
    copy = remote.data || local?.data;
    revision = remote.rev;
    return !!copy;
  }
  function encode() {
    const nonce = random(24);
    const payload = s.crypto_aead_xchacha20poly1305_ietf_encrypt(json(ready()), aad(), null, nonce, key);
    const blob = new Uint8Array(40 + payload.length);
    blob.set(salt);
    blob.set(nonce, 16);
    blob.set(payload, 40);
    return b64(blob);
  }
  async function write(request, enable = false) {
    const data = encode();
    if (data.length > 5000000) throw Error('Encrypted vault is full. Keep under 3.5 MB.');
    if (revision || enable) {
      const saved = await request('/vault', { rev: revision, data }, 'PUT');
      revision = saved.rev;
    }
    if (!key) return;
    localStorage.setItem(storeKey, JSON.stringify({ rev: revision, data }));
    copy = data;
  }
  async function unlock(pass, request) {
    const blob = copy ? bytes(copy) : null;
    salt = blob ? blob.slice(0, 16) : random(16);
    const candidate = s.crypto_pwhash(
      32,
      pass,
      salt,
      s.crypto_pwhash_OPSLIMIT_INTERACTIVE,
      s.crypto_pwhash_MEMLIMIT_INTERACTIVE,
      s.crypto_pwhash_ALG_ARGON2ID13,
    );
    if (blob) {
      try {
        box = read(
          s.crypto_aead_xchacha20poly1305_ietf_decrypt(
            null,
            blob.slice(40),
            aad(),
            blob.slice(16, 40),
            candidate,
          ),
        );
        if (box.version !== 1) throw Error();
      } catch {
        s.memzero(candidate);
        throw Error('Incorrect passphrase or invalid vault. No changes made.');
      }
    } else box = { version: 1, items: [], pairs: {}, pins: {}, aliases: [] };
    key = candidate;
    if (!blob) await write(request);
    else localStorage.setItem(storeKey, JSON.stringify({ rev: revision, data: copy }));
  }
  function snapshot() {
    ready();
    if (!copy) throw Error('Save your current vault first.');
    return copy;
  }
  function readCopy(data, pass) {
    ready();
    const blob = bytes(data);
    const candidate = s.crypto_pwhash(
      32,
      pass,
      blob.slice(0, 16),
      s.crypto_pwhash_OPSLIMIT_INTERACTIVE,
      s.crypto_pwhash_MEMLIMIT_INTERACTIVE,
      s.crypto_pwhash_ALG_ARGON2ID13,
    );
    try {
      const old = read(
        s.crypto_aead_xchacha20poly1305_ietf_decrypt(
          null,
          blob.slice(40),
          aad(),
          blob.slice(16, 40),
          candidate,
        ),
      );
      if (
        old.version !== 1 ||
        !Array.isArray(old.items) ||
        !Array.isArray(old.aliases) ||
        !old.pairs ||
        typeof old.pairs !== 'object'
      )
        throw Error();
      return old;
    } catch {
      throw Error('Incorrect passphrase or invalid backup. Your current vault is unchanged.');
    } finally {
      s.memzero(candidate);
    }
  }
  function mergeCopy(old) {
    const current = ready();
    const items = new Set(current.items.map((item) => JSON.stringify(item)));
    for (const item of old.items) {
      const k = JSON.stringify(item);
      if (!items.has(k)) {
        current.items.push(item);
        items.add(k);
      }
    }
    const aliases = new Set(current.aliases.map((x) => x.id));
    for (const alias of old.aliases)
      if (!aliases.has(alias.id)) {
        current.aliases.push(alias);
        aliases.add(alias.id);
      }
    current.pairs = { ...old.pairs, ...current.pairs };
    // Never restore trust decisions from a historical snapshot.
  }
  function newPair() {
    const k = s.crypto_box_keypair(),
      pub = b64(k.publicKey);
    ready().pairs[pub] = b64(k.privateKey);
    s.memzero(k.privateKey);
    return pub;
  }
  function pinCode(room) {
    if (!ready().pairs[room.own_key]) throw Error('Unlock the original vault for this invitation.');
    if (!room.peer_key || room.peer_key === room.own_key) throw Error('No peer key available.');
    const all = [room.own_key, room.peer_key].sort();
    const code = s.to_hex(s.crypto_generichash(16, json(['LEMMIQ', 5, room.id, ...all])));
    return code.match(/.{4}/g).join(' ').toUpperCase();
  }
  function pinned(r) {
    return ready().pins[r.id] === pinCode(r);
  }
  function withKeys(r, op) {
    if (!pinned(r)) throw Error('Verify this room’s safety number first.');
    const priv = bytes(ready().pairs[r.own_key]);
    try {
      return op(bytes(r.peer_key), priv);
    } finally {
      s.memzero(priv);
    }
  }
  function encrypt(r, payload, kind, ttl, once) {
    const nonce = random(s.crypto_box_NONCEBYTES);
    const value = {
      v: 1,
      room: r.id,
      from: r.own_key,
      kind,
      ttl,
      once,
      payload,
      at: Math.floor(Date.now() / 1000),
    };
    return withKeys(r, (pub, priv) => ({
      kind,
      ttl,
      once,
      nonce: b64(nonce),
      data: b64(s.crypto_box_easy(json(value), nonce, pub, priv)),
    }));
  }
  function decrypt(r, m) {
    const value = withKeys(r, (pub, priv) =>
      read(s.crypto_box_open_easy(bytes(m.data), bytes(m.nonce), pub, priv)),
    );
    if (
      value.v !== 1 ||
      value.room !== r.id ||
      value.kind !== m.kind ||
      value.once !== m.once ||
      value.from !== (m.mine ? r.own_key : r.peer_key) ||
      value.at + value.ttl + 120 < m.expires ||
      Date.now() >= m.expires * 1000
    )
      throw Error('Invalid or expired message.');
    return value.payload;
  }
  return {
    source,
    unlock,
    lock,
    write,
    ready,
    snapshot,
    readCopy,
    mergeCopy,
    newPair,
    pinCode,
    pinned,
    encrypt,
    decrypt,
    isOpen: () => !!key,
    revision: () => revision,
    id: () => b64(random(16)),
    secret: () => b64(random(32)),
  };
})();
