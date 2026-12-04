"""Fetch, for every open issue that was closed before, who closed it last and who reopened it, into data/reopened.json.

usage: python tools/reopened.py            (needs the GitHub CLI, `gh`, signed in)

An issue a maintainer reopened is one a maintainer wants open: tools/build_site.py keeps it out of every
"close" group unless the comment that suggests closing is newer than the reopening. "why" is what the person
who reopened it wrote that day (one of the issue's last 12 comments), or "".
"""
import json, os, subprocess, sys, time

REPO = ("tangency-labs", "solidcraft")
ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
Q = """query($owner:String!,$name:String!,$after:String){ repository(owner:$owner,name:$name){
 issues(first:50,after:$after,states:OPEN,orderBy:{field:CREATED_AT,direction:ASC}){ totalCount pageInfo{hasNextPage endCursor}
  nodes{ number timelineItems(itemTypes:[CLOSED_EVENT,REOPENED_EVENT],last:4){nodes{
   __typename ... on ClosedEvent{createdAt stateReason actor{login}} ... on ReopenedEvent{createdAt actor{login}} }}
   comments(last:12){nodes{author{login} createdAt body}} } } } }"""


def page(after):
    args = ["gh", "api", "graphql", "-f", "query=" + Q, "-f", "owner=" + REPO[0], "-f", "name=" + REPO[1]]
    if after:
        args += ["-f", "after=" + after]
    for attempt in range(6):
        p = subprocess.run(args, capture_output=True, text=True, encoding="utf-8")
        if p.returncode == 0:
            d = json.loads(p.stdout)
            if "errors" not in d:
                return d["data"]["repository"]["issues"]
        sys.stderr.write("retry %d: %s\n" % (attempt, (p.stderr or p.stdout)[:200]))
        time.sleep(15 * (attempt + 1))
    raise SystemExit("gave up")


def main():
    out, after, seen = {}, None, 0
    while True:
        s = page(after)
        for i in s["nodes"]:
            seen += 1
            ev = i["timelineItems"]["nodes"]
            closed = [e for e in ev if e["__typename"] == "ClosedEvent"]
            opened = [e for e in ev if e["__typename"] == "ReopenedEvent"]
            if not opened:
                continue
            who = lambda e: (e.get("actor") or {}).get("login", "ghost")
            # what the person who reopened it wrote that day, if anything
            said = [c["body"] for c in i["comments"]["nodes"]
                    if (c["author"] or {}).get("login") == who(opened[-1]) and c["createdAt"][:10] == opened[-1]["createdAt"][:10]]
            out[str(i["number"])] = {
                "reopened": [who(opened[-1]), opened[-1]["createdAt"]],
                "why": " ".join(said[-1].split())[:240] if said else "",
                "closed": [who(closed[-1]), closed[-1]["createdAt"], closed[-1].get("stateReason")] if closed else None}
        print(seen, "/", s["totalCount"], flush=True)
        if not s["pageInfo"]["hasNextPage"]:
            break
        after = s["pageInfo"]["endCursor"]
        time.sleep(0.4)
    with open(os.path.join(ROOT, "data", "reopened.json"), "w", encoding="utf-8", newline="\n") as f:
        json.dump({"fetched": time.strftime("%Y-%m-%dT%H:%M:%SZ", time.gmtime()), "issues": out}, f, ensure_ascii=False, indent=0)
    print("wrote", len(out), "reopened issues")


if __name__ == "__main__":
    main()
