"""Read data/comments.json and write data/flags.json: which open issues a maintainer could look into closing.

usage: python tools/classify.py

Three flags, each from the comments already on the issue (nothing here judges a bug itself):

  close      one of four reasons, kept in "why":
             recheck    someone other than the reporter rechecked the report on a later build and wrote that it no
                        longer happens, with no caveat in that comment, and nobody has commented since.
                        For a report filed before 0.40, a comment that ran it on 0.40 or later counts as a
                        recheck too, whatever words it uses.
             reporter   the reporter's own comment, the last one on the issue, says it is fixed or works now.
             duplicate  a comment names the issue a duplicate of another one, and nobody has disputed it.
             said       the last comment, by someone other than the reporter, says the issue can be closed,
                        with no condition attached.
  waiting    someone asked the reporter for the design file or the steps more than 14 days ago; the reporter has
             not answered, nobody else has commented since, and the report carries no file or script.
  rechecked  rechecked, but the comment is not a clear "fixed" (it still fails, or only part is fixed, or the
             wording is not one this script knows). Listed so nobody rechecks it again by accident.

Issues that are assigned, `in progress`, `status:decision` or already `needs-info` are left alone.
The rules are deliberately strict for `close`: a missed issue costs nothing, a wrong one wastes a maintainer's time.
data/marks.json overrides any flag by hand.
"""
import collections, datetime, json, os, re

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
BOTS = {"github-actions", "tangency-repo-manager"}
RECHECK = re.compile(r"re-?checked|re-?tested|retest|replayed|re-?ran|i checked this|checked on (current )?`?main|"
                     r"no longer reproduc|not reproduced", re.I)
FIXED = re.compile(r"no longer reproduc|no longer shows? up|no longer (fails|happens|refused|crashes|occurs|appears)|"
                   r"does(n't| not) reproduce|not reproduced|builds now|now builds|build now|now build\b|is fixed|"
                   r"stays fixed|are fixed|was fixed|fixed (on|in|by|since)|can be closed|could be closed|safe to close|"
                   r"nothing (is )?left|works now|now works|now succeeds|succeeds? cleanly|exited successfully|"
                   r"runs? with no error|no errors?\b|passes now|now pass", re.I)
CAVEAT = re.compile(r"still (refus|fail|reproduc|happen|wrong|crash|there|present|broken|give|error|show|slow|lose|lost|"
                    r"take|open|not)|is still|are still|not fixed|leaving (this |it )?open|leave (it|this) open|partly|"
                    r"partially|remains\b|remaining (case|problem|failure|part|issue)|one (case|part|of them) |"
                    r"new (failure|error|problem)|now fails|no longer rebuilds|cannot be tried|can't be tried|could not|"
                    r"couldn't|regress|unable to|not able to|but (it|the|a|one|this|that|now|on|with|when)|however|"
                    r"except\b|not (yet )?(confirmed|verified|shown)|did not (try|test|check)|no design|stand-in|"
                    r"of my own|what is left|unless |can be fixed in|cannot be fixed|can't be fixed|refiled|"
                    r"would be better|if it works", re.I)
# "most likely fixed by #123" is a guess at the cause, not a result: it does not count as a "fixed" on its own
HEDGED = re.compile(r"(most likely|probably|likely|may be|might be|should be|could be) fixed( (on|in|by|since))?", re.I)
ASK = re.compile(r"drag (the|it|a|your)|zip the|compress to zip|attach (the|your|a)|"
                 r"(design|file|\.sc|\.solidcraft|steps?|screenshot|video|recording)[^.]{0,60}would help|"
                 r"would help[^.]{0,80}(design|file|steps)|can you (share|send|post|attach|upload)|"
                 r"could you (share|send|post|attach|upload)|please (share|send|post|attach|upload|paste)|"
                 r"steps to reproduce|need(s)? (the|a|your) (design|file|steps)", re.I)
DUPLICATE = re.compile(r"\bduplicate of #(\d+)|\bdup(?:licate)? of #(\d+)|\bsame as #(\d+)", re.I)
NOT_DUPLICATE = re.compile(r"not a dup|isn't a dup|is not a dup|not the same|different (bug|problem|cause|issue)", re.I)
CLOSABLE = re.compile(r"can be closed|could be closed|safe to close|suggest closing|ready to close|should be closed|"
                      r"closable|close this (one|issue)", re.I)
CONDITION = re.compile(r"\b(once|after|when|if|until|unless|as soon as|then this|otherwise|would|will|should it|might|whether)\b", re.I)
# a build on the kernel that replaced the old one in 0.40 (0.40 and every release since, 1.0 and later
# included), named beside a word that says something was run on it
NEW_BUILD = re.compile(r"(?<![\d.])(?:0\.(?:[4-9]\d|[1-9]\d{2,})|[1-9]\d*\.\d+)\.\d+")
RAN = re.compile(r"reproduc|fails?\b|failed|builds?\b|built|\bran\b|\bruns?\b|refus|check|verif|works?\b|rebuild", re.I)
NOT_RUN = re.compile(r"rc: not compared|not run\b|was not tried|not tried there|no design or file to run", re.I)
HAS_FILE = re.compile(r"user-attachments/files|\.zip\b|\.solidcraft\b|\.sc\b|\.step\b|\.stp\b|\.json\b|gist\.github|"
                      r'"commands"|solidcraft-cli run', re.I)


def when(s):
    return datetime.datetime.strptime(s[:19], "%Y-%m-%dT%H:%M:%S")


def sentence(body, rx):
    """The sentence of a comment that carries the verdict, as plain text.

    A full prose sentence is preferred over a table row or a line that only
    introduces output; the text is cut at a word boundary."""
    best = ""
    for raw in re.split(r"(?<=[.!?])\s+|\n", body):
        if not rx.search(raw) or raw.lstrip().startswith(">"):      # not a line quoted from an earlier comment
            continue
        s = re.sub(r"\[([^\]]*)\]\([^)]*\)", r"\1", raw)
        s = re.sub(r"[`*>|]|#(?!\d)|(?<![A-Za-z0-9])_|_(?![A-Za-z0-9])", "", s)
        s = re.sub(r"\s+", " ", s).strip(" -:")
        if len(s) > 200:
            s = s[:200].rsplit(" ", 1)[0] + "…"
        prose = "|" not in raw and len(s.split()) >= 5 and s[:1].isalpha()
        if prose:
            return s[:1].upper() + s[1:]
        best = best or s
    return best


def main():
    src = json.load(open(os.path.join(ROOT, "data", "comments.json"), encoding="utf-8"))
    fetched = max(c["createdAt"] for i in src["issues"] for c in i["comments"]["nodes"])
    now = when(fetched)
    feats = json.load(open(os.path.join(ROOT, "data", "features.json"), encoding="utf-8"))["features"]
    flags, tally = {}, collections.Counter()
    for i in src["issues"]:
        rep = (i["author"] or {}).get("login", "ghost")
        labels = [l["name"] for l in i["labels"]["nodes"]]
        cs = [dict(who=(c["author"] or {}).get("login", "ghost"), at=c["createdAt"], body=c["body"])
              for c in i["comments"]["nodes"]]
        cs = [c for c in cs if c["who"] not in BOTS]
        if i["assignees"]["nodes"] or {"in progress", "status:decision", "needs-info"} & set(labels):
            tally["left alone (assigned, in progress, decision or needs-info)"] += 1
            continue
        unquoted = lambda body: "\n".join(l for l in body.splitlines() if not l.lstrip().startswith(">"))
        v = feats.get(str(i["number"]), {}).get("v")
        old = bool(v) and tuple(v[:2]) < (0, 40)

        def later_build(body):
            """A report from the old kernel, and a comment that ran it on a build of the new one."""
            if not old:
                return False
            return any(NEW_BUILD.search(l) and RAN.search(l) and not NOT_RUN.search(l) and not l.rstrip().endswith("?")
                       for l in re.split(r"(?<=[.!?])\s+|\n", unquoted(body)))

        rec = [c for c in cs if c["who"] != rep and (RECHECK.search(c["body"]) or later_build(c["body"]))]
        # the reporter's own last word that the problem is gone outranks an earlier recheck that still failed
        mine = cs[-1] if cs and cs[-1]["who"] == rep else None
        mine_gone = bool(mine and FIXED.search(mine["body"]) and not CAVEAT.search(mine["body"])
                         and not ASK.search(mine["body"]) and "?" not in sentence(mine["body"], FIXED)
                         and not CONDITION.search(sentence(mine["body"], FIXED)))
        if rec and not mine_gone:
            last = rec[-1]
            later = [c for c in cs if c["at"] > last["at"]]
            # a recheck that asks the reporter a question and for the design is not a verdict
            clear = (FIXED.search(HEDGED.sub("", last["body"])) and not CAVEAT.search(last["body"]) and not later
                     and not (ASK.search(last["body"]) and "?" in last["body"]))
            flag = "close" if clear else "rechecked"
            flags[i["number"]] = {"s": flag, "by": last["who"], "at": last["at"][:10], "why": "recheck",
                                  "n": len({c["who"] for c in rec}),
                                  "q": sentence(last["body"], FIXED if clear else RECHECK)
                                  or sentence(last["body"], NEW_BUILD)}
            tally[flag] += 1
            continue
        # called a duplicate of another issue, and nobody after that said it is not one
        dup = [(c, m) for c in cs for m in [DUPLICATE.search(unquoted(c["body"]))] if m]
        if dup and "not-a-duplicate" not in labels:
            c, m = dup[-1]
            other = next(g for g in m.groups() if g)
            disputed = NOT_DUPLICATE.search(c["body"]) or any(NOT_DUPLICATE.search(x["body"]) for x in cs if x["at"] > c["at"])
            said = sentence(c["body"], DUPLICATE)
            if other != str(i["number"]) and not disputed and "?" not in said and not CONDITION.search(said):
                flags[i["number"]] = {"s": "close", "by": c["who"], "at": c["at"][:10], "why": "duplicate", "n": 1,
                                      "of": int(other), "q": sentence(c["body"], DUPLICATE)}
                tally["close: duplicate"] += 1
                continue
        if cs:
            last = cs[-1]
            # the reporter has the last word, and it is that the problem is gone
            gone = FIXED.search(last["body"]) and not CAVEAT.search(last["body"]) and not ASK.search(last["body"])
            words = sentence(last["body"], FIXED)
            if last["who"] == rep and gone and "?" not in words and not CONDITION.search(words):
                flags[i["number"]] = {"s": "close", "by": last["who"], "at": last["at"][:10], "why": "reporter", "n": 1,
                                      "q": sentence(last["body"], FIXED)}
                tally["close: reporter"] += 1
                continue
            # someone else has the last word, and it is that the issue can be closed, with no condition
            said = sentence(last["body"], CLOSABLE)
            if last["who"] != rep and said and not CONDITION.search(said) and not CAVEAT.search(last["body"]):
                flags[i["number"]] = {"s": "close", "by": last["who"], "at": last["at"][:10], "why": "said", "n": 1,
                                      "q": said}
                tally["close: said"] += 1
                continue
        asks = [c for c in cs if c["who"] != rep and ASK.search(c["body"])]
        if not asks:
            continue
        a = asks[-1]
        if (now - when(a["at"])).days <= 14 or any(c["at"] > a["at"] for c in cs):
            continue
        if HAS_FILE.search(i["body"] + " ".join(c["body"] for c in cs if c["who"] == rep)):
            continue
        if i["comments"]["totalCount"] > 30:
            continue
        flags[i["number"]] = {"s": "waiting", "by": a["who"], "at": a["at"][:10], "n": 1,
                              "q": "asked %d days ago for the design or steps; no reply" % (now - when(a["at"])).days}
        tally["waiting"] += 1
    out = {"comments_up_to": fetched, "flags": {str(k): flags[k] for k in sorted(flags)}}
    with open(os.path.join(ROOT, "data", "flags.json"), "w", encoding="utf-8") as f:
        json.dump(out, f, ensure_ascii=False, indent=0)
    print(dict(tally))


if __name__ == "__main__":
    main()
