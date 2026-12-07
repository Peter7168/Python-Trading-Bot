/* Small dependency-free SVG charts (line and win/loss bars) with hover tooltips.
   No CDN needed, so the dashboard also works on a trading PC without internet access. */
(function () {
  const NS = "http://www.w3.org/2000/svg";
  const tooltip = () => document.getElementById("tooltip");

  function niceTicks(min, max, count) {
    if (min === max) { min -= 1; max += 1; }
    const span = max - min;
    const rough = span / count;
    const power = Math.pow(10, Math.floor(Math.log10(rough)));
    const step = [1, 2, 2.5, 5, 10].map(m => m * power).find(s => span / s <= count) || 10 * power;
    const start = Math.floor(min / step) * step;
    const ticks = [];
    for (let v = start; v <= max + step * 0.5; v += step) ticks.push(+v.toFixed(10));
    return ticks;
  }

  function el(tag, attrs, parent) {
    const node = document.createElementNS(NS, tag);
    for (const [k, v] of Object.entries(attrs || {})) node.setAttribute(k, v);
    if (parent) parent.appendChild(node);
    return node;
  }

  function showTooltip(event, html) {
    const tip = tooltip();
    tip.innerHTML = html;
    tip.hidden = false;
    const pad = 16;
    const { innerWidth: w, innerHeight: h } = window;
    const rect = tip.getBoundingClientRect();
    let x = event.clientX + pad, y = event.clientY + pad;
    if (x + rect.width > w - 8) x = event.clientX - rect.width - pad;
    if (y + rect.height > h - 8) y = event.clientY - rect.height - pad;
    tip.style.left = x + "px";
    tip.style.top = y + "px";
  }
  const hideTooltip = () => { tooltip().hidden = true; };

  function frame(container, margin) {
    const width = container.clientWidth, height = container.clientHeight;
    container.innerHTML = "";
    const svg = el("svg", { viewBox: `0 0 ${width} ${height}`, role: "img" }, container);
    return { svg, width, height, inner: { x: margin.left, y: margin.top,
      w: Math.max(10, width - margin.left - margin.right), h: Math.max(10, height - margin.top - margin.bottom) } };
  }

  function yAxis(svg, inner, ticks, scale, format) {
    const grid = el("g", { class: "grid" }, svg);
    const axis = el("g", { class: "axis" }, svg);
    ticks.forEach(t => {
      const y = scale(t);
      el("line", { x1: inner.x, x2: inner.x + inner.w, y1: y, y2: y }, grid);
      const label = el("text", { x: inner.x - 10, y: y + 4, "text-anchor": "end" }, axis);
      label.textContent = format(t);
    });
    return axis;
  }

  function xLabels(axis, inner, labels, xAt, formatLabel) {
    const count = Math.min(labels.length, Math.max(2, Math.floor(inner.w / 110)));
    const used = new Set();
    for (let i = 0; i < count; i++) {
      const index = Math.round(i * (labels.length - 1) / Math.max(1, count - 1));
      if (used.has(index)) continue;
      used.add(index);
      const anchor = i === 0 ? "start" : i === count - 1 ? "end" : "middle";
      const text = el("text", { x: xAt(index), y: inner.y + inner.h + 20, "text-anchor": anchor }, axis);
      text.textContent = formatLabel(labels[index]);
    }
  }

  function observe(container, draw) {
    container._draw = draw;
    draw();
    if (!container._observer) {
      let last = container.clientWidth;
      container._observer = new ResizeObserver(() => {
        if (container.clientWidth !== last) { last = container.clientWidth; container._draw(); }
      });
      container._observer.observe(container);
    }
  }

  /* options: { labels, series: [{name, color, values, fill, width, faded}], format, formatLabel, baseline } */
  function line(container, options) {
    observe(container, () => {
      const { labels, series, format = String, formatLabel = String } = options;
      const visible = series.filter(s => !s.hidden);
      const { svg, inner } = frame(container, { top: 10, right: 14, bottom: 28, left: 62 });
      if (!labels.length || !visible.length) return;
      const all = visible.flatMap(s => s.values);
      if (options.baseline !== undefined) all.push(options.baseline);
      let min = Math.min(...all), max = Math.max(...all);
      const padding = (max - min) * 0.08 || 1;
      const ticks = niceTicks(min - padding, max + padding, 5);
      min = ticks[0]; max = ticks[ticks.length - 1];
      const x = i => inner.x + (labels.length === 1 ? inner.w / 2 : i * inner.w / (labels.length - 1));
      const y = v => inner.y + inner.h - (v - min) / (max - min) * inner.h;
      const axis = yAxis(svg, inner, ticks, y, format);
      xLabels(axis, inner, labels, x, formatLabel);
      if (options.baseline !== undefined) {
        el("line", { x1: inner.x, x2: inner.x + inner.w, y1: y(options.baseline), y2: y(options.baseline),
          stroke: "var(--muted)", "stroke-dasharray": "2 4" }, svg);
      }

      visible.forEach((s, n) => {
        const points = s.values.map((v, i) => `${x(i).toFixed(1)},${y(v).toFixed(1)}`);
        if (s.fill) {
          const id = `fill-${container.id}-${n}`;
          const defs = el("defs", {}, svg);
          const gradient = el("linearGradient", { id, x1: 0, x2: 0, y1: 0, y2: 1 }, defs);
          el("stop", { offset: "0%", "stop-color": s.color, "stop-opacity": 0.22 }, gradient);
          el("stop", { offset: "100%", "stop-color": s.color, "stop-opacity": 0 }, gradient);
          el("polygon", { points: `${x(0)},${inner.y + inner.h} ${points.join(" ")} ${x(s.values.length - 1)},${inner.y + inner.h}`,
            fill: `url(#${id})` }, svg);
        }
        el("polyline", { points: points.join(" "), fill: "none", stroke: s.color,
          "stroke-width": s.width || 2, "stroke-linejoin": "round", "stroke-linecap": "round",
          opacity: s.faded ? 0.35 : 1 }, svg);
      });

      // Hover: crosshair, dots and a tooltip listing every visible series
      const hover = el("g", { visibility: "hidden" }, svg);
      const cross = el("line", { class: "crosshair", y1: inner.y, y2: inner.y + inner.h }, hover);
      const dots = visible.map(s => el("circle", { r: 4, fill: s.color, stroke: "var(--panel)", "stroke-width": 2 }, hover));
      const zone = el("rect", { x: inner.x, y: inner.y, width: inner.w, height: inner.h, fill: "transparent" }, svg);
      zone.addEventListener("mousemove", event => {
        const box = svg.getBoundingClientRect();
        const px = (event.clientX - box.left) * (svg.viewBox.baseVal.width / box.width);
        const i = Math.max(0, Math.min(labels.length - 1, Math.round((px - inner.x) / inner.w * (labels.length - 1))));
        cross.setAttribute("x1", x(i)); cross.setAttribute("x2", x(i));
        visible.forEach((s, n) => { dots[n].setAttribute("cx", x(i)); dots[n].setAttribute("cy", y(s.values[i])); });
        hover.setAttribute("visibility", "visible");
        const rows = visible
          .map(s => ({ s, v: s.values[i] }))
          .sort((a, b) => b.v - a.v)
          .map(({ s, v }) => `<div class="t-row"><span><i style="background:${s.color}"></i>${s.name}</span><span>${format(v)}</span></div>`)
          .join("");
        showTooltip(event, `<div class="t-head">${formatLabel(labels[i], true)}</div>${rows}`);
      });
      zone.addEventListener("mouseleave", () => { hover.setAttribute("visibility", "hidden"); hideTooltip(); });
    });
  }

  /* Diverging bars: options { labels, up, down, upColor, downColor, upName, downName, formatLabel, extra } */
  function bars(container, options) {
    observe(container, () => {
      const { labels, up, down, formatLabel = String } = options;
      const { svg, inner } = frame(container, { top: 10, right: 14, bottom: 28, left: 40 });
      if (!labels.length) return;
      const top = Math.max(1, ...up), bottom = Math.max(1, ...down);
      const ticks = niceTicks(-bottom, top, 4).filter(t => Number.isInteger(t));
      const min = Math.min(ticks[0], -bottom), max = Math.max(ticks[ticks.length - 1], top);
      const y = v => inner.y + inner.h - (v - min) / (max - min) * inner.h;
      const axis = yAxis(svg, inner, ticks, y, v => String(Math.abs(v)));
      const slot = inner.w / labels.length;
      const width = Math.max(2, Math.min(18, slot * 0.62));
      const x = i => inner.x + slot * i + slot / 2;
      xLabels(axis, inner, labels, x, formatLabel);
      el("line", { x1: inner.x, x2: inner.x + inner.w, y1: y(0), y2: y(0), stroke: "var(--line)" }, svg);
      const columns = labels.map((_, i) => {
        const g = el("g", {}, svg);
        if (up[i]) el("rect", { x: x(i) - width / 2, y: y(up[i]), width, height: y(0) - y(up[i]), rx: 2, fill: options.upColor }, g);
        if (down[i]) el("rect", { x: x(i) - width / 2, y: y(0), width, height: y(-down[i]) - y(0), rx: 2, fill: options.downColor }, g);
        return g;
      });
      const zone = el("rect", { x: inner.x, y: inner.y, width: inner.w, height: inner.h, fill: "transparent" }, svg);
      zone.addEventListener("mousemove", event => {
        const box = svg.getBoundingClientRect();
        const px = (event.clientX - box.left) * (svg.viewBox.baseVal.width / box.width);
        const i = Math.max(0, Math.min(labels.length - 1, Math.floor((px - inner.x) / slot)));
        columns.forEach((g, n) => g.setAttribute("opacity", n === i ? 1 : 0.45));
        const extra = options.extra ? options.extra(i) : "";
        showTooltip(event, `<div class="t-head">${formatLabel(labels[i], true)}</div>
          <div class="t-row"><span><i style="background:${options.upColor}"></i>${options.upName}</span><span>${up[i]}</span></div>
          <div class="t-row"><span><i style="background:${options.downColor}"></i>${options.downName}</span><span>${down[i]}</span></div>${extra}`);
      });
      zone.addEventListener("mouseleave", () => { columns.forEach(g => g.setAttribute("opacity", 1)); hideTooltip(); });
    });
  }

  /* Candlesticks with horizontal price lines.
     options: { candles: [{time, open, high, low, close}], lines: [{price, color, label, dashed}], digits } */
  function candles(container, options) {
    observe(container, () => {
      const data = options.candles || [];
      const lines = options.lines || [];
      const fmt = v => Number(v).toFixed(options.digits ?? 3);
      const { svg, inner } = frame(container, { top: 10, right: 92, bottom: 28, left: 8 });
      if (!data.length) return;
      const values = data.flatMap(c => [c.high, c.low]).concat(lines.map(l => l.price));
      let min = Math.min(...values), max = Math.max(...values);
      const pad = (max - min) * 0.06 || 1;
      const ticks = niceTicks(min - pad, max + pad, 5);
      min = Math.min(ticks[0], min - pad); max = Math.max(ticks[ticks.length - 1], max + pad);
      const y = v => inner.y + inner.h - (v - min) / (max - min) * inner.h;
      const slot = inner.w / data.length;
      const x = i => inner.x + slot * i + slot / 2;
      const body = Math.max(1.5, Math.min(10, slot * 0.64));

      const grid = el("g", { class: "grid" }, svg);
      const axis = el("g", { class: "axis" }, svg);
      ticks.filter(t => t >= min && t <= max).forEach(t => {
        el("line", { x1: inner.x, x2: inner.x + inner.w, y1: y(t), y2: y(t) }, grid);
        el("text", { x: inner.x + inner.w + 8, y: y(t) + 4 }, axis).textContent = fmt(t);
      });
      const timeLabel = (t, long) => new Date(t * 1000).toLocaleString([], long
        ? { month: "short", day: "numeric", hour: "2-digit", minute: "2-digit", hour12: false }
        : { hour: "2-digit", minute: "2-digit", hour12: false });
      xLabels(axis, inner, data.map(c => c.time), x, t => timeLabel(t));

      data.forEach((c, i) => {
        const up = c.close >= c.open;
        const color = up ? "var(--gain)" : "var(--loss)";
        el("line", { x1: x(i), x2: x(i), y1: y(c.high), y2: y(c.low), stroke: color, "stroke-width": 1 }, svg);
        const top = y(Math.max(c.open, c.close)), height = Math.max(1, Math.abs(y(c.open) - y(c.close)));
        el("rect", { x: x(i) - body / 2, y: top, width: body, height, fill: color, rx: 1,
          opacity: i === data.length - 1 ? 0.6 : 1 }, svg);
      });

      // Price lines (positions, orders) and the live price tag, labelled on the right axis
      const last = data[data.length - 1].close;
      const tags = lines.concat([{ price: last, color: "var(--text)", label: "Now", live: true }]);
      // Lines sit at their true price; labels are nudged apart so close prices stay readable
      const labelled = tags.map(l => ({ ...l, ly: y(l.price) })).sort((a, b) => a.ly - b.ly);
      for (let i = 1; i < labelled.length; i++) {
        if (labelled[i].ly - labelled[i - 1].ly < 19) labelled[i].ly = labelled[i - 1].ly + 19;
      }
      const overflow = labelled.length ? labelled[labelled.length - 1].ly - (inner.y + inner.h + 6) : 0;
      if (overflow > 0) labelled.forEach(l => { l.ly -= overflow; });
      labelled.forEach(l => {
        el("line", { x1: inner.x, x2: inner.x + inner.w, y1: y(l.price), y2: y(l.price), stroke: l.color,
          "stroke-width": 1, "stroke-dasharray": l.dashed ? "4 4" : l.live ? "1 3" : "none", opacity: 0.9 }, svg);
        const g = el("g", {}, svg);
        el("rect", { x: inner.x + inner.w + 2, y: l.ly - 9, width: 86, height: 18, rx: 4,
          fill: l.live ? "var(--text)" : "var(--raised)", stroke: l.color }, g);
        const t = el("text", { x: inner.x + inner.w + 7, y: l.ly + 4, "font-size": 11, "font-weight": 700,
          fill: l.live ? "var(--bg)" : l.color }, g);
        t.textContent = `${l.label} ${fmt(l.price)}`;
      });

      const zone = el("rect", { x: inner.x, y: inner.y, width: inner.w, height: inner.h, fill: "transparent" }, svg);
      const cross = el("line", { class: "crosshair", y1: inner.y, y2: inner.y + inner.h, visibility: "hidden" }, svg);
      zone.addEventListener("mousemove", event => {
        const box = svg.getBoundingClientRect();
        const px = (event.clientX - box.left) * (svg.viewBox.baseVal.width / box.width);
        const i = Math.max(0, Math.min(data.length - 1, Math.floor((px - inner.x) / slot)));
        const c = data[i];
        cross.setAttribute("x1", x(i)); cross.setAttribute("x2", x(i)); cross.setAttribute("visibility", "visible");
        const row = (k, v) => `<div class="t-row"><span>${k}</span><span>${fmt(v)}</span></div>`;
        showTooltip(event, `<div class="t-head">${timeLabel(c.time, true)}${i === data.length - 1 ? ", forming" : ""}</div>
          ${row("Open", c.open)}${row("High", c.high)}${row("Low", c.low)}${row("Close", c.close)}`);
      });
      zone.addEventListener("mouseleave", () => { cross.setAttribute("visibility", "hidden"); hideTooltip(); });
    });
  }

  window.Charts = { line, bars, candles };
})();
