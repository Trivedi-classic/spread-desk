# Privacy policy — Spread Desk

Spread Desk is an instructions-only Claude plugin: a skill and a written pricing method. It has no server, no hooks, no MCP servers and no code of its own that runs on install.

- **What it collects:** nothing. The plugin author receives no data from you.
- **What it reads:** while you use it, Claude reads market data and, if you ask, your positions through the Interactive Brokers and TradingView connectors you have connected yourself, plus public web pages through Claude's web search. Those connectors are governed by their own providers' privacy policies.
- **What it stores:** a markdown tracker note (your risk settings, candidate spreads and run log) kept in your own Claude project or workspace. Delete it at any time.
- **What it sends elsewhere:** nothing. No analytics, telemetry or third-party endpoints.
- **Orders:** the plugin never places, changes or cancels orders. It creates an IBKR order instruction only when you explicitly ask, for you to review and approve in IBKR.

Questions: open an issue at https://github.com/Trivedi-classic/spread-desk/issues
