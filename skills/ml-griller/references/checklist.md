# ML Evaluation & Reproducibility Hygiene Checklist

## 1. Data Leakage Traps (CRITICAL)
- Fitting `StandardScaler`, `MinMaxScaler`, `SimpleImputer`, `TfidfVectorizer`, `PCA`, or `SelectKBest` on the entire dataset before `train_test_split`.
- Calling `.fit_transform()` on `X_test` / `X_val` instead of `.transform()`.
- Resampling (oversampling/undersampling) before cross-validation fold splitting rather than inside each fold.
- Time-series or grouped entity data split with random shuffling instead of chronological cutoff or `GroupKFold`.

## 2. Metric Discipline (WARNING)
- Reporting `accuracy_score` alone on skewed datasets (fraud, medical, churn, anomaly detection).
- Tuning decision thresholds on the test split instead of out-of-fold validation predictions.
- Comparing models without a fast baseline (`DummyClassifier` / `DummyRegressor` / Ridge).

## 3. PyTorch Loop Integrity (CRITICAL / WARNING)
- Missing `optimizer.zero_grad()` before `loss.backward()`, causing unintended gradient accumulation across batches.
- Omitting `model.eval()` and `with torch.no_grad():` (or `torch.inference_mode():`) during validation/inference — corrupts `BatchNorm`/`Dropout` behavior and wastes VRAM.
- Calling `.item()` missing on loss accumulation (retaining autograd computation graph and leaking GPU/CPU RAM).

## 4. Reproducibility (WARNING / INFO)
- `train_test_split(..., random_state=...)` omitted.
- Missing `stratify=y` on classification splits.
- No global seed initialization (`random.seed`, `np.random.seed`, `torch.manual_seed`).
