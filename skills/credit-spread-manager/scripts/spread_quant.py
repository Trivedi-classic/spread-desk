#!/usr/bin/env python3
"""Credit-spread quant toolkit (Black-Scholes, skew fit, EV, roll grid).

Usage:  python3 spread_quant.py <input.json>
Input JSON (all keys optional except spot, expiries):
{
  "spot": 7047, "r": 0.046, "q": 0.012, "drift": 0.06,
  "rv": [0.18, 0.208, 0.25],                # realized-vol scenarios (add current RV10/RV20)
  "rank_rv": 0.208,                          # RV used to rank the roll grid (default: middle of rv)
  "lots": 2,                                 # default lots when a candidate omits it
  "now": "2026-12-11T10:00",                 # ET, used for time to expiry
  "expiries": {"2026-12-31": "16:15", "2027-01-15": "16:15"},
  "prints": [                                # trade prints from IBKR price history
     {"exp":"2026-12-31","k":6600,"cp":"p","px":41.5,"spot":7045,"age_days":0}
  ],
  "skew_fallback": {"put_slope_per100": 0.012, "call_slope_per50": 0.008},
  "position": {"exp":"2026-12-31","cp":"p","short":6875,"long":6850,"lots":2,
               "entry_credit":2.524,"mark":6.20},   # optional open position
  "candidates": [{"exp":"2026-12-31","cp":"p","short":6600,"width":25,"lots":2}],
  "roll_grid": {"cp":"p","expiries":["2026-12-31","2027-01-15"],
                "shorts":[6750,6700,6650,6600,6550],"width":25,"lots":2},
  "close_cost": 6.30                          # debit to close the position (else mark)
}
Prints IV per print, fits a per-expiry skew (linear in strike, by side), then reports
spread credit, short delta, % of width, cushion, breakeven, P(max loss), theta/day,
EV per RV scenario, and for rolls: net roll debit, E[total trade P&L], P(recoup).
"""
import json, sys
from datetime import datetime
import numpy as np
from scipy.stats import norm
from scipy.optimize import brentq

def bs(S, K, T, v, cp, r, q):
    d1 = (np.log(S / K) + (r - q + 0.5 * v * v) * T) / (v * np.sqrt(T)); d2 = d1 - v * np.sqrt(T)
    if cp == 'c':
        return S * np.exp(-q * T) * norm.cdf(d1) - K * np.exp(-r * T) * norm.cdf(d2)
    return K * np.exp(-r * T) * norm.cdf(-d2) - S * np.exp(-q * T) * norm.cdf(-d1)

def delta(S, K, T, v, cp, r, q):
    d1 = (np.log(S / K) + (r - q + 0.5 * v * v) * T) / (v * np.sqrt(T))
    return np.exp(-q * T) * (norm.cdf(d1) if cp == 'c' else norm.cdf(d1) - 1)

def implied(px, S, K, T, cp, r, q):
    try:
        return brentq(lambda v: bs(S, K, T, v, cp, r, q) - px, 0.01, 3.0)
    except ValueError:
        return None

def main(cfg):
    S = cfg['spot']; r = cfg.get('r', 0.046); q = cfg.get('q', 0.012); mu = cfg.get('drift', 0.06)
    rvs = cfg.get('rv', [0.18, 0.25]); lots_default = cfg.get('lots', 1)
    now = datetime.fromisoformat(cfg.get('now', datetime.now().strftime('%Y-%m-%dT%H:%M')))
    T = {e: max((datetime.fromisoformat(f"{e}T{t}") - now).total_seconds() / 86400, 0.05) / 365
         for e, t in cfg['expiries'].items()}
    fb = cfg.get('skew_fallback', {})
    # ---- IV per print and skew fit per (expiry, side)
    pts = {}
    print('== Print IVs ==')
    for p in cfg.get('prints', []):
        t = T[p['exp']] + p.get('age_days', 0) / 365
        v = implied(p['px'], p.get('spot', S), p['k'], t, p['cp'], r, q)
        if v is None:
            print(f"  {p['exp']} {p['k']}{p['cp'].upper()} {p['px']}: no IV (bad/stale print) - dropped"); continue
        d = delta(p.get('spot', S), p['k'], t, v, p['cp'], r, q)
        print(f"  {p['exp']} {p['k']}{p['cp'].upper()} px {p['px']:.2f}  IV {v*100:.1f}%  delta {d:+.3f}"
              + ("  (stale)" if p.get('age_days', 0) else ''))
        if not p.get('exclude'):
            pts.setdefault((p['exp'], p['cp']), []).append((p['k'], v))
    fits = {}
    for key, xs in pts.items():
        ks = np.array([x[0] for x in xs]); vs = np.array([x[1] for x in xs])
        if len(xs) >= 2 and np.ptp(ks) > 0:
            b, a = np.polyfit(ks, vs, 1)
        else:
            slope = fb.get('put_slope_per100', 0.012) / 100 if key[1] == 'p' else -fb.get('call_slope_per50', 0.008) / 50
            b = -slope if key[1] == 'p' else slope; a = vs[0] - b * ks[0]
        lo, hi = float(vs.min()) - 0.03, float(vs.max()) + 0.03
        fits[key] = (a, b, lo, hi)
        print(f"  fit {key}: IV(K) = {a:.4f} + {b*100:.5f}*K/100  (clamped {lo*100:.1f}-{hi*100:.1f}%)")
    def ivf(exp, cp, K):
        if (exp, cp) not in fits:
            raise SystemExit(f"No prints for {exp} {cp}: add at least one print for this expiry/side")
        a, b, lo, hi = fits[(exp, cp)]; return float(np.clip(a + b * K, lo, hi))

    Z = np.random.default_rng(7).standard_normal(400000)
    def terminal(t, sig):
        return S * np.exp((mu - 0.5 * sig * sig) * t + sig * np.sqrt(t) * Z)

    def spread(exp, cp, kS, w, lots, credit=None, realized=0.0):
        t = T[exp]; kL = kS - w if cp == 'p' else kS + w
        vS, vL = ivf(exp, cp, kS), ivf(exp, cp, kL)
        val = bs(S, kS, t, vS, cp, r, q) - bs(S, kL, t, vL, cp, r, q)
        lo = bs(S, kS, t, vS - .01, cp, r, q) - bs(S, kL, t, vL - .01, cp, r, q)
        hi = bs(S, kS, t, vS + .01, cp, r, q) - bs(S, kL, t, vL + .01, cp, r, q)
        t1 = max(t - 1 / 365, 1e-4)
        theta = (val - (bs(S, kS, t1, vS, cp, r, q) - bs(S, kL, t1, vL, cp, r, q))) * 100 * lots
        d = delta(S, kS, t, vS, cp, r, q)
        d2 = (np.log(S / kL) + (r - q - 0.5 * vL * vL) * t) / (vL * np.sqrt(t))
        pml = norm.cdf(-d2) if cp == 'p' else norm.cdf(d2)
        c = val if credit is None else credit
        evs = []
        for sig in rvs:
            ST = terminal(t, sig)
            pay = np.clip(kS - ST, 0, w) if cp == 'p' else np.clip(ST - kS, 0, w)
            pnl = (c - pay) * 100 * lots
            tot = realized + pnl
            evs.append((pnl.mean(), tot.mean(), (tot >= 0).mean(), (pay >= w - 1e-9).mean()))
        be = kS - c if cp == 'p' else kS + c
        return dict(val=val, lo=lo, hi=hi, delta=d, pct=val / w * 100, cush=(kS / S - 1) * 100,
                    be=be, pml=pml * 100, theta=theta, evs=evs, maxloss=(w - val) * 100 * lots, kL=kL)

    hdr = 'RV ' + '/'.join(f"{x*100:.1f}" for x in rvs)
    def line(tag, m):
        print(f"  {tag:<26} {m['val']:.2f} ({m['lo']:.2f}-{m['hi']:.2f})  d {m['delta']:+.3f}  "
              f"{m['pct']:.1f}%w  cush {m['cush']:+.1f}%  BE {m['be']:.1f}  P(maxL) {m['pml']:.0f}%  "
              f"theta ${m['theta']:.0f}/d  maxloss ${m['maxloss']:.0f}  EV[{hdr}] "
              + ' / '.join(f"{e[0]:+.0f}" for e in m['evs']))

    pos = cfg.get('position')
    realized = 0.0
    if pos:
        print('== Open position ==')
        w = abs(pos['short'] - pos['long'])
        m = spread(pos['exp'], pos['cp'], pos['short'], w, pos['lots'], credit=pos.get('mark'))
        line(f"{pos['exp']} {pos['short']}/{pos['long']}{pos['cp'].upper()} (hold, vs mark)", m)
        unreal = (pos['entry_credit'] - pos.get('mark', m['val'])) * 100 * pos['lots']
        print(f"  entry {pos['entry_credit']:.3f}  mark {pos.get('mark', m['val']):.2f}  unrealized ${unreal:+.0f}")
        # stop-level ladder
        print('  spread value vs spot (flat vol / +2 vol pts):')
        for dS in (-0.03, -0.02, -0.01, 0, 0.01, 0.02, 0.03):
            s2 = S * (1 + dS); t = T[pos['exp']]; kS, kL = pos['short'], pos['long']
            for sh in (0, 0.02):
                vS, vL = ivf(pos['exp'], pos['cp'], kS) + sh, ivf(pos['exp'], pos['cp'], kL) + sh
                v = bs(s2, kS, t, vS, pos['cp'], r, q) - bs(s2, kL, t, vL, pos['cp'], r, q)
                dd = delta(s2, kS, t, vS, pos['cp'], r, q)
                print(f"    S {s2:,.0f} vol+{sh*100:.0f}: {v:.2f} ({dd:+.3f})", end='')
            print()
        close = cfg.get('close_cost', pos.get('mark', m['val']))
        realized = -(close - pos['entry_credit']) * 100 * pos['lots']
        print(f"  realized if closed at {close:.2f}: ${realized:+.0f}")
        print(f"  HOLD expected total trade P&L [{hdr}]: "
              + ' / '.join(f"{(pos['entry_credit'] - pos.get('mark', m['val'])) * 100 * pos['lots'] + e[0]:+.0f}" for e in m['evs']))

    if cfg.get('candidates'):
        print('== Candidates ==')
        for c in cfg['candidates']:
            m = spread(c['exp'], c['cp'], c['short'], c['width'], c.get('lots', lots_default))
            line(f"{c['exp']} {c['short']}/{m['kL']}{c['cp'].upper()} x{c.get('lots', lots_default)}", m)

    rg = cfg.get('roll_grid')
    if rg and pos:
        close = cfg.get('close_cost', pos.get('mark'))
        if close is None:
            raise SystemExit('roll_grid needs position.mark or close_cost')
        print(f"== Roll grid (close at {close:.2f}, realized ${realized:+.0f}) ==")
        print(f"  {'new spread':<24} credit  netroll$   delta  %w  cush   P(maxL)  E[total]{hdr}  P(recoup)")
        rows = []
        for e in rg['expiries']:
            for kS in rg['shorts']:
                lots = rg.get('lots', pos['lots'])
                m = spread(e, rg['cp'], kS, rg['width'], lots, realized=realized)
                net = (m['val'] * lots - close * pos['lots']) * 100
                rows.append((e, kS, m, net))
                print(f"  {e} {kS}/{m['kL']}{rg['cp'].upper()} x{lots}  {m['val']:5.2f}  {net:+7.0f}  {m['delta']:+.3f} "
                      f"{m['pct']:4.1f} {m['cush']:+5.1f}%  "
                      + '/'.join(f"{x[3]*100:.0f}" for x in m['evs']) + '%  '
                      + ' / '.join(f"{x[1]:+.0f}" for x in m['evs']) + '  '
                      + '/'.join(f"{x[2]*100:.0f}" for x in m['evs']) + '%')
        # rank: in-band (0.10-0.20 |delta|), credit >= 8% width, then best E[total] at middle RV
        rr = cfg.get('rank_rv')
        mid = int(np.argmin([abs(x - rr) for x in rvs])) if rr is not None else len(rvs) // 2
        ok = [x for x in rows if 0.10 <= abs(x[2]['delta']) <= 0.20 and x[2]['pct'] >= 8]
        ok.sort(key=lambda x: -x[2]['evs'][mid][1])
        print(f'  Ranked in-band (0.10-0.20 delta, >=8% width) by E[total] at RV {rvs[mid]*100:.1f}%:')
        for e, kS, m, net in ok[:5]:
            print(f"    {e} {kS}/{m['kL']}  credit {m['val']:.2f}  net roll ${net:+.0f}  delta {m['delta']:+.3f}  "
                  f"E[total] {m['evs'][mid][1]:+.0f}  P(maxL) {m['evs'][mid][3]*100:.0f}%")

if __name__ == '__main__':
    main(json.load(open(sys.argv[1])))
