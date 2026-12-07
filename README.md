# transfer-notice-check

Find where a mortgage servicing-transfer timeline breaks the federal transfer rule (RESPA section 6, 12 CFR 1024.33): late letters, missing items, in-window late fees.

[![Checks](https://github.com/bde-labs/transfer-notice-check/actions/workflows/checks.yml/badge.svg)](https://github.com/bde-labs/transfer-notice-check/actions/workflows/checks.yml) ![Python 3.9+](https://img.shields.io/badge/python-3.9%2B-blue) ![Zero Dependencies](https://img.shields.io/badge/dependencies-none-brightgreen) ![MIT License](https://img.shields.io/badge/license-MIT-green)

## Quickstart

Run directly with `uvx` or install with `pipx` (Python 3.9+, zero dependencies):

```sh
# Run without installing
uvx --from git+https://github.com/bde-labs/transfer-notice-check transfer-notice-check timeline.json

# Or install as a CLI command
pipx install git+https://github.com/bde-labs/transfer-notice-check
transfer-notice-check timeline.json

# Or clone the repository and run the module on the bundled synthetic samples
git clone https://github.com/bde-labs/transfer-notice-check.git && cd transfer-notice-check
python3 -B -m transfer_notice_check samples/valid.json
python3 -B -m transfer_notice_check --json samples/broken-transfer.json
bash check
```

Output of `python3 -B -m transfer_notice_check samples/late-fee-after-forward.json` (exit code 1):

```text
samples/late-fee-after-forward.json:LN-1002 grace-window error: payment P-1 reached the old servicer on 2026-04-10, on time (due 2026-04-01 plus 15 days of grace) and inside the 60-day window, but a late fee was charged
samples/late-fee-after-forward.json:LN-1002 misdirected-payment info: payment P-1 reached the old servicer on 2026-04-10 and was forwarded on 2026-05-05, 25 days later (the rule says promptly and sets no number of days)
files: 1, transfers: 1, errors: 1, warnings: 0
```

An offline checker for made-up mortgage servicing-transfer timelines. A timeline is a JSON file that says when a loan's servicing moves from one company (the old servicer, or transferor) to another (the new servicer, or transferee), when each "goodbye" and "hello" letter went out, what the letters said, and what happened to the borrower's payments around the move. The checker lists each place the timeline breaks the federal transfer rule, RESPA section 6 as written in Regulation X, 12 CFR 1024.33, with the loan ID and a plain reason. It only reads the files you name: no network, nothing is written or fixed.

**This is an engineering demo on made-up data. It is not legal advice and not a compliance review. A clean run does not mean a transfer complies.** State rules and investor guidelines are not checked. Every loan, servicer, address and phone number in the samples is invented.

## Run

```
python3 -B -m transfer_notice_check [--json] FILE...
bash check
```

Each file is JSON: `{"transfers": [ ... ]}`. Output is one line per finding, `<file>:<loan_id> <check-id> <severity>: <message>`, then a summary line. Exit 1 if any finding is an `error`, 0 otherwise, and 2 (nothing on stdout) for an unreadable, empty, oversized or invalid file or a usage error. The rules, the input shape and the output are fixed by the code and its tests.

## Date convention

Days are calendar days. "At least 15 days before" means the effective date minus the sent date is 15 or more. "No more than 15 days after" means the sent date minus the effective date is 15 or fewer. The 60-day window runs from the effective date (day 1) through the effective date plus 59 days. The recorded `sent_date` is taken as the date the notice was provided. The rule does not say whether that means mailing or delivery, so the checker does not try to tell them apart.

## Checks

- `notice-timing` (1024.33(b)(1) to (b)(3)): the old servicer's goodbye notice at least 15 days before the effective date, the new servicer's hello notice no more than 15 days after, or one combined notice at least 15 days before. With an exception (`for_cause`, `servicer_bankruptcy`, `fdic`, `ncua`) one notice from either servicer up to 30 days after is enough. A notice marked `at_settlement` is always on time. Affiliate, merger and master-servicer transfers need no notice only when none of the four borrower-visible `changes` is true. An `fha_assignment` needs no hello notice, but the goodbye rule still applies. A hello notice sent before the effective date, or a goodbye notice sent after it, is also a warning.
- `notice-contents` (1024.33(b)(4)): every notice must carry six items: the effective date (matching the transfer's), the new servicer's contact, the old servicer's contact (each with a name, an address and a toll-free or collect phone), the date the old servicer stops taking payments together with the date the new servicer starts (the start must be the same day or the next day), a statement about optional insurance, and a statement that the terms of the loan are not affected. The checker tests that the items are present, not their wording.
- `grace-window` (1024.33(c)(1)): a payment sent to the old servicer inside the 60-day window, on or before its due date plus the grace period, must not carry a late fee and must not be reported late, however late the old servicer forwards it. The statute (12 U.S.C. 2605(d)) says "before the due date" while Regulation X says "on or before the due date (including any grace period)"; the checker uses the regulation's test.
- `misdirected-payment` (1024.33(c)(2)): a payment the old servicer received on or after the effective date must be forwarded or returned, and only one of the two. The rule says "promptly" and gives no number of days, so the elapsed days are printed as `info` and nothing is enforced.

Not covered: loss mitigation after a transfer, escrow and force-placed insurance transfers, document handoff, state notice rules, reverse-mortgage servicing disclosures, and writing or fixing letters.

Sources: 12 CFR 1024.33 and its official interpretation, and CFPB Supervisory Highlights (Winter 2013, Issues 22 and 30), which describe late hello letters, wrong transfer dates and late fees charged on in-window payments.

## Contributing

Bug reports and ideas are welcome. Open an issue at https://github.com/bde-labs/transfer-notice-check/issues or start a thread at https://github.com/bde-labs/transfer-notice-check/discussions. Run `bash check` before you send a pull request.
