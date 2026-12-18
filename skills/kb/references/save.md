# Writing to the notes

Triggered by "kbsave", "запиши в kb", "задокументируй это", or the end of a task
worth remembering. `SKILL.md` has the tool contract; everything else is here.

## The procedure

Follow it. The steps below are fixed; the prose after them is *why*, read only
when a step is genuinely ambiguous.

```
1. kb streams                     which directories this session worked in
2. ls -d <dir>/kb                 per directory — does it have notes yet
3. no kb   → kb add … in that directory, creating it
   has kb  → kb status, then append or new file
4. write the body
5. rg -in "<subject>" <dir>/kb     what the OLDER notes say about it
6. kb sync && kb check && kb verify   in every stream written to
7. could someone WORK from this, or only understand it?
```

## Step 5 — the note you did not open is the one that lies

A note is written true and goes false when the world moves. Writing today's fact
somewhere new does not retract yesterday's claim about it, and nothing in the
tool can: `check` compares notes with each other — the index, front matter,
links, dates, secrets — never a sentence with the world.

The real case: tests were added, a note describing them was written, the `state`
was updated, and a third note kept saying "there are no tests — see the state".
That note is the one the index recommends for "I am about to change this",
so the stale line went straight to the reader who would act on it.

**Grep the subject of what you just changed, across the whole kb, before
`check`.** One command, a handful of lines to read:

```
rg -in "test" /srv/api/kb           # the thing whose truth just changed
```

No `-r`: rg recurses by default, and in rg `-r` is `--replace` — `rg -rin`
prints "in" in place of every match and still exits 0. Where only grep exists,
`grep -rin` is the same search.

Read the hits and correct the ones that are now wrong. A claim of ABSENCE is the
one that rots fastest — "there is no X", "nothing does Y", "not decided yet" —
because adding X is exactly the work that makes it false.

Do not try to automate the judgement: an absence-phrase check was measured over
34 real notes and fired 20 times, of which effectively none were stale prose —
they were ordinary facts about infrastructure ("no HTTPRoute at all", "absent
from DNS"). At that ratio the report is ignored within days, which is why this is
a step for the writer and not a rule in `check`.

## Step 7 — understanding is not enough

Notes drift towards *why* and away from *where*. Everyone writing them already
knows the layout, so the layout never gets written; six months later that is the
one thing missing. An outside reader put it exactly: enough to understand and
decide, not enough to change anything.

Ask it about a stranger, not about yourself, and answer with the subject in
hand:

- **where does the work happen** — which file, host, console, directory; and for
  anything over a few hundred lines, *where in it*
- **what would they run** to see the current state, and what says it is right.
  **Assume it will be run.** An assistant told to brief and not to act read a
  note's check block and executed it anyway — harmless there, because the
  commands only read. So the block holds read-only commands and nothing else:
  anything that applies, deletes, deploys or migrates is *described* in prose
  and never written as a line someone can lift and run
- **what breaks silently** — the invariant nobody would guess from reading

If an answer is missing, either write it now or **name it in the report as
missing**. Not naming it is the failure: notes that quietly cover half the
question read as complete, and the reader finds out only when the work stops.

Some of these live elsewhere and should stay there — a README, a changelog, a
runbook. Then the note names the path. A pointer is an answer; silence is not.

**Never conclude "nothing to save" before step 2.** "Nothing new", "nothing
changed since last time", "already saved above" are one judgement made from
memory, and memory does not know a note was deleted an hour ago. A directory
with no `kb/` and a session that did work has nothing written down anywhere —
the opposite of nothing to save.

Your own earlier output being gone is a fact to act on, **not a phenomenon to
explain**. Write the note again and say it was missing. Do not theorise about
what removed it, and never offer a guess as a pattern — "it keeps happening",
"something cleans these up between turns" are claims about the machine, and
they are made in the one place where checking is nobody's job. Files go missing
because people delete them.

Step 2 is two `ls` in the stream's own directory. **Not a search.** No `find /`,
no looking through `/tmp`, no chasing a copy someone left behind: a note outside
this stream's `kb/` is not this stream's record, wherever it sits.

Genuinely nothing durable — no findings, no decisions, no traps — after step 2:
say `Nothing durable for kb.` and create nothing.

## The seven kinds

Does a newer file **replace** this one, is it **edited in place**, or is it
**only appended to**?

| kind | holds | ages by |
|---|---|---|
| `charter` | why this stream exists, its boundaries, what is deliberately not done | edited in place |
| `state` | a snapshot on a date: what is done, what is open | superseded by a later date |
| `plan` | what is planned, in what order | superseded when executed |
| `decision` | a choice and **why**; alternatives rejected | never — `--supersedes` only |
| `reference` | how something works; durable | edited in place |
| `recipe` | traps and ready-to-run checks | edited in place |
| `history` | dated entries: what happened, in order | only appended to; each entry sealed |

`state` needs a date in its filename; `kb add state --kind state` adds today's.
Which one is current is **computed**, and earlier ones are marked rather than
deleted — each still describes its own date truthfully.

A `charter` is the one a snapshot cannot stand in for. A `state` says where the
work stands and a `plan` says what comes next; neither says what the work is
*for* or what it will not do, so a rejected direction gets proposed again by
whoever arrives next. There is one per kb — `add` refuses a second, because two
charters split the answer to "what is this for" with nothing to pick
between them. Wrong direction is reversed by a `decision` that says why, and
then the charter is edited to match.

A `decision` is never rewritten. Reversing one means a new `decision` that
supersedes it: the reasoning behind the old choice is usually what someone needs
six months later. `supersedes:` covers deletion too — name the deleted file
there and `check` reads a later mention of it as history, not a broken link.

That field is what marks both index rows: `decision ⤺ 01` on the replacing note,
`⤺ (reversed by 03)` on the replaced one. Leave it out and the two read as
equals, which is how someone acts on a reversed decision.

**`history`, not `reference`, when the text describes the past rather than how
things are now**: a fact that has been replaced, a snapshot or an executed plan
carried over from another kb, an event worth keeping in order. A `reference`
holds one current answer and is edited; a journal keeps every old answer with
its date. Each entry is `## YYYY-MM-DD — what happened`, appended at the end;
`kb sync` seals it with a hash. Never edit an old entry to bring it up to date
— write a new entry. A typo is the one edit allowed, and only with
`kb amend <file> <N>` afterwards, which `check` otherwise reports.

**Notes that came from another kb** carry `origin:` in their front matter. When
what you write today contradicts one of them, the rules by kind hold as for any
note: a newer `state` simply is the snapshot now; a `decision` that reverses an
imported one gets `supersedes:`; a `reference` or `recipe` holds one current
answer — edit it, and if the replaced fact is worth keeping, append it as a
journal entry with its date. `kb check` reports a pair of different origin
that may describe the same thing until one `supersedes:` the other or names it
in `distinct:`. Carrying notes over is its own procedure:
`references/import.md`.

## Rules for everything below

- **Run only the commands a step names.** Nothing extra, however informative it
  might be. `kb list` prints every notes directory on the machine; called during
  a save it buries the two or three the question is about under everything else.
  Whether a stream has a kb is `ls -d <dir>/kb`, per stream, and nothing wider.
- **Write titles and bodies in the language of the conversation**, not this
  file's and not the frame's. The frame — the `kb:begin` marker, the table
  header, the skeleton headings — is English, always, and is not yours to
  change: a Russian note under an English frame is the designed outcome, not a
  mismatch to fix. Older notes in another language stay as they are; asked to
  translate them, that is a translation job and nothing in kb does it.
- **No credentials.** Reference the mechanism (a secret in the cluster, an env
  var), never the value.
- **Nothing that lives elsewhere** — reference it by path or URL. A copy goes
  stale silently, a link does not. Documentation next to code included: it is
  kept beside the thing it describes and edited together with it.

## Step 1 — which work streams did this session touch?

A stream is a body of work with its own directory. A long session often has
several, and every other kb command answers for one directory — so reaching for
`kb status` first silently decides the session had one subject.

**Do not enumerate from memory.** Recall returns whatever is most recent and
reads as complete either way; after a compaction it provably is not, and nothing
from the inside tells the two apart. Ask the transcript:

```
kb streams                directories mentioned, commonest first
kb streams --sessions 3   when the work spans more than the current one
```

Its first line — `here:` — is the directory this session is standing in, taken
from the filesystem and not from the transcript. The rest is extraction: a
directory nobody typed the name of cannot appear, and the session's own is
regularly one of those.

It extracts **paths**, not prose — a tenth of the cost, and the question is
which directories anyway. No transcript found → it says so, and the list is
yours to give, with the fact that it came from memory said out loud.

Work with no directory — a web console, a mailbox rule, a remote host — leaves
nothing to extract. The tail of pathless messages is a hint, not a second list.

Better than any of this: **save at the boundary**, one stream at a time, while
the context is whole. Then there is never more than one.

- **One stream with a kb already** → write it. Do not turn a routine save into a
  questionnaire.
- **Several** → list and ask. Enumerating is your job; choosing is not.
- **No kb yet** → create it **where the session is running**, and say so in the
  report. `./kb` is the answer; the directory was chosen when the session was
  started there.

**`kb/` may already belong to the project.** It is an ordinary directory name —
source, a mount, a placeholder — so `kb add` refuses to scaffold into one it did
not make, empty or not, and prints the alternatives. That refusal is not a dead
end and not homework: the note is in front of you and one answer finishes it.

Put it as one question with the default first, then write immediately:

- **`./.kb`** — the second name kb searches, so every later command finds the
  notes with no `--dir` and nothing has to remember the choice. Re-run with
  `--dir .kb`
- **that directory is for the notes after all** — re-run with
  `KB_ALLOW_EXISTING=1`
- **the files in it are notes already** — `kb adopt`, which previews the rename
  and the front matter before writing

Any other name works and none of them are searched, so the answer is a stream
that needs `--dir` on every command forever. Do not offer one.

**A kb created this turn inside a git repository needs one question, once.** `kb`
prints `UNANSWERED: … nothing has been decided about it` when it scaffolds; left
alone, `git add -A` decides it, and nobody chose that. Put it to the human with
the harness's own prompt and do not decide it yourself — it governs whether
private working notes reach a shared remote:

- **committed** — the notes ship with the project, the team reads them.
  `kb share` records that; the commit itself is the human's.
- **this machine only** — `kb local` writes `.git/info/exclude`. Not
  `.gitignore`, which is itself committed and would impose the choice on everyone
  who clones.

**Run either command only after the human answered this question.** An answer
to a question about fields, a kind or a title is not this answer, and neither
is "go ahead" with the save. Never stage the notes with `git add -A` before it:
tracked notes without `kb share` are a `kb check` finding (exit 3), and the
finding is about you.

The same finding on an existing kb — `is tracked by git and nobody recorded
that it should be` — is the same question, asked late. Put it to the human with
both ways out as `check` prints them; do not pick `kb share` because it is the
one that makes the exit code 0. If the answer is "this machine only", run the
printed `git rm` as printed: it names `AGENTS.md` and `CLAUDE.md` too when git
tracks them, and shortening it to the notes leaves the pointer committed.

Never asked again once answered: the answer is recorded as `git=committed` or
`git=local` in the marker line of the index, and `kb status` shows it.

Do not deliberate about this. The subject of the work does not decide where its
notes live — the working directory does, and reasoning past that is how notes
end up somewhere nobody will look. `kb` will not create one outside cwd anyway.

The one case that needs a question: **cwd itself is refused** — `$HOME`, a
directory on `PATH`, a system root. Then there is genuinely nowhere, and the
human picks. Name what you would use and wait.

Use the harness's own multiple-choice prompt where there is one (`AskUserQuestion`
with `multiSelect` in Claude Code), otherwise a numbered list. **One line per
stream** — what came out of it, and whether its kb exists:

```
1. ~/work/alpha   two problems traced and fixed    → kb/ exists
2. ~/work/beta    a procedure worked out end to end → kb/ (new)
3. the workshop   no directory of its own           → no home yet
```

Do not argue the case for each — a paragraph per stream turns a two-second
choice into a wall of text. Save the reasoning for whichever they pick.

A stream may be skipped; it may not vanish unmentioned. **"It is in the git
history" is the excuse to distrust most** — a log says what changed, not *what
do I need*. Reasoning worth finding later belongs in a `decision`, with the
commit named as a pointer.

## Inside step 3 — append, or a new file

`kb status` first, to see what exists.

**Append** when the fact is one more instance of what a file already covers —
another trap in a `recipe`, another component in a `reference`. Edit it, bump
`updated:`, `kb sync`.

**New file** when any of these holds:

- it answers a different question than every existing file — literally what the
  index column asks: *what do I need?*
- it is a `state` or a `decision`; those are points in time, never appended to
- the obvious host would end up covering two `kind`s at once

**Splitting** — never by size alone; a long coherent `reference` is a good file.
The criterion is mixed kinds. Judge from the heading map, do not read the file:

```
kb outline <file>     sections with weights; no argument = every file over 400 lines
```

Cut only where one part describes **how things are** and another **what to do**,
or a `recipe` has grown inside a `state`. Every section answering the same
question → leave it, however long, and say so.

## Inside step 3 — the title is the index row

`--title` becomes the index row, and that column answers **"what do I need?"**,
not "what is this called":

```
good   what is done and what is still open right now
good   traps and ready-to-run verification commands
bad    State as of 2026-08-05      (repeats the filename)
bad    <component name>            (a noun, answers nothing)
```

## Step 4 — write the body

**Have the body ready and pass it in one call: `kb add … --body-file <path>`,
or `--body-file -` with the text on stdin.** The note is written once, with its
front matter. Creating it empty and then overwriting it whole is two tool calls,
and in a long session a tool call costs the whole context again — measured on
one save: sixteen calls against a context of about 105 000 tokens, against
roughly 800 tokens for the longest section of this file. Shortening prose is not
where the cost is.

**Which of the two, and this is not a matter of taste.** `-` means stdin, and
stdin means a heredoc, which stacks three layers of quoting: the shell's, the
heredoc's, and whatever the text itself contains. Measured on one day: a closing
fence inside a literal, a `$` expanded because the heredoc was unquoted, and
`'"'"'` artefacts while passing a program through — three corrupted bodies, none
of which announced itself. A note is read for years; a mangled line in it is
never noticed again.

So: **anything with a backtick, a `$`, a quote or a fenced block goes to a file
first** — write it with the editing tool, where no shell is involved, then
`kb add --body-file /tmp/<slug>.md`. That is one extra call and no quoting at
all. Keep `-` for a body that is plain prose. Notes about code almost never are.

It also removes a trap that had to be warned about instead: a file a command has
just created exists, has never been read, and looks new — and a `Write` over it
is refused after the whole body has been sent.

`--body-file` skips the section skeleton, so the headings are yours to write.
Without it `kb add` creates the file with front matter, an `# H1` and **headings
for the kind you chose** — fill them, or delete the ones that do not apply.
Deleting is a decision and fine; leaving one unanswered is not, and `check` says
so.

The headings exist because `kind` used to say only when a note expires, never
what belongs in it. The body then filled with whatever was freshest, which is
always the reasoning and never the location — a `decision` with no "when to
revisit", a `reference` with no "where it lives". The writer knows those, which
is exactly why they went unwritten.

Lead with the concrete subject. Written text, not a transcript.

**A note about code or configuration lists what it describes:
`kb add … --sources <paths>`**, or a `sources:` line in the front matter of a
note you edit. `verify` then names this note, and only this one, when one of
those files changes after it — instead of "the work went on, read what
changed". A note with no `sources:` is never checked this way. Skip it only for
a note that describes nothing on disk: a decision about direction, a state of
a remote system.

**`brief` prints `# sources: N note(s) cite files and list none`** when older
notes have no field. In the same save, add `sources:` to each one it names:
`kb verify` lists every path each one cites — keep the ones the note actually
describes, drop the ones it only mentions. A note whose paths are only
examples gets `sources: none`.

**A path marked `(changed after the note)` is read first.** Adding the field
rewrites the note, and from then on that change looks older than the note: the
one moment it can be caught is before the edit. Read the source against the
note, correct the note if it is wrong, then add the field.

**Run a command before writing a claim about the system** — now, not from memory
of a run earlier in the session. `check` and `verify` cannot help: they prove the
notes agree with each other, never that a sentence about the world is true, and a
false note is read with the same confidence as the rest. Two to watch:

- a match found inside a quotation, a comment or an example reads as a fact
  about the thing itself — look at where the match actually sits
- an assertion that happens to be true is still unverified; next time it is not

Not checkable from here — a live cluster, another host, a stopped service? **Say
so in the note.** "Probably X, not verifiable from this machine" is durable; a
confident X is a trap.

**A number a command can print goes stale the next time it runs. Write the
command beside it.** A version, a file count, a replica count, a line count: the
value was true when it was typed and nothing will ever tell the reader it is not.
One written into a note was wrong twenty minutes later and went on reading as
current for as long as anyone would believe it; the command that prints it is
right every time it runs. Name the value if the moment matters — a snapshot is
entitled to say what was true on its date — but name the command in the same
breath, and never in a title, which is what the index shows to someone who opens
nothing.

**Naming the command is not enough where the note says what to expect from it.**
"Run this, expect 62 tests" invalidates itself on the next test written, and it
is read as the current count by whoever ran the command and got 65 — the one
place a reader is looking at the number and the claim together. Describe the
shape of a good result, not its size: `OK`, `clean`, `no drift`, an empty
output. That sentence stays true through every change; a count survives one.

**A `decision` needs one step more: search for an existing answer first.**
Another tool or project may have solved it already. A decision justified by "this
is impossible" is worth exactly what the search behind it was worth.

## Step 6 — finish with `kb check` and `kb verify`, always

Both, in every stream this save wrote to, and read each output whole. Piping
one through `grep` to see the part you expect is how the rest goes unread:
measured on a save that filtered `verify` down to its dead paths and ran only
`check` in the other streams — a stale `Обновлён` line in one overview passed,
and turned up in the next session's `kb brief`, in another assistant.

Exit 3 from `check` means act in the same turn:

| What `check` or `verify` reported | What to do |
|---|---|
| stale index table | `kb sync` |
| links a missing file | fix the link or restore the file |
| no front matter / unknown kind | add the front matter |
| `updated` is not a date | correct it — a non-date can win the current-snapshot contest |
| whitespace in a filename | rename with hyphens; links to it cannot be verified |
| `*.bak.*` left over | check them against the originals, then propose deleting |
| overview still has its placeholder | write the paragraph — `restore` reads it as what the stream is |
| notes but no `state` | `kb add state --kind state` — `restore` takes "the situation now" from it |
| `verify`: notes older than what they describe | read the source, correct the note or confirm it; re-saving the note clears the line — for a note git tracks, only once that save is committed |
| `verify` hint: notes that cite files and list no `sources:` | add the field as the section above says; it never sets the exit code, so look for it |
| **file over the size threshold** | `kb outline` → judge by kind-mixing → propose a seam OR say "no seam, leaving it" |

Never stay silent about size and never defer it; never split silently either —
propose the seam, the decision is the human's.

**Exit 4 is different: a credential was found.** Do not quietly edit the file. If
the notes are versioned the value is already in history, and a silent fix hides
that from whoever has to rotate it. Say what was found and where, and what the
scan covered — a short generic password in a sentence is caught by nothing.
Never write a sample credential into a note to test the scan: a correctly
formatted key is a real finding to every tool that later touches the repository,
fake or not.

## Offer `kb route` when the notes are new, or when nothing points at them

Everything in this file assumes someone will run `kb brief`. Nobody who does not
already know the notes exist ever does — so a kb with no pointer from the project
root is invisible to the next fresh session, to a different assistant, and to a
new person.

```
kb route      AGENTS.md at the project root + a one-line CLAUDE.md importing it
```

**Run it without asking when the kb was created this turn and the project root
has no `AGENTS.md`.** `kb add` says so in its own output when it scaffolds, so
the condition arrives with the command you already ran. Both files are new in
that case, nothing of anyone's is touched, and a kb whose first session ends with
no pointer to it is one the next session walks past. Say in the report that you
wrote them.

**Otherwise offer it, one line, and wait.** An `AGENTS.md` that already exists
belongs to someone, and what happens next is a conversation rather than a write:
without `kb:begin`/`kb:end` markers `route` refuses outright rather than
rewriting the file, and an existing `CLAUDE.md` is never edited at all — it
prints the `@AGENTS.md` line to add. Both are reports to relay.

**`route` and `sync` print a `⚠` line per condition that is wrong about the
entry point, and name `references/entry-point.md` beside them. Saw one — read
that file and fix what it lists, in the same turn.** Empty `kb:fill` slots are
there too: the save half fills them from the session, it does not hand them back.

No `⚠` line means there is nothing wrong with the entry point, and that page
costs a quarter of this one — do not open it on spec.

## What `kb verify` reports, and what to do with it

`check` proves internal consistency, not truth. The restore half also runs
`verify`, but only in the stream it opens and only in the next session — a save
that left something stale hands it to whoever comes next, in whatever assistant.

```
kb verify     vanished paths, notes past their re-check age, an overview date
              older than the newest note, the entry point, notes older than
              their sources; exit 3 = look. After the verdict, a hint about
              notes without `sources:` that never sets the exit code
```

It reports **suspicions** — a flagged path may live in a container or on another
host. Two rules learned the hard way:

- **Confirm the replacement exists before rewriting a path.** A breadcrumb left
  by a human can itself be wrong. Check first, in a step separate from the edit.
- **`verify` only sees paths in backticks** — one inside a fenced block slips
  through, so grep for the old string too when fixing one.

## Never

- **Keep a diary.** A `state` is a snapshot, not "what we did on Tuesday".
- **Let a stream vanish.** Skipping is a decision; announce it.

## Report

Counts and paths, not content — one line per stream, **including skipped ones**.
Without those the reader cannot tell whether a subject was considered and
rejected, or never noticed:

```
kb: ~/work/alpha   +1 decision (04-why-x.md), edited 03-traps.md, synced
kb: ~/work/beta    nothing written — no kb yet, your call
kb: the workshop   skipped, nothing durable
```
