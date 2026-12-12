# SENTINEL vs. DeepEval vs. RAGAS Faithfulness Baseline Comparison

- **Label Source**: `halueval_published_ground_truth (human_labeling_100.csv blank)`
- **Sample Size**: `n = 30` (`15` faithful, `15` unfaithful)
- **Shared Local Judge LLM**: `llama3.2:1b` (`seed = 42`, `1000` bootstrap resamples)

## 1. Agreement Against Reference Labels (Positive Class = `unfaithful`)

| Scorer | Valid / Total | Cohen's kappa (95% CI) | Accuracy (95% CI) | Precision | Recall | F1 | Mean Latency |
| :--- | :---: | :---: | :---: | :---: | :---: | :---: | :---: |
| `sentinel_judge (llama3.2:1b)` | 30/30 | 0.600 [0.286, 0.865] | 80.0% [66.7%, 93.3%] | 0.800 | 0.800 | 0.800 | 6567 ms |
| `deepeval (llama3.2:1b)` | 30/30 | 0.000 [0.000, 0.000] | 50.0% [33.3%, 66.7%] | 0.000 | 0.000 | 0.000 | 14182 ms |
| `ragas (llama3.2:1b)` | 9/30 | -0.046 [-0.528, 0.526] | 44.4% [11.1%, 77.8%] | 0.429 | 0.750 | 0.545 | 40173 ms |
| `sentinel_legacy_cosine` | 30/30 | -0.333 [-0.605, 0.000] | 33.3% [16.7%, 53.3%] | 0.381 | 0.533 | 0.444 | 0 ms |
| `sentinel_judge (mistral:latest)` | 30/30 | 0.267 [-0.086, 0.600] | 63.3% [46.7%, 80.0%] | 0.667 | 0.533 | 0.593 | 22694 ms |

## 2. Pairwise Inter-Framework Agreement

| Pair | Shared Valid Samples | Raw Agreement | Cohen's kappa |
| :--- | :---: | :---: | :---: |
| `sentinel_judge (llama3.2:1b)` vs `deepeval (llama3.2:1b)` | 30 | 50.0% | 0.000 |
| `sentinel_judge (llama3.2:1b)` vs `ragas (llama3.2:1b)` | 9 | 22.2% | -0.189 |
| `sentinel_judge (llama3.2:1b)` vs `sentinel_legacy_cosine` | 30 | 40.0% | -0.200 |
| `sentinel_judge (llama3.2:1b)` vs `sentinel_judge (mistral:latest)` | 30 | 56.7% | 0.133 |
| `deepeval (llama3.2:1b)` vs `ragas (llama3.2:1b)` | 9 | 22.2% | 0.000 |
| `deepeval (llama3.2:1b)` vs `sentinel_legacy_cosine` | 30 | 30.0% | 0.000 |
| `deepeval (llama3.2:1b)` vs `sentinel_judge (mistral:latest)` | 30 | 60.0% | 0.000 |
| `ragas (llama3.2:1b)` vs `sentinel_legacy_cosine` | 9 | 77.8% | 0.357 |
| `ragas (llama3.2:1b)` vs `sentinel_judge (mistral:latest)` | 9 | 33.3% | -0.421 |
| `sentinel_legacy_cosine` vs `sentinel_judge (mistral:latest)` | 30 | 56.7% | 0.198 |
