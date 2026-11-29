/* Whistle dashboard — no build step, no framework. */
(() => {
  "use strict";

  const state = { experiments: [], summary: null, approvals: [], config: null, filter: "all" };

  const $ = (sel) => document.querySelector(sel);
  const esc = (value) =>
    String(value ?? "").replace(/[&<>"']/g, (c) => ({ "&": "&amp;", "<": "&lt;", ">": "&gt;", '"': "&quot;", "'": "&#39;" }[c]));

  const pct = (value, digits = 1) =>
    value === null || value === undefined || Number.isNaN(value) ? "—" : `${(value * 100).toFixed(digits)}%`;

  const num = (value) => (value === null || value === undefined ? "—" : Number(value).toLocaleString());

  const relativeTime = (iso) => {
    if (!iso) return "never";
    const diff = (Date.now() - new Date(iso).getTime()) / 1000;
    if (diff < 45) return "just now";
    if (diff < 3600) return `${Math.round(diff / 60)}m ago`;
    if (diff < 86400) return `${Math.round(diff / 3600)}h ago`;
    return `${Math.round(diff / 86400)}d ago`;
  };

  async function api(path, options = {}) {
    const response = await fetch(path, {
      headers: { "Content-Type": "application/json" },
      ...options,
    });
    const text = await response.text();
    const body = text ? JSON.parse(text) : null;
    if (!response.ok) {
      throw new Error((body && (body.detail || body.message)) || `HTTP ${response.status}`);
    }
    return body;
  }

  function toast(message, kind = "") {
    const el = $("#toast");
    el.textContent = message;
    el.className = `toast ${kind ? `is-${kind}` : ""}`;
    el.hidden = false;
    clearTimeout(toast._timer);
    toast._timer = setTimeout(() => { el.hidden = true; }, 5200);
  }

  const VERDICT_LABEL = {
    ready_to_ship: "Ready to ship",
    srm: "SRM — do not trust",
    guardrail_breach: "Guardrail breach",
    at_risk: "Control winning",
    collecting: "Collecting",
    healthy: "Healthy",
    inconclusive: "Inconclusive",
    paused: "Paused",
    shipped: "Shipped",
    stopped: "Stopped",
  };

  const ACCENT = {
    ready_to_ship: "var(--good)",
    srm: "var(--bad)",
    guardrail_breach: "var(--bad)",
    at_risk: "var(--warn)",
    collecting: "var(--muted-2)",
    healthy: "var(--info)",
    inconclusive: "var(--warn)",
    paused: "var(--muted-2)",
    shipped: "var(--violet)",
    stopped: "var(--muted-2)",
  };

  // ---------------------------------------------------------------- rendering
  function renderKpis() {
    const s = state.summary || {};
    $("#kpi-experiments").textContent = s.experiments ?? "—";
    $("#kpi-exposures").textContent = s.total_exposures ? `${num(s.total_exposures)} exposures seen` : "no exposures yet";
    $("#kpi-ready").textContent = s.ready_to_ship ?? 0;
    $("#kpi-risk").textContent = s.at_risk ?? 0;
    $("#kpi-approvals").textContent = s.pending_approvals ?? 0;
    const badge = $("#tab-approval-count");
    badge.textContent = s.pending_approvals ?? 0;
    badge.hidden = !s.pending_approvals;
  }

  function variantRow(variant, experiment) {
    const leader = experiment.winner === variant.variant;
    const control = variant.variant === experiment.control;
    const prob = variant.chance_to_win ?? experiment.chance_to_win?.[variant.variant];
    return `
      <div class="variant ${control ? "is-control" : ""} ${leader && !control ? "is-leader" : ""}">
        <div class="variant-name">
          ${esc(variant.variant)}
          ${control ? '<span class="variant-tag">control</span>' : ""}
          ${leader && !control ? '<span class="variant-tag" style="color:var(--good);border-color:rgba(52,211,153,.4)">leader</span>' : ""}
        </div>
        <div class="num rate">${pct(variant.rate, 2)}<small>${num(variant.conversions)}/${num(variant.exposures)}</small></div>
        <div class="num">${variant.ci_low != null ? `${pct(variant.ci_low, 2)}–${pct(variant.ci_high, 2)}` : "—"}<small>95% CI</small></div>
        <div class="num">
          <div class="prob">
            <span>${prob != null ? pct(prob, 0) : "—"}</span>
            <span class="prob-bar"><span style="width:${Math.round((prob || 0) * 100)}%"></span></span>
          </div>
          <small>chance best</small>
        </div>
      </div>`;
  }

  function card(experiment) {
    const verdict = experiment.verdict || "collecting";
    const accent = ACCENT[verdict] || "var(--line)";
    const winner = experiment.winner && experiment.winner !== experiment.control ? experiment.winner : null;
    const canShip = verdict === "ready_to_ship";
    // Never offer a rollout when the numbers are untrustworthy, or once shipped.
    const shippable = winner && !["srm", "guardrail_breach", "shipped", "stopped"].includes(verdict);
    const guardrailBreach = (experiment.guardrails || []).find((g) => g.breached);

    const eta = experiment.hours_to_decision != null
      ? ` · ~${experiment.hours_to_decision < 1 ? "<1" : Math.round(experiment.hours_to_decision)}h to decision`
      : "";

    return `
      <article class="card" style="--accent:${accent}" data-id="${experiment.experiment_id}">
        <div class="card-head">
          <div class="card-title">
            <h3>${esc(experiment.name)}</h3>
            <span class="flag-name">${esc(experiment.feature_name)}</span>
          </div>
          <span class="pill pill-${esc(verdict)}">${esc(VERDICT_LABEL[verdict] || verdict)}</span>
        </div>
        ${experiment.hypothesis ? `<p class="hypothesis">“${esc(experiment.hypothesis)}”</p>` : ""}
        <div class="variants">
          ${(experiment.variants || []).map((v) => variantRow(v, experiment)).join("") || '<div class="meta-line">No variation data yet.</div>'}
        </div>
        ${guardrailBreach ? `<div class="guardrail-row">Guardrail · ${esc(guardrailBreach.metric)} — ${esc(guardrailBreach.reason)}</div>` : ""}
        <ul class="reasons">
          ${(experiment.reasons || []).slice(0, 3).map((r) => `<li>${esc(r)}</li>`).join("")}
        </ul>
        <div class="card-foot">
          <span class="meta-line">${num(experiment.total_exposures)} exposures${eta}</span>
          <div class="card-actions">
            <button class="btn btn-ghost" data-act="detail" data-id="${experiment.experiment_id}">Details</button>
            ${experiment.status === "running"
              ? `<button class="btn btn-warn" data-act="pause" data-id="${experiment.experiment_id}">Pause</button>`
              : ""}
            ${shippable
              ? `<button class="btn ${canShip ? "btn-good" : "btn-ghost"}" data-act="ship" data-id="${experiment.experiment_id}"
                   ${canShip ? "" : 'title="Not called ready yet — you can still force it from the detail view"'}>
                   Ship ${esc(winner)}</button>`
              : ""}
          </div>
        </div>
      </article>`;
  }

  function renderCards() {
    const container = $("#cards");
    if (!state.experiments.length) {
      container.innerHTML = '<div class="empty">No experiments found. Check the environment key, or run <code>whistle sync</code>.</div>';
      return;
    }
    const order = { srm: 0, guardrail_breach: 1, ready_to_ship: 2, at_risk: 3, inconclusive: 4, collecting: 5, healthy: 6, paused: 7, shipped: 8, stopped: 9 };
    const sorted = [...state.experiments].sort(
      (a, b) => (order[a.verdict] ?? 9) - (order[b.verdict] ?? 9) || b.total_exposures - a.total_exposures
    );
    container.innerHTML = sorted.map(card).join("");
  }

  function renderApprovals() {
    const container = $("#approvals");
    if (!state.approvals.length) {
      container.innerHTML = '<div class="empty">Nothing waiting for you. Whistle only asks when policy says a ship is justified.</div>';
      return;
    }
    container.innerHTML = state.approvals.map((approval) => {
      const snap = approval.payload.snapshot || {};
      return `
        <div class="approval">
          <div>
            <h3>${esc(snap.name || `Experiment ${approval.experiment_id}`)} → ship <span style="color:var(--good)">${esc(snap.winner || "winner")}</span></h3>
            <p>${esc((snap.reasons || [])[0] || "policy approved an automatic rollout")}</p>
            <p class="meta-line">requested ${relativeTime(approval.requested_at)} · ${num(snap.total_exposures)} exposures</p>
          </div>
          <div style="display:flex;gap:8px">
            <button class="btn btn-good" data-approve="${approval.id}">Approve &amp; ship</button>
            <button class="btn btn-ghost" data-reject="${approval.id}">Reject</button>
          </div>
        </div>`;
    }).join("");
  }

  function renderAudit(rows) {
    const container = $("#audit");
    if (!rows.length) {
      container.innerHTML = '<li class="empty">No decisions yet.</li>';
      return;
    }
    container.innerHTML = rows.map((row) => `
      <li>
        <div class="when">${new Date(row.created_at).toLocaleString()}</div>
        <div class="what"><strong>${esc(row.action)}</strong> on experiment ${row.experiment_id} by ${esc(row.actor)}${row.reason ? ` — ${esc(row.reason)}` : ""}</div>
      </li>`).join("");
  }

  // -------------------------------------------------------------------- chart
  function chart(history) {
    if (!history || history.length < 3) {
      return '<div class="empty" style="padding:16px">Trend lines build up as Whistle polls — come back after a few syncs.</div>';
    }

    // Conversion rate per variation over time: the thing the experiment is
    // actually trying to move. Cumulative exposure totals would flatten any
    // real difference against their own scale.
    const names = [...new Set(history.flatMap((h) => (h.variants || []).map((v) => v.variant)))];
    const series = names.map((name) => ({
      name,
      values: history.map((h) => {
        const row = (h.variants || []).find((v) => v.variant === name);
        return row ? row.rate : null;
      }),
    }));

    const all = series.flatMap((s) => s.values).filter((v) => v !== null && Number.isFinite(v));
    if (!all.length) return '<div class="empty" style="padding:16px">No rate data yet.</div>';

    const width = 820, height = 170, padL = 56, padR = 16, padT = 12, padB = 22;
    const lo0 = Math.min(...all);
    const hi0 = Math.max(...all);
    const headroom = Math.max((hi0 - lo0) * 0.12, hi0 * 0.015, 0.0002);
    const lo = Math.max(lo0 - headroom, 0);
    const hi = hi0 + headroom;
    const span = hi - lo || 1;
    const step = (width - padL - padR) / Math.max(history.length - 1, 1);
    const xOf = (i) => padL + i * step;
    const yOf = (v) => height - padB - ((v - lo) / span) * (height - padT - padB);

    // Horizontal gridlines with rate labels, so the trend reads as numbers.
    const ticks = [0, 0.5, 1].map((t) => lo + span * t);
    const grid = ticks.map((v) => {
      const y = yOf(v).toFixed(1);
      return `<line x1="${padL}" y1="${y}" x2="${width - padR}" y2="${y}" stroke="#182438" stroke-width="1" />
        <text x="${padL - 10}" y="${y}" fill="#62788f" font-size="10.5" text-anchor="end" dominant-baseline="middle">${pct(v, 2)}</text>`;
    }).join("");

    const palette = ["#8ba0bd", "#f5a524", "#34d399", "#60a5fa", "#a78bfa"];
    const paths = series.map((s, idx) => {
      const colour = palette[idx % palette.length];
      const pts = s.values
        .map((v, i) => (v === null ? null : { x: xOf(i), y: yOf(v) }))
        .filter(Boolean);
      if (pts.length < 2) return "";
      const path = pts.map((p, i) => `${i === 0 ? "M" : "L"}${p.x.toFixed(1)},${p.y.toFixed(1)}`).join(" ");
      const last = pts[pts.length - 1];
      return `<path d="${path}" fill="none" stroke="${colour}" stroke-width="2"
                    stroke-linejoin="round" stroke-linecap="round" vector-effect="non-scaling-stroke" />
              <circle cx="${last.x.toFixed(1)}" cy="${last.y.toFixed(1)}" r="3.5" fill="${colour}" />`;
    }).join("");

    const legend = series.map((s, idx) => {
      const last = [...s.values].reverse().find((v) => v !== null);
      return `<span class="legend-item">
        <i style="background:${palette[idx % palette.length]}"></i>${esc(s.name)}
        <b>${last != null ? pct(last, 2) : "—"}</b>
      </span>`;
    }).join("");

    return `
      <svg class="chart" viewBox="0 0 ${width} ${height}" preserveAspectRatio="xMidYMid meet" role="img" aria-label="Conversion rate over time">
        ${grid}
        ${paths}
      </svg>
      <div class="legend">${legend}</div>
      <p class="meta-line">Conversion rate per variation across ${history.length} polls.</p>`;
  }

  // -------------------------------------------------------------------- modal
  async function openDetail(id) {
    $("#modal").hidden = false;
    $("#modal-body").innerHTML = '<div class="empty">Loading…</div>';
    try {
      const experiment = await api(`/api/experiments/${id}`);
      $("#modal-kicker").textContent = `Experiment ${experiment.experiment_id} · ${experiment.status}`;
      $("#modal-title").textContent = experiment.name;

      const variantRows = (experiment.variants || []).map((v) => `
        <tr>
          <td>${esc(v.variant)}${v.is_control ? ' <span class="variant-tag">control</span>' : ""}</td>
          <td>${num(v.exposures)}</td>
          <td>${num(v.conversions)}</td>
          <td>${pct(v.rate, 2)}</td>
          <td>${v.ci_low != null ? `${pct(v.ci_low, 2)} – ${pct(v.ci_high, 2)}` : "—"}</td>
          <td>${pct(v.chance_to_win, 1)}</td>
        </tr>`).join("");

      const guardrails = (experiment.guardrails || []).length
        ? `<h4 class="section-title">Guardrails</h4>
           <table class="data">
             <thead><tr><th>Metric</th><th>Control</th><th>Treatment</th><th>Change</th><th>Limit</th><th>State</th></tr></thead>
             <tbody>${experiment.guardrails.map((g) => `
               <tr>
                 <td>${esc(g.metric)}</td>
                 <td>${g.control_rate != null ? pct(g.control_rate, 2) : "—"}</td>
                 <td>${g.treatment_rate != null ? pct(g.treatment_rate, 2) : "—"}</td>
                 <td>${g.relative_change != null ? `${(g.relative_change * 100).toFixed(1)}%` : "—"}</td>
                 <td>${pct(g.limit, 0)}</td>
                 <td style="color:${g.breached ? "var(--bad)" : "var(--good)"}">${g.breached ? "breached" : "ok"}</td>
               </tr>`).join("")}</tbody>
           </table>`
        : "";

      const srm = experiment.srm
        ? `<h4 class="section-title">Traffic split</h4>
           <p class="meta-line">χ² = ${experiment.srm.chi_square} · p = ${experiment.srm.p_value < 0.001 ? Number(experiment.srm.p_value).toExponential(2) : Number(experiment.srm.p_value).toFixed(3)} · expected ${Object.entries(experiment.srm.expected).map(([k, v]) => `${esc(k)} ${Math.round(v)}`).join(", ")} · observed ${Object.entries(experiment.srm.observed).map(([k, v]) => `${esc(k)} ${v}`).join(", ")}${experiment.srm.quarantined ? ` · ${experiment.srm.quarantined} quarantined` : ""}</p>`
        : "";

      const decisions = (experiment.decisions || []).length
        ? `<h4 class="section-title">Decisions</h4>
           <ul class="timeline">${experiment.decisions.map((d) => `
             <li><div class="when">${new Date(d.created_at).toLocaleString()}</div>
             <div class="what"><strong>${esc(d.action)}</strong> by ${esc(d.actor)}${d.reason ? ` — ${esc(d.reason)}` : ""}</div></li>`).join("")}</ul>`
        : "";

      const winner = experiment.winner;
      // A blocking verdict removes the rollout from the UI entirely: no force path
      // from the dashboard, only the CLI's explicit --force. A warning is not a gate,
      // so the button is not merely styled differently — it is disabled.
      const blocked = ["srm", "guardrail_breach", "shipped", "stopped"].includes(experiment.verdict);
      const blockReason = {
        srm: "Blocked: the observed split does not match the configured split, so the results are invalid.",
        guardrail_breach: "Blocked: a guardrail metric is over budget.",
        shipped: "Blocked: this experiment has already been shipped.",
        stopped: "Blocked: this experiment is stopped.",
      }[experiment.verdict] || "Blocked by the referee.";
      const shipButton = winner && winner !== experiment.control
        ? blocked
          ? `<button class="btn btn-ghost" disabled title="${esc(blockReason)}">Ship ${esc(winner)} to 100%</button>`
          : `<button class="btn ${experiment.verdict === "ready_to_ship" ? "btn-good" : "btn-ghost"}"
               data-modal-act="ship" data-id="${experiment.experiment_id}" data-force="${experiment.verdict === "ready_to_ship" ? "0" : "1"}">
               Ship ${esc(winner)} to 100%</button>`
        : "";

      $("#modal-body").innerHTML = `
        <ul class="reasons">${(experiment.reasons || []).map((r) => `<li>${esc(r)}</li>`).join("")}</ul>
        <h4 class="section-title">Exposures and confidence</h4>
        ${chart(experiment.history)}
        <h4 class="section-title">Variations</h4>
        <table class="data">
          <thead><tr><th>Variation</th><th>Exposures</th><th>Conversions</th><th>Rate</th><th>95% CI</th><th>Chance best</th></tr></thead>
          <tbody>${variantRows}</tbody>
        </table>
        ${srm}
        ${guardrails}
        <h4 class="section-title">Actions</h4>
        <div style="display:flex;gap:8px;flex-wrap:wrap">
          ${shipButton}
          <button class="btn btn-warn" data-modal-act="pause" data-id="${experiment.experiment_id}">Pause experiment</button>
          <button class="btn btn-bad" data-modal-act="rollback" data-id="${experiment.experiment_id}">Roll back flag to control</button>
          <button class="btn btn-ghost" data-modal-act="refresh" data-id="${experiment.experiment_id}">Refresh results</button>
        </div>
        ${decisions}`;
    } catch (error) {
      $("#modal-body").innerHTML = `<div class="empty">Could not load experiment: ${esc(error.message)}</div>`;
    }
  }

  function closeModal() { $("#modal").hidden = true; }

  // ------------------------------------------------------------------ actions
  async function act(id, action, options = {}) {
    if (action === "ship" && !options.force) {
      const ok = window.confirm("Ship the winner?\n\nWhistle will end the experiment and set the winning variation to 100% on the live flag.");
      if (!ok) return;
    }
    if (action === "ship" && options.force) {
      const ok = window.confirm("The referee has not called this ready.\n\nShip anyway? This bypasses the statistical gate and is recorded in the audit log.");
      if (!ok) return;
    }
    try {
      const result = await api(`/api/experiments/${id}/actions/${action}`, {
        method: "POST",
        body: JSON.stringify({ actor: "dashboard", force: !!options.force }),
      });
      toast(`${action} → ${result.status}`, "ok");
      await load();
      if (!$("#modal").hidden) await openDetail(id);
    } catch (error) {
      toast(`${action} failed: ${error.message}`, "error");
    }
  }

  // --------------------------------------------------------------------- load
  async function load() {
    try {
      const [experiments, summary, approvals, config] = await Promise.all([
        api("/api/experiments"),
        api("/api/summary"),
        api("/api/approvals"),
        api("/api/config"),
      ]);
      state.experiments = experiments;
      state.summary = summary;
      state.approvals = approvals;
      state.config = config;

      $("#env-chip").textContent = config.environment_key || "no environment";
      $("#env-chip").title = config.api_url;
      $("#demo-chip").hidden = !config.demo_mode;
      $("#sync-state").textContent = summary.last_sync
        ? `synced ${relativeTime(new Date(summary.last_sync * 1000).toISOString())}`
        : "not synced yet";

      renderKpis();
      renderCards();
      renderApprovals();
    } catch (error) {
      $("#cards").innerHTML = `<div class="empty">Cannot reach the Whistle API: ${esc(error.message)}</div>`;
    }
  }

  async function loadAudit() {
    try {
      renderAudit(await api("/api/audit"));
    } catch (error) {
      renderAudit([]);
    }
  }

  // ------------------------------------------------------------------- events
  document.addEventListener("click", (event) => {
    const target = event.target.closest("button, [data-close]");
    if (!target) return;

    if (target.dataset.close) { closeModal(); return; }

    if (target.dataset.tab) {
      document.querySelectorAll(".tab").forEach((tab) => tab.classList.toggle("is-active", tab === target));
      document.querySelectorAll(".panel").forEach((panel) => panel.classList.remove("is-active"));
      $(`#panel-${target.dataset.tab}`).classList.add("is-active");
      if (target.dataset.tab === "audit") loadAudit();
      return;
    }

    if (target.dataset.act) {
      const id = Number(target.dataset.id);
      if (target.dataset.act === "detail") { openDetail(id); return; }
      act(id, target.dataset.act);
      return;
    }

    if (target.dataset.modalAct) {
      const id = Number(target.dataset.modalAct === "refresh" ? target.dataset.id : target.dataset.id);
      const action = target.dataset.modalAct;
      if (action === "refresh") {
        api(`/api/experiments/${id}/refresh`, { method: "POST" })
          .then(() => { toast("Results refreshed", "ok"); return load(); })
          .then(() => openDetail(id))
          .catch((error) => toast(`Refresh failed: ${error.message}`, "error"));
        return;
      }
      act(id, action, { force: target.dataset.force === "1" });
      return;
    }

    if (target.dataset.approve) {
      api(`/api/approvals/${target.dataset.approve}/approve`, { method: "POST", body: "{}" })
        .then(() => { toast("Approved and shipped", "ok"); return load(); })
        .catch((error) => toast(`Approval failed: ${error.message}`, "error"));
      return;
    }

    if (target.dataset.reject) {
      api(`/api/approvals/${target.dataset.reject}/reject`, { method: "POST", body: "{}" })
        .then(() => { toast("Rejected", "ok"); return load(); })
        .catch((error) => toast(`Reject failed: ${error.message}`, "error"));
      return;
    }

    if (target.id === "btn-sync") {
      target.disabled = true;
      api("/api/sync", { method: "POST", body: "{}" })
        .then((result) => { toast(`Synced ${result.synced} experiments`, "ok"); return load(); })
        .catch((error) => toast(`Sync failed: ${error.message}`, "error"))
        .finally(() => { target.disabled = false; });
    }
  });

  document.addEventListener("keydown", (event) => {
    if (event.key === "Escape") closeModal();
  });

  load();
  setInterval(load, 20000);
})();
