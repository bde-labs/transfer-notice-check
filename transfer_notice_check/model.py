from datetime import date
from typing import Any, Dict, List, NamedTuple, Optional

MAX_FILE_BYTES = 1000000
CHECKS = ("notice-timing", "notice-contents", "grace-window", "misdirected-payment")
KINDS = ("sale", "affiliate", "merger", "master_servicer", "fha_assignment")
EXCEPTIONS = ("for_cause", "servicer_bankruptcy", "fdic", "ncua")
NOTICE_KINDS = ("goodbye", "hello", "combined")
CHANGE_KEYS = ("payee", "payment_address", "account_number", "payment_amount")
DIGITS = "0123456789"


class InputError(Exception):
    """The run exits 2 with one stderr line."""


class Finding(NamedTuple):
    file: str
    loan_id: str
    check: str
    severity: str
    message: str


class Notice(NamedTuple):
    index: int
    kind: str
    sent: date
    at_settlement: bool
    contents: Dict[str, Any]


class Payment(NamedTuple):
    pid: str
    due: date
    grace: int
    by: str
    received: date
    forwarded: Optional[date]
    returned: Optional[date]
    late_fee: bool
    reported_late: bool


class Transfer(NamedTuple):
    loan_id: str
    effective: date
    kind: str
    changes: Dict[str, bool]
    exception: Optional[str]
    notices: List[Notice]
    payments: List[Payment]


def parse_date(text: Any) -> Optional[date]:
    """An ISO date written exactly as YYYY-MM-DD, or None. Python versions differ on other spellings, so only this one is read."""
    if not isinstance(text, str) or len(text) != 10 or text[4] != "-" or text[7] != "-":
        return None
    parts = (text[0:4], text[5:7], text[8:10])
    if not all(c in DIGITS for part in parts for c in part):
        return None
    try:
        return date(int(parts[0]), int(parts[1]), int(parts[2]))
    except ValueError:
        return None


def is_word(value: Any) -> bool:
    """A non-empty printable string with no space, safe to print on one output line."""
    return isinstance(value, str) and value != "" and value.isprintable() and " " not in value and len(value) <= 64
