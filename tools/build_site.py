"""Build docs/index.html: every open issue as one square, oldest first, and the groups that could be cleared together.

usage: python tools/build_site.py

Reads data/issues.json (tools/fetch.py), data/prs.json (tools/prs.py), data/flags.json (tools/classify.py) and
data/marks.json (edited by hand: {"<issue number>": {"status": "close" | "waiting" | "rechecked" | "open", "note": "..."}};
a mark wins over a flag).
"""
import collections, datetime, json, os, re

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
MAINTAINERS = {"bherbruck", "jyviko", "tangency-repo-manager"}
NEW_KERNEL_RELEASE = "2026-11-12"   # 0.40.1, the first stable release on the kernel that #11351 brought in
STATUS = ["open", "close", "waiting", "rechecked"]
PR_RANK = {"ready": 0, "review": 1, "draft": 2}
NOT_FOR_CLEARING = {"rechecked", "pr_draft", "claim_active", "maint", "rest"}   # listed last, left out of "Open after"

# (key, name, why these go together, what clears them); listed in the order that brings the count down fastest.
GROUPS = [
    ("pr_ready", "Fix is ready to merge",
     "An open pull request that closes the issue carries the ready to merge label.",
     "Merge the pull request; the issue closes with it."),
    ("close", "Rechecked as fixed",
     "Someone other than the reporter reran the report on a later build and wrote that it no longer happens, with no caveat, and nobody has commented since.",
     "A maintainer reads the recheck and closes."),
    ("waiting", "Waiting on the reporter for over 14 days",
     "The report has no design file and no script. Someone asked for one more than 14 days ago and the reporter has not answered.",
     "Label needs-info (the bot closes after 14 days) or close now; the reporter can reopen."),
    ("pr_review", "Fix is written and waiting for review",
     "An open pull request that closes the issue is out of draft and not yet labelled ready to merge.",
     "One review per pull request, then merge. The oldest have waited longest."),
    ("crash_old", "Crash reports from builds before 0.40",
     "Filed automatically by the app (“ended without a clean exit”) on builds older than 0.40, the first release on the new kernel (#11351). They carry no steps.",
     "One decision for the whole group: close with a note to reopen if it happens on a current build."),
    ("kernel_old", "Modelling bugs from before the new kernel shipped",
     "Bug reports about modelling operations opened before 12 November, when 0.40 came out with a new kernel (#11351). Most were filed on 0.30 or older, so the code that failed is gone.",
     "One retest pass per operation where a design is attached; close the rest as filed against the previous kernel."),
    ("needs_info", "Already labelled needs-info",
     "The reporter has been asked for steps and the label is on.",
     "Nothing to do: the bot closes each one 14 days after the label unless the reporter answers."),
    ("claim_stale", "Claimed, but quiet for 14 days or more",
     "Assigned or labelled in progress, with no update in the last 14 days.",
     "Ask once on each; release the claim or finish the work. This frees them for someone else."),
    ("op_new", "In-app “operation failed” reports since the kernel change",
     "Reports the app files with the failed command and its message. Within one operation the same message usually means one cause.",
     "One retest pass per operation on the current release; group by message, fix once, close the duplicates."),
    ("unexpected", "Reports titled only “unexpected result”",
     "The app's report template with nothing in the title to say what went wrong.",
     "Ask once for the steps and the design, then needs-info."),
    ("enhancement", "Feature requests",
     "Requests, not defects; they are counted with the open issues.",
     "One policy decision (a backlog label, or moving them to Discussions) takes them out of the bug count."),
    ("bug_old", "Other bugs from before 0.40",
     "Bug reports outside the kernel (sketch, files, display, interface) opened before 12 November, more than 30 releases ago.",
     "One comment each asking the reporter to try the current release, then needs-info."),
    ("quiet", "Quiet for 30 days or more",
     "Not a bug from the groups above, not claimed, and no comment or edit in the last 30 days.",
     "Decide once per issue: keep with a priority, or close as not planned."),
    ("unanswered", "Never answered",
     "No comment from anyone yet.",
     "A first triage pass: a priority, a type, or a question to the reporter."),
    ("rechecked", "Rechecked and still open",
     "Rerun on a recent build by someone other than the reporter: it still fails, or only part is fixed, or the result is mixed.",
     "Do not recheck again. These are confirmed on a recent build and need a fix."),
    ("pr_draft", "Fix in progress (draft pull request)",
     "An open draft pull request closes the issue.", "Leave them; the author marks the pull request ready."),
    ("claim_active", "Being worked on",
     "Assigned or labelled in progress, updated in the last 14 days.", "Leave them."),
    ("maint", "Maintainers' own items",
     "Opened by the maintainers or the repository's own bot: planned work and tracking issues.", "Leave them."),
    ("rest", "Everything else", "No rule here places them.", "Normal triage."),
]


def day(s):
    return datetime.datetime.strptime(s[:19], "%Y-%m-%dT%H:%M:%S")


def group_of(i, status, now, fix=None):
    """fix: the state of the furthest-along open pull request that closes the issue, or None."""
    labels, title = set(i["l"]), i["t"]
    if fix:
        return "pr_" + fix
    if status in ("close", "waiting"):
        return status
    if "needs-info" in labels:
        return "needs_info"
    if status == "rechecked":
        return "rechecked"
    if i["a"] in MAINTAINERS:
        return "maint"
    if i["as"] or "in progress" in labels:
        return "claim_stale" if (now - day(i["u"])).days >= 14 else "claim_active"
    m = re.match(r"Crash: SolidCraft (\d+)\.(\d+)", title)
    if m and (int(m.group(1)), int(m.group(2))) < (0, 40):
        return "crash_old"
    op = re.match(r"^[A-Z][A-Z0-9 /&-]{2,40}: (operation failed|unexpected result)", title)
    if "bug" in labels and i["c"][:10] < NEW_KERNEL_RELEASE and ("area:kernel" in labels or op):
        return "kernel_old"
    if op and op.group(1) == "operation failed":
        return "op_new"
    if re.search(r": unexpected result\s*$", title) or op:
        return "unexpected"
    if "enhancement" in labels:
        return "enhancement"
    if "bug" in labels and i["c"][:10] < NEW_KERNEL_RELEASE:
        return "bug_old"
    if (now - day(i["u"])).days >= 30:
        return "quiet"
    if i["k"] == 0:
        return "unanswered"
    return "rest"


def main():
    src = json.load(open(os.path.join(ROOT, "data", "issues.json"), encoding="utf-8"))
    flags = json.load(open(os.path.join(ROOT, "data", "flags.json"), encoding="utf-8"))["flags"]
    marks = json.load(open(os.path.join(ROOT, "data", "marks.json"), encoding="utf-8"))
    pr_path = os.path.join(ROOT, "data", "prs.json")
    pr_src = json.load(open(pr_path, encoding="utf-8")) if os.path.exists(pr_path) else {"fetched": "", "prs": []}
    open_issues = {i["n"] for i in src["issues"]}
    links = collections.defaultdict(list)            # issue number -> [(rank, pr number, state, 0 closes | 1 refers)]
    for p in pr_src["prs"]:
        for kind, key in ((0, "closes"), (1, "refers")):
            for n in p[key]:
                if n in open_issues:
                    links[n].append((PR_RANK[p["state"]], p["n"], p["state"], kind))
    now = day(src["fetched"])
    keys = [g[0] for g in GROUPS]
    rows, notes, counts, ops = [], {}, collections.Counter(), collections.Counter()
    by_number = {p["n"]: p for p in pr_src["prs"]}
    issue_prs, review_checks = {}, collections.Counter()
    for i in src["issues"]:
        n = str(i["n"])
        f = flags.get(n)
        status = f["s"] if f else "open"
        note = None
        if f:
            note = [f["by"], f["at"], f["q"]]
        if n in marks:
            status = marks[n].get("status", status)
            note = ["marked by hand", "", marks[n].get("note", "")]
        mine = sorted(links.get(i["n"], []), key=lambda l: (l[3], l[0], l[1]))
        closing = [l for l in mine if l[3] == 0]
        fix = min(closing)[2] if closing else None
        pr_mark = 2 if fix == "ready" else 1 if mine else 0
        g = group_of(i, status, now, fix)
        counts[g] += 1
        if g == "pr_review":
            best = min(closing)[1]
            review_checks[by_number[best]["checks"] or "none"] += 1
        if mine:
            issue_prs[n] = [[l[1], l[3]] for l in mine]
        if g == "op_new":
            ops[i["t"].split(":")[0].title()] += 1
        rows.append([i["n"], i["t"][:140], i["c"][:10], i["a"], STATUS.index(status), keys.index(g), pr_mark])
        if note and status != "open":
            notes[n] = note
    groups = [{"key": k, "name": name, "why": why, "clear": clear, "count": counts[k], "down": k not in NOT_FOR_CLEARING}
              for k, name, why, clear in GROUPS]
    # the pull requests the page names: every one tied to an open issue, and every one labelled ready to merge
    named = {pr for v in issue_prs.values() for pr, _ in v} | {p["n"] for p in pr_src["prs"] if p["state"] == "ready"}
    pulls = {str(n): [by_number[n]["t"][:120], by_number[n]["a"], by_number[n]["state"], by_number[n]["checks"],
                      by_number[n]["u"][:10], by_number[n]["closes"]] for n in sorted(named)}
    states = collections.Counter(p["state"] for p in pr_src["prs"])
    top_ops = ", ".join("%s %d" % kv for kv in ops.most_common(8))
    for g in groups:
        if g["key"] == "op_new" and top_ops:
            g["why"] += " Largest: " + top_ops + "."
        if g["key"] == "pr_review" and g["count"]:
            g["why"] += " Checks pass on %d, fail on %d, and are running or not run on %d." % (
                review_checks["success"], review_checks["failure"],
                g["count"] - review_checks["success"] - review_checks["failure"])
    data = {"repo": src["repo"], "fetched": src["fetched"], "issues": rows, "notes": notes, "groups": groups,
            "prs_fetched": pr_src["fetched"], "issue_prs": issue_prs, "pulls": pulls,
            "pr_states": {k: states[k] for k in PR_RANK}}
    blob = json.dumps(data, ensure_ascii=False, separators=(",", ":")).replace("<", "\\u003c")
    page = open(os.path.join(ROOT, "tools", "page.html"), encoding="utf-8").read().replace("/*DATA*/null", blob)
    os.makedirs(os.path.join(ROOT, "docs"), exist_ok=True)
    with open(os.path.join(ROOT, "docs", "index.html"), "w", encoding="utf-8", newline="\n") as f:
        f.write(page)
    open(os.path.join(ROOT, "docs", ".nojekyll"), "w").close()
    print(len(rows), "issues;", ", ".join("%s %d" % (k, counts[k]) for k in keys))
    print(len(pr_src["prs"]), "open pull requests;", dict(states), "; issues with one:", len(issue_prs),
          "; with a fix ready to merge:", counts["pr_ready"])


if __name__ == "__main__":
    main()
