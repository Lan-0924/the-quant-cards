from pathlib import Path
PAPER_DIR = Path(__file__).resolve().parents[1]  # papers/<version>/
REPO_ROOT = Path(__file__).resolve().parents[3]
import re

with open(PAPER_DIR / 'paper.tex', 'r', encoding='utf-8') as f:
    text = f.read()

# 1. Fix markdown bold
text = text.replace('**QuantCard Platform**', r'\textbf{QuantCard Platform}')
text = text.replace('**Qualified Alpha Subset**', r'\textbf{Qualified Alpha Subset}')

# 2. Fix inline code ticks and underscores
text = text.replace('In `pool_aggregate.py`, we replaced two-pass demeaning with a one-pass formula using `np.einsum`:',
                    r'In \texttt{pool\_aggregate.py}, we replaced two-pass demeaning with a one-pass formula using \texttt{np.einsum}:')

text = text.replace(r'w_t^{\text{EW}} = \text{to\_positions}\left( \frac{1}{N} \sum_{i=1}^N w_{i,t} \right)',
                    r'w_t^{\text{EW}} = \operatorname{to\_positions}\left( \frac{1}{N} \sum_{i=1}^N w_{i,t} \right)')

text = text.replace('Applying `to_positions` after averaging restores exact dollar neutrality and unit gross exposure.',
                    r'Applying \texttt{to\_positions} after averaging restores exact dollar neutrality and unit gross exposure.')

text = text.replace('Implemented in `quantcard.evaluation.mvo`, walk-forward MVO',
                    r'Implemented in \texttt{quantcard.evaluation.mvo}, walk-forward MVO')

text = text.replace('enforced via LAPACK `eigh`.',
                    r'enforced via LAPACK \texttt{eigh}.')

text = text.replace('To address transaction friction, `quantcard.evaluation.turnover_aware_mvo` incorporates',
                    r'To address transaction friction, \texttt{quantcard.evaluation.turnover\_aware\_mvo} incorporates')

text = text.replace('Implemented in `quantcard.evaluation.arw1`.',
                    r'Implemented in \texttt{quantcard.evaluation.arw1}.')

text = text.replace('Implemented in `quantcard.evaluation.arw2`.',
                    r'Implemented in \texttt{quantcard.evaluation.arw2}.')

text = text.replace('verified at the unit-test level (`test_arw1.py`, `test_arw2.py`), but',
                    r'verified at the unit-test level (\texttt{test\_arw1.py}, \texttt{test\_arw2.py}), but')

with open(PAPER_DIR / 'paper.tex', 'w', encoding='utf-8') as f:
    f.write(text)

print('Updated main.tex successfully.')
