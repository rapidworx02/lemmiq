/* LEMMIQ V3.1.8 — Networker & Business Management Upgrade (Admin PWA + My Network Business) */
(function () {
  "use strict";

  const $ = (id) => document.getElementById(id);
  const esc = (v) =>
    String(v ?? "").replace(/[&<>"']/g, (c) => ({ "&": "&amp;", "<": "&lt;", ">": "&gt;", '"': "&quot;", "'": "&#39;" }[c]));
  const fmtUsd = (n) => "$" + Number(n || 0).toLocaleString("en-US", { minimumFractionDigits: 2, maximumFractionDigits: 2 });
  const fmtQ = (n) => Number(n || 0).toLocaleString("en-US", { minimumFractionDigits: 2, maximumFractionDigits: 4 });
  const notify = (msg, err) => {
    if (typeof window.toast === "function") window.toast(msg, !!err);
  };
  const pillCls = (st) => {
    const s = String(st || "").toUpperCase();
    if (["ACTIVE", "APPROVED", "COMPLETED", "PAID"].includes(s)) return "ok";
    if (["SUSPENDED", "REJECTED", "FAILED_HOLD", "REFUNDED", "REVERSED"].includes(s)) return "err";
    return "warn";
  };
  const randKey = (prefix) => `${prefix}_${Date.now()}_${Math.random().toString(36).slice(2, 10)}`;

  // =========================================================================
  // 1. NETWORKER SELF-SERVICE VIEW: "MY NETWORK BUSINESS" (#view-networker)
  // =========================================================================
  const userState = { period: "all", tab: "overview", data: null };

  async function loadMyNetworkBusiness() {
    const host = $("v318NetworkerApp");
    if (!host) return;
    host.innerHTML = '<div class="v318-card"><p class="micro">Loading My Network Business…</p></div>';
    try {
      const d = await window.api(`/v318/networker/me?period=${encodeURIComponent(userState.period)}`);
      userState.data = d;
      renderMyNetworkBusiness();
    } catch (e) {
      host.innerHTML = `<div class="v318-card"><h3>My Network Business</h3><p class="micro">${esc(e.message || "Unable to load")}</p><button class="ghost" id="v318UserRetry">↻ Retry</button></div>`;
      $("v318UserRetry")?.addEventListener("click", loadMyNetworkBusiness);
    }
  }
  window.v318LoadMyNetworkBusiness = loadMyNetworkBusiness;

  function renderMyNetworkBusiness() {
    const host = $("v318NetworkerApp");
    const d = userState.data;
    if (!host || !d) return;

    if (!d.is_networker) {
      host.innerHTML = `
        <div class="v318-card">
          <span class="v318-pill">NETWORKER DESIGNATION</span>
          <h2 style="margin:8px 0 6px">My Network Business</h2>
          <p class="micro">Your account does not currently have an active Networker designation (status: <strong>${esc(d.status || "NONE")}</strong>). Standard referral rewards continue to work normally.</p>
          <p class="micro">Your referral code: <strong>${esc(d.referral_code || "")}</strong></p>
          <button type="button" class="ghost" id="v318CopyCodeOnly">📋 Copy Referral Code</button>
        </div>`;
      $("v318CopyCodeOnly")?.addEventListener("click", () => {
        navigator.clipboard?.writeText(d.referral_code || "").then(() => notify("Referral code copied"));
      });
      return;
    }

    const p = d.profile;
    const rk = p.current_rank || {};
    const nxt = p.next_rank;
    const hi = p.highest_rank || rk;
    const hon = p.honorary_rank;
    const an = d.analytics || {};
    const acq = an.acquisition || {};
    const pkg = an.package_performance || {};
    const comm = an.commission || {};
    const bal = d.balances || {};
    const isDiamondPlus = Number(rk.min_usd || 0) >= 50000;

    const periods = [
      ["all", "All time"],
      ["today", "Today"],
      ["week", "This week"],
      ["month", "This month"],
      ["last_month", "Last month"],
    ];

    const tabs = [
      ["overview", "Overview & Referrals"],
      ["requests", "Transfers & Withdrawals"],
      ["leaderboard", "Leaderboard & Ranks"],
    ];

    let tabBody = "";
    if (userState.tab === "overview") {
      const refs = an.referrals || [];
      tabBody = `
        <div class="v318-card">
          <div style="display:flex;justify-content:space-between;align-items:center;gap:8px;flex-wrap:wrap">
            <div><strong>Your Referral Link</strong><div class="micro">${esc(d.referral_link)}</div></div>
            <button type="button" class="primary" id="v318CopyRefLink">📋 Copy Link</button>
          </div>
        </div>
        <div class="v318-kpi-grid">
          <div class="v318-kpi"><small>Direct Referrals</small><strong>${Number(acq.direct_registrations || 0)}</strong><span>Verified: ${Number(acq.verified_referrals || 0)} · Conv: ${Number(acq.conversion_rate_percent || 0)}%</span></div>
          <div class="v318-kpi"><small>Paying Customers</small><strong>${Number(acq.paying_customers || 0)}</strong><span>Active packages: ${Number(acq.active_customers || 0)}</span></div>
          <div class="v318-kpi"><small>Net Eligible Sales</small><strong>${fmtUsd(pkg.net_eligible_sales_usd)}</strong><span>${Number(pkg.purchases || 0)} paid · ${Number(pkg.unpaid_orders || 0)} unpaid</span></div>
          <div class="v318-kpi"><small>Commissions</small><strong>${fmtQ(comm.earned_q)} Q</strong><span>Paid ${fmtQ(comm.paid_q)} · Pending ${fmtQ(comm.pending_q)}</span></div>
        </div>
        <div class="v318-card">
          <h3 style="margin:0 0 8px">Direct Referrals (${refs.length})</h3>
          <p class="micro" style="margin:0 0 10px">Privacy boundary: only direct referral business metrics are shown (no customer chats, balances, or personal data).</p>
          ${
            refs.length
              ? refs
                  .map(
                    (r) => `<div class="v318-row">
                  <div>
                    <strong>@${esc(r.username)}</strong> ${r.verified ? '<span class="v318-pill ok">✓ Verified</span>' : ""}
                    <div class="micro">Joined ${esc(new Date(r.joined_at).toLocaleDateString())} · ${Number(r.purchase_count || 0)} purchase(s) · Active: ${esc((r.active_packages || []).join(", ") || "None")}</div>
                  </div>
                  <div style="text-align:right">
                    <strong>${fmtUsd(r.net_sales_usd)}</strong>
                    <div class="micro">Comm: ${fmtQ(r.commission_q)} Q</div>
                  </div>
                </div>`
                  )
                  .join("")
              : '<p class="micro">No direct referrals recorded for this period yet.</p>'
          }
        </div>`;
    } else if (userState.tab === "requests") {
      const trs = d.transfers || [];
      const wds = d.withdrawals || [];
      tabBody = `
        <div class="v318-kpi-grid">
          <div class="v318-kpi"><small>Available Q Economy</small><strong>${fmtQ(bal.available_q)} Q</strong><span>Separate from Q Predict</span></div>
          <div class="v318-kpi"><small>Reserved Q (Pending)</small><strong>${fmtQ(bal.total_reserved_q)} Q</strong><span>Transfers ${fmtQ(bal.reserved_transfer_q)} · Withdrawals ${fmtQ(bal.reserved_withdrawal_q)}</span></div>
          <div class="v318-kpi"><small>Daily Limits</small><strong>${fmtQ(p.daily_transfer_limit_q)} Q</strong><span>Transfer · Withdraw ${fmtQ(p.daily_withdrawal_limit_q)} Q</span></div>
        </div>

        <div class="v318-card">
          <h3 style="margin:0 0 6px">Request Q Transfer (Master Admin Approval)</h3>
          <p class="micro" style="margin:0 0 8px">Requested Q is reserved atomically until Master Admin approves or rejects. Rejected or cancelled requests return 100% of reserved Q.</p>
          ${
            p.status !== "ACTIVE" || !p.can_request_transfer
              ? `<p class="v318-pill err">Transfer requests are currently disabled (Account: ${esc(p.status)})</p>`
              : `<form id="v318TransferForm">
                  <div class="v318-form-grid">
                    <label>Recipient @username<input id="v318TrRecip" required placeholder="@username"></label>
                    <label>Amount (Q)<input id="v318TrAmt" type="number" step="0.01" min="0.01" required placeholder="100"></label>
                    <label>Purpose<input id="v318TrPurpose" required minlength="3" maxlength="120" placeholder="Team settlement / promo"></label>
                    <label>Optional note<input id="v318TrNote" maxlength="240" placeholder="Extra context for Master Admin"></label>
                  </div>
                  <button type="submit" class="primary" id="v318TrSubmit">Submit Transfer Request</button>
                </form>`
          }
        </div>

        <div class="v318-card">
          <h3 style="margin:0 0 6px">Request Withdrawal</h3>
          ${
            !bal.withdrawals_globally_enabled
              ? '<p class="micro">Withdrawals remain disabled pending operator &amp; compliance activation.</p>'
              : p.status !== "ACTIVE" || !p.can_request_withdrawal
              ? `<p class="v318-pill err">Withdrawal requests disabled for your account (${esc(p.status)})</p>`
              : `<form id="v318WithdrawForm">
                  <div class="v318-form-grid">
                    <label>Amount (Q)<input id="v318WdAmt" type="number" step="0.01" min="0.01" required></label>
                    <label>Payout Method<select id="v318WdMethod"><option value="USDT_TRC20">USDT (TRC20)</option><option value="USDT_BEP20">USDT (BEP20)</option><option value="BANK_MANUAL">Manual Bank</option></select></label>
                    <label>Destination Wallet / Details<input id="v318WdDest" required minlength="6" maxlength="200" placeholder="TRC20/BEP20 address"></label>
                    <label>Note<input id="v318WdNote" maxlength="240"></label>
                  </div>
                  <button type="submit" class="primary" id="v318WdSubmit">Submit Withdrawal Request</button>
                </form>`
          }
        </div>

        <div class="v318-card">
          <h3 style="margin:0 0 8px">My Transfer Requests (${trs.length})</h3>
          ${
            trs.length
              ? trs
                  .map(
                    (t) => `<div class="v318-row">
                  <div>
                    <strong>${esc(t.request_code)} · ${fmtQ(t.amount_q)} Q → @${esc(t.recipient_username)}</strong>
                    <div class="micro">${esc(t.purpose)} ${t.admin_reason ? `· Admin: ${esc(t.admin_reason)}` : ""}</div>
                  </div>
                  <div style="display:flex;align-items:center;gap:6px">
                    <span class="v318-pill ${pillCls(t.status)}">${esc(t.status)}</span>
                    ${["REQUESTED", "INFO_REQUIRED"].includes(t.status) ? `<button type="button" class="ghost" data-v318-cancel-tr="${t.id}">Cancel</button>` : ""}
                  </div>
                </div>`
                  )
                  .join("")
              : '<p class="micro">No transfer requests yet.</p>'
          }
          <h3 style="margin:14px 0 8px">My Withdrawal Requests (${wds.length})</h3>
          ${
            wds.length
              ? wds
                  .map(
                    (w) => `<div class="v318-row">
                  <div>
                    <strong>${esc(w.request_code)} · ${fmtQ(w.amount_q)} Q (${esc(w.payout_method)})</strong>
                    <div class="micro">Dest: ${esc(w.destination_masked)} · Est: ${fmtUsd(w.payout_usd)} ${w.external_tx_ref ? `· TX: ${esc(w.external_tx_ref)}` : ""} ${w.admin_reason ? `· ${esc(w.admin_reason)}` : ""}</div>
                  </div>
                  <span class="v318-pill ${pillCls(w.status)}">${esc(w.status)}</span>
                </div>`
                  )
                  .join("")
              : '<p class="micro">No withdrawal requests yet.</p>'
          }
        </div>`;
    } else {
      const lb = d.leaderboard || { items: [], my_entry: null };
      const hist = d.rank_history || [];
      tabBody = `
        <div class="v318-card">
          <div style="display:flex;justify-content:space-between;align-items:center;flex-wrap:wrap;gap:8px">
            <div>
              <h3 style="margin:0">Community Leaderboard (${esc(userState.period)})</h3>
              <p class="micro" style="margin:2px 0 0">Anonymised by default · Australia/Sydney period boundaries. ${lb.my_entry ? `Your rank: <strong>#${lb.my_entry.position}</strong> (${fmtUsd(lb.my_entry.period_net_sales_usd)})` : ""}</p>
            </div>
            ${
              isDiamondPlus
                ? `<label style="display:flex;align-items:center;gap:6px;font-size:12px;font-weight:700"><input type="checkbox" id="v318FeaturedOptIn" ${p.featured_profile_opt_in ? "checked" : ""}> Featured Profile (opt-in)</label>`
                : '<span class="micro">Featured Profile opt-in unlocks at Diamond ($50,000)</span>'
            }
          </div>
          <div style="margin-top:10px">
            ${
              (lb.items || []).length
                ? lb.items
                    .map(
                      (x) => `<div class="v318-row" style="${x.is_me ? "border-color:#6c4cff;background:#f3f0ff" : ""}">
                    <div><strong>#${x.position} · ${esc(x.label)}</strong> <span class="v318-pill">${esc(x.rank?.badge_icon || "")} ${esc(x.rank?.name || "")}</span></div>
                    <div><strong>${fmtUsd(x.period_net_sales_usd)}</strong> <span class="micro">(${x.paying_customers} customers)</span></div>
                  </div>`
                    )
                    .join("")
                : '<p class="micro">No leaderboard entries yet.</p>'
            }
          </div>
        </div>
        <div class="v318-card">
          <h3 style="margin:0 0 8px">Rank &amp; Achievement History</h3>
          <p class="micro" style="margin:0 0 8px">Highest rank ever achieved: <strong>${esc(hi.badge_icon || "")} ${esc(hi.name || "Starter")}</strong>. Ranks confer recognition &amp; non-financial benefits only.</p>
          ${
            hist.length
              ? hist
                  .map(
                    (e) => `<div class="v318-row">
                  <div><strong>${esc(e.event_type)}: ${esc(e.previous_rank_code)} → ${esc(e.new_rank_code)}</strong><div class="micro">${esc(e.reason || "")} · Qualifying sales: ${fmtUsd(e.qualifying_sales_usd)}</div></div>
                  <span class="micro">${esc(new Date(e.created_at).toLocaleString())}</span>
                </div>`
                  )
                  .join("")
              : '<p class="micro">No rank transitions recorded yet.</p>'
          }
        </div>`;
    }

    host.innerHTML = `
      <div class="v318-hero">
        <div style="display:flex;justify-content:space-between;align-items:flex-start;gap:10px;flex-wrap:wrap">
          <div>
            <span class="v318-rank-badge">${esc(rk.badge_icon || "🌱")} ${esc(rk.name || "Starter")} Networker</span>
            ${hon ? `<span class="v318-rank-badge" style="margin-left:6px">🏅 Honorary: ${esc(hon.name)}</span>` : ""}
            ${p.benefits_suspended ? '<span class="v318-rank-badge" style="background:rgba(220,38,38,.45)">Benefits Suspended</span>' : ""}
            <h2 style="margin:10px 0 4px;color:#fff">Lifetime Eligible Net Sales: ${fmtUsd(p.lifetime_eligible_sales_usd)}</h2>
            <p style="margin:0;font-size:12.5px;opacity:.9">${nxt ? `Next rank: <strong>${esc(nxt.name)}</strong> (${fmtUsd(nxt.min_usd)}) · ${Number(p.next_rank_progress_percent || 0)}% · Remaining: ${fmtUsd(p.next_rank_remaining_usd)}` : "Top achievement tier reached!"} · Status: <strong>${esc(p.status)}</strong></p>
          </div>
          <button type="button" class="ghost" id="v318UserReload" style="color:#fff;border-color:rgba(255,255,255,.35)">↻ Refresh</button>
        </div>
        <div class="v318-progress-track"><div class="v318-progress-fill" style="width:${Math.min(100, Number(p.next_rank_progress_percent || 0))}%"></div></div>
        <small style="opacity:.85">Benefit: ${esc(rk.benefit_summary || "Networker dashboard")} · Highest ever: ${esc(hi.name || "Starter")}</small>
      </div>
      <div class="v318-toolbar">
        <div class="v318-tabs" style="margin:0">
          ${tabs.map(([k, lbl]) => `<button type="button" data-v318-utab="${k}" class="${userState.tab === k ? "active" : ""}">${esc(lbl)}</button>`).join("")}
        </div>
        <select id="v318UserPeriod" style="margin-left:auto">
          ${periods.map(([k, lbl]) => `<option value="${k}" ${userState.period === k ? "selected" : ""}>${esc(lbl)}</option>`).join("")}
        </select>
      </div>
      ${tabBody}`;

    $("v318UserReload")?.addEventListener("click", loadMyNetworkBusiness);
    $("v318UserPeriod")?.addEventListener("change", (e) => {
      userState.period = e.target.value;
      loadMyNetworkBusiness();
    });
    host.querySelectorAll("[data-v318-utab]").forEach((b) => {
      b.onclick = () => {
        userState.tab = b.dataset.v318Utab;
        renderMyNetworkBusiness();
      };
    });
    $("v318CopyRefLink")?.addEventListener("click", () => {
      navigator.clipboard?.writeText(d.referral_link || "").then(() => notify("Referral link copied"));
    });
    $("v318FeaturedOptIn")?.addEventListener("change", async (e) => {
      try {
        await window.api("/v318/networker/featured-opt-in", { method: "POST", body: JSON.stringify({ featured_profile_opt_in: e.target.checked }) });
        notify(e.target.checked ? "Featured profile enabled" : "Featured profile disabled");
        loadMyNetworkBusiness();
      } catch (err) {
        notify(err.message || "Update failed", true);
      }
    });
    $("v318TransferForm")?.addEventListener("submit", async (e) => {
      e.preventDefault();
      const btn = $("v318TrSubmit");
      if (btn) btn.disabled = true;
      try {
        await window.api("/v318/networker/transfers", {
          method: "POST",
          body: JSON.stringify({
            recipient_username: $("v318TrRecip").value.trim(),
            amount_q: $("v318TrAmt").value.trim(),
            purpose: $("v318TrPurpose").value.trim(),
            note: $("v318TrNote").value.trim(),
            idempotency_key: randKey("ntr"),
          }),
        });
        notify("Transfer request submitted — Q reserved pending Master Admin approval");
        await loadMyNetworkBusiness();
      } catch (err) {
        notify(err.message || "Transfer request failed", true);
      } finally {
        if (btn) btn.disabled = false;
      }
    });
    $("v318WithdrawForm")?.addEventListener("submit", async (e) => {
      e.preventDefault();
      const btn = $("v318WdSubmit");
      if (btn) btn.disabled = true;
      try {
        await window.api("/v318/networker/withdrawals", {
          method: "POST",
          body: JSON.stringify({
            amount_q: $("v318WdAmt").value.trim(),
            payout_method: $("v318WdMethod").value,
            destination: $("v318WdDest").value.trim(),
            note: $("v318WdNote").value.trim(),
            idempotency_key: randKey("nwr"),
          }),
        });
        notify("Withdrawal request submitted — Q reserved pending Master Admin review");
        await loadMyNetworkBusiness();
      } catch (err) {
        notify(err.message || "Withdrawal request failed", true);
      } finally {
        if (btn) btn.disabled = false;
      }
    });
    host.querySelectorAll("[data-v318-cancel-tr]").forEach((b) => {
      b.onclick = async () => {
        if (!window.confirm("Cancel this transfer request and release reserved Q?")) return;
        b.disabled = true;
        try {
          await window.api(`/v318/networker/transfers/${Number(b.dataset.v318CancelTr)}/cancel`, { method: "POST" });
          notify("Transfer cancelled and reserved Q returned");
          await loadMyNetworkBusiness();
        } catch (err) {
          notify(err.message || "Cancel failed", true);
          b.disabled = false;
        }
      };
    });
  }

  // =========================================================================
  // 2. ADMIN PWA SECTIONS (Networker Management, Refer & Earn, Financial Requests)
  // =========================================================================
  const adminState = { period: "all", status: "", rank: "", search: "", reqFilter: "PENDING" };

  async function renderAdminNetworkersPanel(container) {
    if (!container) return;
    container.innerHTML = '<div class="v318-card"><p class="micro">Loading Networker Management Centre…</p></div>';
    try {
      const qs = new URLSearchParams({
        period: adminState.period,
        status_filter: adminState.status,
        rank_filter: adminState.rank,
        search: adminState.search,
      });
      const [ov, ranksData, auditData] = await Promise.all([
        window.api(`/v318/admin/overview?${qs.toString()}`),
        window.api("/v318/admin/ranks"),
        window.api("/v318/admin/audit?limit=40"),
      ]);
      const s = ov.summary || {};
      const ds = ov.daily_summary || {};
      const lb = ov.leaderboard?.items || [];
      const ranks = ranksData.ranks || [];
      const audits = auditData.items || [];

      container.innerHTML = `
        <div class="v318-kpi-grid">
          <div class="v318-kpi"><small>Networkers</small><strong>${s.active_networkers || 0} / ${s.total_networkers || 0}</strong><span>Suspended: ${s.suspended_networkers || 0}</span></div>
          <div class="v318-kpi"><small>Referred Users</small><strong>${s.referred_users || 0}</strong><span>Paying: ${s.paying_customers || 0}</span></div>
          <div class="v318-kpi"><small>Net Eligible Sales</small><strong>${fmtUsd(s.net_eligible_sales_usd)}</strong><span>Refunds: ${fmtUsd(s.refunds_usd)}</span></div>
          <div class="v318-kpi"><small>Pending Requests</small><strong>${(s.pending_transfers || 0) + (s.pending_withdrawals || 0)}</strong><span>${s.pending_transfers || 0} transfers · ${s.pending_withdrawals || 0} withdrawals</span></div>
        </div>

        <div class="v318-daily-box">
          <strong>🤖 Q Daily Business Summary (${esc(ds.date_sydney || "Sydney")})</strong><br>
          New referrals: <strong>${ds.new_referrals || 0}</strong> · Paying customers: <strong>${ds.paying_customers || 0}</strong> · Net eligible sales: <strong>${fmtUsd(ds.net_eligible_sales_usd)}</strong> · Rank promotions: <strong>${ds.rank_promotions || 0}</strong> · Pending transfers: <strong>${ds.pending_transfers || 0}</strong> · Pending withdrawals: <strong>${ds.pending_withdrawals || 0}</strong> · Exceptions: <strong>${ds.review_exceptions || 0}</strong><br>
          <span class="micro">${esc(ds.note || "")}</span>
        </div>

        <div class="v318-card">
          <div class="v318-toolbar">
            <strong style="margin-right:auto">Networker Directory &amp; Leaderboard</strong>
            <select id="v318AdmPeriod">
              ${[["all","All time"],["today","Today"],["week","Week"],["month","Month"],["last_month","Last month"],["year","Year"]].map(([k,l])=>`<option value="${k}" ${adminState.period===k?"selected":""}>${l}</option>`).join("")}
            </select>
            <select id="v318AdmStatus">
              <option value="">All statuses</option>
              <option value="ACTIVE" ${adminState.status==="ACTIVE"?"selected":""}>ACTIVE</option>
              <option value="SUSPENDED" ${adminState.status==="SUSPENDED"?"selected":""}>SUSPENDED</option>
              <option value="INACTIVE" ${adminState.status==="INACTIVE"?"selected":""}>INACTIVE</option>
            </select>
            <select id="v318AdmRank">
              <option value="">All ranks</option>
              ${ranks.map((r)=>`<option value="${esc(r.code)}" ${adminState.rank===r.code?"selected":""}>${esc(r.name)}</option>`).join("")}
            </select>
            <input id="v318AdmSearch" value="${esc(adminState.search)}" placeholder="Search @user or ID">
            <button type="button" class="ghost" id="v318AdmRefresh">↻</button>
            <button type="button" class="ghost" id="v318AdmExportCsv">⬇ CSV</button>
          </div>
          ${
            lb.length
              ? lb
                  .map(
                    (x) => `<div class="v318-row">
                  <div>
                    <strong>#${x.position} · User #${x.user_id} · @${esc(x.username)}</strong>
                    <span class="v318-pill ${pillCls(x.status)}">${esc(x.status)}</span>
                    <span class="v318-pill">${esc(x.rank?.badge_icon || "")} ${esc(x.rank?.name || "Starter")}</span>
                    ${x.honorary_rank_code ? `<span class="v318-pill warn">Honorary: ${esc(x.honorary_rank_code)}</span>` : ""}
                    <div class="micro">Period: <strong>${fmtUsd(x.period_net_sales_usd)}</strong> · Lifetime: ${fmtUsd(x.lifetime_net_sales_usd)} · Customers: ${x.paying_customers} · Highest: ${esc(x.highest_rank_code)}</div>
                  </div>
                  <button type="button" class="ghost" data-v318-open-user="${x.user_id}">Manage User</button>
                </div>`
                  )
                  .join("")
              : '<p class="micro">No networkers match this filter. Open Users &amp; Support → Manage User to assign a Networker.</p>'
          }
        </div>

        <details class="v2124-admin-disclosure">
          <summary>🏆 Rank Management (8 Tiers · Thresholds, Preview &amp; Policy Version)</summary>
          <div class="v2124-admin-disclosure-body">
            <div class="v318-card">
              ${ranks
                .map(
                  (r) => `<div class="v318-row">
                <div><strong>${esc(r.badge_icon)} ${esc(r.name)} (${esc(r.code)})</strong> · Min: <strong>${fmtUsd(r.min_usd)}</strong> · v${r.policy_version} <span class="v318-pill ${r.active ? "ok" : "err"}">${r.active ? "ACTIVE" : "DISABLED"}</span><div class="micro">${esc(r.benefit_summary)}</div></div>
                <button type="button" class="ghost" data-v318-edit-rank="${esc(r.code)}">Edit</button>
              </div>`
                )
                .join("")}
              <form id="v318RankForm" style="margin-top:12px;border-top:1px solid #ece8fb;padding-top:12px">
                <strong>Create / Update Rank Definition</strong>
                <div class="v318-form-grid">
                  <label>Code<input id="v318RkCode" required placeholder="GOLD"></label>
                  <label>Name<input id="v318RkName" required placeholder="Gold"></label>
                  <label>Order<input id="v318RkOrder" type="number" min="1" max="99" value="4" required></label>
                  <label>Min Sales (USD)<input id="v318RkMin" type="number" min="0" step="1" value="10000" required></label>
                  <label>Badge Icon<input id="v318RkIcon" value="🥇"></label>
                  <label>Colour<input id="v318RkColor" value="#D97706"></label>
                  <label>Benefit Summary<input id="v318RkBenefit" placeholder="Priority support"></label>
                  <label>Active<select id="v318RkActive"><option value="1">Active</option><option value="0">Disabled</option></select></label>
                  <label>Change Reason (required)<input id="v318RkReason" required minlength="4" placeholder="Policy review update"></label>
                </div>
                <div style="display:flex;gap:8px;flex-wrap:wrap">
                  <button type="button" class="ghost" id="v318RkPreviewBtn">👁 Preview Impact</button>
                  <button type="submit" class="primary">Save Rank Policy</button>
                </div>
                <p id="v318RkPreviewOut" class="micro" style="margin-top:6px"></p>
              </form>
            </div>
          </div>
        </details>

        <details class="v2124-admin-disclosure">
          <summary>📜 Networker Audit Log (${audits.length})</summary>
          <div class="v2124-admin-disclosure-body">
            <div class="v318-card">
              ${audits.map((a) => `<div class="v318-row"><div><strong>${esc(a.action)}</strong> ${a.request_ref ? `· ${esc(a.request_ref)}` : ""} ${a.target_user_id ? `· User #${a.target_user_id}` : ""}<div class="micro">${a.previous_status || a.new_status ? `${esc(a.previous_status)} → ${esc(a.new_status)} · ` : ""}${esc(a.reason)}</div></div><span class="micro">${esc(new Date(a.created_at).toLocaleString())}</span></div>`).join("") || '<p class="micro">No audit entries yet.</p>'}
            </div>
          </div>
        </details>`;

      $("v318AdmPeriod").onchange = (e) => { adminState.period = e.target.value; renderAdminNetworkersPanel(container); };
      $("v318AdmStatus").onchange = (e) => { adminState.status = e.target.value; renderAdminNetworkersPanel(container); };
      $("v318AdmRank").onchange = (e) => { adminState.rank = e.target.value; renderAdminNetworkersPanel(container); };
      $("v318AdmSearch").onchange = (e) => { adminState.search = e.target.value; renderAdminNetworkersPanel(container); };
      $("v318AdmRefresh").onclick = () => renderAdminNetworkersPanel(container);
      $("v318AdmExportCsv").onclick = async () => {
        try {
          const token = localStorage.getItem("lemmiq_token") || "";
          const resp = await fetch(`/v318/admin/export/leaderboard.csv?period=${encodeURIComponent(adminState.period)}`, { headers: { Authorization: `Bearer ${token}` } });
          if (!resp.ok) throw new Error("Export failed");
          const blob = await resp.blob();
          const url = URL.createObjectURL(blob);
          const a = document.createElement("a");
          a.href = url; a.download = `lemmiq-networkers-${adminState.period}.csv`; a.click();
          setTimeout(() => URL.revokeObjectURL(url), 1000);
        } catch (err) { notify(err.message || "Export failed", true); }
      };
      container.querySelectorAll("[data-v318-open-user]").forEach((b) => {
        b.onclick = () => {
          const uid = Number(b.dataset.v318OpenUser);
          if (typeof window.v28OpenAdminUser === "function") window.v28OpenAdminUser(uid);
          else notify(`Open Users & Support and manage User #${uid}`);
        };
      });
      container.querySelectorAll("[data-v318-edit-rank]").forEach((b) => {
        b.onclick = () => {
          const r = ranks.find((x) => x.code === b.dataset.v318EditRank);
          if (!r) return;
          $("v318RkCode").value = r.code;
          $("v318RkName").value = r.name;
          $("v318RkOrder").value = r.sort_order;
          $("v318RkMin").value = r.min_usd;
          $("v318RkIcon").value = r.badge_icon;
          $("v318RkColor").value = r.color_hex;
          $("v318RkBenefit").value = r.benefit_summary;
          $("v318RkActive").value = r.active ? "1" : "0";
          $("v318RkReason").focus();
        };
      });
      const rankPayload = () => ({
        code: $("v318RkCode").value.trim().toUpperCase(),
        name: $("v318RkName").value.trim(),
        sort_order: Number($("v318RkOrder").value || 1),
        min_usd: $("v318RkMin").value.trim(),
        badge_icon: $("v318RkIcon").value.trim() || "⭐",
        color_hex: $("v318RkColor").value.trim() || "#6C4DFF",
        benefit_summary: $("v318RkBenefit").value.trim(),
        active: $("v318RkActive").value === "1",
        reason: $("v318RkReason").value.trim() || "Policy preview",
      });
      $("v318RkPreviewBtn").onclick = async () => {
        try {
          const pr = await window.api("/v318/admin/ranks/preview", { method: "POST", body: JSON.stringify(rankPayload()) });
          $("v318RkPreviewOut").textContent = `Preview: ${pr.affected_promoted} promoted · ${pr.affected_demoted} demoted · ${pr.unchanged} unchanged (out of ${pr.total_networkers} networkers).`;
        } catch (err) { notify(err.message || "Preview failed", true); }
      };
      $("v318RankForm").onsubmit = async (e) => {
        e.preventDefault();
        try {
          await window.api("/v318/admin/ranks", { method: "PUT", body: JSON.stringify(rankPayload()) });
          notify("Rank definition saved and networkers recalculated");
          renderAdminNetworkersPanel(container);
        } catch (err) { notify(err.message || "Save failed", true); }
      };
    } catch (e) {
      container.innerHTML = `<div class="v318-card"><p class="micro">${esc(e.message || "Master Admin required")}</p></div>`;
    }
  }

  async function renderAdminReferEarnPanel(container) {
    if (!container) return;
    container.innerHTML = '<div class="v318-card"><p class="micro">Loading Refer &amp; Earn Analytics…</p></div>';
    try {
      const ov = await window.api("/v318/admin/overview?period=all");
      const pols = ov.product_policies || [];
      container.innerHTML = `
        <div class="v318-card">
          <h3 style="margin:0 0 8px">Inspect Any User's Refer &amp; Earn Analytics</h3>
          <form id="v318RefLookupForm" class="v318-toolbar">
            <input id="v318RefLookupQ" required placeholder="@username or numeric User ID" style="min-width:200px">
            <select id="v318RefLookupPeriod">
              <option value="all">All time</option><option value="today">Today</option><option value="week">Week</option><option value="month">Month</option><option value="last_month">Last month</option>
            </select>
            <button type="submit" class="primary">Inspect</button>
          </form>
          <div id="v318RefLookupOut"><p class="micro">Enter any user to see direct referrals, conversion rate, genuine package sales, refunds, and attributed commissions.</p></div>
        </div>
        <div class="v318-card">
          <h3 style="margin:0 0 6px">Eligible Product &amp; Commission Policies</h3>
          <p class="micro" style="margin:0 0 10px">Investment/return-generating package commissions are disabled by default pending compliance review. Toggle sales-rank eligibility and direct-service commissions independently.</p>
          ${pols
            .map(
              (p) => `<div class="v318-row">
            <div>
              <strong>${esc(p.label)} (${esc(p.package_code)})</strong>
              ${p.is_return_generating ? '<span class="v318-pill warn">Return-generating</span>' : '<span class="v318-pill ok">Direct service</span>'}
              <div class="micro">Sales Rank Eligible: <strong>${p.eligible_for_sales_rank ? "YES" : "NO"}</strong> · Commission Eligible: <strong>${p.eligible_for_commission ? "ON" : "OFF"}</strong></div>
            </div>
            <div style="display:flex;gap:6px">
              <button type="button" class="ghost" data-v318-pol-rank="${esc(p.package_code)}" data-cur="${p.eligible_for_sales_rank ? "1" : "0"}">Toggle Rank</button>
              <button type="button" class="ghost" data-v318-pol-comm="${esc(p.package_code)}" data-cur="${p.eligible_for_commission ? "1" : "0"}">Toggle Comm</button>
            </div>
          </div>`
            )
            .join("")}
        </div>`;

      $("v318RefLookupForm").onsubmit = async (e) => {
        e.preventDefault();
        const q = $("v318RefLookupQ").value.trim();
        const per = $("v318RefLookupPeriod").value;
        const out = $("v318RefLookupOut");
        out.innerHTML = '<p class="micro">Loading…</p>';
        try {
          let uid = /^\d+$/.test(q) ? Number(q) : null;
          if (!uid) {
            const uname = q.replace(/^@/, "").toLowerCase();
            const list = await window.api(`/v28/admin/users?q=${encodeURIComponent(uname)}`);
            const m = (list || []).find((x) => String(x.user?.username || "").toLowerCase() === uname);
            if (!m) throw new Error("User not found");
            uid = m.user.id;
          }
          const d = await window.api(`/v318/admin/users/${uid}/manage?period=${encodeURIComponent(per)}`);
          const an = d.analytics || {};
          const acq = an.acquisition || {};
          const pkg = an.package_performance || {};
          const comm = an.commission || {};
          out.innerHTML = `
            <div class="v318-kpi-grid">
              <div class="v318-kpi"><small>Direct Referrals</small><strong>${acq.direct_registrations || 0}</strong><span>Conv: ${acq.conversion_rate_percent || 0}% · Verified: ${acq.verified_referrals || 0}</span></div>
              <div class="v318-kpi"><small>Net Eligible Sales</small><strong>${fmtUsd(pkg.net_eligible_sales_usd)}</strong><span>Gross ${fmtUsd(pkg.gross_paid_usd)} · Refunds ${fmtUsd(pkg.refunds_usd)}</span></div>
              <div class="v318-kpi"><small>Commissions</small><strong>${fmtQ(comm.earned_q)} Q</strong><span>Paid ${fmtQ(comm.paid_q)} · Pending ${fmtQ(comm.pending_q)} · Rev ${fmtQ(comm.reversed_q)}</span></div>
            </div>
            <h4 style="margin:10px 0 6px">Attributed Sales (${(an.sales || []).length})</h4>
            ${(an.sales || []).map((s) => `<div class="v318-row"><div><strong>Order #${s.payment_order_id} · @${esc(s.customer_username)} · ${esc(s.package_code)}</strong><div class="micro">Gross ${fmtUsd(s.gross_usd)} · Refunded ${fmtUsd(s.refunded_usd)} · Net <strong>${fmtUsd(s.net_usd)}</strong></div></div><div style="display:flex;gap:6px;align-items:center"><span class="v318-pill ${pillCls(s.status)}">${esc(s.status)}</span>${s.net_usd > 0 ? `<button type="button" class="ghost" data-v318-refund="${s.payment_order_id}" data-max="${s.net_usd}">Record Refund</button>` : ""}</div></div>`).join("") || '<p class="micro">No attributed completed sales in this period.</p>'}`;
          out.querySelectorAll("[data-v318-refund]").forEach((btn) => {
            btn.onclick = async () => {
              const pid = Number(btn.dataset.v318Refund);
              const amt = window.prompt(`Refund amount in USD (max ${btn.dataset.max}):`, btn.dataset.max);
              if (!amt) return;
              const reason = window.prompt("Refund / reversal reason (min 5 chars):", "Customer refund verified");
              if (!reason) return;
              try {
                await window.api(`/v318/admin/sales/${pid}/refund`, { method: "POST", body: JSON.stringify({ refund_usd: amt.trim(), reason: reason.trim() }) });
                notify("Refund recorded and rank recalculated");
                $("v318RefLookupForm").dispatchEvent(new Event("submit"));
              } catch (err) { notify(err.message || "Refund failed", true); }
            };
          });
        } catch (err) {
          out.innerHTML = `<p class="micro">${esc(err.message || "Lookup failed")}</p>`;
        }
      };

      const togglePol = async (code, field, nextVal) => {
        const cur = pols.find((x) => x.package_code === code);
        if (!cur) return;
        const body = {
          label: cur.label,
          eligible_for_sales_rank: field === "rank" ? nextVal : cur.eligible_for_sales_rank,
          eligible_for_commission: field === "comm" ? nextVal : cur.eligible_for_commission,
          is_return_generating: cur.is_return_generating,
          reason: `Master Admin toggled ${field} to ${nextVal}`,
        };
        try {
          await window.api(`/v318/admin/product-policies/${encodeURIComponent(code)}`, { method: "PUT", body: JSON.stringify(body) });
          notify(`Policy updated for ${code}`);
          renderAdminReferEarnPanel(container);
        } catch (err) { notify(err.message || "Policy update failed", true); }
      };
      container.querySelectorAll("[data-v318-pol-rank]").forEach((b) => { b.onclick = () => togglePol(b.dataset.v318PolRank, "rank", b.dataset.cur !== "1"); });
      container.querySelectorAll("[data-v318-pol-comm]").forEach((b) => { b.onclick = () => togglePol(b.dataset.v318PolComm, "comm", b.dataset.cur !== "1"); });
    } catch (e) {
      container.innerHTML = `<div class="v318-card"><p class="micro">${esc(e.message || "Master Admin required")}</p></div>`;
    }
  }

  async function renderAdminFinancialRequestsPanel(container) {
    if (!container) return;
    container.innerHTML = '<div class="v318-card"><p class="micro">Loading Financial Requests…</p></div>';
    try {
      const [data, pqWdData] = await Promise.all([
        window.api(`/v318/admin/requests?status=${encodeURIComponent(adminState.reqFilter)}`),
        window.api("/v21311/redeem/admin/requests").catch(() => ({ requests: [] })),
      ]);
      const trs = data.transfers || [];
      const wds = data.withdrawals || [];
      const allPqWds = pqWdData?.requests || [];
      const pqWds = adminState.reqFilter === "PENDING" ? allPqWds.filter((x) => x.status === "PENDING") : allPqWds;
      container.innerHTML = `
        <div class="v318-toolbar">
          <div class="v318-tabs" style="margin:0">
            <button type="button" data-v318-rf="PENDING" class="${adminState.reqFilter === "PENDING" ? "active" : ""}">Pending Queue</button>
            <button type="button" data-v318-rf="ALL" class="${adminState.reqFilter === "ALL" ? "active" : ""}">All History</button>
          </div>
          <button type="button" class="ghost" id="v318FinRefresh" style="margin-left:auto">↻ Refresh</button>
        </div>

        <div class="v318-card">
          <h3 style="margin:0 0 6px">Q Predict Sell Q · USDT Withdrawals (${pqWds.length})</h3>
          <p class="micro" style="margin:0 0 8px">Independent Q Predict wallet redemptions (<code>PQS-...</code>). Separate from Q Economy.</p>
          ${
            pqWds.length
              ? pqWds
                  .map(
                    (o) => `<div class="v318-row">
                  <div>
                    <strong>${esc(o.code)} · ${fmtQ(o.q_amount)} Q → ${Number(o.payout_usdt || 0).toFixed(2)} USDT (${esc(o.network)})</strong> · User #${Number(o.user_id)}
                    <div class="micro">Recipient: <code>${esc(o.destination)}</code> ${o.tx_hash ? `· TX: ${esc(o.tx_hash)}` : ""} ${o.notes ? `· ${esc(o.notes)}` : ""}</div>
                  </div>
                  <div style="display:flex;gap:6px;flex-wrap:wrap;align-items:center">
                    <span class="v318-pill ${pillCls(o.status)}">${esc(o.status)}</span>
                    ${
                      o.status === "PENDING"
                        ? `<button type="button" class="primary" data-v318-pq-complete="${Number(o.id)}">✓ Verify TXID &amp; Pay</button>
                           <button type="button" class="ghost" data-v318-pq-manual="${Number(o.id)}">✓ Manual Approve (No TXID)</button>
                           <button type="button" class="ghost" data-v318-pq-reject="${Number(o.id)}">✕ Reject &amp; Refund Q</button>`
                        : ""
                    }
                  </div>
                </div>`
                  )
                  .join("")
              : '<p class="micro">No Q Predict withdrawal requests in this view.</p>'
          }
        </div>

        <div class="v318-card">
          <h3 style="margin:0 0 8px">Networker Q Transfer Requests (${trs.length})</h3>
          ${
            trs.length
              ? trs
                  .map(
                    (t) => `<div class="v318-row">
                  <div>
                    <strong>${esc(t.request_code)} · ${fmtQ(t.amount_q)} Q</strong> · @${esc(t.requester_username)} → @${esc(t.recipient_username)}
                    <div class="micro">Purpose: ${esc(t.purpose)} ${t.note ? `· ${esc(t.note)}` : ""} · Reserve held: ${t.reserve_held ? "YES" : "NO"} ${t.admin_reason ? `· Admin: ${esc(t.admin_reason)}` : ""}</div>
                  </div>
                  <div style="display:flex;gap:6px;flex-wrap:wrap;align-items:center">
                    <span class="v318-pill ${pillCls(t.status)}">${esc(t.status)}</span>
                    ${
                      ["REQUESTED", "INFO_REQUIRED"].includes(t.status)
                        ? `<button type="button" class="primary" data-v318-tr-act="APPROVE" data-id="${t.id}">✓ Approve</button>
                           <button type="button" class="ghost" data-v318-tr-act="REQUEST_INFO" data-id="${t.id}">? Info</button>
                           <button type="button" class="ghost" data-v318-tr-act="REJECT" data-id="${t.id}">✕ Reject</button>`
                        : ""
                    }
                  </div>
                </div>`
                  )
                  .join("")
              : '<p class="micro">No Q transfer requests in this view.</p>'
          }
        </div>

        <div class="v318-card">
          <h3 style="margin:0 0 8px">Networker Withdrawal Requests (${wds.length})</h3>
          ${
            wds.length
              ? wds
                  .map(
                    (w) => `<div class="v318-row">
                  <div>
                    <strong>${esc(w.request_code)} · ${fmtQ(w.amount_q)} Q (${fmtUsd(w.payout_usd)} net)</strong> · @${esc(w.requester_username)}
                    <div class="micro">${esc(w.payout_method)} · Dest: <code>${esc(w.destination_raw || w.destination_masked)}</code> · Reserve held: <strong>${w.reserve_held ? "YES" : "NO"}</strong> ${w.external_tx_ref ? `· TX: ${esc(w.external_tx_ref)}` : ""} ${w.admin_reason ? `· ${esc(w.admin_reason)}` : ""}</div>
                  </div>
                  <div style="display:flex;gap:6px;flex-wrap:wrap;align-items:center">
                    <span class="v318-pill ${pillCls(w.status)}">${esc(w.status)}</span>
                    ${
                      !["COMPLETED", "REJECTED", "CANCELLED"].includes(w.status)
                        ? `<button type="button" class="ghost" data-v318-wd-st="UNDER_REVIEW" data-id="${w.id}">Review</button>
                           <button type="button" class="ghost" data-v318-wd-st="PROCESSING" data-id="${w.id}">Processing</button>
                           <button type="button" class="primary" data-v318-wd-st="COMPLETED" data-id="${w.id}">✓ Complete</button>
                           <button type="button" class="ghost" data-v318-wd-manual="${w.id}">✓ Manual (No TXID)</button>
                           <button type="button" class="ghost" data-v318-wd-st="FAILED_HOLD" data-id="${w.id}">Hold</button>
                           ${!["PROCESSING", "FAILED_HOLD"].includes(w.status) ? `<button type="button" class="ghost" data-v318-wd-st="REJECTED" data-id="${w.id}">✕ Reject</button>` : ""}`
                        : ""
                    }
                  </div>
                </div>`
                  )
                  .join("")
              : '<p class="micro">No withdrawal requests in this view.</p>'
          }
        </div>`;

      container.querySelectorAll("[data-v318-rf]").forEach((b) => {
        b.onclick = () => { adminState.reqFilter = b.dataset.v318Rf; renderAdminFinancialRequestsPanel(container); };
      });
      $("v318FinRefresh").onclick = () => renderAdminFinancialRequestsPanel(container);
      container.querySelectorAll("[data-v318-pq-complete]").forEach((b) => {
        b.onclick = async () => {
          const id = Number(b.dataset.v318PqComplete);
          const tx = window.prompt("Enter the outgoing USDT transaction hash (64-66 chars). On-chain verification is required:", "") || "";
          if (tx.trim().length < 64) return notify("Enter a valid outgoing transaction hash (64-66 characters)", true);
          b.disabled = true;
          try {
            await window.api(`/v21311/redeem/admin/requests/${id}/complete`, { method: "POST", body: JSON.stringify({ tx_hash: tx.trim() }) });
            notify("Q Predict withdrawal verified on-chain & marked paid");
            renderAdminFinancialRequestsPanel(container);
          } catch (err) { notify(err.message || "Verification failed", true); b.disabled = false; }
        };
      });
      container.querySelectorAll("[data-v318-pq-manual]").forEach((b) => {
        b.onclick = async () => {
          const id = Number(b.dataset.v318PqManual);
          const reason = window.prompt("Audit reason for manual approval WITHOUT TXID (min 8 chars):", "Paid manually by Master Admin") || "";
          if (reason.trim().length < 8) return notify("Please enter an audit reason (at least 8 characters)", true);
          if (!window.confirm("Confirm manual approval WITHOUT blockchain TXID verification? This will be logged as MANUAL PAID.")) return;
          b.disabled = true;
          try {
            await window.api(`/v21311/redeem/admin/requests/${id}/manual-complete`, { method: "POST", body: JSON.stringify({ reason: reason.trim() }) });
            notify("Q Predict withdrawal manually approved & marked paid");
            renderAdminFinancialRequestsPanel(container);
          } catch (err) { notify(err.message || "Manual approval failed", true); b.disabled = false; }
        };
      });
      container.querySelectorAll("[data-v318-wd-manual]").forEach((b) => {
        b.onclick = async () => {
          const id = Number(b.dataset.v318WdManual);
          const reason = window.prompt("Audit reason for manual completion WITHOUT TXID (min 8 chars):", "Paid manually by Master Admin") || "";
          if (reason.trim().length < 8) return notify("Please enter an audit reason (at least 8 characters)", true);
          if (!window.confirm("Confirm manual completion WITHOUT TXID? Reserve will be consumed and logged as MANUAL_NO_TXID.")) return;
          b.disabled = true;
          try {
            await window.api(`/v318/admin/withdrawals/${id}/transition`, {
              method: "POST",
              body: JSON.stringify({ status: "COMPLETED", reason: reason.trim(), external_tx_ref: "", manual_without_txid: true }),
            });
            notify("Networker withdrawal manually completed (No TXID)");
            renderAdminFinancialRequestsPanel(container);
          } catch (err) { notify(err.message || "Manual completion failed", true); b.disabled = false; }
        };
      });
      container.querySelectorAll("[data-v318-pq-reject]").forEach((b) => {
        b.onclick = async () => {
          const id = Number(b.dataset.v318PqReject);
          const reason = window.prompt("Reason for rejecting & refunding Q (min 8 chars):", "") || "";
          if (reason.trim().length < 8) return notify("Please enter a reason (at least 8 characters)", true);
          b.disabled = true;
          try {
            await window.api(`/v21311/redeem/admin/requests/${id}/reject`, { method: "POST", body: JSON.stringify({ reason: reason.trim() }) });
            notify("Q Predict withdrawal rejected and Q refunded to user");
            renderAdminFinancialRequestsPanel(container);
          } catch (err) { notify(err.message || "Reject failed", true); b.disabled = false; }
        };
      });
      container.querySelectorAll("[data-v318-tr-act]").forEach((b) => {
        b.onclick = async () => {
          const dec = b.dataset.v318TrAct;
          const id = Number(b.dataset.id);
          const reason = window.prompt(`Reason for ${dec}:`, dec === "APPROVE" ? "Approved by Master Admin" : "");
          if (!reason || reason.trim().length < 3) return;
          try {
            await window.api(`/v318/admin/transfers/${id}/review`, { method: "POST", body: JSON.stringify({ decision: dec, reason: reason.trim() }) });
            notify(`Transfer ${dec.toLowerCase()}d`);
            renderAdminFinancialRequestsPanel(container);
          } catch (err) { notify(err.message || "Action failed", true); }
        };
      });
      container.querySelectorAll("[data-v318-wd-st]").forEach((b) => {
        b.onclick = async () => {
          const st = b.dataset.v318WdSt;
          const id = Number(b.dataset.id);
          let txRef = "";
          if (st === "COMPLETED") {
            txRef = window.prompt("Enter confirmed external payment transaction hash/reference (required):", "") || "";
            if (txRef.trim().length < 6) return notify("External transaction reference is required", true);
          }
          const reason = window.prompt(`Audit reason for ${st}:`, st === "COMPLETED" ? "External payment confirmed" : "");
          if (!reason || reason.trim().length < 3) return;
          try {
            await window.api(`/v318/admin/withdrawals/${id}/transition`, {
              method: "POST",
              body: JSON.stringify({ status: st, reason: reason.trim(), external_tx_ref: txRef.trim() }),
            });
            notify(`Withdrawal updated to ${st}`);
            renderAdminFinancialRequestsPanel(container);
          } catch (err) { notify(err.message || "Transition failed", true); }
        };
      });
    } catch (e) {
      container.innerHTML = `<div class="v318-card"><p class="micro">${esc(e.message || "Master Admin required")}</p></div>`;
    }
  }

  // =========================================================================
  // 3. MANAGE USER MODAL EXTENSION (Page 2 & 3)
  // =========================================================================
  window.v318MountManageUser = async function (userId, anchorEl) {
    if (!anchorEl) return;
    const box = document.createElement("section");
    box.className = "v318-manage-box";
    box.innerHTML = '<p class="micro">Loading Networker &amp; Refer &amp; Earn details…</p>';
    anchorEl.after(box);

    const loadBox = async () => {
      try {
        const d = await window.api(`/v318/admin/users/${userId}/manage?period=all`);
        const p = d.profile;
        const an = d.analytics || {};
        const acq = an.acquisition || {};
        const pkg = an.package_performance || {};
        const comm = an.commission || {};
        box.innerHTML = `
          <div style="display:flex;justify-content:space-between;align-items:center;gap:8px;flex-wrap:wrap">
            <strong>🤝 Networker &amp; Refer &amp; Earn</strong>
            ${p ? `<span class="v318-pill ${pillCls(p.status)}">${esc(p.status)} · ${esc(p.current_rank?.badge_icon || "")} ${esc(p.current_rank?.name || "Starter")}</span>` : '<span class="v318-pill">Standard User</span>'}
          </div>
          <div class="v318-kpi-grid" style="margin:8px 0">
            <div class="v318-kpi"><small>Direct Referrals</small><strong>${acq.total_all_time_referrals || 0}</strong><span>Paying: ${acq.paying_customers || 0} (${acq.conversion_rate_percent || 0}%)</span></div>
            <div class="v318-kpi"><small>Net Eligible Sales</small><strong>${fmtUsd(pkg.net_eligible_sales_usd)}</strong><span>Refunds: ${fmtUsd(pkg.refunds_usd)}</span></div>
            <div class="v318-kpi"><small>Commissions</small><strong>${fmtQ(comm.earned_q)} Q</strong><span>Paid ${fmtQ(comm.paid_q)} · Pending ${fmtQ(comm.pending_q)}</span></div>
          </div>
          <form data-v318-assign-form>
            <div class="v318-form-grid">
              <label>Networker Status<select data-f="status">
                <option value="ACTIVE" ${p?.status === "ACTIVE" ? "selected" : ""}>ACTIVE (Networker)</option>
                <option value="SUSPENDED" ${p?.status === "SUSPENDED" ? "selected" : ""}>SUSPENDED</option>
                <option value="INACTIVE" ${!p || p.status === "INACTIVE" ? "selected" : ""}>INACTIVE / Removed</option>
              </select></label>
              <label>Commission % (direct services)<input type="number" step="0.5" min="0" max="50" data-f="comm" value="${p ? p.commission_percent : 20}"></label>
              <label>Daily Transfer Limit (Q)<input type="number" min="0" data-f="tlim" value="${p ? p.daily_transfer_limit_q : 1000}"></label>
              <label>Daily Withdraw Limit (Q)<input type="number" min="0" data-f="wlim" value="${p ? p.daily_withdrawal_limit_q : 1000}"></label>
              <label>Honorary Rank (optional)<select data-f="hon">
                <option value="">None</option>
                ${["BRONZE","SILVER","GOLD","PLATINUM","DIAMOND","ELITE","CROWN_AMBASSADOR"].map((c)=>`<option value="${c}" ${p?.honorary_rank?.code===c?"selected":""}>${c}</option>`).join("")}
              </select></label>
              <label>Internal Notes<input data-f="notes" value="${esc(p?.internal_notes || "")}" placeholder="Partner notes"></label>
            </div>
            <div style="display:flex;gap:12px;flex-wrap:wrap;font-size:12px;margin:6px 0 10px">
              <label><input type="checkbox" data-f="can_tr" ${!p || p.can_request_transfer ? "checked" : ""}> Allow Transfer Requests</label>
              <label><input type="checkbox" data-f="can_wd" ${!p || p.can_request_withdrawal ? "checked" : ""}> Allow Withdrawal Requests</label>
              <label><input type="checkbox" data-f="req_app" ${!p || p.require_transfer_approval ? "checked" : ""}> Require Approval on Q Transfers</label>
              <label><input type="checkbox" data-f="ben_susp" ${p?.benefits_suspended ? "checked" : ""}> Suspend Rank Benefits</label>
            </div>
            <button type="submit" class="primary">${p ? "Save Networker Settings" : "Assign as Networker"}</button>
          </form>`;
        box.querySelector("[data-v318-assign-form]").onsubmit = async (ev) => {
          ev.preventDefault();
          const f = (k) => box.querySelector(`[data-f="${k}"]`);
          const body = {
            status: f("status").value,
            commission_percent: f("comm").value || "20",
            daily_transfer_limit_q: f("tlim").value || "1000",
            daily_withdrawal_limit_q: f("wlim").value || "1000",
            honorary_rank_code: f("hon").value || null,
            internal_notes: f("notes").value.trim(),
            can_request_transfer: f("can_tr").checked,
            can_request_withdrawal: f("can_wd").checked,
            require_transfer_approval: f("req_app").checked,
            benefits_suspended: f("ben_susp").checked,
            reason: "Updated from Manage User",
          };
          try {
            await window.api(`/v318/admin/users/${userId}/networker`, { method: "POST", body: JSON.stringify(body) });
            notify("Networker settings saved");
            loadBox();
          } catch (err) {
            notify(err.message || "Failed to save networker settings", true);
          }
        };
      } catch (err) {
        box.innerHTML = `<p class="micro">Networker controls unavailable: ${esc(err.message || "Error")}</p>`;
      }
    };
    loadBox();
  };

  // =========================================================================
  // 4. EVENT WIRING (Admin Section Navigation + More Menu View)
  // =========================================================================
  document.addEventListener("lemmiq:admin-section", (ev) => {
    const sec = ev.detail;
    const panel = document.querySelector(`[data-v2124-admin-panel="${sec}"]`);
    if (!panel) return;
    let body = panel.querySelector(".v318-admin-panel-root");
    if (!body) {
      body = document.createElement("div");
      body.className = "v318-admin-panel-root";
      panel.append(body);
    }
    if (sec === "networkers") renderAdminNetworkersPanel(body);
    else if (sec === "refer_earn") renderAdminReferEarnPanel(body);
    else if (sec === "financial_requests") renderAdminFinancialRequestsPanel(body);
  });

  // Watch for navigation to #view-networker
  const mo = new MutationObserver(() => {
    const v = $("view-networker");
    if (v && v.classList.contains("active")) {
      if (!v.dataset.v318Loaded) {
        v.dataset.v318Loaded = "1";
        loadMyNetworkBusiness();
      }
    } else if (v) {
      delete v.dataset.v318Loaded;
    }
  });
  document.addEventListener("DOMContentLoaded", () => {
    const v = $("view-networker");
    if (v) mo.observe(v, { attributes: true, attributeFilter: ["class"] });
  });
})();
