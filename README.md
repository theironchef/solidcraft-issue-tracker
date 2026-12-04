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
- **Groups to clear together.** Every open issue is placed in exactly one
  group, and the groups are listed in the order that brings the open count down
  fastest (least work per issue first). "Show in grid" highlights a group.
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
python tools/comments.py    # comments on rechecked and triaged issues -> data/comments.json (not committed)
python tools/classify.py    # flags from the comments -> data/flags.json
python tools/build_site.py  # the page             -> docs/index.html
```

Commit `data/` and `docs/` and push; GitHub Pages serves `docs/` from `main`.

`comments.py` makes a few hundred API calls and pauses between them to stay
under GitHub's search rate limit; allow about ten minutes.

## How an issue gets its group

`tools/build_site.py` assigns each issue to the first rule it meets:

1. flagged `close` or `waiting`
2. labelled `needs-info`
3. flagged `rechecked`
4. filed by a maintainer
5. assigned or labelled `in progress` (quiet for 14 days or more, or active)
6. crash report from a build before 0.40
7. modelling bug opened before 12 November 2026 (0.40, the first release on the
   new kernel, [#11351](https://github.com/tangency-labs/solidcraft/pull/11351))
8. in-app "operation failed" report
9. report titled only "unexpected result"
10. feature request
11. other bug from before 0.40
12. no update for 30 days or more
13. no comments
14. everything else

The rules, the group texts and the dates are constants at the top of that file.

## Limits

- The flags are pattern matches on comment text. "Look into closing" means
  *read the recheck*, not *close without reading*.
- Only comments on issues that mention a recheck or a triage are fetched, so an
  issue rechecked in other words is not flagged.
- The page is a snapshot. The fetch time is printed under the title.
