from datetime import date, timedelta
from typing import Any, List, Optional, Tuple

from .model import Notice, Payment, Transfer, parse_date

Row = Tuple[str, str, str]
EXEMPT_KINDS = ("affiliate", "merger", "master_servicer")
WINDOW_DAYS = 60
STATEMENTS = ("optional_insurance_statement", "terms_unaffected_statement")


def days(later: date, earlier: date) -> int:
    return (later - earlier).days


def plural(n: int) -> str:
    return "%d day" % n if abs(n) == 1 else "%d days" % n


def before_ok(notice: Notice, effective: date) -> bool:
    return notice.at_settlement or days(effective, notice.sent) >= 15


def after_ok(notice: Notice, effective: date, limit: int) -> bool:
    return notice.at_settlement or days(notice.sent, effective) <= limit


def ahead(notice: Notice, effective: date) -> str:
    gap = days(effective, notice.sent)
    return "%s before the effective date" % plural(gap) if gap >= 0 else "%s after the effective date" % plural(-gap)


def required_notice(t: Transfer) -> bool:
    return not (t.kind in EXEMPT_KINDS and not any(t.changes.values()))


def exception_rows(t: Transfer) -> List[Row]:
    if any(after_ok(n, t.effective, 30) for n in t.notices):
        return []
    if not t.notices:
        return [("notice-timing", "error", "%s transfer: no notice from either servicer (one is due within 30 days after the effective date)" % t.exception)]
    first = min(t.notices, key=lambda n: n.sent)
    return [("notice-timing", "error", "%s transfer: the earliest notice (notices[%d]) was sent %s, but at most 30 days after is allowed" % (t.exception, first.index, ahead(first, t.effective)))]


def late_row(name: str, notices: List[Notice], effective: date, rule: str, pick: Any) -> Row:
    if not notices:
        return ("notice-timing", "error", "no %s notice (%s)" % (name, rule))
    chosen = pick(notices, key=lambda n: n.sent)
    return ("notice-timing", "error", "%s notice (notices[%d]) was sent %s (%s)" % (name, chosen.index, ahead(chosen, effective), rule))


def default_rows(t: Transfer) -> List[Row]:
    of = lambda kind: [n for n in t.notices if n.kind == kind]
    goodbye, hello, combined = of("goodbye"), of("hello"), of("combined")
    goodbye_ok = any(before_ok(n, t.effective) for n in goodbye)
    hello_ok = any(after_ok(n, t.effective, 15) for n in hello) or t.kind == "fha_assignment"
    combined_ok = any(before_ok(n, t.effective) for n in combined)
    if combined_ok or (goodbye_ok and hello_ok):
        return []
    if combined and not goodbye and not hello:
        return [late_row("combined", combined, t.effective, "at least 15 days before is required", min)]
    rows: List[Row] = []
    if not goodbye_ok:
        rows.append(late_row("goodbye", goodbye, t.effective, "at least 15 days before is required", min))
    if not hello_ok:
        rows.append(late_row("hello", hello, t.effective, "at most 15 days after is allowed", max))
    return rows


def wrong_kind_rows(t: Transfer) -> List[Row]:
    rows: List[Row] = []
    for n in t.notices:
        if n.at_settlement:
            continue
        if n.kind == "hello" and n.sent < t.effective:
            rows.append(("notice-timing", "warning", "hello notice (notices[%d]) was sent %s; a hello notice comes from the new servicer on or after the effective date" % (n.index, ahead(n, t.effective))))
        if n.kind == "goodbye" and n.sent > t.effective:
            rows.append(("notice-timing", "warning", "goodbye notice (notices[%d]) was sent %s; a goodbye notice comes from the old servicer before the effective date" % (n.index, ahead(n, t.effective))))
    return rows


def timing_rows(t: Transfer) -> List[Row]:
    rows: List[Row] = []
    if required_notice(t):
        rows = exception_rows(t) if t.exception is not None else default_rows(t)
    return rows + wrong_kind_rows(t)


def contact_problems(value: Any) -> List[str]:
    if not isinstance(value, dict):
        return ["is missing"]
    found = ["has no %s" % key for key in ("name", "address", "phone") if not (isinstance(value.get(key), str) and value.get(key, "").strip() != "")]
    if value.get("phone_type") not in ("toll_free", "collect"):
        found.append("has a phone_type that is not toll_free or collect")
    return found


def contents_rows(t: Transfer, n: Notice) -> List[Row]:
    c = n.contents
    tag = "%s notice (notices[%d])" % (n.kind, n.index)
    rows: List[Row] = []

    def error(text: str) -> None:
        rows.append(("notice-contents", "error", "%s %s" % (tag, text)))

    stated = parse_date(c.get("effective_date"))
    if stated is None:
        error("has no valid effective_date")
    elif stated != t.effective:
        error("says the effective date is %s but the transfer's is %s" % (stated.isoformat(), t.effective.isoformat()))
    for key in ("transferee_contact", "transferor_contact"):
        for problem in contact_problems(c.get(key)):
            error("%s %s" % (key, problem))
    cease, begin = parse_date(c.get("transferor_cease_date")), parse_date(c.get("transferee_begin_date"))
    if cease is None or begin is None:
        error("has no valid transferor_cease_date and transferee_begin_date")
    elif begin != cease and begin != cease + timedelta(days=1):
        error("has transferee_begin_date %s, which is neither the same day as nor the day after transferor_cease_date %s" % (begin.isoformat(), cease.isoformat()))
    for key in STATEMENTS:
        if c.get(key) is not True:
            error("has no %s (it must be true)" % key)
    return rows


def window_last(t: Transfer) -> date:
    return t.effective + timedelta(days=WINDOW_DAYS - 1)


def grace_rows(t: Transfer, p: Payment) -> List[Row]:
    on_time = p.received <= p.due + timedelta(days=p.grace)
    if p.by != "transferor" or not (t.effective <= p.received <= window_last(t)) or not on_time:
        return []
    said = [text for text, flag in (("a late fee was charged", p.late_fee), ("it was reported late", p.reported_late)) if flag]
    if not said:
        return []
    return [("grace-window", "error", "payment %s reached the old servicer on %s, on time (due %s plus %s of grace) and inside the 60-day window, but %s" % (
        p.pid, p.received.isoformat(), p.due.isoformat(), plural(p.grace), " and ".join(said)))]


def misdirected_rows(t: Transfer, p: Payment) -> List[Row]:
    if p.by != "transferor" or p.received < t.effective:
        return []
    start = "payment %s reached the old servicer on %s" % (p.pid, p.received.isoformat())
    if p.forwarded is None and p.returned is None:
        return [("misdirected-payment", "error", "%s and was neither forwarded nor returned" % start)]
    if p.forwarded is not None and p.returned is not None:
        return [("misdirected-payment", "error", "%s and has both a forwarded_date and a returned_date" % start)]
    how, when = ("forwarded", p.forwarded) if p.forwarded is not None else ("returned", p.returned)
    assert when is not None
    gap = days(when, p.received)
    if gap < 0:
        return [("misdirected-payment", "error", "%s but its %s date %s is earlier" % (start, how, when.isoformat()))]
    return [("misdirected-payment", "info", "%s and was %s on %s, %s later (the rule says promptly and sets no number of days)" % (start, how, when.isoformat(), plural(gap)))]


def check_transfer(t: Transfer) -> List[Row]:
    rows = timing_rows(t)
    for n in t.notices:
        rows.extend(contents_rows(t, n))
    for p in t.payments:
        rows.extend(grace_rows(t, p))
    for p in t.payments:
        rows.extend(misdirected_rows(t, p))
    return rows
