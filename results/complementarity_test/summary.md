# Phase 2 Complementarity & Disagreement Analysis (Contribution C1)

## 1. Dataset & Instance Alignment
- **Total Static Instances Evaluated:** 40
- **Total LLM Instances Evaluated:** 40
- **Matched Instances Joined:** 40
- **Unmatched Static Instances:** 0
- **Unmatched LLM Instances:** 0

## 2. Four-Cell Contingency Table (Global & by Granularity)
| Partition | Total | Cell 1 (Both Correct) | Cell 2 (Both Incorrect) | Cell 3 (Static Only) | Cell 4 (LLM Only) | Disagreement Rate |
| :--- | :---: | :---: | :---: | :---: | :---: | :---: |
| **Global Benchmark** | 40 | 12 (30.0%) | 8 (20.0%) | 11 (27.5%) | 9 (22.5%) | 50.0% |
| **Granularity: File** | 13 | 4 (30.8%) | 2 (15.4%) | 4 (30.8%) | 3 (23.1%) | 53.8% |
| **Granularity: Module** | 13 | 4 (30.8%) | 3 (23.1%) | 3 (23.1%) | 3 (23.1%) | 46.2% |
| **Granularity: Line** | 14 | 4 (28.6%) | 3 (21.4%) | 4 (28.6%) | 3 (21.4%) | 50.0% |

## 3. Four-Cell Contingency Table (Partitioned by Article)
| Article Partition | Total | Cell 1 (Both Correct) | Cell 2 (Both Incorrect) | Cell 3 (Static Only) | Cell 4 (LLM Only) | Disagreement Rate |
| :--- | :---: | :---: | :---: | :---: | :---: | :---: |
| **Article 5** | 20 | 6 (30.0%) | 4 (20.0%) | 5 (25.0%) | 5 (25.0%) | 50.0% |
| **Article 6** | 0 | 0 (0.0%) | 0 (0.0%) | 0 (0.0%) | 0 (0.0%) | 0.0% |
| **Article 25** | 0 | 0 (0.0%) | 0 (0.0%) | 0 (0.0%) | 0 (0.0%) | 0.0% |
| **Article 32** | 20 | 6 (30.0%) | 4 (20.0%) | 6 (30.0%) | 4 (20.0%) | 50.0% |
| **Remaining Articles (Pooled)** | 0 | 0 (0.0%) | 0 (0.0%) | 0 (0.0%) | 0 (0.0%) | 0.0% |

## 4. Predictive Modeling on Disagreement: P(Static Wins | S != L)
- **Disagreement Instances (N):** 20 (Static Wins: 11, LLM Wins: 9)
- **Model Discriminative Power (ROC-AUC):** 1.0000
- **McFadden's Pseudo-R²:** 0.9479
- **Log-Likelihood:** Full = -0.72, Null = -13.76

| Predictor Feature | Coef (β) | Std Error | Odds Ratio (OR) | 95% Confidence Interval | Wald p-value | FDR (BH) q-value |
| :--- | :---: | :---: | :---: | :---: | :---: | :---: |
| `Intercept` | +331.2999 | 179.8629 | **761572367528788498784773043828568326298224530319491775853609200572659253593265916323511736245033334867255064717446319374927548296435209926082560.0000** | [0.0000, 957798986338530454530847828176446730483282670186515374747367936336443328015964849107915874360744279668348077322197362295906686716333255879659601640067911075967700396229476282851676416554199986864322475466068118032385049087750281562305310265126272886182883961520430592839911160052917515079752089600.0000] | 6.5481e-02 | — |
| `granularity_file` | -1.3205 | 3.1678 | **0.2670** | [0.0005, 132.7285] | 6.7679e-01 | 0.9983 |
| `granularity_module` | -2.6966 | 3.7668 | **0.0674** | [0.0000, 108.4355] | 4.7406e-01 | 0.9983 |
| `log10_char_length` | -119.5740 | 56.8463 | **0.0000** | [0.0000, 0.0003] | 3.5425e-02 | 0.2480 |
| `article_5` | -0.1876 | 86.6050 | **0.8290** | [0.0000, 43334250884717090122101841812689334683314661055859013511837941231366701056.0000] | 9.9827e-01 | 0.9983 |
| `article_32` | +0.1874 | 86.6050 | **1.2061** | [0.0000, 63046496261671413389938947207922061797371585333206182020932389979503460352.0000] | 9.9827e-01 | 0.9983 |
| `scanner_hints_count` | +0.1874 | 86.6050 | **1.2061** | [0.0000, 63046496215566113697727247770909716155490121922267213486054945410351366144.0000] | 9.9827e-01 | 0.9983 |
| `hint_unencrypted_http` | +0.1874 | 86.6050 | **1.2061** | [0.0000, 63046496220959700809654782443874090545802462874970330196999778137488228352.0000] | 9.9827e-01 | 0.9983 |

**Excluded Candidate Features (Zero Variance / Collinear):**
- `article_6`: zero variance
- `article_25`: zero variance
- `is_kotlin`: zero variance
