"""Fetch every open issue of tangency-labs/solidcraft (not pull requests) into data/issues.json, oldest first.

usage: python tools/fetch.py            (needs the GitHub CLI, `gh`, signed in)

One GraphQL page of 100 issues per request. Only what the grid needs is kept: number, title, state, dates,
author, labels, assignees, comment count. No issue text is stored.
"""
import json, os, subprocess, sys, time

REPO = ("tangency-labs", "solidcraft")
ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
Q = """query($owner:String!,$name:String!,$after:String){ repository(owner:$owner,name:$name){
 issues(first:100,after:$after,states:OPEN,orderBy:{field:CREATED_AT,direction:ASC}){ totalCount pageInfo{hasNextPage endCursor}
  nodes{ number title state stateReason createdAt closedAt updatedAt author{login}
         labels(first:15){nodes{name}} assignees(first:3){nodes{login}} comments{totalCount} } } } }"""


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
    out, after = [], None
    while True:
        s = page(after)
        for i in s["nodes"]:
            out.append({
                "n": i["number"], "t": i["title"], "s": i["state"], "r": i["stateReason"],
                "c": i["createdAt"], "x": i["closedAt"], "u": i["updatedAt"],
                "a": (i["author"] or {}).get("login", "ghost"),
                "l": [l["name"] for l in i["labels"]["nodes"]],
                "as": [a["login"] for a in i["assignees"]["nodes"]],
                "k": i["comments"]["totalCount"],
            })
        print(len(out), "/", s["totalCount"], flush=True)
        if not s["pageInfo"]["hasNextPage"]:
            break
        after = s["pageInfo"]["endCursor"]
        time.sleep(0.4)
    out.sort(key=lambda i: i["n"])
    with open(os.path.join(ROOT, "data", "issues.json"), "w", encoding="utf-8") as f:
        json.dump({"repo": "/".join(REPO), "fetched": time.strftime("%Y-%m-%dT%H:%M:%SZ", time.gmtime()), "issues": out}, f, ensure_ascii=False)
    print("wrote", len(out))


if __name__ == "__main__":
    main()
