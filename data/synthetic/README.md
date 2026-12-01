# SynthETIC step (GPL-3)

`timelines.R` calls [SynthETIC](https://cran.r-project.org/package=SynthETIC) (GPL-3) and is licensed GPL-3 to
match. It runs as a separate step: it reads `data/staging/claims_seed.csv` and writes
`data/staging/timelines.csv` and `data/staging/payments.csv`. Only those output files feed the database, so the
rest of this repository stays MIT. A full copy of the GPL-3 is at https://www.gnu.org/licenses/gpl-3.0.txt.

```bash
Rscript -e 'install.packages("SynthETIC")'
```

```bash
python data/build.py seed && Rscript data/synthetic/timelines.R data/staging
```
