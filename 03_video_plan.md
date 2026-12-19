# Part E: video plan (3 min or less, aim for about 2:30)

**Bug to show:** BUG-01 (rejoin window counted from the last heartbeat). It has the highest severity and the clearest live demo.

## Before you hit record
1. Open a **new** terminal and run `export VIGIL_KEY='...'`, then run `clear`. The key must never appear on screen, and don't scroll up afterwards.
2. Have these open side by side: the terminal (in the assignment folder) and the spec PDF at **page 4 (section 2.3.3 table + the "whole last second" paragraph)**.
3. Do one dry run of `python3 run_sandbox.py TC-06` so you know what the output looks like (about 1 minute). The script already redacts tokens, and it never prints the key.
4. Camera off is fine. Use Loom or QuickTime, then upload to YouTube as **unlisted** (or Loom with link access on).

## Flow and talking points (in your own words, not read out)

**0:00–0:20 · Context**
"I'm testing Vigil's disconnect and rejoin flow against spec v1.4. I'll show the most serious bug I found: candidates are auto-submitted before their rejoin window has actually closed."

**0:20–0:50 · The spec rule** (show page 4)
- The 4.2.0 row: 30 s disconnect threshold, 300 s rejoin window, "counted from the DISCONNECTED mark".
- The paragraph below it: the whole last second counts, and auto-submit happens 1 s after.
- "So if the last heartbeat is at 05:00:00, the mark is 05:00:30, and a rejoin must work up to 05:05:30."

**0:50–1:50 · Live demo**: run `python3 run_sandbox.py TC-06` and point at:
- the `network-down` line: `last_heartbeat_at: 05:00:00Z`
- run B: `GET` at 05:00:29 → ACTIVE, and at 05:00:30 → DISCONNECTED. "This confirms the mark is at 05:00:30."
- `rejoin @ 05:05:30Z -> 409 ATTEMPT_CLOSED, AUTO_SUBMITTED`. "Per the spec this should be 200."
- run A: even 05:05:10, which is 20 s inside the window, is rejected.

**1:50–2:15 · Pinning it down**
"I narrowed it with extra runs: 05:05:00 is accepted, 05:05:01 is rejected. So the server counts 300 s from the last heartbeat, not from the mark, and the candidate loses the whole 30 s threshold. On client 4.1.x they lose 45 s of a 120 s window."

**2:15–2:40 · Why it matters**
"AUTO_SUBMITTED is a terminal state. The spec says it can never become active again, and a proctor's unlock only works on LOCKED. So a candidate who did everything right loses their exam with no recovery. That's why I rated it Critical and would block the release. And interestingly, it's the same mistake the AI made in test case TC-06."

## Checklist
- [ ] The key and tokens are never visible (the script redacts tokens, and you ran `clear` after the export)
- [ ] Under 3:00
- [ ] Link set to unlisted / anyone with the link
