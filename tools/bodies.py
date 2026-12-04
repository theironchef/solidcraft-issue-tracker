"""Fetch the text of every open issue, and the pull requests GitHub says closed or would close it, into data/bodies.json.

usage: python tools/bodies.py            (needs the GitHub CLI, `gh`, signed in)

data/bodies.json is not committed (.gitignore): tools/features.py reads it and keeps only a few derived facts.
"""
import json, os, subprocess, sys, time

REPO = ("tangency-labs", "solidcraft")
ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
Q = """query($owner:String!,$name:String!,$after:String){ repository(owner:$owner,name:$name){
 issues(first:50,after:$after,states:OPEN,orderBy:{field:CREATED_AT,direction:ASC}){ totalCount pageInfo{hasNextPage endCursor}
  nodes{ number body closedByPullRequestsReferences(first:10,includeClosedPrs:true){nodes{number state mergedAt baseRefName repository{nameWithOwner}}} } } } }"""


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


AFTER = """query($owner:String!,$name:String!,$n:Int!){ repository(owner:$owner,name:$name){ issue(number:$n){
 timelineItems(itemTypes:[REOPENED_EVENT],last:1){nodes{... on ReopenedEvent{createdAt}}}
 comments(last:5){nodes{author{login} createdAt body}} } } }"""


def after_merge(number):
    """For an issue with a merged closing pull request: when it was last reopened, and its last comments."""
    args = ["gh", "api", "graphql", "-f", "query=" + AFTER, "-f", "owner=" + REPO[0], "-f", "name=" + REPO[1], "-F", "n=%s" % number]
    p = subprocess.run(args, capture_output=True, text=True, encoding="utf-8")
    i = json.loads(p.stdout)["data"]["repository"]["issue"]
    reopened = [e["createdAt"] for e in i["timelineItems"]["nodes"]]
    return (reopened[0] if reopened else None,
            [[(c["author"] or {}).get("login", "ghost"), c["createdAt"], c["body"][:600]] for c in i["comments"]["nodes"]])


def main():
    out, after = {}, None
    while True:
        s = page(after)
        for i in s["nodes"]:
            out[str(i["number"])] = {"body": i["body"] or "",
                                     "prs": [[p["number"], p["state"], p["mergedAt"], p["baseRefName"]]
                                             for p in i["closedByPullRequestsReferences"]["nodes"]
                                             if p["repository"]["nameWithOwner"] == "/".join(REPO)]}
        print(len(out), "/", s["totalCount"], flush=True)
        if not s["pageInfo"]["hasNextPage"]:
            break
        after = s["pageInfo"]["endCursor"]
        time.sleep(0.5)
    for n, b in out.items():
        if any(p[1] == "MERGED" for p in b["prs"]):
            b["reopened"], b["last_comments"] = after_merge(n)
            time.sleep(0.5)
    with open(os.path.join(ROOT, "data", "bodies.json"), "w", encoding="utf-8") as f:
        json.dump({"fetched": time.strftime("%Y-%m-%dT%H:%M:%SZ", time.gmtime()), "issues": out}, f, ensure_ascii=False)
    print("wrote", len(out))


if __name__ == "__main__":
    main()
