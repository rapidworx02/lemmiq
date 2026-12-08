/* LEMMIQ V3.1.7 — Credential Backup Gate & Zero-PII Q Predict Verification Request */
(function () {
  function esc(v) {
    return String(v ?? "").replace(/[&<>"']/g, (c) => ({ "&": "&amp;", "<": "&lt;", ">": "&gt;", '"': "&quot;", "'": "&#39;" }[c]));
  }

  function notify(msg, isErr) {
    if (typeof window.toast === "function") window.toast(msg, !!isErr);
  }

  async function copyText(text, label) {
    try {
      await navigator.clipboard.writeText(text);
      notify(`${label} copied`);
    } catch (_) {
      const ta = document.createElement("textarea");
      ta.value = text;
      ta.style.position = "fixed";
      ta.style.opacity = "0";
      document.body.appendChild(ta);
      ta.select();
      try {
        document.execCommand("copy");
        notify(`${label} copied`);
      } catch (__) {
        notify("Unable to copy — please screenshot or write it down", true);
      }
      ta.remove();
    }
  }

  /**
   * Trust Wallet / MetaMask-style mandatory credential backup gate shown immediately after Create Account.
   */
  window.v317ShowCredentialBackup = function (creds, onContinue) {
    const existing = document.getElementById("v317CredOverlay");
    if (existing) existing.remove();

    const username = String(creds?.username || "").replace(/^@/, "");
    let secretPw = String(creds?.password || "");
    const displayName = String(creds?.displayName || "");
    let revealed = true;

    const overlay = document.createElement("div");
    overlay.id = "v317CredOverlay";
    overlay.className = "v317-cred-overlay";
    overlay.setAttribute("role", "dialog");
    overlay.setAttribute("aria-modal", "true");
    overlay.innerHTML = `
      <div class="v317-cred-card">
        <span class="v317-cred-badge">⚠️ Save Your Credentials</span>
        <h2>Back up your LEMMIQ login</h2>
        <div class="v317-cred-warn">
          <strong>Important — Cannot be recovered:</strong> LEMMIQ does not store personal recovery info (no email or phone). If you lose your username or password, you may permanently lose access to your account and wallet. Save them securely now (screenshot, password manager, or written down).
        </div>
        <div class="v317-cred-box">
          <div class="v317-cred-row">
            <div class="v317-cred-row-main">
              <span class="v317-cred-label">Username</span>
              <span class="v317-cred-val" id="v317CredUser">@${esc(username)}</span>
            </div>
            <div class="v317-cred-mini-btns">
              <button type="button" id="v317CopyUser">Copy</button>
            </div>
          </div>
          <div class="v317-cred-row">
            <div class="v317-cred-row-main">
              <span class="v317-cred-label">Password</span>
              <span class="v317-cred-val" id="v317CredPass">${esc(secretPw)}</span>
            </div>
            <div class="v317-cred-mini-btns">
              <button type="button" id="v317TogglePass">Hide</button>
              <button type="button" id="v317CopyPass">Copy</button>
            </div>
          </div>
        </div>
        <div class="v317-cred-actions">
          <button type="button" id="v317CopyBoth">📋 Copy Both</button>
          <button type="button" id="v317DownloadTxt">⬇ Save Backup (.txt)</button>
        </div>
        <label class="v317-cred-check">
          <input type="checkbox" id="v317CredAck">
          <span>I have saved my <strong>Username</strong> and <strong>Password</strong>. I understand LEMMIQ cannot recover them if lost.</span>
        </label>
        <button type="button" id="v317CredGo" class="v317-cred-continue" disabled>
          I've Saved Them — Continue to LEMMIQ
        </button>
      </div>
    `;
    document.body.appendChild(overlay);

    const passEl = overlay.querySelector("#v317CredPass");
    const toggleBtn = overlay.querySelector("#v317TogglePass");
    const ackBox = overlay.querySelector("#v317CredAck");
    const goBtn = overlay.querySelector("#v317CredGo");

    overlay.querySelector("#v317CopyUser").onclick = () => copyText(`@${username}`, "Username");
    overlay.querySelector("#v317CopyPass").onclick = () => copyText(secretPw, "Password");
    toggleBtn.onclick = () => {
      revealed = !revealed;
      passEl.textContent = revealed ? secretPw : "•".repeat(Math.max(8, secretPw.length));
      toggleBtn.textContent = revealed ? "Hide" : "Show";
    };
    overlay.querySelector("#v317CopyBoth").onclick = () => {
      copyText(
        `LEMMIQ Account Backup\nDisplay Name: ${displayName || username}\nUsername: @${username}\nPassword: ${secretPw}\n\nKeep this private. LEMMIQ cannot recover lost passwords.`,
        "Credentials"
      );
    };
    overlay.querySelector("#v317DownloadTxt").onclick = () => {
      const content = [
        "LEMMIQ ACCOUNT CREDENTIAL BACKUP",
        "================================",
        `Display Name : ${displayName || username}`,
        `Username     : @${username}`,
        `Password     : ${secretPw}`,
        `Created      : ${new Date().toISOString()}`,
        "",
        "IMPORTANT: Keep this file offline and private.",
        "LEMMIQ does not store personal recovery data and cannot recover lost passwords.",
      ].join("\n");
      const blob = new Blob([content], { type: "text/plain;charset=utf-8" });
      const url = URL.createObjectURL(blob);
      const a = document.createElement("a");
      a.href = url;
      a.download = `lemmiq-backup-${username || "account"}.txt`;
      document.body.appendChild(a);
      a.click();
      a.remove();
      setTimeout(() => URL.revokeObjectURL(url), 1000);
      notify("Backup file downloaded");
    };

    ackBox.onchange = () => {
      goBtn.disabled = !ackBox.checked;
    };

    goBtn.onclick = () => {
      if (!ackBox.checked) return;
      secretPw = "";
      passEl.textContent = "";
      overlay.remove();
      if (typeof onContinue === "function") onContinue();
    };
  };

  /**
   * Zero-PII Q Predict & AI Trading Pools Verification Request Card.
   */
  window.v317RenderVerifyCard = function (home) {
    const req = home?.verification_request || null;
    if (req && req.status === "PENDING") {
      const when = req.updated_at ? new Date(req.updated_at).toLocaleString() : "";
      return `
        <section class="v317-verify-card">
          <span class="v317-zero-pii-pill">🔒 Zero Personal Info · Privacy-First</span>
          <h3 style="margin:0">⏳ Verification Request Pending</h3>
          <div class="v317-pending-box">
            Your zero-PII Q Predict &amp; AI Trading Pools request is awaiting Master Admin review.${when ? `<br><small>Submitted: ${esc(when)}</small>` : ""}${req.invite_ref ? `<br><small>Reference: ${esc(req.invite_ref)}</small>` : ""}
          </div>
          <p class="micro" style="margin:0">You will receive a message in <strong>Q · LEMMIQ Assistant</strong> as soon as your access is approved.</p>
          <div style="display:flex;gap:8px;flex-wrap:wrap">
            <button type="button" class="primary" id="v317CheckVerifyStatus">↻ Check Status</button>
            <button type="button" class="ghost" data-pq-support>Contact LEMMIQ Support</button>
          </div>
        </section>`;
    }

    const rejectedHtml =
      req && req.status === "REJECTED"
        ? `<div class="v317-rejected-box"><strong>Previous request not approved:</strong> ${esc(req.admin_note || "Please review and re-submit below.")}</div>`
        : "";

    return `
      <section class="v317-verify-card">
        <span class="v317-zero-pii-pill">🔒 Zero Personal Info Required (No Name, Email, Phone or ID)</span>
        <h3 style="margin:0">Request Q Predict &amp; AI Trading Access</h3>
        <p class="micro" style="margin:0">Confirm the 4 declarations below to request real Q Wallet access without sharing any personal data.</p>
        ${rejectedHtml}
        <form id="v317VerifyForm" class="v317-verify-checks" autocomplete="off">
          <label><input type="checkbox" id="v317ChkAdult" required><span>I confirm I am <strong>18+ years old</strong>.</span></label>
          <label><input type="checkbox" id="v317ChkJuris" required><span>I confirm Q Predict &amp; AI Trading Pools are permitted in my jurisdiction.</span></label>
          <label><input type="checkbox" id="v317ChkRisk" required><span>I understand Q Predict uses a separate Q Wallet (independent of Q Economy) and carries financial risk.</span></label>
          <label><input type="checkbox" id="v317ChkBackup" required><span>I have saved my LEMMIQ username &amp; password (no personal recovery data is stored).</span></label>
          <input type="text" id="v317InviteRef" maxlength="120" value="${esc(req?.invite_ref || "")}" placeholder="Optional invite code or referrer @handle (do NOT enter email/phone/PII)" style="padding:10px 12px;border-radius:12px;border:1px solid #d9d3f5">
          <div style="display:flex;gap:8px;flex-wrap:wrap;margin-top:4px">
            <button type="submit" class="primary" id="v317VerifySubmitBtn">Submit Verification Request</button>
            <button type="button" class="ghost" data-pq-support>Contact LEMMIQ Support</button>
          </div>
        </form>
      </section>`;
  };

  window.v317BindVerifyCard = function (rootEl, onReload) {
    if (!rootEl) return;
    const checkBtn = rootEl.querySelector("#v317CheckVerifyStatus");
    if (checkBtn) checkBtn.onclick = () => onReload && onReload();
    const form = rootEl.querySelector("#v317VerifyForm");
    if (!form) return;
    form.onsubmit = async (e) => {
      e.preventDefault();
      const btn = form.querySelector("#v317VerifySubmitBtn");
      const payload = {
        confirm_adult: !!form.querySelector("#v317ChkAdult")?.checked,
        confirm_jurisdiction: !!form.querySelector("#v317ChkJuris")?.checked,
        confirm_risk: !!form.querySelector("#v317ChkRisk")?.checked,
        confirm_backup: !!form.querySelector("#v317ChkBackup")?.checked,
        invite_ref: (form.querySelector("#v317InviteRef")?.value || "").trim(),
      };
      if (btn) btn.disabled = true;
      try {
        await window.api("/v21310/predict/verification-request", {
          method: "POST",
          body: JSON.stringify(payload),
        });
        notify("Verification request submitted — awaiting Master Admin review");
        if (onReload) await onReload();
      } catch (err) {
        notify(err.message || "Could not submit verification request", true);
      } finally {
        if (btn) btn.disabled = false;
      }
    };
  };
})();
