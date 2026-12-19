# Aiseptor – QA Engineer Intern
## Vigil Exam Client: join, disconnect and rejoin (spec v1.4)
### Manual & AI-Assisted Testing Assessment

Candidate: Meenaksh Singhania · Video link: submitted through the form

---

## 1. Executive summary

- **Part A:** I reviewed all 20 AI-written cases against spec v1.4. Verdicts: 5 OK, 11 WRONG, 1 WEAK, 1 DUPLICATE, 2 UNCLEAR. I added 3 cases (TC-21 to TC-23). Two of them cover v1.3 changelog items that no original case tested.
- **Part B:** I ran 19 of the 20 cases against the sandbox (TC-02 was not run because it duplicates TC-01), plus the 3 new cases and a set of extra spec checks. All runs used simulated time and were logged request by request.
- **Part C:** I found 3 bugs, each reproduced in more than one run:

| ID | Bug | Severity |
|---|---|---|
| BUG-01 | The rejoin window is counted from the last heartbeat, not from the DISCONNECTED mark. Candidates are auto-submitted 30 s (4.2.0) or 45 s (4.1.x) early | **Critical** |
| BUG-02 | The 3rd rejoin locks the attempt. The sandbox enforces 2 rejoins, not max_rejoins = 3 | **High** |
| BUG-03 | A join at exactly S + late_join_grace (10:15:00 IST) is accepted | **Low** |

- **Release decision:** block (Section 9).

---

## 2. Understanding of the system

Vigil is a desktop exam client. Once a candidate joins, the attempt is **ACTIVE** and the client sends heartbeats. If the server receives no *accepted* heartbeat for the disconnect threshold, it marks the attempt **DISCONNECTED** (the "mark"). The candidate can then **rejoin** with a single-use, rotating `rejoin_token` within a rejoin window counted from the mark. If they miss the window, or the exam's `ends_at` passes first, the attempt is **AUTO_SUBMITTED**. Rejoins are capped by `max_rejoins`, and going over it gives **LOCKED**. Proctors can force a reconnect, approve a device change, unlock or terminate. Terminal states (SUBMITTED, AUTO_SUBMITTED, TERMINATED) are final.

The behaviour that matters most is **timing**, because every timing decision uses server time and its boundaries decide whether a candidate keeps their exam. Next come **token and device rules** (security), and then **counting and limits**.

---

## 3. Specification and requirement analysis

Key values for MOCK-101 (S = 10:00:00 IST = 04:30:00Z, FIXED_END, 60 min, grace 15 min, max_rejoins 3):

| Rule | Spec | Exact value used in testing |
|---|---|---|
| Join window `S−10:00 ≤ t < S+grace` | 2.2.1 | Accepted 04:20:00Z ≤ t < 04:45:00Z. **04:45:00Z must be rejected** |
| FIXED_END | 2.2.2 | `ends_at` = 05:30:00Z for every candidate, including late joiners |
| Mark = no *accepted* heartbeat for the threshold | 2.3.2, 2.3.3 | 4.2.0: 30 s. 4.0–4.1.x: 45 s. Duplicate or lower `seq` doesn't count |
| Rejoin window counted **from the mark**, last second included, auto-submit 1 s after | 2.3.3 | 4.2.0: last heartbeat T, mark T+30, accepted through T+330, auto-submit T+331 |
| `ends_at` wins over the window | 2.3.5 | A rejoin at or after 05:30:00Z gets 409 ATTEMPT_CLOSED |
| Token rotation, replay-safe for 10 s from the same device | 2.5.3 a, note 2 | Old token gets 401 REJOIN_TOKEN_INVALID |
| Resume (rejoin before the mark) doesn't count | 2.5.3 b | `rejoin_count` unchanged |
| Lock when `rejoin_count` already equals the max | 2.5.3 c | Rejoins 1–3 succeed. The 4th from DISCONNECTED gets 423 + LOCKED |
| Device mismatch changes nothing | 2.5.3 d | 403. State, count and window unchanged |
| Ownership gets 404, never 403 | 2.5 | — |

Two gaps in the spec affect results:
- **G1.** It doesn't say whether the mark is set when the gap reaches exactly the threshold (≥) or only once it exceeds it (>). See TC-19.
- **G2.** It doesn't say what "applies once" consumes for a device-change approval. See TC-20.

---

## 4. Part A: review of the 20 AI-written test cases

IST = UTC+05:30. Timeline for 4.2.0: last accepted heartbeat at T, mark at T+30 s, rejoin accepted through T+330 s, auto-submit at T+331 s.

| Case | Verdict | Spec section | What's wrong | Corrected case or expected result |
|---|---|---|---|---|
| TC-01 | OK | | | |
| TC-02 | DUPLICATE | 2.5.3 | Same flow and checks as TC-01. The spec gives `device.os` no behaviour, so macOS exercises no different rule. | Duplicate of TC-01. Keep it only as a platform smoke test. |
| TC-03 | WRONG | 2.2.1 | The window is `t < S + 15:00`, so 10:15:00 is the first rejected instant, not the last allowed one. | Join at 10:15:00 IST (04:45:00Z) → **403 JOIN_WINDOW_CLOSED**. Last allowed second: 10:14:59 IST (04:44:59Z) → 201, ACTIVE, clock_started_at 04:44:59Z, ends_at 05:30:00Z. |
| TC-04 | WRONG | 2.2.2, 2.2.3 | MOCK-101 is FIXED_END, so ends_at = S + 60 min. The expected result only holds under FULL_DURATION. | 201, clock_started_at 2027-01-20T04:42:00Z, **ends_at 2027-01-20T05:30:00Z** (48 min usable). |
| TC-05 | WRONG | 2.5.1 | A replay with the same key and the same body returns **200**, not 201. | 1st request → 201 (attempt X). Identical retry with K1 → **200**, attempt_id X. Confirm only one attempt exists: a new key → 409 ATTEMPT_ALREADY_EXISTS, details.attempt_id X. |
| TC-06 | WRONG | 2.3.2, 2.3.3 | The window counts from the mark (10:30:30), not from the last heartbeat. It runs to 10:35:30, so 10:35:10 is inside it. | Rejoin at 10:35:10 IST (05:05:10Z) → **200**, ACTIVE, rejoin_count 1, rejoins_remaining 2, ends_at 05:30:00Z, new token. (Expiry is tested in TC-21.) |
| TC-07 | WRONG | 2.3.3 | 4.1.x uses a 45 s threshold and a **120 s** window, not 300 s. Mark 10:40:45, accepted through 10:42:45. | Rejoin at 10:44:00 IST (05:14:00Z) → **409 ATTEMPT_CLOSED**, details.state AUTO_SUBMITTED. |
| TC-08 | WRONG | 2.3.4 | The clock keeps running during a disconnect and ends_at never changes. "Time remaining shown" is UI-only. | Rejoin at 10:23:00 IST → 200, rejoin_count 1, **ends_at stays 2027-01-20T05:30:00Z**. Time remaining goes from 40:00 to 37:00. |
| TC-09 | WRONG | 2.5.3 a, note 2 | The join token was rotated by the 10:22:00 rejoin. Reusing it 3 min later is outside the 10 s replay window. | **401 REJOIN_TOKEN_INVALID**. State DISCONNECTED, rejoin_count 1. A rejoin with the token from the 10:22 response → 200, rejoin_count 2, rejoins_remaining 1. |
| TC-10 | WRONG | 2.5.3 note 2 | Same token, same device, 4 s after it was used: the replay-safe window applies. The "Session expired" message isn't in the spec. | **200 with the same body as the first response** (same new token, rejoin_count 1, rejoins_remaining 2). Count unchanged. |
| TC-11 | OK | | | |
| TC-12 | OK | | | |
| TC-13 | WRONG | 2.5.3 d | A device mismatch leaves state and rejoin_count unchanged. | **403 DEVICE_MISMATCH**. DISCONNECTED, rejoin_count 0, rejoins_remaining 3, the window keeps running. A rejoin from the original device with the same token → 200, rejoin_count 1. |
| TC-14 | WRONG | 2.3.2, 2.5.2 | 40 s > 30 s threshold, so the attempt is already DISCONNECTED. A heartbeat can't revive it. | **409 RESUME_REQUIRED**. State stays DISCONNECTED, rejoin_count 0. A rejoin → 200, rejoin_count 1. |
| TC-15 | OK | | | |
| TC-16 | WRONG | 2.3.5 | ends_at (11:00:00 IST) comes before the window end (11:03:30), so it wins. | Rejoin at 11:00:20 IST (05:30:20Z) → **409 ATTEMPT_CLOSED**, details.state AUTO_SUBMITTED. |
| TC-17 | WEAK | 2.3.6 | "Slow network", "a few times", "gracefully" and "no data lost" can't be measured. The spec has no answer-save API to check. | Client 4.2.0. Cut the network at 10:20:00. Check: "Reconnecting" overlay by 10:20:05, every answer input disabled, a rejoin attempt every 10 s, "Retry now" triggers an immediate rejoin. Restore the network at 10:21:00. Next rejoin → 200, rejoin_count 1, overlay gone, inputs enabled. |
| TC-18 | OK | | | |
| TC-19 | UNCLEAR | 2.3.2, 2.3.3 | The spec doesn't say whether a gap of exactly 30.000 s counts as "no accepted heartbeat for the threshold", or which wins when a heartbeat and the mark evaluation coincide. The rejoin window has an explicit last-second rule, but the threshold has none. | Ask: "Is DISCONNECTED set when the gap reaches 30 s or only when it exceeds 30 s? Is a heartbeat at exactly last+30.000 s accepted or answered with 409 RESUME_REQUIRED?" |
| TC-20 | UNCLEAR | 2.4, 2.5.3 d | "Lets the next rejoin come from a different X-Device-Id. Applies once" has two readings: the approval is spent by the next rejoin from any device (expected: 403, count 1), or only by a rejoin that actually uses a new device (expected: 200, count 2). | Ask: "Is the approval consumed by the next successful rejoin from any device, or only when a different X-Device-Id uses it? Does a resume or a failed rejoin consume it? Does laptop B then become the bound device?" |

Why the five OK cases are correct:
- **TC-01**: mark 10:20:30, accepted to 10:25:30, first rejoin, so the join token is valid.
- **TC-11**: note 3 says rejoins after a Force reconnect never count or lock.
- **TC-12**: 12 s is before the 30 s mark, so it's a resume (2.5.3 b).
- **TC-15**: this is exactly note 1.
- **TC-18**: Unlock grants +1 (limit 4) and restarts the window at 10:42:00, so it runs to 10:47:00. The count goes 3 → 4, so **rejoins_remaining 0 is correct**.

---

## 5. Part A: three additional test cases

Selection: the highest-risk gaps. TC-22 and TC-23 cover the two **v1.3 changes** (max_rejoins 2→3, ownership 404) that no original case checks. TC-21 covers the boundary that decides whether a candidate keeps their exam. All three went on to run in Part B, and TC-21 and TC-22 exposed bugs.

**TC-21 · Rejoin at the last second of the window, and one second after**
- Preconditions: client 4.2.0, joined 09:55:00 IST. The automatic heartbeats run until the network drops.
- Steps: (1) Network drops at 10:30:05 IST. The last accepted heartbeat is 10:30:00. (2) Check the state is ACTIVE at 10:30:29 and DISCONNECTED at 10:30:30 (the mark). (3) Run A: call rejoin with the join token at **10:35:30 IST (05:05:30Z)**. (4) Run B, after a reset with the same setup: call rejoin at **10:35:31 IST (05:05:31Z)**.
- Expected: A → **200**, ACTIVE, rejoin_count 1, rejoins_remaining 2, ends_at 05:30:00Z, new token. B → **409 ATTEMPT_CLOSED**, details.state AUTO_SUBMITTED.
- Spec: 2.3.2, 2.3.3 (last-second rule, auto-submit 1 s after), 2.3.5.
- Risk: an off-by-one here irreversibly auto-submits a candidate who reconnected in time.

**TC-22 · The fourth rejoin locks the attempt; the third doesn't**
- Preconditions: client 4.2.0, joined 09:55:00 IST.
- Steps: three disconnect/rejoin cycles, each using the latest token, each rejoin 55 s after the network drop (always after the mark): drops at 10:00:05, 10:05:05 and 10:10:05, rejoins at 10:01:00, 10:06:00 and 10:11:00. Then the network drops at 10:39:05 and you call rejoin at 10:40:00. Then send a heartbeat at 10:40:05.
- Expected: rejoins 1–3 → 200, rejoin_count 1/2/3, rejoins_remaining 2/1/0. 4th → **423 ATTEMPT_LOCKED**, state LOCKED, rejoin_count 3. Heartbeat → **423 ATTEMPT_LOCKED**.
- Spec: 2.5.3 c, 2.5.3 e, 2.5.2, 2.6, 2.8 (v1.3).
- Risk: an implementation still on v1.2 (max 2) locks legitimate candidates. A missing limit allows unlimited disconnects.

**TC-23 · Another candidate's attempt returns 404, never 403**
- Preconditions: sessions for C-1 and C-2. C-1 joined at 09:55:00 IST on laptop-A.
- Steps: (1) At 09:56, C-2 sends a heartbeat to C-1's attempt. (2) C-1's network drops at 10:00:05. (3) At 10:01:00, C-2 calls rejoin on C-1's attempt with C-1's **valid** token and laptop-A. (4) C-2 calls rejoin on a made-up attempt_id. (5) At 10:01:05, C-1 calls rejoin with the same token.
- Expected: (1), (3) and (4) → **404 ATTEMPT_NOT_FOUND** with identical bodies. C-1's attempt is unchanged (DISCONNECTED, count 0). (5) → 200, rejoin_count 1, which shows the token wasn't consumed.
- Spec: 2.5 Ownership, 2.7, 2.8 (v1.3).
- Risk: a 403, or any difference in the response, lets attackers probe attempt IDs. A cross-candidate rejoin that succeeds would be an account takeover.

---

## 6. Additional risk and coverage analysis

| Risk area | Potential failure | Impact | Coverage | Spec status | Result / action |
|---|---|---|---|---|---|
| Rejoin-window boundary | Window anchored wrongly or off by one | Wrongful, irreversible auto-submit | TC-06, TC-07, TC-21 | Defined | **BUG-01** |
| Rejoin limit | Wrong max | Legitimate candidates locked | TC-22, TC-11, TC-18 | Defined | **BUG-02** |
| Join-window boundary | Inclusive close | Late access | TC-03 | Defined | **BUG-03** |
| ends_at vs window | Rejoin after the exam ended | Extra time | TC-16 | Defined | Pass (incl. 05:29:59 / 05:30:00) |
| Token lifecycle | Old token reusable, or replay window broken | Hijack / double count | TC-09, TC-10 | Defined | Pass |
| Device binding | Mismatch counted as a rejoin, or window reset | Burned rejoins | TC-13 | Defined | Pass |
| Ownership | 403 or different body | ID probing | TC-23 | Defined | Pass |
| Heartbeat seq | Duplicate/lower seq counted | Dead client looks alive | Extra | Defined | Pass |
| Terminal states | Revived attempt | Integrity breach | Extra | Defined | Pass |
| Mark instant (≥ vs >) | 1 s shift on every boundary | Boundary disputes | TC-19 | **Unclear (G1)** | Sandbox uses ≥ (observed). Ask the team |
| Device approval scope | Consumed wrongly or reusable | Lockout / impersonation | TC-20 | **Unclear (G2)** | Sandbox: consumed by the next rejoin from any device. Ask |
| Concurrency (two rejoins, rejoin vs auto-submit in the same second) | Double count, inconsistent state | Data integrity | — | **Unclear**: no ordering rules | Ask: "Which wins when a rejoin and auto-submit share the same second?" |
| Replay from another device within 10 s | 200 instead of an error | Hijack | — | **Unclear**: 401 vs 403 precedence | Ask |
| Session expiry while ACTIVE | Heartbeats get 401 and cause a disconnect | Unexpected disconnects | — | **Unclear** | Ask whether heartbeats with an expired session token count |
| Client offline UX | Inputs not disabled under the overlay | Lost answers | TC-17 (rewrite) | Defined (2.3.6) | Manual client test, outside the sandbox |

---

## 7. Part B: sandbox test execution

Method: a Python script I built with AI help sends every request with explicit `X-Sim-Time`. Each scenario starts with `POST /sandbox/reset` and `POST /sandbox/session` (C-1) at 04:00:00Z (03:00:00Z for TC-15). Unless stated, the join is `POST /v2/exams/MOCK-101/attempts` at 04:25:00Z with client 4.2.0 and `X-Device-Id: laptop-A`. Network drops use `POST /sandbox/attempts/{id}/network-down`. State checks use `GET /sandbox/attempts/{id}`.

Runs on 19 Dec 2026, all under my key:
- **R0** = 16:40 (TC-04 only)
- **R1** = 16:49 (full run; about 20 requests got connection resets and never reached the sandbox, so those steps are discarded)
- **R2** = 17:14 (rerun, with any retry logged)
- **R3** = 17:28 (boundary pinpointing)

| Case | Requests sent (method, path, X-Sim-Time) | Expected, from the spec | Actual status and key fields | Result |
|---|---|---|---|---|
| TC-01 (R1) | network-down 04:50:01Z (last heartbeat 04:50:00Z). POST /v2/attempts/{id}/rejoin 04:52:00Z | 200, ACTIVE, count 1, remaining 2, ends_at 05:30:00Z, new token | 200, ACTIVE, count 1, remaining 2, ends_at 05:30:00Z, new token | **Pass** |
| TC-03 corr. (R1, R2, R3) | join 04:44:59Z. Reset. Join 04:45:00Z. Reset. Join 04:45:01Z | 201 / **403 JOIN_WINDOW_CLOSED** / 403 | 201 / **201 ACTIVE**, clock_started_at 04:45:00Z (R1 and R2) / 403 JOIN_WINDOW_CLOSED | **Fail → BUG-03** |
| TC-04 corr. (R0, R1) | join 04:42:00Z | 201, clock_started_at 04:42:00Z, ends_at 05:30:00Z | 201, 04:42:00Z, 05:30:00Z | **Pass** |
| TC-05 corr. (R2) | join K1 04:25:00Z. Same K1 + body 04:25:03Z. New key 04:25:06Z. K1 + other fingerprint 04:25:09Z | 201 / 200 same id / 409 ATTEMPT_ALREADY_EXISTS / 422 | 201 / 200, same attempt_id / 409, details {attempt_id, ACTIVE} / 422 IDEMPOTENCY_MISMATCH | **Pass** |
| TC-06 corr. (R2) | network-down 05:00:05Z (last heartbeat 05:00:00Z). Rejoin 05:05:10Z | 200, ACTIVE, count 1 (window runs to 05:05:30Z) | **409 ATTEMPT_CLOSED**, AUTO_SUBMITTED | **Fail → BUG-01** |
| TC-07 corr. (R2) | 4.1.3. network-down 05:10:05Z (last heartbeat 05:10:00Z). Rejoin 05:14:00Z. Separate runs at 05:12:45Z and 05:12:46Z | 05:14:00 → 409 AUTO_SUBMITTED. 05:12:45 → 200. 05:12:46 → 409 | 409 / **409** / 409 | **Pass** as written. Boundary run **Fail → BUG-01** |
| TC-09 corr. (R2) | rejoin 04:52:00Z. Down 04:54:05Z. Rejoin with original token 04:55:00Z. GET 04:55:01Z. Rotated token 04:55:03Z | 200 / 401 REJOIN_TOKEN_INVALID / DISCONNECTED, count 1 / 200, count 2, remaining 1 | as expected | **Pass** |
| TC-10 corr. (R2) | rejoin 04:51:00Z. Same token 04:51:04Z. GET 04:51:05Z. Same token 04:51:20Z | 200 / identical 200 / count 1 / 401 | 200 / identical 200 (same token, count 1) / count 1 / 401 | **Pass** |
| TC-11 (R2) | 3 cycles: rejoins 04:31:00Z, 04:36:00Z, 04:41:00Z | Precondition: rejoin_count 3 | 3rd rejoin → 423 ATTEMPT_LOCKED | **Blocked** by BUG-02 |
| TC-12 (R2) | network-down 04:50:02Z. Rejoin 04:50:12Z | 200, ACTIVE, count 0, new token | 200, ACTIVE, count 0, remaining 3, new token | **Pass** |
| TC-13 corr. (R2) | down 04:50:05Z. Rejoin with laptop-B 04:51:00Z. GET 04:51:01Z. Laptop-A 04:51:03Z | 403 DEVICE_MISMATCH / DISCONNECTED, count 0 / 200, count 1 | as expected | **Pass** (the R1 run is void: its network-down never reached the server) |
| TC-14 corr. (R1) | down 04:50:05Z. Heartbeat seq 1 04:50:45Z. GET 04:50:46Z. Rejoin 04:51:00Z | 409 RESUME_REQUIRED / DISCONNECTED / 200, count 1 | as expected | **Pass** |
| TC-15 (R2) | session 03:00:00Z (expires 05:00:00Z). Down 05:01:05Z. Rejoin 05:02:00Z. Heartbeat with old token 05:02:05Z, new token 05:02:08Z | 200 + session_token / 401 UNAUTHENTICATED / 200 accepted | 200, count 1, `session_token` present / 401 / 200 accepted:true | **Pass** |
| TC-16 corr. (R2) | down 05:28:05Z. Separate runs: rejoin 05:30:20Z, 05:30:00Z, 05:29:59Z | 409 / 409 / 200 | 409 AUTO_SUBMITTED / 409 AUTO_SUBMITTED / 200, count 1 | **Pass** |
| TC-18 (R2, R3) | Lock reached at the 3rd rejoin 04:41:00Z (BUG-02). Unlock 04:42:00Z. Rejoin 04:42:30Z | Precondition: LOCKED with count 3 | Precondition unreachable. Partial check (R3): unlock → DISCONNECTED, rejoin → 200 | **Blocked** by BUG-02 |
| TC-19 (R1) | down 05:00:05Z. Heartbeat seq 1 at 05:00:30Z. GET 05:00:31Z | Not defined (G1) | 409 RESUME_REQUIRED, DISCONNECTED | **Unclear** |
| TC-20 (R2) | approve-device 04:40:00Z. Down 04:45:05Z. Laptop-A rejoin 04:46:00Z. Down 04:50:05Z. Laptop-B rejoin 04:51:00Z | Not defined (G2) | 200, count 1 / 403 DEVICE_MISMATCH, count 1 | **Unclear** |
| TC-21 new (R2, R3) | down 05:00:05Z. GET 05:00:29Z / 05:00:30Z. Separate runs: rejoin 05:05:00Z, 05:05:01Z, 05:05:30Z, 05:05:31Z | ACTIVE / DISCONNECTED. 200, 200, **200**, 409 | ACTIVE / DISCONNECTED. 200, **409**, **409**, 409 | **Fail → BUG-01** |
| TC-22 new (R2, R3) | rejoins 04:31:00Z, 04:36:00Z, 04:41:00Z. GET 04:41:01Z. Heartbeat 04:41:05Z | 3rd → 200, count 3, remaining 0 | 3rd → **423 ATTEMPT_LOCKED**. GET: LOCKED, count 2, remaining 1. Heartbeat → 423 | **Fail → BUG-02** |
| TC-23 new (R2) | C-2 heartbeat on C-1's attempt 04:26:00Z. Down 04:30:05Z. C-2 rejoin 04:31:00Z. C-2 rejoin on a fake id 04:31:02Z. GET 04:31:03Z. C-1 rejoin 04:31:05Z | 404 ×3, identical body / unchanged / 200, count 1 | 404 ATTEMPT_NOT_FOUND ×3, identical / DISCONNECTED, count 0 / 200, count 1 | **Pass** |
| Extra (R2) | join 04:19:59Z, 04:20:00Z. Join without consent. Join on client 3.9.9. Heartbeat seq 5/5/3 then GET 04:50:44Z / 04:50:46Z. Terminate, then heartbeat / rejoin / join | 425 + opens_at / 201 / 400 / 426 / accepted true/false/false, mark 30 s after the last *accepted* heartbeat / 409 ATTEMPT_CLOSED ×3 | all as expected | **Pass** |

---

## 8. Part C: bug reports

### BUG-01: The rejoin window is counted from the last heartbeat instead of the DISCONNECTED mark, so candidates are auto-submitted early

- **Environment and preconditions:** Vigil sandbox, exam MOCK-101, candidate C-1. Client 4.2.0 (also reproduced on 4.1.3), X-Device-Id laptop-A. Attempt joined at 04:25:00Z and ACTIVE. Automatic heartbeats run every 10 s until the network drops.
- **Steps to reproduce:**
  1. `POST /sandbox/reset`, X-Sim-Time 2027-01-20T04:00:00Z.
  2. `POST /sandbox/session` `{"candidate_id":"C-1"}`, X-Sim-Time 04:00:00Z.
  3. `POST /v2/exams/MOCK-101/attempts`, X-Sim-Time 04:25:00Z → 201.
  4. `POST /sandbox/attempts/{id}/network-down`, X-Sim-Time 05:00:05Z → `last_heartbeat_at: 05:00:00Z`.
  5. `GET /sandbox/attempts/{id}` at 05:00:29Z → ACTIVE. At 05:00:30Z → **DISCONNECTED** (mark confirmed at 05:00:30Z).
  6. `POST /v2/attempts/{id}/rejoin` with the join `rejoin_token`, X-Sim-Time **05:05:30Z**.
- **Expected result:** **200**, state ACTIVE, rejoin_count 1, rejoins_remaining 2, ends_at 05:30:00Z. The rejoin window is counted *from the DISCONNECTED mark* (300 s for ≥4.2.0) and includes its whole last second, so rejoins are accepted through 05:05:30.999Z, with auto-submit at 05:05:31Z (spec 2.3.3, 2.3.5).
- **Actual result:** `409 {"error":{"code":"ATTEMPT_CLOSED","message":"Attempt is closed","details":{"state":"AUTO_SUBMITTED"}}}`.
- **Boundary (separate runs, same setup):** 05:05:00Z → 200, 05:05:01Z → 409, 05:05:10Z → 409. On 4.1.3 (last heartbeat 05:10:00Z, mark 05:10:45Z, spec accepts through 05:12:45Z): 05:12:00Z → 200, 05:12:01Z → 409, 05:12:45Z → 409. The sandbox closes the window at **last heartbeat + window** instead of **mark + window**, which takes away the full threshold: 30 s on 4.2.0 and 45 s on 4.1.x.
- **Severity: Critical.** A candidate who reconnects inside the window the spec guarantees has the exam irreversibly AUTO_SUBMITTED. Terminal states can never become active again (2.1), and a proctor's Unlock only applies to LOCKED attempts, so there's no recovery. For 4.1.x clients the usable window shrinks by 27% (165 s → 120 s after the last heartbeat).
- **Evidence (R2 run, attempt att_f4rnsg. Key and tokens redacted):**
```
GET /sandbox/attempts/att_f4rnsg
X-Candidate-Key: <redacted>   X-Sim-Time: 2027-01-20T05:00:30Z
→ 200 {"attempt_id":"att_f4rnsg","candidate_id":"C-1","state":"DISCONNECTED","ends_at":"2027-01-20T05:30:00Z","rejoin_count":0,"rejoins_remaining":3}

POST /v2/attempts/att_f4rnsg/rejoin
X-Candidate-Key: <redacted>   X-Sim-Time: 2027-01-20T05:05:30Z
Authorization: Bearer <redacted>   X-Client-Version: 4.2.0   X-Device-Id: laptop-A
{"rejoin_token":"<redacted>","device":{"os":"windows","fingerprint":"a3f9c1e7"}}
→ 409 {"error":{"code":"ATTEMPT_CLOSED","message":"Attempt is closed","details":{"state":"AUTO_SUBMITTED"}}}
```

### BUG-02: The third rejoin locks the attempt; the sandbox enforces 2 rejoins instead of max_rejoins = 3

- **Environment and preconditions:** Vigil sandbox, MOCK-101, C-1, client 4.2.0, laptop-A. Attempt joined at 04:25:00Z. No proctor actions before the lock.
- **Steps to reproduce:**
  1. Reset and session at 04:00:00Z. Join at 04:25:00Z → 201, rejoins_remaining 3.
  2. network-down 04:30:05Z. Rejoin 04:31:00Z → 200, rejoin_count 1, rejoins_remaining 2.
  3. network-down 04:35:05Z. Rejoin (latest token) 04:36:00Z → 200, rejoin_count 2, **rejoins_remaining 1**.
  4. network-down 04:40:05Z. Rejoin (latest token) **04:41:00Z**.
  5. `GET /sandbox/attempts/{id}` at 04:41:01Z. Heartbeat seq 1 at 04:41:05Z.
- **Expected result:** step 4 → **200**, ACTIVE, rejoin_count 3, rejoins_remaining 0. The lock applies only "when rejoin_count already equals max_rejoins", and max_rejoins is 3 (spec 2.5.3 c, 2.2.3, changelog v1.3). Only a 4th rejoin should get 423.
- **Actual result:** step 4 → `423 {"error":{"code":"ATTEMPT_LOCKED","message":"Rejoin limit reached; attempt is locked"}}`. Step 5 → state **LOCKED** with rejoin_count 2 and **rejoins_remaining 1**, which contradicts itself. Heartbeat → 423 ATTEMPT_LOCKED.
- **Reproduced in:** 4 runs (TC-11, TC-18 and TC-22 in R2, and PIN in R3). Note: after a proctor Unlock (04:42:00Z) the rejoin at 04:42:30Z succeeds (200, count 3), so the only way to recover is through a proctor.
- **Severity: High.** Any candidate with two network drops is locked out of the exam on the third, which the spec allows. They lose exam time while waiting for a proctor, and the API's own `rejoins_remaining: 1` misleads both the client and the proctor. A workaround exists (proctor Unlock), so I rated it High rather than Critical.
- **Evidence (R3 run, attempt att_es2z3g):**
```
POST /v2/attempts/att_es2z3g/rejoin
X-Candidate-Key: <redacted>   X-Sim-Time: 2027-01-20T04:41:00Z
Authorization: Bearer <redacted>   X-Client-Version: 4.2.0   X-Device-Id: laptop-A
{"rejoin_token":"<redacted>","device":{"os":"windows","fingerprint":"a3f9c1e7"}}
→ 423 {"error":{"code":"ATTEMPT_LOCKED","message":"Rejoin limit reached; attempt is locked"}}

GET /sandbox/attempts/att_es2z3g   X-Sim-Time: 2027-01-20T04:41:01Z
→ 200 {"attempt_id":"att_es2z3g","candidate_id":"C-1","state":"LOCKED","ends_at":"2027-01-20T05:30:00Z","rejoin_count":2,"rejoins_remaining":1}
```

### BUG-03: A join at exactly S + late_join_grace (10:15:00 IST) is accepted

- **Environment and preconditions:** Vigil sandbox, MOCK-101, C-1, client 4.2.0, laptop-A. No existing attempt.
- **Steps to reproduce:**
  1. `POST /sandbox/reset` at 04:00:00Z. `POST /sandbox/session` (C-1) at 04:00:00Z.
  2. `POST /v2/exams/MOCK-101/attempts` with a new Idempotency-Key and consent true, X-Sim-Time **2027-01-20T04:45:00Z**.
- **Expected result:** **403 JOIN_WINDOW_CLOSED**. A join is accepted only while `server time < S + late_join_grace` = 04:45:00Z, so the closing bound is exclusive (spec 2.2.1, 2.5.1, 2.7).
- **Actual result:** `201 {"attempt_id":"att_dapc2k","state":"ACTIVE","clock_started_at":"2027-01-20T04:45:00Z","ends_at":"2027-01-20T05:30:00Z","rejoin_count":0,"rejoins_remaining":3}` (rejoin_token redacted). Control checks: 04:44:59Z → 201 (correct). 04:45:01Z → 403 JOIN_WINDOW_CLOSED (correct). So it's an inclusive-bound off-by-one at exactly 04:45:00Z. Reproduced in R1 and R2.
- **Severity: Low.** It lets a candidate in for one extra second past the published cut-off, which breaks an access rule that all candidates should face equally. Under FIXED_END the candidate gains no extra exam time, and only a one-second slot is affected.
- **Evidence (R2 run):**
```
POST /v2/exams/MOCK-101/attempts
X-Candidate-Key: <redacted>   X-Sim-Time: 2027-01-20T04:45:00Z
Authorization: Bearer <redacted>   X-Client-Version: 4.2.0   X-Device-Id: laptop-A
Idempotency-Key: e6c4bf19-827e-4edc-a77e-c807553b48e3
{"candidate_id":"C-1","device":{"os":"windows","fingerprint":"a3f9c1e7"},"consent":{"recording":true}}
→ 201 {"attempt_id":"att_dapc2k","state":"ACTIVE","clock_started_at":"2027-01-20T04:45:00Z","ends_at":"2027-01-20T05:30:00Z","rejoin_token":"<redacted>","rejoin_count":0,"rejoins_remaining":3}
```

---

## 9. Part C: production release recommendation

**Block.** Disconnected candidates are irreversibly auto-submitted 30 s (4.2.0) or 45 s (4.1.x) before the spec's rejoin window closes, with no proctor recovery, and the third rejoin wrongly locks attempts (max_rejoins is 3). Both break exam continuity for real candidates. The join-window off-by-one alone would not block.

---

## 10. Part D: AI-assisted testing evidence

**Tool:** Claude (Claude Code). I used it to review the spec, build a sandbox test runner that compares each response with the spec's expected value, and help interpret the results.

**Prompt I gave it (copied exactly; the pasted terminal output is shortened with […]):**
> got this
> […]
> `[FAIL] rejoin from laptop-A: POST /v2/attempts/att_waatmb/rejoin @ 2027-01-20T04:51:03Z -> 200 {"attempt_id": "att_waatmb", "state": "ACTIVE", ..., "rejoin_count": 0, "rejoins_remaining": 3}`
> `! rejoin_count=0 expected 1`
> `! rejoins_remaining=3 expected 2`

The AI-written runner had flagged TC-13 as **FAIL**. Taken at face value, that looks like a bug: a successful rejoin from DISCONNECTED should add 1 to the count (2.5.3 b).

**The part of the AI's answer that matters (copied exactly):**
> **TC-13:** the network-down request was **connection-reset**, so the network never dropped. The GET at 04:51:01 still shows ACTIVE. The later rejoin from laptop-A was therefore a *resume* of an ACTIVE attempt, and the spec says a resume leaves rejoin_count at 0, which is what came back. Reporting this as a bug would be wrong.

**How I checked it:**
1. Log: in run R1, the `network-down` call at 04:50:05Z has status `-1` (`Connection reset by peer`), so no HTTP response came back. The GET at 04:51:01Z shows `"state": "ACTIVE"`. With the last heartbeat at 04:50:00Z, a network drop that took effect would have shown DISCONNECTED from 04:50:30Z.
2. Spec 2.5.3 b: a rejoin received while still ACTIVE is a resume, and "rejoin_count does not change". So count 0 is correct for what actually happened.
3. Sandbox: I reran TC-13 (R2) with the network drop delivered. GET at 04:51:01Z → DISCONNECTED, count 0. Laptop-B → 403 DEVICE_MISMATCH. Laptop-A → 200, **rejoin_count 1**, which is exactly as the spec requires.

**Decision:** I **rejected** the tool's FAIL verdict and **accepted** the explanation only after checking it against the log, the spec and a rerun. TC-13 is recorded as a Pass, not a bug. What I learned: an automated FAIL is only a claim to check. A transport failure in setup can make correct behaviour look like a defect.

---

## 11. Appendix: API requests and supporting evidence

- **Raw logs:** all requests were sent with my sandbox key on 19 Dec 2026 (runs R0–R3 above), so they appear in the sandbox's log for that key. I kept a local copy of every request and response (method, path, X-Sim-Time, headers, body, status, response; key and tokens redacted; transport retries noted per step), and can share it on request.
- **Request template** (shown for rejoin):
```
curl -X POST "$BASE/v2/attempts/$ATTEMPT_ID/rejoin" \
  -H "X-Candidate-Key: $VIGIL_KEY" -H "X-Sim-Time: 2027-01-20T05:05:30Z" \
  -H "Authorization: Bearer $SESSION_TOKEN" -H "X-Client-Version: 4.2.0" \
  -H "X-Device-Id: laptop-A" -H "Content-Type: application/json" \
  -d '{"rejoin_token":"'"$REJOIN_TOKEN"'","device":{"os":"windows","fingerprint":"a3f9c1e7"}}'
```
- **Execution notes:**
  - X-Sim-Time never moved backwards inside a scenario. Each scenario began with a reset.
  - Network drops were placed 5 s after a heartbeat so that `last_heartbeat_at` was unambiguous (it's reported in each network-down response).
  - Steps from R1 whose setup request got no HTTP response are excluded from the results above.
