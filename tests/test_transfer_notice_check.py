import copy
import io
import json
import os
import unittest
from typing import Any, Callable, Dict, List, Optional, Tuple, Union

from transfer_notice_check.cli import main

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
SAMPLES = os.path.join(ROOT, "samples")
NL = chr(10)
Doc = Dict[str, Any]


def contents() -> Doc:
    return {"effective_date": "2026-03-01",
            "transferee_contact": {"name": "Birch Loan Servicing", "address": "40 Example Way, Sampletown", "phone": "800-555-0142", "phone_type": "toll_free"},
            "transferor_contact": {"name": "Maple Mortgage Servicing", "address": "12 Sample Street, Exampleville", "phone": "800-555-0118", "phone_type": "toll_free"},
            "transferor_cease_date": "2026-02-28", "transferee_begin_date": "2026-03-01",
            "optional_insurance_statement": True, "terms_unaffected_statement": True}


def notice(kind: str, sent: str, settlement: bool = False) -> Doc:
    return {"kind": kind, "sent_date": sent, "at_settlement": settlement, "contents": contents()}


def payment(due: str = "2026-04-01", grace: int = 15, received: str = "2026-04-10", forwarded: Optional[str] = "2026-05-05",
            returned: Optional[str] = None, by: str = "transferor", fee: bool = False, late: bool = False) -> Doc:
    return {"id": "P-1", "due_date": due, "grace_days": grace, "received_by": by, "received_date": received, "forwarded_date": forwarded,
            "returned_date": returned, "late_fee": fee, "reported_late": late}


def transfer(kind: str = "sale", exception: Optional[str] = None, notices: Optional[List[Doc]] = None, payments: Optional[List[Doc]] = None,
             changes: Optional[Dict[str, bool]] = None) -> Doc:
    flags = {"payee": True, "payment_address": True, "account_number": False, "payment_amount": False}
    flags.update(changes or {})
    return {"loan_id": "LN-1", "effective_date": "2026-03-01", "transfer_kind": kind, "changes": flags, "exception": exception,
            "notices": [notice("goodbye", "2026-02-14"), notice("hello", "2026-03-16")] if notices is None else notices,
            "payments": [] if payments is None else payments}


def run(source: Union[Doc, str, bytes], *flags: str) -> Tuple[int, str, str]:
    if isinstance(source, dict):
        source = json.dumps({"transfers": [source]})
    data = source if isinstance(source, bytes) else source.encode("utf-8")
    out, err = io.StringIO(), io.StringIO()
    code = main(list(flags) + ["t.json"], out, err, lambda path: data)
    return code, out.getvalue(), err.getvalue()


def has(out: str, check: str, severity: str, fragment: str = "") -> bool:
    prefix = "t.json:LN-1 %s %s: " % (check, severity)
    return any(row.startswith(prefix) and fragment in row for row in out.split(NL))


def count(out: str, check: str, severity: str) -> int:
    return sum(1 for row in out.split(NL) if row.startswith("t.json:LN-1 %s %s: " % (check, severity)))


def sample(name: str, *flags: str) -> Tuple[int, str, str]:
    out, err = io.StringIO(), io.StringIO()
    code = main(list(flags) + [os.path.join(SAMPLES, name)], out, err)
    return code, out.getvalue().replace(SAMPLES + os.sep, ""), err.getvalue()


def only(*items: Doc) -> List[Doc]:
    return list(items)


class TransferNoticeCheckTests(unittest.TestCase):
    def assert_clean(self, source: Doc) -> None:
        code, out, _ = run(source)
        self.assertEqual(code, 0, out)
        self.assertEqual(count(out, "notice-timing", "error"), 0, out)

    def assert_timing_error(self, source: Doc, fragment: str) -> None:
        code, out, _ = run(source)
        self.assertEqual(code, 1, out)
        self.assertTrue(has(out, "notice-timing", "error", fragment), out)

    def assert_exit2(self, source: Union[Doc, str, bytes], fragment: str) -> None:
        code, out, err = run(source)
        self.assertEqual((code, out), (2, ""), out)
        self.assertTrue(err.startswith("error: t.json: ") and fragment in err and err.count(NL) == 1, err)

    def test_valid_sample_exits_0_with_one_info_line(self) -> None:
        code, out, _ = sample("valid.json")
        self.assertEqual(code, 0)
        rows = out.strip().split(NL)
        self.assertEqual(len(rows), 2, out)
        self.assertTrue(rows[0].startswith("valid.json:LN-1001 misdirected-payment info: "), out)
        self.assertEqual(rows[1], "files: 1, transfers: 1, errors: 0, warnings: 0")

    def test_late_fee_after_forward_sample_exits_1_on_grace_window(self) -> None:
        code, out, _ = sample("late-fee-after-forward.json")
        self.assertEqual(code, 1)
        self.assertIn("late-fee-after-forward.json:LN-1002 grace-window error: ", out)
        self.assertIn("a late fee was charged", out)

    def test_late_report_after_forward_sample_exits_1_on_grace_window(self) -> None:
        code, out, _ = sample("late-report-after-forward.json")
        self.assertEqual(code, 1)
        self.assertIn("grace-window error: ", out)
        self.assertIn("it was reported late", out)

    def test_broken_transfer_sample_reports_six_errors(self) -> None:
        code, out, _ = sample("broken-transfer.json")
        self.assertEqual(code, 1)
        self.assertEqual(out.strip().split(NL)[-1], "files: 1, transfers: 1, errors: 6, warnings: 0")

    def test_goodbye_14_days_before_is_an_error(self) -> None:
        self.assert_timing_error(transfer(notices=only(notice("goodbye", "2026-02-15"), notice("hello", "2026-03-16"))), "was sent 14 days before")

    def test_goodbye_15_days_before_passes(self) -> None:
        self.assert_clean(transfer())

    def test_hello_16_days_after_is_an_error(self) -> None:
        self.assert_timing_error(transfer(notices=only(notice("goodbye", "2026-02-14"), notice("hello", "2026-03-17"))), "was sent 16 days after")

    def test_hello_15_days_after_passes(self) -> None:
        self.assert_clean(transfer(notices=only(notice("goodbye", "2026-02-14"), notice("hello", "2026-03-16"))))

    def test_missing_goodbye_notice_is_an_error(self) -> None:
        self.assert_timing_error(transfer(notices=only(notice("hello", "2026-03-02"))), "no goodbye notice")

    def test_missing_hello_notice_is_an_error(self) -> None:
        self.assert_timing_error(transfer(notices=only(notice("goodbye", "2026-02-10"))), "no hello notice")

    def test_combined_15_days_before_passes(self) -> None:
        self.assert_clean(transfer(notices=only(notice("combined", "2026-02-14"))))

    def test_combined_14_days_before_is_an_error(self) -> None:
        self.assert_timing_error(transfer(notices=only(notice("combined", "2026-02-15"))), "combined notice (notices[0]) was sent 14 days before")

    def test_for_cause_one_notice_30_days_after_passes(self) -> None:
        self.assert_clean(transfer(exception="for_cause", notices=only(notice("hello", "2026-03-31"))))

    def test_for_cause_one_notice_31_days_after_is_an_error(self) -> None:
        self.assert_timing_error(transfer(exception="for_cause", notices=only(notice("hello", "2026-04-01"))), "sent 31 days after")

    def test_exception_with_no_notice_is_an_error(self) -> None:
        self.assert_timing_error(transfer(exception="fdic", notices=[]), "no notice from either servicer")

    def test_at_settlement_notices_pass_on_any_date(self) -> None:
        self.assert_clean(transfer(notices=only(notice("goodbye", "2026-02-28", True), notice("hello", "2026-06-01", True))))

    def test_affiliate_with_no_changes_and_no_notices_passes(self) -> None:
        self.assert_clean(transfer(kind="affiliate", notices=[], changes={"payee": False, "payment_address": False}))

    def test_affiliate_with_a_change_and_no_notices_is_an_error(self) -> None:
        self.assert_timing_error(transfer(kind="affiliate", notices=[], changes={"payee": False}), "no goodbye notice")

    def test_fha_assignment_needs_no_hello_notice(self) -> None:
        self.assert_clean(transfer(kind="fha_assignment", notices=only(notice("goodbye", "2026-02-14"))))

    def test_fha_assignment_still_needs_a_goodbye_notice(self) -> None:
        self.assert_timing_error(transfer(kind="fha_assignment", notices=[]), "no goodbye notice")

    def test_hello_before_the_effective_date_is_a_warning(self) -> None:
        code, out, _ = run(transfer(notices=only(notice("goodbye", "2026-02-14"), notice("hello", "2026-02-20"))))
        self.assertEqual(code, 0, out)
        self.assertTrue(has(out, "notice-timing", "warning", "hello notice (notices[1]) was sent 9 days before"), out)

    def test_goodbye_after_the_effective_date_is_a_warning_and_an_error(self) -> None:
        code, out, _ = run(transfer(notices=only(notice("goodbye", "2026-03-05"), notice("hello", "2026-03-16"))))
        self.assertEqual(code, 1, out)
        self.assertTrue(has(out, "notice-timing", "error", "was sent 4 days after"), out)
        self.assertTrue(has(out, "notice-timing", "warning", "goodbye notice (notices[0]) was sent 4 days after"), out)

    def test_payment_on_the_last_on_time_day_with_a_late_fee_is_an_error(self) -> None:
        code, out, _ = run(transfer(payments=only(payment(received="2026-04-16", fee=True))))
        self.assertEqual(code, 1, out)
        self.assertTrue(has(out, "grace-window", "error", "a late fee was charged"), out)

    def test_payment_on_day_60_of_the_window_with_a_late_fee_is_an_error(self) -> None:
        code, out, _ = run(transfer(payments=only(payment(due="2026-04-20", received="2026-04-29", fee=True))))
        self.assertEqual((code, count(out, "grace-window", "error")), (1, 1), out)

    def test_payment_on_day_61_gets_no_grace_window_finding(self) -> None:
        _, out, _ = run(transfer(payments=only(payment(due="2026-04-20", received="2026-04-30", fee=True))))
        self.assertEqual(count(out, "grace-window", "error"), 0, out)

    def test_payment_after_the_grace_period_gets_no_grace_window_finding(self) -> None:
        _, out, _ = run(transfer(payments=only(payment(due="2026-03-01", received="2026-03-20", fee=True))))
        self.assertEqual(count(out, "grace-window", "error"), 0, out)

    def test_reported_late_in_the_window_is_an_error(self) -> None:
        code, out, _ = run(transfer(payments=only(payment(late=True))))
        self.assertEqual(code, 1, out)
        self.assertTrue(has(out, "grace-window", "error", "it was reported late"), out)

    def test_payment_received_by_the_transferee_gets_no_finding(self) -> None:
        _, out, _ = run(transfer(payments=only(payment(by="transferee", fee=True, forwarded=None))))
        self.assertEqual(out.strip(), "files: 1, transfers: 1, errors: 0, warnings: 0", out)

    def test_payment_with_no_flags_gets_no_grace_window_finding(self) -> None:
        _, out, _ = run(transfer(payments=only(payment(forwarded="2027-01-01"))))
        self.assertEqual(count(out, "grace-window", "error"), 0, out)

    def test_cease_date_two_days_before_begin_date_is_an_error(self) -> None:
        bad = transfer()
        bad["notices"][0]["contents"]["transferor_cease_date"] = "2026-02-27"
        code, out, _ = run(bad)
        self.assertEqual(code, 1, out)
        self.assertTrue(has(out, "notice-contents", "error", "neither the same day as nor the day after"), out)

    def test_begin_date_equal_to_cease_date_passes(self) -> None:
        good = transfer()
        good["notices"][0]["contents"]["transferor_cease_date"] = "2026-03-01"
        self.assertEqual(run(good)[0], 0)

    def test_contents_effective_date_mismatch_is_an_error(self) -> None:
        bad = transfer()
        bad["notices"][1]["contents"]["effective_date"] = "2026-03-02"
        code, out, _ = run(bad)
        self.assertEqual(code, 1, out)
        self.assertTrue(has(out, "notice-contents", "error", "says the effective date is 2026-03-02 but the transfer's is 2026-03-01"), out)

    def test_local_phone_type_is_an_error(self) -> None:
        bad = transfer()
        bad["notices"][0]["contents"]["transferor_contact"]["phone_type"] = "local"
        code, out, _ = run(bad)
        self.assertEqual(code, 1, out)
        self.assertTrue(has(out, "notice-contents", "error", "transferor_contact has a phone_type"), out)

    def test_contact_without_a_name_is_an_error(self) -> None:
        bad = transfer()
        bad["notices"][0]["contents"]["transferee_contact"]["name"] = " "
        code, out, _ = run(bad)
        self.assertEqual(code, 1, out)
        self.assertTrue(has(out, "notice-contents", "error", "transferee_contact has no name"), out)

    def test_missing_terms_statement_is_an_error(self) -> None:
        bad = transfer()
        del bad["notices"][0]["contents"]["terms_unaffected_statement"]
        code, out, _ = run(bad)
        self.assertEqual(code, 1, out)
        self.assertTrue(has(out, "notice-contents", "error", "no terms_unaffected_statement"), out)

    def test_false_insurance_statement_is_an_error(self) -> None:
        bad = transfer()
        bad["notices"][0]["contents"]["optional_insurance_statement"] = False
        self.assertTrue(has(run(bad)[1], "notice-contents", "error", "no optional_insurance_statement"))

    def test_notice_with_no_contents_misses_all_six_items(self) -> None:
        bad = transfer()
        del bad["notices"][0]["contents"]
        code, out, _ = run(bad)
        self.assertEqual((code, count(out, "notice-contents", "error")), (1, 6), out)

    def test_payment_neither_forwarded_nor_returned_is_an_error(self) -> None:
        code, out, _ = run(transfer(payments=only(payment(forwarded=None))))
        self.assertEqual(code, 1, out)
        self.assertTrue(has(out, "misdirected-payment", "error", "neither forwarded nor returned"), out)

    def test_payment_both_forwarded_and_returned_is_an_error(self) -> None:
        code, out, _ = run(transfer(payments=only(payment(returned="2026-04-12"))))
        self.assertEqual(code, 1, out)
        self.assertTrue(has(out, "misdirected-payment", "error", "both a forwarded_date and a returned_date"), out)

    def test_returned_payment_is_an_info_line_with_the_days(self) -> None:
        code, out, _ = run(transfer(payments=only(payment(forwarded=None, returned="2026-04-11"))))
        self.assertEqual(code, 0, out)
        self.assertTrue(has(out, "misdirected-payment", "info", "was returned on 2026-04-11, 1 day later"), out)

    def test_forward_date_before_receipt_is_an_error(self) -> None:
        code, out, _ = run(transfer(payments=only(payment(forwarded="2026-04-09"))))
        self.assertEqual(code, 1, out)
        self.assertTrue(has(out, "misdirected-payment", "error", "is earlier"), out)

    def test_payment_before_the_effective_date_is_not_misdirected(self) -> None:
        _, out, _ = run(transfer(payments=only(payment(due="2026-02-01", received="2026-02-05", forwarded=None))))
        self.assertEqual(count(out, "misdirected-payment", "error"), 0, out)

    def test_invalid_json_exits_2(self) -> None:
        self.assert_exit2("{not json", "not valid JSON")

    def test_nan_exits_2(self) -> None:
        self.assert_exit2('{"transfers": NaN}', "not valid JSON")

    def test_very_deep_nesting_exits_2(self) -> None:
        self.assert_exit2("[" * 200000, "not valid JSON")

    def test_missing_effective_date_exits_2(self) -> None:
        bad = transfer()
        del bad["effective_date"]
        self.assert_exit2(bad, "transfers[0]: missing key 'effective_date'")

    def test_date_not_written_as_iso_exits_2(self) -> None:
        bad = transfer()
        bad["effective_date"] = "20260301"
        self.assert_exit2(bad, "effective_date: not a date written as YYYY-MM-DD")

    def test_impossible_date_exits_2(self) -> None:
        bad = transfer(notices=only(notice("goodbye", "2026-02-30")))
        self.assert_exit2(bad, "notices[0].sent_date: not a date")

    def test_unknown_transfer_kind_exits_2(self) -> None:
        bad = transfer()
        bad["transfer_kind"] = "swap"
        self.assert_exit2(bad, "transfer_kind: expected one of")

    def test_loan_id_with_a_space_exits_2(self) -> None:
        bad = transfer()
        bad["loan_id"] = "LN 1"
        self.assert_exit2(bad, "loan_id: expected a short word")

    def test_flag_that_is_not_true_or_false_exits_2(self) -> None:
        bad = transfer(payments=only(payment()))
        bad["payments"][0]["late_fee"] = "yes"
        self.assert_exit2(bad, "late_fee: expected true or false")

    def test_empty_transfers_list_exits_2(self) -> None:
        self.assert_exit2('{"transfers": []}', "at least one transfer")

    def test_empty_file_exits_2(self) -> None:
        self.assert_exit2("  ", "the file is empty")

    def test_invalid_utf8_exits_2(self) -> None:
        self.assert_exit2(b"{" + bytes([255]) + b"}", "not valid UTF-8")

    def test_unreadable_file_exits_2(self) -> None:
        out, err = io.StringIO(), io.StringIO()
        code = main(["no-such-file.json"], out, err)
        self.assertEqual((code, out.getvalue(), err.getvalue()), (2, "", "error: no-such-file.json: cannot read the file" + NL))

    def test_usage_errors_exit_2_with_one_stderr_line(self) -> None:
        for argv in ([], ["--json"], ["--nope", "a.json"], ["--json", "--json", "a.json"]):
            out, err = io.StringIO(), io.StringIO()
            code = main(argv, out, err, lambda path: b"")
            self.assertEqual((code, out.getvalue(), err.getvalue()), (2, "", "error: expected [--json] FILE..." + NL), argv)

    def test_json_output_has_summary_and_findings(self) -> None:
        code, out, _ = run(transfer(payments=only(payment(fee=True))), "--json")
        data = json.loads(out)
        self.assertEqual(code, 1)
        self.assertEqual(sorted(data), ["findings", "summary"])
        self.assertEqual(data["summary"], "files: 1, transfers: 1, errors: 1, warnings: 0")
        self.assertEqual(sorted(data["findings"][0]), ["check", "file", "loan_id", "message", "severity"])

    def test_two_files_are_both_counted_and_a_bad_second_file_exits_2(self) -> None:
        good = json.dumps({"transfers": [transfer(), transfer()]}).encode("utf-8")
        files: Dict[str, bytes] = {"a.json": good, "b.json": good, "c.json": b"[]"}
        out, err = io.StringIO(), io.StringIO()
        self.assertEqual(main(["a.json", "b.json"], out, err, lambda path: files[path]), 0)
        self.assertEqual(out.getvalue().strip(), "files: 2, transfers: 4, errors: 0, warnings: 0")
        out, err = io.StringIO(), io.StringIO()
        self.assertEqual(main(["a.json", "c.json"], out, err, lambda path: files[path]), 2)
        self.assertEqual((out.getvalue(), err.getvalue()), ("", "error: c.json: the file: expected an object" + NL))


if __name__ == "__main__":
    unittest.main()
