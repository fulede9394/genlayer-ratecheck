# { "Depends": "py-genlayer:1jb45aa8ynh2a9c9xn3b7qqh8sm5q93hwfp7jqmwsfhh8jpz09h6" }
from genlayer import *
import typing
import json


@gl.evm.contract_interface
class _Wallet:
    class View:
        pass

    class Write:
        pass


def _pay(recipient: Address, amount: u256) -> None:
    # An account lives on the chain layer, so paying it is an
    # external message: it goes through this contract's ghost
    # contract and is delivered when the transaction finalizes.
    if int(amount) > 0:
        _Wallet(recipient).emit_transfer(value=amount)


def _extract_date(page: str, marker: str) -> str:
    # Pull a YYYY-MM-DD date out of a JSON page, right after the
    # given marker. Returns "" when the marker or a well-formed
    # date is not there.
    if page == "":
        return ""
    parts = page.split(marker)
    if len(parts) < 2:
        return ""
    cand = parts[1][:10]
    if len(cand) != 10:
        return ""
    if cand[4] != "-" or cand[7] != "-":
        return ""
    digits = cand[:4] + cand[5:7] + cand[8:10]
    if not digits.isdigit():
        return ""
    return cand


def fetch_today() -> str:
    # The current UTC date, read from public time sources. Two
    # independent sources are tried in order; the caller agrees
    # the result under strict_eq, so every validator must land
    # on the same date. Returns "" when neither source answers
    # readably - callers treat that as a safe, retryable failure,
    # never as a licence to skip the date rules.
    try:
        page = gl.nondet.web.render(
            "https://api.open-meteo.com/v1/forecast?latitude=51.50&longitude=0.00&current=temperature_2m&timezone=UTC",
            mode="text",
        )
    except Exception:
        page = ""
    found = _extract_date(page, '"current":{"time":"')
    if found == "":
        found = _extract_date(page, '"time": "')
    if found != "":
        return found
    try:
        page = gl.nondet.web.render(
            "https://worldtime.timezone.io/api/timezone/Etc/UTC",
            mode="text",
        )
    except Exception:
        page = ""
    found = _extract_date(page, '"utc_datetime": "')
    if found == "":
        found = _extract_date(page, '"datetime": "')
    return found


def _valid_date(d: str) -> bool:
    # A calendar date in YYYY-MM-DD shape, with a plausible
    # month and day. String comparison orders these dates
    # correctly, which is what the future-date rule relies on.
    if len(d) != 10:
        return False
    if d[4] != "-" or d[7] != "-":
        return False
    digits = d[:4] + d[5:7] + d[8:10]
    if not digits.isdigit():
        return False
    try:
        month = int(d[5:7])
        day = int(d[8:10])
    except Exception:
        return False
    if month < 1 or month > 12:
        return False
    if day < 1 or day > 31:
        return False
    return True


def _valid_code(c: str) -> bool:
    # An ISO 4217 currency code: exactly three capital letters.
    if len(c) != 3:
        return False
    for ch in c:
        if ch not in "ABCDEFGHIJKLMNOPQRSTUVWXYZ":
            return False
    return True


def _parse_frankfurter(page: str, date: str, to_code: str) -> str:
    # Parse a Frankfurter historical-rate answer into
    # "OK|<basis points>|<rate as returned>" - or "BAD" when
    # the answer is not a readable rate for the requested
    # date. Frankfurter answers a weekend or holiday date
    # with the previous business day's rate, so the returned
    # date is checked against the requested one: a rate for
    # the wrong date is no rate at all.
    try:
        data = json.loads(page)
    except Exception:
        return "BAD"
    if not isinstance(data, dict):
        return "BAD"
    if str(data.get("date", "")) != date:
        return "BAD"
    rates = data.get("rates")
    if not isinstance(rates, dict):
        return "BAD"
    val = rates.get(to_code)
    if not isinstance(val, float) and not isinstance(val, int):
        return "BAD"
    try:
        bps = int(round(float(val) * 10000))
    except Exception:
        return "BAD"
    if bps <= 0:
        return "BAD"
    return "OK|" + str(bps) + "|" + str(val)


def _parse_currency_api(page: str, date: str, from_lower: str, to_lower: str) -> str:
    # Parse a currency-api date-pinned answer (served from
    # jsDelivr) into the same "OK|<basis points>|<rate>"
    # shape, or "BAD". The file carries its own date field,
    # which is checked the same way.
    try:
        data = json.loads(page)
    except Exception:
        return "BAD"
    if not isinstance(data, dict):
        return "BAD"
    if str(data.get("date", "")) != date:
        return "BAD"
    node = data.get(from_lower)
    if not isinstance(node, dict):
        return "BAD"
    val = node.get(to_lower)
    if not isinstance(val, float) and not isinstance(val, int):
        return "BAD"
    try:
        bps = int(round(float(val) * 10000))
    except Exception:
        return "BAD"
    if bps <= 0:
        return "BAD"
    return "OK|" + str(bps) + "|" + str(val)


def _read_rate(raw: str) -> int:
    # Pull the basis-point integer out of an "OK|bps|rate"
    # answer. Returns 0 for anything else - callers check the
    # "OK" marker first, so 0 here only ever means unreadable.
    parts = raw.split("|")
    if len(parts) != 3:
        return 0
    if parts[0] != "OK":
        return 0
    if not parts[1].isdigit():
        return 0
    return int(parts[1])


def _rate_text(raw: str) -> str:
    parts = raw.split("|")
    if len(parts) != 3:
        return ""
    if parts[0] != "OK":
        return ""
    return parts[2]


class RateCheck(gl.Contract):
    """
    RateCheck - was the exchange rate really what was claimed,
    on that date?

    "The euro was at 0.91 to the dollar on November 20th" is
    the kind of claim a report, an invoice or a settlement can
    quietly rest on - and it is easy to get wrong, whether by
    a typo, a stale quote or a rate taken from the wrong day.
    A rate claim is only worth anything if the rate for that
    exact date can be checked against the public record.

    This contract runs that check as a service. Submitting a
    check costs a flat fee of 0.1 GEN, paid with the
    submission. The caller pins, on-chain and before anyone
    looks anything up, a currency pair (ISO codes, e.g. USD
    to EUR), a past date in YYYY-MM-DD form, and the claimed
    rate in basis points - the rate multiplied by 10,000, so
    0.9100 is pinned as 9100 and 158.8754 as 1588754. The
    date must not be in the future: the current UTC date is
    agreed by validators from public time sources at submit
    time, and a future date is rejected outright.

    Validators then fetch the historical rate for that date
    from two independent free sources that need no key:

      1. Frankfurter (api.frankfurter.dev), the European
         Central Bank reference rates;
      2. currency-api (the fawazahmed0 dataset, served date-
         pinned from the jsDelivr CDN).

    Each answer is parsed deterministically in code, and the
    two rates are compared in code too - the agreed rate is
    the mean of the two, in basis points.

    The verdict is about the pin, not about the market:

      MATCH        - both sources returned a rate for the
                     date, the two sources agree within 1%,
                     and the agreed rate is within 1% of the
                     claimed rate
      MISMATCH     - both sources returned a rate and agree
                     with each other, but the agreed rate is
                     more than 1% away from the claimed rate
      INSUFFICIENT - a source returned no rate for the date
                     (a weekend or holiday, an unknown
                     currency, a date too recent for one
                     source to have published), or the two
                     sources disagree with each other by more
                     than 1%

    There is no NOT_FOUND here: a rate is a number, not a
    record, so a missing rate is insufficient evidence, not
    proof of absence. Everything except the fetch itself is
    deterministic. The two fetches are agreed under strict_eq
    as short normalized strings; the comparison against the
    pin is then plain code, and the stored evidence is built
    from the same numbers, so the evidence can never
    disagree with the verdict. No verdict is ever read out
    of a model's free-form answer. A failed fetch is never
    treated as a mismatch: one unreadable source is enough
    to end the check INSUFFICIENT. Fees accrue to the
    contract and can be withdrawn by its owner.
    """

    owner: Address

    check_count: u256
    from_currencies: TreeMap[u256, str]
    to_currencies: TreeMap[u256, str]
    dates: TreeMap[u256, str]
    claimed_rates: TreeMap[u256, str]
    statuses: TreeMap[u256, str]
    evidence_notes: TreeMap[u256, str]

    PENDING = "PENDING"
    MATCH = "MATCH"
    MISMATCH = "MISMATCH"
    INSUFFICIENT = "INSUFFICIENT"

    # Flat fee per check: 0.1 GEN, in wei.
    FEE_WEI = 100000000000000000

    def __init__(self):
        self.owner = gl.message.sender_address
        self.check_count = u256(0)

    @gl.public.write.payable
    def submit_check(
        self,
        from_currency: str,
        to_currency: str,
        date: str,
        claimed_rate_bps: int,
    ) -> int:
        from_currency = from_currency.strip().upper()
        to_currency = to_currency.strip().upper()
        date = date.strip()

        assert _valid_code(from_currency), "currency codes must be three uppercase letters"
        assert _valid_code(to_currency), "currency codes must be three uppercase letters"
        assert from_currency != to_currency, "currencies must differ"
        assert _valid_date(date), "date must look like YYYY-MM-DD"
        assert date >= "1999-01-01", "date too early: rate history starts in 1999"
        assert claimed_rate_bps > 0, "claimed rate must be positive"
        assert claimed_rate_bps <= 100000000, "claimed rate implausibly large"
        assert gl.message.value >= u256(self.FEE_WEI), "check fee underpaid: a check costs 0.1 GEN"

        today = gl.eq_principle.strict_eq(fetch_today)
        assert today != "", "current date could not be read: try again"
        assert date <= today, "date is in the future: checks settle on past rates only"

        cid = self.check_count
        self.from_currencies[cid] = from_currency
        self.to_currencies[cid] = to_currency
        self.dates[cid] = date
        self.claimed_rates[cid] = str(claimed_rate_bps)
        self.statuses[cid] = self.PENDING
        self.evidence_notes[cid] = ""
        self.check_count = cid + u256(1)
        return int(cid)

    @gl.public.write
    def resolve_check(self, check_id: int) -> str:
        cid = u256(check_id)
        assert cid in self.statuses, "unknown check"
        assert self.statuses[cid] == self.PENDING, "check already resolved"

        # Copy storage into locals: non-deterministic blocks may not
        # touch contract storage, they may only capture local values.
        from_c = self.from_currencies[cid]
        to_c = self.to_currencies[cid]
        date = self.dates[cid]
        claimed = int(self.claimed_rates[cid])
        frank_url = (
            "https://api.frankfurter.dev/v1/" + date + "?from=" + from_c + "&to=" + to_c
        )
        api_url = (
            "https://cdn.jsdelivr.net/npm/@fawazahmed0/currency-api@"
            + date
            + "/v1/currencies/"
            + from_c.lower()
            + ".json"
        )

        def fetch_frankfurter() -> str:
            try:
                page = gl.nondet.web.render(frank_url, mode="text")
            except Exception:
                return "BAD"
            return _parse_frankfurter(page, date, to_c)

        frank_raw = gl.eq_principle.strict_eq(fetch_frankfurter)

        def fetch_currency_api() -> str:
            try:
                page = gl.nondet.web.render(api_url, mode="text")
            except Exception:
                return "BAD"
            return _parse_currency_api(page, date, from_c.lower(), to_c.lower())

        api_raw = gl.eq_principle.strict_eq(fetch_currency_api)

        # Deterministic decision from the two agreed answers.
        frank_ok = frank_raw.startswith("OK|")
        api_ok = api_raw.startswith("OK|")
        frank_bps = _read_rate(frank_raw)
        api_bps = _read_rate(api_raw)

        verdict = ""
        note = ""
        if not frank_ok and not api_ok:
            verdict = self.INSUFFICIENT
            note = (
                "Neither Frankfurter nor currency-api returned a rate for "
                + from_c
                + "/"
                + to_c
                + " on "
                + date
                + "; the claim cannot be compared."
            )
        elif not frank_ok:
            verdict = self.INSUFFICIENT
            note = (
                "Currency-api: "
                + _rate_text(api_raw)
                + " ("
                + str(api_bps)
                + " bps). Frankfurter returned no rate for "
                + from_c
                + "/"
                + to_c
                + " on "
                + date
                + "; one source alone cannot settle the claim."
            )
        elif not api_ok:
            verdict = self.INSUFFICIENT
            note = (
                "Frankfurter: "
                + _rate_text(frank_raw)
                + " ("
                + str(frank_bps)
                + " bps). Currency-api returned no rate for "
                + from_c
                + "/"
                + to_c
                + " on "
                + date
                + "; one source alone cannot settle the claim."
            )
        else:
            mean = (frank_bps + api_bps) // 2
            diff = frank_bps - api_bps
            if diff < 0:
                diff = -diff
            base = (
                "Frankfurter: "
                + _rate_text(frank_raw)
                + " ("
                + str(frank_bps)
                + " bps). Currency-api: "
                + _rate_text(api_raw)
                + " ("
                + str(api_bps)
                + " bps). Agreed rate: "
                + str(mean)
                + " bps (mean of the two sources). Claimed: "
                + str(claimed)
                + " bps. Tolerance: 1%."
            )
            if diff * 100 > mean:
                verdict = self.INSUFFICIENT
                note = (
                    base
                    + " The two sources disagree by more than 1%, so no verdict was drawn."
                )
            else:
                gap = mean - claimed
                if gap < 0:
                    gap = -gap
                if gap <= mean // 100:
                    verdict = self.MATCH
                    note = base + " The agreed rate is within 1% of the claimed rate."
                else:
                    verdict = self.MISMATCH
                    note = base + " The agreed rate is more than 1% away from the claimed rate."

        self.statuses[cid] = verdict
        self.evidence_notes[cid] = note
        return verdict

    @gl.public.write
    def withdraw_fees(self, amount_wei: int) -> int:
        # The contract owner collects the accumulated check
        # fees. Nobody else can.
        assert gl.message.sender_address == self.owner, "only the owner can withdraw fees"
        amount = u256(amount_wei)
        assert amount > u256(0), "amount must be positive"
        assert amount <= self.balance, "amount exceeds the collected fees"
        _pay(self.owner, amount)
        return int(self.balance)

    @gl.public.view
    def get_check(self, check_id: int) -> typing.Any:
        cid = u256(check_id)
        assert cid in self.statuses, "unknown check"
        return {
            "id": check_id,
            "from_currency": self.from_currencies[cid],
            "to_currency": self.to_currencies[cid],
            "date": self.dates[cid],
            "claimed_rate_bps": self.claimed_rates[cid],
            "status": self.statuses[cid],
            "evidence": self.evidence_notes[cid],
        }

    @gl.public.view
    def get_status(self, check_id: int) -> str:
        cid = u256(check_id)
        assert cid in self.statuses, "unknown check"
        return self.statuses[cid]

    @gl.public.view
    def get_fee_wei(self) -> int:
        return self.FEE_WEI

    @gl.public.view
    def get_balance(self) -> int:
        return int(self.balance)

    @gl.public.view
    def get_check_count(self) -> int:
        return int(self.check_count)
