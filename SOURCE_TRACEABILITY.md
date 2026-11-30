# Source-to-MVP traceability

This prototype uses a read-only contract snapshot from `apps/functions/src/ingest/templates.ts`. It does not change or deploy the client repository. MTTR arithmetic follows the documented restore-time definition from `apps/functions/src/calc/capabilities/mttr.ts`, with an explicit adapter decision for the meaning of canonical start_date. The source extraction hash is in contracts.json.

| Assessed gap | Implemented prototype component | Evidence | Boundary |
|---|---|---|---|
| G01 legacy/canonical field mismatch | contracts.json; mapping_model.py; core.validate_mapping | Canonical-target and legacy-header tests; actual review journey | Client Azure mapper remains unchanged. |
| G02 silent unit/date interpretation | core.duration_hours, timestamp, normalise | 120min→2h; unknown/conflicting-unit refusals; timezone/date cases | Three duration units and strict ISO dates; no ambiguous-format guessing. |
| G03 mapping review and workflow | static/app.js; server review gate | All mapped/ignored columns confirmed, required/conflicting targets, keyboard/mobile browser checks | Stakeholder acceptance pending. |
| G04 numerical/heuristic claims | core.calculate; tests independent known answers | Mean 2/4/6h→4h; actual-start interpretation separated; missing values unavailable | No lifetime/Weibull, interval or failure-prediction engine is implemented or changed. |
| G05 reproducibility | app.py; standard-library runtime; bundled trained model | Model reproducibility and model/contract binding tests | Does not fix the original root lock/type failures. |
| G06 access and storage | Local-only bind; Host/Origin/custom-header checks; safe DOM/CSV output | HTTP denials; static path restrictions; untrusted-header browser test | Single local user; no authentication/tenant separation/production security assurance. |
| G07 partial persistence/retries | core.Store.commit transaction and idempotency | Injected rollback, concurrent replay, duplicate and stale-state tests | SQLite demonstration; does not fix or verify Azure Blob/event/queue recovery. |
| G08 result provenance | core.Store.validate/commit; result/history UI | Raw source, mapping, units, schema/model/calculation versions; restart test | Production DB/Blob migrations remain proposed. |
| G09 governed memory | Static model plus per-import review records | No learning from operational uploads; explicit approvals in lineage | Organisation-memory reuse is outside MVP scope. |
| G10 predictive benefit | Intentionally deferred | UI and model card identify schema classification only | No field failure-prediction benefit is claimed. |

The 462-file and 51-calculation registers remain in the full-report evidence pack. This MVP implements one priority path, not all registered calculations or the whole proposed roadmap.

## Contract differences to review before integration

The prototype preserves canonical field names/types and available maximum lengths for the selected two datasets. It rejects negative/unknown duration values, ambiguous dates and conflicting identifiers instead of clamping, guessing or overwriting. It does not infer failure mode, assign default priority or generate proxy fields. Original raw values and review policy are retained. Client PostgreSQL tables, RLS, Azure identity, Blob lifecycle, queues and calculation envelopes require explicit integration work and authenticated tests before deployment.

## Proposed functional mapping

CSV source → trained dataset-scoped header classifier → reviewed canonical mapping/units/date meaning → server dry run and row ledger → explicit valid-subset approval → atomic local import → arithmetic result + immutable import provenance.

The selected local ML baseline replaces the Azure dependency only for this isolated demonstration. Any later Azure comparison must use independent labels and record model/deployment/prompt versions; the local scores cannot be described as Azure model results.
