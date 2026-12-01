# Results

One folder per eval run, written by `python -m evals.run`, committed so every number and chart can be
rebuilt from a file:

- `config.json`: model, settings, git commit, hash of the case file, timings
- `episodes.jsonl`: one line per case and run, with the transcript, tool calls, answer, database state, tokens and cost
- `grades.jsonl`, `summary.json`, `summary.md`: from `python -m evals.grade <folder>`, which can re-grade at any time
