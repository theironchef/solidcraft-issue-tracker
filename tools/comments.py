"""Fetch the comments of open bug reports that someone other than the reporter has rechecked or triaged.

usage: python tools/comments.py         (needs the GitHub CLI, `gh`, signed in)

Writes data/comments.json (gitignored: it holds other people's comment text, cut to 3000 characters each, and
is only the input of tools/classify.py). The issues are found by search: comments by the people who recheck
and triage, and phrases such as "no longer reproduces" and "retested".
"""
import json, os, subprocess, sys, time
R = "tangency-labs/solidcraft"
OUT = os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))), "data", "comments.json")
Q = """query($q:String!,$after:String){ search(query:$q,type:ISSUE,first:40,after:$after){ issueCount pageInfo{hasNextPage endCursor}
 nodes{ ... on Issue { number title createdAt updatedAt author{login} labels(first:20){nodes{name}} assignees(first:5){nodes{login}} body
 comments(last:30){totalCount nodes{author{login} createdAt body}} } } } }"""
base = "repo:%s is:issue is:open label:bug " % R
anyissue = "repo:%s is:issue is:open " % R
queries = {
 "nullifyr": base + "commenter:nullifyr",
 "eldar": base + "commenter:EldarPolitkin",
 "phrase1": base + 'in:comments "no longer reproduces"',
 "phrase2": base + 'in:comments "re-checked"',
 "phrase3": base + 'in:comments "retested"',
 "dude_a": base + "commenter:dudedagger42 created:<2026-10-22",
 "dude_b": base + "commenter:dudedagger42 created:2026-10-22..2026-10-31",
 "dude_c": base + "commenter:dudedagger42 created:2026-11-01..2026-11-10",
 "dude_d": base + "commenter:dudedagger42 created:2026-11-11..2026-11-20",
 # said in a comment on any open issue, bug or not
 "closed": anyissue + 'in:comments "can be closed"',
 "dup": anyissue + 'in:comments "duplicate of"',
 "works": anyissue + 'in:comments "works now"',
 "fixedin": anyissue + 'in:comments "fixed in"',
}
issues = {}; counts = {}
def call(q, after):
    args = ["gh", "api", "graphql", "-f", "query=" + Q, "-f", "q=" + q]
    if after: args += ["-f", "after=" + after]
    for attempt in range(5):
        p = subprocess.run(args, capture_output=True, text=True, encoding="utf-8")
        if p.returncode == 0:
            d = json.loads(p.stdout)
            if "errors" not in d: return d["data"]["search"]
        sys.stderr.write("retry %d: %s\n" % (attempt, (p.stderr or p.stdout)[:200])); time.sleep(20 * (attempt + 1))
    raise SystemExit("gave up on " + q)
for name, q in queries.items():
    after = None; n = 0
    while True:
        s = call(q, after)
        counts[name] = s["issueCount"]
        for i in s["nodes"]:
            if not i: continue
            i["body"] = (i["body"] or "")[:6000]
            for c in i["comments"]["nodes"]: c["body"] = (c["body"] or "")[:3000]
            i.setdefault("src", [])
            if i["number"] in issues: issues[i["number"]]["src"].append(name)
            else: i["src"] = [name]; issues[i["number"]] = i
            n += 1
        print(name, n, "/", s["issueCount"], flush=True)
        if not s["pageInfo"]["hasNextPage"]: break
        after = s["pageInfo"]["endCursor"]; time.sleep(1.5)
    json.dump({"counts": counts, "issues": list(issues.values())}, open(OUT, "w", encoding="utf-8"))
print("done", len(issues), counts)
