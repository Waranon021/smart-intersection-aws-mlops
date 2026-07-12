# Smart Intersection Proposal Report - Springer Nature Format

Main file: `main.tex`

This folder contains the original cloud-assisted smart-intersection proposal, now reformatted with the official Springer Nature `sn-jnl` class. The pre-Springer version is preserved in `../Older Proposal Report/`.

Recommended build command from this folder:

```powershell
pdflatex -interaction=nonstopmode -file-line-error main.tex
pdflatex -interaction=nonstopmode -file-line-error main.tex
```

This version fixes:

- Student name, ID, course, institute, and instructor metadata.
- Figure/caption mismatch in the AWS evidence section and appendix.
- Result summary table readability by splitting it into two tables.
- Literature review integration with the Visual Analytic for Traffic Impact Assessment paper.
- Clearer wording that separates the proposed full-scale deployment from the implemented AWS analytics prototype.
