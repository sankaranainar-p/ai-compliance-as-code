# Phase 2 Complementarity & Disagreement Analysis (Contribution C1)

## 1. Dataset & Instance Alignment
- **Total Static Instances Evaluated:** 887
- **Total LLM Instances Evaluated:** 50
- **Matched Instances Joined:** 50
- **Unmatched Static Instances:** 837
- **Unmatched LLM Instances:** 0

## 2. Four-Cell Contingency Table (Global & by Granularity)
| Partition | Total | Cell 1 (Both Correct) | Cell 2 (Both Incorrect) | Cell 3 (Static Only) | Cell 4 (LLM Only) | Disagreement Rate |
| :--- | :---: | :---: | :---: | :---: | :---: | :---: |
| **Global Benchmark** | 50 | 0 (0.0%) | 49 (98.0%) | 1 (2.0%) | 0 (0.0%) | 2.0% |
| **Granularity: File** | 0 | 0 (0.0%) | 0 (0.0%) | 0 (0.0%) | 0 (0.0%) | 0.0% |
| **Granularity: Module** | 15 | 0 (0.0%) | 15 (100.0%) | 0 (0.0%) | 0 (0.0%) | 0.0% |
| **Granularity: Line** | 35 | 0 (0.0%) | 34 (97.1%) | 1 (2.9%) | 0 (0.0%) | 2.9% |

## 3. Four-Cell Contingency Table (Partitioned by Article)
| Article Partition | Total | Cell 1 (Both Correct) | Cell 2 (Both Incorrect) | Cell 3 (Static Only) | Cell 4 (LLM Only) | Disagreement Rate |
| :--- | :---: | :---: | :---: | :---: | :---: | :---: |
| **Article 5** | 17 | 0 (0.0%) | 16 (94.1%) | 1 (5.9%) | 0 (0.0%) | 5.9% |
| **Article 6** | 13 | 0 (0.0%) | 13 (100.0%) | 0 (0.0%) | 0 (0.0%) | 0.0% |
| **Article 25** | 5 | 0 (0.0%) | 5 (100.0%) | 0 (0.0%) | 0 (0.0%) | 0.0% |
| **Article 32** | 4 | 0 (0.0%) | 4 (100.0%) | 0 (0.0%) | 0 (0.0%) | 0.0% |
| **Remaining Articles (Pooled)** | 11 | 0 (0.0%) | 11 (100.0%) | 0 (0.0%) | 0 (0.0%) | 0.0% |

## 4. Predictive Modeling on Disagreement: P(Static Wins | S != L)
- **Status:** insufficient_data
- **Notice:** Fewer than 2 disagreement instances to fit logistic regression.
