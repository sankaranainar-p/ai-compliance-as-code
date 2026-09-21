# Phase 3 Cost-Sensitive Arbitration Benchmark (Contribution C2)

- **Evaluated Benchmark Instances (N):** 881
- **Optimal Abstention Threshold (tau*):** 0.1000

## 1. Out-of-Fold Policy Performance Comparison (5x3 Nested CV)
| Policy | Exact-Match Acc | 95% Wilson CI | Macro-F1 | Mean Cost | Cost Std | Abstain % | Symbolic % | Neural % |
| :--- | :---: | :---: | :---: | :---: | :---: | :---: | :---: | :---: |
| **Policy 1 (Baseline)** | 1.36% | [0.8%, 2.4%] | **0.0321** | 2.0584 | 1.4434 | 0.0% | 0.0% | 0.0% |
| **Policy 2 (Oracle)** | 0.79% | [0.4%, 1.6%] | **0.0203** | 1.9667 | 1.4475 | 0.0% | 80.9% | 19.1% |
| **Policy 3 (Learned)** | 0.68% | [0.3%, 1.5%] | **0.0254** | 2.1044 | 1.4446 | 0.0% | 54.5% | 45.5% |
| **Policy 4 (CostReject)** | 1.36% | [0.8%, 2.4%] | **0.0320** | 2.0582 | 1.4434 | 0.0% | 56.0% | 44.0% |

## 2. Statistical Significance Testing (Policy 4 vs Policy 1)
- **McNemar's Chi-Square Test:** chi2 = 0.0000, p = 1.0000e+00
- **Wilcoxon Signed-Rank Test:** W = 1.0000, p = 1.0000e+00

## 3. Pareto Frontier Coordinates (Normalized Cost vs Macro-F1)
| Policy Configuration | Normalized Cost | Macro-F1 |
| :--- | :---: | :---: |
| Policy 4 (tau=0.05) | 1.1214 | **0.3599** |
