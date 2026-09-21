# Phase 2 Complementarity & Disagreement Analysis (Contribution C1)

## 1. Dataset & Instance Alignment
- **Total Static Instances Evaluated:** 887
- **Total LLM Instances Evaluated:** 881
- **Matched Instances Joined:** 881
- **Unmatched Static Instances:** 6
- **Unmatched LLM Instances:** 0

## 2. Four-Cell Contingency Table (Global & by Granularity)
| Partition | Total | Cell 1 (Both Correct) | Cell 2 (Both Incorrect) | Cell 3 (Static Only) | Cell 4 (LLM Only) | Disagreement Rate |
| :--- | :---: | :---: | :---: | :---: | :---: | :---: |
| **Global Benchmark** | 881 | 0 (0.0%) | 862 (97.8%) | 11 (1.2%) | 8 (0.9%) | 2.2% |
| **Granularity: File** | 0 | 0 (0.0%) | 0 (0.0%) | 0 (0.0%) | 0 (0.0%) | 0.0% |
| **Granularity: Module** | 460 | 0 (0.0%) | 445 (96.7%) | 8 (1.7%) | 7 (1.5%) | 3.3% |
| **Granularity: Line** | 421 | 0 (0.0%) | 417 (99.0%) | 3 (0.7%) | 1 (0.2%) | 1.0% |

## 3. Four-Cell Contingency Table (Partitioned by Article)
| Article Partition | Total | Cell 1 (Both Correct) | Cell 2 (Both Incorrect) | Cell 3 (Static Only) | Cell 4 (LLM Only) | Disagreement Rate |
| :--- | :---: | :---: | :---: | :---: | :---: | :---: |
| **Article 5** | 425 | 0 (0.0%) | 419 (98.6%) | 5 (1.2%) | 1 (0.2%) | 1.4% |
| **Article 6** | 136 | 0 (0.0%) | 136 (100.0%) | 0 (0.0%) | 0 (0.0%) | 0.0% |
| **Article 25** | 109 | 0 (0.0%) | 106 (97.2%) | 0 (0.0%) | 3 (2.8%) | 2.8% |
| **Article 32** | 80 | 0 (0.0%) | 70 (87.5%) | 6 (7.5%) | 4 (5.0%) | 12.5% |
| **Remaining Articles (Pooled)** | 131 | 0 (0.0%) | 131 (100.0%) | 0 (0.0%) | 0 (0.0%) | 0.0% |

## 4. Predictive Modeling on Disagreement: P(Static Wins | S != L)
- **Status:** statistically_unidentifiable (Defect B2 Sparsity Guard)
- **Notice:** Disagreement sample size (N=19) is insufficient (< 50) or contingency table contains zero observations (static_wins=11, llm_wins=8). The 12-parameter Wald model is statistically unidentifiable.
- **Disagreement Instances (N):** 19 (Static Wins: 11, LLM Wins: 8)

### Non-Parametric Sparsity Report:
- **Contingency 2x2:** {'both_correct': 0, 'both_incorrect': 862, 'static_only': 11, 'llm_only': 8}
- **Fisher's Exact Test:** Odds Ratio = 0.0, p-value = 1.0
- **McNemar Test:** Chi² = 0.2105, p-value = 0.646355
- **Failure Mode Note:** Disagreement sample size N_disagree=19 is insufficient (< 50) or contingency table contains zero observations in one or more cells. The 12-parameter Wald logistic regression model is statistically unidentifiable due to quasi-complete separation and extreme asymptotic variance inflation. Non-parametric exact Fisher and McNemar tests are reported instead.
