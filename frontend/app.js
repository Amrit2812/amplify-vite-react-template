/* SecondOpinion — mobile PWA. Vanilla JS, hash routing, no build step. */
"use strict";

// ---------- utilities ----------
const $ = (s, el = document) => el.querySelector(s);
const $$ = (s, el = document) => [...el.querySelectorAll(s)];
const esc = s => String(s ?? "").replace(/[&<>"']/g, c => ({ "&": "&amp;", "<": "&lt;", ">": "&gt;", '"': "&quot;", "'": "&#39;" }[c]));
const sleep = ms => new Promise(r => setTimeout(r, ms));

function inr(x, { exact = false } = {}) {
  if (x == null || isNaN(x)) return "—";
  const n = Math.abs(x), s = x < 0 ? "−" : "";
  if (!exact && n >= 1e7) return `${s}₹${(n / 1e7).toFixed(n >= 1e8 ? 1 : 2)} Cr`;
  if (!exact && n >= 1e5) return `${s}₹${(n / 1e5).toFixed(n >= 1e6 ? 1 : 2)} L`;
  return `${s}₹${Math.round(n).toLocaleString("en-IN")}`;
}
const pct = (x, d = 1) => (x == null || isNaN(x)) ? "—" : `${(x * 100).toFixed(d)}%`;
const MON = ["Jan", "Feb", "Mar", "Apr", "May", "Jun", "Jul", "Aug", "Sep", "Oct", "Nov", "Dec"];
function dt(s, style = "d m y") {
  if (!s) return "—";
  const [y, m, d] = s.slice(0, 10).split("-").map(Number);
  return style.replace("d", d).replace("m", MON[m - 1]).replace("y", y);
}

const ICON = {
  back: '<svg viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2.2" stroke-linecap="round"><path d="M15 5l-7 7 7 7"/></svg>',
  chev: '<svg class="chev" width="18" height="18" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2" stroke-linecap="round"><path d="M9 5l7 7-7 7"/></svg>',
  home: '<svg viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="1.8" stroke-linejoin="round"><path d="M4 11l8-7 8 7v9a1 1 0 01-1 1h-4v-6H9v6H5a1 1 0 01-1-1z"/></svg>',
  funds: '<svg viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="1.8" stroke-linecap="round"><path d="M4 19V9M10 19V5M16 19v-7M22 19H2"/></svg>',
  swap: '<svg viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="1.8" stroke-linecap="round" stroke-linejoin="round"><path d="M4 8h14l-4-4M20 16H6l4 4"/></svg>',
  shield: '<svg viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="1.8" stroke-linejoin="round"><path d="M12 3l8 3v6c0 4.5-3.4 8.3-8 9-4.6-.7-8-4.5-8-9V6z"/></svg>',
  more: '<svg viewBox="0 0 24 24" fill="currentColor"><circle cx="5" cy="12" r="2"/><circle cx="12" cy="12" r="2"/><circle cx="19" cy="12" r="2"/></svg>',
  lock: '<svg viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="1.8"><rect x="5" y="10" width="14" height="10" rx="2"/><path d="M8 10V7a4 4 0 018 0v3"/></svg>',
  tick: '<svg width="14" height="14" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="3" stroke-linecap="round"><path d="M5 12l5 5 9-10"/></svg>',
  spark: '<svg viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="1.8" stroke-linecap="round"><path d="M12 3v4M12 17v4M3 12h4M17 12h4M6 6l2.5 2.5M15.5 15.5L18 18M6 18l2.5-2.5M15.5 8.5L18 6"/></svg>',
};

// ---------- API ----------
async function api(path, opts = {}) {
  const r = await fetch(path, { headers: { "Content-Type": "application/json" }, ...opts,
    body: opts.body ? JSON.stringify(opts.body) : undefined });
  if (!r.ok) { const e = new Error((await r.json().catch(() => ({}))).detail || r.statusText); e.status = r.status; throw e; }
  return r.json();
}

// ---------- state ----------
const S = {
  cid: sessionStorage.getItem("cid"),
  draft: JSON.parse(sessionStorage.getItem("draft") || "null") || {
    name: "", age: 38, annual_income: 2400000, tax_regime: "NEW", slab_rate: 0.30, dependents: 2,
    liabilities: 4000000, existing_term_cover: 0, risk_profile: "MODERATE", horizon_years: 10, realised_equity_ltcg_this_fy: 0,
  },
  report: null,
};
const saveDraft = () => sessionStorage.setItem("draft", JSON.stringify(S.draft));

async function loadReport(force = false) {
  if (S.report && !force) return S.report;
  S.report = await api(`/api/clients/${S.cid}/report`);
  return S.report;
}

// ---------- shell ----------
const view = $("#view");
const TABS = [["home", "Home", ICON.home], ["funds", "Funds", ICON.funds], ["switch", "Switch", ICON.swap],
  ["insurance", "Insurance", ICON.shield], ["more", "More", ICON.more]];

function shell({ title, back, tab }) {
  $("#title").textContent = title;
  const b = $("#back");
  b.hidden = !back; b.innerHTML = ICON.back; b.onclick = () => (back === true ? history.back() : (location.hash = back));
  $("#ria").hidden = !!back;
  const tb = $("#tabbar");
  tb.hidden = !tab; view.classList.toggle("no-tabs", !tab);
  if (tab) {
    const exits = S.report?.insurance?.exits || 0;
    tb.innerHTML = TABS.map(([k, l, ic]) => `<button class="tab" data-k="${k}" ${k === tab ? 'aria-current="page"' : ""}>
      ${ic}<span>${l}</span>${k === "insurance" && exits ? '<span class="dot"></span>' : ""}</button>`).join("");
    $$(".tab", tb).forEach(t => t.onclick = () => (location.hash = "#/" + t.dataset.k));
  }
  window.scrollTo(0, 0);
}
addEventListener("scroll", () => $("#appbar").classList.toggle("scrolled", scrollY > 4), { passive: true });

function toast(msg) {
  const t = $("#toast"); t.textContent = msg; t.hidden = false;
  clearTimeout(toast.t); toast.t = setTimeout(() => (t.hidden = true), 2600);
}
function sheet(html, onMount) {
  const s = $("#sheet"), bd = $("#sheet-backdrop");
  s.innerHTML = html; s.hidden = bd.hidden = false;
  const close = () => { s.hidden = bd.hidden = true; s.innerHTML = ""; };
  bd.onclick = close;
  onMount?.(s, close);
  return close;
}
const skeleton = () => `<div class="skeleton" style="height:150px;margin:8px 0 12px"></div>
  <div class="skeleton" style="height:80px;margin-bottom:12px"></div><div class="skeleton" style="height:80px"></div>`;

// ---------- router ----------
const ROUTES = {};
async function route() {
  const [name, arg] = (location.hash.replace(/^#\/?/, "") || "").split("/");
  S.cid ||= sessionStorage.getItem("cid");
  const needsClient =!["", "welcome", "onboard", "connect"].includes(name);
  if (!name) return (location.hash = S.cid ? "#/home" : "#/welcome");
  if (needsClient && !S.cid) return (location.hash = "#/welcome");
  try { await (ROUTES[name] || ROUTES.home)(arg); }
  catch (e) {
    if (e.status === 404) { sessionStorage.removeItem("cid"); S.cid = null; S.report = null; return (location.hash = "#/welcome"); }
    if (e.status === 409) return (location.hash = "#/connect");
    view.innerHTML = `<div class="empty"><h3>Something went wrong</h3><p class="small">${esc(e.message)}</p>
      <button class="btn secondary" onclick="location.reload()">Try again</button></div>`;
    console.error(e);
  }
  view.focus({ preventScroll: true });
}
addEventListener("hashchange", route);

// ---------- onboarding ----------
ROUTES.welcome = () => {
  shell({ title: "SecondOpinion" });
  view.innerHTML = `<div class="welcome">
    <svg class="art" viewBox="0 0 320 120" width="100%" aria-hidden="true">
      <rect x="0" y="10" width="320" height="100" rx="20" fill="#e8f0fd"/>
      <path d="M30 88 C80 84 100 60 140 62 S210 40 250 30 290 24 300 22" fill="none" stroke="#257de0" stroke-width="4" stroke-linecap="round"/>
      <path d="M30 92 C90 92 140 86 190 82 S270 76 300 74" fill="none" stroke="#f47230" stroke-width="4" stroke-linecap="round" stroke-dasharray="2 8"/>
      <circle cx="300" cy="22" r="7" fill="#257de0"/>
    </svg>
    <h1>Is your money working as hard as you are?</h1>
    <p class="muted">A free, unbiased check-up of your mutual funds and life insurance — from a SEBI-registered Investment Adviser who earns no commission.</p>
    <ul class="bullets">
      <li><span class="ic">${ICON.swap}</span><div><b>Stop paying hidden commissions</b><div class="small muted">Move Regular plans to Direct — timed to keep your tax bill low.</div></div></li>
      <li><span class="ic">${ICON.shield}</span><div><b>Fix poor-return insurance</b><div class="small muted">See which endowment / money-back policies to keep, stop or surrender — and when.</div></div></li>
      <li><span class="ic">${ICON.lock}</span><div><b>Bank-grade, consent-based</b><div class="small muted">Data comes through an RBI-licensed Account Aggregator. You can revoke any time.</div></div></li>
    </ul>
    <button class="btn" id="go">Start my free check-up</button>
    <div class="trust"><span>SEBI RIA INA000000000</span><span>RBI-licensed AA</span><span>No commissions</span></div>
  </div>`;
  $("#go").onclick = () => (location.hash = "#/onboard/1");
};

const stepHead = (n, title, sub) => `<div class="progress">${[1, 2, 3].map(i => `<i class="${i <= n ? "on" : ""}"></i>`).join("")}</div>
  <div class="tiny">Step ${n} of 3</div><h1>${title}</h1><p class="muted">${sub}</p>`;

function bindPressGroup(root, key, parse = v => v) {
  $$(`[data-g="${key}"]`, root).forEach(b => b.onclick = () => {
    $$(`[data-g="${key}"]`, root).forEach(x => x.setAttribute("aria-pressed", x === b));
    S.draft[key] = parse(b.dataset.v); saveDraft();
    root.dispatchEvent(new Event("change"));
  });
}
const pressed = (k, v) => `aria-pressed="${String(S.draft[k]) === String(v)}"`;

function stepper(key, min, max, step = 1, fmt = v => v) {
  return `<div class="stepper" data-step="${key}"><button type="button" data-d="-${step}" aria-label="Decrease">−</button>
    <output>${fmt(S.draft[key])}</output><button type="button" data-d="${step}" aria-label="Increase">+</button></div>`;
}
function bindSteppers(root, specs) {
  $$("[data-step]", root).forEach(el => {
    const k = el.dataset.step, [min, max, fmt] = specs[k];
    $$("button", el).forEach(b => b.onclick = () => {
      S.draft[k] = Math.max(min, Math.min(max, S.draft[k] + Number(b.dataset.d))); saveDraft();
      $("output", el).textContent = (fmt || (v => v))(S.draft[k]);
    });
  });
}
function moneyInput(key, label, hint) {
  return `<div class="field"><label for="f-${key}">${label}</label><div class="input-wrap"><span class="prefix">₹</span>
    <input class="input num" id="f-${key}" inputmode="numeric" data-money="${key}" value="${S.draft[key] ? Number(S.draft[key]).toLocaleString("en-IN") : ""}" placeholder="0"></div>
    ${hint ? `<div class="hint">${hint}</div>` : ""}</div>`;
}
function bindMoney(root) {
  $$("[data-money]", root).forEach(inp => inp.oninput = () => {
    const v = Number(inp.value.replace(/[^\d]/g, "")) || 0;
    S.draft[inp.dataset.money] = v; saveDraft();
    const pos = inp.value.length - inp.selectionStart;
    inp.value = v ? v.toLocaleString("en-IN") : "";
    inp.setSelectionRange(inp.value.length - pos, inp.value.length - pos);
  });
}

ROUTES.onboard = (n = "1") => {
  n = Number(n);
  shell({ title: "Your details", back: n === 1 ? "#/welcome" : `#/onboard/${n - 1}` });
  const next = n < 3 ? `#/onboard/${n + 1}` : "#/connect";
  if (n === 1) {
    view.innerHTML = `${stepHead(1, "About you", "So we can size the protection your family needs.")}
      <div class="field"><label for="f-name">First name</label><input class="input" id="f-name" autocomplete="given-name" value="${esc(S.draft.name)}" placeholder="e.g. Asha"></div>
      <div class="field"><span class="label">Age</span>${stepper("age", 18, 75)}</div>
      <div class="field"><span class="label">People who depend on your income</span>${stepper("dependents", 0, 8)}</div>
      ${moneyInput("liabilities", "Loans outstanding", "Home loan, car loan etc. Term cover should pay these off.")}
      ${moneyInput("existing_term_cover", "Term / employer cover not in your AA account", "Optional — e.g. group cover from your employer.")}
      <button class="btn sticky-cta" id="next">Continue</button>`;
    $("#f-name").oninput = e => { S.draft.name = e.target.value; saveDraft(); };
    bindSteppers(view, { age: [18, 75], dependents: [0, 8] });
  } else if (n === 2) {
    view.innerHTML = `${stepHead(2, "Your taxes", "Switching funds and stopping policies have tax effects. We plan around them.")}
      ${moneyInput("annual_income", "Annual income")}
      <div class="field"><span class="label">Tax regime</span><div class="seg">
        <button data-g="tax_regime" data-v="NEW" ${pressed("tax_regime", "NEW")}>New regime</button>
        <button data-g="tax_regime" data-v="OLD" ${pressed("tax_regime", "OLD")}>Old regime</button></div>
        <div class="hint">Old regime: stopping a policy early can reverse the 80C deduction you claimed.</div></div>
      <div class="field"><span class="label">Highest tax slab</span><div class="chips">
        ${[0, 0.05, 0.1, 0.15, 0.2, 0.3].map(v => `<button data-g="slab_rate" data-v="${v}" ${pressed("slab_rate", v)}>${v * 100}%</button>`).join("")}</div></div>
      ${moneyInput("realised_equity_ltcg_this_fy", "Equity gains already booked this year", "Long-term gains from shares/equity funds since 1 April. Uses up part of the ₹1.25 L tax-free limit.")}
      <button class="btn sticky-cta" id="next">Continue</button>`;
    bindPressGroup(view, "tax_regime"); bindPressGroup(view, "slab_rate", Number);
  } else {
    const opts = [["CONSERVATIVE", "Steady", "I'd rather earn less than see big drops. Think PPF / debt funds."],
      ["MODERATE", "Balanced", "Some ups and downs are fine for better long-term growth."],
      ["AGGRESSIVE", "Growth", "I invest for 7+ years and can sit through 30% falls."]];
    view.innerHTML = `${stepHead(3, "How you invest", "This sets the return your money could earn elsewhere — the yardstick for every policy.")}
      <div class="field"><span class="label">If not in a policy, your money would be…</span>
      ${opts.map(([v, t, d]) => `<button class="choice" data-g="risk_profile" data-v="${v}" ${pressed("risk_profile", v)}><span class="radio"></span><span><div class="t">${t}</div><div class="d">${d}</div></span></button>`).join("")}</div>
      <div class="field"><span class="label">Plan for the next</span>${stepper("horizon_years", 3, 30, 1, v => `${v} yrs`)}</div>
      <button class="btn sticky-cta" id="next">Continue to link accounts</button>`;
    bindPressGroup(view, "risk_profile");
    bindSteppers(view, { horizon_years: [3, 30, v => `${v} yrs`] });
  }
  bindMoney(view);
  $("#next").onclick = () => (location.hash = next);
};

function profilePayload() {
  const d = S.draft;
  return { ...d, name: d.name || "Client", age: +d.age, annual_income: +d.annual_income, slab_rate: +d.slab_rate,
    dependents: +d.dependents, liabilities: +d.liabilities, existing_term_cover: +d.existing_term_cover,
    horizon_years: +d.horizon_years, realised_equity_ltcg_this_fy: +d.realised_equity_ltcg_this_fy };
}

ROUTES.connect = async () => {
  shell({ title: "Link accounts", back: S.cid && S.report ? "#/home" : "#/onboard/3" });
  view.innerHTML = `<div class="tiny" style="margin-top:8px">Secure data sharing</div>
    <h1>Share your investments in one tap</h1>
    <p class="muted">We use India's Account Aggregator network. You approve in your AA app — we never see your passwords.</p>
    <div class="field"><label for="vua">Your mobile number</label>
      <div class="input-wrap"><input class="input num" id="vua" inputmode="tel" maxlength="10" placeholder="98765 43210" style="padding-left:14px"></div>
      <div class="hint">Your AA handle will be <b id="handle">mobile@onemoney</b></div></div>
    <div class="card"><h3>What you're sharing</h3>
      <div class="kv"><span class="k">Data</span><span class="v">Mutual funds, Insurance policies</span></div>
      <div class="kv"><span class="k">Purpose</span><span class="v">Investment advice by SEBI RIA</span></div>
      <div class="kv"><span class="k">History</span><span class="v">Since 2000 (for tax cost)</span></div>
      <div class="kv"><span class="k">Refresh</span><span class="v">Once a month</span></div>
      <div class="kv"><span class="k">Kept for</span><span class="v">5 years (SEBI rule)</span></div></div>
    <p class="tiny">You can pause or revoke this consent at any time from your AA app.</p>
    <button class="btn sticky-cta" id="send">Send consent request</button>`;
  const vua = $("#vua");
  vua.oninput = () => { vua.value = vua.value.replace(/\D/g, ""); $("#handle").textContent = `${vua.value || "mobile"}@onemoney`; };
  $("#send").onclick = async () => {
    if (vua.value.length !== 10) { vua.focus(); return toast("Enter your 10-digit mobile number"); }
    $("#send").disabled = true;
    if (!S.cid) {
      S.cid = (await api("/api/clients", { method: "POST", body: profilePayload() })).client_id;
      sessionStorage.setItem("cid", S.cid);
    } else await api(`/api/clients/${S.cid}/profile`, { method: "PUT", body: profilePayload() });
    const st = await api(`/api/clients/${S.cid}/consent`, { method: "POST", body: { vua: `${vua.value}@onemoney` } });
    $("#send").disabled = false;
    aaApproveSheet(st.handle, vua.value);
  };
};

function aaApproveSheet(handle, mobile) {
  sheet(`<div class="aa-brand"><span class="logo">AA</span>OneMoney · Account Aggregator</div>
    <div class="tiny">Simulated AA approval (sandbox)</div>
    <h2 style="margin-top:8px">SecondOpinion is requesting your data</h2>
    <div class="kv"><span class="k">Mobile</span><span class="v num">${esc(mobile)}</span></div>
    <div class="kv"><span class="k">Accounts found</span><span class="v">CAMS / KFintech MF folios · LIC · Sunrise Life · Northstar Life</span></div>
    <div class="kv"><span class="k">Valid till</span><span class="v">1 year, monthly fetch</span></div>
    <div style="margin-top:18px"><button class="btn" id="ok">Approve</button><button class="btn ghost" id="no">Reject</button></div>`,
  (s, close) => {
    $("#ok", s).onclick = async () => { await api(`/aa-sim/approve?handle=${handle}&approve=true`, { method: "POST" }); close(); location.hash = "#/fetching"; };
    $("#no", s).onclick = async () => { await api(`/aa-sim/approve?handle=${handle}&approve=false`, { method: "POST" }); close(); toast("Consent rejected — nothing was shared"); };
  });
}

ROUTES.fetching = async () => {
  shell({ title: "Analysing" });
  const steps = ["Consent approved", "Fetching mutual fund folios", "Fetching insurance policies",
    "Rebuilding purchase lots for tax", "Projecting each policy year by year", "Building your plan"];
  view.innerHTML = `<h1 style="margin-top:24px">Working on your second opinion…</h1>
    <p class="muted">Takes a few seconds. Your data stays encrypted.</p>
    <ul class="steps-anim">${steps.map(s => `<li><span class="st"></span>${s}</li>`).join("")}</ul>`;
  const lis = $$(".steps-anim li");
  const mark = i => lis.forEach((li, j) => { li.className = j < i ? "done" : j === i ? "active" : ""; if (j < i) li.firstElementChild.innerHTML = ICON.tick; });
  mark(1);
  const f = api(`/api/clients/${S.cid}/fetch`, { method: "POST" });
  await sleep(500); mark(2); await f; await sleep(400); mark(3);
  S.report = null; const r = loadReport(true);
  await sleep(450); mark(4); await r; await sleep(450); mark(5); await sleep(350); mark(6);
  await sleep(250); location.hash = "#/home";
};

// ---------- home ----------
ROUTES.home = async () => {
  shell({ title: "Home", tab: "home" }); view.innerHTML = skeleton();
  const r = await loadReport(); shell({ title: `Hi ${r.client.name === "Client" ? "there" : r.client.name}`, tab: "home" });
  const sp = r.switch_plan, ins = r.insurance, pf = r.portfolio;
  const total = (sp.horizon_benefit || 0) + (ins.extra_wealth || 0);
  const first = ins.timeline.find(t => t.verdict === "DO_FIRST");
  view.innerHTML = `
    <div class="hero"><div class="label">Our second opinion could add</div>
      <div class="big num">${inr(total)}</div>
      <div class="sub">to your wealth, by fixing fund plans and insurance policies that work against you.</div>
      <div class="hero-split"><div><div class="v num">${inr(sp.horizon_benefit)}</div><div class="k">Funds: over ${sp.horizon_years} years</div></div>
        <div><div class="v num">${inr(ins.extra_wealth)}</div><div class="k">Insurance: by ${dt(ins.extra_wealth_by, "y")}</div></div></div></div>
    ${first ? `<a class="card tap" href="#/insurance" style="border-left:4px solid var(--brand)"><div class="card-row"><div class="grow">
      <span class="chip first">Do this first</span><h3 style="margin-top:8px">${esc(first.action)}</h3>
      <div class="small muted">Your family is under-protected. Get this in place before you stop any policy.</div></div>${ICON.chev}</div></a>` : ""}
    <h2>Your action plan</h2>
    <a class="card tap" href="#/switch"><div class="card-row"><span class="chip neutral">Funds</span><div class="grow"></div>${ICON.chev}</div>
      <h3 style="margin-top:10px">Move ${inr(sp.regular_value)} to Direct plans</h3>
      <div class="small muted">Saves ${inr(sp.annual_ter_saving)} a year in commission. Estimated tax on switching: ${inr(sp.total_tax)}, spread to use your tax-free limit.</div></a>
    <a class="card tap" href="#/insurance"><div class="card-row"><span class="chip ${ins.exits ? "exit" : "keep"}">Insurance</span><div class="grow"></div>${ICON.chev}</div>
      <h3 style="margin-top:10px">${ins.exits ? `Stop ${ins.exits} of ${ins.savings_policies} savings policies` : "Your savings policies are worth keeping"}</h3>
      <div class="small muted">You pay ${inr(ins.savings_premium)} a year (${pct(ins.premium_share_of_income, 0)} of income) into insurance savings plans.
        ${ins.premiums_freed ? `Stopping frees ${inr(ins.premiums_freed)} a year to invest.` : ""}</div></a>
    <h2>Portfolio at a glance</h2>
    <div class="tiles">
      <div class="tile"><div class="k">Mutual funds</div><div class="v">${inr(pf.total_value)}</div><div class="s">${pf.fund_count} funds</div></div>
      <div class="tile"><div class="k">Health score</div><div class="v ${pf.health_score < 50 ? "bad" : "good"}">${pf.health_score}/100</div><div class="s">${pf.flags.length} issues found</div></div>
      <div class="tile"><div class="k">Life cover</div><div class="v">${inr(ins.cover_total)}</div><div class="s">Need ${inr(ins.cover_need)}</div></div>
      <div class="tile"><div class="k">Commission paid</div><div class="v bad">${inr(pf.annual_commission)}</div><div class="s">per year, Regular plans</div></div>
    </div>
    ${r.data_warnings.length ? `<div class="note">${r.data_warnings.map(esc).join("<br>")}</div>` : ""}
    <p class="tiny">Data as of ${dt(r.as_of)} · fetched via Account Aggregator. ${esc(r.disclaimer.split(".")[0])}.</p>`;
};

// ---------- funds ----------
const ACOL = { EQUITY: "#257de0", DEBT: "#f47230", HYBRID: "#18a689", OTHER: "#8a63d2" };
ROUTES.funds = async () => {
  shell({ title: "Your funds", tab: "funds" }); view.innerHTML = skeleton();
  const r = await loadReport(), pf = r.portfolio;
  const alloc = Object.entries(pf.allocation).filter(([, v]) => v > 0);
  view.innerHTML = `
    <div class="card"><div class="section-head"><div><div class="tiny">Total value</div><div style="font-size:28px;font-weight:800" class="num">${inr(pf.total_value)}</div></div>
      <div style="text-align:right"><div class="tiny">Avg. expense ratio</div><div style="font-size:18px;font-weight:700" class="num">${pct(pf.weighted_ter, 2)}</div></div></div>
      <div class="alloc">${alloc.map(([k, v]) => `<div style="width:${v * 100}%;background:${ACOL[k] || "#999"}"></div>`).join("")}</div>
      <div class="legend">${alloc.map(([k, v]) => `<span><i style="background:${ACOL[k] || "#999"}"></i>${k[0] + k.slice(1).toLowerCase()} ${pct(v, 0)}</span>`).join("")}</div>
      <p class="small muted" style="margin:10px 0 0">Effective equity ${pct(pf.effective_equity, 0)} · suitable range for you ${pct(pf.target_equity_band[0], 0)}–${pct(pf.target_equity_band[1], 0)}</p></div>
    <h2>What we found</h2>
    <div class="list">${pf.flags.map(f => `<div class="item"><span class="sev ${f.severity}"></span><div><b>${esc(f.title)}</b>
      <div class="small muted" style="margin-top:2px">${esc(f.detail)}</div>${f.action ? `<div class="small" style="margin-top:6px;color:var(--brand-ink)"><b>→</b> ${esc(f.action)}</div>` : ""}</div></div>`).join("")}</div>
    <h2>Holdings</h2>
    ${pf.holdings.map(h => {
      const perf = pf.performance.find(p => p.scheme === h.scheme);
      return `<div class="card"><div class="card-row"><div class="grow"><h3 class="ellipsis">${esc(h.scheme.replace(/ - (Regular|Direct) Growth$/, ""))}</h3>
        <div class="tiny">${esc(h.category)} · Folio ${esc(h.folio)}</div></div><span class="chip ${h.plan === "REGULAR" ? "exit" : "keep"}">${h.plan === "REGULAR" ? "Regular" : "Direct"}</span></div>
        <div class="tiles" style="grid-template-columns:repeat(3,1fr);margin:12px 0 0;gap:6px">
          <div><div class="tiny">Value</div><b class="num">${inr(h.value)}</b></div>
          <div><div class="tiny">Gain</div><b class="num ${h.gain >= 0 ? "good" : "bad"}">${inr(h.gain)}</b></div>
          <div><div class="tiny">Expense</div><b class="num">${pct(h.ter, 2)}</b></div></div>
        ${perf ? `<div class="small muted" style="margin-top:10px">5-yr return ${pct(perf.return_5y)} vs category ${pct(perf.category_5y)}
          <b class="${perf.gap_5y < 0 ? "bad" : "good"}">(${perf.gap_5y > 0 ? "+" : ""}${pct(perf.gap_5y)})</b></div>` : ""}
        ${h.sip_active ? `<div class="tiny" style="margin-top:6px">SIP running: ${inr(h.sip_amount)}/month</div>` : ""}</div>`;
    }).join("")}
    ${pf.overlaps.length ? `<h2>Overlapping funds</h2><div class="list">${pf.overlaps.map(o => `<div class="item"><div class="grow small"><b>${pct(o.overlap, 0)} same stocks</b><div class="muted">${esc(o.a)}<br>${esc(o.b)}</div></div></div>`).join("")}</div>` : ""}`;
};

// ---------- switch ----------
ROUTES.switch = async () => {
  shell({ title: "Switch to Direct", tab: "switch" }); view.innerHTML = skeleton();
  const r = await loadReport(), sp = r.switch_plan;
  const short = s => s.replace(/ - (Regular|Direct) Growth$/, "");
  const today = r.as_of;
  const sipItems = sp.holdings.filter(h => h.sip_action).map(h => ({ fund: short(h.scheme), text: h.sip_action }));
  const events = [];
  const stays = [];
  sp.holdings.forEach(h => (h.tranches || []).forEach(t =>
    (t.date ? events : stays).push({ ...t, fund: short(h.scheme), to: h.direct_scheme })));
  events.sort((a, b) => a.date.localeCompare(b.date));
  const groups = {};
  events.forEach(e => { const k = e.date <= today ? "Today" : dt(e.date, "m y"); (groups[k] ||= []).push(e); });
  view.innerHTML = `
    <div class="hero"><div class="label">Switching saves you</div><div class="big num">${inr(sp.annual_ter_saving)}<span style="font-size:16px;font-weight:600"> / year</span></div>
      <div class="sub">That's ${inr(sp.horizon_benefit)} more in ${sp.horizon_years} years, after paying ${inr(sp.total_tax)} tax on switching.</div></div>
    <div class="note info">A switch is a sale + fresh purchase, so gains are taxed. We stagger switches to use your ₹1.25 L yearly tax-free limit, avoid exit loads and short-term tax.</div>
    ${sipItems.length ? `<h2>Do today — no tax</h2><div class="list">${sipItems.map(s => `<div class="item"><span class="chip first">SIP</span><div class="small"><b>${esc(s.fund)}</b><div class="muted">${esc(s.text)}</div></div></div>`).join("")}</div>` : ""}
    <h2>Switch schedule</h2>
    ${Object.entries(groups).map(([k, evs]) => `<div class="tiny" style="margin:14px 0 8px;font-weight:700;text-transform:uppercase;letter-spacing:.05em">${k}</div>
      <ul class="timeline">${evs.map(e => `<li><span class="node"></span>
        <div class="when">${e.end_date ? `${dt(e.date, "d m")} → ${dt(e.end_date, "d m y")}` : dt(e.date)}</div>
        <div class="what">${esc(e.fund)}</div>
        <div class="card"><div class="section-head"><span class="small">${e.end_date ? `Monthly, ${e.schedule?.length || ""} instalments` : `Switch ${Math.round(e.units).toLocaleString("en-IN")} units`}</span><b class="num">${inr(e.projected_value)}</b></div>
          <div class="small muted" style="margin-top:4px">${esc((e.reasons || [])[0] || "")}</div>
          <div class="tiny" style="margin-top:6px">Est. tax ${inr(e.est_tax)}${e.exit_load ? ` · exit load ${inr(e.exit_load)}` : ""}${e.exemption_used ? ` · uses ${inr(e.exemption_used)} tax-free limit` : ""}</div></div></li>`).join("")}</ul>`).join("") || `<div class="empty">No switches needed — you're already in Direct plans.</div>`}
    ${stays.length ? `<h2>Keep in Regular — for now</h2><div class="list">${stays.map(t => `<div class="item"><span class="chip neutral">Hold</span><div class="small grow">
      <b>${esc(t.fund)}</b> · ${inr(t.current_value)}<div class="muted">${esc(t.reasons[0] || "")}</div></div></div>`).join("")}</div>` : ""}
    <details class="more"><summary>Tax by financial year</summary><div class="inner"><div class="scroll-x"><table class="t">
      <tr><th>Year</th><th>LT gains</th><th>Tax-free used</th><th>Tax</th></tr>
      ${sp.fy_summary.map(f => `<tr><td>${f.fy}</td><td>${inr(f.gains.EQUITY_LTCG + f.gains.OTHER_LTCG)}</td><td>${inr(f.exemption_used)}</td><td>${inr(f.tax)}</td></tr>`).join("")}
    </table></div></div></details>
    <p class="tiny">${esc(sp.assumptions.note)} Tax rules ${esc(sp.assumptions.tax_rules)}.</p>`;
};

// ---------- insurance ----------
const VERDICT = { EXIT: ["exit", "Stop"], KEEP: ["keep", "Keep"], BORDERLINE: ["borderline", "Your call"], DO_FIRST: ["first", "Do first"] };
const vchip = v => `<span class="chip ${VERDICT[v]?.[0] || "neutral"}">${VERDICT[v]?.[1] || v}</span>`;

function compareBars(p) {
  if (p.return_on_remaining == null) return "";
  const a = p.return_on_remaining, b = p.alt_return, max = Math.max(a, b, 0.12);
  return `<div class="compare">
    <div class="row"><span>This policy</span><div class="track"><div class="fill" style="width:${Math.max(0, a) / max * 100}%;background:var(--s2)"></div></div><span class="val">${pct(a)}</span></div>
    <div class="row"><span>Alternative</span><div class="track"><div class="fill" style="width:${b / max * 100}%;background:var(--s1)"></div></div><span class="val">${pct(b)}</span></div></div>`;
}

ROUTES.insurance = async () => {
  shell({ title: "Insurance", tab: "insurance" }); view.innerHTML = skeleton();
  const r = await loadReport(), ins = r.insurance;
  const savings = ins.policies.filter(p => p.policy_type !== "TERM");
  const term = ins.policies.filter(p => p.policy_type === "TERM");
  view.innerHTML = `
    <div class="hero"><div class="label">You put into insurance savings plans</div>
      <div class="big num">${inr(ins.savings_premium)}<span style="font-size:16px;font-weight:600"> / year</span></div>
      <div class="sub">${pct(ins.premium_share_of_income, 0)} of your income, across ${ins.savings_policies} policies. ${ins.exits ? `${ins.exits} of them earn less than ${esc(ins.alt_label)} (${pct(ins.alt_return)} after tax).` : "All of them hold up against the alternative."}</div>
      <div class="hero-split"><div><div class="v num">${inr(ins.premiums_freed)}</div><div class="k">premiums freed / year</div></div>
        <div><div class="v num">${inr(ins.extra_wealth)}</div><div class="k">extra wealth by ${dt(ins.extra_wealth_by, "y")}</div></div></div></div>
    <h2>What to do, in order</h2>
    <ul class="timeline">${ins.timeline.map(t => `<li><span class="node ${t.verdict}"></span>
      <div class="when">${t.date <= r.as_of ? "Now" : dt(t.date)}</div>
      ${t.policy_number ? `<a href="#/policy/${encodeURIComponent(t.policy_number)}" style="color:inherit;text-decoration:none"><div class="what">${esc(t.action)}</div><div class="small muted">${esc(t.policy)} ›</div></a>`
        : `<div class="what">${esc(t.action)}</div><div class="small muted">Pure term plan, ≈ ${inr(ins.term_premium)}/yr. ${inr(ins.cover_gap)} gap today.</div>`}</li>`).join("")}
      ${ins.sip_suggested ? `<li><span class="node"></span><div class="when">Every month</div><div class="what">Start a ${inr(ins.sip_suggested)}/month SIP</div><div class="small muted">With the premiums you no longer pay.</div></li>` : ""}</ul>
    <div class="note info">${esc(ins.note)}</div>
    <h2>Your savings policies</h2>
    ${savings.map(p => `<a class="card tap" href="#/policy/${encodeURIComponent(p.policy_number)}">
      <div class="card-row"><div class="grow"><h3 class="ellipsis">${esc(p.plan_name)}</h3><div class="tiny">${esc(p.insurer)} · ${inr(p.annual_premium)}/yr · ${p.premiums_remaining ?? "—"} premiums left</div></div>${vchip(p.verdict)}</div>
      <div style="font-weight:600;margin-top:10px">${esc(p.headline)}</div>
      ${compareBars(p)}
      ${p.gain_vs_continue > 0 && p.verdict !== "KEEP" ? `<div class="small good" style="margin-top:8px">+${inr(p.gain_vs_continue)} better off than continuing (today's value)</div>` : ""}</a>`).join("")}
    <p class="tiny" style="margin:-4px 0 12px">"This policy" = yearly return on the premiums you still have to pay, versus surrendering today.</p>
    ${term.length ? `<h2>Protection</h2>${term.map(p => `<div class="card"><div class="card-row"><div class="grow"><h3>${esc(p.plan_name)}</h3>
      <div class="tiny">${inr(p.sum_assured)} cover · ${inr(p.annual_premium)}/yr · till ${dt(p.maturity_date, "y")}</div></div>${vchip("KEEP")}</div></div>`).join("")}` : ""}
    <div class="tiles"><div class="tile"><div class="k">Cover you need</div><div class="v">${inr(ins.cover_need)}</div></div>
      <div class="tile"><div class="k">Cover you have</div><div class="v ${ins.cover_gap > 0 ? "bad" : "good"}">${inr(ins.cover_total)}</div></div></div>
    <p class="tiny">${esc(ins.bonus_note)}</p>`;
};

// ---------- policy detail ----------
function lineChart(rows, asOf) {
  // In the maturity year the policy pays out instead of having a surrender value — drop that point.
  rows = (rows || []).filter((r, i, a) => !(i === a.length - 1 && i > 0 && !r.surrender_value));
  if (!rows.length) return "";
  const W = 340, H = 210, L = 46, R = 12, T = 14, B = 28;
  const xs = rows.map(r => r.year), maxY = Math.max(...rows.map(r => Math.max(r.premiums_paid, r.surrender_value))) * 1.08 || 1;
  const x = v => L + (v - xs[0]) / Math.max(1, xs[xs.length - 1] - xs[0]) * (W - L - R);
  const y = v => T + (1 - v / maxY) * (H - T - B);
  const path = k => rows.map((r, i) => `${i ? "L" : "M"}${x(r.year).toFixed(1)},${y(r[k]).toFixed(1)}`).join("");
  const ticks = [0, 0.25, 0.5, 0.75, 1].map(f => maxY / 1.08 * f);
  const nowIdx = rows.reduce((a, r, i) => (r.date <= asOf ? i : a), -1);
  const xt = rows.filter((_, i) => i === 0 || i === rows.length - 1 || (rows.length > 8 ? i % 5 === 4 : true));
  const last = rows[rows.length - 1];
  return `<div class="chart" id="chart">
    <div class="legend" style="margin-bottom:6px"><span><i style="background:var(--s1)"></i>Premiums paid (total)</span><span><i style="background:var(--s2)"></i>Surrender value</span></div>
    <svg viewBox="0 0 ${W} ${H}" role="img" aria-label="Premiums paid versus surrender value by policy year">
      ${ticks.map(v => `<line x1="${L}" x2="${W - R}" y1="${y(v)}" y2="${y(v)}" stroke="#e3e8ee"/><text x="${L - 6}" y="${y(v) + 4}" text-anchor="end" font-size="10" fill="#7b8796">${inr(v).replace("₹", "")}</text>`).join("")}
      ${xt.map(r => `<text x="${x(r.year)}" y="${H - 10}" text-anchor="middle" font-size="10" fill="#7b8796">Yr ${r.year}</text>`).join("")}
      ${nowIdx >= 0 ? `<line x1="${x(rows[nowIdx].year)}" x2="${x(rows[nowIdx].year)}" y1="${T}" y2="${H - B}" stroke="#14202e" stroke-dasharray="3 3"/>
        <text x="${x(rows[nowIdx].year) + 4}" y="${T + 9}" font-size="10" font-weight="700" fill="#14202e">Today</text>` : ""}
      <path d="${path("premiums_paid")}" fill="none" stroke="#257de0" stroke-width="2" stroke-linejoin="round"/>
      <path d="${path("surrender_value")}" fill="none" stroke="#f47230" stroke-width="2" stroke-linejoin="round"/>
      <line id="cx" y1="${T}" y2="${H - B}" stroke="#7b8796" visibility="hidden"/>
      <circle id="c1" r="4" fill="#257de0" stroke="#fff" stroke-width="2" visibility="hidden"/><circle id="c2" r="4" fill="#f47230" stroke="#fff" stroke-width="2" visibility="hidden"/>
      <rect x="${L}" y="${T}" width="${W - L - R}" height="${H - T - B}" fill="transparent" id="hit"/>
    </svg><div class="tip" id="tip"></div>
    <div class="tiny" style="margin-top:4px">Total premiums by year ${last.year}: ${inr(last.premiums_paid)}. Touch the chart to see any year.</div></div>
    <script type="application/json" id="chart-data">${JSON.stringify({ rows, W, L, R, T, B, H, maxY, x0: xs[0], x1: xs[xs.length - 1] })}</script>`;
}
function bindChart() {
  const el = $("#chart"); if (!el) return;
  const d = JSON.parse($("#chart-data").textContent), svg = $("svg", el), tip = $("#tip", el);
  const x = v => d.L + (v - d.x0) / Math.max(1, d.x1 - d.x0) * (d.W - d.L - d.R), y = v => d.T + (1 - v / d.maxY) * (d.H - d.T - d.B);
  const show = ev => {
    const pt = ev.touches?.[0] || ev, b = svg.getBoundingClientRect();
    const vx = (pt.clientX - b.left) / b.width * d.W;
    const r = d.rows.reduce((a, r) => Math.abs(x(r.year) - vx) < Math.abs(x(a.year) - vx) ? r : a);
    const px = x(r.year);
    $("#cx", svg).setAttribute("x1", px); $("#cx", svg).setAttribute("x2", px);
    [["#c1", r.premiums_paid], ["#c2", r.surrender_value]].forEach(([id, v]) => { const c = $(id, svg); c.setAttribute("cx", px); c.setAttribute("cy", y(v)); });
    $$("#cx,#c1,#c2", svg).forEach(n => n.setAttribute("visibility", "visible"));
    tip.innerHTML = `<b>Year ${r.year}</b> · ${dt(r.date, "m y")}<br><i style="background:#257de0"></i>Paid ${inr(r.premiums_paid)}<br><i style="background:#f47230"></i>Surrender ${inr(r.surrender_value)}`;
    const left = Math.min(Math.max(px / d.W * b.width, 70), b.width - 70);
    tip.style.left = `${left}px`; tip.style.top = `${y(Math.max(r.premiums_paid, r.surrender_value)) / d.H * b.height + 18}px`;
    tip.classList.add("on");
  };
  const hide = () => { tip.classList.remove("on"); $$("#cx,#c1,#c2", svg).forEach(n => n.setAttribute("visibility", "hidden")); };
  const hit = $("#hit", svg);
  hit.addEventListener("pointermove", show); hit.addEventListener("pointerdown", show); hit.addEventListener("pointerleave", hide);
  hit.addEventListener("touchmove", show, { passive: true });
}

ROUTES.policy = async no => {
  no = decodeURIComponent(no);
  shell({ title: "Policy", back: "#/insurance" }); view.innerHTML = skeleton();
  const r = await loadReport(), p = r.insurance.policies.find(x => x.policy_number === no);
  if (!p) return (location.hash = "#/insurance");
  shell({ title: p.plan_name.replace(/^LIC's /, "LIC "), back: "#/insurance" });
  const isTrad = !!p.illustration, est = p.surrender_value_is_estimate;
  const strat = (p.strategies || []).slice().sort((a, b) => b.vs_continue - a.vs_continue);
  const cont = p.recommendation === "CONTINUE";
  view.innerHTML = `
    <div class="verdict ${p.verdict}">${vchip(p.verdict)}<div class="h">${esc(p.headline)}</div>
      ${p.gain_vs_continue > 0 && !cont ? `<div class="gain">≈ <b class="good">${inr(p.gain_vs_continue)}</b> better off than continuing, in today's money.</div>` :
        p.verdict === "KEEP" && p.return_on_remaining != null ? `<div class="gain">From here on it earns ${pct(p.return_on_remaining)} a year — better than the ${pct(p.alt_return)} alternative.</div>` : ""}
      ${p.verdict === "BORDERLINE" ? `<div class="gain">The answer depends on future bonus rates. ${Object.entries(p.scenario_actions || {}).map(([k, v]) => `${k}: ${v.toLowerCase().replace("_", " ")}`).join(" · ")}</div>` : ""}</div>
    <div class="tiny" style="margin:-4px 0 12px">${esc(p.insurer)} · Policy ${esc(p.policy_number)}${p.product ? ` · ${esc(p.product.matched_by)}` : ""}</div>
    ${p.why?.length ? `<div class="card"><h3>Why</h3><ul class="why">${p.why.map(w => `<li>${esc(w)}</li>`).join("")}</ul>${compareBars(p)}</div>` : ""}
    ${p.steps?.length ? `<div class="card"><h3>What to do</h3><ol class="steps">${p.steps.map(s => `<li>${esc(s)}</li>`).join("")}</ol></div>` : ""}
    ${(p.warnings || []).map(w => `<div class="note">${esc(w)}</div>`).join("")}
    <div class="tiles">
      <div class="tile"><div class="k">Paid so far</div><div class="v">${inr(p.paid_so_far)}</div><div class="s">${p.premiums_paid} premiums</div></div>
      <div class="tile"><div class="k">Still to pay</div><div class="v">${inr(p.future_premiums)}</div><div class="s">${p.premiums_remaining ?? 0} × ${inr(p.annual_premium)}</div></div>
      <div class="tile"><div class="k">Surrender value</div><div class="v">${inr(p.surrender_value)}</div><div class="s">${est ? "Our estimate" : p.policy_type === "ULIP" ? "Fund value" : "Insurer quote ✓"}</div></div>
      ${isTrad ? `<div class="tile"><div class="k">${p.maturity_value?.base ? "At maturity" : "Paid-up value"}</div><div class="v">${p.maturity_value?.base ? inr(p.maturity_value.base) : inr(p.paid_up_value)}</div>
        <div class="s">${p.maturity_value?.base ? `${inr(p.maturity_value.low)} – ${inr(p.maturity_value.high)}` : "if you stop paying"}</div></div>` :
        `<div class="tile"><div class="k">Charges</div><div class="v">${pct(p.annual_charges_pct)}</div><div class="s">per year</div></div>`}
    </div>
    ${isTrad ? `<div class="tiles"><div class="tile"><div class="k">Return, whole life</div><div class="v">${pct(p.lifetime_return)}</div><div class="s">as sold, tax-free</div></div>
      <div class="tile"><div class="k">If made paid-up</div><div class="v">${inr(p.paid_up_value)}</div><div class="s">${p.paid_up_return != null ? `${pct(p.paid_up_return)} on surrender value` : "at maturity"}</div></div></div>` : ""}
    ${isTrad ? `<div class="card"><h3>Money in vs. money you can take out</h3><p class="small muted">Early on, surrender value sits well below what you've paid — that gap is why exiting feels painful. What matters is only what happens from today.</p>${lineChart(p.illustration, r.as_of)}</div>` : ""}
    ${strat.length > 1 ? `<h2>Options we compared</h2><div class="list">${strat.map((s, i) => `<div class="item"><div class="grow">
      <b>${esc(s.label)}</b>${i === 0 ? ' <span class="chip keep" style="margin-left:4px">Best</span>' : ""}
      <div class="tiny">${s.exit_date ? `From ${dt(s.exit_date)}` : ""}${s.premiums_to_pay ? ` · pay ${inr(s.premiums_to_pay)} more` : ""}${s.total_received ? ` · receive ${inr(s.total_received)}` : ""}</div></div>
      <div class="num ${s.vs_continue > 0 ? "good" : s.vs_continue < 0 ? "bad" : "muted"}" style="font-weight:700;text-align:right;white-space:nowrap;flex:none">${s.code === "CONTINUE" ? "Baseline" : (s.vs_continue > 0 ? "+" : "") + inr(s.vs_continue)}<div class="tiny" style="font-weight:400">${s.code === "CONTINUE" ? "" : "vs keep paying"}</div></div></div>`).join("")}</div>
      <p class="tiny" style="margin-top:-4px">Today's value of each option, discounted at ${pct(p.alt_return)} — what your money could earn in ${esc(p.alt_label || "the alternative")}.</p>` : ""}
    ${isTrad ? `<div class="card" style="border:1.5px dashed var(--brand)"><div class="card-row"><span style="color:var(--brand);width:28px;flex:none">${ICON.spark}</span><div class="grow">
      <h3>${est ? "Make this exact" : "Using your insurer's figures"}</h3><div class="small muted">${est ? "Our numbers come from the policy's published terms. Add your insurer's surrender quote for a precise answer." : "Thanks — this analysis uses the surrender quote you added."}</div></div></div>
      <button class="btn secondary" id="enrich" style="margin-top:12px">${est ? "Add surrender quote" : "Update figures"}</button></div>` : ""}
    ${isTrad ? `<details class="more"><summary>Year-by-year illustration</summary><div class="inner"><div class="scroll-x"><table class="t">
      <tr><th>Yr</th><th>Paid</th><th>Bonus</th><th>Surrender</th><th>Paid-up</th><th>Death</th></tr>
      ${p.illustration.map((row, i, a) => `<tr class="${row.date <= r.as_of && (!a[i + 1] || a[i + 1].date > r.as_of) ? "now" : ""}"><td>${row.year}</td><td>${inr(row.premiums_paid)}</td><td>${inr(row.vested_bonus)}</td><td>${inr(row.surrender_value)}</td><td>${inr(row.paid_up_value)}</td><td>${inr(row.death_benefit)}</td></tr>`).join("")}
    </table></div><p class="tiny" style="margin-top:8px">Base bonus scenario. Year-end values; highlighted row is the latest completed year.</p></div></details>` : ""}
    ${p.tax ? `<details class="more"><summary>Tax</summary><div class="inner small">${(p.tax.reasons || []).map(esc).join("<br>")}</div></details>` : ""}
    ${p.product ? `<details class="more"><summary>How we estimated this</summary><div class="inner small">
      <div class="kv"><span class="k">Product</span><span class="v">${esc(p.product.name)}</span></div>
      <div class="kv"><span class="k">Surrender rules</span><span class="v">${{ LEGACY_2013: "IRDAI 2013 (pre-2020 policy)", REG_2019: "IRDAI 2019 product regs", REG_2024: "IRDAI 2024 (1-yr surrender)" }[p.product.regime] || esc(p.product.regime)}</span></div>
      ${p.product.bonus_range?.[1] ? `<div class="kv"><span class="k">Bonus rate used</span><span class="v">₹${p.product.bonus_base} per ₹1,000 (range ${p.product.bonus_range[0]}–${p.product.bonus_range[1]})</span></div>` : ""}
      ${(p.data_needed || []).length ? `<p style="margin-top:10px"><b>Would make this more accurate:</b><br>${p.data_needed.map(esc).join("<br>")}</p>` : ""}
      ${(p.product.sources || []).length ? `<p class="tiny" style="margin-top:10px">Sources: ${p.product.sources.map(esc).join(" ")}</p>` : ""}</div></details>` : ""}`;
  bindChart();
  $("#enrich")?.addEventListener("click", () => enrichSheet(p));
};

function enrichSheet(p) {
  sheet(`<h2 style="margin-top:0">Add your insurer's figures</h2>
    <p class="small muted">${p.insurer.includes("Life Insurance Corporation") || p.plan_name.startsWith("LIC") ?
      "LIC customer portal → Policy status → Loan / surrender quote. Or ask your branch." : "Insurer's app or website → policy details → surrender value."}</p>
    <div class="field"><label for="e-sv">Surrender value today</label><div class="input-wrap"><span class="prefix">₹</span><input class="input num" id="e-sv" inputmode="numeric" value="${est(p) ? "" : Math.round(p.surrender_value)}" placeholder="from your insurer"></div>
      <div class="hint">Our estimate: ${inr(p.surrender_value, { exact: true })}</div></div>
    <div class="field"><label for="e-vb">Bonus added so far</label><div class="input-wrap"><span class="prefix">₹</span><input class="input num" id="e-vb" inputmode="numeric" placeholder="from the latest bonus statement"></div>
      <div class="hint">Our estimate: ${inr(p.vested_bonus, { exact: true })}</div></div>
    <button class="btn" id="e-save">Recalculate</button>`, (s, close) => {
    $$("input", s).forEach(i => i.oninput = () => { const v = i.value.replace(/\D/g, ""); i.value = v ? Number(v).toLocaleString("en-IN") : ""; });
    $("#e-save", s).onclick = async () => {
      const num = id => Number($(id, s).value.replace(/\D/g, "")) || null;
      const body = { surrender_value: num("#e-sv"), accrued_bonus: num("#e-vb") };
      if (!body.surrender_value && !body.accrued_bonus) return toast("Enter at least one figure");
      $("#e-save", s).disabled = true;
      await api(`/api/clients/${S.cid}/policies/${encodeURIComponent(p.policy_number)}`, { method: "PATCH", body });
      await loadReport(true); close(); toast("Updated with your insurer's figures"); route();
    };
  });
}
const est = p => p.surrender_value_is_estimate;

// ---------- more ----------
ROUTES.more = async () => {
  shell({ title: "More", tab: "more" }); view.innerHTML = skeleton();
  const r = await loadReport(), c = r.client;
  const audit = await api(`/api/clients/${S.cid}/audit`);
  view.innerHTML = `
    <h2 style="margin-top:8px">Your profile</h2>
    <div class="card">
      <div class="kv"><span class="k">Name</span><span class="v">${esc(c.name)}</span></div>
      <div class="kv"><span class="k">Age · dependents</span><span class="v">${c.age} · ${c.dependents}</span></div>
      <div class="kv"><span class="k">Income</span><span class="v">${inr(c.annual_income)} · ${c.tax_regime === "NEW" ? "New" : "Old"} regime, ${pct(c.slab_rate, 0)} slab</span></div>
      <div class="kv"><span class="k">Investing style</span><span class="v">${c.risk_profile[0] + c.risk_profile.slice(1).toLowerCase()} · ${c.horizon_years} yrs</span></div>
      <div class="kv"><span class="k">Loans</span><span class="v">${inr(c.liabilities)}</span></div>
      <button class="btn secondary" id="edit" style="margin-top:12px">Edit profile</button></div>
    <h2>Advisor notes</h2>
    <div class="list">${r.advisor_notes.length ? r.advisor_notes.map(n => `<div class="item"><div><b>${esc(n.advisor)}</b><div class="small muted">${esc(n.note)}</div></div></div>`).join("") : `<div class="item small muted">No notes yet.</div>`}</div>
    <details class="more"><summary>Add a note (advisor)</summary><div class="inner">
      <input class="input" id="n-who" placeholder="Advisor name" style="margin-bottom:8px"><textarea class="input" id="n-txt" placeholder="Note for the client file"></textarea>
      <button class="btn secondary" id="n-add" style="margin-top:10px">Save note</button></div></details>
    <h2>Data & consent</h2>
    <div class="list">
      <div class="item"><div class="grow"><b>Account Aggregator consent</b><div class="small muted">Monthly refresh · revocable from your AA app</div></div><span class="chip keep">Active</span></div>
      <a class="item" href="#/connect"><div class="grow"><b>Re-link / refresh data</b></div>${ICON.chev}</a></div>
    <details class="more"><summary>Activity log (${audit.length})</summary><div class="inner">
      ${audit.slice().reverse().map(a => `<div class="kv"><span class="k">${esc(a.event.replace(/_/g, " "))}</span><span class="v tiny">${esc((a.ts || a.timestamp || "").slice(0, 16).replace("T", " "))}</span></div>`).join("")}</div></details>
    <details class="more"><summary>Disclaimer</summary><div class="inner small muted">${esc(r.disclaimer)}</div></details>
    <button class="btn danger" id="reset" style="margin-top:12px">Start over</button>
    <p class="tiny" style="text-align:center;margin-top:16px">SecondOpinion · hosted by Your RIA Firm (SEBI RIA INA000000000)</p>`;
  $("#edit").onclick = () => { S.draft = { ...S.draft, ...c }; saveDraft(); editProfileSheet(); };
  $("#n-add").onclick = async () => {
    const advisor = $("#n-who").value.trim(), note = $("#n-txt").value.trim();
    if (!advisor || !note) return toast("Add your name and a note");
    await api(`/api/clients/${S.cid}/notes`, { method: "POST", body: { advisor, note } });
    await loadReport(true); toast("Note saved"); route();
  };
  $("#reset").onclick = () => { sessionStorage.clear(); location.hash = "#/welcome"; location.reload(); };
};

function editProfileSheet() {
  sheet(`<h2 style="margin-top:0">Edit profile</h2>
    <div class="field"><span class="label">Investing style</span><div class="seg">
      ${[["CONSERVATIVE", "Steady"], ["MODERATE", "Balanced"], ["AGGRESSIVE", "Growth"]].map(([v, l]) => `<button data-g="risk_profile" data-v="${v}" ${pressed("risk_profile", v)}>${l}</button>`).join("")}</div></div>
    <div class="field"><span class="label">Tax regime</span><div class="seg">
      <button data-g="tax_regime" data-v="NEW" ${pressed("tax_regime", "NEW")}>New</button><button data-g="tax_regime" data-v="OLD" ${pressed("tax_regime", "OLD")}>Old</button></div></div>
    <div class="field"><span class="label">Dependents</span>${stepper("dependents", 0, 8)}</div>
    ${moneyInput("liabilities", "Loans outstanding")}
    ${moneyInput("existing_term_cover", "Cover outside AA (e.g. employer)")}
    <button class="btn" id="p-save">Save & recalculate</button>`, (s, close) => {
    bindPressGroup(s, "risk_profile"); bindPressGroup(s, "tax_regime"); bindMoney(s);
    bindSteppers(s, { dependents: [0, 8] });
    $("#p-save", s).onclick = async () => {
      await api(`/api/clients/${S.cid}/profile`, { method: "PUT", body: profilePayload() });
      await loadReport(true); close(); toast("Plan updated"); route();
    };
  });
}

// ---------- boot ----------
if ("serviceWorker" in navigator && location.protocol !== "file:") {
  navigator.serviceWorker.register("/sw.js").catch(() => {});
}
route();
