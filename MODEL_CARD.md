# Model card

Model: b02439586dc33c699ac49f334fd29d2124ee85d0adb4c26af446e9e9b9d734fb

Algorithm: supervised nearest-centroid classifier over character 3/4-grams and word TF-IDF features. Class centroids are fitted from the training headers, not a runtime alias lookup. Two dataset-specific classifiers share the canonical target contract. Word counts are weighted before TF-IDF; centroids and input vectors are L2-normalised; scores are cosine similarity.

Training corpus: 417 headers, 32 field classes across two datasets (v1.1 added 161 synthetic CMMS-export work-order aliases). Development: 100 headers. Held-out: 200 cases, plus 54 export-style work-order headers (CamelCase, underscores, abbreviations) used only for evaluation. All label content, splits and training code are included. Normalised strings are disjoint between splits within each dataset. Hyperparameters for abstention were selected on development data only. The eight generic-header abstention cases exercise an explicit ambiguity guard and should be interpreted as policy checks as well as model-system tests.

Inference consults learned weights and produces a canonical target or an abstention, plus ranked alternatives. Dataset contract membership is revalidated independently on the server. No uploaded user data updates the model. There are no external model calls or API keys.

Intended use: English equipment/maintenance CSV heading suggestions under explicit human review. Unsupported: automatic import without review, calibrated confidence, multilingual/general schema understanding, client field accuracy claims, failure prediction or maintenance decisions.

Actual precision: assets 96.2%; work orders 97.9% (export-style set 98.0%). Coverage: assets 88.6%; work orders 84.8%, up from 64.3% in v1.0 (export-style set 94.4%, up from 81.5%). Five wrong suggestions remain in the original held-out evidence and one in the export-style set. Work-order development precision is 88.4%, below the 95% selection target, because the added development aliases are deliberately harder; the threshold therefore maximises correct development suggestions. All labels remain prototype-authored synthetic data. See VALIDATION.md for denominators, intervals, errors and limitations.
