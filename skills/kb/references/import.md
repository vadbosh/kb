# Carrying notes from one kb into another

Triggered by "перенеси знания из <kb>", "import the notes from …", "слей базы",
`/kb import`. The work moved to another stream and the old notes should come
along **without a tie to the old kb**: after the import the target works even
if the source is deleted. The source is only read.

`SKILL.md` has the tool contract. The spec behind this page is the project's
`kb/30-import-and-history.md`; you do not need it to follow the steps.

## The procedure

```
1. kb import <source> --plan          from the TARGET's directory; writes a plan file
2. read the plan file                 fates and conflicts; the summary is not enough
3. set the fates                      by the rules below; edit the file
4. ask the conflicts                  the harness's choice tool, up to 4 at a time
5. write the answers into the file    `choice: <number or name>`
6. one question: apply / show / change
7. kb import --apply <plan file>      exactly that file
8. kb check                           resolve what it reports, then check again
9. a `decision` on top of the journal the why, in a few lines
```

**Never run `--apply` without step 6.** The plan is the person's decision; the
file is where it is recorded, and an answer to a conflict question is not an
answer to "apply".

## Step 3 — the fates

Each note gets one line `<file>  import|history|skip`. The defaults: `state`
and `plan` → `history`, everything else → `import`. Change them by these rules:

| kind | rule |
|---|---|
| `state` | `history`. Each snapshot is true for its date; in the target it becomes a verbatim journal entry, never a `state` that would compete with the target's own |
| `plan` | executed → `history`; still open → `history` too, and its open work is a conflict (step 4) |
| `decision` | `import`. When the target has a decision on the same question, both stay; the later one gets `supersedes:` on the earlier |
| `reference`, `recipe` | `import`. When the target describes the same thing, it is an `overlap` conflict: one current answer stays, the displaced one goes to the journal |
| `charter` | `skip` when the target has its own; a stream has one direction |
| `history` | `import` |

`skip` is for a note that has no value in the target. A note other notes link
to cannot simply be skipped: `--apply` reports the link as a new conflict.

## Step 4 — the conflicts

Each block in the file looks like this:

```
[conflict 3] path in 24-facts.md: «/srv/alpha/web»
  1 relocate — replace the path: write `relocate <new path>`
  2 keep — keep it as text, as history
  3 cut — remove the line that holds it
choice: ?
```

| kind | what it means | how to decide |
|---|---|---|
| `link` | an imported note links one that is not imported | `import` it too (a `state` or `plan` goes to the journal), or `unlink` (the link becomes its title), or `skip` the linking note |
| `overlap` | an imported `reference`/`recipe` may describe what a target note does | `distinct` if they differ; `target` or `source` for the one that is right; `manual` to merge by hand — `check` holds the pair until then |
| `path` | an absolute path into the source project | `relocate` when the same thing lives in the target; `keep` as history; `cut` when the line is about the old place only |
| `open` | an item of the source's open work, or an unfinished plan | `carry` into the handover `plan`; `done` if already done; `drop` |

Ask them with the harness's choice tool (`AskUserQuestion` in Claude Code),
**up to four per dialog**, one question per conflict, the options as listed in
the file. Name the note and the detail in the question itself: the person sees
the dialog, not the file. You may propose an answer for the obvious ones —
mark it as recommended — but the person decides each one.

Write each answer into the file as `choice: <name>` (`relocate` takes the new
path after it).

## Step 6 — one question

Show the summary — fates by count, the conflicts with their answers — and ask
once with the choice tool: **apply** / **show the plan file** / **change
something**. Only "apply" leads to step 7.

## Step 7 — what `--apply` does

It refuses, writing nothing, when the source or the target changed since
`--plan` (make a new plan), when the plan is for another kb, when a choice is
missing, when two answers contradict each other (one leaves a note out, another
brings it back), and when an edited fate or an answer creates a conflict the
file does not hold — that one is appended to the file; ask it and apply again.

Otherwise: imported notes get the next free numbers, their links are
rewritten, and `origin: <source project>/<file>, <date>` is added. Snapshots,
executed plans and displaced texts become verbatim entries of one new
`history` note. Carried open work goes into a handover `plan`. `kb sync` runs
last.

## Step 8 — after the apply

`kb check` reports an `overlap` that is not yet resolved — a pair of notes of
different origin that may say the same thing. Resolve each: merge into one
note and give it `supersedes:` on the other, or write `distinct: <other>` on
one of them if they really differ. `apply` prints a warning for a `sources:`
path that does not exist in the target; correct those with `/kb save`.

## Step 9 — the decision on top

The journal keeps the old snapshots verbatim, which is the point, but nobody
reads a journal of thirty entries to learn why things are the way they are.
Write one `decision`: what was carried over, from where, and the three or four
facts from the journal that the target's work depends on. Link the journal by
its file name.

## Never

- Apply without the person's "apply".
- Edit the source kb to make the import easier — it is only read. A link that
  should not travel is a `link` conflict, answered in the plan.
- Rewrite a journal entry after the import. A correction is a new entry; a
  typo is `kb amend`, on the person's word.
