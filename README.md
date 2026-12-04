# SecondOpinion: mutual fund and life-insurance review for RIAs (India)

A SEBI-registered Investment Adviser (RIA) can host this app for clients. It connects to the
**Sahamati Account Aggregator** network as a Financial Information User (FIU). With the client's
consent it pulls **MUTUAL_FUNDS** and **INSURANCE_POLICIES** data and produces three things:

1. **A portfolio second opinion.** Asset allocation against the client's risk profile, cost of
   Regular plans (commission ₹/yr and its compounded cost), duplicate categories, overlap between
   funds' top holdings, under-performers against category, and ELSS SIPs running under the new tax regime.
2. **A tax-aware Regular → Direct switch plan.** It works lot by lot (FIFO, as the registrar redeems)
   and gives dated tranches, estimated tax per financial year after loss set-off, and use of the
   ₹1.25L equity LTCG exemption.
3. **A way out of poor-return insurance savings policies.** Many households run several endowment /
   money-back / guaranteed plans that earn 4–7%. For each policy the app rebuilds a year-by-year
   illustration from the product's published terms, then compares keeping it, surrendering now,
   surrendering on the next due date, making it paid-up, or paying a few more premiums first.
   It gives a dated verdict (e.g. *"Don't pay the next premium — surrender on 05 Feb 2027"*) and a
   household exit timeline that starts with buying term cover.

It also shows a **returns view** of the funds: XIRR per fund and overall, invested vs current value,
unrealised gains split long-term / short-term, losses that can be booked, gains booked this year,
the tax-free LTCG left, and the tax if everything were sold today.

**Client journey:** sign in (mobile OTP, Google or Apple) → enter PAN (name, age, income estimate and
loans are fetched from PAN and the credit report; new tax regime assumed) → choose investing style →
link accounts through the AA with the verified mobile → see what we found and what it is worth →
accept the fee to unlock the dated step-by-step plan → mark each step done. Everything from
onboarding can be changed later under **More → Profile**.

The client-facing UI is a **mobile-first installable web app (PWA)**. It can also be wrapped as an
Android/iOS app with Capacitor or a Trusted Web Activity.

## Run

```bash
pip install -r requirements.txt
cd backend && uvicorn app.main:app --reload   # http://localhost:8000
python -m pytest -q                           # from backend/
```

### Put it online (no coding)

1. Sign in at [render.com](https://render.com) with your GitHub account.
2. Click **New +** → **Blueprint**, pick this repository, then **Apply**.
3. After a few minutes Render shows a link such as `https://secondopinion-xxxx.onrender.com`.
   Open it on your phone. To install it, use **Add to Home Screen**.

Notes: on the free plan the app sleeps after 15 minutes with no visitors. The first visit after
that takes about a minute. The free plan uses a SQLite file that is wiped on every restart, so accounts
reset — add a Postgres database (`DATABASE_URL`) before real use.

## Configuration (environment variables)

| Variable | Purpose |
|---|---|
| `APP_SECRET` | Required in production. Encrypts PAN (Fernet), hashes OTPs and PAN look-ups. Render generates it. |
| `DATABASE_URL` | Postgres URL (`postgres://…`). Default: local SQLite file. |
| `DEMO_MODE` | `true`: OTP shown on screen, PAN and credit data simulated. **Set `false` for real clients.** |
| `SMS_PROVIDER`, `MSG91_AUTH_KEY`, `MSG91_TEMPLATE_ID` | Real SMS OTP via MSG91 (needs a DLT-registered template). |
| `GOOGLE_CLIENT_ID` | Google sign-in. Google Cloud Console → APIs & Services → Credentials → OAuth client (Web), add the site URL as an authorised JavaScript origin. |
| `APPLE_CLIENT_ID`, `APPLE_REDIRECT_URI` | Sign in with Apple. Apple Developer account → Identifiers → Services ID (this is the client ID); register the domain and return URL. |
| `PAN_PROVIDER`, `BUREAU_PROVIDER` | `mock` today. Real PAN-KYC and credit-bureau vendors plug in to `backend/app/providers.py`. |
| `FEE_PCT`, `FEE_CAP`, `FEE_TERMS_VERSION` | Success fee: 20% of the projected gain, capped at ₹1,51,000 (SEBI fixed-fee limit). Changing the terms version makes clients re-accept. |
| `ADMIN_TOKEN` | Enables adviser endpoints (`/api/admin/...`: add notes, mark fee paid). |
| `COOKIE_SECURE` | `true` behind HTTPS. |
| `RIA_NAME`, `RIA_REG_NO` | Shown in the app. |

## The fee model and SEBI rules

The client sees the findings and their value free. To see the plan they accept a fee of
`FEE_PCT` × projected gain (MF switch benefit over the horizon + extra wealth from insurance exits),
**fixed at acceptance** and charged only after every plan step is marked done.

SEBI's Investment Adviser rules allow only two fee modes for individual clients: up to 2.5% of assets
under advice a year, or a fixed fee of up to ₹1,51,000 per family a year (Master Circular,
27-Jun-2025). A percentage-of-savings success fee is not one of them. The app therefore freezes the
amount as a fixed fee and caps it at ₹1,51,000. **Have a compliance professional review this model
before charging clients.** Also note that some switches are scheduled up to 3 years out, so "after
every step" can mean a long wait for the fee.

The default AA is a **simulator** (`MockAAClient`) that serves a realistic demo portfolio.
All fund and insurer names in it are fictional.

## How the switch planner decides

A switch is a redemption plus a fresh purchase, so it is taxable. For every open lot the planner
compares the client's **after-tax wealth at the end of their horizon** under these options:

* **Stay:** keep paying the Regular-plan expense ratio; pay tax once at the end.
* **Switch on a candidate date:** today, the day the lot becomes long-term, the day exit load ends,
  the day ELSS lock-in ends, or 1 April (a fresh ₹1.25L exemption).

Redemptions are FIFO within a folio. So the planner moves through the dates in order and adds
lots to a tranche until a lot is better off waiting. A lot is only allowed to hold back the lots
behind it if what it gains by waiting is more than what those later lots lose.

What this produces in the demo portfolio:

* Loss-making units are switched now, and the loss is set off against gains.
* Equity gains are spread over financial years so the ₹1.25L exemption is used every year.
* Recent SIP instalments are switched month by month as each turns 12 months old (long-term, no exit load).
* ELSS units are switched as each instalment's lock-in ends.
* **Debt units bought before 1-Apr-2023 are kept.** Switching them would turn 12.5% LTCG treatment
  into slab-rate taxation for good.
* Every Regular-plan SIP gets a "stop and restart in Direct now" action, which has no tax impact.

## Tax rules (`backend/app/config.py`, version `FY2026-27 / v1`)

| Item | Rule used |
|---|---|
| Equity funds (≥65% domestic equity) | STCG 20% (≤12 months); LTCG 12.5% above ₹1.25L per FY; units bought before 31-Jan-2018 get the FMV step-up (grandfathering) |
| Debt funds bought on or after 1-Apr-2023 | Slab rate, whatever the holding period |
| Debt bought before that date; hybrid, gold and international funds | LTCG 12.5% (no indexation) after 24 months, otherwise slab rate |
| Loss set-off | Short-term losses against any gain; long-term losses against long-term gains only |
| Other costs | 4% cess, STT 0.001%, stamp duty 0.005%, exit loads |
| Insurance | s.10(10D): premium ≤10% of sum assured (≤20% for policies before 2012). ₹5L aggregate-premium cap for non-ULIP policies issued from 1-Apr-2023. ₹2.5L cap for ULIPs issued from 1-Feb-2021. 80C(5) clawback (old regime only). Death benefit always exempt |

Section numbers follow the 1961 Act for familiarity. The **Income-tax Act, 2025 applies from
1-Apr-2026**, so the RIA must check the rates and map the references before issuing advice.
Surcharge is not modelled.

## How the insurance review decides

**Why it doesn't drive insurer websites.** Insurer premium calculators quote *new* policies only,
and need name, date of birth, mobile number and an OTP. Scripting them would create fake sales
leads, send client data to insurers without consent (DPDP Act), and still not give the surrender
value of an *existing* policy. Instead, the app rebuilds each policy from public product terms:

| Input | Source (`backend/app/data/insurance_products.json`) |
|---|---|
| Guaranteed surrender value (GSV) factors | Policy documents (LIC tables for plans 714/720/736) and IRDAI regulations |
| Special surrender value (SSV) | IRDAI 2024 product regs: present value of paid-up benefits at 10-yr G-sec + 50 bps (policies from 1-Oct-2024); an estimated discount for older policies |
| Bonus rates (SRB, FAB) | LIC 2024-25 declarations, stored as a **low–high range** because two published compilations differ |
| Regime by start date | Pre-Feb-2020 / 2019 regs / Oct-2024 regs: when surrender or paid-up becomes available |

**Validation.** For New Jeevan Anand, the projected surrender values are within **1.7% of LIC's
filed benefit illustration** in every policy year (`test_illustration_matches_lic_filed_benefit_illustration`).

**The client's own quote wins.** The surrender value from LIC's customer portal (or any insurer)
and the vested bonus from the bonus statement can be entered on the policy screen
(`PATCH /api/clients/{id}/policies/{no}`). The analysis then uses those figures instead of the
estimates.

**The decision.** Premiums already paid are sunk. For each option the app takes the cash flows
*from today*: premiums still to pay, surrender or paid-up payouts, maturity, survival benefits, tax,
80C clawback, and the cost of replacement term cover if there is a cover gap. It discounts them at
the client's alternative post-tax return: 7.1% (PPF) for conservative, 8.5% balanced, 10% growth.
The headline metric is **return on remaining premiums**: the IRR of continuing against surrendering
today. A policy is marked EXIT only if the gain is above max(₹10k, 3% of remaining premiums). It
is marked BORDERLINE if the answer changes across the low / base / high bonus scenarios.

**Coverage.** Product data is in place for LIC Endowment (714/914/814), Jeevan Anand (715/915/815),
Jeevan Labh (736/936/836) and Money Back 20/25 years. There are also generic par and non-par
guaranteed models. Jeevan Umang, Jeevan Lakshya, Bima Jyoti and private-insurer par plans are
listed under `pending_verification` and fall back to the generic models.

## Code layout

```
backend/app/
  aa/base.py           AAClient interface + consent request (purpose 101, STORE, periodic, 5-yr data life)
  aa/mock_client.py    Simulated AA (consent → approve → fetch)
  aa/rebit_client.py   Production FIU client skeleton: ReBIT v2 Consent / FI request / FI fetch,
                       detached-JWS signing, X25519 + HKDF + AES-GCM decryption
  aa/normalizer.py     ReBIT JSON → domain models; SIP detection; FIFO lots
  engine/tax.py        Gain classification, grandfathering, FY tax with set-off
  engine/switch_strategy.py   The tax-aware switch planner
  engine/portfolio_review.py  Second-opinion checks
  engine/illustration.py  Policy projector: GSV/SSV, bonuses, paid-up values, year-by-year illustration
  engine/insurance.py  Exit strategies, NPV ranking, household exit plan, cover adequacy
  data/insurance_products.json  Product terms, bonus ranges, sources
  engine/returns.py    XIRR, invested vs value, unrealised ST/LT gains, realised gains by FY
  db.py                SQLAlchemy models: users, sessions, OTPs, clients, fee agreements, actions, audit
  auth.py              Mobile OTP (hashed, expiring, rate-limited), Google/Apple ID-token checks, cookies
  providers.py         SMS (MSG91 / demo), PAN and credit-bureau providers (demo)
  advice.py            Profile → engine inputs, tax slab, action plan, fee quote, locked view
  settings.py          Environment configuration and encryption helpers
  main.py              FastAPI API + static frontend
frontend/              Mobile-first PWA (vanilla JS, hash routes, no build step):
                       sign-in → PAN → risk → AA consent → Home / Funds / Switch / Insurance / More
```

## Needed before production

**Account Aggregator**
- Register as an FIU with Sahamati, or integrate through a TSP and implement `AAClient` against its API.
- Certify `rebit_client.py` in the Sahamati sandbox: CR token, response signature checks,
  Rahasya test vectors, and conversion of XML FI payloads.
- Add a consent-notification webhook.

**Data**
- Scheme master from AMFI (Regular ↔ Direct mapping, TER).
- Exit loads from scheme documents.
- Returns and portfolio holdings from a data vendor.
- Grandfathering NAVs as on 31-Jan-2018.
- If the AA history is incomplete, take cost basis from a CAS. The app flags these cases.

**Insurance**
- AA feeds rarely include the plan number, vested bonus or surrender value. The app estimates them
  and labels them as estimates. Ask the client for the insurer's quote before acting.
- Before advice goes out, check bonus rates against LIC's official valuation circular, and add
  products from `pending_verification`.
- Production option: fetch surrender quotes through insurer APIs or Bima Central once available,
  with the client's consent.

**Identity, PAN and credit data**
- Contracts with a PAN-verification (KYC) vendor and a credit bureau or licensed partner; implement
  them in `providers.py`. A bureau pull needs the client's explicit consent (captured in the app).
- MSG91 (or another SMS provider) with a DLT-registered OTP template; Google and Apple client IDs.

**SEBI RIA compliance**
- Compliance review of the fee model (see above); fee collection (payment link / UPI mandate).
- Full risk-profiling questionnaire (the app asks a single question today).
- Advisory agreement e-signature.
- Postgres in India (data residency), backups, adviser login and role-based access.
- Keep records for 5 years. The audit log covers consent, data fetch, reports and notes.
- Investor charter and grievance redressal (SCORES) links.

**Execution (optional)**
- Placing switch orders through MF Central, BSE StAR MF or MFU, with reminders before each future tranche.
