// Draws the report charts as SVG from window.SB (app/data.js), using the CSS color tokens
// so the charts follow the light and dark themes. Data source: Google Trends.
const D = window.SB;
const SVG_NS = "http://www.w3.org/2000/svg";
// The English page (en/index.html) reuses this file: labels and number format follow <html lang>.
const EN = document.documentElement.lang.startsWith("en");
const LOCALE = EN ? "en-US" : "pt-BR";
const T = EN ? {
  series: (b) => `${b}: searches vs synthetic control, % of baseline`,
  sub: (b) => `Baseline: ${b} Trends points (Jan 4 to Feb 7 average)`,
  dyn: (b) => `${b}: effect by day around the game`,
  dynSub: (p) => `Gray band: 90% of the effects on ${D.joint.n} dates without a game (5th to 95th percentile, up to ${p})`,
  all: "Effect by day of the five brands, in one scale",
  day0: "day 0 (Feb 9)",
  months: ["Jan", "Feb", "Mar"],
  tipSeries: (d, o, s) => `${d}: searches ${o}%, synthetic control ${s}%`,
  tipDyn: (k, v) => `Day ${k}: ${v}`,
  off: "off scale",
  game: "game",
} : {
  series: (b) => `${b}: buscas e controle sintético, % da linha de base`,
  sub: (b) => `Linha de base: ${b} pontos do Trends (média de 4/jan a 7/fev)`,
  dyn: (b) => `${b}: efeito por dia em torno do jogo`,
  dynSub: (p) => `Faixa cinza: 90% dos efeitos em ${D.joint.n} datas sem jogo (percentis 5 a 95, até ${p})`,
  all: "Efeito por dia das cinco marcas, na mesma escala",
  day0: "dia 0 (9/fev)",
  months: ["jan", "fev", "mar"],
  tipSeries: (d, o, s) => `${d}: buscas ${o}%, controle sintético ${s}%`,
  tipDyn: (k, v) => `Dia ${k}: ${v}`,
  off: "fora da escala",
  game: "jogo",
};

function svg(tag, attrs = {}, parent) {
  const el = document.createElementNS(SVG_NS, tag);
  for (const [k, v] of Object.entries(attrs)) el.setAttribute(k, v);
  if (parent) parent.appendChild(el);
  return el;
}
const num = (v, d = 0) => (Object.is(v, -0) || Math.abs(v) < 0.5 * 10 ** -d ? 0 : v).toLocaleString(LOCALE, { minimumFractionDigits: d, maximumFractionDigits: d }).replace("-", "−");
const signed = (v, d = 0) => (v > 0 ? "+" : "") + num(v, d) + "%";
const tip = (el, text) => { svg("title", {}, el).textContent = text; };

function niceTicks(min, max, count) {
  const step0 = (max - min) / count;
  const mag = 10 ** Math.floor(Math.log10(step0));
  const step = [1, 2, 5, 10].map((m) => m * mag).find((s) => s >= step0);
  const ticks = [];
  for (let v = Math.ceil(min / step) * step; v <= max + 1e-9; v += step) ticks.push(Math.round(v * 1e6) / 1e6);
  return ticks;
}

function panel(container, title, sub) {
  const box = document.createElement("div");
  box.className = "area-grafico";
  box.innerHTML = `<h3></h3><p class="sub"></p>`;
  box.querySelector("h3").textContent = title;
  box.querySelector("p").textContent = sub;
  container.appendChild(box);
  return box;
}

const fmtDate = (s) => { const [, m, d] = s.split("-"); return `${+d}/${T.months[+m - 1]}`; };

// 1. Observed searches vs synthetic control, Jan 12 to Mar 8, as % of each brand's baseline.
function seriesChart(container, b) {
  const box = panel(container, b.brand, T.sub(num(b.baseline, 1)));
  const W = 420, H = 210, m = { t: 12, r: 12, b: 26, l: 46 };
  const root = svg("svg", { viewBox: `0 0 ${W} ${H}`, role: "img", "aria-label": T.series(b.brand) }, box);
  const hi = Math.max(...b.observed, ...b.synthetic);
  const ticks = niceTicks(0, hi, 4);
  const y1 = Math.max(ticks[ticks.length - 1], hi);
  const y = (v) => m.t + (H - m.t - m.b) * (1 - v / y1);
  const x = (i) => m.l + (W - m.l - m.r) * i / (b.dates.length - 1);
  for (const t of ticks) {
    svg("line", { x1: m.l, x2: W - m.r, y1: y(t), y2: y(t), class: "grade-linha" }, root);
    svg("text", { x: m.l - 6, y: y(t) + 4, "text-anchor": "end", class: "eixo-texto" }, root).textContent = num(t);
  }
  svg("line", { x1: m.l, x2: W - m.r, y1: y(100), y2: y(100), class: "linha-zero" }, root);
  b.dates.forEach((d, i) => {
    if (d.endsWith("-01") || d === "2026-02-09") {
      svg("text", { x: x(i), y: H - m.b + 16, "text-anchor": "middle", class: "eixo-texto" }, root).textContent = fmtDate(d);
    }
    if (d === "2026-02-09") svg("line", { x1: x(i), x2: x(i), y1: m.t, y2: H - m.b, class: "marco" }, root);
  });
  for (const [key, cls] of [["synthetic", "global"], ["observed", "campinas"]]) {
    svg("polyline", { points: b[key].map((v, i) => `${x(i)},${y(v)}`).join(" "), class: `serie ${cls}` }, root);
  }
  b.dates.forEach((d, i) => {
    const hit = svg("rect", { x: x(i) - 3, y: m.t, width: 6, height: H - m.t - m.b, class: "camada-hover" }, root);
    tip(hit, T.tipSeries(fmtDate(d), num(b.observed[i]), num(b.synthetic[i])));
  });
}

// 2. Effect by day relative to day 0 (event-study view) with the placebo band.
function dynChart(container, b) {
  const box = panel(container, b.brand, T.dynSub(signed(b.placebo_p95)));
  const W = 420, H = 200, m = { t: 18, r: 12, b: 26, l: 46 };
  const root = svg("svg", { viewBox: `0 0 ${W} ${H}`, role: "img", "aria-label": T.dyn(b.brand) }, box);
  const others = b.dyn.filter((d) => d.k !== 0).map((d) => d.v);
  // Day 0 can be 20 times the baseline (Genspark); cap the scale so the other days stay readable.
  const cap = Math.max(Math.max(...others.map(Math.abs), b.placebo_p95) * 2.2, 60);
  const lo = Math.min(...others, b.placebo_p05, 0);
  const hi = Math.min(Math.max(...b.dyn.map((d) => d.v)), cap);
  const ticks = niceTicks(lo, hi, 4);
  const y0 = Math.min(ticks[0], lo), y1 = Math.max(ticks[ticks.length - 1], hi);
  const y = (v) => m.t + (H - m.t - m.b) * (1 - (Math.min(v, y1) - y0) / (y1 - y0));
  const ks = b.dyn.map((d) => d.k);
  const bw = (W - m.l - m.r) / ks.length;
  const x = (k) => m.l + (k - ks[0]) * bw;
  svg("rect", { x: m.l, y: y(b.placebo_p95), width: W - m.l - m.r, height: y(b.placebo_p05) - y(b.placebo_p95), class: "banda" }, root);
  for (const t of ticks) {
    svg("line", { x1: m.l, x2: W - m.r, y1: y(t), y2: y(t), class: t === 0 ? "linha-zero" : "grade-linha" }, root);
    svg("text", { x: m.l - 6, y: y(t) + 4, "text-anchor": "end", class: "eixo-texto" }, root).textContent = num(t) + "%";
  }
  for (const d of b.dyn) {
    const top = y(Math.max(d.v, 0)), bottom = y(Math.min(d.v, 0));
    const bar = svg("rect", { x: x(d.k) + 1.5, y: top, width: bw - 3, height: Math.max(bottom - top, 0.5), rx: 1.5, class: d.k === 0 ? "barra-efeito dia0" : "barra-efeito" }, root);
    tip(bar, T.tipDyn(d.k > 0 ? "+" + d.k : d.k, signed(d.v)));
    if (d.k % 7 === 0) svg("text", { x: x(d.k) + bw / 2, y: H - m.b + 16, "text-anchor": "middle", class: "eixo-texto" }, root).textContent = d.k > 0 ? "+" + d.k : d.k;
    if (d.k === 0) {
      const label = d.v > y1 ? `${signed(d.v)} (${T.off})` : signed(d.v);
      svg("text", { x: x(0) + bw + 4, y: top + 10, class: "rotulo-valor" }, root).textContent = label;
    }
  }
}

// 3. The five brands together, the chart of the project cover. Genspark goes far above the others on day 0, so the
// scale stops at +220% and an arrow marks the cut; its real value is next to the name.
const BRAND_COLORS = { Rippling: "--s-campinas", Base44: "--s-amsterdam", Genspark: "--s-dublin", Tecovas: "--s-tecovas", "Liquid I.V.": "--s-global" };
function togetherChart(container) {
  const narrow = container.clientWidth < 560;
  const W = narrow ? 400 : 800, H = narrow ? 330 : 360, m = { t: 14, r: 14, b: 30, l: 52 };
  const top = 220, bottom = -70;
  const box = document.createElement("div");
  box.className = "area-grafico";
  container.appendChild(box);
  const root = svg("svg", { viewBox: `0 0 ${W} ${H}`, role: "img", "aria-label": T.all }, box);
  const y = (v) => m.t + (H - m.t - m.b) * (top - Math.min(v, top)) / (top - bottom);
  const x = (k) => m.l + (W - m.l - m.r) * (k + 14) / 28;
  for (const t of [0, 100, 200]) {
    svg("line", { x1: m.l, x2: W - m.r, y1: y(t), y2: y(t), class: t ? "grade-linha" : "linha-zero" }, root);
    svg("text", { x: m.l - 6, y: y(t) + 4, "text-anchor": "end", class: "eixo-texto" }, root).textContent = signed(t);
  }
  for (const k of [-14, -7, 0, 7, 14]) {
    svg("text", { x: x(k), y: H - m.b + 18, "text-anchor": k === 14 ? "end" : "middle", class: "eixo-texto" }, root).textContent = k > 0 ? "+" + k : num(k);
  }
  svg("line", { x1: x(0), x2: x(0), y1: m.t, y2: H - m.b, class: "marco" }, root);
  svg("text", { x: x(0) + 8, y: m.t + 10, class: "eixo-texto" }, root).textContent = T.day0;
  const peak = (b) => b.dyn.find((d) => d.k === 0).v;
  [...D.brands].sort((a, b) => peak(b) - peak(a)).forEach((b, i) => {
    const color = `var(${BRAND_COLORS[b.brand]})`;
    svg("polyline", { points: b.dyn.map((d) => `${x(d.k)},${y(d.v)}`).join(" "), class: "serie", style: `stroke: ${color}` }, root);
    if (peak(b) > top) svg("path", { d: `M${x(0) - 6},${m.t + 3}L${x(0)},${m.t - 6}L${x(0) + 6},${m.t + 3}Z`, style: `fill: ${color}` }, root);
    const label = svg("text", { x: m.l + 8, y: m.t + 14 + i * 20, class: "nome-marca", style: `fill: ${color}` }, root);
    label.textContent = b.brand + " ";
    svg("tspan", {}, label).textContent = signed(peak(b));
  });
  const step = x(1) - x(0);
  for (const { k } of D.brands[0].dyn) {
    const hit = svg("rect", { x: x(k) - step / 2, y: m.t, width: step, height: H - m.t - m.b, class: "camada-hover" }, root);
    tip(hit, [T.tipDyn(k > 0 ? "+" + k : num(k), ""), ...D.brands.map((b) => `${b.brand}: ${signed(b.dyn.find((d) => d.k === k).v)}`)].join("\n").replace(": \n", "\n"));
  }
}

function resultsTable(tbody) {
  for (const b of D.brands) {
    const t = b.table;
    const tr = document.createElement("tr");
    for (const [v, cls] of [[b.brand], [num(b.baseline, 1)], [signed(t.did_1), "destaque"], [signed(t.synth_1)], [num(t.points, 1)], [signed(t.did_7)], [signed(t.synth_7)], [num(t.p_did_1, 3)]]) {
      const td = document.createElement("td");
      td.textContent = v;
      if (cls) td.className = cls;
      tr.appendChild(td);
    }
    tbody.appendChild(tr);
  }
}

// ---------- theme and start ----------
document.querySelector("button.tema").addEventListener("click", () => {
  const root = document.documentElement;
  const dark = root.dataset.theme ? root.dataset.theme === "dark" : matchMedia("(prefers-color-scheme: dark)").matches;
  root.dataset.theme = dark ? "light" : "dark";
  try { localStorage.setItem("theme", root.dataset.theme); } catch (e) {}
});

const seriesBox = document.getElementById("series");
const dynBox = document.getElementById("dinamica");
for (const b of D.brands) {
  seriesChart(seriesBox, b);
  dynChart(dynBox, b);
}
togetherChart(document.getElementById("juntas"));
resultsTable(document.getElementById("tabela-resultados"));
