/* Trading Desk front end: strategy picker and bot controls, live AI-scored signals, performance views. */
(function () {
  const $ = id => document.getElementById(id);
  const VERDICTS = { taken: "Taken", skipped: "Skipped", blocked: "Blocked" };
  const STRATEGY_COLORS = ["#93abff", "#5fc9d8", "#c99bf2", "#f0a6c8", "#e7ebf3", "#9fd17a"];
  const state = {
    config: null,
    status: { running: false },
    feedSignature: "",
    openWhy: new Set(),
    pollTimer: null,
    view: "trade",
    perf: { period: "3M", strategy: null, data: null, hidden: new Set() },
  };

  // ---------- formatting ----------
  const money = (v, signed) => {
    if (v === null || v === undefined) return "–";
    const text = Math.abs(v).toLocaleString(undefined, { style: "currency", currency: "USD", maximumFractionDigits: Math.abs(v) >= 1000 ? 0 : 2 });
    if (!signed) return v < 0 ? "−" + text : text;
    return (v > 0 ? "+" : v < 0 ? "−" : "") + text;
  };
  const pct = (v, signed = true) => (v === null || v === undefined) ? "–" : `${signed && v > 0 ? "+" : v < 0 ? "−" : ""}${Math.abs(v).toFixed(1)}%`;
  const price = v => Number(v).toPrecision(6).replace(/\.?0+$/, "");
  const tone = v => v > 0 ? "gain" : v < 0 ? "loss" : "";
  const clock = iso => new Date(iso).toLocaleTimeString([], { hour: "2-digit", minute: "2-digit", second: "2-digit", hour12: false });
  const shortDate = (iso, long) => new Date(iso + "T12:00:00").toLocaleDateString(undefined,
    long ? { weekday: "short", month: "short", day: "numeric", year: "numeric" } : { month: "short", day: "numeric" });
  const escapeHtml = s => String(s).replace(/[&<>"']/g, c => ({ "&": "&amp;", "<": "&lt;", ">": "&gt;", '"': "&quot;", "'": "&#39;" }[c]));

  async function api(path, options = {}) {
    const response = await fetch(path, {
      headers: { "Content-Type": "application/json" }, ...options,
      body: options.body ? JSON.stringify(options.body) : undefined,
    });
    const data = await response.json().catch(() => ({}));
    if (!response.ok) throw new Error(data.error || `Request failed (${response.status})`);
    return data;
  }

  // ---------- tabs ----------
  function showView(view) {
    state.view = view;
    document.querySelectorAll(".tabs button").forEach(b => b.setAttribute("aria-selected", b.dataset.view === view));
    $("view-trade").hidden = view !== "trade";
    $("view-performance").hidden = view !== "performance";
    if (view === "performance") loadDashboard();
    history.replaceState(null, "", "#" + view);
  }
  document.querySelectorAll(".tabs button").forEach(b => b.addEventListener("click", () => showView(b.dataset.view)));
  window.addEventListener("hashchange", () => {
    const view = location.hash === "#performance" ? "performance" : "trade";
    if (view !== state.view) showView(view);
  });

  // ---------- setup form ----------
  function renderSetup(config) {
    const d = config.defaults;
    $("strategy-list").innerHTML = config.strategies.map(s => `
      <label class="strategy">
        <input type="radio" name="strategy" value="${s.key}" ${s.key === d.strategy ? "checked" : ""}>
        <span class="name">${escapeHtml(s.name)}<span class="style">${escapeHtml(s.style)}</span></span>
        <span class="desc">${escapeHtml(s.description)}</span>
      </label>`).join("");
    $("timeframe").innerHTML = config.timeframes.map(t => `<option ${t === d.timeframe ? "selected" : ""}>${t}</option>`).join("");
    $("symbol").value = d.symbols[0];
    $("volume").value = d.volume;
    $("trailing").value = d.trailing_stop_pips;
    $("max-positions").value = d.max_open_positions;
    $("loss-limit").value = d.daily_loss_limit_pct;
    $("ai-enabled").checked = d.ai_enabled;
    $("min-score").value = d.ai_min_score;
    restoreSetup();
    updateThreshold();
    updateBrokerHint();

    const info = config.ai_model || {};
    const report = info.report;
    $("model-note").innerHTML = info.source === "default" || !report
      ? "The scorer is using its starting weights. Train it on your own history with <code>python -m ai.train</code>."
      : `Trained on ${escapeHtml(info.source)}: ${report.trades.toLocaleString()} past trades, hold-out AUC ${report.test_auc.toFixed(2)}.`;
  }

  const SAVED_KEY = "trading-desk-setup";
  function saveSetup() {
    try {
      localStorage.setItem(SAVED_KEY, JSON.stringify({
        strategy: new FormData($("setup")).get("strategy"),
        broker: document.querySelector("input[name=broker]:checked").value,
        symbol: $("symbol").value, timeframe: $("timeframe").value, volume: $("volume").value,
        trailing: $("trailing").value, maxPositions: $("max-positions").value, lossLimit: $("loss-limit").value,
        aiEnabled: $("ai-enabled").checked, minScore: $("min-score").value,
        mt5Login: $("mt5-login").value, mt5Server: $("mt5-server").value,   // never the password
      }));
    } catch (_) { /* storage unavailable: nothing to remember */ }
  }
  function restoreSetup() {
    let saved;
    try { saved = JSON.parse(localStorage.getItem(SAVED_KEY) || "null"); } catch (_) { saved = null; }
    if (!saved) return;
    const radio = (name, value) => { const r = document.querySelector(`input[name=${name}][value="${value}"]`); if (r) r.checked = true; };
    radio("strategy", saved.strategy);
    radio("broker", saved.broker);
    const set = (id, value) => { if (value !== undefined && value !== null && value !== "") $(id).value = value; };
    set("symbol", saved.symbol); set("timeframe", saved.timeframe); set("volume", saved.volume);
    set("trailing", saved.trailing); set("max-positions", saved.maxPositions); set("loss-limit", saved.lossLimit);
    set("min-score", saved.minScore);
    set("mt5-login", saved.mt5Login); set("mt5-server", saved.mt5Server);
    if (typeof saved.aiEnabled === "boolean") $("ai-enabled").checked = saved.aiEnabled;
  }

  function updateThreshold() {
    const value = $("min-score").value;
    const enabled = $("ai-enabled").checked;
    $("min-score-value").textContent = value;
    $("min-score").disabled = !enabled;
    $("threshold-row").setAttribute("aria-disabled", !enabled);
    $("threshold-hint").textContent = enabled
      ? `Signals scoring below ${value} are skipped.`
      : "The AI filter is off. Every signal is traded.";
  }

  function updateBrokerHint() {
    const broker = document.querySelector("input[name=broker]:checked").value;
    const mt5 = state.config ? state.config.mt5 : {};
    let hint;
    if (broker === "paper") hint = "Simulated prices, no account needed. A candle closes every few seconds so you can watch the bot work.";
    else if (!mt5.package_installed) hint = "The MetaTrader5 package isn't installed here. It only runs on Windows with the MT5 terminal.";
    else if (mt5.credentials_set) hint = "Leave the account fields empty to use MT5_LOGIN and MT5_PASSWORD. Real orders will be placed, so start on a demo account.";
    else hint = "The MT5 terminal must be installed and open. Your password is only used for this session and is never saved. Start on a demo account.";
    $("broker-hint").textContent = hint;
    $("mt5-fields").hidden = broker !== "mt5" || !mt5.package_installed;
    if (!$("mt5-server").value && mt5.server) $("mt5-server").value = mt5.server;
  }

  document.querySelectorAll("input[name=broker]").forEach(r => r.addEventListener("change", updateBrokerHint));

  let aiUpdate;
  function onAiChange() {
    updateThreshold();
    if (!state.status.running) return;
    clearTimeout(aiUpdate);
    aiUpdate = setTimeout(async () => {
      try {
        renderStatus(await api("/api/bot/ai", { method: "POST",
          body: { min_score: Number($("min-score").value), ai_enabled: $("ai-enabled").checked } }));
      } catch (error) { $("start-error").textContent = error.message; }
    }, 250);
  }
  $("min-score").addEventListener("input", onAiChange);
  $("ai-enabled").addEventListener("change", onAiChange);

  $("setup").addEventListener("submit", async event => {
    event.preventDefault();
    const button = $("start-btn");
    $("start-error").textContent = "";
    button.disabled = true;
    try {
      if (state.status.running) {
        renderStatus(await api("/api/bot/stop", { method: "POST" }));
      } else {
        saveSetup();
        const form = new FormData($("setup"));
        renderStatus(await api("/api/bot/start", { method: "POST", body: {
          strategy: form.get("strategy"),
          broker: form.get("broker"),
          symbol: $("symbol").value.trim(),
          timeframe: $("timeframe").value,
          volume: Number($("volume").value),
          trailing_stop_pips: Number($("trailing").value),
          max_open_positions: Number($("max-positions").value),
          daily_loss_limit_pct: Number($("loss-limit").value),
          mt5_login: $("mt5-login").value.trim(),
          mt5_password: $("mt5-password").value,
          mt5_server: $("mt5-server").value.trim(),
          ai_enabled: $("ai-enabled").checked,
          min_score: Number($("min-score").value),
        } }));
      }
    } catch (error) {
      $("start-error").textContent = error.message;
    } finally {
      button.disabled = false;
      schedulePoll();
    }
  });

  // ---------- live status ----------
  function renderStatus(status) {
    state.status = status;
    const running = !!status.running;
    const pill = $("status");
    pill.dataset.state = status.error && running ? "error" : running ? "running" : "idle";
    $("status-text").textContent = running
      ? `${status.strategy.name} on ${status.symbol} ${status.timeframe}, ${status.broker === "paper" ? "paper" : "MT5"}`
      : "Not running";
    const button = $("start-btn");
    button.textContent = running ? "Stop trading" : "Start trading";
    button.classList.toggle("stop", running);
    document.querySelectorAll(".setup fieldset:not(.ai-settings) input, .setup fieldset:not(.ai-settings) select")
      .forEach(input => { input.disabled = running; });

    const account = status.account;
    $("acc-balance").textContent = account ? money(account.balance) : "–";
    $("acc-equity").textContent = account ? money(account.equity) : "–";
    $("acc-profit").textContent = account ? money(account.profit, true) : "–";
    $("acc-profit").className = account ? tone(account.profit) : "";
    const stats = status.stats || { signals: 0, approved: 0, rejected: 0 };
    $("acc-signals").textContent = stats.signals;
    $("acc-taken").textContent = stats.approved;
    $("acc-skipped").textContent = stats.rejected;
    if (status.error && running) $("start-error").textContent = status.error;

    renderFeed(status.signals || []);
    renderMarket(status);
    renderPositions(status.positions || []);
    renderClosed(status.closed_trades || []);
    renderLog(status.events || []);
  }

  function signalId(record) { return record.time + "|" + record.signal.entry; }

  function renderFeed(signals) {
    const signature = signals.map(s => signalId(s) + s.decision).join(",");
    $("feed-empty").hidden = signals.length > 0;
    if (signature === state.feedSignature) return;
    state.feedSignature = signature;
    $("feed").innerHTML = signals.map(record => {
      const s = record.signal, ai = record.ai;
      const side = s.direction === "BUY" ? "buy" : "sell";
      const kind = s.order_type.endsWith("_STOP") ? `${side === "buy" ? "Buy" : "Sell"} stop at ${price(s.entry)}`
        : `Market ${side} at ${price(s.entry)}`;
      const rr = s.take_profit !== s.entry ? (Math.abs(s.take_profit - s.entry) / Math.abs(s.entry - s.stop_loss)).toFixed(1) : "–";
      const id = signalId(record);
      const scoreBlock = ai ? `
        <div class="score">
          <div class="score-num">${Math.round(ai.score)}</div>
          <div class="score-track" title="Score ${ai.score.toFixed(1)}, minimum ${ai.threshold}">
            <div class="score-fill" style="width:${ai.score}%"></div>
            <div class="score-notch" style="left:${ai.threshold}%"></div>
          </div>
          <div class="score-label"><span class="verdict">${VERDICTS[record.decision]}</span><span>min ${ai.threshold}</span></div>
        </div>` : `<div class="score"><div class="score-num">No AI</div><div class="score-label"><span class="verdict">${VERDICTS[record.decision]}</span></div></div>`;
      const maxImpact = ai ? Math.max(0.01, ...ai.contributions.map(c => Math.abs(c.impact))) : 1;
      const why = ai ? `
        <details class="why" data-id="${escapeHtml(id)}" ${state.openWhy.has(id) ? "open" : ""}>
          <summary>Why ${Math.round(ai.score)}</summary>
          <div class="factors">
            ${ai.contributions.map(c => {
              const w = Math.abs(c.impact) / maxImpact * 50;
              return `<span>${escapeHtml(c.label)}</span>
                <div class="factor-bar"><span class="${c.impact >= 0 ? "up" : "down"}" style="width:${w}%"></span></div>
                <span class="impact">${c.impact > 0 ? "+" : ""}${c.impact.toFixed(2)}</span>`;
            }).join("")}
          </div>
          ${record.order ? `<p class="order-note">${escapeHtml(record.order.message)}${record.order.ticket ? `, ticket #${record.order.ticket}` : ""}.</p>` : ""}
        </details>` : "";
      return `<li class="signal ${record.decision} ${ai ? "" : "no-ai"}">
        <div class="signal-row">
          <span class="side ${side}">${side === "buy" ? "Buy" : "Sell"}</span>
          <div class="signal-text">
            <strong>${kind}</strong>
            <span>${escapeHtml(s.reason)}. Stop ${price(s.stop_loss)}, target ${price(s.take_profit)}, ${rr}R. <time datetime="${record.time}">${clock(record.time)}</time></span>
            ${record.note ? `<span class="note">Not placed: ${escapeHtml(record.note)}.</span>` : ""}
          </div>
          ${scoreBlock}
        </div>${why}</li>`;
    }).join("");
    $("feed").querySelectorAll("details").forEach(d => d.addEventListener("toggle", () => {
      d.open ? state.openWhy.add(d.dataset.id) : state.openWhy.delete(d.dataset.id);
    }));
  }

  function renderPositions(positions) {
    $("positions-empty").hidden = positions.length > 0;
    $("positions").querySelector("tbody").innerHTML = positions.map(p => `<tr>
      <td>#${p.ticket}</td>
      <td class="${p.direction === "BUY" ? "gain" : "loss"}">${p.direction === "BUY" ? "Buy" : "Sell"}</td>
      <td class="num">${p.volume}</td><td class="num">${price(p.open)}</td>
      <td class="num">${price(p.sl)}</td><td class="num">${price(p.tp)}</td>
      <td class="num ${tone(p.profit)}">${money(p.profit, true)}</td></tr>`).join("");
  }

  function renderMarket(status) {
    const candles = status.candles || [];
    $("price-legend").hidden = !candles.length;
    if (!candles.length) return;
    const lastClose = candles[candles.length - 1].close;
    const digits = Math.min(6, Math.max(0, Math.round(-Math.log10(status.pip_size || 0.01)) + 1));
    const first = candles[0].close;
    const change = (lastClose / first - 1) * 100;
    $("market-sub").innerHTML = `${escapeHtml(status.symbol)} ${status.timeframe}, last ${lastClose.toFixed(digits)}
      <span class="${tone(change)}">${pct(change, true).replace("%", "")}%</span> over ${candles.length} candles`;
    const lines = [];
    (status.positions || []).forEach(p => {
      lines.push({ price: p.open, color: "var(--select)", label: p.direction === "BUY" ? "Buy" : "Sell" });
      lines.push({ price: p.sl, color: "var(--loss)", label: "SL" });
      lines.push({ price: p.tp, color: "var(--gain)", label: "TP" });
    });
    (status.pending || []).forEach(o => lines.push({ price: o.entry, color: "var(--select)", label: "Order", dashed: true }));
    Charts.candles($("price-chart"), { candles, lines, digits });
  }

  function renderClosed(trades) {
    $("closed-empty").hidden = trades.length > 0;
    const total = trades.reduce((sum, t) => sum + t.profit, 0);
    $("realized").innerHTML = trades.length ? `Realized <span class="${tone(total)}">${money(total, true)}</span>` : "";
    $("closed").querySelector("tbody").innerHTML = trades.map(t => `<tr>
      <td>#${t.ticket}</td>
      <td class="${t.direction === "BUY" ? "gain" : "loss"}">${t.direction === "BUY" ? "Buy" : "Sell"}</td>
      <td class="num">${price(t.open)}</td><td class="num">${price(t.close)}</td><td>${escapeHtml(t.reason)}</td>
      <td class="num ${tone(t.profit)}">${money(t.profit, true)}</td></tr>`).join("");
  }

  function renderLog(events) {
    $("log-empty").hidden = events.length > 0;
    $("log").innerHTML = events.map(e => `<li><time>${clock(e.time)}</time>
      <span class="${e.kind === "signal" ? "signal-msg" : e.kind}">${escapeHtml(e.message)}</span></li>`).join("");
  }

  async function poll() {
    try { renderStatus(await api("/api/bot/status")); } catch (_) { /* server restarting; try again next tick */ }
    schedulePoll();
  }
  function schedulePoll() {
    clearTimeout(state.pollTimer);
    state.pollTimer = setTimeout(poll, state.status.running ? 1000 : 4000);
  }

  // ---------- performance ----------
  function renderPeriodPicker(periods) {
    $("period").innerHTML = periods.map(p => `<label><input type="radio" name="period" value="${p}" ${p === state.perf.period ? "checked" : ""}><span>${p}</span></label>`).join("");
    $("period").querySelectorAll("input").forEach(i => i.addEventListener("change", () => { state.perf.period = i.value; loadDashboard(); }));
    $("perf-strategy").innerHTML = state.config.strategies.map(s => `<option value="${s.key}">${escapeHtml(s.name)}</option>`).join("");
    $("perf-strategy").value = state.perf.strategy;
    $("perf-strategy").addEventListener("change", () => { state.perf.strategy = $("perf-strategy").value; loadDashboard(); });
  }

  async function loadDashboard() {
    try {
      const data = await api(`/api/dashboard?period=${state.perf.period}&strategy=${state.perf.strategy}`);
      state.perf.data = data;
      renderDashboard(data);
    } catch (error) {
      $("kpis").innerHTML = `<div class="kpi"><div class="label">Couldn't load performance</div><div class="detail">${escapeHtml(error.message)}</div></div>`;
    }
  }

  function strategyColor(key) {
    const index = state.config.strategies.findIndex(s => s.key === key);
    return STRATEGY_COLORS[index % STRATEGY_COLORS.length];
  }

  function renderDashboard(data) {
    const sel = data.selected, k = sel.kpis;
    $("perf-strategy").value = sel.key;
    $("kpis").innerHTML = `
      <div class="kpi hero"><div class="label">Net P&amp;L</div><div class="value ${tone(k.net_pnl)}">${money(k.net_pnl, true)}</div>
        <div class="detail">${pct(k.return_pct)} return, best day ${money(k.best_day, true)}</div></div>
      <div class="kpi"><div class="label">Win rate</div><div class="value">${k.win_rate.toFixed(1)}%</div>
        <div class="detail">${k.wins.toLocaleString()} of ${k.trades.toLocaleString()} trades</div></div>
      <div class="kpi"><div class="label">Profit factor</div><div class="value">${k.profit_factor ?? "–"}</div>
        <div class="detail">Gross profit / gross loss</div></div>
      <div class="kpi"><div class="label">Max drawdown</div><div class="value loss">${pct(k.max_drawdown_pct)}</div>
        <div class="detail">Worst day ${money(k.worst_day, true)}</div></div>
      <div class="kpi"><div class="label">Trades per day</div><div class="value">${k.trades_per_day}</div>
        <div class="detail">${k.trades.toLocaleString()} trades in total</div></div>
      <div class="kpi"><div class="label">Sharpe ratio</div><div class="value">${k.sharpe.toFixed(2)}</div>
        <div class="detail">Annualized, daily returns</div></div>`;

    $("equity-sub").textContent = `${shortDate(data.start, true)} to ${shortDate(data.end, true)}, ending at ${money(sel.balance)}`;
    Charts.line($("equity-chart"), {
      labels: sel.equity.map(p => p.date),
      series: [{ name: "Equity", color: k.net_pnl >= 0 ? "#43c59e" : "#ef7a6f", values: sel.equity.map(p => p.equity), fill: true, width: 2.25 }],
      format: v => money(v), formatLabel: shortDate,
    });

    Charts.bars($("trades-chart"), {
      labels: sel.daily.map(d => d.date), up: sel.daily.map(d => d.wins), down: sel.daily.map(d => d.losses),
      upColor: "#43c59e", downColor: "#ef7a6f", upName: "Wins", downName: "Losses", formatLabel: shortDate,
      extra: i => `<div class="t-row"><span>P&amp;L</span><span>${money(sel.daily[i].pnl, true)}</span></div>`,
    });

    const maxMonth = Math.max(1, ...sel.monthly.map(m => Math.abs(m.pnl)));
    $("monthly").innerHTML = sel.monthly.map(m => {
      const alpha = 0.12 + 0.5 * Math.abs(m.pnl) / maxMonth;
      const color = m.pnl >= 0 ? `rgba(67,197,158,${alpha})` : `rgba(239,122,111,${alpha})`;
      const label = new Date(m.month + "-15").toLocaleDateString(undefined, { month: "short", year: "numeric" });
      return `<div class="month" style="background:${color}">${label}<strong>${money(m.pnl, true)}</strong></div>`;
    }).join("");

    renderComparison(data);
  }

  function renderComparison(data) {
    const rows = data.comparison;
    const labels = rows[0].series.map(p => p.date);
    Charts.line($("compare-chart"), {
      labels, baseline: 0,
      series: rows.map(r => ({
        name: r.name, color: strategyColor(r.key), values: r.series.map(p => p.return_pct),
        width: r.key === data.selected.key ? 3 : 1.75, hidden: state.perf.hidden.has(r.key),
      })),
      format: v => pct(v), formatLabel: shortDate,
    });
    let legend = $("compare-chart").nextElementSibling;
    if (!legend || !legend.classList.contains("legend")) {
      legend = document.createElement("div");
      legend.className = "legend";
      $("compare-chart").after(legend);
    }
    legend.innerHTML = rows.map(r => `<button type="button" data-key="${r.key}" aria-pressed="${!state.perf.hidden.has(r.key)}">
      <i style="background:${strategyColor(r.key)}"></i>${escapeHtml(r.name)}</button>`).join("");
    legend.querySelectorAll("button").forEach(b => b.addEventListener("click", () => {
      state.perf.hidden.has(b.dataset.key) ? state.perf.hidden.delete(b.dataset.key) : state.perf.hidden.add(b.dataset.key);
      renderComparison(data);
    }));

    $("compare-table").querySelector("tbody").innerHTML = rows.map(r => `
      <tr class="${r.key === data.selected.key ? "selected" : ""}" data-key="${r.key}" tabindex="0">
        <td><i style="background:${strategyColor(r.key)}"></i>${escapeHtml(r.name)}</td>
        <td class="num ${tone(r.return_pct)}">${pct(r.return_pct)}</td>
        <td class="num">${r.win_rate.toFixed(1)}%</td>
        <td class="num">${r.profit_factor ?? "–"}</td>
        <td class="num">${pct(r.max_drawdown_pct)}</td>
        <td class="num">${r.trades_per_day}</td>
        <td class="num">${r.sharpe.toFixed(2)}</td></tr>`).join("");
    $("compare-table").querySelectorAll("tbody tr").forEach(tr => {
      const pick = () => { state.perf.strategy = tr.dataset.key; loadDashboard(); };
      tr.addEventListener("click", pick);
      tr.addEventListener("keydown", e => { if (e.key === "Enter") pick(); });
    });
  }

  // ---------- start ----------
  async function init() {
    try {
      state.config = await api("/api/config");
    } catch (error) {
      $("start-error").textContent = `Couldn't reach the bot server: ${error.message}`;
      return;
    }
    state.perf.strategy = state.config.defaults.strategy;
    renderSetup(state.config);
    renderPeriodPicker(state.config.periods);
    showView(location.hash === "#performance" ? "performance" : "trade");
    poll();
  }
  init();
})();
