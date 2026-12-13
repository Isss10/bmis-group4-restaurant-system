<!--
AUTHOR: M7 (JIAYI TAN) | SUPPORT: M4 (GEMAN MENG)
STATUS: Review-ready chapter; release sign-off pending.
Document baseline: 8367bfff5f19980071d4a43c21a4d3a213a6755b.
Regression baseline: 20c94359263cd09d6d23cd5bc6ddc02cc1bc9b02 (main, CI #269).
Sources: requirements §4–7, Member7 acceptance records, M4 handover and CI artifacts.
-->

# 12. Testing & Evaluation

**Traceability:** Objectives (a)–(g); FR-RES-01–08, FR-ORD-01–05, FR-MEM-01–06, FR-REV-01–05, FR-ANA-01–05, FR-XX-01–04 and NFR-01–09 are considered below. A requirement is not deemed satisfied merely because it appears in this list.

## 12.1 Test strategy

The evaluation combines unit tests, MySQL-backed integration and concurrency tests, API checks, and browser-based acceptance. Unit tests isolate services and validation rules; integration tests exercise the assembled application and its persistence boundaries. Concurrency tests use independent requests against a real database because a mock cannot reproduce transaction interleavings, row locks or uniqueness enforcement. Browser and API checks complement automated tests by following actual restaurant workflows. The installation check addresses deployability separately from CI.

M4 executed regression and database-backed checks; M7 verified artifacts, contributed acceptance and regression tests, maintained the test matrix, and prepared user documentation. Results are tied to their tested revision, not automatically to later changes. The December 8 local baseline was `45786b7`; CI #264 was associated with PR #75, and the merged review-fix revision `20c94359263cd09d6d23cd5bc6ddc02cc1bc9b02` passed main-branch CI #269, as confirmed by M4. The report-source snapshot `8367bfff5f19980071d4a43c21a4d3a213a6755b` is newer and is not the revision tested by #269. A release tag and its acceptance evidence must ultimately refer to the same agreed candidate.

```mermaid
flowchart LR
    R[Requirements and objectives] --> U[Unit tests]
    U --> I[MySQL integration]
    I --> C[Concurrent booking]
    C --> E[API and browser acceptance]
    E --> D[Clean installation]
    D --> G[Release decision]
    E --> L[Defect log and retest]
    L --> E
```

*Figure 12.1. Test levels and evidence-based release decision. The installation and release gates remain open at this reporting cutoff.*

## 12.2 Unit tests

The JUnit artifact for CI #269 contains 580 cases: 578 passed, two skipped, zero failed and zero errors. The duplicate unit XML distributed with the coverage artifact is the same suite and is not counted again. The representative groups below are drawn from the JUnit class names; the table is not an exhaustive sum.

*Table 12.1. Representative unit test inventory (CI #269).*

| Area | Representative test file | Passed / recorded | Focus |
|---|---|---:|---|
| Reservation | test_reservation_repository.py | 120/120 | Reservation repository behaviour |
| Ordering | test_order_status_machine.py | 10/10 | Order transitions |
| Staff | test_staff_api.py | 28/28 | Staff-facing API |
| Membership | test_membership_api.py | 55/55 | Account operations |
| Loyalty | test_loyalty_service.py | 10/10 | Loyalty service rules |
| Reviews | test_review_submission.py | 0/2 | MySQL-dependent review cases skipped |
| Analytics | test_analytics_api.py | 42/42 | Analytics API |
| Security | test_security.py | 44/44 | Security controls |
| Contract | test_api_contract.py | 55/55 | Response and API contracts |

The two skipped cases, `test_submit_review_creates_pending_moderation` and `test_moderation_update`, require MySQL. Neither appears in the supplied integration JUnit suite. Their skip status is retained; a green job is not proof that these cases ran. The three M7 stale-write and HTTP regression cases and the reservation suite are already included in the unit total.

## 12.3 Integration tests

The CI environment uses real MySQL rather than substituting SQLite for transactional checks. The 24 recorded integration/concurrency cases passed with no skips, failures or errors. The ordering cases now exercise persisted server-side prices and items, and rejection of a stale reservation write, rather than relying on placeholder tests.

*Table 12.2. Integration and concurrency results from reports/integration.xml.*

| Group | Passed | Main verification |
|---|---:|---|
| Membership MySQL | 6 | Registration, refresh replay, active-admin protection, audit rollback and migration |
| Loyalty MySQL | 2 | Idempotent completion event; single coupon redemption |
| Ordering MySQL | 2 | Persisted prices/items; stale-write rejection |
| M4 booking MySQL | 1 | Single winner for a shared slot |
| M7 smoke integration | 3 | Health, root endpoint and unauthenticated profile rejection |
| Booking concurrency | 10 | Repeated booking competition |
| **Total** | **24** | **0 failed, 0 skipped** |

The smoke tests show application reachability and basic authentication behaviour, not complete schema correctness by themselves. Applying the migration chain and comparing model definitions with the resulting schema are separate controls (NFR-07). Earlier handovers recorded non-blocking Alembic drift observations; the final schema comparison and disposition must be retained rather than inferred from the aggregate CI result. The latest M1 instruction to remove the exit-code-5 tolerance and zero coverage-floor overrides is a further quality-gate change, pending confirmation on the release revision.

## 12.4 Concurrency testing (NFR-01, Objective d)

NFR-01 requires at least 50 simultaneous requests for one table and slot, one success with business code 0, conflict code 20001 for all remaining requests, and exactly one active database row afterwards, repeated ten times. The test must examine business outcomes and persistence, not just HTTP status. FR-RES-03 is the corresponding functional requirement; Chapters 5 and 6 explain the locking and constraint design.

Early CI runs exposed test-discovery and authentication problems and duplicate-booking behaviour. The earlier November report warning that the booking test was not executed is historical; it does not describe the December 9 JUnit evidence. The current evidence records all ten parameterised booking tests passing. The supplied concurrency log records the following real runs.

*Table 12.3. Booking competition results, 9 December 2026, UTC (CI #269).*

| Round | Slot date | Start (UTC) | Winner reservation ID | Success | Code 20001 |
|---:|---|---|---:|---:|---:|
| 1 | 11 Dec | 15:00:01.504 | 1 | 1 | 49 |
| 2 | 12 Dec | 15:00:02.061 | 2 | 1 | 49 |
| 3 | 13 Dec | 15:00:02.515 | 3 | 1 | 49 |
| 4 | 14 Dec | 15:00:03.015 | 5 | 1 | 49 |
| 5 | 15 Dec | 15:00:03.462 | 6 | 1 | 49 |
| 6 | 16 Dec | 15:00:03.912 | 7 | 1 | 49 |
| 7 | 17 Dec | 15:00:04.419 | 8 | 1 | 49 |
| 8 | 18 Dec | 15:00:04.868 | 11 | 1 | 49 |
| 9 | 19 Dec | 15:00:05.382 | 13 | 1 | 49 |
| 10 | 20 Dec | 15:00:05.843 | 16 | 1 | 49 |
| **Total** | | | | **10** | **490** |

```mermaid
flowchart LR
    A[50 competing booking requests] --> B[Transactional reservation path]
    B --> C[1 success]
    B --> D[49 conflicts: code 20001]
    C --> E[Expected: 1 active database row]
    D --> E
```

*Figure 12.2. Observed response distribution in each of ten rounds; the final box denotes the persistence invariant to be evidenced.*

All 500 responses fall into the expected winner/conflict categories in the supplied log. The 490 conflicts are correct rejections, not failed test cases. Historical M4 acceptance evidence also records one active row per round in a real MySQL test. The #269 text artifact prints winner reservation IDs, not the independent database row counts or request IDs. The exact candidate test assertion and corresponding database evidence should be retained for the complete NFR-01 claim. The ten JUnit passes and recorded response distribution provide strong evidence of booking correctness under the tested conditions, not a production throughput or latency benchmark.

The ordering MySQL suite also includes a successful stale-write rejection case. Earlier M7 tests separately verified stale-version behaviour and the HTTP 409/business code 20004 mapping using SQLite and controlled fault injection. These complementary tests should not be described as a single end-to-end MySQL HTTP experiment.

## 12.5 Coverage

The unit coverage XML records 2,918 of 3,155 lines and 419 of 540 branch exits covered. Combined coverage is (2,918 + 419) / (3,155 + 540) = 90.31%, which exceeds the NFR-02 floor of 80% by 10.31 percentage points. The integration XML records 2,090 lines and 149 branch exits covered, giving 60.60% on its own scope. It is not an additional 80% unit gate, and the percentages cannot be added or averaged to obtain union coverage.

*Table 12.4. Unit coverage for selected application packages (Coverage XML).*

| Package | Line coverage | Branch coverage |
|---|---:|---:|
| Reservation | 96.56% | 91.11% |
| Ordering | 89.13% | 75.00% |
| Membership | 90.57% | 70.15% |
| Review | 91.92% | 60.00% |
| Analytics | 95.06% | 90.00% |
| Recommendation | 37.50% | 16.67% |
| **Entire measured src/ scope** | **92.49%** | **77.59%** |

The aggregate gate passes, but the recommendation package and several branch groups are comparatively weak. Coverage measures execution of statements and branches, not correctness of every assertion or completion of every user journey. The lower-covered branches and skipped moderation cases remain relevant risks.

## 12.6 Security testing

CI #269 passed all nine checks, including the security job, according to M4. The supplied Bandit report records 7,240 scanned lines, no identified findings, and no skipped files. This is evidence of the static scan, not of absence of all vulnerabilities. The pipeline design includes pip-audit; its separate detailed output was not supplied with these four artifacts, so a numerical dependency-vulnerability result is not asserted here.

Historical API acceptance checked unauthenticated and wrong-role rejection and authorised manager/admin access. The review ownership defect subsequently showed why functional authorisation checks must accompany static scanning. NFR-04 and NFR-05 require evidence of access restrictions, audit completeness and redaction; CI success alone does not prove every OWASP control.

## 12.7 Evaluation against the objectives

The objective lettering follows the submitted proposal mapping in REQUIREMENTS.md §7. The verdicts below evaluate the available evidence, not the entire eventual release. Objective (g) is included for completeness alongside the required (a)–(f).

*Table 12.5. Objective-to-evidence evaluation.*

| Objective and requirements | Delivered evidence | Verdict and remaining condition |
|---|---|---|
| (a) Customer reservation and ordering — FR-RES-01/02/04/05, FR-ORD-01/02/03 | Historical booking, confirmation, order persistence and state tests; current ordering MySQL cases pass | Partially met: core paths demonstrated; final clean-install journey and remaining cases pending |
| (b) Staff backend — FR-RES-06, FR-ORD-04 | Historical staff list and state transitions; staff API unit tests pass | Partially met: demonstrated core operations; fresh-version journey pending |
| (c) Membership, loyalty, reviews — FR-MEM-01–06, FR-REV-01–05 | Membership/loyalty integration passes; historical account and points evidence; PR #80 review fix merged | Partially met: independent review retest, moderation and skipped cases outstanding |
| (d) Concurrency correctness and testing — FR-RES-03, NFR-01/02 | 578 passed, 90.31% coverage, 24 integration/concurrency passes; ten 50-request races show one winner each | Substantial evidence; partially met overall until complete candidate persistence trace and final acceptance are recorded |
| (e) Analytics and recommender — FR-ANA-01–05 | Historical dashboard revenue/order checks and analytics tests; Chapter 10 describes indicators | Partially met: full seeded-data indicators and independent Precision@K/MAE evaluation not established here |
| (f) Engineering quality — FR-XX-01–04, NFR-02–08 | CI #269 green, Bandit clean, documented test evidence and merged English manual | Partially met: stricter CI gate, clean deployment and outstanding contract/audit checks |
| (g) Proposal, updates and presentation | Repository documentation; English manual in PR #73 | Partially met: final video, consolidated report and package pending confirmation |

For historical end-to-end acceptance, the December 8 M7 record reports 18 of 20 checks passed, system audit 45 of 53 (37 of 43 historical contract checks and eight of ten business checks), and independent membership browser checks seven of seven. These are not #269 results. In the tested workflow, a reservation progressed from HELD to CONFIRMED (API-assisted), then SEATED and COMPLETED; a recorded order total of 25 yielded two points, and replay did not increase the balance. Manager revenue and order count matched the sample transaction. API-assisted login, points and review checks are distinguished from pure browser interactions. The outstanding clean-machine test must trace the same customer and order through customer, ordering, staff, loyalty, reviews and dashboard.

## 12.8 Defects found and fixed

Defect tracking preserves the reproduction, owner, fix revision, retest and residual risk. Earlier failures led to explicit test markers and authenticated booking requests; the later integration artifact demonstrates the resulting execution rather than relying on job colour. The ordering placeholder was replaced with real persistence checks. PR #75 audit-script compatibility was corrected after a ranking response change.

*Table 12.6. Selected defect and acceptance dispositions.*

| Issue | Evidence / fix | Disposition |
|---|---|---|
| Booking tests filtered or unauthenticated | Earlier CI failures; current JUnit and ten-round log | Regression evidence present |
| Unfinished or another customer's order accepted for review | CI #264 handover recorded HTTP 201; PR #80 merged, M9 reported HTTP 400 | Independent M4 retest pending |
| Review of an unpurchased dish | Historical FR-REV-01 probe | Verify separately; ownership/status fix does not itself prove dish membership |
| Pending review affects ranking; missing timestamp | Historical REV-02/03 records | Verify approved-only results and FR-XX-01 envelope |
| Schema drift: index, defaults, monetary type | Earlier DB-01–03 observations | Latest schema and closure record needed |
| MySQL-dependent review cases | Two JUnit skips | Supplementary MySQL execution or documented disposition needed |
| Clean-machine deployment | INSTALL.md explicitly identifies an unperformed clean-install check | Pending M7-led verification |

For FR-REV-01, M4's agreed independent retest covers a customer with an unfinished own order, another customer's completed order and the positive control of an own completed order. The expected outcomes are rejection, rejection and acceptance respectively. The separate unpurchased-dish condition must also be verified before closing the whole requirement. An explicit actual result and evidence reference, rather than an expected response or a colleague's repair announcement alone, are required for defect closure.

## 12.9 Limitations of the testing

The December 9 main regression is a verified evidence baseline, not a final release certificate. M4's independent review retest, the clean-machine deployment, the associated full business journey and the latest defect ledger are not yet available at the time of writing. The source archive has a later SHA, so updated CI and affected-workflow results must be tied to the team-selected release candidate. The project is a proof of concept; it does not include online payment or SMS. Production throughput, long-duration contention, all role combinations and recommendation quality cannot be inferred from this suite.

The final decision for Task #14 requires the agreed SHA, its CI artifacts under the final gates, explicit dispositions for skips, defect retests and confirmation that blocking defects are closed. No final release sign-off is claimed. The user manual (PR #73) and the clean installation record should be updated to reflect the validated workflows; Chapter 13 should distinguish limitations from future work.

**Evidence references (internal project records; harmonise citation style during report assembly).** REQUIREMENTS.md §§4–7; INSTALL.md; docs/testing/member7/2026-12-08-acceptance.md, chapter12-2026-12-09.md, defect-retest-2026-12-09.md and bugs.md; M4 CI #264 handover; CI #269 unit-test-results.zip, coverage-unit.zip, coverage-integration.zip and bandit-report.zip; M4 confirmation linking #269 to the full SHA above; PRs #69, #70, #73, #75 and #80. Preserve original artifacts and their Actions run link with the team evidence package.
