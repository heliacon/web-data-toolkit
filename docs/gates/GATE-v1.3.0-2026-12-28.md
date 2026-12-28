# Milestone gate: Web Data Toolkit v1.3.0

Date: 27 and 28 December 2026. Branch `release-1.3.0`, from `main` at c3a3488. Diff: v1.2.1 to this branch. Skill:
SKILL-milestone-gate (no project override).

## Entry criteria

| Criterion | Result | Evidence |
|---|---|---|
| Test suite green, no unexplained skips | PASS | 329 passed at c3a3488, 347 at the end of the gate |
| No open Critical or High bugs | PASS | None at the start. BUG-1251, 1252 and 1255 (High) were found by this gate and fixed in it |
| Working tree clean, work committed | PASS | git status empty |
| Scope statement exists | PASS | docs/ROADMAP.md, v1.3 scope statement, S25 to S30 |

## Track A: Engineering

| Item | Result | Evidence |
|---|---|---|
| A1 Decisions written down | PASS | docs/decisions.md D13 to D17 |
| A1 No circular dependencies or layering violations | PASS | insights.py registers its reports in reports.REPORTS; pages.py and insights.py are called from run.py; the playbooks' break check is imported inside the function that uses it |
| A1 Known debt with a repayment note | PASS | docs/decisions.md Known debt: the v1.3 reports on a real BigQuery export, the GA4 join with a real file |
| A2 Critical and High findings fixed | PASS | Independent review of v1.2.1..c3a3488: 1 High (redacted packs held queries, BUG-1252). Its recheck of the fix found a second leak and a dashboard crash (BUG-1255). All fixed |
| A2 Medium findings fixed or ticketed | PASS | All fixed (BUG-1253, BUG-1255). Third review, 15b6873..b2d2db5: PASS with 4 Low, fixed after it. That last commit has tests and no separate review |
| A2 Pre-commit hooks never bypassed | N/A | No hooks in the repository; no commit message has --no-verify |
| A3 Threat model delta reviewed | PASS | New: fetching sitemaps, reading CSV files, scripts that write new tables. Private addresses are refused in every spelling and by name, redirects are checked, DOCTYPE and large files are refused |
| A3 Secrets scan clean, history and tree | PASS | gitleaks: no leaks; no credential or database file tracked |
| A3 Dependency audit | PASS | pip-audit on both requirements files: no known vulnerabilities |
| A3 Input validation re-reviewed | PASS | Markup in queries, URLs, CSV names, group names and events is escaped; excluded days are checked before they reach the SQL |
| A3 No Critical or High security findings open | PASS | None |
| A4 Full suite green in a fresh copy | PASS | Fresh clone at b2d2db5: 346 green on Python 3.12. After the last commit, 314af2d in the working copy: 347 passed on 3.12. On 3.9, 318 passed and the 29 website tests were skipped, because they need the packages in site/requirements.txt |
| A4 New behaviour has tests | PASS | The new tests for BUG-1252 and BUG-1253 fail on the code before the fixes. A test packs nearly every report and searches it for queries |
| A4 Flaky tests quarantined, not deleted | PASS | None seen, none deleted |
| A5 No new WCAG 2.2 AA violations | PASS | accesslint: dashboard 0. Reports, guide and home page: only "focus-order" on scrolling regions, a false alarm, because a region that scrolls needs keyboard focus and has a role and a label |
| A5 Alt text and keyboard path | PASS | Charts have role=img and a label; scrolling charts and tables take focus |

## Track B: Product

| Item | Result | Evidence |
|---|---|---|
| B1 Maps to the roadmap, scope drift written down | PASS | docs/ROADMAP.md v1.3 |
| B1 Now, Next, Later still true | PASS | Now: publish v1.3. Next: a real BigQuery export and GA4 file |
| B2 Criteria traced to evidence | PASS | Evidence column for S25 to S30 |
| B2 Won't-have list respected | PASS | Nothing in it was built |
| B3 Persona missions unaided | PASS | 5 of 5: SEO manager, SEO specialist, analyst, site owner, coding agent, on c3a3488 |
| B3 Friction and defects filed | PASS | BUG-1251: config typo, known breaks not said, dates with no data. Fixed |
| B4 Rendered at narrow and wide widths | PASS | Dashboard and 12 reports at 1280 and 390 px: no overflow, no script errors. Faults seen and fixed: BUG-1250, BUG-1254 |
| B4 Pete's sign-off on the visuals | PASS | Asked on 28 December 2026 whether the dashboard and reports look right and whether to merge and publish, with a preview of the dashboard and 12 reports. Pete: "yes" |
| B5 Docs match | PASS | Ten guides, README, AGENTS.md; tests/test_docs.py checks the quoted output |
| B5 Tracker clean, fixes closed with learning | PASS | ENH-444, ENH-445, BUG-1250 to 1255 closed with a green check; BUG-1252 with an independent verdict. Open: BUG-1248 (Low, not in this version) |
| B5 Copy follows the writing voice | PASS | Docs edited for voice on 27 December |

Not tested: BigQuery, a real GA4 export.

## Verdict

**PASSED** on 28 December 2026.

## Addendum: v1.3.1 (28 December 2026)

Fixes from an outside review of v1.3.0 at 4f2137f. No new features. Re-run for that change:

| Item | Result | Evidence |
|---|---|---|
| A1 Decisions and debt | PASS | docs/decisions.md D4: whole days are swapped to test a ratio. One calculation for the dashboard and `diagnose` |
| A2 Code review | PASS | Independent review of v1.3.0..3847016 (2 Medium, 4 Low) and a recheck of 59546c0 (PASS, 4 Low). All fixed except two limits that the search-stats skill states: days that depend on each other, and a period that is both shorter and much lower in impressions. The last commit has tests and no separate review |
| A3 Security | PASS | No new input and no new dependency. gitleaks: no leaks |
| A4 Regression | PASS | 361 passed on Python 3.12. On 3.9, 331 passed and the 30 website tests were skipped |
| A4 The fault is gone | PASS | False alarms on simulated data with no change, by the reviewer: 98% before and 3.5% now at 7 days, 19% and 3.8% at 14, 9.8% and 4.5% at 28 |
| B1, B2 Roadmap and traceability | PASS | ROADMAP v1.3.1 row; BUG-1256 to 1259 |
| B3 First use | PASS | The home page's own commands give its numbers. A test runs them |
| B4 Renders | PASS | Home page at 1280 and 375 px: no overflow and no script errors |
| B4 Pete's sign-off on the visuals | PASS | Home page wording and commands, and the dashboard panel now called "What moved CTR", shown in a preview on 28 December 2026. Asked whether they look right and whether to merge and publish, Pete: "yep" |
| B5 Docs and tracker | PASS | search-stats skill, quick start, home page |

Not tested: real Search Console data, BigQuery.

Verdict for v1.3.1: **PASSED.**
