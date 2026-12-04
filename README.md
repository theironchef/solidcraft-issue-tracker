# SolidCraft issue tracker

A one-page view of every **open** issue on
[tangency-labs/solidcraft](https://github.com/tangency-labs/solidcraft): one
square per issue, oldest first, coloured by a status that is kept in this
repository.

**Page: https://theironchef.github.io/solidcraft-issue-tracker/**

This is not run by the SolidCraft maintainers, and nothing here posts to the
SolidCraft repository. It only reads public issues and comments.

## What the page shows

- **The grid.** Each square is one open issue. Hover for its number, title and
  status; click to open it on GitHub. The chips above the grid filter it.
  A dot on a square means an open pull request names the issue; a dot in a
  frame means a pull request that closes it is labelled `ready to merge`.
- **Groups to clear together.** Every open issue is placed in exactly one
  group, and the groups are listed in the order that brings the open count down
  fastest (least work per issue first). "Show in grid" highlights a group.
- **Pull requests ready to merge.** Every open pull request carrying the
  `ready to merge` label, with the open issues it closes. Below it, a folded
  list of every open issue that has an open pull request, with each pull
  request's state (draft, in review, ready to merge) and its checks.
- **Look into closing.** Issues where someone other than the reporter reran the
  report on a later build and wrote that it no longer happens, with no caveat
  and no later comment. The quote is that person's own sentence.
- **Waiting on the reporter.** Issues with no design file and no script, where
  someone asked for one more than 14 days ago and the reporter has not answered.
- **Rechecked, still open.** Issues that were rerun recently and still fail, or
  are only partly fixed. These need a fix, not another recheck.

## Statuses

| Status | Meaning |
|---|---|
| `open` | Nothing flagged. |
| `close` | Look into closing: rechecked as fixed. |
| `waiting` | Waiting on the reporter for more than 14 days. |
| `rechecked` | Rechecked on a recent build and still open for a reason. |

Statuses come from two places:

1. `data/flags.json`, written by `tools/classify.py` from the issue comments.
2. `data/marks.json`, edited by hand. A mark always wins over a flag.

### Marking an issue by hand

Add an entry to `data/marks.json`, keyed by issue number, then rebuild:

```json
{
  "11700": {"status": "open", "note": "The recheck asks the reporter to confirm; not a clear fixed."},
  "2046": {"status": "close", "note": "Reran the script on 0.54.0: exit 0."}
}
```

`status` is one of the four values above. `note` is shown in the page's tables and tooltip for any status other than `open`.

## Refreshing

Needs Python 3 and the [GitHub CLI](https://cli.github.com/),
signed in (`gh auth status`).

```
python tools/fetch.py       # open issues          -> data/issues.json
python tools/prs.py         # open pull requests and the issues they name -> data/prs.json
python tools/comments.py    # comments on rechecked and triaged issues -> data/comments.json (not committed)
python tools/classify.py    # flags from the comments -> data/flags.json
python tools/build_site.py  # the page             -> docs/index.html
```

Commit `data/` and `docs/` and push; GitHub Pages serves `docs/` from `main`.

`comments.py` makes a few hundred API calls and pauses between them to stay
under GitHub's search rate limit; allow about ten minutes.

## How an issue gets its group

`tools/build_site.py` assigns each issue to the first rule it meets:

1. an open pull request closes it (ready to merge, in review, or draft; the
   furthest-along one counts)
2. flagged `close` or `waiting`
3. labelled `needs-info`
4. flagged `rechecked`
5. filed by a maintainer
6. assigned or labelled `in progress` (quiet for 14 days or more, or active)
7. crash report from a build before 0.40
8. modelling bug opened before 12 November 2026 (0.40, the first release on the
   new kernel, [#11351](https://github.com/tangency-labs/solidcraft/pull/11351))
9. in-app "operation failed" report
10. report titled only "unexpected result"
11. feature request
12. other bug from before 0.40
13. no update for 30 days or more
14. no comments
15. everything else

## Pull requests

`tools/prs.py` ties a pull request to an issue in two ways: **closes** is
GitHub's own closing reference (Fixes / Closes / Resolves #N), and **refers to**
is a description that says Refs / Part of / Towards / Related to / Addresses #N.
Only a closing pull request moves an issue into a pull-request group, because
merging a referring one leaves the issue open.

A pull request is **ready to merge** when it carries the `ready to merge` label,
**in review** when it is out of draft without that label, and a **draft**
otherwise.

The rules, the group texts and the dates are constants at the top of that file.

## Limits

- The flags are pattern matches on comment text. "Look into closing" means
  *read the recheck*, not *close without reading*.
- Only comments on issues that mention a recheck or a triage are fetched, so an
  issue rechecked in other words is not flagged.
- The page is a snapshot. The fetch time is printed under the title.
