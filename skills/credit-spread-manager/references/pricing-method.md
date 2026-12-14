# Pricing method

Every run must compute the numbers the same way, so follow this spec exactly when you write the
calculation (Python with numpy and scipy is the usual choice; write it to a scratch file and run it).
Show your inputs in the tracker so a later run can reproduce them.

## Contents
1. Inputs
2. Time to expiry
3. Black-Scholes, delta and implied vol
4. Skew fit per expiry and side
5. Spread metrics
6. Expected value by Monte Carlo
7. Open position: hold value and stop ladder
8. Roll grid and ranking
9. Sanity checks

## 1. Inputs
- `S` spot; `r` risk-free rate (3-month T-bill); `q` dividend yield; `mu` drift (default 6%/yr).
- `rv`: realized-vol scenarios — always 18%, 25%, current RV10 (and RV20 if different).
- `rank_rv`: the RV used for ranking (current RV10).
- `now` in US Eastern time; each expiry with its settlement time (SPXW PM-settled: 16:15 ET).
- Prints: expiry, strike K, call/put, price, spot at print time (if different), `age_days`.
- Optional: open position (expiry, side, short, long, lots, entry credit, mark), close cost,
  candidates, roll grid (side, expiries, shorts, width, lots).

## 2. Time to expiry
`T = max(hours from now to expiry / 24, 0.05) / 365`. For a stale print, price it at
`T + age_days/365` so its IV isn't overstated by lost time.

## 3. Black-Scholes, delta and implied vol
With `d1 = (ln(S/K) + (r − q + σ²/2)T) / (σ√T)`, `d2 = d1 − σ√T`:
- call = `S e^{−qT} N(d1) − K e^{−rT} N(d2)`; put = `K e^{−rT} N(−d2) − S e^{−qT} N(−d1)`.
- delta: call `e^{−qT} N(d1)`, put `e^{−qT}(N(d1) − 1)`.
- Implied vol: solve price(σ) = print with Brent's method on σ ∈ [0.01, 3.0]. If no root, drop the
  print and say it was dropped (bad or stale print).
- Use the print's own spot when given.

## 4. Skew fit per expiry and side
For each (expiry, call/put) fit IV linear in strike, `IV(K) = a + b·K`, by least squares over the
kept prints. With only one print (or one strike), use a fallback slope: puts gain 1.2 vol pts per
100 points lower strike; calls lose 0.8 vol pts per 50 points higher strike (SPX scale; scale by spot
for other tickers). Clamp fitted IV to [min observed − 3 pts, max observed + 3 pts]. If an expiry/side
has no prints at all, stop and fetch at least one — never invent an IV.

## 5. Spread metrics (short strike Ks, width w, long KL = Ks − w for puts, Ks + w for calls)
- Value V = BS(Ks, IV(Ks)) − BS(KL, IV(KL)). Range: recompute with both IVs −1 and +1 vol pt.
- Short delta from IV(Ks). % of width = V/w. Cushion = Ks/S − 1. Breakeven = Ks ∓ credit.
- Theta/day = (V(T) − V(T − 1/365)) × 100 × lots.
- P(max loss) = risk-neutral probability of finishing beyond the long strike: puts `N(−d2(KL))`,
  calls `N(d2(KL))`, using IV(KL).
- Max loss = (w − credit) × 100 × lots.

## 6. Expected value by Monte Carlo
For each σ in `rv`: draw 400,000 standard normals with a fixed seed (7) so runs are repeatable;
`S_T = S·exp((mu − σ²/2)T + σ√T·Z)`. Payoff per spread: puts `clip(Ks − S_T, 0, w)`, calls
`clip(S_T − Ks, 0, w)`. P&L = (credit − payoff) × 100 × lots. Report mean P&L, and when a realized
loss is carried in (rolls), mean total = realized + P&L, P(total ≥ 0) = P(recoup), and P(payoff = w).
This uses real-world drift and realized vol on purpose: it is the "does implied beat realized" edge test.

## 7. Open position
- Hold metrics from section 5 using the IBKR mark as the credit basis; unrealized = (entry − mark) × 100 × lots.
- Stop ladder: spread value and short delta at spot −3%…+3% in 1% steps, at flat IV and at IV +2 pts.
- Realized if closed = −(close cost − entry credit) × 100 × lots.
- HOLD expected total = unrealized + mean P&L from the mark, per RV scenario.

## 8. Roll grid and ranking
For each expiry × short strike in the grid: metrics from section 5, net roll cash =
(new credit × new lots − close cost × old lots) × 100, and EV with the realized loss carried in.
Rank: keep |delta| in [0.10, 0.20] and credit ≥ 8% of width; sort by mean total at `rank_rv`
(highest first); break ties by lower P(max loss). Show the top five.

## 9. Sanity checks before reporting
- Further-OTM options must be cheaper; drop prints that break this.
- Re-pricing a print through the fitted skew should land within ~1 vol pt of its own IV.
- A later expiry with lower IV at the same strike is the term-structure trap: flag it.
- If the worked example in SKILL.md section 7 were run through your code, the roll grid should rank
  Dec 31 6550/6525 and 6600/6575 at the top with E[total] near −$540 and −$565 at RV 20.8%.
