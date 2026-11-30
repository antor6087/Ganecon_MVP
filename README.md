# Ganecon Ingestion Lab — working MVP

Team 19 | 21 November 2026 | Standalone, tested prototype

This is a working web application, not a wireframe. It implements CSV upload, a trained local ML schema-mapping model, explicit human approval, unit/date validation, row accounting, transactional local storage and traceable analytics. It runs separately from the client platform and makes no external AI/API calls.

## Start the application

On Windows, extract the ZIP and double-click **Start-MVP.cmd**. The launcher opens **http://127.0.0.1:8765**. Python 3.11 or newer is required; on the current project computer the launcher can also use the installed bundled Python runtime. No pip/npm install or API key is needed to run the application.

On any supported desktop with Python installed:

```sh
python app.py --port 8765
```

Then open http://127.0.0.1:8765. Use another port if 8765 belongs to a different application. Records are saved in data/workspace.sqlite3. A different workspace can be selected with `--data-dir PATH`. Stop a manual server with Ctrl+C, or a Windows launcher-managed server with `Stop-MVP.ps1`. Closing the browser does not stop the local server.

## Demonstrate the priority improvement

1. Select the **Asset register** sample. Inspect the suggested canonical targets, enter the reviewer/team identifier and confirm each source column. Run validation and approve the import. Three assets should be saved.
2. Start another import and select **Maintenance history**. Confirm every mapping. Set start_date meaning to **Issue reported time** and currency to **AUD**. Keep **Embedded units only** for the duration column because the samples include explicit minute/hour suffixes.
3. Run validation. Five records should be valid. Inspect the conversion **120min → 2h**, then approve the import.
4. The result shows **4h mean restore time**, three qualifying completed CM/RM records, **13h recorded downtime** and **AUD1,900 total cost**. The PM and open work orders are explicitly excluded from the restore-time mean. Download normalised CSV and the complete evidence JSON.
5. Import the **Quality challenge** sample after the assets. Its expected ledger is **8 parsed = 3 valid + 4 rejected + 1 duplicate + 0 blank**. Inspect the negative duration, ambiguous date, unknown asset and unknown-unit errors. The valid subset can be imported only after acknowledging the findings.
6. Open **Import history** to reopen a saved result. Open **Validation evidence** to inspect measured model results and limits.

To test manual mapping, change a target or choose a source file with unfamiliar headings. All mapped and ignored columns need explicit review. A conflicting target or missing required field prevents validation. Changing units invalidates the previous approval for that column.

## Improvements since the first report (2026-12-01)

1. **Reviewer-declared formats.** In *Record the review decisions*, the reviewer can declare a cost format (`$1,200`, `AUD 1,200.50`), a source date order (day/month/year, month/day/year or year/month/day, including `5 Jan 2026`) and a UTC offset for local times. Nothing is guessed: by default the original strict rules apply. Every conversion keeps the original value.
2. **Conflict review queue and cell corrections.** Records that share an identifier but differ are listed side by side. The reviewer can keep one incoming record, keep the existing record, or correct the identifier. Rejected cells can be corrected and validated again. A replaced record is archived in the `record_history` table. Edits and decisions are saved in the provenance.
3. **Asset link re-check.** After every import, all stored work orders are checked against the current asset register, whichever dataset came first. Results appear on the result page, in history, in the sidebar and at `/api/links`.
4. **Wider mapping-model coverage.** Synthetic CMMS-export work-order aliases were added (see MODEL_CARD.md and the update in VALIDATION.md).
5. **Excel upload.** `.xlsx` files are read with the standard library. Only the first worksheet is used, and formulas are not evaluated. Date cells become ISO text without a timezone, so the reviewer still declares the offset.

### Changes from the first client export review

After running four real client exports (kept outside this folder), the following were added. Each is optional or labelled, so default behaviour is unchanged:

- Maximo statuses `WSCH`, `APPR`, `WPLAN`, `HOLD` and `SCHEDULED` count as open work. Rows whose identifier is "Total" or "Grand Total" are refused as report footers.
- **Text characters → Repair Mac export characters** turns `Õ`→’, `Ô`→‘, `Ê`→space and `Ð`→– in text fields. The original text is kept.
- **Dates without a time of day → Read as midnight local** accepts date-only timestamps with a declared UTC offset. Results then state day precision, and same-day jobs are excluded.
- Criticality `NON` means not assessed. It is stored with no rating and a warning.
- The per-cell limit is 15,000 characters (`MAX_CELL` in `core.py`).
- New dataset types **Job plans** (key: job plan + task sequence) and **PM schedules** (key: PM + job plan). Their fields are marked `"origin": "prototype"` in `contracts.json`: they were defined from the client export column names, not from the client template, so confirm them before production use. PM executions per year are calculated from `frequency` and `frequency_unit`, and a supplied per-year column is not used. PM links to assets and job plans are re-checked after every import.

## Actual implementation

- `contracts.json`: read-only snapshot of 18 work-order and 14 asset fields from the client server-side ingestion template, including requiredness and text limits.
- `mapping_model.py` / `model.json`: supervised character/word TF-IDF nearest-centroid classifier; source headers are classified only into the selected dataset's allowed target fields. Uncertain or generic headings abstain. Scores are cosine similarity, not probabilities.
- `core.py`: strict CSV parsing, review gates, explicit duration/date rules, duplicate/conflict classification, asset links, restore/repair arithmetic and SQLite transactions/provenance.
- `app.py`: local HTTP API and static web interface, bound to 127.0.0.1. No client database or model credentials are used.
- `static/`: responsive interface, manual review, validation ledger, results, history and model evidence.
- `samples/`: three synthetic fixtures. `tests/` and `evidence/`: executable verification and retained actual results.

## Run verification again

```sh
python tests/run_validation.py
```

This runs the functional/HTTP tests, evaluates the frozen held-out model cases, checks repeatability and measures the in-process data path. It writes fresh evidence. It uses temporary test workspaces and does not modify the normal application workspace.

Optional browser checks need Node.js, Playwright and an installed Chrome/Chromium browser. Set `MVP_PYTHON` to Python, `MVP_BROWSER` to the browser executable and, if necessary, `PLAYWRIGHT_PACKAGE` to the Playwright module directory; then run `node tests/browser_tests.cjs`. Browser tests use a separate temporary database/profile. Existing captured results are included, so these tools are not needed to use the MVP.

The trained model is included. Rebuild it with `python train_model.py`; this fits on training labels and selects thresholds on development labels only. `prepare_contract.py` is an optional extraction helper requiring the original client source snapshot; it is not needed to run or test the packaged app.

## Scope and limitations

- This is an isolated, single-user proof of concept. It has no production authentication, tenant isolation, encrypted SQLite store, client PostgreSQL/Blob adapter, queue service or SOC 2 attestation. Local origin/host checks and browser controls are prototype protections, not a security certification.
- Use synthetic or de-identified data. Local imports persist until the owner manages the data folder; no automatic production retention policy is implemented.
- CSV and .xlsx (first worksheet only; legacy .xls is refused); asset and work-order datasets only. CMMS connectors and live Azure OpenAI benchmarking remain future work. PM schedule and job plan fields are prototype-defined, not taken from the client template.
- The selected ML model is a local, inspectable alternative to the previously proposed Azure mapping adapter, allowing a real credential-free demonstration. It does not validate Azure model performance or predict future equipment failures.
- The synthetic header benchmark has five wrong suggestions and fifty abstentions. Human confirmation is mandatory even for a high score. Domain-adjudicated customer-file evaluation remains pending.
- Missing data stays unavailable; it is not turned into zero or inferred failure evidence. Unknown work types/statuses are labelled and excluded from completed corrective-work analysis. Start-date semantics must be reviewed before a restore/repair measure is named.
- Source field names and text limits are aligned with the assessed template, but this is not a drop-in client API implementation. It deliberately rejects ambiguous dates/units and conflicting records. It does not reproduce client default-priority, proxy-data, failure-mode inference or negative-value-clamping behaviour.
- MTTR is independently checked arithmetic for observed synthetic records. No Weibull estimator, maintenance interval engine or organisational-memory algorithm is imported or changed.
- CSV export prefixes potentially executable text with an apostrophe for spreadsheet safety. Evidence JSON preserves original values and transformations.
- Stakeholder acceptance, authenticated staging, real-data evaluation and production operational readiness are not claimed. See VALIDATION.md and SOURCE_TRACEABILITY.md for the measured scope and remaining work.

## Relationship to the earlier report

This implemented and tested MVP supersedes the earlier report's statement that Objective 2 implementation was still pending. The report's proposed Azure/staging integration and broader engineering roadmap remain future work. This MVP demonstrates the priority improvement locally; it does not close every existing platform gap or replace stakeholder feedback.
