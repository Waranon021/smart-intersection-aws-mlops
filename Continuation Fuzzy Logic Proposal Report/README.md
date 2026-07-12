# Fuzzy Continuation Report

This folder is the submission-ready Springer Nature LaTeX version of the continuation report for **AT87.9003 : Selected Topic: AI for Smart City**.

Main files:

- `Fuzzy Continuation Report.tex` — report source
- `Fuzzy Continuation Report.pdf` — compiled submission
- `references.bib` — bibliography
- `sn-jnl.cls` and `sn-mathphys-num.bst` — official Springer Nature template files supplied by the author
- `fig*.png` — flattened report figures for portable compilation

Build from PowerShell:

```powershell
pdflatex "Fuzzy Continuation Report.tex"
bibtex "Fuzzy Continuation Report"
pdflatex "Fuzzy Continuation Report.tex"
pdflatex "Fuzzy Continuation Report.tex"
```

The old report remains unchanged in `smart_intersection_latex_report` and is also archived as `Older Proposal Report/Proposal Report.pdf`.
