# RateCheck

Exchange-rate pin verification on GenLayer: pin a currency pair, a
date and a rate, and validators check it against two independent
free FX sources, compared in code.

## The problem

A report, an invoice or a settlement can quietly rest on a rate that
is mistyped, stale or taken from the wrong day. A rate claim is only
worth anything if the rate for that exact date can be checked against
the public record.

## Design

`submit_check(from_currency, to_currency, date, claimed_rate_bps)`
costs a flat **0.1 GEN** fee. The caller pins, on-chain and before any
lookup:

- `from_currency`, `to_currency` — ISO 4217 codes, e.g. `USD`, `EUR`
- `date` — a past date in `YYYY-MM-DD` form (rate history starts
  1999; future dates are rejected at submit time against the current
  UTC date, agreed by validators from public time sources)
- `claimed_rate_bps` — the claimed rate in basis points, i.e. the
  rate multiplied by 10,000 (0.9100 → 9100, 158.8754 → 1588754)

`resolve_check(check_id)` fetches the historical rate for that date
from two independent free sources that need no key:

1. **Frankfurter** (`api.frankfurter.dev`) — ECB reference rates.
2. **currency-api** (fawazahmed0 dataset, date-pinned, served from
   the jsDelivr CDN).

Each answer is parsed deterministically in code; the agreed rate is
the mean of the two, in basis points. Tolerance is 1% throughout.

Verdicts:

| Verdict | Meaning |
|---|---|
| `MATCH` | Both sources returned a rate, agree within 1%, and the agreed rate is within 1% of the claim |
| `MISMATCH` | The sources agree with each other, but the agreed rate is more than 1% from the claim |
| `INSUFFICIENT` | A source returned no rate for the date (weekend/holiday, unknown currency, date too recent), or the sources disagree by more than 1% |

There is no NOT_FOUND: a rate is a number, not a record, so a missing
rate is insufficient evidence, never proof of absence. Everything
except the fetch is deterministic: the two fetches are agreed under
`strict_eq` as short normalized strings, the comparison is plain code,
and the stored evidence is built from the same numbers the verdict
rests on. No verdict is ever read out of a model's free-form answer.
A failed fetch is never treated as a mismatch.

## Deployed

- Network: GenLayer StudioNet (chain 61999)
- Contract: `0xDF29371Fbd66976792946E2fe9d1198f302a0274`
- Deploy tx: `0xc9f960ee1d5602e6b17d6dbfe66f5cc81c0a3b384dbca2ed82455033d8c82521` (FINALIZED, 2026-12-07)
- Explorer: https://explorer-studio.genlayer.com/address/0xDF29371Fbd66976792946E2fe9d1198f302a0274
- Demo: (Vercel link — fill in after deployment)
- Repository: https://github.com/fulede9394/genlayer-ratecheck

## Fee

0.1 GEN per check (`FEE_WEI = 100000000000000000`). Fees accrue to the
contract; only the owner can withdraw them (`withdraw_fees`).

## Tests

Full case list in `tests/test_cases.md` (8 cases). Headline cases,
all verified fetchable before writing (rates observed 2026-12-07):

- USD/EUR 2026-11-20, claim 9100 → MATCH (Frankfurter 0.90992,
  currency-api 0.91022824, mean 9100 bps)
- USD/EUR 2026-11-20, claim 9500 → MISMATCH
- USD/JPY 2026-11-20, claim 1588754 → MATCH (Frankfurter 158.64,
  currency-api 159.11094604, mean 1588754 bps)
- USD/JPY 2026-11-20, claim 1700000 → MISMATCH
- USD/EUR 2026-11-21 (Saturday) → INSUFFICIENT (no weekend rate)
- XXX/YYY → INSUFFICIENT (unknown currencies)
- Rejections: future date, bad currency codes, same currency, bad
  date, too-early date, zero rate, unpaid submit, unknown/double
  resolve; owner withdraw succeeds, non-owner fails.

Dead ends found and not used: exchangerate.host now returns 401 (key
required); fxratesapi.com returns 404 for both URL forms tried.

Local verification 2026-12-07: both contracts load under the local
genlayer stub; 29 helper assertions (rate parsers, date/code
validation, license templates) all pass.
