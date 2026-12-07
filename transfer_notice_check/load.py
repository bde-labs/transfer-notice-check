import json
from typing import Any, Dict, List, Optional

from .model import (CHANGE_KEYS, EXCEPTIONS, KINDS, NOTICE_KINDS, InputError, Notice, Payment, Transfer, is_word, parse_date)

TRANSFER_KEYS = ("loan_id", "effective_date", "transfer_kind", "changes", "exception", "notices", "payments")
NOTICE_KEYS = ("kind", "sent_date", "at_settlement")
PAYMENT_KEYS = ("id", "due_date", "grace_days", "received_by", "received_date", "forwarded_date", "returned_date", "late_fee", "reported_late")


def need(obj: Any, keys: Any, where: str) -> Dict[str, Any]:
    if not isinstance(obj, dict):
        raise InputError("%s: expected an object" % where)
    for key in keys:
        if key not in obj:
            raise InputError("%s: missing key '%s'" % (where, key))
    return obj


def need_date(value: Any, where: str, nullable: bool = False) -> Any:
    if value is None and nullable:
        return None
    found = parse_date(value)
    if found is None:
        raise InputError("%s: not a date written as YYYY-MM-DD" % where)
    return found


def need_bool(value: Any, where: str) -> bool:
    if not isinstance(value, bool):
        raise InputError("%s: expected true or false" % where)
    return value


def need_choice(value: Any, choices: Any, where: str) -> str:
    if not isinstance(value, str) or value not in choices:
        raise InputError("%s: expected one of %s" % (where, ", ".join(choices)))
    return value


def load_notice(index: int, raw: Any, where: str) -> Notice:
    where = "%s.notices[%d]" % (where, index)
    obj = need(raw, NOTICE_KEYS, where)
    contents = obj.get("contents", {})
    if not isinstance(contents, dict):
        raise InputError("%s.contents: expected an object" % where)
    return Notice(index, need_choice(obj["kind"], NOTICE_KINDS, where + ".kind"), need_date(obj["sent_date"], where + ".sent_date"),
                  need_bool(obj["at_settlement"], where + ".at_settlement"), contents)


def load_payment(index: int, raw: Any, where: str) -> Payment:
    where = "%s.payments[%d]" % (where, index)
    obj = need(raw, PAYMENT_KEYS, where)
    if not is_word(obj["id"]):
        raise InputError("%s.id: expected a short word with no spaces" % where)
    grace = obj["grace_days"]
    if isinstance(grace, bool) or not isinstance(grace, int) or grace < 0 or grace > 366:
        raise InputError("%s.grace_days: expected a whole number from 0 to 366" % where)
    return Payment(obj["id"], need_date(obj["due_date"], where + ".due_date"), grace, need_choice(obj["received_by"], ("transferor", "transferee"), where + ".received_by"),
                   need_date(obj["received_date"], where + ".received_date"), need_date(obj["forwarded_date"], where + ".forwarded_date", True),
                   need_date(obj["returned_date"], where + ".returned_date", True), need_bool(obj["late_fee"], where + ".late_fee"),
                   need_bool(obj["reported_late"], where + ".reported_late"))


def load_transfer(index: int, raw: Any) -> Transfer:
    where = "transfers[%d]" % index
    obj = need(raw, TRANSFER_KEYS, where)
    if not is_word(obj["loan_id"]):
        raise InputError("%s.loan_id: expected a short word with no spaces" % where)
    changes = need(obj["changes"], CHANGE_KEYS, where + ".changes")
    flags = {key: need_bool(changes[key], "%s.changes.%s" % (where, key)) for key in CHANGE_KEYS}
    exception: Optional[str] = None
    if obj["exception"] is not None:
        exception = need_choice(obj["exception"], EXCEPTIONS, where + ".exception")
    for key in ("notices", "payments"):
        if not isinstance(obj[key], list):
            raise InputError("%s.%s: expected a list" % (where, key))
    return Transfer(obj["loan_id"], need_date(obj["effective_date"], where + ".effective_date"), need_choice(obj["transfer_kind"], KINDS, where + ".transfer_kind"),
                    flags, exception, [load_notice(i, n, where) for i, n in enumerate(obj["notices"])],
                    [load_payment(i, p, where) for i, p in enumerate(obj["payments"])])


def load_transfers(text: str) -> List[Transfer]:
    """Parse one file's text. Anything that is not the documented shape raises InputError."""
    try:
        doc = json.loads(text, parse_constant=reject_constant)
    except (ValueError, RecursionError):
        raise InputError("not valid JSON")
    obj = need(doc, ("transfers",), "the file")
    if not isinstance(obj["transfers"], list) or not obj["transfers"]:
        raise InputError("transfers: expected a list with at least one transfer")
    return [load_transfer(i, t) for i, t in enumerate(obj["transfers"])]


def reject_constant(name: str) -> Any:
    raise ValueError(name)
