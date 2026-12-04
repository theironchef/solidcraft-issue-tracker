"""Fetch every open pull request of tangency-labs/solidcraft and the issues each one names, into data/prs.json.

usage: python tools/prs.py            (needs the GitHub CLI, `gh`, signed in)

A pull request is tied to an issue in one of two ways:
  closes  - GitHub's own closing reference (Fixes / Closes / Resolves #N): merging the pull request closes the issue.
  refers  - the description says Refs / Part of / Towards / Related to / Addresses #N: merging leaves the issue open.
The description is read for those words only; it is not stored.

State of a pull request:
  ready   - carries the `ready to merge` label (the maintainers' signal; the repository's bot then merges it)
  review  - not a draft, not yet labelled
  draft   - still a draft
"""
import json, os, re, subprocess, sys, time

REPO = ("tangency-labs", "solidcraft")
ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
READY_LABEL = "ready to merge"
REFERS = re.compile(r"\b(?:refs?|part of|towards|related to|addresses)[:\s]+((?:#\d+(?:\s*(?:,|and)\s*)?)+)", re.I)
Q = """query($owner:String!,$name:String!,$after:String){ repository(owner:$owner,name:$name){
 pullRequests(first:40,after:$after,states:OPEN,orderBy:{field:CREATED_AT,direction:ASC}){ totalCount pageInfo{hasNextPage endCursor}
  nodes{ number title isDraft createdAt updatedAt body reviewDecision author{login}
         labels(first:15){nodes{name}}
         closingIssuesReferences(first:20){nodes{number repository{nameWithOwner}}}
         commits(last:1){nodes{commit{statusCheckRollup{state}}}} } } } }"""


def page(after):
    args = ["gh", "api", "graphql", "-f", "query=" + Q, "-f", "owner=" + REPO[0], "-f", "name=" + REPO[1]]
    if after:
        args += ["-f", "after=" + after]
    for attempt in range(6):
        p = subprocess.run(args, capture_output=True, text=True, encoding="utf-8")
        if p.returncode == 0:
            d = json.loads(p.stdout)
            if "errors" not in d:
                return d["data"]["repository"]["pullRequests"]
        sys.stderr.write("retry %d: %s\n" % (attempt, (p.stderr or p.stdout)[:200]))
        time.sleep(15 * (attempt + 1))
    raise SystemExit("gave up")


def main():
    full, out, after = "/".join(REPO), [], None
    while True:
        s = page(after)
        for p in s["nodes"]:
            labels = [l["name"] for l in p["labels"]["nodes"]]
            closes = sorted({r["number"] for r in p["closingIssuesReferences"]["nodes"] if r["repository"]["nameWithOwner"] == full})
            refers = set()
            for m in REFERS.finditer(p["body"] or ""):
                refers.update(int(x) for x in re.findall(r"#(\d+)", m.group(1)))
            commit = (p["commits"]["nodes"] or [{}])[0].get("commit") or {}
            out.append({
                "n": p["number"], "t": p["title"], "a": (p["author"] or {}).get("login", "ghost"),
                "c": p["createdAt"], "u": p["updatedAt"], "l": labels,
                "state": "ready" if READY_LABEL in labels else "draft" if p["isDraft"] else "review",
                "checks": ((commit.get("statusCheckRollup") or {}).get("state") or "").lower(),
                "review": (p["reviewDecision"] or "").lower(),
                "closes": closes, "refers": sorted(refers - set(closes) - {p["number"]}),
            })
        print(len(out), "/", s["totalCount"], flush=True)
        if not s["pageInfo"]["hasNextPage"]:
            break
        after = s["pageInfo"]["endCursor"]
        time.sleep(0.6)
    out.sort(key=lambda p: p["n"])
    with open(os.path.join(ROOT, "data", "prs.json"), "w", encoding="utf-8") as f:
        json.dump({"repo": full, "fetched": time.strftime("%Y-%m-%dT%H:%M:%SZ", time.gmtime()), "prs": out}, f, ensure_ascii=False)
    print("wrote", len(out))


if __name__ == "__main__":
    main()
