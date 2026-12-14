# Spread Desk: Credit Spread Manager

Spread Desk turns Claude into an options-income quant for vertical credit spreads — bull put spreads, bear call spreads and iron condors — on SPX or any optionable ticker. Each run produces one dated verdict backed by live market data: which spread to sell (or to wait), how an open spread is doing, whether a stop has been hit, and which roll minimises the expected total loss.

> **Educational use only. Not financial advice.**
>
> Spread Desk is provided for educational and informational purposes only. It produces model-based analysis, not personalised financial, investment, tax or legal advice, and nothing it outputs is a recommendation or solicitation to buy or sell any security or option. It never places, changes or cancels orders: every trading decision is yours alone.
>
> Options trading involves substantial risk, and a credit spread can lose much more than the credit received. Market data may be delayed, incomplete or wrong, and models can be wrong. **Consult a licensed financial advisor before making any investment decision.**
>
> **No liability.** The author and contributors accept no obligation or liability for any loss, damage or decision arising from the use of this plugin or its outputs. You use it entirely at your own risk. The software is provided "as is", without warranty of any kind, as also stated in the MIT `LICENSE`.

## What it does

- **Entry:** prices the in-band bear call and bull put (0.10–0.20 delta short strike, ~30 DTE), compares nearby expiries, and runs an entry checklist (credit ≥ 8% of width, VIX "chase" filter, no binary event within 1–2 sessions, positive expected value at current realized vol, max loss within your risk cap). It returns one verdict: bear call, bull put, iron condor, or wait.
- **Manage:** reports mark, P&L, delta, cushion, theta, distance to take-profit and stop, and applies standard take-profit / early-warning / de-risk / hard-stop rules.
- **Roll:** when a stop fires, builds a roll grid across strikes and expiries and picks the roll with the best expected total trade P&L, including the honest "full recovery" trade-off.
- **Tracker:** keeps a running markdown log per underlying so later runs pick up your risk profile, candidates and history.

## Requirements

- **Interactive Brokers connector** (option chains, price history, your positions) and **TradingView connector** (spot, VIX, realized vol, news, economic calendar), both from the Claude directory. Without them the skill falls back to web search and labels every price as delayed or modelled.
- A code-execution environment (Python with numpy and scipy), where Claude runs the pricing calculation it writes from the bundled method spec.

## What it runs, reads and sends

- The plugin contains instructions only: `SKILL.md` and `references/pricing-method.md`, a written spec of the pricing math (Black-Scholes implied vols, a linear skew fit, Monte Carlo expected value with a fixed seed, and the roll-grid ranking). Claude writes and runs that calculation in its own workspace; it makes no network calls.
- Market and account data come only through the Interactive Brokers and TradingView connectors you have connected, or through Claude's own web search. The plugin sends no data anywhere else.
- The skill is read-only toward your brokerage account by default. Only if you explicitly ask does it create an IBKR *order instruction* for you to review and approve yourself in IBKR.
- No hooks, no MCP servers, no package installs.

## Example prompts

- "Bear call vs bull put on SPX for January — go or no-go today?"
- "Check my SPX 6875/6850 put spread, is the stop hit?"
- "Find rolling strikes for my losing bull put and minimise the loss."
- "Should I add the call side and make it an iron condor?"

## License

MIT — see `LICENSE`.

## Install

In Claude Code:

```
/plugin install spread-desk --marketplace Trivedi-classic/spread-desk
```

Or add it from the Claude directory once it is listed.
