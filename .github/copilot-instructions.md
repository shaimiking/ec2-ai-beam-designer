
# Engineering & Coding Standards (Eurocode 2 RC Beam Designer)

## Design Standard
- Follow **EN 1992-1-1 (Eurocode 2)** with standard recommended values ($\gamma_c = 1.50$, $\gamma_s = 1.15$, $\alpha_{cc} = 0.85$ unless overridden by National Annex parameters).
- Cite specific Eurocode 2 clauses in docstrings (e.g., `EN 1992-1-1 Cl. 6.1`, `Cl. 9.2.1.1`).

## Strict SI Units
- **Lengths & Dimensions:** `mm` (convert span `m` to `mm` explicitly at boundaries)
- **Forces:** `kN` or `N` (document explicitly in variable names, e.g., `m_ed_knm`, `v_ed_kn`)
- **Moments:** `kNm` (convert to `Nmm` via `* 1e6` inside section formulas)
- **Stress / Strength:** `MPa` (`N/mm²`)
- **Rebar Area:** `mm²`

## Architecture Rules
- **Never** rely on LLMs to perform structural arithmetic or code checks.
- All engineering functions must be pure, deterministic, type-hinted, and covered by `pytest` unit tests verified against hand calculations.
