# Vigil QA take-home: working analysis (Phases 1–5)

Status: **spec analysis and Part A review done. No sandbox request has been run yet.** Every "Expected" below comes from the spec (v1.4). The "Actual" values have to come from your own runs (see `run_sandbox.py`).

---

## 1. Requirement map (spec v1.4)

| Spec | Rule that drives expected results | Exact values for MOCK-101 |
|---|---|---|
| 2.1 | All timing uses server time. Terminal states (SUBMITTED, AUTO_SUBMITTED, TERMINATED) never become active again. One attempt per candidate per exam | — |
| 2.2.1 | Join window `S−10:00 ≤ t < S+grace`: **opening is inclusive, closing is exclusive** | Opens 09:50:00 IST = **04:20:00Z**. Last valid instant is 10:14:59.999 IST. **10:15:00 IST = 04:45:00Z is rejected** |
| 2.2.2 | `clock_started_at = max(S, join)`. FIXED_END: `ends_at = S + duration` | ends_at is **05:30:00Z (11:00 IST) for everyone**, late joiners included |
| 2.3.2 | DISCONNECTED once there has been **no *accepted* heartbeat** for the threshold. Accepted only if seq > last accepted seq. A duplicate or lower seq gets 200 `accepted:false` and does not count. A heartbeat to a DISCONNECTED attempt gets 409 RESUME_REQUIRED and the state stays the same | — |
| 2.3.3 | Timing depends on version. **The rejoin window is counted from the DISCONNECTED mark, not from the last heartbeat.** The last second of the window is included. Auto-submit happens 1 s after the window ends | ≥4.2.0: 10 s / 30 s / 300 s. 4.0.0–4.1.x: 15 s / 45 s / 120 s. <4.0.0: join gets 426 |
| 2.3.4 | The clock keeps running while disconnected. **ends_at never changes** | — |
| 2.3.5 | Whichever comes first closes the attempt: the end of the rejoin window or ends_at. A rejoin **at or after ends_at** gets 409 ATTEMPT_CLOSED | — |
| 2.3.6 | Client: overlay within 5 s, inputs disabled, auto-retry every 10 s, "Retry now" button | Client UI only. The sandbox can't test it |
| 2.4 | Force reconnect. Approve device change (next rejoin, **applies once**). Unlock: LOCKED→DISCONNECTED, +1 rejoin, **window restarts at unlock**. Terminate: any non-terminal state → TERMINATED | — |
| 2.5 note 1 | Rejoin accepts an expired session token if the rejoin_token is valid, and returns a fresh `session_token` | Session lasts 2 h |
| 2.5 ownership | Another candidate's attempt gets **404 ATTEMPT_NOT_FOUND, never 403** | — |
| 2.5.1 | Same Idempotency-Key with the same body gets **200** (not 201) and the same attempt_id. Same key with a different body gets 422. New key while ACTIVE/DISCONNECTED/LOCKED gets 409 ATTEMPT_ALREADY_EXISTS (details: attempt_id, state). New key after a terminal state gets 409 ATTEMPT_CLOSED. No consent gets 400. Too early gets 425 + `details.opens_at`. Too late gets 403 | — |
| 2.5.2 | Heartbeat: 409 RESUME_REQUIRED / 423 ATTEMPT_LOCKED / 409 ATTEMPT_CLOSED by state. `sent_at` is never used for timing | — |
| 2.5.3 a | Each successful rejoin rotates the token, and the old one gets 401 REJOIN_TOKEN_INVALID | — |
| 2.5.3 b | Rejoin from DISCONNECTED adds 1 to the count. Rejoin while still ACTIVE is a **resume**: 200, new token, **count unchanged** | — |
| 2.5.3 c | count == max (+ Unlock grants) when a rejoin arrives from DISCONNECTED: 423 and the attempt becomes LOCKED | max_rejoins = 3 (it was 2 before v1.3) |
| 2.5.3 d | Wrong X-Device-Id gets 403 DEVICE_MISMATCH. **State and count unchanged, window keeps running** | — |
| 2.5.3 e | A rejoin to a terminal attempt gets 409 ATTEMPT_CLOSED + details.state. A rejoin to a LOCKED attempt gets 423 | — |
| Note 2 | Same token, **within 10 s of its successful use, same device**: the same 200 body again, count unchanged | — |
| Note 3 | Rejoins after a Force reconnect never count and never lock | — |
| 2.8 | Recent changes are the main regression risk: v1.4 device approval + replay-safe window, v1.3 max_rejoins 3 + 404 ownership | — |

Two gaps in the spec that matter for several cases:
- **G1. The exact instant of the DISCONNECTED mark.** "No accepted heartbeat for 30 s" doesn't say whether the gap must be ≥ 30 s or > 30 s. The rejoin window has an explicit inclusivity rule, but the threshold doesn't. This makes TC-19 UNCLEAR and can move every exact rejoin-window boundary by up to 1 s.
- **G2. What "applies once" consumes** for a device-change approval (see TC-20).

---

## 2. Part A: review of TC-01 to TC-20

Timeline used below (4.2.0): last accepted heartbeat at T. Mark at T+30 s. Rejoin accepted up to and including second T+330 s. Auto-submit at T+331 s. IST = UTC+05:30.

| Case | Verdict | Spec section | What's wrong | Corrected case or expected result |
|---|---|---|---|---|
| TC-01 | OK | | | |
| TC-02 | DUPLICATE | 2.5.3 | Same flow as TC-01. The spec gives `device.os` no behaviour, so macOS doesn't exercise any different rule. | Duplicate of TC-01. Keep it only as a platform smoke test, not as a spec test. |
| TC-03 | WRONG | 2.2.1 | The window is `t < S + 15:00`, so 10:15:00 is the first rejected instant, not the last allowed one. | Join at 10:15:00 IST (04:45:00Z) → **403 JOIN_WINDOW_CLOSED**. Last allowed second: join at 10:14:59 IST (04:44:59Z) → 201, ACTIVE, clock_started_at 2027-01-20T04:44:59Z, ends_at 2027-01-20T05:30:00Z. |
| TC-04 | WRONG | 2.2.2, 2.2.3 | MOCK-101 is FIXED_END, so ends_at = S + 60 min. The full-duration expectation only holds under FULL_DURATION. clock_started_at is correct. | 201, clock_started_at 2027-01-20T04:42:00Z, **ends_at 2027-01-20T05:30:00Z** (48 min usable). |
| TC-05 | WRONG | 2.5.1 | A replay with the same key and the same body returns **200**, not 201. | 1st request → 201 attempt_id X. Identical retry with K1 3 s later → **200**, attempt_id X. Check that only one attempt exists: join with a new key → 409 ATTEMPT_ALREADY_EXISTS, details.attempt_id X, details.state ACTIVE. |
| TC-06 | WRONG | 2.3.2, 2.3.3 | The window counts from the DISCONNECTED mark (10:30:30), not from the last heartbeat. It runs to 10:35:30, so 10:35:10 is inside it. | Rejoin at 10:35:10 IST (05:05:10Z) → **200**, ACTIVE, rejoin_count 1, rejoins_remaining 2, ends_at 05:30:00Z, new rejoin_token. (To test expiry, rejoin at 10:35:31 IST (05:05:31Z) or later → 409 ATTEMPT_CLOSED, details.state AUTO_SUBMITTED. See TC-21.) |
| TC-07 | WRONG | 2.3.3 | 4.1.x uses a 45 s threshold and a **120 s** window, not 300 s. Mark 10:40:45, window ends 10:42:45, auto-submit 10:42:46. | Rejoin at 10:44:00 IST (05:14:00Z) → **409 ATTEMPT_CLOSED**, details.state AUTO_SUBMITTED. (Last accepted rejoin: 10:42:45 IST / 05:12:45Z → 200.) |
| TC-08 | WRONG | 2.3.4 | The clock is not paused and lost time is not given back. ends_at never changes. "Time remaining shown" is UI-only and has no checkable API value. | Rejoin at 10:23:00 IST → 200, rejoin_count 1, **ends_at stays 2027-01-20T05:30:00Z**. Time remaining drops from 40:00 at 10:20 to 37:00 at 10:23. |
| TC-09 | WRONG | 2.5.3 a, note 2 | The join token was rotated by the first rejoin at 10:22:00. Reusing it 3 min later is outside the 10 s replay window. | Rejoin at 10:25:00 IST with the join token → **401 REJOIN_TOKEN_INVALID**. State stays DISCONNECTED, rejoin_count 1. A rejoin with the token from the 10:22 response → 200, rejoin_count 2, rejoins_remaining 1. |
| TC-10 | WRONG | 2.5.3 note 2 | Same token, same device, 4 s after it was used successfully: the replay-safe window applies. The "Session expired" message appears nowhere in the spec. | Retry → **200 with the same body as the first response** (same new rejoin_token, rejoin_count 1, rejoins_remaining 2). rejoin_count does not change. |
| TC-11 | OK | | | |
| TC-12 | OK | | | |
| TC-13 | WRONG | 2.5.3 d | A device mismatch leaves state and rejoin_count unchanged. | **403 DEVICE_MISMATCH**. State DISCONNECTED, rejoin_count 0, rejoins_remaining 3, the window keeps running. A follow-up rejoin from the original device with the same (still valid) token, inside the window → 200, rejoin_count 1. |
| TC-14 | WRONG | 2.3.2, 2.5.2 | 40 s > 30 s threshold, so the attempt is already DISCONNECTED. Heartbeats can't revive it. | Next heartbeat → **409 RESUME_REQUIRED**. State stays DISCONNECTED, rejoin_count 0. The client must call rejoin → 200, rejoin_count 1. |
| TC-15 | OK | | | |
| TC-16 | WRONG | 2.3.5 | ends_at (11:00:00 IST) comes before the window end (11:03:30), so it wins. | At 11:00:00 IST the attempt becomes AUTO_SUBMITTED. Rejoin at 11:00:20 IST (05:30:20Z) → **409 ATTEMPT_CLOSED**, details.state AUTO_SUBMITTED. |
| TC-17 | WEAK | 2.3.6, 2.5.3 | "Slow network", "a few times", "gracefully" and "no data lost" are not measurable. The spec has no answer-save API, so data loss can't be checked. | Rewrite against 2.3.6: client 4.2.0. Cut the network at 10:20:00 IST. Check the "Reconnecting" overlay appears by 10:20:05, every answer input is disabled, an automatic rejoin attempt is made every 10 s (network log), and "Retry now" triggers an immediate rejoin. Restore the network at 10:21:00. Expect the next rejoin → 200, rejoin_count 1, overlay gone, inputs enabled. |
| TC-18 | OK | | | |
| TC-19 | UNCLEAR | 2.3.2, 2.3.3 | The spec doesn't say whether a gap of exactly 30.000 s already counts as "no accepted heartbeat for the threshold" (≥ vs >), or which wins when a heartbeat arrives as the mark is evaluated. The rejoin window has an explicit last-second rule, but the threshold has none. | Question for the team: "Is DISCONNECTED set when the gap reaches 30 s or only when it exceeds 30 s? Is a heartbeat arriving at exactly last+30.000 s accepted (200 `accepted:true`) or answered with 409 RESUME_REQUIRED?" |
| TC-20 | UNCLEAR | 2.4, 2.5.3 d | "Lets the next rejoin come from a different X-Device-Id. Applies once" has two readings: (a) the approval is spent by the next rejoin from any device, or (b) it's spent only when a different device actually uses it. Under (a) the expected result is 403 DEVICE_MISMATCH with rejoin_count 1. Under (b) it's 200 with rejoin_count 2. | Question for the team: "Is the approval consumed by the next successful rejoin from any device, or only by a rejoin that uses a different X-Device-Id? Do a resume or a failed rejoin consume it? Once laptop B rejoins, does B become the bound device?" |

Tally: OK 5 (01, 11, 12, 15, 18). WRONG 11. WEAK 1. DUPLICATE 1. UNCLEAR 2.

Why the five OK cases really are OK (these are the ones most likely to be marked wrong by mistake):
- **TC-01**: mark 10:20:30, window to 10:25:30. 10:22:00 is the first rejoin, so the join token is still valid. 200 / count 1 / remaining 2 / ends_at unchanged / new token all match.
- **TC-11**: Note 3 says rejoins after a Force reconnect never count and never lock. Count stays 3 and the result is 200, not 423.
- **TC-12**: the rejoin arrives 12 s after the last heartbeat, before the 30 s mark, so it's a resume (2.5.3 b): 200, count unchanged, new token.
- **TC-15**: note 1 says exactly this.
- **TC-18**: Unlock grants +1 (limit 3+1 = 4) and restarts the window at 10:42:00, so it ends 10:47:00. 10:46:30 is inside. The count goes 3 → 4, so **rejoins_remaining 0 is correct** even though it looks wrong. (The token to use is the one from the 3rd successful rejoin. The 423 didn't rotate it.)

Judgement calls worth checking yourself (good material for Part D):
- TC-15 OK vs WEAK: the case gives no times. It's runnable in the sandbox, though: log in at 08:30 IST so the token expires at 10:30, then rejoin after that. I chose OK because the case contradicts nothing and can be executed.
- TC-14 could also be called WEAK ("40 s" with no timestamps). I chose WRONG because the expected result contradicts 2.3.2 for any reading, and WRONG takes priority.

---

## 3. Part A: three missing cases (picked by risk)

Why these three: two of them cover the **changelog items** that no case checks (v1.3 max_rejoins 2→3 and v1.3 404 ownership). The third covers the boundary that decides whether a candidate loses the exam. No original case tests any of them at its exact value.

**TC-21 · Rejoin at the last second of the window, and one second after**
- Objective: check the inclusive last second and the auto-submit 1 s after the window ends.
- Preconditions: client 4.2.0, joined 09:55:00 IST. Last accepted heartbeat at 10:30:00 IST (04:25:00Z + 210 heartbeats). No manual heartbeats.
- Steps (run A): network drops at 10:30:05 IST. Confirm the mark: the state is ACTIVE at 10:30:29 and DISCONNECTED at 10:30:30. Call rejoin with the join token at **10:35:30 IST (05:05:30Z)**.
- Expected A: **200**, ACTIVE, rejoin_count 1, rejoins_remaining 2, ends_at 2027-01-20T05:30:00Z, new rejoin_token.
- Steps (run B, after reset): same setup. Call rejoin at **10:35:31 IST (05:05:31Z)**.
- Expected B: **409 ATTEMPT_CLOSED**, details.state AUTO_SUBMITTED. The proctor view shows AUTO_SUBMITTED.
- Spec: 2.3.2, 2.3.3 (last-second rule), 2.3.5, 2.6.
- Risk: an off-by-one here wrongly auto-submits a candidate's exam (data loss, Critical) or keeps a dead attempt open. Note: if the mark turns out to be at 10:30:31 (gap G1), shift both rejoins by +1 s and record that.

**TC-22 · Fourth rejoin after three used locks the attempt**
- Objective: check max_rejoins = 3 (v1.3) and the DISCONNECTED → LOCKED transition.
- Preconditions: 4.2.0, joined 09:55:00 IST.
- Steps: three disconnect/rejoin cycles, each rejoin 55 s after the network drop and each using the latest token: drops at 10:00:05, 10:05:05, 10:10:05 IST, rejoins at 10:01:00, 10:06:00, 10:11:00. Then the network drops at 10:15:05 and you call rejoin at 10:16:00 with the token from the 3rd rejoin. Then send a heartbeat at 10:16:05 and rejoin again at 10:16:10.
- Expected: rejoins 1–3 → 200 with counts 1/2/3 and remaining 2/1/0. 4th → **423 ATTEMPT_LOCKED**. State LOCKED, rejoin_count 3. Heartbeat → **423 ATTEMPT_LOCKED**. Rejoin again → 423.
- Spec: 2.5.3 c, 2.5.3 e, 2.5.2, 2.6.
- Risk: an implementation still on v1.2 (max 2) would lock a legitimate candidate on the 3rd rejoin. If the limit isn't enforced, a candidate can disconnect as often as they like.

**TC-23 · Another candidate's attempt returns 404, never 403**
- Objective: check the ownership rule (v1.3).
- Preconditions: sessions for C-1 and C-2. C-1 joined at 09:55:00 IST on laptop-A.
- Steps: (1) At 09:56 IST, C-2 sends a heartbeat to C-1's attempt_id. (2) C-1's network drops at 10:00:05. (3) At 10:01:00, C-2 calls rejoin on C-1's attempt with C-1's **valid** rejoin_token and laptop-A. (4) C-2 calls rejoin on a made-up attempt_id. (5) At 10:01:05, C-1 calls rejoin with the same token.
- Expected: (1), (3) and (4) → **404 ATTEMPT_NOT_FOUND** with the same error body, so the responses can't be told apart. (3) doesn't change C-1's attempt: still DISCONNECTED, count 0. (5) → 200, rejoin_count 1, which shows the token wasn't consumed.
- Spec: 2.5 Ownership, 2.7.
- Risk: a 403, or any difference between "exists but not yours" and "doesn't exist", lets attackers probe attempt IDs. A cross-candidate rejoin that succeeds would be an account takeover.

Considered and left out because of the limit (they go in the risk matrix): terminal-state invariants (terminate, then rejoin/heartbeat/join), heartbeat seq duplicates, join-lobby opening at 04:20:00Z, consent 400, 426 for <4.0.0, rejoin exactly at ends_at.

---

## 4. Part B: execution plan

Run everything with `run_sandbox.py` (stdlib Python). It resets before each scenario, so X-Sim-Time never goes backwards. It logs every request with its X-Sim-Time and the response, redacts the key and all tokens, and auto-compares against the spec expectations below. **The script's PASS/FAIL is only a first pass. Read each failing step yourself before calling it a bug.**

Selected cases: they cover every timing rule, every token rule and both changelog areas.

| Case run | Why | Key requests (UTC X-Sim-Time) | Expected (spec) |
|---|---|---|---|
| TC-03 (corrected) | Exclusive join boundary | join 04:44:59Z / (reset) join 04:45:00Z | 201, ends_at 05:30:00Z / 403 JOIN_WINDOW_CLOSED |
| TC-04 (corrected) | FIXED_END | join 04:42:00Z | 201, clock_started_at 04:42:00Z, ends_at 05:30:00Z |
| TC-05 (corrected) | Idempotency | join K1 04:25:00Z, K1 04:25:03Z, new key 04:25:06Z, K1 + other body 04:25:09Z | 201 / 200 same id / 409 ATTEMPT_ALREADY_EXISTS / 422 |
| TC-06 + TC-21 | Window measured from the mark, last second | down 05:00:05Z, rejoin 05:05:10Z / 05:05:30Z / 05:05:31Z | 200 / 200 / 409 AUTO_SUBMITTED |
| TC-07 (corrected) | 4.1.x timing | 4.1.3, down 05:10:05Z, rejoin 05:12:45Z / 05:12:46Z / 05:14:00Z | 200 / 409 / 409 |
| TC-09 (corrected) | Token rotation | rejoin 04:52:00Z, down 04:54:05Z, old token 04:55:00Z, new token 04:55:03Z | 200 / 401 / 200, count 2 |
| TC-10 (corrected) | Replay-safe | rejoin 04:51:00Z, same at 04:51:04Z, same at 04:51:20Z | 200 / identical 200 / 401 |
| TC-11 | Force reconnect at the limit | 3 cycles, force-reconnect, rejoin | 200, count 3 |
| TC-12 | Resume | down 04:50:02Z, rejoin 04:50:12Z | 200, count 0, new token |
| TC-13 (corrected) | Device | rejoin laptop-B 04:51:00Z, laptop-A 04:51:03Z | 403, count 0 / 200, count 1 |
| TC-14 (corrected) | Heartbeat after mark | down 04:50:05Z, heartbeat 04:50:45Z | 409 RESUME_REQUIRED |
| TC-15 | Expired session | session 03:00Z, down 05:01:05Z, rejoin 05:02:00Z | 200 + session_token |
| TC-16 (corrected) | ends_at wins | down 05:28:05Z, rejoin 05:30:00Z / 05:30:20Z / 05:29:59Z | 409 / 409 / 200 |
| TC-18 | Unlock | lock 05:10:00Z, unlock 05:12:00Z, rejoin 05:16:30Z | 200, count 4, remaining 0 |
| TC-22, TC-23 | New cases | see above | see above |
| TC-19, TC-20 | Observe only (UNCLEAR) | — | Record as Unclear whatever the result |

Setup notes:
- **Key**: from `/signup` with the email the assignment was sent to. Put it only in the env var `VIGIL_KEY` and in the form's key field. Never in the doc, screenshots or video.
- **IST→UTC**: subtract 5 h 30 min (10:22:00 IST = 04:52:00Z).
- **Heartbeat alignment**: join at 04:25:00Z with 4.2.0 gives heartbeats on every :x0 second. Calling network-down 5 s after a heartbeat makes the last heartbeat unambiguous. The script prints the last-heartbeat value from the network-down response, so you can confirm it.
- Budget: about 200 requests at 1.1 s spacing, roughly 4–5 minutes. The limit is 3,000.

Results table to fill in **only from your real log**:

| Case | Requests sent (method, path, X-Sim-Time) | Expected, from the spec | Actual status and key fields | Pass / Fail / Blocked / Unclear |
|---|---|---|---|---|
| … | (copy from `results/*.md`) | | | |

---

## 5. Risk matrix (beyond the 20 cases)

| Risk area | Potential failure | Impact | Covered by | Spec status | Action |
|---|---|---|---|---|---|
| Rejoin-window boundary | Off-by-one at T+330/T+331 | Wrongful auto-submit | TC-21 | Defined (2.3.3) | Run TC-21 |
| Mark instant | ≥ vs > at 30 s | Moves every boundary by 1 s | TC-19 | **Unclear (G1)** | Ask the team |
| ends_at vs window | Rejoin accepted after the exam ended | Extra time, unfair | TC-16 corrected | Defined (2.3.5) | Run, incl. exactly 05:30:00Z |
| Rejoin limit | Locks at 2 (pre-v1.3) or never locks | Wrongful lock / abuse | TC-22, TC-18 | Defined | Run |
| Token lifecycle | Old token accepted, or replay window missing/too long | Session hijack / double count | TC-09, TC-10 | Defined | Run |
| Replay from another device within 10 s | 200 instead of an error | Hijack | — | **Unclear**: 401 vs 403 precedence not defined | Ask |
| Device approval | Approval reusable or consumed wrongly | Impersonation / lockout | TC-20 | **Unclear (G2)** | Ask |
| Device mismatch | Counts as a rejoin, or resets the window | Burns rejoins | TC-13 corrected | Defined | Run |
| Heartbeat seq | Duplicate/lower seq counted as accepted | Dead client looks alive | — (risk only) | Defined (2.3.2) | Optional extra run |
| Ownership | 403 or a different body for a foreign id | ID probing / takeover | TC-23 | Defined | Run |
| Terminal states | Rejoin or join revives a TERMINATED attempt | Integrity breach | — (risk only) | Defined (2.1, 2.5.3 e) | Extra run included in script |
| Idempotency | Second attempt created on retry | Duplicate attempts | TC-05 corrected | Defined | Run |
| Concurrency | Two simultaneous rejoins / join+join / rejoin racing auto-submit | Double count, two attempts | — | **Unclear**: no ordering rules | Ask: "Which wins when a rejoin and auto-submit share the same second?" |
| Client offline UX | Inputs not disabled during the overlay | Answers lost | TC-17 rewrite | Defined (2.3.6) | Manual client test, not sandbox |
| Session expiry during ACTIVE | Heartbeats get 401 and cause a disconnect | Unexpected disconnects | — | **Unclear**: do heartbeats with an expired session count? | Ask |

---

## 6. What happens next

1. Run `run_sandbox.py` (instructions are at the top of the file) and send me `results/latest.md`.
2. With real results, I'll draft Part C bug reports (only for real deviations), the release decision, Part D, the video plan and the final document.
