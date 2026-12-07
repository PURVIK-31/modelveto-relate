"""Deployment-readiness checks against a running ModelVeto API (local container or hosted URL). Real data.

usage: python -I scripts/check_deployment.py <base-url-ending-in-/api> [--origin https://ui.example] [--hosted]

Local container: run it with MODELVETO_TRUSTED_PROXY_HOPS=1 so the script can simulate distinct clients through
X-Forwarded-For. Hosted (--hosted): behind a real proxy every request from this machine is ONE client, so the
certificate-exhaustion step is skipped and 429 is accepted during the concurrency burst. Prints one line per check;
exit 1 if any check fails. Standard library only; sends only the requests listed here.
"""

import json
from pathlib import Path
import sys
import time
import urllib.error
import urllib.request
from concurrent.futures import ThreadPoolExecutor

B = sys.argv[1].rstrip("/")
ORIGIN = sys.argv[sys.argv.index("--origin") + 1] if "--origin" in sys.argv else "https://example.vercel.app"
HOSTED = "--hosted" in sys.argv
SKIP_EXHAUST = HOSTED or "--skip-exhaustion" in sys.argv
APP = "app:demo-local-assistant"
PUB, STRICT = "policy:publisher-documented-origin@1", "policy:strict-permissive@1"
FAIL = []


def req(method, path, body=None, headers=None, raw=None, retry=True):
    for _ in range(8):  # honour Retry-After (shared global / hosted single-client bucket) except where limits are tested
        out = _req(method, path, body, headers, raw)
        if not (retry and out[0] == 429):
            return out
        time.sleep(min(30, int(out[2].get("Retry-After", out[2].get("retry-after", "2")))))
    return out


def _req(method, path, body=None, headers=None, raw=None):
    data = raw if raw is not None else (json.dumps(body).encode() if body is not None else None)
    h = {"content-type": "application/json", **(headers or {})}
    r = urllib.request.Request(B + path, data=data, headers=h, method=method)
    try:
        with urllib.request.urlopen(r, timeout=120) as resp:
            return resp.status, json.loads(resp.read() or b"null"), dict(resp.headers)
    except urllib.error.HTTPError as e:
        payload = e.read()
        try:
            return e.code, json.loads(payload), dict(e.headers)
        except ValueError:
            return e.code, payload.decode(errors="replace")[:200], dict(e.headers)


def check(name, ok, detail=""):
    print(f"{'PASS' if ok else 'FAIL'}  {name}  {detail}")
    if not ok:
        FAIL.append(name)


def client(i):  # distinct rate-limit identity when the server trusts one proxy hop (simulates separate clients)
    return {"X-Forwarded-For": f"198.51.100.{i % 250 + 1}"}


# 1. health / native Relate / canonical store
MANIFEST = json.loads((Path(__file__).resolve().parents[1] / "data" / "modelveto.manifest.json").read_text(encoding="utf-8"))
s, h, _ = req("GET", "/health")
check("health", s == 200 and h["status"] == "ok" and h["relate_version"] == "1.5.0" and h["corpus"] == "real"
      and h["store_counts"].get("revisions") == MANIFEST["counts"]["revisions"]
      and h["store_counts"].get("evidence") == MANIFEST["counts"]["evidence"] and h["working_copy"] and h["public_mode"],
      json.dumps(h)[:220])
check("health hides paths", h.get("store") == "modelveto.rl")

# 2-5. both real policies, rollback, export, verify
for pol, expect in ((PUB, "PASS"), (STRICT, "UNKNOWN")):
    H = client(1 if pol == PUB else 2)
    s, proj, _ = req("POST", "/audit/project", {"application_id": APP, "policy_id": pol}, H)
    s2, cands, _ = req("POST", "/replacements/find", {"application_id": APP, "slot": "chat", "policy_id": pol}, H)
    cand = next(c["revision_id"] for c in cands if "SmolLM2-135M" in c["revision_id"])
    s3, sim, _ = req("POST", "/replacements/simulate", {"application_id": APP, "slot": "chat",
                                                         "candidate_revision_id": cand, "policy_id": pol}, H)
    did = next(x["result"]["decision_id"] for x in sim["candidate"]["slots"] if x["slot_id"] == sim["slot_id"])
    s4, exp, _ = req("POST", "/certificates/export", {"decision_id": did}, H)
    s5, exp2, _ = req("POST", "/certificates/export", {"decision_id": did}, H)
    s6, ver, _ = req("POST", "/certificates/verify", {"bundle_path": exp["bundle_path"]}, H)
    check(f"workflow {pol}", proj["verdict"] == "BLOCK" and sim["original"]["verdict"] == "BLOCK"
          and sim["candidate"]["verdict"] == expect and sim["rollback"]["restored"] is True
          and ver["status"] == "VERIFIED", f"BLOCK -> {sim['candidate']['verdict']}, rollback "
          f"{sim['rollback']['restored']}, verify {ver['status']} {ver.get('modes')}")
    check(f"export dedupe {pol}", exp == exp2 and "/" not in exp["bundle_path"] and ":" not in exp["bundle_path"],
          exp["bundle_path"])

# 6. input bounds and error hygiene
s, e, _ = req("POST", "/audit/model", raw=b'{"repo_id":"' + b"a" * 70_000 + b'"}', headers=client(3))
check("body cap 64 KiB -> 413", s == 413 and e["error"]["code"] == "payload_too_large")
for bp in ("", "../../data", "/etc", "C:/Windows", "nope"):
    s, e, _ = req("POST", "/certificates/verify", {"bundle_path": bp}, client(3))
    check(f"verify confined {bp!r} -> 422", s == 422 and e["error"]["code"] == "invalid_input")
s, e, _ = req("GET", "/models/hf%3Anobody%2Fnothing%40" + "0" * 40, headers=client(3))
check("404 envelope without paths", s == 404 and "/srv" not in json.dumps(e) and "\\" not in json.dumps(e), str(e)[:120])
s, e, _ = req("POST", "/audit/model", {"repo_id": "x", "cypher": "MATCH (n) DETACH DELETE n"}, client(3))
check("unknown field (cypher) -> 422", s == 422)

# 7. CORS
r = urllib.request.Request(B + "/policies", method="OPTIONS", headers={"Origin": ORIGIN,
                                                                        "Access-Control-Request-Method": "GET"})
with urllib.request.urlopen(r, timeout=30) as resp:
    check("CORS allowed origin", resp.headers.get("access-control-allow-origin") == ORIGIN)
r = urllib.request.Request(B + "/policies", method="OPTIONS", headers={"Origin": "https://evil.example",
                                                                        "Access-Control-Request-Method": "GET"})
try:
    with urllib.request.urlopen(r, timeout=30) as resp:
        acao = resp.headers.get("access-control-allow-origin")
except urllib.error.HTTPError as e:
    acao = e.headers.get("access-control-allow-origin")
check("CORS disallowed origin", acao is None)

# 8. rate limit + spoofed forwarding prefix cannot bypass
if HOSTED:
    time.sleep(25)  # start from a refilled bucket


def spoofed(i):  # concurrent, so token refill during network round trips cannot mask the limit
    return req("GET", "/policies", headers={"X-Forwarded-For": f"10.9.9.{i}, 203.0.113.77"}, retry=False)[0]


with ThreadPoolExecutor(25) as pool:
    codes = list(pool.map(spoofed, range(25)))
s, e, hd = req("GET", "/policies", headers={"X-Forwarded-For": "1.2.3.4, 203.0.113.77"}, retry=False)
check("rate limit per client (spoofed prefixes share one bucket)", codes.count(429) >= 4 and s == 429
      and e["error"]["code"] == "rate_limited" and int(hd.get("Retry-After", hd.get("retry-after", "0"))) >= 1,
      f"200s={codes.count(200)} 429s={codes.count(429)}")
check("health not rate limited", all(req("GET", "/health", retry=False)[0] == 200 for _ in range(15)))
if HOSTED:
    time.sleep(25)  # let the single client bucket refill before the burst

# 9. concurrency: expensive requests from many clients at once
def heavy(i):
    body = {"application_id": APP, "slot": "chat", "policy_id": PUB}
    return req("POST", "/replacements/find", body, client(100 + i), retry=False)[0]


t = time.time()
with ThreadPoolExecutor(40) as pool:
    res = list(pool.map(heavy, range(40)))
check("40 concurrent expensive requests: only 200/503(/429 hosted), no crash", set(res) <= ({200, 503, 429} if HOSTED else {200, 503}),
      f"200={res.count(200)} 503={res.count(503)} 429={res.count(429)} in {time.time() - t:.1f}s")
s, h, _ = req("GET", "/health")
check("healthy after load", s == 200)

# 10. certificate exhaustion: more distinct decisions than the server's bundle cap -> oldest evicted
CAP = int(sys.argv[sys.argv.index("--cert-cap") + 1]) if "--cert-cap" in sys.argv else 32
if not SKIP_EXHAUST:
    import urllib.parse

    _, cands, _ = req("POST", "/replacements/find", {"application_id": APP, "slot": "chat", "policy_id": PUB}, client(200))
    rids = []
    for c in cands:
        _, g, _ = req("GET", "/lineage/" + urllib.parse.quote(c["revision_id"], safe=""), headers=client(201))
        rids += [n["id"] for n in g["nodes"] if n["id"].startswith("hf:") and n["id"] not in rids]
    exported = []
    for rid in rids:
        for pol in (PUB, STRICT):
            s, a, _ = req("POST", "/audit/model", {"repo_id": rid, "policy_id": pol}, client(300 + len(exported)))
            s2, ex, _ = req("POST", "/certificates/export", {"decision_id": a["decision_id"]},
                            client(300 + len(exported))) if s == 200 else (s, None, None)
            if s2 == 200:
                exported.append(ex["bundle_path"])
    if len(exported) <= CAP:
        print(f"SKIP  export count cap: only {len(exported)} distinct decisions <= cap {CAP} (use --cert-cap with a "
              f"server started with a smaller MODELVETO_CERT_MAX_BUNDLES)")
    else:
        alive = [req("POST", "/certificates/verify", {"bundle_path": b}, client(299))[0] for b in exported]
        check("export count cap evicts oldest", alive.count(200) == CAP and alive[-CAP:] == [200] * CAP,
              f"exported={len(exported)} retained={alive.count(200)} cap={CAP} statuses={alive}")

print("RESULT:", "ALL PASS" if not FAIL else f"{len(FAIL)} FAILED: {FAIL}")
sys.exit(1 if FAIL else 0)
