# RateCheck — test cases

Fee: 0.1 GEN per check (Studio tests pay 1 GEN; the contract asserts
`value >= 0.1 GEN`). Owner withdraw is tested on the same instance.
Rates are pinned in basis points: claimed_rate_bps = round(rate x
10,000), so 0.9100 is pinned as 9100 and 158.8754 as 1588754.
Tolerance is 1% both for source agreement and for the claim.

## Sources (both verified reachable on 2026-12-07)

- Frankfurter: `https://api.frankfurter.dev/v1/<date>?from=<FROM>&to=<TO>`
  (ECB reference rates). Observed 2026-11-20: USD→EUR 0.90992,
  USD→JPY 158.64. A weekend date answers with the previous business
  day's rate and date, so the contract rejects a mismatched date.
- currency-api: `https://cdn.jsdelivr.net/npm/@fawazahmed0/currency-api@<date>/v1/currencies/<from-lower>.json`
  (date-pinned dataset served from jsDelivr). Observed 2026-11-20,
  usd.json: EUR 0.91022824, JPY 159.11094604, date field 2026-11-20.
- Dead ends found and NOT used: exchangerate.host now returns 401
  (key required); fxratesapi.com returns 404 for both URL forms tried.
- "Today" for the future-date rule: Open-Meteo forecast current time
  (UTC), fallback worldtime.timezone.io — the ParaClaim v2 pattern,
  already proven live.

## Cases

### 0 — USD/EUR 2026-11-20, claim 9100 → MATCH
- Submit: USD, EUR, `2026-11-20`, 9100.
- Expected: MATCH. Frankfurter 0.90992 = 9099 bps; currency-api
  0.91022824 = 9102 bps; agreed rate (mean) 9100 bps; claimed 9100,
  difference 0, tolerance 91 bps.
- Status: verified on shipped deployment 0xDF29371Fbd66976792946E2fe9d1198f302a0274 (2026-12-07).

### 1 — USD/EUR 2026-11-20, claim 9500 → MISMATCH
- Submit: USD, EUR, `2026-11-20`, 9500.
- Expected: MISMATCH. Agreed rate 9100 bps; |9100 − 9500| = 400 >
  tolerance 91. The sources agree with each other (0.03% apart);
  the claim is wrong.
- Status: verified on shipped deployment 0xDF29371Fbd66976792946E2fe9d1198f302a0274 (2026-12-07).

### 2 — USD/JPY 2026-11-20, claim 1588754 → MATCH
- Submit: USD, JPY, `2026-11-20`, 1588754.
- Expected: MATCH. Frankfurter 158.64 = 1586400 bps; currency-api
  159.11094604 = 1591109 bps; agreed rate 1588754 bps; claimed
  1588754, difference 0, tolerance 15887 bps. Sources differ by
  0.30%, inside the 1% agreement band.
- Status: verified on shipped deployment 0xDF29371Fbd66976792946E2fe9d1198f302a0274 (2026-12-07).

### 3 — USD/JPY 2026-11-20, claim 1700000 → MISMATCH
- Submit: USD, JPY, `2026-11-20`, 1700000.
- Expected: MISMATCH. Agreed rate 1588754 bps; difference 111246 >
  tolerance 15887.
- Status: verified on shipped deployment 0xDF29371Fbd66976792946E2fe9d1198f302a0274 (2026-12-07).

### 4 — USD/EUR 2026-11-21 (Saturday) → INSUFFICIENT
- Submit: USD, EUR, `2026-11-21`, 9100.
- Expected: INSUFFICIENT. 2026-11-21 is a Saturday; Frankfurter
  answers with the previous business day (2026-11-20) and the
  contract rejects the mismatched date, so at least one source
  returns no rate for the requested date.
- Status: verified on shipped deployment 0xDF29371Fbd66976792946E2fe9d1198f302a0274 (2026-12-07).

### 5 — Rejections at submit (all must revert with the stated message)
- Date `2999-01-01` → "date is in the future: checks settle on
  past rates only".
- From code `US` → "currency codes must be three uppercase letters".
- From `USD`, to `USD` → "currencies must differ".
- Date `2026-13-40` → "date must look like YYYY-MM-DD".
- Date `1990-06-01` → "date too early: rate history starts in 1999".
- Claimed rate 0 → "claimed rate must be positive".
- Submit with value 0 → "check fee underpaid: a check costs 0.1 GEN".
- Status: verified on shipped deployment 0xDF29371Fbd66976792946E2fe9d1198f302a0274 (2026-12-07).

### 6 — Unknown currencies XXX/YYY → INSUFFICIENT
- Submit: XXX, YYY, `2026-11-20`, 10000.
- Expected: INSUFFICIENT. Frankfurter errors on unknown codes and
  the currency-api file for xxx.json does not exist, so neither
  source returns a rate. A missing rate is insufficient evidence,
  never a mismatch.
- Status: verified on shipped deployment 0xDF29371Fbd66976792946E2fe9d1198f302a0274 (2026-12-07).

### 7 — Rejections at resolve, and withdrawals
- `resolve_check(99)` → "unknown check".
- `resolve_check(0)` twice → second call "check already resolved".
- Owner `withdraw_fees(1 GEN)` after the checks above → succeeds,
  balance falls by 1 GEN.
- Non-owner account `withdraw_fees(1 GEN)` → "only the owner can
  withdraw fees".
- Status: verified on shipped deployment 0xDF29371Fbd66976792946E2fe9d1198f302a0274 (2026-12-07).

## Local verification (2026-12-07, no deployment)

- Contract loads under the local genlayer stub: OK.
- Rate parsers: Frankfurter EUR/JPY answers parse to 9099 / 1586400
  bps; currency-api EUR/JPY parse to 9102 / 1591109 bps; wrong-date
  answers return BAD on both parsers. Decision arithmetic for cases
  0 and 2 reproduces MATCH with difference 0. 29 helper assertions,
  all passing (see /tmp/glstub/smoke_helpers.py).
