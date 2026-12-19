#!/usr/bin/env python3
"""
Vigil sandbox runner for the Aiseptor QA take-home.

Usage (key stays in your shell, never in files):
    export VIGIL_KEY='paste-your-key'
    python3 run_sandbox.py                 # all scenarios
    python3 run_sandbox.py TC-03 TC-21     # selected scenarios
    python3 run_sandbox.py --list

Writes results/run-<timestamp>.json and .md (plus results/latest.md).
The key and every session/rejoin token are replaced by <REDACTED:...> in output.
Auto-checks compare against spec v1.4 expectations; treat FAIL as "look at this",
not as a confirmed bug.
"""
import datetime as dt
import json
import os
import sys
import time
import urllib.error
import urllib.request
import uuid

BASE = "https://vigil-sandbox.vigil-qa-sandbox.workers.dev"
EXAM = "MOCK-101"
SPACING = 2.0  # resets seen at 1.1 s spacing
KEY = os.environ.get("VIGIL_KEY", "").strip()

SECRETS = {}  # secret value -> label
LOG = []      # list of scenario dicts
_last_call = [0.0]


# ---------- helpers ----------
def z(ist_hms):
    """'10:22:00' IST on 2027-01-20 -> '2027-01-20T04:52:00Z'."""
    parts = ist_hms.split(":")
    h, m = int(parts[0]), int(parts[1])
    s = parts[2] if len(parts) > 2 else "00"
    frac = ""
    if "." in s:
        s, frac = s.split(".")
        frac = "." + frac
    t = dt.datetime(2027, 1, 20, h, m, int(s)) - dt.timedelta(hours=5, minutes=30)
    return t.strftime("%Y-%m-%dT%H:%M:%S") + frac + "Z"


def remember(value, label):
    if isinstance(value, str) and value and value not in SECRETS:
        SECRETS[value] = f"<REDACTED:{label}{len(SECRETS)}>"


def redact(obj):
    if isinstance(obj, str):
        for secret, label in SECRETS.items():
            obj = obj.replace(secret, label)
        return obj
    if isinstance(obj, dict):
        return {k: redact(v) for k, v in obj.items()}
    if isinstance(obj, list):
        return [redact(v) for v in obj]
    return obj


def dig(body, path):
    cur = body
    for p in path.split("."):
        if not isinstance(cur, dict) or p not in cur:
            return "<missing>"
        cur = cur[p]
    return cur


class Scenario:
    def __init__(self, case, title):
        self.d = {"case": case, "title": title, "steps": [], "notes": []}
        LOG.append(self.d)
        self.token = None
        print(f"\n=== {case}: {title}")

    def note(self, text):
        self.d["notes"].append(text)
        print("  note:", text)

    def call(self, method, path, sim, label, body=None, auth=None, version="4.2.0",
             device=None, idem=None, expect=None):
        """expect: {'status': int, 'fields': {dotted.path: value}} ; value may be a callable."""
        wait = SPACING - (time.time() - _last_call[0])
        if wait > 0:
            time.sleep(wait)
        headers = {"X-Candidate-Key": KEY, "X-Sim-Time": sim,
                   "Content-Type": "application/json", "X-Client-Version": version,
                   "User-Agent": "curl/8.7.1", "Accept": "*/*"}  # Cloudflare blocks Python-urllib (error 1010)
        if auth:
            headers["Authorization"] = f"Bearer {auth}"
        if device:
            headers["X-Device-Id"] = device
        if idem:
            headers["Idempotency-Key"] = idem
        data = json.dumps(body).encode() if body is not None else None
        transport_failures = []
        for attempt in range(5):
            req = urllib.request.Request(BASE + path, data=data, method=method, headers=headers)
            try:
                with urllib.request.urlopen(req, timeout=30) as r:
                    status, raw = r.status, r.read().decode()
            except urllib.error.HTTPError as e:
                status, raw = e.code, e.read().decode()
            except Exception as e:  # connection reset etc. -> no HTTP response at all
                status, raw = -1, f"CLIENT ERROR: {e}"
            _last_call[0] = time.time()
            if status != -1:
                break
            transport_failures.append(raw)
            print(f"  (transport error, retrying same request, same X-Sim-Time: {raw})")
            time.sleep(3 * (attempt + 1))
        try:
            resp = json.loads(raw)
        except Exception:
            resp = raw
        if isinstance(resp, dict):
            for k in ("session_token", "rejoin_token"):
                remember(resp.get(k), k.split("_")[0])

        verdict, problems = "INFO", []
        if expect:
            if "status" in expect and status != expect["status"]:
                problems.append(f"status {status} != {expect['status']}")
            for path_, want in expect.get("fields", {}).items():
                got = dig(resp, path_) if isinstance(resp, dict) else "<non-json>"
                ok = want(got) if callable(want) else got == want
                if not ok:
                    problems.append(f"{path_}={got!r} expected {getattr(want, 'desc', want)!r}")
            verdict = "FAIL" if problems else "PASS"
        step = {
            "label": label, "method": method, "path": path, "x_sim_time": sim,
            "headers": {k: v for k, v in headers.items() if k not in ("X-Candidate-Key",)},
            "request_body": body, "status": status, "response": resp,
            "expected": {k: (v if k == "status" else {p: getattr(w, "desc", w) for p, w in v.items()})
                         for k, v in (expect or {}).items()},
            "check": verdict, "problems": problems,
            "transport_retries": transport_failures,
        }
        self.d["steps"].append(step)
        short = json.dumps(redact(resp))[:220]
        print(f"  [{verdict}] {label}: {method} {path} @ {sim} -> {status} {short}")
        for p in problems:
            print("        !", p)
        return status, resp

    # ---- API wrappers ----
    def reset(self, sim):
        st, r = self.call("POST", "/sandbox/reset", sim, "reset")
        if st != 200:
            self.note("BLOCKED: reset failed")
            raise Blocked()
        return st, r

    def session(self, sim, cand="C-1"):
        _, r = self.call("POST", "/sandbox/session", sim, f"session {cand}",
                         body={"candidate_id": cand})
        tok = r.get("session_token") if isinstance(r, dict) else None
        if not tok:
            self.note("BLOCKED: session login failed")
            raise Blocked()
        return tok

    def join(self, tok, sim, label="join", cand="C-1", device="laptop-A", version="4.2.0",
             idem=None, body=None, expect=None):
        body = body or {"candidate_id": cand,
                        "device": {"os": "windows", "fingerprint": "a3f9c1e7"},
                        "consent": {"recording": True}}
        return self.call("POST", f"/v2/exams/{EXAM}/attempts", sim, label, body=body, auth=tok,
                         version=version, device=device, idem=idem or str(uuid.uuid4()),
                         expect=expect)

    def down(self, att, sim):
        return self.call("POST", f"/sandbox/attempts/{att}/network-down", sim, "network-down")

    def get(self, att, sim, label="proctor view", expect=None):
        return self.call("GET", f"/sandbox/attempts/{att}", sim, label, expect=expect)

    def rejoin(self, tok, att, rjt, sim, label="rejoin", device="laptop-A", version="4.2.0",
               expect=None):
        body = {"rejoin_token": rjt, "device": {"os": "windows", "fingerprint": "a3f9c1e7"}}
        return self.call("POST", f"/v2/attempts/{att}/rejoin", sim, label, body=body, auth=tok,
                         version=version, device=device, expect=expect)

    def heartbeat(self, tok, att, seq, sim, label=None, version="4.2.0", expect=None):
        return self.call("POST", f"/v2/attempts/{att}/heartbeat", sim, label or f"heartbeat seq {seq}",
                         body={"seq": seq, "sent_at": sim}, auth=tok, version=version,
                         expect=expect)

    def proctor(self, action, att, sim, expect=None):
        return self.call("POST", f"/sandbox/proctor/attempts/{att}/{action}", sim,
                         f"proctor {action}", expect=expect)

    def setup(self, version="4.2.0", session_at="09:30:00", join_at="09:55:00"):
        self.reset(z(session_at))
        tok = self.session(z(session_at))
        st, r = self.join(tok, z(join_at), version=version, expect={"status": 201})
        if st != 201 or not isinstance(r, dict):
            self.note("BLOCKED: setup join failed")
            raise Blocked()
        return tok, r["attempt_id"], r["rejoin_token"]


class Blocked(Exception):
    pass


def ne(value):
    f = lambda got: got != value and got != "<missing>"
    f.desc = "a new value (different from previous)"
    return f


def present():
    f = lambda got: got not in ("<missing>", None, "")
    f.desc = "present"
    return f


ENDS = "2027-01-20T05:30:00Z"


def closed(state):
    return {"status": 409, "fields": {"error.code": "ATTEMPT_CLOSED", "error.details.state": state}}


def ok_rejoin(count, remaining, old_token=None):
    f = {"state": "ACTIVE", "rejoin_count": count, "rejoins_remaining": remaining, "ends_at": ENDS}
    if old_token:
        f["rejoin_token"] = ne(old_token)
    return {"status": 200, "fields": f}


def cycles(s, tok, att, rjt, n, starts=("10:00:05", "10:05:05", "10:10:05")):
    """n disconnect/rejoin cycles; rejoin 55 s after drop (always after the mark)."""
    for i in range(n):
        drop = starts[i]
        h, m, sec = map(int, drop.split(":"))
        rj = (dt.datetime(2000, 1, 1, h, m, sec) + dt.timedelta(seconds=55)).strftime("%H:%M:%S")
        s.down(att, z(drop))
        _, r = s.rejoin(tok, att, rjt, z(rj), label=f"rejoin #{i+1}",
                        expect=ok_rejoin(i + 1, 2 - i, rjt))
        if not isinstance(r, dict) or "rejoin_token" not in r:
            s.note(f"BLOCKED: cycle {i+1} rejoin failed")
            raise Blocked()
        rjt = r["rejoin_token"]
    return rjt


# ---------- scenarios ----------
def tc01():
    s = Scenario("TC-01", "Rejoin within the window")
    tok, att, rjt = s.setup()
    s.down(att, z("10:20:01"))
    s.rejoin(tok, att, rjt, z("10:22:00"), expect=ok_rejoin(1, 2, rjt))


def tc03():
    s = Scenario("TC-03", "Join window closing boundary (corrected)")
    s.reset(z("09:30:00")); tok = s.session(z("09:30:00"))
    s.join(tok, z("10:14:59"), label="join 10:14:59 IST (last valid second)",
           expect={"status": 201, "fields": {"state": "ACTIVE", "ends_at": ENDS,
                                             "clock_started_at": z("10:14:59")}})
    s.reset(z("09:30:00")); tok = s.session(z("09:30:00"))
    s.join(tok, z("10:15:00"), label="join 10:15:00 IST (first rejected)",
           expect={"status": 403, "fields": {"error.code": "JOIN_WINDOW_CLOSED"}})


def tc04():
    s = Scenario("TC-04", "Late join under FIXED_END (corrected)")
    s.reset(z("09:30:00")); tok = s.session(z("09:30:00"))
    s.join(tok, z("10:12:00"), expect={"status": 201, "fields": {
        "clock_started_at": "2027-01-20T04:42:00Z", "ends_at": ENDS}})


def tc05():
    s = Scenario("TC-05", "Idempotent join retry (corrected)")
    s.reset(z("09:30:00")); tok = s.session(z("09:30:00"))
    k1 = str(uuid.uuid4())
    st, r = s.join(tok, z("09:55:00"), label="join K1", idem=k1, expect={"status": 201})
    att = r.get("attempt_id") if isinstance(r, dict) else None
    s.join(tok, z("09:55:03"), label="identical retry K1", idem=k1,
           expect={"status": 200, "fields": {"attempt_id": att}})
    s.join(tok, z("09:55:06"), label="new key while ACTIVE",
           expect={"status": 409, "fields": {"error.code": "ATTEMPT_ALREADY_EXISTS",
                                             "error.details.attempt_id": att,
                                             "error.details.state": "ACTIVE"}})
    other = {"candidate_id": "C-1", "device": {"os": "windows", "fingerprint": "ffffffff"},
             "consent": {"recording": True}}
    s.join(tok, z("09:55:09"), label="K1 with different body", idem=k1, body=other,
           expect={"status": 422, "fields": {"error.code": "IDEMPOTENCY_MISMATCH"}})


def tc06_21():
    s = Scenario("TC-06/TC-21", "Window counted from DISCONNECTED mark + last second")
    for run, at, exp in (("A", "10:35:10", ok_rejoin(1, 2)),
                         ("B", "10:35:30", ok_rejoin(1, 2)),
                         ("C", "10:35:31", closed("AUTO_SUBMITTED"))):
        s.note(f"run {run}: rejoin at {at} IST")
        tok, att, rjt = s.setup()
        s.down(att, z("10:30:05"))
        if run == "B":
            s.get(att, z("10:30:29"), label="state just before mark", expect={"fields": {"state": "ACTIVE"}})
            s.get(att, z("10:30:30"), label="state at mark", expect={"fields": {"state": "DISCONNECTED"}})
        s.rejoin(tok, att, rjt, z(at), label=f"rejoin {at} IST", expect=exp)
        if run == "C":
            s.get(att, z("10:35:33"), expect={"fields": {"state": "AUTO_SUBMITTED"}})


def tc07():
    s = Scenario("TC-07", "Client 4.1.3: 45 s threshold / 120 s window (corrected)")
    for at, exp in (("10:42:45", {"status": 200, "fields": {"state": "ACTIVE", "rejoin_count": 1}}),
                    ("10:42:46", closed("AUTO_SUBMITTED")),
                    ("10:44:00", closed("AUTO_SUBMITTED"))):
        tok, att, rjt = s.setup(version="4.1.3")
        s.down(att, z("10:40:05"))
        s.rejoin(tok, att, rjt, z(at), label=f"rejoin {at} IST", version="4.1.3", expect=exp)


def tc09():
    s = Scenario("TC-09", "Original token after rotation (corrected)")
    tok, att, rjt0 = s.setup()
    s.down(att, z("10:20:05"))
    _, r = s.rejoin(tok, att, rjt0, z("10:22:00"), label="rejoin #1", expect=ok_rejoin(1, 2, rjt0))
    rjt1 = r.get("rejoin_token") if isinstance(r, dict) else None
    s.down(att, z("10:24:05"))
    s.rejoin(tok, att, rjt0, z("10:25:00"), label="rejoin with ORIGINAL token",
             expect={"status": 401, "fields": {"error.code": "REJOIN_TOKEN_INVALID"}})
    s.get(att, z("10:25:01"), expect={"fields": {"state": "DISCONNECTED", "rejoin_count": 1}})
    s.rejoin(tok, att, rjt1, z("10:25:03"), label="rejoin with rotated token", expect=ok_rejoin(2, 1, rjt1))


def tc10():
    s = Scenario("TC-10", "Replay-safe window (corrected)")
    tok, att, rjt = s.setup()
    s.down(att, z("10:20:05"))
    _, r1 = s.rejoin(tok, att, rjt, z("10:21:00"), label="rejoin", expect=ok_rejoin(1, 2, rjt))
    new = r1.get("rejoin_token") if isinstance(r1, dict) else None
    s.rejoin(tok, att, rjt, z("10:21:04"), label="same token +4 s same device",
             expect={"status": 200, "fields": {"rejoin_token": new, "rejoin_count": 1,
                                               "rejoins_remaining": 2}})
    s.get(att, z("10:21:05"), expect={"fields": {"rejoin_count": 1}})
    s.rejoin(tok, att, rjt, z("10:21:20"), label="same token +20 s (outside window)",
             expect={"status": 401, "fields": {"error.code": "REJOIN_TOKEN_INVALID"}})


def tc11():
    s = Scenario("TC-11", "Force reconnect after limit used up")
    tok, att, rjt = s.setup()
    rjt = cycles(s, tok, att, rjt, 3)
    s.proctor("force-reconnect", att, z("10:20:00"))
    s.rejoin(tok, att, rjt, z("10:20:05"), label="rejoin after force reconnect",
             expect={"status": 200, "fields": {"state": "ACTIVE", "rejoin_count": 3}})
    s.get(att, z("10:20:06"), expect={"fields": {"state": "ACTIVE", "rejoin_count": 3}})


def tc12():
    s = Scenario("TC-12", "Quick restart = resume")
    tok, att, rjt = s.setup()
    s.down(att, z("10:20:02"))
    s.rejoin(tok, att, rjt, z("10:20:12"), label="rejoin 12 s after heartbeat",
             expect={"status": 200, "fields": {"state": "ACTIVE", "rejoin_count": 0,
                                               "rejoin_token": ne(rjt)}})


def tc13():
    s = Scenario("TC-13", "Rejoin from another device (corrected)")
    tok, att, rjt = s.setup()
    s.down(att, z("10:20:05"))
    s.rejoin(tok, att, rjt, z("10:21:00"), label="rejoin from laptop-B", device="laptop-B",
             expect={"status": 403, "fields": {"error.code": "DEVICE_MISMATCH"}})
    s.get(att, z("10:21:01"), expect={"fields": {"state": "DISCONNECTED", "rejoin_count": 0,
                                                 "rejoins_remaining": 3}})
    s.rejoin(tok, att, rjt, z("10:21:03"), label="rejoin from laptop-A", expect=ok_rejoin(1, 2, rjt))


def tc14():
    s = Scenario("TC-14", "Heartbeat after 40 s drop (corrected)")
    tok, att, rjt = s.setup()
    s.down(att, z("10:20:05"))
    s.heartbeat(tok, att, 1, z("10:20:45"),
                expect={"status": 409, "fields": {"error.code": "RESUME_REQUIRED"}})
    s.get(att, z("10:20:46"), expect={"fields": {"state": "DISCONNECTED", "rejoin_count": 0}})
    s.rejoin(tok, att, rjt, z("10:21:00"), expect=ok_rejoin(1, 2, rjt))


def tc15():
    s = Scenario("TC-15", "Rejoin with expired session token")
    tok, att, rjt = s.setup(session_at="08:30:00")  # session expires 10:30:00 IST
    s.down(att, z("10:31:05"))
    _, r = s.rejoin(tok, att, rjt, z("10:32:00"), label="rejoin with expired session",
                    expect={"status": 200, "fields": {"state": "ACTIVE", "session_token": present()}})
    s.heartbeat(tok, att, 1, z("10:32:05"), label="heartbeat with OLD session token",
                expect={"status": 401, "fields": {"error.code": "UNAUTHENTICATED"}})
    if isinstance(r, dict) and r.get("session_token"):
        s.heartbeat(r["session_token"], att, 2, z("10:32:08"), label="heartbeat with NEW session token",
                    expect={"status": 200, "fields": {"accepted": True}})


def tc16():
    s = Scenario("TC-16", "ends_at beats the rejoin window (corrected)")
    for at, exp in (("11:00:20", closed("AUTO_SUBMITTED")),
                    ("11:00:00", closed("AUTO_SUBMITTED")),
                    ("10:59:59", {"status": 200, "fields": {"state": "ACTIVE", "ends_at": ENDS}})):
        tok, att, rjt = s.setup()
        s.down(att, z("10:58:05"))
        s.rejoin(tok, att, rjt, z(at), label=f"rejoin {at} IST", expect=exp)


def lock_attempt(s):
    tok, att, rjt = s.setup()
    rjt = cycles(s, tok, att, rjt, 3)
    s.down(att, z("10:39:05"))
    s.rejoin(tok, att, rjt, z("10:40:00"), label="4th rejoin (limit used)",
             expect={"status": 423, "fields": {"error.code": "ATTEMPT_LOCKED"}})
    return tok, att, rjt


def tc22():
    s = Scenario("TC-22", "4th rejoin locks the attempt (new)")
    tok, att, rjt = lock_attempt(s)
    s.get(att, z("10:40:01"), expect={"fields": {"state": "LOCKED", "rejoin_count": 3}})
    s.heartbeat(tok, att, 1, z("10:40:05"),
                expect={"status": 423, "fields": {"error.code": "ATTEMPT_LOCKED"}})
    s.rejoin(tok, att, rjt, z("10:40:10"), label="rejoin while LOCKED",
             expect={"status": 423, "fields": {"error.code": "ATTEMPT_LOCKED"}})


def tc18():
    s = Scenario("TC-18", "Proctor unlock grants one rejoin, window restarts")
    for at, exp in (("10:46:30", {"status": 200, "fields": {"state": "ACTIVE", "rejoin_count": 4,
                                                            "rejoins_remaining": 0}}),
                    ("10:47:01", closed("AUTO_SUBMITTED"))):
        tok, att, rjt = lock_attempt(s)
        s.proctor("unlock", att, z("10:42:00"))
        s.get(att, z("10:42:01"), expect={"fields": {"state": "DISCONNECTED"}})
        s.rejoin(tok, att, rjt, z(at), label=f"rejoin {at} IST after unlock", expect=exp)


def tc23():
    s = Scenario("TC-23", "Other candidate's attempt -> 404 (new)")
    s.reset(z("09:30:00"))
    t1 = s.session(z("09:30:00"), "C-1")
    t2 = s.session(z("09:30:01"), "C-2")
    _, r = s.join(t1, z("09:55:00"), expect={"status": 201})
    if not isinstance(r, dict) or "attempt_id" not in r:
        s.note("BLOCKED: setup join failed")
        raise Blocked()
    att, rjt = r["attempt_id"], r["rejoin_token"]
    nf = {"status": 404, "fields": {"error.code": "ATTEMPT_NOT_FOUND"}}
    s.heartbeat(t2, att, 1, z("09:56:00"), label="C-2 heartbeat on C-1 attempt", expect=nf)
    s.down(att, z("10:00:05"))
    s.rejoin(t2, att, rjt, z("10:01:00"), label="C-2 rejoin on C-1 attempt (valid token)", expect=nf)
    s.rejoin(t2, "att_doesnotexist", rjt, z("10:01:02"), label="C-2 rejoin on non-existent id", expect=nf)
    s.get(att, z("10:01:03"), expect={"fields": {"state": "DISCONNECTED", "rejoin_count": 0}})
    s.rejoin(t1, att, rjt, z("10:01:05"), label="C-1 rejoin, same token", expect=ok_rejoin(1, 2, rjt))


def tc19():
    s = Scenario("TC-19", "Heartbeat at exactly threshold (UNCLEAR, observe only)")
    tok, att, rjt = s.setup()
    s.down(att, z("10:30:05"))
    s.heartbeat(tok, att, 1, z("10:30:30"), label="heartbeat at last+30.000 s")
    s.get(att, z("10:30:31"))


def tc20():
    s = Scenario("TC-20", "Approved device change used later (UNCLEAR, observe only)")
    tok, att, rjt = s.setup()
    s.proctor("approve-device", att, z("10:10:00"))
    s.down(att, z("10:15:05"))
    _, r = s.rejoin(tok, att, rjt, z("10:16:00"), label="rejoin from laptop-A", expect=ok_rejoin(1, 2, rjt))
    rjt = r.get("rejoin_token", rjt) if isinstance(r, dict) else rjt
    s.down(att, z("10:20:05"))
    s.rejoin(tok, att, rjt, z("10:21:00"), label="rejoin from laptop-B", device="laptop-B")
    s.get(att, z("10:21:01"))


def x_extra():
    s = Scenario("EXTRA", "Spec rules outside the 20 cases (risk matrix)")
    # lobby opening boundary
    s.reset(z("09:30:00")); tok = s.session(z("09:30:00"))
    s.join(tok, z("09:49:59"), label="join 09:49:59 IST (before lobby)",
           expect={"status": 425, "fields": {"error.code": "JOIN_TOO_EARLY",
                                             "error.details.opens_at": "2027-01-20T04:20:00Z"}})
    s.join(tok, z("09:50:00"), label="join 09:50:00 IST (lobby opens)",
           expect={"status": 201, "fields": {"clock_started_at": "2027-01-20T04:30:00Z", "ends_at": ENDS}})
    # consent / version
    s.reset(z("09:30:00")); tok = s.session(z("09:30:00"))
    s.join(tok, z("09:55:00"), label="join without consent",
           body={"candidate_id": "C-1", "device": {"os": "windows", "fingerprint": "a3f9c1e7"},
                 "consent": {"recording": False}},
           expect={"status": 400, "fields": {"error.code": "CONSENT_REQUIRED"}})
    s.join(tok, z("09:55:02"), label="join with client 3.9.9", version="3.9.9",
           expect={"status": 426, "fields": {"error.code": "CLIENT_UPGRADE_REQUIRED"}})
    # heartbeat seq rules
    tok, att, rjt = s.setup()
    s.down(att, z("10:20:05"))
    s.heartbeat(tok, att, 5, z("10:20:15"), expect={"status": 200, "fields": {"accepted": True}})
    s.heartbeat(tok, att, 5, z("10:20:25"), label="duplicate seq 5",
                expect={"status": 200, "fields": {"accepted": False}})
    s.heartbeat(tok, att, 3, z("10:20:35"), label="lower seq 3",
                expect={"status": 200, "fields": {"accepted": False}})
    s.get(att, z("10:20:44"), label="before mark (last accepted 10:20:15)",
          expect={"fields": {"state": "ACTIVE"}})
    s.get(att, z("10:20:46"), label="after mark (non-accepted beats must not count)",
          expect={"fields": {"state": "DISCONNECTED"}})
    # terminal state
    tok, att, rjt = s.setup()
    s.proctor("terminate", att, z("10:10:00"))
    s.heartbeat(tok, att, 1, z("10:10:05"), expect={"status": 409, "fields": {"error.code": "ATTEMPT_CLOSED"}})
    s.rejoin(tok, att, rjt, z("10:10:10"), label="rejoin after TERMINATED", expect=closed("TERMINATED"))
    s.join(tok, z("10:10:15"), label="join new key after TERMINATED",
           expect={"status": 409, "fields": {"error.code": "ATTEMPT_CLOSED"}})


def pin():
    s = Scenario("PIN", "Pinpoint the observed deviations (bug boundaries)")
    # Bug: join window close. Is 10:15:01 IST rejected?
    s.reset(z("09:30:00")); tok = s.session(z("09:30:00"))
    s.join(tok, z("10:15:01"), label="join 10:15:01 IST",
           expect={"status": 403, "fields": {"error.code": "JOIN_WINDOW_CLOSED"}})
    # Bug: rejoin window (4.2.0). Spec: mark 05:00:30Z, accepted through 05:05:30Z.
    for at in ("10:35:00", "10:35:01"):
        tok, att, rjt = s.setup()
        s.down(att, z("10:30:05"))
        s.rejoin(tok, att, rjt, z(at), label=f"4.2.0 rejoin {at} IST", expect=ok_rejoin(1, 2))
    # Same bug (4.1.3). Spec: mark 05:10:45Z, accepted through 05:12:45Z.
    for at in ("10:42:00", "10:42:01"):
        tok, att, rjt = s.setup(version="4.1.3")
        s.down(att, z("10:40:05"))
        s.rejoin(tok, att, rjt, z(at), label=f"4.1.3 rejoin {at} IST", version="4.1.3",
                 expect={"status": 200, "fields": {"state": "ACTIVE", "rejoin_count": 1}})
    # Bug: rejoin limit. State after the early lock, then proctor unlock.
    tok, att, rjt = s.setup()
    rjt = cycles(s, tok, att, rjt, 2)
    s.down(att, z("10:10:05"))
    s.rejoin(tok, att, rjt, z("10:11:00"), label="rejoin #3 (count was 2)", expect=ok_rejoin(3, 0, rjt))
    s.get(att, z("10:11:01"), label="proctor view after rejoin #3")
    s.heartbeat(tok, att, 1, z("10:11:05"), label="heartbeat after rejoin #3")
    s.proctor("unlock", att, z("10:12:00"))
    s.get(att, z("10:12:01"), label="proctor view after unlock")
    s.rejoin(tok, att, rjt, z("10:12:30"), label="rejoin after unlock (spec: limit 3+1=4, count 2)",
             expect={"status": 200, "fields": {"state": "ACTIVE", "rejoin_count": 3, "rejoins_remaining": 1}})


SCENARIOS = {"TC-01": tc01, "TC-03": tc03, "TC-04": tc04, "TC-05": tc05, "TC-06": tc06_21,
             "TC-07": tc07, "TC-09": tc09, "TC-10": tc10, "TC-11": tc11, "TC-12": tc12,
             "TC-13": tc13, "TC-14": tc14, "TC-15": tc15, "TC-16": tc16, "TC-18": tc18,
             "TC-19": tc19, "TC-20": tc20, "TC-22": tc22, "TC-23": tc23, "EXTRA": x_extra,
             "PIN": pin}
ALIASES = {"TC-21": "TC-06"}


def write_reports():
    os.makedirs("results", exist_ok=True)
    stamp = dt.datetime.now().strftime("%Y%m%d-%H%M%S")
    data = redact(LOG)
    with open(f"results/run-{stamp}.json", "w") as f:
        json.dump(data, f, indent=2)
    lines = [f"# Sandbox run {stamp}", "", "Key and tokens redacted. Auto-check = comparison with spec v1.4 expectation.", ""]
    for sc in data:
        lines += [f"## {sc['case']} — {sc['title']}", ""]
        for n in sc["notes"]:
            lines.append(f"- _{n}_")
        lines += ["", "| # | Step | Request (X-Sim-Time) | Expected | Actual | Auto-check |", "|---|---|---|---|---|---|"]
        for i, st in enumerate(sc["steps"], 1):
            exp = json.dumps(st["expected"]) if st["expected"] else ""
            act = json.dumps(st["response"])[:400] if not isinstance(st["response"], str) else st["response"][:400]
            prob = ("; ".join(st["problems"])) if st["problems"] else ""
            lines.append(f"| {i} | {st['label']} | `{st['method']} {st['path']}` @ {st['x_sim_time']} | "
                         f"{exp.replace('|', '/')} | {st['status']} {act.replace('|', '/')} | {st['check']} {prob} |")
        lines.append("")
    md = "\n".join(lines)
    for name in (f"results/run-{stamp}.md", "results/latest.md"):
        with open(name, "w") as f:
            f.write(md)
    print(f"\nWrote results/run-{stamp}.json and results/run-{stamp}.md (also results/latest.md)")


def main():
    args = sys.argv[1:]
    if "--list" in args:
        print("\n".join(SCENARIOS)); return
    if not KEY:
        sys.exit("Set VIGIL_KEY in your environment first (export VIGIL_KEY='...').")
    remember(KEY, "key")
    chosen = [ALIASES.get(a, a) for a in args] or list(SCENARIOS)
    for name in chosen:
        if name not in SCENARIOS:
            print("unknown scenario", name); continue
        try:
            SCENARIOS[name]()
        except Blocked:
            pass
        except Exception as e:
            LOG[-1]["notes"].append(f"script error: {e!r}") if LOG else None
            print("  script error:", repr(e))
    write_reports()


if __name__ == "__main__":
    main()
