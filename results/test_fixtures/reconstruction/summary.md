# Audit Sufficiency & Verdict Reconstructability Benchmark (Contribution C3)

- **Evaluated Samples ($N$):** 40
- **Intact Clean-Room Accuracy $V(R)$:** 90.0%
- **Permuted Baseline Accuracy $V(R_{\text{permuted}})$:** 57.5%
- **Reconstruction Sufficiency Delta ($\Delta_{\text{rec}}$):** +32.5%
- **Minimal Sufficient Record ($R^*$):** $R \setminus \{\Pi_{\text{decision}}\} = \mathcal{G}_{\text{AST}} + \mathcal{P}_{\text{static}}$
- **Fallback / Timeout Reconstructability:** 100.0%

## Backward Minimality Ablation Table

| Configuration | Retained Fields | Reconstructed Acc | Retention % | Minimal ($R^*$) |
| :--- | :--- | :---: | :---: | :---: |
| Full Record $R$ | $\mathcal{G}_{\text{AST}} + \mathcal{P}_{\text{static}} + \Pi_{\text{decision}}$ | 90.0% | 100.0% | No |
| $R \setminus \{\Pi_{\text{decision}}\}$ | $\mathcal{G}_{\text{AST}} + \mathcal{P}_{\text{static}}$ | 90.0% | 100.0% | Yes |
| $R \setminus \{\mathcal{P}_{\text{static}}\}$ | $\mathcal{G}_{\text{AST}} + \Pi_{\text{decision}}$ | 55.0% | 61.1% | No |
| $R \setminus \{\mathcal{G}_{\text{AST}}\}$ | $\mathcal{P}_{\text{static}} + \Pi_{\text{decision}}$ | 90.0% | 100.0% | Yes |
| Scrambled Baseline $R_{\text{permuted}}$ | None (Scrambled $\mathcal{G}_{\text{AST}}$) | 57.5% | 63.9% | No |
