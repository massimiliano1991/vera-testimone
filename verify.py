"""Check the witness without trusting this repo: every line the witness can sign is known in advance.

For each hour from the flip to a week after the deadline and each state, it hashes the line
    vera-testimone cell57 <YYYY-MM-DDTHH>Z <STATE>\\n
and asks Rekor (rekor.sigstore.dev, Sigstore's public append-only log) whether an entry with that
digest exists. It prints the hours that have one, with Rekor's own time and the signer named in the
certificate (it must be this repo's workflow). Deleting runs or this repo does not remove them.
Last line: the longest stretch between the flip and the deadline with no signed run in it, measured on
Rekor's times. That is the witness's real interval: a filing made and deleted inside it is never seen.
python3 verify.py   (stdlib only; ~600 requests, a few minutes)
"""
import base64, datetime as dt, hashlib, json, re, urllib.request

STATES = ("BEFORE_FLIP", "NOT_YET_FILED", "FILED", "FILED_THEN_DELETED", "MISSED")
START, END = dt.datetime(2026, 12, 31, 18), dt.datetime(2027, 1, 10, 23)
DEADLINE = dt.datetime(2027, 1, 3, 18)
REPO = b"https://github.com/massimiliano1991/vera-testimone/"
REKOR = "https://rekor.sigstore.dev/api/v1"


def post(url, body):
    req = urllib.request.Request(url, json.dumps(body).encode(), {"Content-Type": "application/json"})
    with urllib.request.urlopen(req, timeout=60) as r:
        return json.loads(r.read())


def widest_gap(times, start, end):
    """The longest stretch of [start, end] with no signed run in it: (length, from, to)."""
    edges = [start] + sorted(t for t in times if start < t < end) + [end]
    return max((b - a, a, b) for a, b in zip(edges, edges[1:]))


def main():
    h, seen = START, []
    while h <= END:
        for s in STATES:
            line = f"vera-testimone cell57 {h.strftime('%Y-%m-%dT%H')}Z {s}\n"
            d = hashlib.sha256(line.encode()).hexdigest()
            uuids = post(f"{REKOR}/index/retrieve", {"hash": "sha256:" + d})
            if uuids:
                ents = post(f"{REKOR}/log/entries/retrieve", {"entryUUIDs": uuids})
                for e in ents:
                    for v in e.values():
                        body = json.loads(base64.b64decode(v["body"]))
                        cert = base64.b64decode(body["spec"]["signature"]["publicKey"]["content"])
                        if cert.startswith(b"-----BEGIN"):   # PEM: the DER is base64 inside it
                            cert = base64.b64decode(b"".join(l for l in cert.splitlines() if not l.startswith(b"-----")))
                        # the certificate's SAN URI (DER tag 0x86, one length byte): the workflow that signed
                        who = [cert[m.start() + 2:m.start() + 2 + cert[m.start() + 1]]
                               for m in re.finditer(rb"\x86.https://github\.com/", cert, re.S)]
                        t = dt.datetime.fromtimestamp(v["integratedTime"], dt.timezone.utc)
                        print(line.strip(), "| Rekor", v["logIndex"], t.isoformat(), "|", b" ".join(who).decode())
                        if any(w.startswith(REPO) for w in who):
                            seen.append(t.replace(tzinfo=None))
        h += dt.timedelta(hours=1)
    now = dt.datetime.now(dt.timezone.utc).replace(tzinfo=None)
    if now <= START:
        print("widest gap: the window has not opened yet")
    else:
        g, a, b = widest_gap(seen, START, min(now, DEADLINE))
        print(f"widest gap: {g} (from {a}Z to {b}Z), {len(seen)} signed runs")


if __name__ == "__main__":
    main()
