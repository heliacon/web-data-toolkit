# Milestone gate: Web Data Toolkit v1.4

Date: 28 and 29 December 2026. Branch `v1.4`. Diff: v1.3.1 to f3f03c8, plus this report. Skill: SKILL-milestone-gate (no project override).

## Entry criteria

| Criterion | Result | Evidence |
|---|---|---|
| Test suite green, no unexplained skips | PASS | 703 tests on Python 3.9, 3.12 and 3.14, nothing left open. The website tests skip themselves on 3.9 and 3.14, which don't have the packages in site/requirements.txt |
| No open Critical or High bugs | PASS | All found in v1.4 are closed. Open: BUG-1248 (Low, its fix is with the ChatGPT plugin work) |
| Working tree clean, work committed | PASS | git status empty at f3f03c8 |
| Scope statement exists | PASS | docs/ROADMAP.md, v1.4 scope statement, S31 to S62 |

## Track A: Engineering

| Item | Result | Evidence |
|---|---|---|
| A1 Decisions written down | PASS | docs/decisions.md, up to D31 |
| A1 No circular dependencies or layering violations | PASS | tests/test_files.py holds the modules that may import each other, and no report module fetches |
| A1 Known debt with a repayment note | PASS | docs/decisions.md Known debt: real BigQuery, a real GA4 file, and a limit in `where_it_changed` when half the days are missing |
| A2 Critical and High findings fixed | PASS | Every stage had an independent review. The last one failed stage 7 with 6 High, was run again on 206e023, cb06879 and 4b0d54c, and passed BUG-1290, 1291, 1294, 1295 and 1296 |
| A2 Medium findings fixed or ticketed | PASS | All fixed (BUG-1297, 1300). After the last review one Low was fixed in f3f03c8, with a test and no separate review, and one is in Known debt |
| A2 Pre-commit hooks never bypassed | N/A | No hooks in the repository; no commit message has --no-verify |
| A3 Threat model delta reviewed | PASS | New: files that people give it, a webhook, a form that writes to the config, tools in the browser. The webhook address is never printed and must be https, redirects aren't followed, the form only takes posts from its own page, and the browser tools can't send or keep a file |
| A3 Secrets scan clean, history and tree | PASS | gitleaks at 4b0d54c: no leaks; no credential or database file tracked |
| A3 Dependency audit | PASS | pip-audit on both requirements files: no known vulnerabilities. Neither file changed |
| A3 Input validation re-reviewed | PASS | 488 broken configs and wrong arguments: 0 tracebacks. Redacted packs of 11 new reports and playbooks: no search left in them |
| A3 No Critical or High security findings open | PASS | None |
| A4 Full suite green in a fresh copy | PASS | Fresh clone at f3f03c8: 703 on Python 3.12, none skipped |
| A4 Regression checks | PASS | BigQuery SQL on DuckDB: 1,221 results the same as SQLite. The search appearance queries can't run on the simulator. Rows in another order: 639 the same. Figures counted again without the toolkit's SQL: 5,085, none differ (on cb06879) |
| A4 New behaviour has tests | PASS | docs/ROADMAP.md, Evidence for v1.4. The tests added after the recheck fail on the code before it |
| A4 Flaky tests quarantined, not deleted | PASS | None seen |
| A5 No new WCAG 2.2 AA violations | PASS | accesslint: dashboard, home, report finder and file analyser 0. One contrast fault in the browser tools, fixed. What's left: "focus-order" on scrolling regions, a false alarm as in v1.3.0, and a status line for screen readers outside the landmarks, which isn't an AA rule |
| A5 Alt text and keyboard path | PASS | Charts have role=img and a label; scrolling charts and tables take focus |

## Track B: Product

| Item | Result | Evidence |
|---|---|---|
| B1 Maps to the roadmap, scope drift written down | PASS | S31 to S62 are the outside review's points and the additions they need, in one release as Pete decided on 28 December |
| B1 Now, Next, Later still true | PASS | Now: publish v1.4. Next: a real BigQuery export and a real GA4 file |
| B2 Criteria traced to evidence | PASS | docs/ROADMAP.md, Evidence for v1.4, S31 to S62 |
| B2 Won't-have list respected | PASS | No score, no promised gains, no connection to other services. Their data comes in as files |
| B3 Persona missions unaided | PASS | 10 missions with only the docs. 7 passed at 00c5702. The other three (monthly report, several sites, alerts) passed at 0fc0345 after fixes |
| B3 Friction and defects filed | PASS | BUG-1298 and 27 frictions: 26 fixed, and one left on purpose (`update_recovery` lists every page group) |
| B4 Rendered at narrow and wide widths | PASS | Home page, guides, dashboard, monthly report and sites page at 1280 and 375 px, and the 39 preview pages at 375 px: no overflow and no script errors |
| B4 Pete's sign-off on the visuals | PASS | Asked on 29 December 2026 whether the preview looks right and whether to push, merge and release, with a preview of the new pages, the tools and sample reports. Pete: "lets release v1.4" |
| B5 Docs match | PASS | tests/test_docs.py checks quoted output, messages and counts. The alert script in the guide runs in a test |
| B5 Tracker clean, fixes closed with learning | PASS | BUG-1282 to BUG-1301 of this project are closed with a green check, the High ones with an independent verdict |
| B5 Copy follows the writing voice | PASS | Written to it. tests/test_docs.py |

Not tested: real BigQuery, a real GA4 export, a real cron job and its notification, Safari and Firefox, and the new GitHub job, which first runs on the push.

## Verdict

**PASSED** on 29 December 2026.
