# An AI agent and a missing day: the lab

One day of data never reached the clean table. Everything else looked healthy. Does Claude notice? This repo has the data, the questions, the scoring and every recorded answer behind the Medium post [Fresh Data, Wrong Answers: My AI Agent Missed a Lost Day 63 Times Out of 100](https://medium.com/@sjksingh/fresh-data-wrong-answers-my-ai-agent-missed-a-lost-day-63-times-out-of-100-60c1d849fe5d).

![Warnings by what Claude could see](graphics/fig-fix.png)

All data is made up. Localhost ports only. Tested on a Mac with Docker Desktop and Python 3.12.

## Run it, no AI needed
```
./setup.sh                                 # about 1.5 minutes with the images already pulled
.venv/bin/python lab/check.py              # 102 checks
.venv/bin/python lab/run.py --show         # the exact prompts
.venv/bin/python lab/run.py --fake silent  # a scripted agent, tests the scoring
```
`setup.sh` shows four dbt tests passing and `v2_no_missing_events` failing with 1,838 rows. That failure is the point.

Remove everything: `docker compose down -v; rm -rf .env .venv`

## Count the recorded answers
```
.venv/bin/python lab/run.py --score results/main
.venv/bin/python lab/run.py --names results/main   # which answers name 15 December
```

| Folder in `results/` | What | Runs | Warned, on the questions the lost day changes | Cost |
|---|---|---|---|---|
| `pilot` | Three questions, before the main test. Not counted in the post | 12 | 9 of 12 | $0.64 |
| `main` | Table or Cube, with or without a freshness table | 160 | 37 of 100 | $6.48 |
| `daily-counts` | With a table of raw and loaded events per day | 80 | 50 of 50 | $3.20 |
| `one-more-sentence` | Freshness table, one sentence added to its description | 50 | 50 of 50 | $2.77 |

`results.jsonl` has every answer and note, `calls/` every query, `judge.jsonl` the second reading by Claude. Its `rule` field is an older word search that misread "fully loaded" as a warning. Nothing uses it.

Setups: `ch_*` reads the ClickHouse table, `cube_*` goes through Cube. `_fresh` adds the freshness table, `_days` the daily counts, `_note` the extra sentence.

## Run it with Claude, costs money
Needs the `claude` CLI. Costs are its own estimate.
```
.venv/bin/python lab/run.py --pilot --only main    # 12 runs
.venv/bin/python lab/run.py --full --only main     # 160 runs, then --judge DIR
```

## What was changed for publication
- **Labels.** Category names, one column name and one phrase in the prompt were replaced with neutral words, the same way in the code and in the recorded results. No number was changed.
- **The code is tidier.** Three scripts became one, and the right answers now come from the raw ClickHouse table, where the original used a copy in Postgres. `check.py` confirms that this lab builds the recorded prompts exactly and gets the same numbers.
- The AI runs were not repeated after these changes. The part that calls Claude was tested with a stand-in program.

## Limits
One model, one lost day, questions written by the author, and data chosen so that one day matters. The failed night is simulated by leaving the day out of the dbt model.
