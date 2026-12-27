# kb — merging one knowledge base into another

**Work moves.** A task starts in one directory, a related one runs in a second,
and then both continue in a third. Each left a `kb/` behind. The knowledge in
them is needed where the work is now, **without a tie to the old place**. The
new kb has to keep working even if the old directory is deleted.

`kb import` does this in two steps, like `terraform plan -out` and `apply`:

1. `--plan` reads both knowledge bases, writes the whole plan to a file and
   prints a short summary. Nothing in either kb changes.
2. `--apply <plan file>` carries out exactly that file and refuses if either kb
   changed in between.

The source is only read, both times.

Available since 5.6.0.

---

## What you get

Take a source `/srv/alpha/kb` with references, decisions, seven snapshots and
an executed plan, imported into `/srv/gamma/kb`:

| In the source | In the target after the import |
|---|---|
| `reference`, `recipe`, `decision`, `charter` | a copy under the next free number, with `origin: /srv/alpha/<file>, <date>` in its front matter |
| `state` (each snapshot), executed `plan` | a verbatim entry in **one new `history` note**: `## <date> — <title>`, its `origin:`, the text unchanged |
| links between imported notes: `NN-….md`, `./NN-….md`, `kb/NN-….md` | rewritten to the new numbers — in text, in code blocks and in `supersedes:` |
| a link to a note that went to the journal | points to the journal note |
| a link to a note an earlier import brought | points to its copy in the target |
| open work of the current snapshot, an unfinished plan | your choice: into a handover `plan` in the target, or into the journal only |
| a target note replaced by an imported one | its text kept as a journal entry; links to it in other target notes and in the overview now point to the new note |

And what you do not get:

- **No link back.** After the import, `/srv/alpha` appears in the target only in
  `origin:` lines, inside verbatim journal entries, in open work you carried
  into the handover and where you answered a `path` conflict with `keep`. No
  check and no command reads the old place.
- **No `state` from the source.** A copied snapshot would compete with the
  target's own for "current". The snapshots become journal entries; the
  target's current snapshot stays current.
- **No silent duplicates.** When an imported `reference` or `recipe` may
  describe what a target note already does, `kb check` reports the pair until
  you keep one or mark them as different.

The journal is a `history` note: each entry carries a hash of its text, and
`kb check` reports an entry that was changed afterwards. See "The seven kinds"
in the [manual](kb.en.md).

---

## How to use it

### With an assistant

From the target's directory:

```
import the notes from /srv/alpha
```

or `/kb import`, or «перенеси знания из /srv/alpha». The assistant follows
`references/import.md` of the skill:

1. runs `kb import /srv/alpha --plan` and reads the plan file;
2. sets the fate of each note by its kind;
3. asks you each conflict in a choice dialog, up to four at a time, with the
   note and the detail in the question;
4. shows the summary and asks one question — apply, show the plan file, or
   change something;
5. only on "apply": `kb import --apply <file>`, then `kb check`;
6. resolves what `check` reports and writes one `decision` on top of the
   journal: what came over and why it matters here.

Nothing is applied before your "apply".

### From a terminal

```bash
cd /srv/gamma
kb import /srv/alpha --plan
```

```
plan: /tmp/kb-import-alpha-3f1c09ab.plan
  from /srv/alpha/kb
  into /srv/gamma/kb
  notes: 18 import, 10 history, 0 skip
  conflicts: 3 (overlap 1, path 1, open 1)
    [1] overlap in 23-traps.md: may describe the same as 06-recipes.md in the …
    [2] path in 24-facts.md: /srv/alpha/web
    [3] open in 33-state-2026-08-26.md: switch the gateway off
  next: set the fates and answer each `choice:` in the file, then `kb import --apply /tmp/kb-import-alpha-3f1c09ab.plan`
```

The source may be a project directory with a `kb/` or `.kb/` inside, or the
notes directory itself. A flat kb, where the notes sit in the project
directory, works too. The target is the kb of the current directory, or the one
given with `--into`.

Open the plan file. It has one line per note:

```
01-pipeline.md  import
12-state-2026-08-03.md  history
19-old-idea.md  skip
```

Change a fate by editing the line: `import`, `history` or `skip`. Then answer
each conflict block:

```
[conflict 2] path in 24-facts.md: «/srv/alpha/web»
  1 relocate — replace the path: write `relocate <new path>`
  2 keep — keep it as text, as history
  3 cut — remove the line that holds it
choice: ?
```

Write the number or the name after `choice:` — `choice: 2`, `choice: keep`,
`choice: relocate /srv/gamma/web`. Then:

```bash
kb import --apply /tmp/kb-import-alpha-3f1c09ab.plan
kb check
```

---

## The conflicts

| Kind | When | Choices |
|---|---|---|
| `link` | an imported note links a note you set to `skip` | `import` that note too; a snapshot or a plan goes to the journal · `unlink` — the link becomes its title · `skip` the note that links |
| `overlap` | an imported `reference`/`recipe` shares `sources:`, cited paths, or three or more title words longer than three letters with a target note | `distinct` — both stay · `target` — the target note is right, the imported one goes to the journal · `source` — the imported one is right, it gets `supersedes:`, the target note's text goes to the journal · `manual` — import both, merge by hand |
| `path` | an imported note names an absolute path inside the source project | `relocate <new path>` · `keep` as text · `cut` the line |
| `open` | an item under "Open" of the source's current snapshot, or a plan with no "Done" line | `carry` into the handover `plan` · `done` · `drop` |

A conflict the file does not hold yet — you set a note that others link to
`skip` — is found again at `--apply`. It is added to the end of the plan file
and the apply stops; answer it and run `--apply` again.

The line of the note comes first: if you set a note to `skip` or `history`
there, answers about that note are not used.

---

## When it refuses

Nothing is written in each of these cases.

| Message begins with | Why | What to do |
|---|---|---|
| `import refused … a credential in the source` (exit 4) | a note in the source looks like it holds a key or a password | remove it from the source and rotate it; then plan again |
| `… holds answers already` | `--plan` would overwrite a plan you have answered or edited | apply it, or delete the file to start over |
| `already imported into …` | you set a note to `import` that the target already holds (same `origin:`); `--plan` sets such notes to `skip` and counts them in the summary | leave it at `skip`; remove the old copy from the target first if a fresh copy is meant |
| `… changed since the plan was made` | a note in the source or the target changed after `--plan` | run `--plan` again; it keeps your old plan next to the new one, with the extension `.old` |
| `this plan is for …` | the plan was made for another kb | run it from that kb's directory |
| `… cannot read …` | a line before the conflicts is not `<file>  import`, `history` or `skip` | correct the line |
| `unknown fate` | the word after a file name is none of the three | use `import`, `history` or `skip` |
| `the plan's notes differ from the source` | a fate line was deleted, or names a note the source does not have | every note needs a line |
| `not valid UTF-8 in the source` | a note to be imported is in another encoding, and the copy would lose text | convert the note, or set it to `skip` |
| `… has no managed index block` | the target's overview lost its index markers | `kb adopt` or add the markers, then plan again |
| `N new conflict(s), added to the end of …` | an edited fate, or an answer that brings a note in or takes one out, created a conflict | answer it in the file, apply again |
| `unanswered or unknown choices` | a `choice: ?` is left, or a word that is not one of the options | answer it |
| `answers that contradict each other` | for example, one answer leaves a note out and another brings it back | change one answer in each listed pair |

---

## After the import

- `kb check` reports **`… may describe the same thing`** for each pair of
  different origin that is not resolved: merge the two into one and give it
  `supersedes:` on the other, or write `distinct: <other file>` into one of
  them if they really differ.
- `--apply` prints a **warning** for each `sources:` path that does not exist in
  the target. Correct those paths: the files may live elsewhere here.
- `links updated in: …` names the target notes whose links now point to an
  imported note. A target note that is not valid UTF-8 is not rewritten; a
  warning names it.
- The plan file you applied stays in the temp directory, with the time in its
  name and the extension `.applied`, so the answers can be looked up later.
- A second import into the same target — another old kb — is compared with
  everything the target holds, the first import included.

---

## Limits

- One source per run. Import the second one after the first is applied.
- The journal is always a **new** `history` note, one per source.
- `cut` removes the whole line that holds the path, not one sentence.
- Removing the last journal entry is not detected: nothing comes after it to
  notice the gap.
- kb carries notes only. Code and configuration the notes describe stay where
  they are; moving them is work in their repositories.
