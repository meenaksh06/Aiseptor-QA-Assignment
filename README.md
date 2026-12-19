# Aiseptor QA Engineer Intern take-home: Vigil rejoin flow

This is a manual and AI-assisted QA assessment of **Vigil**, a fictional desktop exam client. It covers the join, disconnect and rejoin flow (spec v1.4). Expected behaviour comes from that spec, and every test was run against the Vigil practice sandbox using simulated server time.

**Author:** Meenaksh Singhania · **Date:** December 2026

## Results at a glance

| | |
|---|---|
| AI test cases reviewed | 20: 5 OK, 11 WRONG, 1 WEAK, 1 DUPLICATE, 2 UNCLEAR |
| New test cases added | 3 (TC-21 rejoin-window boundary, TC-22 rejoin limit, TC-23 ownership 404) |
| Cases run in the sandbox | 19 of the 20 originals + 3 new cases + extra spec checks |
| Bugs found | 3 (below) |
| Release decision | **Block** |

| ID | Bug | Severity |
|---|---|---|
| BUG-01 | The rejoin window is counted from the last heartbeat, not the DISCONNECTED mark. Candidates are auto-submitted 30 s early (4.2.0) or 45 s early (4.1.x) | Critical |
| BUG-02 | The 3rd rejoin locks the attempt. The sandbox enforces 2 rejoins instead of `max_rejoins = 3` | High |
| BUG-03 | A join at exactly S + late_join_grace (10:15:00 IST) is accepted. The spec bound is exclusive | Low |

## Files

| File | What it is |
|---|---|
| `Meenaksh_Singhania_Aiseptor_QA_Submission.pdf` | **The submission** (Parts A–D) |
| `02_submission.md` / `.html` | The same document as Markdown and HTML |
| `01_analysis_parts_A_B_plan.md` | Working analysis: requirement map, case review, test plan |
| `03_video_plan.md` | Outline for the Part E video |
| `run_sandbox.py` | Sandbox test runner |
| `results/` | Logs of every sandbox run (`.json` and `.md`), with the key and tokens redacted |

## Running the sandbox tests

You need Python 3 (standard library only) and a personal sandbox key from the assignment's sign-up page.

```bash
export VIGIL_KEY='your-key'              # kept in the shell only, never written to a file
python3 run_sandbox.py --list            # list scenarios
python3 run_sandbox.py TC-06             # run one scenario
python3 run_sandbox.py                   # run everything (about 7 min)
```

Each run writes `results/run-<timestamp>.json` and `.md`, and also updates `results/latest.md`.

How the runner works:
- Every scenario starts with `POST /sandbox/reset`, so the simulated clock never goes backwards.
- Each request sets an explicit `X-Sim-Time`. Test-case times are written in IST and converted to UTC (IST − 5:30).
- Each response is checked against the value the spec requires. **A FAIL is only a flag.** Check it by hand before calling it a bug.
- Requests are spaced 2 s apart to respect the sandbox rate limit. A request that gets no HTTP response (connection reset) is retried at the same `X-Sim-Time`, and the retry is recorded in the log.
- It sends a curl-style `User-Agent`, because Cloudflare blocks Python's default one (error 1010).

## Notes

- **The spec is the only source of truth.** Where the spec is silent (for example, whether a heartbeat at exactly the 30 s threshold still counts), the result is recorded as UNCLEAR, together with a question for the product team.
- **AI use:** Claude helped review the spec, write the runner and interpret results. Every finding was checked against the spec and the raw sandbox responses. Part D of the submission documents one example where an automated FAIL turned out not to be a bug.
- **Privacy:** the sandbox key and all session and rejoin tokens are redacted from every file here. Don't make this repository public before the submission deadline.
