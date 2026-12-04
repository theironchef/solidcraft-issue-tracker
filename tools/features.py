"""Read data/bodies.json (tools/bodies.py) and write data/features.json: a few facts per open issue, no issue text.

usage: python tools/features.py

Per issue (only the keys that apply):
  kind    "app"   - filed from the app's own report form ("## Actual behavior" ... "## Environment")
          "crash" - filed by the app after a session ended without a clean exit, or after a panic
  v       [major, minor, patch]: the SolidCraft version the report was filed on
  err     the command error the app recorded, reduced to its shape (names, numbers and addresses taken out), so that
          two reports of the same refusal get the same text
  design  true when the error is one the app raises on purpose and explains ("not supported yet", "invalid input" ...)
  empty   true for an app report with no recorded error, no steps and no attached file
  blind   true for a crash report with no replay and no backtrace
  merged  pull requests on the default branch that GitHub says closed this issue, yet it is open. Left out when
          the issue was reopened after the merge, or a later comment says it still happens.
"""
import json, os, re

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
DEFAULT_BRANCH = "main"
FILE = re.compile(r"user-attachments/files|\.zip\b|\.sc\b|\.solidcraft\b|\.step\b|\.stp\b|\.f3d\b|\.stl\b|\.dxf\b|gist\.github", re.I)
BY_DESIGN = re.compile(r"^(?:[^:]{1,40}: )?(?:the operation failed: )?(not supported yet|invalid input|invalid parameters)\b|"
                       r"\bnot supported yet\b|\bcannot be patterned or mirrored yet\b|\bmust be a straight curve\b|"
                       r"\bis too (wide|narrow) for a modelled\b|\bonly bodies with planes\b|\bno cylindrical face there\b", re.I)


STILL = re.compile(r"still (reproduc|fail|happen|refus|crash|broken|wrong|there|present)|not fixed|reopen", re.I)
BOTS = {"github-actions", "tangency-repo-manager"}


def section(body, name):
    m = re.search(r"^## " + re.escape(name) + r"\s*\n(.*?)(?=^## |\Z)", body, re.M | re.S)
    return m.group(1).strip() if m else ""


def version(*texts):
    for t in texts:
        m = re.search(r"SolidCraft (\d+)\.(\d+)\.(\d+)", t or "")
        if m:
            return [int(m.group(1)), int(m.group(2)), int(m.group(3))]
    return None


def shape(message):
    """The first line of a recorded error with everything particular to one design taken out."""
    s = message.strip().strip('"')
    s = re.split(r"\n|\n", s)[0]
    s = re.sub(r"^(body|feature|component|sketch) `[^`]*`: ", "", s)
    s = re.sub(r"^[^:]{0,40}[^\x00-\x7f][^:]{0,40}: ", "", s)          # a command name in another language
    s = re.sub(r"^[^:]{1,40}: (?=this face can't keep|the selected planar face)", "", s)
    s = re.sub(r"`[^`]*`", "`…`", s)
    s = re.sub(r'"[^"]*"', '"…"', s)
    s = re.sub(r"0x[0-9a-fA-F]+", "0x…", s)
    s = re.sub(r"\bM\d+(\.\d+)?(x\d+(\.\d+)?)?\b", "M…", s)
    s = re.sub(r"-?\d+(\.\d+)?(e-?\d+)?", "N", s)
    s = re.sub(r"\s+", " ", s).strip()
    return s[:150]


def main():
    src = json.load(open(os.path.join(ROOT, "data", "bodies.json"), encoding="utf-8"))
    titles = {str(i["n"]): i["t"] for i in json.load(open(os.path.join(ROOT, "data", "issues.json"), encoding="utf-8"))["issues"]}
    out = {}
    for n, b in src["issues"].items():
        if n not in titles:
            continue
        body, title, f = b["body"], titles[n], {}
        crash = title.startswith("Crash:")
        app = "## Actual behavior" in body and "## Environment" in body
        if crash:
            f["kind"] = "crash"
            if "holds no replay" in body and not section(body, "Backtrace"):
                f["blind"] = True
        elif app:
            f["kind"] = "app"
            ctx = section(body, "Operation context").split("\n\nA failed preview")[0].split("\n\nThe screenshot")[0].strip()
            no_error = not ctx or ctx.startswith("No command error was recorded")
            if not no_error:
                f["err"] = shape(ctx)
                if BY_DESIGN.search(f["err"]):
                    f["design"] = True
            steps = section(body, "Reproduction").strip().lower()
            if no_error and steps in ("", "not provided", "-", "n/a", "none") and not FILE.search(body):
                f["empty"] = True
        if crash or app:
            v = version(section(body, "Environment"), title, body)
            if v:
                f["v"] = v
        merged = [p for p in b["prs"] if p[1] == "MERGED" and p[3] == DEFAULT_BRANCH]
        if merged and not any(p[1] == "OPEN" for p in b["prs"]):
            at = max(p[2] for p in merged)
            undone = (b.get("reopened") or "") > at or any(
                who not in BOTS and when > at and STILL.search(text) for who, when, text in b.get("last_comments", []))
            if not undone:
                f["merged"] = [p[0] for p in merged]
        if f:
            out[n] = f
    with open(os.path.join(ROOT, "data", "features.json"), "w", encoding="utf-8") as fh:
        json.dump({"bodies_fetched": src["fetched"], "features": out}, fh, ensure_ascii=False, separators=(",", ":"))
    import collections
    c = collections.Counter()
    for f in out.values():
        for k in f:
            c[k if k != "kind" else f[k]] += 1
    print(len(out), "issues with features;", dict(c))


if __name__ == "__main__":
    main()
