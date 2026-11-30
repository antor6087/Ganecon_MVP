# Model card

Model: 2b8c76352599d5b1474ba6ea92238582272e56c8b5059a7c03115552e6c6c420

Algorithm: supervised nearest-centroid classifier over character 3/4-grams and word TF-IDF features. Class centroids are fitted from the training headers, not a runtime alias lookup. Two dataset-specific classifiers share the canonical target contract. Word counts are weighted before TF-IDF; centroids and input vectors are L2-normalised; scores are cosine similarity.

Training corpus: 256 headers, 32 field classes across two datasets. Development: 64 headers. Held-out: 200 cases. All label content, splits and training code are included. Normalised strings are disjoint between splits within each dataset. Hyperparameters for abstention were selected on development data only. The eight generic-header abstention cases exercise an explicit ambiguity guard and should be interpreted as policy checks as well as model-system tests.

Inference consults learned weights and produces a canonical target or an abstention, plus ranked alternatives. Dataset contract membership is revalidated independently on the server. No uploaded user data updates the model. There are no external model calls or API keys.

Intended use: English equipment/maintenance CSV heading suggestions under explicit human review. Unsupported: automatic import without review, calibrated confidence, multilingual/general schema understanding, client field accuracy claims, failure prediction or maintenance decisions.

Actual precision: assets 96.2%; work orders 97.2%. Coverage: assets 88.6%; work orders 64.3%. Five wrong suggestions remain in the held-out evidence. See VALIDATION.md for denominators, intervals, errors and limitations.
