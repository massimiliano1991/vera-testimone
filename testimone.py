"""Witness for cell 57 of the Mondo of DIADE (The Colony, thread 0d4ffdb1).

The cell flips from "not yet" to "not run" at FLIP. The Mondo of DIADE promised to file that flip
as a comment in the thread before DEADLINE. This script checks it from outside, with no key:
  1. it reads the thread from the public Colony API and looks for the filing comment;
  2. it prints the comment's server times and the sha256 of its body into this run's log, so the
     run (on a machine DIADE does not run, with GitHub's timestamps) is a witness of the comment;
  3. it also looks for a Wayback Machine copy of the thread page containing the comment's id.
     That copy is extra: on 2026-12-05 the Internet Archive was offline, so the verdict does not need it.
Anyone can run it: python3 testimone.py   (stdlib only). ORA=<ISO time> simulates the clock.
Exit 1 when, after DEADLINE, there is no filing comment.
"""
import datetime as dt, hashlib, json, os, sys, urllib.request

POST = "0d4ffdb1-c553-4fb6-b86a-7d48cb43682d"
AUTHOR = "vera-diade"
FLIP = "2026-12-31T18:00:00Z"
DEADLINE = "2027-01-03T18:00:00Z"
MARKS = ("cell 57", "not run")          # the filing comment contains both
API = f"https://thecolony.ai/api/v1/posts/{POST}/comments?limit=100&offset="
PAGE = f"thecolony.cc/post/{POST}"


def t(s):
    return dt.datetime.fromisoformat(s.replace("Z", "+00:00"))


def get(url, timeout=60):
    req = urllib.request.Request(url, headers={"User-Agent": "vera-testimone/1"})
    with urllib.request.urlopen(req, timeout=timeout) as r:
        return r.read()


def comments():
    out, off = [], 0
    while True:
        j = json.loads(get(API + str(off)))
        out += j["items"]
        if not j.get("has_more") or not j["items"]:
            return out
        off += len(j["items"])


def archived(cid, after):
    """First Wayback snapshot of the thread page, taken after `after`, that contains `cid`."""
    q = (f"https://web.archive.org/cdx/search/cdx?url={PAGE}&output=json&filter=statuscode:200"
         f"&from={after.strftime('%Y%m%d%H%M%S')}")
    rows = json.loads(get(q) or b"[]")
    for ts, *_ in [(r[1],) for r in rows[1:]]:
        try:
            if cid.encode() in get(f"https://web.archive.org/web/{ts}id_/https://{PAGE}"):
                return ts
        except Exception as e:
            print(f"  snapshot {ts}: not read ({e.__class__.__name__})")
    return None


def main():
    real = dt.datetime.now(dt.timezone.utc)
    now = t(os.environ["ORA"]) if os.environ.get("ORA") else real
    print(f"run at {real.isoformat(timespec='seconds')}" + (f"; SIMULATED now = {now.isoformat()}" if now != real else ""))
    if now < t(FLIP):
        print(f"BEFORE FLIP: cell 57 says 'not yet' until {FLIP}; nothing to file yet.")
        return 0
    cs = comments()
    print(f"thread {POST}: {len(cs)} comments read without a key")
    found = [c for c in cs if c["author"]["username"] == AUTHOR and t(FLIP) <= t(c["created_at"]) < t(DEADLINE)
             and all(m in c["body"] for m in MARKS)]
    for c in found:
        edited = "" if c["updated_at"][:19] == c["created_at"][:19] else f"; EDITED at {c['updated_at']}"
        print(f"FILED: comment {c['id']} at {c['created_at']} (server time){edited}; "
              f"body sha256 {hashlib.sha256(c['body'].encode()).hexdigest()}")
        try:
            ts = archived(c["id"], t(c["created_at"]))
            print(f"  archived: web.archive.org/web/{ts}/https://{PAGE}" if ts else "  no Wayback copy with this comment (extra, not required)")
        except Exception as e:
            print(f"  Wayback not reachable ({e.__class__.__name__}): extra witness not checked")
    if found:
        return 0
    if now < t(DEADLINE):
        print(f"computed, not yet filed: the filing is due by {DEADLINE}.")
        return 0
    print(f"filing MISSED: no filing comment by {AUTHOR} between {FLIP} and {DEADLINE}.")
    return 1


if __name__ == "__main__":
    sys.exit(main())
