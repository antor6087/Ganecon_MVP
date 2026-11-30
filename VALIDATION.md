# Executed MVP validation report

Team 19 | 2026-11-21T13:34:52+00:00 | Python 3.12.14 on Windows

## Outcome

**52/52 functional and HTTP tests passed**, with 0 failures, 0 errors and 0 skips. **22 browser checks passed**, with no page/console errors. These are tests of the implemented standalone MVP, not reused client regression counts.

## Data accuracy and independent numerical references

The maintenance fixture has three completed CM/RM records with reviewed restore intervals of 2, 4 and 6 hours. Independent mean: (2 + 4 + 6) / 3 = **4 hours**. The PM and open records are excluded with explicit counts. Recorded downtime across all five imported rows is 2 + 4 + 6 + 1 + 0 = **13 hours**, and cost is 300 + 600 + 900 + 100 + 0 = **AUD1,900**. The unit fixture **120min = 2h** is checked directly, alongside equivalent hour/minute/second values and refusals for unknown/conflicting units.

The quality fixture, after the asset register, produces exactly **3 valid, 4 rejected, 1 duplicate and 0 blank records out of 8 parsed**. The rejected records contain a negative duration, ambiguous date, unknown asset and unsupported unit. Exact duplicates are counted rather than inserted; conflicting identifiers are rejected rather than overwritten.

Actual-work-start semantics produce a repair duration and leave restore MTTR unavailable. Missing costs/durations remain unavailable. Date tests include timezone offsets, invalid dates and microsecond ordering. Text limits are taken from the source template.

## Model performance on held-out synthetic headers

Training: **256** labelled headers. Development: **64**. Held-out test: **200** (192 field labels and 8 deliberately ambiguous headers). Normalised header strings do not overlap between splits within either dataset. Threshold selection uses development labels only. The test labels did not enter fitting or threshold selection. Labels were authored for the prototype, not independently adjudicated by the client.

| Dataset | Held-out cases | Suggested | Correct | Wrong | Abstained | Precision | Coverage | Recall on field labels |
|---|---:|---:|---:|---:|---:|---:|---:|---:|
| assets | 88 | 78 | 75 | 3 | 10 | 96.2% | 88.6% | 89.3% |
| work-orders | 112 | 72 | 70 | 2 | 40 | 97.2% | 64.3% | 64.8% |

Precision is correct suggestions / all suggestions. Coverage is suggestions / all cases, including ambiguous cases. Recall uses the 192 non-ambiguous field labels. Both point estimates exceed the proposed 95% precision target, but this does not prove a 95% population guarantee. Approximate Wilson 95% intervals:
- assets: 89.3%–98.7%.
- work-orders: 90.4%–99.2%.

There are **five wrong suggestions** and **fifty abstentions** across the 200 cases. Every field still requires explicit human approval. The score shown beside a suggestion is cosine similarity, not a calibrated probability. Correct abstentions on the eight deliberately ambiguous cases are reported separately; they are not counted as correct suggestions. The demonstration CSV headings are not the held-out performance benchmark.

### Observed model errors

| Dataset | Held-out header | Expected field | Suggested field |
|---|---|---|---|
| assets | asset type classification | asset_type | asset_class |
| assets | asset operating time | operating_hours | status |
| assets | manufacturer mtbf hours | mtbf_hours | manufacturer |
| work-orders | restoration work description | corrective_action | description |
| work-orders | all maintenance costs | cost_total | maintenance_type |

## Reliability, consistency and performance

- Exact replay of a commit returns the original import ID without duplicating rows. A concurrent two-request commit is tested.
- Data, source, registry and audit event use one SQLite transaction. An injected failure after record insertion rolls back the entire import; retry then succeeds.
- A changed workspace invalidates old validation, expired validation is refused, and posted browser rows are not trusted for persistence.
- Raw values, conversions and provenance survive reopening the database. Mapping/unit changes alter lineage.
- The trained model is reproducible from its training split. All 200 held-out cases were replayed **20 times** with identical predicted targets.
- In-process CSV parse/contract/normalisation/analytics: **10,000 rows ×20 runs**, median **0.510s**, 95th-percentile **0.597s**. Every run retained 10,000 valid rows and the 2h arithmetic reference. **This excludes HTTP, SQLite commit, browser rendering and external services**; it is not an end-to-end service-level claim.
- Individual model inference over 200 held-out headers: median **0.185ms**, 95th-percentile **0.268ms** in this local environment. No network model was called.

## Browser verification

The browser suite used an isolated Chrome profile and temporary database. It exercised the asset and maintenance journeys, review gates, keyboard focus, unit preview, confirmation gate, committed results, downloads, quality errors, history, untrusted HTML-like headers and the evidence view. Desktop: **1440×1000**; mobile: **390×844**. The mobile body has no horizontal overflow; the mapping grid intentionally scrolls within its container. These checks are automated usability/interaction evidence, not stakeholder UAT.

## Refinements made during implementation

1. Corrected an insert-placeholder mismatch found by the first transaction tests; reran the suite successfully.
2. Used actual datetime comparison for fractional-second ordering, with a dedicated regression case.
3. Bound model artifacts to the contract fingerprint and enforced source text-length limits.
4. Preserved keyboard focus after mapping approval updates.
5. Reset currency/date-meaning decisions for each new source.
6. Corrected the file-picker display after UI rerender and prevented the review label from wrapping.

Model thresholds were **not retuned against held-out errors**. Those errors remain visible and require review. Stakeholder feedback has not yet been received or fabricated.

## Readiness and remaining work

Ready for a supervised local demonstration with synthetic/de-identified data. Next: stakeholder task review; domain-adjudicated file labels; agreed real-data test corpus; client-owned authenticated staging; PostgreSQL/Blob, live model and access-control integration where approved; and performance/load/security testing in that environment. Production readiness, SOC 2 attestation, predictive maintenance benefit and universal algorithm correctness are not claimed.

## Evidence files

- evidence/functional-tests.txt — test names and actual runner output.
- evidence/validation_report.json — counts, metrics, latency, consistency and implementation hashes.
- evidence/held_out_predictions.json — every test label, prediction, score and disposition.
- evidence/browser-tests.json — browser assertions and outcome.
- evidence/screenshots/ — seven captured screens from the executed browser journey.
- evidence/browser-normalised.csv — actual browser-downloaded canonical records.

Model SHA-256: `2b8c76352599d5b1474ba6ea92238582272e56c8b5059a7c03115552e6c6c420`. Source template SHA-256: `af831054c188958015e82c50c553929e46ab493eef58009db370c0ad9ae8341f`. The original **926 reviewed files were checksum-verified unchanged**. The MVP is implemented in a separate directory. Original API compatibility, deployed state and stakeholder acceptance remain separately scoped.

## Update 2026-12-01: improvements after the first report

All figures above describe the 2026-11-21 build. The current build adds five improvements; `python tests/run_validation.py` regenerates `evidence/validation_report.json` for it. On 2026-12-01 it ran **85/85 functional and HTTP tests** with no failures. The browser checks were not re-run.

1. **Reviewer-declared formats** (`tests/test_formats.py`). Costs such as `$1,200` and `AUD 1,200.50` and dates in day/month/year, month/day/year or year/month/day order are accepted only when the reviewer declares that format, plus a UTC offset for local times. Two-digit years, date-only timestamps, European decimal commas and mismatched currency symbols remain refused. Defaults keep the original strict behaviour.
2. **Conflict review queue and cell corrections** (`tests/test_review.py`). Conflicting records are listed for review. The reviewer can keep one incoming record, keep the existing record, or correct the identifier. A replaced record is archived in `record_history`. Corrections keep the original value in the evidence.
3. **Asset link re-check** (`tests/test_links.py`). After every import, all stored work orders are compared with the current asset register, whichever dataset arrived first.
4. **Mapping-model coverage** (`tests/test_model_coverage.py`). 161 synthetic work-order training aliases and 36 development aliases were added, and the threshold grid was extended to 0.12/0.15. The original held-out headers were not changed.

| Work-order evaluation | Cases | Suggested | Correct | Wrong | Precision | Coverage |
|---|---:|---:|---:|---:|---:|---:|
| Original held-out, v1.0 | 112 | 72 | 70 | 2 | 97.2% | 64.3% |
| Original held-out, v1.1 | 112 | 95 | 93 | 2 | 97.9% | 84.8% |
| Export-style held-out, v1.0 | 54 | 44 | 42 | 2 | 95.5% | 81.5% |
| Export-style held-out, v1.1 | 54 | 51 | 50 | 1 | 98.0% | 94.4% |

Asset results are unchanged. Caveat: the extra aliases and the export-style set were written by the same author who had seen the original held-out headers. They are synthetic, so these gains are indicative, not independent evidence. Work-order development precision is 88.4%, below the 95% target.

5. **Excel upload** (`tests/test_excel.py`). The first worksheet of an `.xlsx` file is converted with the standard library. Workbooks with XML entity declarations, oversized expansion, invalid structure or legacy `.xls` format are refused.

### Client export review (2026-12-01)

Four real client exports (an asset register, work orders, PM schedules and job plan tasks) were run locally and kept outside the repository. The fixes are listed in README. The current build runs **107/107** functional and HTTP tests. With the new reviewer options, the exports imported as follows:
- asset register: 1,904 of 1,904
- job plan tasks: 349 of 349
- PM schedules: 265 of 275, plus 10 exact duplicates
- work orders: 506 of 521; the 15 not imported are footer rows, unknown assets and floating-point negative costs

The mapping model now also covers the two prototype datasets. On their small synthetic held-out sets it is weak:
- job plans: 28 cases, 81.8% precision, 78.6% coverage
- PM schedules: 106 cases, 87.9% precision, 31.1% coverage

Both are below the 95% target. The real export headers for these files were all suggested correctly, but every suggestion still needs reviewer confirmation.
