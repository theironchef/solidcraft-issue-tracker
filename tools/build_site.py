"""Build docs/index.html: every open issue as one square, oldest first, and the groups that could be cleared together.

usage: python tools/build_site.py

Reads data/issues.json (tools/fetch.py), data/prs.json (tools/prs.py), data/features.json (tools/features.py),
data/flags.json (tools/classify.py) and data/marks.json (edited by hand:
{"<issue number>": {"status": "close" | "waiting" | "rechecked" | "open", "note": "..."}}; a mark wins over a flag).
"""
import collections, datetime, json, os, re

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
MAINTAINERS = {"bherbruck", "jyviko", "tangency-repo-manager"}
NEW_KERNEL_RELEASE = "2026-11-12"   # 0.40.1, the first stable release on the kernel that #11351 brought in
NEW_KERNEL_VERSION = [0, 40, 0]
STATUS = ["open", "close", "waiting", "rechecked"]
PR_RANK = {"ready": 0, "review": 1, "draft": 2}
CLUSTER = 3                         # this many reports with one error message make a group
WHY = {"recheck": "rechecked as fixed", "reporter": "the reporter says it is fixed", "said": "said it can be closed",
       "duplicate": "called a duplicate"}

TIERS = [
    ("done", "Already done: merge or close", True),
    ("decide", "One decision clears the whole group", True),
    ("cluster", "One pass per cluster", True),
    ("each", "One at a time", True),
    ("leave", "Not for clearing", False),
]
# (key, tier, name, why these go together, what clears them); listed easiest first.
GROUPS = [
    ("pr_ready", "done", "Fix is ready to merge",
     "An open pull request that closes the issue carries the ready to merge label.",
     "Merge the pull request; the issue closes with it."),
    ("fix_merged", "done", "Fix already merged, issue still open",
     "GitHub records a pull request merged into main as the one that closes this issue, and no other is open. The issue was reopened or the link was added after the merge.",
     "Retest on the current release and close."),
    ("close", "done", "Reported fixed in a comment",
     "Someone other than the reporter reran it on a later build and wrote that it no longer happens; or the reporter's own last word is that it works now; or the last comment says it can be closed. No caveat, and nobody has commented since.",
     "A maintainer reads that comment and closes."),
    ("dup", "done", "Called a duplicate in a comment",
     "A comment names the issue a duplicate of another one and nobody has disputed it.",
     "Close as a duplicate of the issue named."),
    ("needs_info", "done", "Already labelled needs-info",
     "The reporter has been asked for steps and the label is on.",
     "Nothing to do: the bot closes each one 14 days after the label unless the reporter answers."),
    ("waiting", "done", "Waiting on the reporter for over 14 days",
     "The report has no design file and no script. Someone asked for one more than 14 days ago and the reporter has not answered.",
     "Label needs-info (the bot closes after 14 days) or close now; the reporter can reopen."),

    ("crash_blind", "decide", "Crash reports with nothing to replay",
     "Filed automatically after a session ended without a clean exit. The report holds no replay and no backtrace, and says itself that a shutdown or a forced stop can cause it.",
     "One decision: close them, and reopen any that comes back with a replay."),
    ("crash_old", "decide", "Crash reports from builds before 0.40",
     "Filed automatically by the app on builds older than 0.40, the first release on the new kernel (#11351).",
     "One decision: close with a note to reopen if it happens on a current build."),
    ("app_empty", "decide", "App reports with no error, no steps and no file",
     "Filed from the app's report form. The app recorded no command error, the Reproduction field was left empty and nothing is attached, so there is only a sentence and a screenshot.",
     "One comment asking for the steps or the design, with the needs-info label; the bot closes the unanswered ones."),
    ("app_old", "decide", "App reports filed on a build before 0.40",
     "The report's own Environment line names a build older than 0.40. The kernel was replaced in 0.40 (#11351), so the error in the report comes from code that is gone. That does not mean the design works now: eight with a design attached were rerun on 0.54.1 on 2026-12-04 and none completed cleanly (they are marked rechecked, each with its latest rerun).",
     "One decision: ask the reporter to try the current release, with needs-info. Only a handful have a design attached; those are rerun one by one instead."),
    ("question", "decide", "Questions",
     "Labelled question: a how-to, not a defect.",
     "Answer and close, or move to Discussions."),
    ("enhancement", "decide", "Feature requests",
     "Requests, not defects; they are counted with the open issues.",
     "One policy decision (a backlog label, or moving them to Discussions) takes them out of the bug count."),

    ("refusal", "cluster", "The app refused and said why",
     "The recorded error is one the app raises on purpose and explains: not supported yet, invalid input, invalid parameters. Each message is one known limit, reported many times.",
     "One tracking issue per limit; close the reports as duplicates of it. The messages are listed below."),
    ("same_error", "cluster", "Same error message, %d or more reports" % CLUSTER,
     "Reports whose recorded error reads the same once names and numbers are taken out. Likely one cause each.",
     "Keep the report with the best design per message, fix once, close the others as duplicates. The messages are listed below."),
    ("kernel_old", "cluster", "Other modelling bugs from before the new kernel shipped",
     "Written bug reports about modelling operations opened before 12 November, when 0.40 came out with a new kernel (#11351).",
     "One retest pass per operation where a design is attached; close the rest as filed against the previous kernel."),
    ("op_new", "cluster", "Other app “operation failed” reports since the kernel change",
     "Reports the app files with the failed command, on 0.40 or later, whose message is not shared by %d reports." % CLUSTER,
     "One retest pass per operation on the current release."),

    ("pr_review", "each", "Fix is written and waiting for review",
     "An open pull request that closes the issue is out of draft and not yet labelled ready to merge.",
     "One review per pull request, then merge. The oldest have waited longest."),
    ("claim_stale", "each", "Claimed, but quiet for 14 days or more",
     "Assigned or labelled in progress, with no update in the last 14 days.",
     "Ask once on each; release the claim or finish the work. This frees them for someone else."),
    ("reopened_run", "each", "Reopened by a maintainer: can be rerun as it is",
     "A triager closed these as not reproducible, and a maintainer reopened each one with a reason: the steps in the description are enough to try it, a design is attached, or it needs a closer look. Nobody has posted a rerun since.",
     "Rerun each one on the current release from its steps or its design and post the result. Closing for a missing design was tried on these and reversed."),
    ("unexpected", "each", "Reports titled only “unexpected result”",
     "The app's report template with nothing in the title to say what went wrong.",
     "Ask once for the steps and the design, then needs-info."),
    ("bug_old", "each", "Other bugs from before 0.40",
     "Bug reports outside the kernel (sketch, files, display, interface) opened before 12 November, more than 30 releases ago.",
     "One comment each asking the reporter to try the current release, then needs-info."),
    ("quiet", "each", "Quiet for 30 days or more",
     "Not in a group above, not claimed, and no comment or edit in the last 30 days.",
     "Decide once per issue: keep with a priority, or close as not planned."),
    ("unanswered", "each", "Never answered",
     "No comment from anyone yet.",
     "A first triage pass: a priority, a type, or a question to the reporter."),

    ("rechecked", "leave", "Rechecked and still open",
     "Rerun on a recent build by someone other than the reporter: it still fails, or only part is fixed, or the result is mixed.",
     "Do not recheck again. These are confirmed on a recent build and need a fix."),
    ("pr_draft", "leave", "Fix in progress (draft pull request)",
     "An open draft pull request closes the issue.", "Leave them; the author marks the pull request ready."),
    ("claim_active", "leave", "Being worked on",
     "Assigned or labelled in progress, updated in the last 14 days.", "Leave them."),
    ("maint", "leave", "Maintainers' own items",
     "Opened by the maintainers or the repository's own bot: planned work and tracking issues.", "Leave them."),
    ("rest", "leave", "Everything else", "No rule here places them.", "Normal triage."),
]


def day(s):
    return datetime.datetime.strptime(s[:19], "%Y-%m-%dT%H:%M:%S")


def group_of(i, status, now, fix=None, f=None, why=None, shared=False, ro=None):
    """The first rule the issue meets.

    fix: the state of the furthest-along open pull request that closes the issue, or None.
    f: the issue's entry in data/features.json; why: the reason of a close flag; shared: its error message is a cluster.
    ro: "run" or "feature" when a maintainer reopened the issue for that reason and nothing newer has been posted."""
    labels, title, f = set(i["l"]), i["t"], f or {}
    if fix:
        return "pr_" + fix
    if f.get("merged"):
        return "fix_merged"
    if status == "close":
        return "dup" if why == "duplicate" else "close"
    if "needs-info" in labels:
        return "needs_info"
    if status == "waiting":
        return "waiting"
    if ro == "run":
        return "reopened_run"
    if status == "rechecked":
        return "rechecked"
    if i["a"] in MAINTAINERS:
        return "maint"
    if ro == "feature":
        return "enhancement"
    if i["as"] or "in progress" in labels:
        return "claim_stale" if (now - day(i["u"])).days >= 14 else "claim_active"
    old_build = f.get("v") is not None and f["v"] < NEW_KERNEL_VERSION
    if f.get("blind"):
        return "crash_blind"
    m = re.match(r"Crash: SolidCraft (\d+)\.(\d+)", title)
    if (m and (int(m.group(1)), int(m.group(2))) < (0, 40)) or (f.get("kind") == "crash" and old_build):
        return "crash_old"
    if f.get("empty"):
        return "app_empty"
    if f.get("kind") == "app" and old_build:
        return "app_old"
    if f.get("design"):
        return "refusal"
    if shared:
        return "same_error"
    if "question" in labels:
        return "question"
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


def load(name, default):
    path = os.path.join(ROOT, "data", name)
    return json.load(open(path, encoding="utf-8")) if os.path.exists(path) else default


def main():
    src = load("issues.json", None)
    flags = load("flags.json", {"flags": {}})["flags"]
    marks = load("marks.json", {})
    feats = load("features.json", {"features": {}})["features"]
    reopened = load("reopened.json", {"issues": {}})["issues"]
    pr_src = load("prs.json", {"fetched": "", "prs": []})
    now = day(src["fetched"])
    keys = [g[0] for g in GROUPS]
    open_issues = {i["n"] for i in src["issues"]}
    by_number = {p["n"]: p for p in pr_src["prs"]}
    links = collections.defaultdict(list)            # issue number -> [(rank, pr number, state, 0 closes | 1 refers)]
    for p in pr_src["prs"]:
        for kind, key in ((0, "closes"), (1, "refers")):
            for n in p[key]:
                if n in open_issues:
                    links[n].append((PR_RANK[p["state"]], p["n"], p["state"], kind))
    shared = collections.Counter(f["err"] for f in feats.values() if "err" in f)

    rows, notes, counts, ops = [], {}, collections.Counter(), collections.Counter()
    issue_prs, review_checks, clusters = {}, collections.Counter(), collections.defaultdict(list)
    for i in src["issues"]:
        n = str(i["n"])
        f, feat = flags.get(n), feats.get(n, {})
        status, why, note = (f["s"], f.get("why", "recheck"), None) if f else ("open", None, None)
        if f:
            label = WHY[why] if status == "close" else ""
            if why == "duplicate" and f.get("of"):
                label += " of #%d" % f["of"]
            note = [f["by"], f["at"], f["q"], label]
        if n in marks:
            status, why = marks[n].get("status", status), None
            note = ["marked by hand", "", marks[n].get("note", ""), ""]
        # a maintainer's reopening outranks whatever a comment said before it
        ro, back = None, reopened.get(n)
        if back and back["reopened"][0] in MAINTAINERS and n not in marks:
            when, said = back["reopened"][1][:10], back.get("why", "")
            stale = not f or f["at"] <= when
            if stale and (status in ("close", "waiting") or (f and f["q"].startswith("Closing:"))):
                status, why, note = "open", None, None
            if stale:
                ro = ("feature" if "feature request" in said else
                      "run" if re.search(r"steps in the description|design file is attached|closer look", said) else None)
            if ro == "run":
                note = [back["reopened"][0], when, said, "reopened by a maintainer"]
        mine = sorted(links.get(i["n"], []), key=lambda l: (l[3], l[0], l[1]))
        closing = [l for l in mine if l[3] == 0]
        fix = min(closing)[2] if closing else None
        pr_mark = 2 if fix == "ready" else 1 if mine else 0
        err = feat.get("err")
        g = group_of(i, status, now, fix, feat, why, bool(err) and shared[err] >= CLUSTER, ro)
        counts[g] += 1
        if g == "op_new":
            ops[i["t"].split(":")[0].title()] += 1
        if g == "pr_review":
            review_checks[by_number[min(closing)[1]]["checks"] or "none"] += 1
        if g == "fix_merged" and status == "open":
            status = "close"
            note = ["", "", "Closed by merged pull request " + ", ".join("#%d" % p for p in feat["merged"]), "fix already merged"]
        if err and (feat.get("design") or shared[err] >= CLUSTER):
            clusters[err].append(i["n"])
        if mine:
            issue_prs[n] = [[l[1], l[3]] for l in mine]
        rows.append([i["n"], i["t"][:140], i["c"][:10], i["a"], STATUS.index(status), keys.index(g), pr_mark])
        if note and (status != "open" or g == "reopened_run"):
            notes[n] = note

    tier_name = {k: name for k, name, _ in TIERS}
    tier_down = {k: down for k, _, down in TIERS}
    groups = [{"key": k, "tier": tier_name[t], "name": name, "why": why, "clear": clear, "count": counts[k], "down": tier_down[t]}
              for k, t, name, why, clear in GROUPS]
    top_ops = ", ".join("%s %d" % kv for kv in ops.most_common(8))
    for g in groups:
        if g["key"] == "op_new" and top_ops:
            g["why"] += " Largest: " + top_ops + "."
        if g["key"] == "pr_review" and g["count"]:
            g["why"] += " Checks pass on %d, fail on %d, and are running or not run on %d." % (
                review_checks["success"], review_checks["failure"],
                g["count"] - review_checks["success"] - review_checks["failure"])
    # the pull requests the page names: every one tied to an open issue, and every one labelled ready to merge
    named = {pr for v in issue_prs.values() for pr, _ in v} | {p["n"] for p in pr_src["prs"] if p["state"] == "ready"}
    pulls = {str(n): [by_number[n]["t"][:120], by_number[n]["a"], by_number[n]["state"], by_number[n]["checks"],
                      by_number[n]["u"][:10], by_number[n]["closes"]] for n in sorted(named)}
    states = collections.Counter(p["state"] for p in pr_src["prs"])
    design = {f["err"] for f in feats.values() if f.get("design")}
    errors = sorted(([msg, 1 if msg in design else 0, nums] for msg, nums in clusters.items() if len(nums) >= CLUSTER),
                    key=lambda e: -len(e[2]))

    data = {"repo": src["repo"], "fetched": src["fetched"], "issues": rows, "notes": notes, "groups": groups,
            "prs_fetched": pr_src["fetched"], "issue_prs": issue_prs, "pulls": pulls,
            "pr_states": {k: states[k] for k in PR_RANK}, "errors": errors}
    blob = json.dumps(data, ensure_ascii=False, separators=(",", ":")).replace("<", "\\u003c")
    page = open(os.path.join(ROOT, "tools", "page.html"), encoding="utf-8").read().replace("/*DATA*/null", blob)
    os.makedirs(os.path.join(ROOT, "docs"), exist_ok=True)
    with open(os.path.join(ROOT, "docs", "index.html"), "w", encoding="utf-8", newline="\n") as f:
        f.write(page)
    open(os.path.join(ROOT, "docs", ".nojekyll"), "w").close()
    print(len(rows), "issues;", ", ".join("%s %d" % (k, counts[k]) for k in keys))
    print(len(pr_src["prs"]), "open pull requests;", dict(states), "; issues with one:", len(issue_prs),
          "; error messages listed:", len(errors))


if __name__ == "__main__":
    main()
