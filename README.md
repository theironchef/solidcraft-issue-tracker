# SolidCraft issue tracker

A one-page view of every **open** issue on
[tangency-labs/solidcraft](https://github.com/tangency-labs/solidcraft): one
square per issue, oldest first, coloured by a status that is kept in this
repository, with the issues sorted into groups that can be cleared together,
easiest first.

**Page: https://theironchef.github.io/solidcraft-issue-tracker/**

This is not run by the SolidCraft maintainers, and nothing here posts to the
SolidCraft repository. It only reads public issues, comments and pull requests.

## What the page shows

- **The grid.** Each square is one open issue. Hover for its number, title and
  status; click to open it on GitHub. The chips above the grid filter it.
  A dot on a square means an open pull request names the issue; a dot in a
  frame means a pull request that closes it is labelled `ready to merge`.
- **Groups to clear together.** Every open issue is placed in exactly one
  group. The groups are listed easiest first, in five tiers (below). "Show in
  grid" highlights a group.
- **Pull requests ready to merge.** Every open pull request carrying the
  `ready to merge` label, with the open issues it closes. Below it, a folded
  list of every open issue that has an open pull request, with each pull
  request's state (draft, in review, ready to merge) and its checks.
- **Look into closing.** Issues that already have their answer on GitHub: a
  recheck by someone other than the reporter that says it no longer happens,
  the reporter's own word that it works now, a comment naming it a duplicate or
  saying it can be closed, or a merged pull request that closes it.
- **Waiting on the reporter.** Issues with no design file and no script, where
  someone asked for one more than 14 days ago and the reporter has not answered.
- **Reports with the same recorded error.** The error messages that three or
  more open app reports share once names and numbers are taken out.
- **Rechecked, still open.** Issues that were rerun recently and still fail, or
  are only partly fixed. These need a fix, not another recheck.

## The tiers

1. **Already done: merge or close.** A fix labelled ready to merge; a fix
   already merged; reported fixed in a comment; called a duplicate; labelled
   `needs-info`; waiting on the reporter for over 14 days.
2. **One decision clears the whole group.** Crash reports with no replay and
   no backtrace; crash reports from builds before 0.40; app reports with no
   error, no steps and no file; app reports filed on a build before 0.40;
   questions; feature requests.
3. **One pass per cluster.** Explained refusals (one known limit, reported many
   times); the same error message on three or more reports; other modelling
   bugs from before the new kernel; other "operation failed" reports.
4. **One at a time.** Fixes waiting for review; stale claims; issues a
   maintainer reopened as runnable; reports titled only "unexpected result";
   other old bugs; quiet issues; unanswered issues.
5. **Not for clearing.** Rechecked and still failing; draft pull requests;
   active claims; the maintainers' own items; everything else.

An issue goes to the first rule it meets. The rules, their order, the texts and
the dates are at the top of `tools/build_site.py` (`GROUPS` and `group_of`).
0.40 matters because it is the first release on the new kernel
([#11351](https://github.com/tangency-labs/solidcraft/pull/11351)).

## Issues a maintainer reopened

`tools/reopened.py` records, for every open issue that was closed before, who
closed it, who reopened it and what the person who reopened it wrote that day.
A maintainer's reopening outranks any earlier comment:

- A "look into closing" or "waiting" flag older than the reopening is dropped.
- Where the maintainer's reason is that the steps are enough, that a design is
  attached, or that it needs a closer look, the issue goes to "Reopened by a
  maintainer: can be rerun as it is" until someone posts a newer rerun.
- Where the reason is that it is a feature request, it counts with the feature
  requests.

## Statuses

| Status | Meaning |
|---|---|
| `open` | Nothing flagged. |
| `close` | Look into closing. |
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

`status` is one of the four values above. `note` is shown in the page's tables
and tooltip for any status other than `open`.

## Refreshing

Needs Python 3 and the [GitHub CLI](https://cli.github.com/), signed in
(`gh auth status`).

```
python tools/fetch.py       # open issues                         -> data/issues.json
python tools/prs.py         # open pull requests and their issues -> data/prs.json
python tools/bodies.py      # issue text                          -> data/bodies.json   (not committed)
python tools/features.py    # facts read from the issue text      -> data/features.json
python tools/comments.py    # comments on rechecked, triaged and "can be closed" issues -> data/comments.json (not committed)
python tools/reopened.py    # who closed and reopened each issue  -> data/reopened.json
python tools/classify.py    # flags from the comments             -> data/flags.json
python tools/build_site.py  # the page                            -> docs/index.html
```

Commit `data/` and `docs/` and push; GitHub Pages serves `docs/` from `main`.
The whole refresh takes about ten minutes; the scripts pause between requests
to stay under GitHub's rate limits.

## What is read from an issue's text

`tools/features.py` keeps a few facts per issue and none of the text:

- whether the app filed it (its report form, or a crash report), and the
  SolidCraft version named in the report;
- the command error the app recorded, reduced to its shape, and whether it is
  a refusal the app explains on purpose;
- whether an app report has no error, no steps and no attached file;
- whether a crash report has no replay and no backtrace;
- pull requests merged into `main` that GitHub records as closing the issue.

## Pull requests

`tools/prs.py` ties a pull request to an issue in two ways: **closes** is
GitHub's own closing reference (Fixes / Closes / Resolves #N), and **refers to**
is a description that says Refs / Part of / Towards / Related to / Addresses #N.
Only a closing pull request moves an issue into a pull-request group, because
merging a referring one leaves the issue open.

A pull request is **ready to merge** when it carries the `ready to merge` label,
**in review** when it is out of draft without that label, and a **draft**
otherwise.

## Limits

- For a report filed before 0.40, any comment by someone else that ran it on
  0.40 or later counts as a recheck, so those reports are not listed as untouched.
- The flags are pattern matches on comment text. "Look into closing" means
  *read the comment*, not *close without reading*.
- Only comments on issues that mention a recheck, a triage, a duplicate or a
  close are fetched, so an issue settled in other words is not flagged.
- The groups are rules of thumb. Whether to close a group is the maintainers'
  decision; the page only shows what the issues in it have in common.
- The page is a snapshot. The fetch time is printed under the title.
