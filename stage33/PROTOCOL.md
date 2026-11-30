# Stage 33 pilot protocol

PAPER only. BTCUSDT and ETHUSDT Binance USDⓈ-M, initial balance 1,000 USDT, 1×
collateral, 150 per entry, 300 gross entry notional. Bid for sells, ask for buys,
2 bps additional slippage and 5 bps fee per side, plus official funding on open
quantity. Entry is a marketable limit after pair freeze and only if top size
suffices. Expiry is evaluated at observed quotes. Reject quotes over 5 s old.
Missing or infeasible fills are never priced from candles. Stop, invalidation and
target use the observable exit side. Invalidation is a price threshold.

The prototype polls a REST snapshot, checks price/liquidity/flow/relative-move
events and invokes the same stateless model with separate prompts and books.
A has no experience. B retrieves only fully settled prior B cases. The candidate
plans may differ, so arm profitability classification scores refer to their own
plans. Common-plan classification is needed for an apples-to-apples comparator.
Forecasts cover 1, 5, 15 and 60 min, measured from snapshot availability, using
the first observed mid within five seconds after each target or missing. FLAT is
absolute fractional return ≤ 0.0005. The ledger freezes paired decisions before
execution and stores realized model latency. Funding completeness and frequent
quotes are prerequisites to a credible execution replay.

First complete technical tests, a model/tool handshake, and a short chronological
pilot including a restore from a copied ledger. Run A/B on prospective market
intervals chosen before observation, excluding 2024. Predefine sample size and
nonoverlapping chronological blocks before starting. Use descriptive paired
scores by block and paired block resampling for uncertainty. Compare to FLAT,
zero return and cash. Stress execution costs by replaying the same frozen plans
and lifecycles at higher cost, and report sensitivity to the best completed
position. Current scoring CLI is descriptive only. No economic verdict from
synthetic tests or the public data probe.
