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
const spct = (x, d = 1) => (x == null || isNaN(x)) ? "—" : `${x > 0 ? "+" : ""}${pct(x, d)}`;
const MON = ["Jan", "Feb", "Mar", "Apr", "May", "Jun", "Jul", "Aug", "Sep", "Oct", "Nov", "Dec"];
function dt(s, style = "d m y") {
  if (!s) return "—";
  const [y, m, d] = s.slice(0, 10).split("-").map(Number);
  return style.replace("d", d).replace("m", MON[m - 1]).replace("y", y);
}
const title = s => s ? s[0] + s.slice(1).toLowerCase() : "";
const short = s => s.replace(/ - (Regular|Direct) Growth$/, "");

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
  phone: '<svg viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="1.8"><rect x="7" y="2.5" width="10" height="19" rx="2"/><path d="M11 18h2"/></svg>',
  google: '<svg viewBox="0 0 48 48" width="20" height="20"><path fill="#FFC107" d="M43.6 20.5H42V20H24v8h11.3C33.7 32.7 29.2 36 24 36c-6.6 0-12-5.4-12-12s5.4-12 12-12c3.1 0 5.8 1.2 7.9 3.1l5.7-5.7C34 6.1 29.3 4 24 4 12.9 4 4 12.9 4 24s8.9 20 20 20 20-8.9 20-20c0-1.3-.1-2.4-.4-3.5z"/><path fill="#FF3D00" d="M6.3 14.7l6.6 4.8C14.7 15.1 19 12 24 12c3.1 0 5.8 1.2 7.9 3.1l5.7-5.7C34 6.1 29.3 4 24 4 16.3 4 9.7 8.3 6.3 14.7z"/><path fill="#4CAF50" d="M24 44c5.2 0 9.9-2 13.4-5.2l-6.2-5.2C29.2 35.1 26.7 36 24 36c-5.2 0-9.6-3.3-11.3-8l-6.5 5C9.5 39.6 16.2 44 24 44z"/><path fill="#1976D2" d="M43.6 20.5H42V20H24v8h11.3c-.8 2.2-2.2 4.2-4.1 5.6l6.2 5.2C37 39.2 44 34 44 24c0-1.3-.1-2.4-.4-3.5z"/></svg>',
  apple: '<svg viewBox="0 0 24 24" width="20" height="20" fill="currentColor"><path d="M16.4 12.6c0-2.6 2.1-3.8 2.2-3.9-1.2-1.8-3.1-2-3.7-2-1.6-.2-3.1.9-3.9.9-.8 0-2-.9-3.4-.9-1.7 0-3.3 1-4.2 2.6-1.8 3.1-.5 7.7 1.3 10.2.9 1.2 1.9 2.6 3.2 2.6 1.3-.1 1.8-.8 3.3-.8s2 .8 3.4.8c1.4 0 2.3-1.3 3.1-2.5 1-1.4 1.4-2.8 1.4-2.9-.1 0-2.7-1-2.7-4.1zM13.9 5c.7-.9 1.2-2 1.1-3.2-1 0-2.3.7-3 1.6-.7.8-1.2 2-1.1 3.1 1.1.1 2.3-.6 3-1.5z"/></svg>',
  user: '<svg viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="1.8"><circle cx="12" cy="8" r="4"/><path d="M4 21c0-4 3.6-7 8-7s8 3 8 7"/></svg>',
  list: '<svg viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="1.8" stroke-linecap="round"><path d="M9 6h11M9 12h11M9 18h11"/><path d="M4 6l1 1 2-2M4 12l1 1 2-2M4 18l1 1 2-2"/></svg>',
};

// ---------- API ----------
async function api(path, opts = {}) {
  const r = await fetch(path, { headers: { "Content-Type": "application/json" }, credentials: "same-origin", ...opts,
    body: opts.body ? JSON.stringify(opts.body) : undefined });
  if (!r.ok) {
    const j = await r.json().catch(() => ({}));
    const e = new Error(typeof j.detail === "string" ? j.detail : (j.detail?.[0]?.msg || r.statusText));
    e.status = r.status; throw e;
  }
  return r.json();
}

// ---------- state ----------
const S = { cfg: null, me: undefined, report: null };
async function loadMe(force = false) {
  if (S.me !== undefined && !force) return S.me;
  try { S.me = await api("/api/me"); } catch (e) { if (e.status === 401) S.me = null; else throw e; }
  return S.me;
}
async function loadReport(force = false) {
  if (S.report && !force) return S.report;
  S.report = await api("/api/me/report");
  return S.report;
}
const invalidate = () => { S.report = null; };
const STEP_ROUTE = { mobile: "#/mobile", pan: "#/pan", risk: "#/risk", connect: "#/connect", done: "#/home" };

// ---------- shell ----------
const view = $("#view");
const TABS = [["home", "Home", ICON.home], ["funds", "Funds", ICON.funds], ["switch", "Switch", ICON.swap],
  ["insurance", "Insurance", ICON.shield], ["more", "More", ICON.more]];

function shell({ title: t, back, tab }) {
  $("#title").textContent = t;
  const b = $("#back");
  b.hidden = !back; b.innerHTML = ICON.back; b.onclick = () => (back === true ? history.back() : (location.hash = back));
  $("#ria").hidden = !!back;
  if (S.cfg) $("#ria").textContent = `by ${S.cfg.ria.name}`;
  const tb = $("#tabbar");
  tb.hidden = !tab; view.classList.toggle("no-tabs", !tab);
  if (tab) {
    const locked = S.report?.access?.locked;
    const dot = { insurance: !locked && S.report?.insurance?.exits, home: locked };
    tb.innerHTML = TABS.map(([k, l, ic]) => `<button class="tab" data-k="${k}" ${k === tab ? 'aria-current="page"' : ""}>
      ${ic}<span>${l}</span>${dot[k] ? '<span class="dot"></span>' : ""}</button>`).join("");
    $$(".tab", tb).forEach(x => x.onclick = () => (location.hash = "#/" + x.dataset.k));
  }
  window.scrollTo(0, 0);
}
addEventListener("scroll", () => $("#appbar").classList.toggle("scrolled", scrollY > 4), { passive: true });

function toast(msg) {
  const t = $("#toast"); t.textContent = msg; t.hidden = false;
  clearTimeout(toast.t); toast.t = setTimeout(() => (t.hidden = true), 2800);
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
async function busy(btn, fn) {
  btn.disabled = true;
  try { return await fn(); } catch (e) { toast(e.message); throw e; } finally { btn.disabled = false; }
}

// ---------- router ----------
const ROUTES = {};
const PUBLIC = new Set(["welcome", "signin", "otp"]);
const ONBOARDING = new Set(["mobile", "otp", "pan", "risk", "connect", "fetching"]);
async function route() {
  const [name, arg] = (location.hash.replace(/^#\/?/, "") || "").split("/");
  try {
    S.cfg ||= await api("/api/auth/config");
    const me = await loadMe();
    if (!me) {
      if (!PUBLIC.has(name)) return (location.hash = "#/welcome");
    } else {
      const step = me.next_step;
      if (!name || name === "welcome" || name === "signin") return (location.hash = STEP_ROUTE[step]);
      if (step !== "done" && !ONBOARDING.has(name)) return (location.hash = STEP_ROUTE[step]);
    }
    await (ROUTES[name] || ROUTES.welcome)(arg);
  } catch (e) {
    if (e.status === 401) { S.me = null; invalidate(); return (location.hash = "#/welcome"); }
    if (e.status === 409 && /No data/.test(e.message)) return (location.hash = "#/connect");
    view.innerHTML = `<div class="empty"><h3>Something went wrong</h3><p class="small">${esc(e.message)}</p>
      <button class="btn secondary" onclick="location.reload()">Try again</button></div>`;
    console.error(e);
  }
  view.focus({ preventScroll: true });
}
addEventListener("hashchange", route);
async function afterAuth(me) {
  S.me = me; invalidate();
  location.hash = STEP_ROUTE[me.next_step];
}

// ---------- form helpers (operate on a draft object D) ----------
function pressGroup(root, D, key, parse = v => v) {
  $$(`[data-g="${key}"]`, root).forEach(b => b.onclick = () => {
    $$(`[data-g="${key}"]`, root).forEach(x => x.setAttribute("aria-pressed", x === b));
    D[key] = parse(b.dataset.v);
  });
}
const pressed = (D, k, v) => `aria-pressed="${String(D[k]) === String(v)}"`;
const stepper = (D, key, fmt = v => v) => `<div class="stepper" data-step="${key}"><button type="button" data-d="-1" aria-label="Decrease">−</button>
    <output>${fmt(D[key])}</output><button type="button" data-d="1" aria-label="Increase">+</button></div>`;
function bindSteppers(root, D, specs) {
  $$("[data-step]", root).forEach(el => {
    const k = el.dataset.step, [min, max, fmt] = specs[k];
    $$("button", el).forEach(b => b.onclick = () => {
      D[k] = Math.max(min, Math.min(max, (D[k] || 0) + Number(b.dataset.d)));
      $("output", el).textContent = (fmt || (v => v))(D[k]);
    });
  });
}
const moneyInput = (D, key, label, hint, id = key) => `<div class="field"><label for="f-${id}">${label}</label><div class="input-wrap"><span class="prefix">₹</span>
    <input class="input num" id="f-${id}" inputmode="numeric" data-money="${key}" value="${D[key] ? Math.round(D[key]).toLocaleString("en-IN") : ""}" placeholder="0"></div>
    ${hint ? `<div class="hint">${hint}</div>` : ""}</div>`;
function bindMoney(root, D) {
  $$("[data-money]", root).forEach(inp => inp.oninput = () => {
    const v = Number(inp.value.replace(/[^\d]/g, "")) || 0;
    D[inp.dataset.money] = v;
    inp.value = v ? v.toLocaleString("en-IN") : "";
  });
}
const stepHead = (n, t, sub) => `<div class="progress">${[1, 2, 3].map(i => `<i class="${i <= n ? "on" : ""}"></i>`).join("")}</div>
  <div class="tiny">Step ${n} of 3</div><h1>${t}</h1><p class="muted">${sub}</p>`;
const editing = () => S.me?.next_step === "done";

// ---------- welcome & sign-in ----------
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
    <p class="muted">An unbiased check-up of your mutual funds and life insurance — from a SEBI-registered Investment Adviser who earns no commission.</p>
    <ul class="bullets">
      <li><span class="ic">${ICON.swap}</span><div><b>Stop paying hidden commissions</b><div class="small muted">Move Regular plans to Direct — timed to keep your tax bill low.</div></div></li>
      <li><span class="ic">${ICON.shield}</span><div><b>Fix poor-return insurance</b><div class="small muted">See which endowment / money-back policies to keep, stop or surrender — and when.</div></div></li>
      <li><span class="ic">${ICON.lock}</span><div><b>Pay only if you gain</b><div class="small muted">See what we find for free. Our fee is a share of what you gain, charged after you act.</div></div></li>
    </ul>
    <button class="btn" id="go">Get started</button>
    <button class="btn ghost" id="have">I already have an account</button>
    <div class="trust"><span>SEBI RIA ${esc(S.cfg.ria.reg_no)}</span><span>RBI-licensed AA</span><span>No commissions</span></div>
  </div>`;
  $("#go").onclick = $("#have").onclick = () => (location.hash = "#/signin");
};

function loadScript(src) {
  return new Promise((ok, fail) => {
    if ($(`script[src="${src}"]`)) return ok();
    const s = document.createElement("script"); s.src = src; s.async = true; s.onload = ok; s.onerror = fail;
    document.head.appendChild(s);
  });
}
function notSetUp(provider) {
  sheet(`<h2 style="margin-top:0">${provider} sign-in isn't switched on yet</h2>
    <p class="muted">Your adviser needs to register this app with ${provider} first (a free, one-time setup). Until then, please use your mobile number.</p>
    <button class="btn" id="ok">Use mobile number</button>`, (s, close) => { $("#ok", s).onclick = () => { close(); $("#mobile")?.focus(); }; });
}

ROUTES.signin = () => {
  shell({ title: "Sign in", back: "#/welcome" });
  view.innerHTML = `<h1 style="margin-top:12px">Sign in or create your account</h1>
    <p class="muted">Use your mobile number — it's also how we link your investments securely.</p>
    <div class="field"><label for="mobile">Mobile number</label>
      <div class="input-wrap"><span class="prefix" style="left:14px">+91</span><input class="input num" id="mobile" inputmode="tel" autocomplete="tel-national" maxlength="10" placeholder="98765 43210" style="padding-left:52px"></div></div>
    <button class="btn" id="otp">Get OTP</button>
    <div class="divider"><span>or</span></div>
    <div id="g-slot"></div>
    <button class="btn social" id="g">${ICON.google}Continue with Google</button>
    <button class="btn social apple" id="a">${ICON.apple}Continue with Apple</button>
    <p class="tiny" style="margin-top:16px">By continuing you agree to the Terms and Privacy Policy of ${esc(S.cfg.ria.name)}. We never sell your data.</p>`;
  const m = $("#mobile");
  m.oninput = () => (m.value = m.value.replace(/\D/g, ""));
  $("#otp").onclick = () => sendOtp(m.value, $("#otp"));
  m.onkeydown = e => e.key === "Enter" && sendOtp(m.value, $("#otp"));
  setupGoogle(); setupApple();
};

async function sendOtp(mobile, btn) {
  if (!/^[6-9]\d{9}$/.test(mobile)) return toast("Enter your 10-digit mobile number");
  const r = await busy(btn, () => api("/api/auth/otp/send", { method: "POST", body: { mobile } }));
  sessionStorage.setItem("otp", JSON.stringify({ mobile, demo: r.demo_otp, at: Date.now(), resend: r.resend_in }));
  location.hash = "#/otp";
}

async function setupGoogle() {
  const id = S.cfg.google_client_id;
  if (!id) return ($("#g").onclick = () => notSetUp("Google"));
  $("#g").hidden = true;
  await loadScript("https://accounts.google.com/gsi/client");
  google.accounts.id.initialize({ client_id: id, callback: async resp => {
    try { afterAuth(await api("/api/auth/google", { method: "POST", body: { credential: resp.credential } })); } catch (e) { toast(e.message); }
  } });
  google.accounts.id.renderButton($("#g-slot"), { theme: "outline", size: "large", width: Math.min(400, view.clientWidth - 32), text: "continue_with", shape: "pill" });
}
async function setupApple() {
  const id = S.cfg.apple_client_id;
  if (!id) return ($("#a").onclick = () => notSetUp("Apple"));
  await loadScript("https://appleid.cdn-apple.com/appleauth/static/jsapi/appleid/1/en_US/appleid.auth.js");
  AppleID.auth.init({ clientId: id, scope: "name email", redirectURI: S.cfg.apple_redirect_uri || location.origin + "/", usePopup: true });
  $("#a").onclick = async () => {
    try {
      const d = await AppleID.auth.signIn();
      const n = d.user?.name; const name = n ? `${n.firstName || ""} ${n.lastName || ""}`.trim() : null;
      afterAuth(await api("/api/auth/apple", { method: "POST", body: { id_token: d.authorization.id_token, name } }));
    } catch (e) { if (e?.error !== "popup_closed_by_user") toast(e.message || "Apple sign-in failed"); }
  };
}

ROUTES.otp = () => {
  const o = JSON.parse(sessionStorage.getItem("otp") || "null");
  if (!o) return (location.hash = S.me ? "#/mobile" : "#/signin");
  shell({ title: "Verify", back: S.me ? "#/mobile" : "#/signin" });
  view.innerHTML = `<h1 style="margin-top:12px">Enter the 6-digit code</h1>
    <p class="muted">Sent by SMS to +91 ${o.mobile.slice(0, 5)} ${o.mobile.slice(5)}. <a href="${S.me ? "#/mobile" : "#/signin"}">Change</a></p>
    ${o.demo ? `<div class="note info"><b>Demo mode:</b> no SMS is sent. Your code is <b class="num" style="letter-spacing:.1em">${o.demo}</b></div>` : ""}
    <input class="input otp num" id="code" inputmode="numeric" autocomplete="one-time-code" maxlength="6" placeholder="••••••" aria-label="One-time code">
    <button class="btn" id="verify" style="margin-top:16px">Verify</button>
    <button class="btn ghost" id="resend" disabled></button>`;
  const code = $("#code"), rs = $("#resend");
  code.focus();
  const tick = () => {
    const left = Math.ceil((o.at + o.resend * 1000 - Date.now()) / 1000);
    rs.disabled = left > 0; rs.textContent = left > 0 ? `Resend code in ${left}s` : "Resend code";
    if (left > 0 && location.hash === "#/otp") setTimeout(tick, 1000);
  };
  tick();
  rs.onclick = () => sendOtp(o.mobile, rs);
  const verify = async () => {
    if (code.value.length !== 6) return toast("Enter all 6 digits");
    const me = await busy($("#verify"), () => api("/api/auth/otp/verify", { method: "POST", body: { mobile: o.mobile, otp: code.value } }));
    sessionStorage.removeItem("otp");
    afterAuth(me);
  };
  code.oninput = () => { code.value = code.value.replace(/\D/g, ""); if (code.value.length === 6) verify().catch(() => {}); };
  $("#verify").onclick = () => verify().catch(() => {});
};

// Google / Apple users add a mobile (needed for the Account Aggregator and OTP-based actions).
ROUTES.mobile = () => {
  shell({ title: "Your mobile" });
  view.innerHTML = `<h1 style="margin-top:12px">Add your mobile number</h1>
    <p class="muted">Your investments are linked through the Account Aggregator using your mobile number. We'll verify it with a code.</p>
    <div class="field"><label for="mobile">Mobile number</label>
      <div class="input-wrap"><span class="prefix" style="left:14px">+91</span><input class="input num" id="mobile" inputmode="tel" maxlength="10" placeholder="98765 43210" style="padding-left:52px"></div></div>
    <button class="btn" id="otp">Get OTP</button>`;
  const m = $("#mobile"); m.oninput = () => (m.value = m.value.replace(/\D/g, ""));
  $("#otp").onclick = () => sendOtp(m.value, $("#otp"));
};

// ---------- PAN + credit report ----------
ROUTES.pan = () => {
  const me = S.me, edit = editing();
  shell({ title: edit ? "Refresh from PAN" : "Your details", back: edit ? "#/profile" : null });
  view.innerHTML = `${edit ? "" : stepHead(1, "Just your PAN", "We'll fill in the rest for you — name, age, income and loans.")}
    ${edit ? `<h1 style="margin-top:12px">Refresh your details</h1><p class="muted">Re-fetch your name, age, income estimate and loans from your PAN and credit report.</p>` : ""}
    <div class="field"><label for="pan">PAN</label>
      <input class="input pan num" id="pan" maxlength="10" autocapitalize="characters" autocomplete="off" spellcheck="false" placeholder="ABCPS1234K"></div>
    <label class="check"><input type="checkbox" id="consent"><span>I authorise ${esc(S.cfg.ria.name)} to verify my PAN and fetch my credit report (e.g. CIBIL) to pre-fill my profile. Checking your own report does not lower your credit score.</span></label>
    <button class="btn sticky-cta" id="go">Fetch my details</button>
    <p class="tiny" style="margin-top:12px">${ICON.lock.replace("<svg", '<svg width="12" height="12" style="vertical-align:-2px"')} Your PAN is stored encrypted and shown only as ${me?.kyc?.pan_masked || "ABxxxxx34K"}.</p>`;
  const pan = $("#pan");
  pan.oninput = () => (pan.value = pan.value.toUpperCase().replace(/[^A-Z0-9]/g, ""));
  $("#go").onclick = async () => {
    if (!/^[A-Z]{5}\d{4}[A-Z]$/.test(pan.value)) return toast("PAN has 10 characters, like ABCPS1234K");
    if (!$("#consent").checked) return toast("Please tick the consent box");
    const b = $("#go"); b.innerHTML = `<span class="spin"></span>Fetching from PAN & credit report…`;
    try { S.me = await busy(b, () => api("/api/me/pan", { method: "POST", body: { pan: pan.value, consent: true } })); }
    catch { b.textContent = "Fetch my details"; return; }
    invalidate(); panResult();
  };
};

function panResult() {
  const me = S.me, p = me.profile, b = me.bureau || {}, edit = editing();
  view.innerHTML = `${edit ? "" : stepHead(1, "Is this you?", "Fetched from your PAN and credit report.")}
    <div class="card"><div class="card-row"><span class="avatar">${esc((p.name || "?")[0])}</span><div class="grow">
      <h3>${esc(p.name)}</h3><div class="tiny">PAN ${esc(me.kyc.pan_masked)} · ${p.age} years · born ${dt(p.dob)}</div></div><span class="chip keep">Verified</span></div></div>
    <div class="tiles">
      <div class="tile"><div class="k">Income (estimated)</div><div class="v">${inr(p.annual_income)}</div><div class="s">a year · from credit report</div></div>
      <div class="tile"><div class="k">Loans outstanding</div><div class="v">${inr(p.liabilities)}</div><div class="s">${(p.loans || []).length} accounts</div></div>
    </div>
    ${(p.loans || []).length ? `<div class="list">${p.loans.map(l => `<div class="item"><div class="grow"><b>${esc(l.type)}</b><div class="tiny">${esc(l.lender || "")}${l.emi ? ` · EMI ${inr(l.emi)}` : ""}</div></div><b class="num">${inr(l.outstanding)}</b></div>`).join("")}</div>` : ""}
    ${me.kyc.source === "demo" ? `<p class="tiny">Demo data: real PAN and credit-bureau lookups switch on once a provider is connected.</p>` : ""}
    <div class="note info">We've assumed the <b>new tax regime</b> (${pct(p.slab_rate, 0)} slab on this income). You can change this, your income or loans any time in <b>Profile</b>.</div>
    <button class="btn sticky-cta" id="ok">${edit ? "Done" : "Looks right — continue"}</button>
    <button class="btn ghost" id="fix">Something's wrong? Edit</button>`;
  $("#ok").onclick = () => (location.hash = edit ? "#/profile" : "#/risk");
  $("#fix").onclick = () => editSection(edit ? "personal" : "personal", () => panResult());
}

// ---------- risk profile ----------
const RISK = [["CONSERVATIVE", "Steady", "I'd rather earn less than see big drops. Think PPF / debt funds."],
  ["MODERATE", "Balanced", "Some ups and downs are fine for better long-term growth."],
  ["AGGRESSIVE", "Growth", "I invest for 7+ years and can sit through 30% falls."]];
ROUTES.risk = () => {
  const edit = editing(), D = { risk_profile: S.me.profile.risk_profile || "MODERATE", horizon_years: S.me.profile.horizon_years || 10 };
  shell({ title: edit ? "Investing style" : "Your details", back: edit ? "#/profile" : "#/pan" });
  view.innerHTML = `${edit ? `<h1 style="margin-top:12px">How you invest</h1><p class="muted">This sets the return your money could earn elsewhere — the yardstick for every policy.</p>`
      : stepHead(2, "How you invest", "This sets the return your money could earn elsewhere — the yardstick for every policy.")}
    <div class="field"><span class="label">If not in a policy, your money would be…</span>
    ${RISK.map(([v, t, d]) => `<button class="choice" data-g="risk_profile" data-v="${v}" ${pressed(D, "risk_profile", v)}><span class="radio"></span><span><div class="t">${t}</div><div class="d">${d}</div></span></button>`).join("")}</div>
    <div class="field"><span class="label">Plan for the next</span>${stepper(D, "horizon_years", v => `${v} yrs`)}</div>
    <button class="btn sticky-cta" id="next">${edit ? "Save" : "Continue to link accounts"}</button>`;
  pressGroup(view, D, "risk_profile");
  bindSteppers(view, D, { horizon_years: [3, 30, v => `${v} yrs`] });
  $("#next").onclick = async () => {
    S.me = await busy($("#next"), () => api("/api/me/profile", { method: "PUT", body: D }));
    invalidate();
    if (edit) { toast("Saved — plan recalculated"); location.hash = "#/profile"; } else location.hash = "#/connect";
  };
};

// ---------- Account Aggregator ----------
ROUTES.connect = () => {
  const edit = editing(), mob = S.me.user.mobile;
  shell({ title: edit ? "Linked accounts" : "Link accounts", back: edit ? "#/profile" : "#/risk" });
  view.innerHTML = `${edit ? `<h1 style="margin-top:12px">Refresh your investments</h1>` : stepHead(3, "Link your investments", "One tap. You approve in your Account Aggregator app — we never see passwords.")}
    <div class="card"><div class="card-row"><span class="ic-round">${ICON.phone}</span><div class="grow">
      <div class="tiny">Consent request goes to</div><b class="num">+91 ${mob.slice(0, 5)} ${mob.slice(5)}</b><div class="tiny">AA handle ${esc(mob)}@onemoney</div></div></div></div>
    <div class="card"><h3>What you're sharing</h3>
      <div class="kv"><span class="k">Data</span><span class="v">Mutual funds, Insurance policies</span></div>
      <div class="kv"><span class="k">Purpose</span><span class="v">Investment advice by SEBI RIA</span></div>
      <div class="kv"><span class="k">History</span><span class="v">Since 2000 (for tax cost)</span></div>
      <div class="kv"><span class="k">Refresh</span><span class="v">Once a month</span></div>
      <div class="kv"><span class="k">Kept for</span><span class="v">5 years (SEBI rule)</span></div></div>
    <p class="tiny">You can pause or revoke this consent at any time from your AA app.</p>
    <button class="btn sticky-cta" id="send">Send consent request</button>`;
  $("#send").onclick = async () => {
    const st = await busy($("#send"), () => api("/api/me/consent", { method: "POST" }));
    aaApproveSheet(st.handle, mob);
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
    "Working out your returns and tax", "Projecting each policy year by year", "Building your plan"];
  view.innerHTML = `<h1 style="margin-top:24px">Working on your second opinion…</h1>
    <p class="muted">Takes a few seconds. Your data stays encrypted.</p>
    <ul class="steps-anim">${steps.map(s => `<li><span class="st"></span>${s}</li>`).join("")}</ul>`;
  const lis = $$(".steps-anim li");
  const mark = i => lis.forEach((li, j) => { li.className = j < i ? "done" : j === i ? "active" : ""; if (j < i) li.firstElementChild.innerHTML = ICON.tick; });
  mark(1);
  const f = api("/api/me/fetch", { method: "POST" });
  await sleep(500); mark(2); await f; await sleep(400); mark(3);
  invalidate(); const r = loadReport(true); await loadMe(true);
  await sleep(450); mark(4); await r; await sleep(450); mark(5); await sleep(350); mark(6);
  await sleep(250); location.hash = "#/home";
};

// ---------- fee / unlock ----------
function unlockCard(r, compact = false) {
  const q = r.access.quote;
  return `<div class="lock-card">
    <div class="card-row"><span class="lock-ic">${ICON.lock}</span><div class="grow"><h3>${compact ? "Unlock to see what to do" : "Your step-by-step plan is ready"}</h3>
      <div class="small muted">${compact ? "Dated actions, what to stop and when, and tax-smart timing." : "Exactly which funds to switch and when, which policies to stop and how — dated, tax-aware, in order."}</div></div></div>
    <div class="fee-line"><span>Our fee</span><b class="num">${inr(q.fee)}</b></div>
    <div class="tiny" style="margin-bottom:12px">${pct(q.fee_pct, 0)} of what you gain (${inr(q.savings_base)})${q.capped ? `, capped at ${inr(q.fee_cap)}` : ""}. <b>Nothing to pay now</b> — charged only after every step is done.</div>
    <button class="btn unlock">Unlock my plan</button></div>`;
}
function bindUnlock(r) { $$(".lock-card .unlock").forEach(b => b.onclick = () => unlockSheet(r)); }
function unlockSheet(r) {
  const q = r.access.quote;
  sheet(`<h2 style="margin-top:0">How our fee works</h2>
    <div class="kv"><span class="k">What this plan adds to your wealth</span><span class="v num">${inr(q.savings_base)}</span></div>
    <div class="kv"><span class="k">Our fee (${pct(q.fee_pct, 0)} of that)</span><span class="v num">${inr(q.savings_base * q.fee_pct)}</span></div>
    ${q.capped ? `<div class="kv"><span class="k">Capped at SEBI's fee limit</span><span class="v num">${inr(q.fee_cap)}</span></div>` : ""}
    <div class="kv"><span class="k"><b>You pay</b></span><span class="v num" style="font-size:18px">${inr(q.fee)}</span></div>
    <ul class="why" style="margin:10px 0">
      <li><b>Nothing today.</b> The fee is fixed now and charged only after you've completed every step in your plan.</li>
      <li>If you don't act on the plan, you don't pay.</li>
      <li>We earn no commission from any fund or insurer.</li></ul>
    <label class="check"><input type="checkbox" id="agree"><span>I agree to the fee terms (version ${esc(q.terms_version)}) and the advisory agreement of ${esc(S.cfg.ria.name)}.</span></label>
    <button class="btn" id="go" style="margin-top:8px">Agree & unlock</button>`, (s, close) => {
    $("#go", s).onclick = async () => {
      if (!$("#agree", s).checked) return toast("Please tick to agree");
      await busy($("#go", s), () => api("/api/me/unlock", { method: "POST", body: { accept: true, terms_version: q.terms_version } }));
      close(); invalidate(); await loadMe(true); toast("Unlocked — here's your plan"); location.hash = "#/plan";
    };
  });
}
const isDone = (r, key) => !!r.plan?.actions.find(a => a.key === key)?.done_at;
const doneBtn = (r, key) => r.access.locked || !r.plan?.actions.some(a => a.key === key) ? "" :
  `<button class="done-btn ${isDone(r, key) ? "on" : ""}" data-key="${esc(key)}" aria-pressed="${isDone(r, key)}">${ICON.tick}<span>${isDone(r, key) ? "Done" : "Mark done"}</span></button>`;
function bindDone(r) {
  $$(".done-btn").forEach(b => b.onclick = async e => {
    e.preventDefault(); e.stopPropagation();
    const done = b.getAttribute("aria-pressed") !== "true";
    const out = await busy(b, () => api(`/api/me/actions/${b.dataset.key}`, { method: "PUT", body: { done } }));
    invalidate(); await loadReport(true);
    if (out.fee_status === "DUE" && done) toast("All steps done — well done!"); else toast(done ? "Marked as done" : "Marked as not done");
    route();
  });
}

// ---------- home ----------
ROUTES.home = async () => {
  shell({ title: "Home", tab: "home" }); view.innerHTML = skeleton();
  const r = await loadReport(), me = await loadMe();
  shell({ title: `Hi ${esc((me.profile.name || me.user.display_name || "there").split(" ")[0])}`, tab: "home" });
  const sp = r.switch_plan, ins = r.insurance, pf = r.portfolio, rt = r.returns, locked = r.access.locked;
  const total = r.access.quote.savings_base;
  const plan = r.plan;
  const next = plan ? plan.actions.filter(a => !a.done_at).slice(0, 3) : [];
  const ag = r.access.agreement;
  view.innerHTML = `
    <div class="hero"><div class="label">${locked ? "We found" : "Your plan adds"}</div>
      <div class="big num">${inr(total)}</div>
      <div class="sub">${locked ? "more for you — by fixing fund plans and insurance policies that work against you." : "to your wealth when you complete every step."}</div>
      <div class="hero-split"><div><div class="v num">${inr(sp.horizon_benefit)}</div><div class="k">Funds: over ${sp.horizon_years} years</div></div>
        <div><div class="v num">${inr(ins.extra_wealth)}</div><div class="k">Insurance: by ${dt(ins.extra_wealth_by, "y")}</div></div></div></div>
    ${locked ? `<h2>What we found</h2><div class="list">
      <div class="item"><span class="sev HIGH"></span><div><b>${inr(pf.annual_commission)} a year in hidden commission</b><div class="small muted">${pf.holdings.filter(h => h.plan === "REGULAR").length} of your ${pf.fund_count} funds are Regular plans.</div></div></div>
      ${ins.exits ? `<div class="item"><span class="sev HIGH"></span><div><b>${ins.exits} of ${ins.savings_policies} insurance policies hold you back</b><div class="small muted">They earn less than ${esc(ins.alt_label)} (${pct(ins.alt_return)} after tax). You pay ${inr(ins.savings_premium)} a year into savings policies.</div></div></div>` : ""}
      ${ins.cover_gap > 0 ? `<div class="item"><span class="sev MEDIUM"></span><div><b>Your family is under-protected by ${inr(ins.cover_gap)}</b><div class="small muted">Life cover ${inr(ins.cover_total)} vs ${inr(ins.cover_need)} needed.</div></div></div>` : ""}
      </div>${unlockCard(r)}` : `
    <a class="card tap" href="#/plan"><div class="section-head"><h3>Your plan</h3><span class="small muted">${plan.done} of ${plan.total} done</span></div>
      <div class="bar"><i style="width:${plan.total ? plan.done / plan.total * 100 : 0}%"></i></div>
      ${feeLine(ag, plan)}</a>
    ${next.length ? `<h2>Up next</h2><div class="list">${next.map(actionItem(r)).join("")}</div>` : ""}`}
    <h2>Your money at a glance</h2>
    <div class="tiles">
      <a class="tile tap" href="#/funds"><div class="k">Mutual funds</div><div class="v">${inr(rt.value)}</div><div class="s ${rt.gain >= 0 ? "good" : "bad"}">${rt.gain >= 0 ? "+" : ""}${inr(rt.gain)} · XIRR ${pct(rt.xirr)}</div></a>
      <div class="tile"><div class="k">Health score</div><div class="v ${pf.health_score < 50 ? "bad" : "good"}">${pf.health_score}/100</div><div class="s">${pf.flags.length} issues found</div></div>
      <a class="tile tap" href="#/insurance"><div class="k">Life cover</div><div class="v">${inr(ins.cover_total)}</div><div class="s">Need ${inr(ins.cover_need)}</div></a>
      <div class="tile"><div class="k">Commission paid</div><div class="v bad">${inr(pf.annual_commission)}</div><div class="s">per year, Regular plans</div></div>
    </div>
    ${r.data_warnings.length ? `<details class="more"><summary>Data notes (${r.data_warnings.length})</summary><div class="inner small muted">${r.data_warnings.map(esc).join("<br><br>")}</div></details>` : ""}
    <p class="tiny">Data as of ${dt(r.as_of)} · fetched via Account Aggregator. ${esc(r.disclaimer.split(".")[0])}.</p>`;
  bindUnlock(r); bindDone(r);
};

function feeLine(ag, plan) {
  if (!ag) return "";
  const left = plan.total - plan.done;
  if (ag.status === "PAID") return `<div class="tiny good" style="margin-top:8px">Fee paid — thank you.</div>`;
  if (ag.status === "DUE") return `<div class="small" style="margin-top:8px"><b>All steps done.</b> Our fee of ${inr(ag.fee_amount)} is now due — your adviser will send a payment link.</div>`;
  return `<div class="tiny" style="margin-top:8px">Fee ${inr(ag.fee_amount)} — payable only after all steps are done (${left} left).</div>`;
}
const actionItem = r => a => `<div class="item"><div class="grow"><div class="tiny">${a.area} · ${a.date <= r.as_of ? "Do now" : dt(a.date)}${a.end_date ? ` → ${dt(a.end_date)}` : ""}</div>
  <b class="${a.done_at ? "struck" : ""}">${esc(a.title)}</b><div class="tiny">${a.amount ? `<b>≈ ${inr(a.amount)}${a.key === "term-cover" ? "/yr" : ""}</b> · ` : ""}${esc(a.detail)}</div></div>${doneBtn(r, a.key)}</div>`;

// ---------- plan checklist ----------
ROUTES.plan = async () => {
  shell({ title: "Your plan", back: "#/home" }); view.innerHTML = skeleton();
  const r = await loadReport();
  if (r.access.locked) { view.innerHTML = unlockCard(r); bindUnlock(r); return; }
  const p = r.plan, now = p.actions.filter(a => a.date <= r.as_of), later = p.actions.filter(a => a.date > r.as_of);
  view.innerHTML = `<div class="card"><div class="section-head"><h3>${p.done} of ${p.total} steps done</h3><span class="tiny">${pct(p.total ? p.done / p.total : 0, 0)}</span></div>
      <div class="bar"><i style="width:${p.total ? p.done / p.total * 100 : 0}%"></i></div>${feeLine(r.access.agreement, p)}</div>
    ${now.length ? `<h2>Do now</h2><div class="list">${now.map(actionItem(r)).join("")}</div>` : ""}
    ${later.length ? `<h2>Coming up</h2><div class="list">${later.map(actionItem(r)).join("")}</div>
      <p class="tiny">Some switches are timed for later dates to save tax. We'll remind you; mark each one done after you place it.</p>` : ""}`;
  bindDone(r);
};

// ---------- funds: returns view + issues view ----------
const ACOL = { EQUITY: "#257de0", DEBT: "#f47230", HYBRID: "#18a689", OTHER: "#8a63d2" };
ROUTES.funds = async () => {
  shell({ title: "Your funds", tab: "funds" }); view.innerHTML = skeleton();
  const r = await loadReport(), me = await loadMe();
  // First visit opens on what we found; after that, on returns.
  let mode = me.prefs?.funds_view ? "returns" : "issues";
  if (!me.prefs?.funds_view) api("/api/me/prefs", { method: "PUT", body: { funds_view: "returns" } }).then(p => (S.me.prefs = p)).catch(() => {});
  const render = () => {
    view.innerHTML = `<div class="seg" style="margin:8px 0 14px">
        <button data-m="returns" aria-pressed="${mode === "returns"}">Returns</button><button data-m="issues" aria-pressed="${mode === "issues"}">What we found</button></div>
      ${mode === "returns" ? returnsView(r) : issuesView(r)}`;
    $$("[data-m]").forEach(b => b.onclick = () => { mode = b.dataset.m; render(); });
  };
  render();
};

function returnsView(r) {
  const rt = r.returns, u = rt.unrealised;
  const totalPos = u.st_gain + u.lt_gain || 1;
  return `
    <div class="card"><div class="section-head"><div><div class="tiny">Current value</div><div style="font-size:28px;font-weight:800" class="num">${inr(rt.value)}</div></div>
      <div style="text-align:right"><div class="tiny">XIRR</div><div style="font-size:24px;font-weight:800" class="num ${rt.xirr >= 0 ? "good" : "bad"}">${pct(rt.xirr)}</div></div></div>
      <div class="tiles" style="grid-template-columns:repeat(3,1fr);margin:14px 0 0;gap:6px">
        <div><div class="tiny">Invested</div><b class="num">${inr(rt.invested)}</b></div>
        <div><div class="tiny">Gain</div><b class="num ${rt.gain >= 0 ? "good" : "bad"}">${rt.gain >= 0 ? "+" : ""}${inr(rt.gain)}</b></div>
        <div><div class="tiny">Absolute</div><b class="num ${rt.abs_return >= 0 ? "good" : "bad"}">${spct(rt.abs_return)}</b></div></div>
      <p class="tiny" style="margin:10px 0 0">XIRR is your yearly return, counting when each rupee went in. Invested = cost of units you still hold.</p></div>
    <h2>Capital gains</h2>
    <div class="card">
      <div class="tiny" style="margin-bottom:6px">Unrealised — if you sold today</div>
      <div class="alloc"><div style="width:${u.lt_gain / totalPos * 100}%;background:var(--s1)"></div><div style="width:${u.st_gain / totalPos * 100}%;background:var(--s2)"></div></div>
      <div class="kv"><span class="k"><i class="sw" style="background:var(--s1)"></i>Long-term gains</span><span class="v num good">${inr(u.lt_gain)}</span></div>
      <div class="kv"><span class="k"><i class="sw" style="background:var(--s2)"></i>Short-term / slab-taxed gains</span><span class="v num good">${inr(u.st_gain)}</span></div>
      <div class="kv"><span class="k">Losses <span class="tiny">(can offset gains)</span></span><span class="v num bad">${inr(-rt.harvestable_losses)}</span></div>
      <div class="kv"><span class="k">Tax if you sold everything today</span><span class="v num">${inr(rt.tax_if_sold_today)}</span></div>
    </div>
    <div class="tiles">
      <div class="tile"><div class="k">Booked gains ${esc(rt.this_fy)}</div><div class="v">${inr(rt.realised_this_fy)}</div><div class="s">from redemptions this year</div></div>
      <div class="tile"><div class="k">Tax-free LTCG left</div><div class="v good">${inr(rt.ltcg_exemption_left)}</div><div class="s">of ₹1.25 L this year</div></div>
    </div>
    <h2>Fund by fund</h2>
    ${rt.funds.map(f => {
      const fu = f.unrealised, pos = fu.lt_gain + fu.st_gain;
      return `<div class="card"><div class="card-row"><div class="grow"><h3 class="ellipsis">${esc(short(f.scheme))}</h3>
        <div class="tiny">${esc(f.category)}${f.since ? ` · since ${dt(f.since, "m y")}` : ""}</div></div>
        <div style="text-align:right"><div class="num ${f.xirr >= 0 ? "good" : "bad"}" style="font-weight:800;font-size:17px">${pct(f.xirr)}</div><div class="tiny">XIRR</div></div></div>
        <div class="tiles" style="grid-template-columns:repeat(3,1fr);margin:12px 0 0;gap:6px">
          <div><div class="tiny">Value</div><b class="num">${inr(f.value)}</b></div>
          <div><div class="tiny">Invested</div><b class="num">${inr(f.invested)}</b></div>
          <div><div class="tiny">Gain</div><b class="num ${f.gain >= 0 ? "good" : "bad"}">${f.gain >= 0 ? "+" : ""}${inr(f.gain)}</b></div></div>
        ${pos > 0 ? `<div class="alloc thin"><div style="width:${fu.lt_gain / pos * 100}%;background:var(--s1)"></div><div style="width:${fu.st_gain / pos * 100}%;background:var(--s2)"></div></div>
          <div class="tiny">Long-term ${inr(fu.lt_gain)} · Short-term ${inr(fu.st_gain)}${fu.st_loss + fu.lt_loss > 0 ? ` · Loss ${inr(fu.st_loss + fu.lt_loss)}` : ""}</div>` :
          fu.st_loss + fu.lt_loss > 0 ? `<div class="tiny bad" style="margin-top:8px">Loss of ${inr(fu.st_loss + fu.lt_loss)} — can be booked to cut tax on other gains.</div>` : ""}
        ${f.next_long_term ? `<div class="tiny" style="margin-top:4px">${inr(f.next_long_term.gain)} of gains turns long-term on ${dt(f.next_long_term.date)}.</div>` : ""}
        ${f.realised.length ? `<div class="tiny" style="margin-top:4px">Booked earlier: ${inr(f.realised.reduce((a, x) => a + x.gain, 0))}</div>` : ""}</div>`;
    }).join("")}
    ${rt.realised_by_fy.length ? `<details class="more"><summary>Booked gains by year</summary><div class="inner"><div class="scroll-x"><table class="t">
      <tr><th>Year</th><th>Equity LT</th><th>Equity ST</th><th>Other</th><th>Total</th></tr>
      ${rt.realised_by_fy.map(y => `<tr><td>${y.fy}</td><td>${inr(y.buckets.EQUITY_LTCG || 0)}</td><td>${inr(y.buckets.EQUITY_STCG || 0)}</td><td>${inr((y.buckets.OTHER_LTCG || 0) + (y.buckets.SLAB || 0))}</td><td>${inr(y.total)}</td></tr>`).join("")}
    </table></div></div></details>` : ""}`;
}

function issuesView(r) {
  const pf = r.portfolio, alloc = Object.entries(pf.allocation).filter(([, v]) => v > 0);
  return `
    <div class="card"><div class="section-head"><div><div class="tiny">Total value</div><div style="font-size:28px;font-weight:800" class="num">${inr(pf.total_value)}</div></div>
      <div style="text-align:right"><div class="tiny">Avg. expense ratio</div><div style="font-size:18px;font-weight:700" class="num">${pct(pf.weighted_ter, 2)}</div></div></div>
      <div class="alloc">${alloc.map(([k, v]) => `<div style="width:${v * 100}%;background:${ACOL[k] || "#999"}"></div>`).join("")}</div>
      <div class="legend">${alloc.map(([k, v]) => `<span><i style="background:${ACOL[k] || "#999"}"></i>${title(k)} ${pct(v, 0)}</span>`).join("")}</div>
      <p class="small muted" style="margin:10px 0 0">Effective equity ${pct(pf.effective_equity, 0)} · suitable range for you ${pct(pf.target_equity_band[0], 0)}–${pct(pf.target_equity_band[1], 0)}</p></div>
    <h2>What we found</h2>
    <div class="list">${pf.flags.map(f => `<div class="item"><span class="sev ${f.severity}"></span><div><b>${esc(f.title)}</b>
      <div class="small muted" style="margin-top:2px">${esc(f.detail)}</div></div></div>`).join("")}</div>
    <h2>Holdings</h2>
    ${pf.holdings.map(h => {
      const perf = pf.performance.find(p => p.scheme === h.scheme);
      return `<div class="card"><div class="card-row"><div class="grow"><h3 class="ellipsis">${esc(short(h.scheme))}</h3>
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
}

// ---------- switch ----------
ROUTES.switch = async () => {
  shell({ title: "Switch to Direct", tab: "switch" }); view.innerHTML = skeleton();
  const r = await loadReport(), sp = r.switch_plan;
  const hero = `<div class="hero"><div class="label">Switching saves you</div><div class="big num">${inr(sp.annual_ter_saving)}<span style="font-size:16px;font-weight:600"> / year</span></div>
      <div class="sub">That's ${inr(sp.horizon_benefit)} more in ${sp.horizon_years} years, after paying ${inr(sp.total_tax)} tax on switching.</div></div>`;
  if (r.access.locked) {
    view.innerHTML = `${hero}<div class="note info">A switch is a sale + fresh purchase, so gains are taxed. Your plan staggers ${sp.funds_to_switch} fund switches to use your ₹1.25 L yearly tax-free limit and avoid exit loads.</div>
      ${lockedPreview(4)}${unlockCard(r, true)}`;
    return bindUnlock(r);
  }
  const today = r.as_of;
  const sipItems = sp.holdings.filter(h => h.sip_action).map(h => ({ fund: short(h.scheme), text: h.sip_action, key: `sip:${h.isin}` }));
  const events = [], stays = [];
  sp.holdings.forEach(h => (h.tranches || []).forEach(t =>
    (t.date ? events : stays).push({ ...t, fund: short(h.scheme), key: `switch:${h.isin}:${t.date}` })));
  events.sort((a, b) => a.date.localeCompare(b.date));
  const groups = {};
  events.forEach(e => { const k = e.date <= today ? "Today" : dt(e.date, "m y"); (groups[k] ||= []).push(e); });
  view.innerHTML = `${hero}
    <div class="note info">A switch is a sale + fresh purchase, so gains are taxed. We stagger switches to use your ₹1.25 L yearly tax-free limit, avoid exit loads and short-term tax.</div>
    ${sipItems.length ? `<h2>Do today — no tax</h2><div class="list">${sipItems.map(s => `<div class="item"><div class="small grow"><b>${esc(s.fund)}</b><div class="muted">${esc(s.text)}</div></div>${doneBtn(r, s.key)}</div>`).join("")}</div>` : ""}
    <h2>Switch schedule</h2>
    ${Object.entries(groups).map(([k, evs]) => `<div class="tiny" style="margin:14px 0 8px;font-weight:700;text-transform:uppercase;letter-spacing:.05em">${k}</div>
      <ul class="timeline">${evs.map(e => `<li><span class="node ${isDone(r, e.key) ? "done" : ""}"></span>
        <div class="when">${e.end_date ? `${dt(e.date, "d m")} → ${dt(e.end_date, "d m y")}` : dt(e.date)}</div>
        <div class="what">${esc(e.fund)}</div>
        <div class="card"><div class="section-head"><span class="small">${e.end_date ? `Monthly, ${e.schedule?.length || ""} instalments` : `Switch ${Math.round(e.units).toLocaleString("en-IN")} units`}</span><b class="num">${inr(e.projected_value)}</b></div>
          <div class="small muted" style="margin-top:4px">${esc((e.reasons || [])[0] || "")}</div>
          <div class="section-head" style="margin-top:8px;align-items:center"><span class="tiny">Est. tax ${inr(e.est_tax)}${e.exit_load ? ` · exit load ${inr(e.exit_load)}` : ""}${e.exemption_used ? ` · uses ${inr(e.exemption_used)} tax-free limit` : ""}</span>${doneBtn(r, e.key)}</div></div></li>`).join("")}</ul>`).join("") || `<div class="empty">No switches needed — you're already in Direct plans.</div>`}
    ${stays.length ? `<h2>Keep in Regular — for now</h2><div class="list">${stays.map(t => `<div class="item"><span class="chip neutral">Hold</span><div class="small grow">
      <b>${esc(t.fund)}</b> · ${inr(t.current_value)}<div class="muted">${esc(t.reasons[0] || "")}</div></div></div>`).join("")}</div>` : ""}
    <details class="more"><summary>Tax by financial year</summary><div class="inner"><div class="scroll-x"><table class="t">
      <tr><th>Year</th><th>LT gains</th><th>Tax-free used</th><th>Tax</th></tr>
      ${sp.fy_summary.map(f => `<tr><td>${f.fy}</td><td>${inr(f.gains.EQUITY_LTCG + f.gains.OTHER_LTCG)}</td><td>${inr(f.exemption_used)}</td><td>${inr(f.tax)}</td></tr>`).join("")}
    </table></div></div></details>
    <p class="tiny">${esc(sp.assumptions.note)} Tax rules ${esc(sp.assumptions.tax_rules)}.</p>`;
  bindDone(r);
};
const lockedPreview = n => `<div class="locked-preview" aria-hidden="true">${Array.from({ length: n }, (_, i) =>
  `<div class="lp-row"><i style="width:${40 + (i * 17) % 35}%"></i><i style="width:${20 + (i * 11) % 25}%"></i></div>`).join("")}</div>`;

// ---------- insurance ----------
const VERDICT = { EXIT: ["exit", "Stop"], KEEP: ["keep", "Keep"], BORDERLINE: ["borderline", "Your call"], DO_FIRST: ["first", "Do first"] };
const vchip = v => `<span class="chip ${VERDICT[v]?.[0] || "neutral"}">${VERDICT[v]?.[1] || v}</span>`;
const lockChip = `<span class="chip neutral">${ICON.lock.replace("<svg", '<svg width="12" height="12"')} Locked</span>`;

function compareBars(p) {
  if (p.return_on_remaining == null) return "";
  const a = p.return_on_remaining, b = p.alt_return, max = Math.max(a, b, 0.12);
  return `<div class="compare">
    <div class="row"><span>This policy</span><div class="track"><div class="fill" style="width:${Math.max(0, a) / max * 100}%;background:var(--s2)"></div></div><span class="val">${pct(a)}</span></div>
    <div class="row"><span>Alternative</span><div class="track"><div class="fill" style="width:${b / max * 100}%;background:var(--s1)"></div></div><span class="val">${pct(b)}</span></div></div>`;
}

ROUTES.insurance = async () => {
  shell({ title: "Insurance", tab: "insurance" }); view.innerHTML = skeleton();
  const r = await loadReport(), ins = r.insurance, locked = r.access.locked;
  const savings = ins.policies.filter(p => p.policy_type !== "TERM");
  const term = ins.policies.filter(p => p.policy_type === "TERM");
  const keyOf = t => t.policy_number ? `policy:${t.policy_number}` : "term-cover";
  view.innerHTML = `
    <div class="hero"><div class="label">You put into insurance savings plans</div>
      <div class="big num">${inr(ins.savings_premium)}<span style="font-size:16px;font-weight:600"> / year</span></div>
      <div class="sub">${pct(ins.premium_share_of_income, 0)} of your income, across ${ins.savings_policies} policies. ${ins.exits ? `${ins.exits} of them earn less than ${esc(ins.alt_label)} (${pct(ins.alt_return)} after tax).` : "All of them hold up against the alternative."}</div>
      <div class="hero-split"><div><div class="v num">${inr(ins.premiums_freed)}</div><div class="k">premiums freed / year</div></div>
        <div><div class="v num">${inr(ins.extra_wealth)}</div><div class="k">extra wealth by ${dt(ins.extra_wealth_by, "y")}</div></div></div></div>
    ${locked ? `<h2>What to do, in order</h2>${lockedPreview(3)}${unlockCard(r, true)}` : `
    <h2>What to do, in order</h2>
    <ul class="timeline">${ins.timeline.map(t => `<li><span class="node ${t.verdict} ${isDone(r, keyOf(t)) ? "done" : ""}"></span>
      <div class="when">${t.date <= r.as_of ? "Now" : dt(t.date)}</div>
      <div class="section-head" style="align-items:flex-start;gap:8px"><div>
      ${t.policy_number ? `<a href="#/policy/${encodeURIComponent(t.policy_number)}" style="color:inherit;text-decoration:none"><div class="what">${esc(t.action)}</div><div class="small muted">${esc(t.policy)} ›</div></a>`
        : `<div class="what">${esc(t.action)}</div><div class="small muted">Pure term plan, ≈ ${inr(ins.term_premium)}/yr. ${inr(ins.cover_gap)} gap today.</div>`}</div>${doneBtn(r, keyOf(t))}</div></li>`).join("")}
      ${ins.sip_suggested ? `<li><span class="node"></span><div class="when">Every month</div><div class="what">Start a ${inr(ins.sip_suggested)}/month SIP</div><div class="small muted">With the premiums you no longer pay.</div></li>` : ""}</ul>`}
    <div class="note info">${esc(ins.note)}</div>
    <h2>Your savings policies</h2>
    ${savings.map(p => `<a class="card tap" href="#/policy/${encodeURIComponent(p.policy_number)}">
      <div class="card-row"><div class="grow"><h3 class="ellipsis">${esc(p.plan_name)}</h3><div class="tiny">${esc(p.insurer)} · ${inr(p.annual_premium)}/yr · ${p.premiums_remaining ?? "—"} premiums left</div></div>${locked ? lockChip : vchip(p.verdict)}</div>
      ${locked ? `<div class="small muted" style="margin-top:8px">Paid so far ${inr(p.paid_so_far)} · surrender value ≈ ${inr(p.surrender_value)}</div>` : `
      <div style="font-weight:600;margin-top:10px">${esc(p.headline)}</div>
      ${compareBars(p)}
      ${p.gain_vs_continue > 0 && p.verdict !== "KEEP" ? `<div class="small good" style="margin-top:8px">+${inr(p.gain_vs_continue)} better off than continuing (today's value)</div>` : ""}`}</a>`).join("")}
    ${locked ? "" : `<p class="tiny" style="margin:-4px 0 12px">"This policy" = yearly return on the premiums you still have to pay, versus surrendering today.</p>`}
    ${term.length ? `<h2>Protection</h2>${term.map(p => `<div class="card"><div class="card-row"><div class="grow"><h3>${esc(p.plan_name)}</h3>
      <div class="tiny">${inr(p.sum_assured)} cover · ${inr(p.annual_premium)}/yr · till ${dt(p.maturity_date, "y")}</div></div>${vchip("KEEP")}</div></div>`).join("")}` : ""}
    <div class="tiles"><div class="tile"><div class="k">Cover you need</div><div class="v">${inr(ins.cover_need)}</div></div>
      <div class="tile"><div class="k">Cover you have</div><div class="v ${ins.cover_gap > 0 ? "bad" : "good"}">${inr(ins.cover_total)}</div></div></div>
    <p class="tiny">${esc(ins.bonus_note)}</p>`;
  bindUnlock(r); bindDone(r);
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
  if (r.access.locked) {
    view.innerHTML = `<div class="tiny" style="margin:8px 0 12px">${esc(p.insurer)} · Policy ${esc(p.policy_number)}</div>
      <div class="tiles">
        <div class="tile"><div class="k">Paid so far</div><div class="v">${inr(p.paid_so_far)}</div><div class="s">${p.premiums_paid} premiums</div></div>
        <div class="tile"><div class="k">Premium</div><div class="v">${inr(p.annual_premium)}</div><div class="s">a year · ${p.premiums_remaining ?? "—"} left</div></div>
        <div class="tile"><div class="k">Surrender value</div><div class="v">${inr(p.surrender_value)}</div><div class="s">${p.surrender_value_is_estimate ? "Our estimate" : "Insurer figure"}</div></div>
        <div class="tile"><div class="k">Matures</div><div class="v">${dt(p.maturity_date, "y")}</div><div class="s">${dt(p.maturity_date)}</div></div></div>
      ${unlockCard(r, true)}`;
    return bindUnlock(r);
  }
  const isTrad = !!p.illustration, est = p.surrender_value_is_estimate;
  const strat = (p.strategies || []).slice().sort((a, b) => b.vs_continue - a.vs_continue);
  const cont = p.recommendation === "CONTINUE";
  const key = `policy:${p.policy_number}`;
  view.innerHTML = `
    <div class="verdict ${p.verdict}">${vchip(p.verdict)}<div class="h">${esc(p.headline)}</div>
      ${p.gain_vs_continue > 0 && !cont ? `<div class="gain">≈ <b class="good">${inr(p.gain_vs_continue)}</b> better off than continuing, in today's money.</div>` :
        p.verdict === "KEEP" && p.return_on_remaining != null ? `<div class="gain">From here on it earns ${pct(p.return_on_remaining)} a year — better than the ${pct(p.alt_return)} alternative.</div>` : ""}
      ${p.verdict === "BORDERLINE" ? `<div class="gain">The answer depends on future bonus rates. ${Object.entries(p.scenario_actions || {}).map(([k, v]) => `${k}: ${v.toLowerCase().replace("_", " ")}`).join(" · ")}</div>` : ""}
      ${doneBtn(r, key) ? `<div style="margin-top:10px">${doneBtn(r, key)}</div>` : ""}</div>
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
  bindChart(); bindDone(r);
  $("#enrich")?.addEventListener("click", () => enrichSheet(p));
};

function enrichSheet(p) {
  sheet(`<h2 style="margin-top:0">Add your insurer's figures</h2>
    <p class="small muted">${p.insurer.includes("Life Insurance Corporation") || p.plan_name.startsWith("LIC") ?
      "LIC customer portal → Policy status → Loan / surrender quote. Or ask your branch." : "Insurer's app or website → policy details → surrender value."}</p>
    <div class="field"><label for="e-sv">Surrender value today</label><div class="input-wrap"><span class="prefix">₹</span><input class="input num" id="e-sv" inputmode="numeric" value="${p.surrender_value_is_estimate ? "" : Math.round(p.surrender_value)}" placeholder="from your insurer"></div>
      <div class="hint">Our estimate: ${inr(p.surrender_value, { exact: true })}</div></div>
    <div class="field"><label for="e-vb">Bonus added so far</label><div class="input-wrap"><span class="prefix">₹</span><input class="input num" id="e-vb" inputmode="numeric" placeholder="from the latest bonus statement"></div>
      <div class="hint">Our estimate: ${inr(p.vested_bonus, { exact: true })}</div></div>
    <button class="btn" id="e-save">Recalculate</button>`, (s, close) => {
    $$("input", s).forEach(i => i.oninput = () => { const v = i.value.replace(/\D/g, ""); i.value = v ? Number(v).toLocaleString("en-IN") : ""; });
    $("#e-save", s).onclick = async () => {
      const num = id => Number($(id, s).value.replace(/\D/g, "")) || null;
      const body = { surrender_value: num("#e-sv"), accrued_bonus: num("#e-vb") };
      if (!body.surrender_value && !body.accrued_bonus) return toast("Enter at least one figure");
      await busy($("#e-save", s), () => api(`/api/me/policies/${encodeURIComponent(p.policy_number)}`, { method: "PATCH", body }));
      invalidate(); close(); toast("Updated with your insurer's figures"); route();
    };
  });
}

// ---------- profile (everything from onboarding can be changed here) ----------
ROUTES.profile = async () => {
  shell({ title: "Profile", back: "#/more" });
  const me = await loadMe(true), p = me.profile;
  const row = (sec, k, v, sub) => `<button class="item row-btn" data-sec="${sec}"><div class="grow"><div class="tiny">${k}</div><b>${v}</b>${sub ? `<div class="tiny">${sub}</div>` : ""}</div>${ICON.chev}</button>`;
  view.innerHTML = `
    <div class="card"><div class="card-row"><span class="avatar">${esc((p.name || "?")[0])}</span><div class="grow"><h3>${esc(p.name || "—")}</h3>
      <div class="tiny">${me.kyc ? `PAN ${esc(me.kyc.pan_masked)} · ` : ""}+91 ${esc(me.user.mobile || "—")}${me.user.email ? ` · ${esc(me.user.email)}` : ""}</div></div></div></div>
    <p class="small muted">Tap anything to change it. Your plan recalculates straight away.</p>
    <h2>About you</h2><div class="list">
      ${row("personal", "Name & date of birth", esc(p.name || "—"), p.dob ? `${p.age} years · born ${dt(p.dob)}` : "")}
      ${row("family", "Family & other cover", `${p.dependents} dependents`, `Other term cover ${inr(p.existing_term_cover)}`)}
    </div>
    <h2>Income & tax</h2><div class="list">
      ${row("income", "Annual income", inr(p.annual_income), p.income_source ? `Source: ${esc(p.income_source)}` : "")}
      ${row("income", "Tax regime", p.tax_regime === "NEW" ? "New regime" : "Old regime", `${pct(p.slab_rate, 0)} slab`)}
    </div>
    <h2>Loans</h2><div class="list">
      ${row("loans", "Loans outstanding", inr(p.liabilities), `${(p.loans || []).length} accounts${me.bureau ? ` · credit score ${me.bureau.score}` : ""}`)}
      <a class="item" href="#/pan"><div class="grow"><b>Refresh from PAN & credit report</b><div class="tiny">Updates name, age, income estimate and loans</div></div>${ICON.chev}</a>
    </div>
    <h2>Investing</h2><div class="list">
      <a class="item" href="#/risk"><div class="grow"><div class="tiny">Investing style</div><b>${esc(RISK.find(x => x[0] === p.risk_profile)?.[1] || "—")}</b><div class="tiny">Plan for ${p.horizon_years} years</div></div>${ICON.chev}</a>
      <a class="item" href="#/connect"><div class="grow"><div class="tiny">Linked accounts</div><b>Mutual funds & insurance</b><div class="tiny">${me.fetched_at ? `Last fetched ${dt(me.fetched_at)}` : "Not linked yet"} · tap to refresh</div></div>${ICON.chev}</a>
    </div>`;
  $$(".row-btn").forEach(b => b.onclick = () => editSection(b.dataset.sec, () => route()));
};

function editSection(sec, after) {
  const p = S.me.profile;
  const D = { name: p.name, dob: p.dob, annual_income: p.annual_income, tax_regime: p.tax_regime, dependents: p.dependents,
    existing_term_cover: p.existing_term_cover, loans: (p.loans || []).map(l => ({ ...l })) };
  const body = {
    personal: `<h2 style="margin-top:0">Name & date of birth</h2>
      <div class="field"><label for="e-name">Full name</label><input class="input" id="e-name" value="${esc(D.name || "")}"></div>
      <div class="field"><label for="e-dob">Date of birth</label><input class="input" id="e-dob" type="date" value="${esc(D.dob || "")}"></div>`,
    family: `<h2 style="margin-top:0">Family & other cover</h2>
      <div class="field"><span class="label">People who depend on your income</span>${stepper(D, "dependents")}</div>
      ${moneyInput(D, "existing_term_cover", "Term cover not in your linked accounts", "e.g. group cover from your employer.")}`,
    income: `<h2 style="margin-top:0">Income & tax</h2>
      ${moneyInput(D, "annual_income", "Annual income", p.income_source === "credit bureau estimate" ? "Estimated from your credit report. Change it if it's off." : "")}
      <div class="field"><span class="label">Tax regime</span><div class="seg">
        <button data-g="tax_regime" data-v="NEW" ${pressed(D, "tax_regime", "NEW")}>New regime</button>
        <button data-g="tax_regime" data-v="OLD" ${pressed(D, "tax_regime", "OLD")}>Old regime</button></div>
        <div class="hint">Most people are on the new regime. Old regime: stopping a policy early can reverse the 80C deduction you claimed.</div></div>`,
    loans: `<h2 style="margin-top:0">Loans</h2><p class="small muted">From your credit report. Correct any amount, or remove loans you've closed.</p>
      <div id="loans"></div><button class="btn ghost" id="add-loan">+ Add a loan</button>`,
  }[sec];
  sheet(`${body}<button class="btn" id="save" style="margin-top:8px">Save & recalculate</button>`, (s, close) => {
    pressGroup(s, D, "tax_regime"); bindMoney(s, D); bindSteppers(s, D, { dependents: [0, 12] });
    const drawLoans = () => {
      const box = $("#loans", s); if (!box) return;
      box.innerHTML = D.loans.map((l, i) => `<div class="loan-row"><input class="input" data-i="${i}" data-f="type" value="${esc(l.type)}" aria-label="Loan type">
        <div class="input-wrap"><span class="prefix">₹</span><input class="input num" data-i="${i}" data-f="outstanding" inputmode="numeric" value="${Math.round(l.outstanding || 0).toLocaleString("en-IN")}" aria-label="Outstanding"></div>
        <button class="icon-btn" data-del="${i}" aria-label="Remove">✕</button></div>`).join("") || `<p class="tiny">No loans.</p>`;
      $$("[data-f]", box).forEach(inp => inp.oninput = () => {
        const l = D.loans[+inp.dataset.i];
        if (inp.dataset.f === "type") l.type = inp.value;
        else { const v = Number(inp.value.replace(/\D/g, "")) || 0; l.outstanding = v; inp.value = v ? v.toLocaleString("en-IN") : ""; }
      });
      $$("[data-del]", box).forEach(b => b.onclick = () => { D.loans.splice(+b.dataset.del, 1); drawLoans(); });
    };
    drawLoans();
    $("#add-loan", s)?.addEventListener("click", () => { D.loans.push({ type: "Loan", outstanding: 0, emi: 0 }); drawLoans(); });
    $("#save", s).onclick = async () => {
      const out = { personal: () => ({ name: $("#e-name", s).value.trim(), dob: $("#e-dob", s).value || null }),
        family: () => ({ dependents: D.dependents, existing_term_cover: D.existing_term_cover || 0 }),
        income: () => ({ annual_income: D.annual_income || 0, tax_regime: D.tax_regime }),
        loans: () => ({ loans: D.loans.map(l => ({ type: l.type || "Loan", lender: l.lender || null, outstanding: l.outstanding || 0, emi: l.emi || 0 })) }) }[sec]();
      S.me = await busy($("#save", s), () => api("/api/me/profile", { method: "PUT", body: out }));
      invalidate(); close(); toast("Saved — plan recalculated"); after?.();
    };
  });
}

// ---------- more ----------
ROUTES.more = async () => {
  shell({ title: "More", tab: "more" }); view.innerHTML = skeleton();
  const r = await loadReport(), me = await loadMe();
  const audit = await api("/api/me/audit");
  const ag = r.access.agreement;
  view.innerHTML = `
    <div class="list" style="margin-top:8px">
      <a class="item" href="#/profile"><span class="ic-round">${ICON.user}</span><div class="grow"><b>Profile</b><div class="tiny">Personal details, income & tax, loans, investing style</div></div>${ICON.chev}</a>
      <a class="item" href="#/plan"><span class="ic-round">${ICON.list}</span><div class="grow"><b>Your plan</b><div class="tiny">${r.plan ? `${r.plan.done} of ${r.plan.total} steps done` : "Locked"}</div></div>${ICON.chev}</a>
    </div>
    ${ag ? `<h2>Fee</h2><div class="card"><div class="kv"><span class="k">Agreed fee</span><span class="v num">${inr(ag.fee_amount)}</span></div>
      <div class="kv"><span class="k">Status</span><span class="v">${{ ACCEPTED: "Payable after all steps are done", DUE: "Due now", PAID: "Paid" }[ag.status] || ag.status}</span></div>
      <div class="kv"><span class="k">Agreed on</span><span class="v">${dt(ag.accepted_at)}</span></div></div>` : ""}
    <h2>Adviser notes</h2>
    <div class="list">${r.advisor_notes.length ? r.advisor_notes.map(n => `<div class="item"><div><b>${esc(n.advisor)}</b><div class="small muted">${esc(n.note)}</div></div></div>`).join("") : `<div class="item small muted">No notes yet.</div>`}</div>
    <h2>Data & consent</h2>
    <div class="list">
      <div class="item"><div class="grow"><b>Account Aggregator consent</b><div class="small muted">Monthly refresh · revocable from your AA app</div></div><span class="chip keep">Active</span></div>
      <a class="item" href="#/connect"><div class="grow"><b>Refresh my data</b></div>${ICON.chev}</a></div>
    <details class="more"><summary>Activity log (${audit.length})</summary><div class="inner">
      ${audit.slice().reverse().map(a => `<div class="kv"><span class="k">${esc(a.event.replace(/_/g, " "))}</span><span class="v tiny">${esc((a.ts || "").slice(0, 16).replace("T", " "))}</span></div>`).join("")}</div></details>
    <details class="more"><summary>Disclaimer</summary><div class="inner small muted">${esc(r.disclaimer)}</div></details>
    <button class="btn danger" id="out" style="margin-top:12px">Sign out</button>
    <p class="tiny" style="text-align:center;margin-top:16px">SecondOpinion · ${esc(S.cfg.ria.name)} (SEBI RIA ${esc(S.cfg.ria.reg_no)})<br>Signed in as ${esc(me.user.mobile ? "+91 " + me.user.mobile : me.user.email || "")}</p>`;
  $("#out").onclick = async () => { await api("/api/auth/logout", { method: "POST" }); S.me = null; invalidate(); location.hash = "#/welcome"; };
};

// ---------- boot ----------
if ("serviceWorker" in navigator && location.protocol !== "file:") {
  navigator.serviceWorker.register("/sw.js").catch(() => {});
}
route();
