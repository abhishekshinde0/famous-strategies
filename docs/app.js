"use strict";
const D = window.DATA, M = D.markets, year = d => d.slice(0, 4), WORD = { BETTER: "Outperformed", WORSE: "Underperformed", UNCLEAR: "Not significant", SHORT: "Insufficient history" };
const S = [{ key: "strategy", name: "Strategy", color: "var(--s1)" }, { key: "hold", name: "Buy and hold", color: "var(--s2)" }];
const state = { page: "dashboard", strategy: Object.keys(D.strategies)[0], market: Object.keys(M)[0], period: "after" };
let file = null, tradePage = 0; // file: a visitor's own prices, {name, text, cost, results: {strategy: result}}
const NAV = { dashboard: "Dashboard", compare: "Strategy comparison", trades: "Trade history", test: "Custom data", method: "Methodology" };
const card = (title, right, ...body) => h("section", { class: "card" }, h("div", { class: "top" }, h("h2", {}, title), right), h("div", { class: "body" }, body));
const verdict = p => p ? mark(p.verdict, WORD[p.verdict]) : h("span", { class: "quiet" }, "Not available");
const strategy = () => D.strategies[state.strategy], marketName = k => k === "file" ? file.name : M[k].name;
const isYear = k => /^\d{4}$/.test(k);
const has = (r, k) => isYear(k) ? !!r.years[k] : k === "after" ? !!r.periods.after : k === "all" ? !!r.periods.before || !r.periods.after : !!r.periods.before;
function label(k, p) { const y = year(strategy().famous_from); return isYear(k) ? `From ${k}` : k === "before" ? `Before ${y}` : k === "all" ? "Full history" : `Since ${p && year(p.start) > y ? year(p.start) : y}`; }

async function result() {
  if (state.market === "file") return file.results[state.strategy] ??= await callPython({ sources: D.sources, packages: ["pandas"], say: t => $("page").replaceChildren(h("div", { class: "alert" }, t)),
    module: "famous_strategies.web", fn: "from_upload", args: { text: file.text, strategy: state.strategy, cost_bps: file.cost } });
  if (!window.RESULTS?.[state.strategy]) await loadScript(`data/${state.strategy}.js`);
  return window.RESULTS[state.strategy][state.market];
}
const offers = (id, m) => m === "file" ? D.strategies[id].upload : !!D.summary[id][m];
function saveState() { const q = new URLSearchParams(state); if (state.market === "file") q.delete("market"); history.replaceState(null, "", "#" + q); }
function readState() { const q = new URLSearchParams(location.hash.slice(1)), ok = { page: NAV, strategy: D.strategies, market: M, period: { before: 1, after: 1, all: 1 } }; if (isYear(q.get("period") ?? "")) state.period = q.get("period"); for (const [k, set] of Object.entries(ok)) if (Object.hasOwn(set, q.get(k) ?? "")) state[k] = q.get(k); }
const go = change => { Object.assign(state, change); tradePage = 0; render(); };

let turn = 0;
async function render() {
  const mine = ++turn, s = strategy();
  if (!offers(state.strategy, state.market)) state.market = Object.keys(M).find(m => offers(state.strategy, m));
  saveState();
  document.querySelectorAll("nav a").forEach(a => a.toggleAttribute("aria-current", a.dataset.page === state.page));
  $("strategy").value = state.strategy;
  $("market").replaceChildren(...Object.entries(M).map(([k, m]) => h("option", { value: k, disabled: !offers(state.strategy, k) }, m.name)), ...(file && s.upload ? [h("option", { value: "file" }, "Uploaded file: " + file.name)] : [])); $("market").value = state.market;
  $("year-box").hidden = $("market-box").hidden = !["dashboard", "trades"].includes(state.page); $("period-box").hidden = $("year-box").hidden = !["dashboard", "trades", "compare"].includes(state.page); $("strategy").parentNode.hidden = state.page === "compare";
  $("title").textContent = NAV[state.page]; $("sub").textContent = { compare: "Risk-adjusted performance of each strategy relative to buy and hold.", test: "Apply the strategies to your own daily price series.", method: s.name }[state.page] || "";
  try {
    if (state.page === "compare") { periods(null); return compare(); }
    if (state.page === "test") return test();
    if (state.page === "method") return method();
    const r = await result(); if (mine !== turn) return;
    if (isYear(state.period) && !has(r, state.period)) { const y = Object.keys(r.years); if (y.length) { state.period = state.period < y[0] ? y[0] : y.at(-1); saveState(); } }
    if (!has(r, state.period)) { state.period = has(r, "after") ? "after" : has(r, "all") ? "all" : "before"; saveState(); }
    const p = isYear(state.period) ? fromYear(r, state.period) : r.periods[state.period]; periods(r);
    $("title").textContent = `${s.short} on ${marketName(state.market)}`;
    $("sub").textContent = `Performance from ${nice(p.start)} to ${nice(p.to)}, net of transaction costs of ${r.cost_bps} basis points per side.`;
    state.page === "trades" ? tradesPage(r, p) : dashboard(r, p);
  } catch (e) { if (mine === turn) { if (state.market === "file") { file = null; state.market = Object.keys(M)[0]; state.page = "test"; await render(); } $("page").prepend(h("div", { class: "alert bad" }, e.message)); } }
}
// One start year's view: exact figures from the build, with the lines cut from the full growth line and rebased to 100.
function fromYear(r, y) {
  const v = r.years[y], i = r.line.dates.findIndex(d => d >= v.start), dates = r.line.dates.slice(i), curve = {}, falls = {}, ends = {};
  for (const k of ["strategy", "hold"]) {
    const base = r.line[k][i]; let top = 0; curve[k] = r.line[k].slice(i).map(x => x / base * 100); falls[k] = curve[k].map(x => { top = Math.max(top, x); return x / top - 1; });
    dates.forEach((d, n) => (ends[year(d)] ??= {})[k] = curve[k][n]);
  }
  const last = { strategy: 100, hold: 100 }, bars = v.bars || Object.entries(ends).filter(([n]) => n >= y).map(([name, e]) => { const b = { name }; for (const k of ["strategy", "hold"]) { b[k] = e[k] / last[k] - 1; last[k] = e[k]; } return b; });
  return { ...v, dates, curve, falls, bars, decades: !!v.bars };
}
function yearList(r) {
  const all = new Set(r ? Object.keys(r.years) : Object.values(D.summary).flatMap(x => Object.values(x)).flatMap(x => Object.keys(x.years)));
  $("year").replaceChildren(h("option", { value: "" }, "Select year"), ...[...all].sort().reverse().map(y => h("option", { value: y }, y))); $("year").value = isYear(state.period) ? state.period : "";
}
function periods(r) {
  yearList(r);
  $("period").replaceChildren(...["after", "before", "all"].map(k => h("button", { type: "button", "aria-pressed": String(state.period === k), disabled: r && !has(r, k), title: r && !has(r, k) ? "No data is available before the publication date" : null, onclick: () => go({ period: k }) },
    r ? label(k, r.periods[k]) : { after: "Post-publication", before: "Pre-publication", all: "Full history" }[k])));
}
const share = (v, d = 1) => (v * 100).toLocaleString("en", { minimumFractionDigits: d, maximumFractionDigits: d }).replace("-", "\u2212") + "%";
const signed = (v, text) => (v > 0 ? "+" : "") + text;
// A headline figure with labelled comparison lines: [label, value, tone]
function kpi(name, value, ...lines) { return h("div", { class: "card kpi" }, h("div", { class: "l" }, name), h("div", { class: "v" }, value), h("dl", {}, lines.flatMap(([a, b, tone]) => [h("dt", {}, a), h("dd", { class: tone }, b)]))); }
function versus(name, a, b, percent) { const gap = percent ? Math.round((a - b) * 1000) / 1000 : Math.round((a - b) * 100) / 100, f = v => percent ? share(v) : num(v);
  return kpi(name, f(a), ["Buy and hold", f(b)], ["Difference", signed(gap, percent ? share(gap).replace("%", " pp") : num(gap)), gap > 0 ? "up" : gap < 0 ? "down" : null]); }
const inPeriod = (r, p) => r.trades.filter(t => (!t.out || t.out > p.start) && t.in < p.to);

const brief = (x, k) => isYear(k) ? x?.years[k] : x?.[k];
function dashboard(r, p) {
  const s = strategy(), a = p.strategy, b = p.hold, all = inPeriod(r, p), done = all.filter(t => t.out), won = done.filter(t => t.result > 0).length, k = state.period;
  const tone = { BETTER: "good", WORSE: "bad" }[p.verdict] || "", c1 = h("div", { class: "chart" }), c2 = h("div", { class: "chart" }), c3 = h("div", { class: "chart" });
  const say = { BETTER: "Risk-adjusted performance was significantly higher than buy and hold.", WORSE: "Risk-adjusted performance was significantly lower than buy and hold.", UNCLEAR: "The difference in risk-adjusted performance relative to buy and hold is not statistically significant.", SHORT: "The selected period is too short to assess statistical significance." }[p.verdict];
  const rows = Object.entries(D.summary[state.strategy]).map(([m, x]) => { const q = brief(x, k), f = (side, key, fn) => q ? fn(q[side][key]) : "\u2013";
    return h("tr", { class: "pick", tabindex: 0, "aria-selected": String(m === state.market), onclick: () => go({ market: m }), onkeydown: e => { if (e.key === "Enter") go({ market: m }); } },
      [M[m].name, verdict(q), x.now.invested ? "Long" : "Cash", f("strategy", "return", pct), f("hold", "return", pct), f("strategy", "sharpe", num), f("hold", "sharpe", num), f("strategy", "fall", v => pct(v, 0)), f("hold", "fall", v => pct(v, 0))].map((v, i) => h("td", { class: i > 2 && "n" }, v))); });
  const pair = ["Annualised return", "Sharpe ratio", "Maximum drawdown"], heads = [h("tr", {}, ["Market", "Relative performance", "Position"].map(x => h("th", { rowspan: 2 }, x)), pair.map(x => h("th", { colspan: 2, class: "group" }, x))), h("tr", {}, pair.flatMap(() => [h("th", { class: "n" }, "Strategy"), h("th", { class: "n" }, "Buy and hold")]))];
  $("page").replaceChildren(
    h("section", { class: "card banner " + tone }, h("b", {}, verdict(p)), h("p", {}, p.verdict === "SHORT" ? say : `${say} The Sharpe ratio difference is ${num(p.gap[0])}, with a 90% confidence interval of ${num(p.gap[1])} to ${num(p.gap[2])}.`)),
    h("div", { class: "kpis" }, versus("Cumulative return", p.end.strategy / 100 - 1, p.end.hold / 100 - 1, true), versus("Annualised return", a.return, b.return, true), versus("Sharpe ratio", a.sharpe, b.sharpe), versus("Maximum drawdown", a.fall, b.fall, true),
      kpi("Market exposure", share(p.invested), ["Buy and hold", "100.0%"], ["Completed trades", String(done.length)]), kpi("Win rate", done.length ? share(won / done.length) : "\u2013", ["Profitable trades", String(won)], ["Completed trades", String(done.length)])),
    h("div", { class: "split" },
      card("Growth of 100", h("div", { class: "legend" }, legend(S).childNodes.length ? [...legend(S).childNodes] : [], h("span", { class: "key" }, h("i", { class: "box", style: "background:var(--axis)" }), "Strategy in cash")), c1, h("p", { class: "note" }, `Both series are rebased to 100 as of ${nice(p.start)} and shown on a logarithmic scale.`)),
      card("Current signal", null, h("div", { class: "state" }, r.now.invested ? r.now.name ? `Long: ${r.now.name}` : "Long" : "Cash"), h("p", { class: "note" }, r.now.since ? `The current position has been in effect since ${nice(r.now.since)}.` : "The strategy has not generated a signal to date."), h("hr"),
        h("dl", {}, [["Category", s.kind], ["Publication cut-off", nice(s.famous_from)], ["Data as of", nice(r.to)], ["Transaction cost", `${r.cost_bps} bps per side`], ["Longest holding period", all.length ? `${Math.max(...all.map(t => t.days)).toLocaleString("en")} days` : "\u2013"]].flatMap(([x, y]) => [h("dt", {}, x), h("dd", {}, y)])), h("hr"),
        h("p", {}, s.idea), h("p", { style: "margin-top:8px" }, h("a", { href: "#", onclick: e => { e.preventDefault(); go({ page: "method" }); } }, "View strategy rules")))),
    h("div", { class: "half" }, card("Drawdown", legend(S), c2), card(p.decades ? "Annualised return by decade" : "Calendar year return", legend(S, true), c3)),
    state.market === "file" ? null : card(`${s.short}: performance by market`, h("span", { class: "note" }, { after: "Post-publication period", before: "Pre-publication period", all: "Full history" }[k] || `From ${k}`), h("div", { class: "scroll" }, h("table", {}, h("thead", {}, heads), h("tbody", {}, rows)))) || "");
  const cash = [], spells = [...all]; let from = p.start;
  for (const t of spells) { if (t.in > from) cash.push([from, t.in]); from = t.out || p.to; } if (from < p.to) cash.push([from, p.to]);
  const of = part => S.map(x => ({ ...x, values: p[part][x.key] })), line = k === "all" && r.periods.before && r.periods.after ? { date: s.famous_from, text: `Publication cut-off, ${year(s.famous_from)}` } : null;
  lineChart(c1, { dates: p.dates, series: of("curve"), log: true, height: 340, bands: cash, mark: line, label: "Growth of 100, strategy and buy and hold", fmt: (v, f) => v >= 1000 ? Math.round(v).toLocaleString("en") : num(v, f ? 1 : 0) });
  lineChart(c2, { dates: p.dates, series: of("falls"), zeroTop: true, area: true, height: 220, label: "Drawdown", fmt: (v, f) => pct(v, f ? 1 : 0) });
  barChart(c3, { names: p.bars.map(x => x.name), series: S.map(x => ({ ...x, values: p.bars.map(y => y[x.key]) })), height: 220, label: "Return by period", fmt: (v, f) => pct(v, f ? 1 : 0) });
}
function compare() {
  const k = state.period, keys = Object.keys(M), found = Object.values(D.summary).flatMap(x => Object.values(x)).map(x => brief(x, k)).filter(Boolean), n = v => found.filter(p => p.verdict === v).length;
  $("page").replaceChildren(
    h("div", { class: "kpis" }, kpi("Outperformed", String(n("BETTER")), ["Strategy and market pairs", String(found.length)]), kpi("Not significant", String(n("UNCLEAR")), ["Strategy and market pairs", String(found.length)]), kpi("Underperformed", String(n("WORSE")), ["Strategy and market pairs", String(found.length)]),
      kpi("Lower maximum drawdown", String(found.filter(p => p.strategy.fall > p.hold.fall).length), ["Strategy and market pairs", String(found.length)])),
    card("Performance relative to buy and hold", null, h("div", { class: "scroll" }, h("table", {}, h("thead", {}, h("tr", {}, h("th", {}, "Strategy"), keys.map(m => h("th", {}, M[m].name)))),
      h("tbody", {}, Object.entries(D.strategies).map(([id, s]) => h("tr", {}, h("td", {}, h("b", {}, s.short), h("div", { class: "note" }, `${s.kind}, publication cut-off ${year(s.famous_from)}`)),
        keys.map(m => { const p = brief(D.summary[id][m], k); return h("td", {}, h("button", { type: "button", class: "cell", disabled: !p, onclick: () => go({ page: "dashboard", strategy: id, market: m }) }, verdict(p), ...p ? [h("small", {}, "Strategy", h("span", {}, pct(p.strategy.return))), h("small", {}, "Buy and hold", h("span", {}, pct(p.hold.return)))] : [])); })))))),
      h("p", { class: "note", style: "margin-top:12px" }, "Figures are annualised returns. Significance is assessed on the Sharpe ratio at the 90% confidence level for each pair, without adjustment for multiple testing.")));
}
function tradesPage(r, p) {
  const all = inPeriod(r, p).slice().reverse(), size = 25, pages = Math.max(1, Math.ceil(all.length / size)), show = all.slice(tradePage * size, (tradePage + 1) * size), turnTo = d => { tradePage += d; tradesPage(r, p); }, named = !!all[0]?.name;
  const csv = () => saveText(`${state.strategy}_${state.market}_${state.period}_trades.csv`, [(named ? "stock,prior_year_return," : "") + "entry_date,exit_date,holding_period_days,net_return", ...all.map(t => [...named ? [`"${t.name}"`, t.gain] : [], t.in, t.out || "", t.days, t.result].join(","))].join("\n"));
  $("page").replaceChildren(card(`Trades (${all.length})`, h("button", { type: "button", onclick: csv }, "Export CSV"),
    table([...named ? ["Stock", "Prior-year return"] : [], "Entry date", "Exit date", "Holding period (days)", "Net return"], show.map(t => [...named ? [t.name, pct(t.gain)] : [], nice(t.in), t.out ? nice(t.out) : mark("NONE", "Open"), t.days.toLocaleString("en"), h("span", { class: t.result >= 0 ? "up" : "down" }, (t.result > 0 ? "+" : "") + pct(t.result))]), named ? [1, 4, 5] : [2, 3]),
    pages > 1 ? h("div", { class: "pager" }, h("button", { type: "button", disabled: !tradePage, onclick: () => turnTo(-1) }, "Previous"), h("span", { class: "quiet" }, `Page ${tradePage + 1} of ${pages}`), h("button", { type: "button", disabled: tradePage >= pages - 1, onclick: () => turnTo(1) }, "Next")) : null,
    h("p", { class: "note", style: "margin-top:12px" }, named ? "The prior-year return is the return in the calendar year before the first purchase. A stock selected in consecutive years is shown as one trade." : "Trades open at the start of the selected period are shown in full.")));
}
function test() {
  const s = strategy(), cost = h("input", { type: "number", min: 0, max: 500, value: file?.cost ?? 10 });
  $("page").replaceChildren(card("Upload price data", null, h("p", {}, "The file must be in CSV format with ", h("b", {}, "date"), " and ", h("b", {}, "close"), " columns, one row per trading day, and at least three years of history."),
    h("div", { style: "margin-top:12px" }, h("label", { style: "width:max-content" }, "Transaction cost per side (bps)", cost)),
    filePicker((text, name) => { file = { name, text, cost: Math.max(0, Number(cost.value) || 0), results: {} }; go({ page: "dashboard", market: "file", period: "after", strategy: s.upload ? state.strategy : Object.keys(D.strategies).find(k => D.strategies[k].upload) }); }, "Files are processed locally in the browser and are not uploaded or stored."),
    h("p", { class: "note" }, "The uploaded series is added to the Market list for the current session. Strategies that select stocks from an index require constituent data and cannot be applied to an uploaded series.")));
}
function method() {
  const s = strategy();
  $("page").replaceChildren(h("div", { class: "half" },
    card("Strategy rules", null, h("p", {}, s.idea), h("ol", {}, s.rules.map(x => h("li", {}, x))), h("p", { class: "note" }, s.changes.length ? `The rules were specified before testing. The following changes have been made since: ${s.changes.join("; ")}.` : "The rules were specified before testing and have not been changed since.")),
    card("Publication cut-off", null, h("p", {}, h("b", {}, nice(s.famous_from))), h("p", { style: "margin-top:8px" }, `Source: ${s.source} (`, h("a", { href: s.source_url }, new URL(s.source_url).hostname), ")."), h("p", { style: "margin-top:8px" }, s.date_note), h("p", { style: "margin-top:8px" }, "Performance is rebased to 100 at the cut-off so that each period is assessed independently."))),
    card("Measurement and assumptions", null, h("ul", {}, [["Execution", "Signals are generated at the daily close and executed at the next daily close, net of transaction costs."], ["Buy and hold", "The benchmark is a continuous investment in the same market over the same period, without transaction costs."], ["Sharpe ratio", "The ratio is calculated as annualised mean daily return divided by annualised volatility, assuming a risk-free rate of zero."], ["Start year", "When a start year is selected, both series are rebased to 100 at the close of the last trading day before that year. For the annual rotation strategy, they are rebased at the first purchase in January. Periods of less than two years are not assessed for significance."], ["Difference", "Differences between percentages are stated in percentage points (pp). A positive difference in maximum drawdown indicates a smaller loss than buy and hold."], ["Statistical significance", "A strategy is reported as having outperformed or underperformed only if the 90% confidence interval of the Sharpe ratio difference excludes zero. The interval is estimated with a paired block bootstrap (63-day blocks, 2,000 samples)."],
      ["Dividends", "Equity indices are price indices and exclude dividends. This understates buy and hold returns relative to strategies that hold cash for part of the period."], ["Cash", "Cash balances are assumed to earn no interest. This understates strategy returns, particularly in periods of high interest rates."],
      ["Transaction costs", "Current cost estimates are applied to the full history. Actual costs were materially higher before the 1990s."], ["Strategy selection", "Strategies are included on the basis of clearly defined rules, irrespective of performance."], ...s.notes].map(([x, y]) => h("li", {}, h("b", {}, x + ". "), y)))),
    card("Market data", null, table(["Market", "Instrument", "Transaction cost per side", "Test start date"], Object.entries(M).filter(([k]) => offers(state.strategy, k)).map(([k, m]) => [m.name, m.note, `${m.cost} bps`, nice(D.summary[state.strategy][k].all.from)]), [2, 3])));
}

for (const [k, s] of Object.entries(D.strategies)) $("strategy").append(h("option", { value: k }, s.name));
$("strategy").onchange = e => go({ strategy: e.target.value }); $("market").onchange = e => go({ market: e.target.value }); $("year").onchange = e => go({ period: e.target.value || "after" });
document.querySelectorAll("nav a").forEach(a => a.onclick = e => { e.preventDefault(); go({ page: a.dataset.page }); scrollTo(0, 0); });
const age = Math.floor((Date.now() - new Date(D.built)) / 864e5);
$("fresh").textContent = `Data as of ${nice(D.data_to)}`; $("fresh").title = `Last updated ${new Date(D.built).toLocaleString("en-GB")}`; $("fresh").classList.toggle("old", age > 5);
if (age > 5) $("notices").append(h("div", { class: "alert" }, `The data was last updated ${age} days ago.`));
if (D.preview) $("notices").append(h("div", { class: "alert" }, "This is a local preview that includes strategies pending approval."));
if ($("notices").children.length) $("notices").style.marginBottom = "14px";
const setTheme = t => { document.documentElement.dataset.theme = t; $("theme").textContent = t === "dark" ? "Light" : "Dark"; try { localStorage.setItem("theme", t); } catch { } };
let saved; try { saved = localStorage.getItem("theme"); } catch { } setTheme(saved || "light"); $("theme").onclick = () => setTheme(document.documentElement.dataset.theme === "dark" ? "light" : "dark");
readState(); render(); addEventListener("hashchange", () => { readState(); render(); });
