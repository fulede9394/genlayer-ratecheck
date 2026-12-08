# RateCheck — portal submission materials

## One-liner (≤180 chars)

Exchange-rate pin verification: pin a currency pair, a date and a rate, and GenLayer validators check it against two independent free FX sources, compared in code.

## Overview (≤1000 chars)

RateCheck verifies exchange-rate claims. A report or settlement can quietly rest on a rate that is mistyped, stale or from the wrong day. The caller pins a currency pair (ISO codes), a past date and the claimed rate in basis points — the rate times 10,000 — on-chain, and pays a flat 0.1 GEN fee. Future dates are rejected at submit time against the current UTC date. Validators fetch the historical rate for that date from two independent free sources that need no key: Frankfurter (ECB reference rates) and currency-api (date-pinned, via jsDelivr). Each answer is parsed deterministically in code and the agreed rate is the mean of the two, in basis points. The verdict is MATCH when both sources return a rate, agree within 1% and sit within 1% of the claim; MISMATCH when the sources agree but the claim is more than 1% away; INSUFFICIENT when a source returns no rate for the date or the sources disagree by more than 1%. Evidence is built from the same numbers the verdict rests on.

## Expected verification outcome (≤500 chars)

Check 0 (USD/EUR 2026-11-20, 9100) resolves MATCH; check 1 (same date, 9500) resolves MISMATCH; check 2 (USD/JPY 2026-11-20, 1588754) resolves MATCH; check 3 (same date, 1700000) resolves MISMATCH; check 4 (Saturday 2026-11-21) resolves INSUFFICIENT; check 6 (unknown currencies XXX/YYY) resolves INSUFFICIENT. Future dates, bad codes and unpaid submissions are rejected; only the owner can withdraw fees.

## How-to steps

1. Open the live demo (Website link below). The checks load from the contract with no wallet connected.
2. Read check 0 (USD/EUR 2026-11-20, 9100): MATCH — Frankfurter 0.90992 and currency-api 0.91023 agree, mean 9100 bps.
3. Read check 1 (same date, 9500): MISMATCH. Read check 2 (USD/JPY, 1588754): MATCH. Read check 3 (same date, 1700000): MISMATCH.
4. Read check 4 (Saturday 2026-11-21): INSUFFICIENT — Frankfurter has no rate for a weekend date. Read check 6 (XXX/YYY): INSUFFICIENT — no source returns a rate for unknown currencies.
5. Or run your own cycle: connect a wallet, submit a check for any currency pair, past date and claimed rate in basis points (0.1 GEN), then resolve it.

## Links

- Contract (StudioNet explorer): https://explorer-studio.genlayer.com/address/0xDF29371Fbd66976792946E2fe9d1198f302a0274
- Demo: (Vercel link — fill in after deployment)
- GitHub: https://github.com/fulede9394/genlayer-ratecheck
