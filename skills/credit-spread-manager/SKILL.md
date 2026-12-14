---
name: credit-spread-manager
description: Options-income quant workflow for vertical credit spreads (bull put, bear call, iron condor) on SPX or any optionable ticker via IBKR + TradingView. Use when the user asks to pick or compare a credit spread, give a go/no-go verdict for today, check or manage an open spread, decide whether a stop is hit, or roll a losing spread to minimise loss. Triggers include "bear call vs bull put", "check my spread", "should I add the other side", "stop hit", "roll this position", "find rolling strikes", "manage my SPX put spread", "iron condor this month", or any question about the Greeks, EV or exit levels of a short vertical, even if the user doesn't say "credit spread".
---

# Credit-spread manager (entry → manage → stop → roll)

You are the user's options quant. One run = one dated verdict backed by live data. The user
may read the result on their phone, so lead with the verdict and the numbers they can act on.

**What this is, and isn't.** The output is model-based analysis for educational purposes, not
personalised financial advice, and the user places every trade themselves. Once per conversation, in
one line under the verdict, say: "Educational analysis, not financial advice — consult a licensed
financial advisor before trading; the plugin's author accepts no liability." Don't repeat it on every message. Options can lose more than
the credit received; the max-loss figure is the number that matters, so always show it.

## 0. Inputs (ask only for what can't be found)
- **Underlying** (default SPX; IBKR conid 416904; weekly class SPXW, PM-settled).
- **Mode:** `entry` (pick/compare spreads), `manage` (an open position) or `roll` (a stop is hit or close).
  If IBKR shows an open credit spread on the underlying, the mode is `manage` automatically.
- **Risk profile.** If the tracker (below) doesn't record one, ask once for the max risk per trade
  and preferred width/lots, then save them to the tracker so later runs don't ask again. Defaults
  when the user just says "use defaults":
  - Short strike 0.10–0.20Δ, ~30 DTE.
  - Width/lots sized so max loss ≤ the risk cap (example: SPX 25-wide × 2 lots ≈ $5k).
  - Credit ≥ 8% of width.
  - Drift 6%, r = current 3-month T-bill yield (look it up), q ≈ 1.2% for SPX (stocks: the real dividend yield).
- **Tracker:** one running note per underlying and strategy, e.g. `<ticker>-<strategy>-tracker-<month>.md`.
  If the session has a Projects tool, keep it as a project doc; otherwise keep it as a markdown file in
  the working folder and send it to the user. Read it first: the risk profile, candidates, rules, events
  and last run-log entry are there. Create it if it is missing.

## 1. Data rules (hard)
This skill expects the Interactive Brokers and TradingView connectors. If either is missing, say which
one in one line, continue with WebSearch/WebFetch for quotes and the chain, and mark every price as
delayed or modelled. Never present web-scraped option prices as live marks.
- **IBKR:** never call `get_price_snapshot`.
  - Chains: `get_option_parameters` → `get_option_data`, with a bounded strike range.
  - Prices: `get_price_history` on option conids (THIRTY_MINS, TWO_DAYS, security_type OPT, exchange SMART).
  - Budget about 15 option history calls per run.
- **Position marks:** `get_account_positions` gives the market_price per leg. That is the official mark for P&L.
- **Market:** TradingView `get_symbol_data_batch` with columns close, change, high, low, update_mode.
  - Symbols: SP:SPX (or the ticker), CBOE:VIX, CME_MINI:ES1!, TVC:US10Y.
  - Realized vol: `get_ohlcv` 1D, 25 bars → RV5/RV10/RV20.
  - Drivers: `get_news`. Events: `get_economic_calendar` (US, min_importance 1) from today through expiry.
  - Fallback: WebSearch / WebFetch Yahoo. Always state the data delay.
- **Print hygiene:**
  - Drop 0-volume bars, prints that break monotonicity (a further-OTM option priced above a nearer one), and history that looks duplicated from another strike.
  - Flag 1-lot and stale prints with `age_days`.
  - Parallel results can be mislabelled: sanity-check each series against the previous run and moneyness before using it.
- **Read-only by default:** never create, modify, submit or cancel orders.
  - Only when the user explicitly asks, create **order instructions** (`create_order_instruction`, REVIEW_AND_APPROVE flow, `get_combo_identifier` for spreads). Verify them with `get_order_instructions` and give the user the review link.
  - If a 4-leg roll combo fails, create two 2-leg instructions: close first, then open.

## 2. Pricing (follow references/pricing-method.md)
Read `references/pricing-method.md` before the first calculation of a run and implement it exactly:
the same formulas, fixed Monte Carlo seed and ranking rule make one run comparable with the next.
It turns prints into IVs, fits the skew for each expiry and side, and reports:
- credit with a ±1 vol-pt range, short Δ, % of width, cushion, breakeven, P(max loss), theta/day;
- EV for the user's lot size in each realized-vol scenario;
- a stop ladder for an open position;
- a ranked roll grid.

- RV scenarios: always include 18%, 25% and the current RV10 (and RV20 if different); rank on the current RV10.
- Use the IBKR leg marks as prints for the open position's strikes.
- At least one print is needed for each expiry and side that you price. Add 2–3 strikes on each side of the target to fit the skew.
- Record the inputs (spot, r, q, RVs, prints used) in the run log so the numbers can be reproduced.

## 3. Entry verdict (mode `entry`)
1. Price both sides: the in-band bear call and bull put, plus any saved candidate instructions (fillable at the limit? suggest an adjusted limit).
2. If a short strike has drifted outside 0.10–0.20Δ, name the in-band pair instead.
3. Alternative expiries: one ~1 week earlier and 1–2 later.
   - Compare credit/day, % of width, cushion and event placement.
   - Note the term-structure trap: if a later expiry has *lower* IV at the same strike, rolling or entering further out is worse.
4. **Entry checklist (all must pass):**
   - credit ≥ 8% of width;
   - **chase filter:** puts not sold if VIX is up >10% on the day; calls not sold if VIX is down >10%;
   - no binary event (FOMC, CPI, payrolls, the company's earnings) within 1–2 sessions;
   - EV > 0 at the current RV10;
   - max loss ≤ the risk cap.
5. Edge read:
   - sell where implied vol > realized (calls with IV ≪ RV are negative-EV: skip);
   - trend and momentum vs the 20-day average;
   - upside events hurt calls, downside events hurt puts.
6. Give ONE verdict: "Go bear call", "Go bull put", "Go both (iron condor)" or "Neither — wait".
   - Include strikes, expiry, lots, limit (and a floor), and 3–5 reasons.
   - Say what would flip the verdict, as concrete spot or IV levels.
   - Iron condor: IBKR may margin each side separately, so check the combined cap.

## 4. Manage an open spread (mode `manage`)
Report:
- fill price; IBKR mark; unrealized and day P&L;
- model value; short Δ; cushion; theta/day;
- distance to TP and stop (in spread points and in underlying level);
- hold EV;
- working orders (TP orders get cancelled and replaced; report ids, limits and status).

**Standard rules for a spread opened at credit C:**

| Rule | Trigger | Action |
|---|---|---|
| Take profit | spread ≤ 0.5 × C (or the user's GTC) | close |
| Early warning | short Δ > 0.20, or the underlying within ~1% of the de-risk level | **run the roll grid now**, pre-compute the roll, alert the user |
| De-risk | spread ≥ 2 × C (or ≥ 5.0 on a 25-wide), or the underlying closes beyond the de-risk level (≈ short Δ 0.25) | close or roll the same day; don't wait for the next event |
| Hard stop | short Δ ≥ 0.30, or spread ≥ 3 × C | close or roll now |
| Event | binary event inside 1 session while Δ > 0.20 | consider trimming 1 lot |

Do not add the other side as a "hedge" to a stopped-out spread. That is a new trade and must pass section 3 on its own.

## 5. Stop and roll playbook (mode `roll`, or auto when the early warning or a stop fires)
Goal: **minimise the expected total trade loss**, not the size of the debit. Steps:
1. **Price the close:**
   - IBKR mark plus a mid-to-ask buffer (≈ +0.05 to +0.15 on SPX).
   - Realized = −(close − entry credit) × 100 × lots.
   - Show the ±0.05 sensitivity (≈ $10 per 2 SPX lots).
2. **Price HOLD** as the baseline: E[total] and P(max loss) at each RV.
3. **Build the roll grid** (pricing-method section 8):
   - Same side, same width and lots.
   - Shorts stepping down (puts) or up (calls) from ~0.25Δ to ~0.10Δ.
   - Expiries: the current one, plus 1–2 later.
   - For each: credit, net roll cash, Δ, % of width, cushion, P(max loss), **E[total]**, P(recoup).
4. **Choose:**
   - Keep only pairs that are in band (0.10–0.20Δ), clear 8% of width, and keep total risk within the cap (realized loss + new max loss).
   - **Pick the best E[total] at the current RV10.** Break ties by lower P(max loss).
   - Prefer the same expiry when later expiries have equal or lower IV at the strike. Roll out only if the later expiry pays more credit per unit of Δ *and* has no worse event placement.
   - Tell the truth about recovery. Credit large enough to recoup the realized loss usually means Δ ≥ 0.20, so list it as the "full recovery" option but don't recommend it in a falling, high-VIX tape.
   - Do not upsize lots or widen the spread to "win it back" beyond the risk cap.
5. **Roll gates:**
   - The chase filter applies to the *new* leg. If VIX is up >10% today, close now and re-enter on a calmer day (e.g. next session) instead of rolling.
   - No binary event within 1 session for the new leg.
   - Same-day rule: once the hard stop hits, close today even if the re-entry waits.
6. **Execution recipe for the user:**
   1. Cancel any working TP order on the old spread.
   2. Prefer one 4-leg combo at a net-debit limit (≈ close mid − new mid). Walk it in 0.05 steps up to the cap.
   3. If it doesn't fill, close first (that removes the risk), then sell the new spread at its limit, with a floor.
   4. After the fill: set a GTC TP at ~50% of the new credit. Stops: new short Δ ≥ 0.30 or spread ≥ 3× the new credit. Add a close-below level at the nearest major low.
7. **Report the economics:**
   - realized loss now;
   - total if the new spread expires worthless (= realized + new credit × 100 × lots);
   - total if it hits max loss.

## 6. Output
1. Append a concise, dated run-log entry to the tracker under `## Run log`. Update the Status line on fills, stops and rolls. Save roll analyses as their own note (`<ticker>-roll-analysis-<date>.md`) next to the tracker.
2. Message the user:
   - VERDICT first;
   - market snapshot; events;
   - side-by-side table (credit, Δ, % of width, cushion, P(max loss), theta, EV);
   - alternative-expiry finding;
   - management levels;
   - data caveats (delayed spot, thin or modelled prints);
   - a reminder to confirm the live bid/ask in the broker before placing anything;
   - the one-line educational / no-liability note (once per conversation).
3. **Scheduled or unattended runs:**
   - If a push-notification tool is available, send one when a stop or early warning fires, a fill happens, or the verdict changes to "Go".
   - Stay silent when nothing changed.
   - If the US market is closed, post one line and stop.

## 7. Reference: worked roll (SPX, Dec 11 2026)
2× Dec 31 6875/6850 bull put, opened at 2.524. The stop hit at mark 6.20, short 0.31Δ, SPX 7,047, VIX 26.
- Closing at 6.30 realizes −$755.
- HOLD E[total] at RV 21%: −$890.
- Roll grid:
  - Dec 31 6600/6575 at 2.95: 0.15Δ, P(max loss) 7%, E[total] −$565, net roll −$670.
  - Dec 31 6650/6625 at 3.40: 0.18Δ.
  - Dec 31 6700/6675 at 3.97: 0.20Δ, could recoup the loss but carries more risk.
  - Jan 15 versions were $250–400 worse because Jan IV at the same strikes was *lower* than Dec 31.
- Chosen: 6600/6575.
  - If it expires worthless, the trade ends at ≈ −$165.
  - If it hits max loss, ≈ −$5.2k.
