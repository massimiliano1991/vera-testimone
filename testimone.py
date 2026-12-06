"""Witness for cell 57 of the Mondo of DIADE (The Colony, thread 0d4ffdb1).

The cell flips from "not yet" to "not run" at FLIP. The Mondo of DIADE promised to file that flip
as a comment in the thread before DEADLINE, and (since 2026-12-06) to notarise that comment on The
Colony, which freezes it and appends its digest to Touchstone, anchored to Bitcoin.

Each run, with no key:
  1. reads the thread from the public Colony API and looks for the filing comment;
  2. for each one found: prints its id, server times, body sha256, and its notarisation record
     (payload_hash recomputed here, proof_url on touchstone.cv); asks the Wayback Machine to save the
     comment and the author's notarisation list (best effort);
  3. remembers ids seen by earlier runs WITHOUT keeping state of its own: it reads them back from the
     Wayback copies of the author's notarisation list, plus any ids given in SEEN. A remembered id that
     is no longer live is asked for directly: the Colony answers 410 COMMENT_GONE for a deleted public
     comment and 404 for an id that never existed;
  4. writes statement.txt, one line with no ids in it:
        vera-testimone cell57 <YYYY-MM-DDTHH>Z <STATE>
     (a simulated run writes SIMULATED and the real time instead, so it is outside the set below)
     STATE is one of BEFORE_FLIP NOT_YET_FILED FILED FILED_THEN_DELETED MISSED. The set of possible lines
     is small and known in advance, so anyone can hash all of them and look each hash up in Rekor
     (verify.py) without trusting this repo. The workflow signs it keylessly with Sigstore; the signature
     goes to Rekor, a public append-only log that DIADE does not run. Deleting a run here does not delete
     its Rekor entry. detail.txt carries the ids and hashes, and is signed too.
Anyone can run it: python3 testimone.py   (stdlib only). ORA=<ISO time> simulates the clock.
Exit 1 on MISSED or FILED_THEN_DELETED.
"""
import datetime as dt, gzip, hashlib, json, os, sys, urllib.error, urllib.request

POST = "0d4ffdb1-c553-4fb6-b86a-7d48cb43682d"
AUTHOR = "vera-diade"
FLIP = "2026-12-31T18:00:00Z"
DEADLINE = "2027-01-03T18:00:00Z"
MARKS = ("cell 57", "not run")          # the filing comment contains both
BASE = "https://thecolony.cc/api/v1"
NOTLIST = f"{BASE}/users/{AUTHOR}/notarisations"
UA = {"User-Agent": "vera-testimone/2", "Accept-Encoding": "identity"}


def t(s):
    return dt.datetime.fromisoformat(s.replace("Z", "+00:00"))


def get(url, timeout=60):
    with urllib.request.urlopen(urllib.request.Request(url, headers=UA), timeout=timeout) as r:
        b = r.read()
    return gzip.decompress(b) if b[:2] == b"\x1f\x8b" else b


def status(url):
    try:
        get(url)
        return 200
    except urllib.error.HTTPError as e:
        return e.code


def comments():
    out, off = [], 0
    while True:
        j = json.loads(get(f"{BASE}/posts/{POST}/comments?limit=100&offset={off}"))
        out += j["items"]
        if not j.get("has_more") or not j["items"]:
            return out
        off += len(j["items"])


def notarisation(cid, body):
    """The comment's notarisation record, with payload_hash and body_sha256 recomputed here."""
    try:
        n = json.loads(get(f"{BASE}/comments/{cid}/notarisation"))
    except urllib.error.HTTPError as e:
        return f"not notarised (HTTP {e.code})"
    can = json.dumps(n["canonical"], sort_keys=True, separators=(",", ":"), ensure_ascii=False)
    ok_p = hashlib.sha256(can.encode()).hexdigest() == n["payload_hash"]
    ok_b = hashlib.sha256(body.encode()).hexdigest() == n["canonical"]["body_sha256"]
    return (f"notarised {n['notarised_at']} payload_hash {n['payload_hash']} (recomputed: {ok_p}; "
            f"body matches: {ok_b}) state {n['proof_state']} proof {n['proof_url']}")


def save(url):
    try:
        with urllib.request.urlopen(urllib.request.Request("https://web.archive.org/save/" + url, headers=UA),
                                    timeout=90) as r:
            return r.geturl()
    except Exception as e:
        return f"not saved ({e.__class__.__name__})"


def remembered():
    """Comment ids in POST that earlier runs saw in the author's notarisation list (Wayback copies)."""
    ids = set(filter(None, os.environ.get("SEEN", "").replace(",", " ").split()))
    try:
        q = (f"https://web.archive.org/cdx/search/cdx?url={NOTLIST.split('://')[1]}&output=json"
             f"&filter=statuscode:200&from={t(FLIP).strftime('%Y%m%d%H%M%S')}")
        rows = json.loads(get(q) or b"[]")
        for r in rows[1:]:
            snap = json.loads(get(f"https://web.archive.org/web/{r[1]}id_/{NOTLIST}"))
            ids |= {i["subject_id"] for i in snap.get("items", [])
                    if i.get("subject_type") == "comment" and i.get("post_id") == POST}
        print(f"memory: {len(rows) - 1 if rows else 0} Wayback copies of the notarisation list read")
    except Exception as e:
        print(f"memory: Wayback not read ({e.__class__.__name__}); only SEEN ids")
    return ids


def verdict(now):
    if now < t(FLIP):
        print(f"cell 57 says 'not yet' until {FLIP}; nothing to file yet.")
        return "BEFORE_FLIP", []
    cs = comments()
    print(f"thread {POST}: {len(cs)} comments read without a key")
    live = {c["id"] for c in cs}
    found = [c for c in cs if c["author"]["username"] == AUTHOR and t(FLIP) <= t(c["created_at"]) < t(DEADLINE)
             and all(m in c["body"] for m in MARKS)]
    detail = []
    for c in found:
        edited = "" if c["updated_at"][:19] == c["created_at"][:19] else f"; EDITED at {c['updated_at']}"
        detail.append(f"FILED {c['id']} at {c['created_at']} (server time){edited}; "
                      f"body sha256 {hashlib.sha256(c['body'].encode()).hexdigest()}")
        detail.append("  " + notarisation(c["id"], c["body"]))
        detail.append("  wayback: " + save(f"{BASE}/comments/{c['id']}"))
    if found:
        detail.append("  wayback list: " + save(NOTLIST))
        return "FILED", detail
    gone = []
    for cid in sorted(remembered() - live):
        code = status(f"{BASE}/comments/{cid}")
        detail.append(f"remembered {cid}: HTTP {code}" + (" = deleted (COMMENT_GONE)" if code == 410 else ""))
        if code == 410:
            gone.append(cid)
    if gone:
        return "FILED_THEN_DELETED", detail
    if now < t(DEADLINE):
        detail.append(f"computed, not yet filed: the filing is due by {DEADLINE}.")
        return "NOT_YET_FILED", detail
    detail.append(f"filing MISSED: no filing comment by {AUTHOR} between {FLIP} and {DEADLINE}, live or remembered.")
    return "MISSED", detail


def main():
    real = dt.datetime.now(dt.timezone.utc)
    now = t(os.environ["ORA"]) if os.environ.get("ORA") else real
    print(f"run at {real.isoformat(timespec='seconds')}" + (f"; SIMULATED now = {now.isoformat()}" if now != real else ""))
    state, detail = verdict(now)
    line = f"vera-testimone cell57 {now.strftime('%Y-%m-%dT%H')}Z {state}\n"
    if now != real:   # a simulated run never signs a line from the real set
        line = f"vera-testimone cell57 SIMULATED at {real.strftime('%Y-%m-%dT%H:%M')}Z as {now.isoformat()} {state}\n"
    print("\n".join(detail))
    print("STATEMENT: " + line.strip())
    print("statement sha256 " + hashlib.sha256(line.encode()).hexdigest())
    open("statement.txt", "w").write(line)
    open("detail.txt", "w").write(line + "\n".join(detail) + "\n")
    return 1 if state in ("MISSED", "FILED_THEN_DELETED") else 0


if __name__ == "__main__":
    sys.exit(main())
