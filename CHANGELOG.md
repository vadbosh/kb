# Changelog

Versions are the `version:` field in `skills/kb/SKILL.md`, and each is tagged at
the commit that introduced it. Breaking means a command that used to work now
refuses.

Releasing, in one commit: bump `version:`, add the section here, commit, then
`./release.sh tag` and `git push --tags origin`. The tag carries this file's
section for that version, so `git tag -n99 v4.1.0` answers "what changed"
without leaving git.

A tag is not edited afterwards: `git tag -f` recreates it, and for one already
pushed that means a force-push while anyone who fetched keeps the old. Anything
that needs correcting later belongs here, where it can be.

`./release.sh check` verifies the three agree — the field that ships, the section
a reader looks at, and the tag `git checkout` needs. They drift independently,
and a release where they disagree is worse than an untagged one: each source
looks authoritative, and nothing says which is right.

## Unreleased

- **`kb verify` no longer stops without a word.** When git left before it had
  read its input, the signal meant for `kb brief | head` killed kb: no output,
  exit 141. It happened by timing, mostly outside a git repository on a busy
  machine. Since 5.3.4. `kb brief | head` still ends quietly.

## 5.6.2

Fixes for `kb import`, found by a review of 5.6.0 and 5.6.1. In the first two
cases `--apply` reported success and did not do what the plan said.

- **The answers `import` and `skip` on a `link` conflict, and `target` on an
  `overlap`, are carried out.** They were ignored: the linked note was not
  brought, or the note to leave out was imported anyway.
- **`relocate` and `cut` work when punctuation touches the path**, as in
  `/srv/alpha/web.` or `**/srv/alpha/web**`. The old path stayed in the note.
- Two source notes may replace the same target note. This crashed after the
  notes were written.
- A backslash in a title or in a new path is kept as text.
- Links written as `./01-b.md` and `kb/01-b.md` are rewritten too.
- A target note whose links are updated keeps its line endings and its time,
  and is named in the output. The overview is updated as well. A note that is
  not valid UTF-8 is left alone with a warning; in the source it is a refusal.
- An applied plan is renamed to `….applied` and no longer blocks the next
  `--plan`. Edited fates are protected like answers. An edited plan that is out
  of date is kept as `.old`.
- A new note may link one that an earlier import brought: the link goes to its
  copy in the target.
- Answers that contradict each other are refused, whatever their order.
- A snapshot or a plan brought in by a `link` answer goes to the journal, so it
  never becomes the target's current snapshot.

**If you imported with 5.6.0 or 5.6.1**, check the target. The source was never
changed, so everything can be repaired.

1. The old plan holds your answers: `kb-import-<project>-*.plan` in the temp
   directory. If it is still there, compare it with the target first. A new
   `--plan` renames it to `.old`.
2. A note you answered `import` for on a `link` conflict may be missing. Run
   `--plan` and `--apply` again with 5.6.2: it brings only what is missing. Then
   correct the link in the note that was imported earlier. `kb check` finds
   such links only when they are in backticks or parentheses.
3. A note you answered `skip` for on a `link` conflict may be there. Delete it
   and run `kb sync`.
4. A note you answered `target` for may be there as an ordinary note. `kb check`
   says it `may describe the same thing` as yours. Delete it, run `kb sync` and
   import again with the same answer: its text then goes to the journal.
5. A path you answered `relocate` or `cut` for may still be there. Search with
   `rg -n '<old project path>' kb`. Hits in `origin:` lines, in journals, in the
   handover and in paths you chose to keep are expected.
6. Text in another encoding may have been lost. Search with
   `rg -n '\x{FFFD}' kb` and copy the lost words from the source.

## 5.6.1

- **`./install.sh` keeps an existing copy of `kb` on `PATH` current.** The copy
  was written only with `--with-path`, so one placed once was never refreshed:
  on one machine it ran the 5 October version while the skill was at
  18 December. Now every install refreshes it when it is kb's own file. A
  symlink and another program named `kb` are left alone; without a copy and
  without the flag nothing is created.
- README: how to merge knowledge bases (`/kb import`) sits next to the two
  everyday commands in the usage section.
- The Russian docs of `history` and `kb import` are rewritten in plain
  Russian; the facts are unchanged.

## 5.6.0

- **`kb import`: merge one knowledge base into another, without a tie to the
  old one.** Two steps:
  - `kb import <source> --plan [--into <kb>]` reads both kbs and writes the
    whole plan to a file in the temp directory: one line per note with its
    fate (`import`, `history`, `skip`), then the conflicts to answer. The
    screen gets a summary of about fifteen lines. Nothing in either kb changes.
  - `kb import --apply <plan file>` carries out exactly that file. It refuses,
    writing nothing, if either kb changed since, if a choice is unanswered, or
    if an answer brings in a note whose own conflicts were not asked yet —
    those are added to the plan file.
- **What the target gets.** Imported notes take the next free numbers, their
  links are rewritten, and `origin: <source project>/<file>, <date>` is added.
  Snapshots and executed plans become verbatim entries of one new `history`
  note, so they never compete with the target's current snapshot. Open work
  you carry over goes into a handover `plan`. The source is only read.
- **Conflicts**: `link` (a link to a note left behind), `overlap` (an imported
  reference may say what a target note says), `path` (an absolute path into the
  source project), `open` (open work of the source). Each has its options in the
  plan file, answered by number or name.
- **`kb check` reports an overlap of different origin** until one note
  `supersedes:` the other or names it in `distinct:`. A kb that imported
  nothing is not checked.
- **`kb sync` refuses before it writes anything** when the overview has no
  index block. It used to seal `history` entries first (F802).
- Docs: [merging one kb into another](docs/merge.en.md) and its Russian
  version; a note in both READMEs. Skill: `references/import.md` — the
  assistant asks each conflict in a choice dialog and applies only on your
  "apply".

## 5.5.1

- **A placeholder named in text is no longer an empty section.** `kb check`
  reported `a section is still empty` for any note that held the characters
  `<!-- kb:fill`, including a note about kb that quoted them in backticks or
  in a code block. The same match stopped `kb sync` from sealing a `history`
  entry that quoted the marker. Now only a line that starts with the marker,
  outside a code block, counts — in notes, in `history` entries and in the
  entry point.

## 5.5.0

- **A seventh kind, `history`: a journal that is only appended to.** An entry
  starts with `## YYYY-MM-DD — what happened` and runs to the next such line.
  Other `##` headings and code blocks inside it are part of the entry, so a
  snapshot can be copied in as it is. `kb add <slug> --kind history` writes
  the first entry heading with today's date.
- **`kb sync` seals each new entry** with `<!-- kb:entry sha=… prev=… -->`: a
  hash of its text and the hash of the entry above it. Line endings and
  trailing spaces do not change the hash. `sync` keeps the file's line endings
  and does not rewrite a note that is not valid UTF-8.
- **`kb check` reports a journal that changed in silence** (exit 3): an entry
  that no longer matches its hash, an entry removed from the middle, an
  unsealed entry before sealed ones, a new entry not sealed yet, a heading
  typed with a hyphen or a colon instead of ` — `, a code block that is never
  closed, and dates that go back or do not exist. Two entries may share a date.
  Removing the last entry is not detected.
- **`kb amend <file> <N>`** re-seals entry N after a deliberate fix, or accepts
  a deliberate removal above it. It prints the date and both hashes.
- `history` is exempt from the size and link checks. `kb verify` does not
  report it, and `kb brief` shows the date of its last entry.

## 5.4.2

- **`kb streams` no longer reads text nobody typed.** A loaded skill arrives in
  the transcript as a user turn marked `isMeta`, and Claude Code also keeps
  copies of whole API requests (`api-request-blob`) with the user role. Both
  were read as the person's words, so paths from a skill's text topped the
  list. In one session the list went from 13 entries, mostly noise, to the 5
  directories the person named.

## 5.4.1

- **`kb streams` reads the turns Claude Code prefixes with a reminder.** After a
  resume Claude Code puts `<system-reminder>` blocks in front of what the
  person typed. A turn that started with `<` was skipped whole as harness text:
  22 of 70 turns of one session, 11 of them naming a path. The reminder blocks
  are now cut out and the rest of the turn is read; the arguments of a slash
  command count as typed.
- **A list cut by `--top` says how much was cut**, and the `--top` value that
  shows all of it. Paths mentioned equally often kept the order they were first
  seen in, so the cut removed the latest work without a word.

## 5.4.0

`kb brief` stays one read on a large kb. On 315 notes it printed 225–262 KB.
Claude Code showed the first 2 KB of that and saved the rest to a file, which
was then read back in pieces: 18 briefs and 65 reads in three days. On a
synthetic kb of the same shape it now prints 5 KB instead of 140 KB.

- **Each note is listed once.** The overview is printed without its generated
  table; the list at the end names the same notes.
- **Earlier snapshots are counted, not listed.** Each is true for its own date,
  and none is where work resumes. The current one is still printed in full.
- **`verify`'s detail is cut after 15 lines**, with a line saying that
  `kb verify` prints all of it. `check`'s detail stays whole.
- **Past 80 notes the list becomes counts by kind**, with the `rg` command that
  finds a note in the overview's table. Plans are always listed.

A kb under 80 notes and with a short `verify` prints what it printed before,
minus the duplicated table and the earlier snapshots.

## 5.3.4

- **`kb verify` no longer checks a `state` note against its `sources:`.** A
  snapshot is true for its own date, and a later change to what it describes
  belongs in the next snapshot. On a kb of 315 notes, 59 old snapshots were
  reported as "older than what they describe" and took about 49 000
  characters of every `kb brief`.
- **`kb brief | head` no longer ends in a `BrokenPipeError` traceback.** kb
  now stops quietly when the reader closes the pipe, as `cat` does.

## 5.3.3

Documentation only: a language review of the text added in 5.3.0–5.3.2.

- `docs/kb.*.md` quote the actual `verify` line, `sources too large to time`,
  instead of paraphrasing it.
- `docs/cli.*.md`: "git cannot store it" named nothing after a code block; it
  now says "the decision". The Russian text names the ignore rule, and one
  over-long line is wrapped.
- `docs/kb.ru.md`: three Russian sentences reworded where the word order
  followed the English or a word was a calque.
- `tests/test_kb.py` gained two tests for a git submodule (no code change).

## 5.3.2

Two design points of the review of 2026-11-17, accepted by the owner.

- **A committed note counts by its last commit.** The note's side of the
  `sources:` check was always its modification time. A clone gives every note a
  new one, so a note that was already behind its source read as current, and
  stayed that way. A note that git tracks, with no uncommitted change, now
  counts by its last commit. Any other note keeps its modification time. For
  such a note, a finding clears once the re-saved note is committed.
- **`kb streams` counts a flat kb as a stream.** A directory with a loose
  `00-overview.md` and no `.git` or `kb/` was not a stream marker, so two of
  them under one parent came out as one line.

## 5.3.1

Fixes from the review of 2026-11-17.

- **The 5.3.0 guard works in a git worktree.** In a worktree `.git` is a file,
  and kb recognised only a `.git` directory. Committed notes there read as
  `clean`, and `kb share`, `kb local` and `kb hook` refused with "not inside a
  git repository". kb now asks git where the work tree, the exclude file and
  the hooks directory are.
- **A marker quoted in the overview's text is not the marker.** The first
  `kb:begin` anywhere in the overview was taken as the block. A sentence above
  the index that quoted the marker made `kb sync` delete the rest of that
  sentence and the real marker line. A quoted `git=committed` also counted as
  the owner's decision. The markers are now whole lines that start with
  `<!-- kb:begin` and `<!-- kb:end -->`.
- **The way out printed by `kb check` includes the entry point.** It named only
  the notes. After that `git rm`, `AGENTS.md` and `CLAUDE.md` stayed committed,
  and `kb local` said nothing was. The command now names them too when kb wrote
  them and git tracks them. `kb local` says when one of them is tracked, and
  `kb verify` calls such a file committed rather than "not excluded".
- **Notes are tracked when any of them is**, not only the overview. A partial
  `git add` left the finding silent.
- **`sources:` on a directory sees hidden subdirectories.** A committed change
  under `src/.github/` was never reported. What git ignores is still skipped.
- **A directory source over 20 000 files is no longer timed by the files seen
  so far.** If git tracks it and it is clean, its last commit answers.
  Otherwise `kb verify` lists it as too large to time and exits 3.
- A `../` path in a note no longer switches off the ignore filter for the other
  paths in that note.
- `kb verify` times each source once per run, not once per note that cites it.
- `kb status` no longer says "a commit shares them" about undecided notes; it
  says "`kb share` and a commit share them".

## 5.3.0

- **Notes in git need the owner's decision, and `kb check` enforces it.**
  Whether to commit the notes was a question in prose and one line of
  `kb add` output. A session that skipped it and ran `git add -A` decided for
  the owner, and `kb status` then reported `git: tracked` as if somebody had
  chosen it. The decision is now recorded in the marker line of the index:
  `git=committed` or `git=local`. `kb check` reports notes that git tracks and
  that carry no `git=committed`, and exits 3. The finding names both ways out:
  `kb share`, or `git rm -r --cached <kb>` and then `kb local`. A kb that is
  the repository root is offered `kb share` or a move with `kb adopt`, because
  untracking it would untrack the whole repository.
- **New command `kb share [--dry-run]`.** It records `git=committed` and does
  nothing else: no `git add`, no commit. If an ignore rule still keeps the
  notes out, it says so.
- `kb local` now records `git=local` as well as writing `.git/info/exclude`.
- `kb sync` keeps the mark when it rebuilds the index.
- **Upgrading:** a kb whose notes are already committed gets the new finding
  on its first `kb check`. Run `kb share` if the notes belong in the
  repository. A copy of the CLI older than 5.3.0 drops the mark on its next
  `kb sync`, and the finding comes back.

## 5.2.3

- **`kb streams` shows each project, wherever the repositories sit.** A
  stream was the first two components of a path. That matched the project
  while repositories sat directly under one directory (`/home/kb`), so the bug
  stayed hidden. After they moved a level down into a shared parent, every
  project came out as one line for that parent. A stream is now the nearest
  directory on disk with `.git`, `kb/` or `.kb/`, at any depth. A path with no
  such directory above it keeps the old answer.
- A relative path in the transcript, such as `skills/kb/SKILL.md`, no longer
  shows up as the absolute-looking fragment `/kb/SKILL.md`.

## 5.2.2

- **A trailing comment after `sources:` is not a path.**
  `sources: none # examples only` was read as four paths that do not exist:
  `none`, `#`, `examples` and `only`. The list now drops a trailing ` # …`. The
  general front-matter parser still keeps it, because a title such as
  `issue #12 notes` must stay whole.

## 5.2.1

- **`verify` points at old notes that cite files and list no `sources:`.**
  Notes written before 5.2.0 have no field, and nothing watched them. `verify`
  now lists reference and recipe notes whose backticked paths exist, project
  paths first, and marks a path that already changed after the note. `brief`
  names those notes on its own `# sources:` line, and `/kb save` adds the field
  from that list, reading a marked path against the note first. This is a
  hint and never sets the exit code. `sources: none` opts a note out. Left out
  of the list: the notes themselves, `.git/`, what git ignores, system
  directories and one-component paths such as `/tmp`.
- When both times fall on one day, a finding shows the time, and seconds when
  they fall in one minute. The `add --sources` error says a single spaced path
  needs a trailing comma, but only when the value has a space. `sources: ,`
  counts as empty, and `none` beside paths is named. The manual says a
  finding clears when the note is written again.
- A backticked word such as `~30s` in a note no longer crashes `verify` and
  `brief` with `RuntimeError` (found in review before release).

## 5.2.0

- **A note can list what it describes, and `kb verify` names it when that
  changes.** `sources: skills/kb/scripts/kb, docs/kb.en.md` in front matter:
  paths from the project root, `~/…` and absolute paths too, comma- or
  space-separated. `verify` prints the note, the source and both dates when a
  source changed after the note was last written, names a source that no
  longer exists, and names an empty `sources:` (a YAML list under it is not
  read). Before this, `verify` could only say that the work had moved on, not
  which note to re-read. The idea comes from BMAD-METHOD, where a ticket lists
  its `sources:`.
- **Which time counts.** For the note, its file's modification time: notes are
  often kept out of git. For a source tracked by git with no uncommitted
  change, the earlier of its last commit and its modification time; otherwise
  its modification time. A fresh clone (new mtime, old commit) and the usual
  "edit the code, update the note, commit" (old mtime, new commit) are both
  quiet. A `git pull` that brings a change is named. A directory counts by its
  newest file, with the same skips as the work walk.
- **`kb add --sources <paths>`** writes the field and refuses a path that does
  not exist, like `--supersedes`. `save.md` asks a note about code or
  configuration to list its sources.

## 5.1.4

- **`kb streams` reads only this project's Claude Code transcripts.** It walked
  every transcript under `~/.claude/projects` and opened each one to read its
  `cwd`: 292 files, 954M on 2026-11-05, more with every session. Claude Code
  files a session under a directory named after its cwd, with every character
  that is not a letter or a digit replaced by `-`. That directory is now the only
  one walked, and the cwd check inside it stays. Here: 1 file, 4.9M, same
  output. Codex transcripts are filed by date, so they are still walked whole.
  The cost: a transcript filed under another project but stamped with this cwd
  is no longer found (1 of 56 project directories on this machine). From the
  review of 2026-10-10, C5.
- The tests no longer leave `skills/kb/scripts/__pycache__/` behind. They load
  the CLI as a module, and Python cached the compiled code beside the source, in
  the directory that ships. The `Shipped` test scans that directory for paths
  of this machine, found one inside the `.pyc`, and failed or passed by timing.
  The loader now sets `sys.dont_write_bytecode`. The installed copies never
  carried the cache.

## 5.1.3

- **`kb list --scan` records what it reports.** Over a temp directory it printed
  `1 new`, and the next line said `registry is empty`: the 5.1.2 temp rule had
  returned early. A scan is an explicit request, so it now records everything
  it finds, temp included. The count is what was actually written.
- **`TMPDIR` set to the home directory no longer hides every kb.** The temp
  directory is the one `TMPDIR` names. When that was `$HOME` or a parent of it,
  every project lay "under temp", and `kb list` stayed empty with no message.
  The rule is now off in that case.
- Both from the review of 2026-11-05 (A9, A10). The manual in both languages
  says so under "Registry".

## 5.1.2

- **A kb under the system temp directory stays out of the default registry.**
  A kb tried out in `mktemp -d` was recorded in `~/.local/state/kb/registry.txt`
  and stayed there as a dead entry once the directory was gone: 17
  `/tmp/tmp.*` entries had piled up in `kb list`. With `KB_REGISTRY` set, such a
  kb is still recorded, so the tests, which run in temp, see no change. The
  manual in both languages says so under "Registry".

## 5.1.1

- **`/kb save` now ends with `kb verify` as well as `kb check`, in every
  stream it wrote to.** `check` does not read prose, and `verify` was left to
  the restore half: a save could finish clean with a stale `Обновлён` line in an
  overview, and the next session found it — in another assistant. Step 6 of
  `references/save.md` asks for both outputs read whole; README and the manual
  in both languages say the same.

## 5.1.0

- **The overview no longer gets an `Updated <date>` line.** The scaffold wrote
  it outside the markers, where no `sync` reaches, so the line read as freshness
  and was only ever the creation date. On a kb made earlier, `kb verify` now
  names that line when it is older than the newest note. kb does not edit it,
  because it is outside the markers.
- **`kb verify` no longer asks for markers in a hand-written `AGENTS.md`.** If
  the file names the notes directory (`kb/`), there is nothing to report: a
  prose pointer carries no count or snapshot that could go stale. If the file
  does not name it, the finding is now `nothing in AGENTS.md points at kb/`.
  The old text, `nothing keeps it current`, named the wrong consequence and
  repeated at every restore.
- **`kb brief` no longer runs gitleaks.** gitleaks spends about 2.4 s starting
  up, whatever it scans. `brief` runs at every session start, over notes that
  the last `check` already scanned. The built-in patterns still run, so a
  credential still stops the briefing. `kb check` keeps the external scanner.
  `brief` here: 4.99 s → under a second.
- **`tests/run.sh` runs the suite by class in parallel**: 159 tests in about
  30 s on four cores, against 2–2.5 minutes in sequence. It fails when any
  class fails, and when the number of tests run differs from the number of
  `def test_` lines, so a class the split misses cannot pass by not running.
- The exit codes in the module docstring now include `2` and `verify`'s `3`,
  as `docs/cli.*.md` already did.

## 5.0.5

- **A backup no longer sits beside the file it copies.** `install.sh` and
  `install.ps1` put a hand-edited file they replace into
  `~/.local/state/kb-backups` (on Windows `%LOCALAPPDATA%\kb-backups`),
  named by its path below `$HOME`, the three newest per file kept. Beside the
  file, in a skills directory, an assistant loaded the copy as part of the
  skill, and on `PATH` it was a second, stale command.

## 5.0.4

- **macOS: in `install.sh` and `release.sh`, paths printed as `~/…` came out as `\~/…` under bash 3.2 — the `/bin/bash`
  macOS still ships — because `${x/#$HOME/\~}` keeps the backslash before bash
  4.3. A `tilde` function replaces it; measured in the `bash:3.2` image.**

## 5.0.3

- **README.md:** the sentence about `zai-sk-glm-4-6-turbo-preview` ("what caught
  … was a test …, not the pattern that let it through") had to be read twice;
  it is three sentences now, as the Russian one became in 5.0.2.

## 5.0.2

- **Both READMEs: "roughly 150 rules instead of ten" contradicted "nineteen
  patterns"** twenty lines above; it now says nineteen.
- **Both READMEs: a `---` right under a paragraph** turned the paragraph
  ("Only useful when the notes live inside a git repository…") into an `<h2>`
  — `pandoc -f commonmark` confirms it. A blank line separates them now.
- README.RU.md: «где швы для дробления» is «где резать файл на части», and the
  sentence about `zai-sk-glm-4-6-turbo-preview` is rewritten so it can be
  read once. Found by a docs-techwriter review of the Russian READMEs.

## 5.0.1

- **Step 5 of saving greps the older notes with `rg -in`, not `grep -rin`.**
  `references/save.md` told the assistant to run `grep -rin "<subject>" <dir>/kb`;
  where a hook rewrites grep to rg or denies it, that line was refused or
  rewritten. Now `rg -in`, with the warning that matters: rg recurses by default
  and its `-r` is `--replace`, so `rg -rin` prints "in" in place of every match
  and still exits 0. Where only grep exists, `grep -rin` is the same search.
  The fix was made in a config canon on 2026-09-29 and never reached this
  repository; installing kb would have put the old line back.

## 5.0.0 — breaking

- **The frame is English, always; the writing is in the language of the
  conversation.** Everything kb writes into a note — the table header, the
  "current snapshot" line, the section skeletons, the marker notes, the
  generated block of `AGENTS.md` — is English, and nothing configures it. The
  Russian strings are gone, and with them `KB_LANG` and `kb sync --lang`.
  Breaking: `kb sync --lang <xx>` now refuses as an unknown argument, and
  `KB_LANG` is no longer read.
- **The skill says the same.** `references/save.md` told the assistant to write
  notes in the frame's language and not to take the language from the
  conversation — the reverse of what the owner wanted. An assistant following
  it switched a kb's frame to Russian to match a Russian note. Now: titles and
  bodies in the conversation's language, the frame is not the assistant's to
  change. `references/entry-point.md` likewise: slots filled in the
  conversation's language, headings left English.
- **A kb with another frame converts on its next `kb sync`, once and in place.**
  `kb check` reports its index as stale; `sync` rewrites what sits between the
  markers — in the overview and in `AGENTS.md` — in English and prints
  `frame: ru → en`. Nothing is appended: one `kb:begin`, one header, one table,
  pinned by a test. Headings a scaffold once wrote outside the markers stay as
  they are, because from then on they are the human's text.
- Tests: 161 → 153. Fourteen tests pinned the language switch that no longer
  exists; six new ones pin the English frame, the refused flag, the in-place
  conversion of both files and that a second `sync` has nothing to do.

## 4.38.1

- **No references to another repository.** Both READMEs, two code comments, a
  test name and the 4.38.0 section above named a separate project as the source
  of some patterns. A reader of this repository cannot check such a claim
  without leaving it, and a link between two repositories that ship
  independently goes stale on whichever side moves first. The technical reason
  for each rule is unchanged and stays where the rule is; the provenance is
  gone. Nothing here ever called that project at runtime — this scanner is
  self-contained, Python standard library only, and has no dependency of any
  kind.

## 4.38.0

- **Three provider prefixes the scanner did not have**: GitLab (`glpat-`),
  Tavily (`tvly-`) and Atlassian's current format (`ATATT`). Measured before
  adding — a note carrying all three was reported clean by layer 1, and only
  the external scanner saw them. That scanner is layer 2 by design and is not
  installed everywhere.
- **A model name was read as an OpenAI key.** `\b` in front of `sk-` is not a
  boundary where the previous character is a hyphen, so
  `zai-sk-glm-4-6-turbo-preview` matched in full. What precedes a real key is a
  space, a quote, `=`, `:` or the start of the line, and the pattern says that
  now.
- **Huawei and OpenStack keys are caught by their variable name**, the way
  `aws_secret_access_key` already was. Their access key is 20 characters of
  upper case and digits and the secret 40 of base62 — shapes that also describe
  a git SHA, so no prefix rule can take them. The name pattern is "vendor
  prefix, anything, key", because the live variable is `HW_SECRET_ACCESS_KEY`
  where neither word sits next to the `=`.
- Both READMEs now say that every pattern arrives with a test naming the shape,
  including the shapes that must not fire. The negative case is what caught the
  model name above; the pattern that let it through had looked right for weeks.
- Tests: 158 → 161.

## 4.37.1

- **The example value beside `MyServiceToken=` is a name now, not a
  secret-shaped string.** The sentence about what pattern scanners miss quoted
  a value with the shape of a short token, next to a label saying "token" —
  which is exactly what a redactor is built to mask, so every read and every
  edit of `README.md` and `skills/kb/scripts/kb` raised a credential warning,
  on this machine and on the four installed copies. The point of the sentence
  is that a generic value slips through; `EXAMPLE_VALUE` makes it without
  looking like the thing it describes. The Russian README already said this
  without the literal.

## 4.37.0

- **`kb sync --lang <xx>` switches a kb's language, and until now nothing
  did.** Four documents described the procedure as "translate by hand, then
  `KB_LANG=<new> kb sync`", and that never worked: `set_lang` reads the mark
  before the variable, so the sync rewrote the file in the language it already
  had and reported nothing. The flag is the only thing that outranks the mark.
  It rewrites the mark and everything generated, and leaves the titles, the
  prose outside the markers and the filled sections of the entry point
  untouched — those are the human's, and translating them is still the whole
  job. A language the CLI has no strings for is refused with the list of the
  ones it has, so the command meant to fix a dishonest mark cannot create one.
- **`kb check` reports a mark it cannot render.** `lang=de` with no `de` key
  produces English text under a German claim; that is deliberate, since it is
  what lets the key arrive later with nothing to migrate, but it was invisible.
  The finding names both ways out.
- Why a flag rather than making `KB_LANG` win: a switch is decided once, while
  a variable that outranked the mark would make every command's language depend
  on the shell it was run from — which is the behaviour the mark was introduced
  to end.
- Tests: 155 → 158.

## 4.36.0

- **`LANG_DEFAULT` is `en`.** A kb that names no language — no `KB_LANG`, no
  mark in its overview — is scaffolded with an English frame. A Russian one is
  `KB_LANG=ru` before the first `kb add`, which is the same single step the
  other direction used to need.
- **The default decides the frame, not the writing.** `title:`, note bodies,
  the prose outside the markers and the filled sections of the entry point are
  never translated, so a Russian note under an English frame is the designed
  outcome. Said in both READMEs and both manuals, because the mixture looks
  like a bug when nothing states it.
- **Every kb already on disk is unaffected**, and that is mechanical rather
  than a promise: each carries its language in its own `kb:begin` marker, and
  the marker outranks the default. A test pins it — a kb made as `ru` still
  renders Russian with `KB_LANG` unset.
- **A kb made before the mark existed keeps Russian too**, which is the part
  that nearly shipped broken. Such a file has no mark to defend it, so the new
  default would have put an English frame over Russian notes on the first sync
  after the upgrade, in silence — on every machine, not only the one that made
  the change. `LANG_LEGACY = "ru"` answers for those files: `ru` was the only
  default that had ever existed when they were written, so this is their
  history rather than a guess at their language. Nothing reads the prose. An
  explicit `KB_LANG` still outranks it, since the guess exists to make silence
  safe and not to overrule a person.
- Tests: 151 → 155.

## 4.35.0

- **A language the CLI has no strings for now renders in English, not Russian.**
  One constant carried two meanings: `LANG_DEFAULT` answered both "nobody named
  a language" and "the language named is not translated". They are split —
  `LANG_DEFAULT = "ru"` for the first, `LANG_FALLBACK = "en"` for the second —
  so `KB_LANG=de` produces an English table header instead of a Russian one.
  The old behaviour answered a reader who had just said they read German with
  the language of this machine; English is the likelier second language of the
  two. A kb that names no language is untouched and still records `lang=ru`.
- The mark keeps the language that was asked for: `KB_LANG=de` records
  `lang=de` and renders English, so adding a `de` key to `STRINGS` later needs
  no migration. Until then the file names a language it is not written in, and
  `kb check` does not report that contradiction — known, and open.
- Tests: 149 → 151. The harness can now unset a variable rather than only
  change it, which is the only way to ask what the tool does when `KB_LANG` is
  absent.

## 4.34.4

- Заголовок `### What it does not catch` в английской README назван предметом —
  `### What the scan does not catch`. Русская версия («Чего проверка не ловит»)
  предмет называла с самого начала, то есть пара разошлась, а не обе отстали.
  Нашла это новая проверка «Заголовок называет предмет» в скиле `ru-tech-docs`:
  заголовок читают из оглавления, где предыдущей строки нет. Якорей на прежний
  текст не было.

## 4.34.3

- **Long sentences cut by count, not by ear.** A sentence past thirty words in
  Russian is nearly always a list joined by semicolons: the reader reaches the
  end without the beginning. Nine of them were measured across both READMEs and
  both manuals, and each was cut in both languages at once — the installer's
  Python check, the backup rule, where `adopt` takes its titles from, what
  `KB_LANG` does not switch, what a test covers, what `kb check` catches, the
  `CLAUDE.md` budget sum, the flag list, and why day-to-day writing is not a CLI
  job. Four of them became bullet lists, which is what a semicolon list wanted
  to be.
- Two headings that opened with a pronoun now name the subject: "Чего kb
  намеренно не делает", "What kb deliberately does not do". No anchor pointed
  at the old text.

## 4.34.2

- A sweep of the Russian documentation for the defect found in another
  repository — a pronoun or a count whose referent the reader has to
  reconstruct. Fifty-nine candidates, one real: "Чего CLI за вас не сделает"
  was followed by "Он не решает…", where the subject exists only in the
  heading. Both versions name the CLI instead. Everything else the greps
  surfaced was a count the text goes on to enumerate, or a pronoun whose
  subject is one line above.

## 4.34.1

- **Documentation caught up with two releases of behaviour.** Both READMEs said
  step three creates `kb/`, full stop, which stopped being the whole truth in
  4.28.0: a project may already own that name, and kb then refuses and hands the
  choice back — `./.kb`, this directory with `KB_ALLOW_EXISTING=1`, or somewhere
  else with `--dir`. Both manuals still opened their layout section with "notes
  always live in `kb/`". Neither said that from the second session on the name
  makes no difference, because discovery searches both from anywhere inside the
  project.

## 4.34.0

- **The save half prescribed stdin for the note body, and stdin means a
  heredoc.** `kb add --body-file -` was the one shape named, chosen to write the
  note in a single call. The cost nobody had counted: a heredoc stacks three
  layers of quoting — the shell's, the heredoc's, and whatever the text itself
  contains — and the text here is the note. Measured in one day elsewhere on this
  machine: a closing fence inside a literal, a `$` expanded because the heredoc
  was unquoted, and escaping artefacts while passing a program through. Three
  corrupted bodies, none of which said so.

  Both shapes are named now, with the condition between them: a body carrying a
  backtick, a `$`, a quote or a fenced block is written to a file first — by the
  editing tool, where no shell is involved — and passed as `--body-file <path>`.
  `-` stays for plain prose. One extra call against a note that is read for
  years and whose mangled line is never noticed again.

## 4.33.0

- **`kb streams` did not name the directory the session was standing in.** It
  reads the transcript, so it can only return a path somebody typed — and the
  session's own directory is regularly not one of those. Measured on a real
  save: the sweep listed `/root/.claude`, `~/.local/bin`, transcript files and
  a paper URL, and not `/555`, which is where the notes were being written. The
  first line is now `here: <cwd> — kb at <dir> (N note(s))`, or `no kb yet`,
  taken from the filesystem and printed before anything the transcript gave,
  including when there is no transcript at all.

## 4.32.1

- **`check` was thirteen independent questions in one body of 178 lines**, in an
  order nobody could see, with the working values of one check visible to the
  next. Each is a `check_<name>(ctx) -> list[str]` now, and `CHECKS` is the list
  that runs them; the order of the rows is the order the findings are reported
  in, so adding a check is one function and one row. No output changed —
  verified against the previous binary on this repository and on a kb carrying
  twelve findings across most of the families.

## 4.32.0

Internal: what the commands compute is now separate from what they print. No
output changed — the old binary and this one produce identical bytes for
`check`, `verify`, `brief` and `status`, on a clean kb and on a broken one.

- **`brief` ran `check` and `verify` as commands with stdout redirected into a
  buffer.** Each resolved the root and loaded every note again, so one briefing
  did the whole job three times; anything written to stderr escaped the capture
  entirely. The two now return `CheckResult` and `VerifyResult`, the printing
  lives in `print_check`/`print_verify` with an `out=` parameter, and `brief`
  loads the notes once. Measured on this repository, 17 notes: `brief` 1.45s →
  1.18s.

- **A note was read up to four times per `check`** — once to load it, then again
  for links, for unanswered sections and for the secret scan. `Note` carries the
  text it was parsed from.

- **The project tree was walked twice by `verify`** and git asked twice which
  children it ignores, because the traversal in `verify` and the one in
  `route_chains` were separate copies of the same prune rules. One `walk_stream`
  serves both; `verify` collects the subdirectory budgets as it goes and hands
  them to `route_findings`. When the traversal stops at its cap the budgets are
  incomplete, so it hands back nothing and the second walk happens — a finding
  lost to an early exit would be worse than the walk it saved.

## 4.31.0

Seven defects from a review of the whole tool, each reproduced before it was
fixed and each now covered by a test that failed on the old binary.

- **A flat kb on a repository root reported committed notes as undecided.** Both
  `git` calls ran in `root.parent`, which for the flat layout is the directory
  *above* the stream — outside the work tree when the stream is the repository
  root. Both exited 128, and `kb status` answered "neither tracked nor ignored"
  about notes that were in the last commit. They run in the notes directory now.

- **`kb local` wrote the pattern `/./` in the same situation.** The path of the
  notes relative to the repository was `.`, and the rule went into
  `.git/info/exclude` meaning nothing. There is no pattern for "the whole
  repository", so the command refuses and says why instead of writing one.

- **`--dir <file>` ended in a `NotADirectoryError` traceback.** A path that is
  not a directory is an ordinary typo; it gets a sentence.

- **`--supersedes` accepted a name that is not there, and nothing ever said
  so.** The index drops a reference it cannot resolve, so no `⤺` appeared, and
  `check` read the same name as a retired file and allowed links to it — one
  typo turned the whole mechanism off in silence. The name is checked when the
  note is created, which is the only moment it must exist.

- **`verify` missed a missing managed block when the prose mentioned
  `kb:begin`.** It tested for the marker as a substring while `route` — which
  needs both markers, in order — refused to write to the same file. Two answers
  to one question; both ask `replace_block` now.

- The refusal to scaffold into somebody's directory listed its options with
  hand-typed spacing, which lined up for one option name and no other. That text
  is quoted in the manual, where a ragged column reads as a defect.

- The module docstring said the override in `refuse_outside` does not exist,
  listed six of the fourteen subcommands, and omitted exit 4. The command list
  is gone — `--help` has it and does not go stale — and the two facts are
  corrected.

- **Documentation.** The manual showed the 4.29 refusal text, including the
  imperative "Put the notes in ./.kb instead" that 4.30.0 removed on purpose;
  both versions now show what the tool actually prints. Both also say what the
  flat layout costs to start: a stream directory exists before its notes, so it
  takes `adopt --in-place` or `KB_ALLOW_EXISTING=1`.

## 4.30.3

- The briefing headings were translated afresh on every run, so the same section
  came back as `Открыто` in one and `Открытое` in the next — the second is not
  what anyone would say. The Russian set is written out now; other languages are
  still translated as before.

## 4.30.2

- **"What this is" was forbidden where the answer was sitting on disk.** The
  briefing format said to take that line from the charter and to omit the
  section when there is none — "do not infer one". A kb without a charter has
  the same answer in its overview, written by a human, and dropping it leaves
  the reader nothing saying where they have landed. The rule is against
  inventing a purpose, not against quoting the one that exists.

- A `4.26.1` section had survived in the changelog after that work shipped as
  `4.27.0`, describing a release that never happened. `release.sh check` looked
  the other way only — tags with no section — so this direction was never
  examined. It checks both now, which was verified by planting one.

## 4.30.1

- **`kb local` answered "nothing to do" while half the decision was unmade.**
  Run before `route` there is no entry point yet, so only the notes got a rule;
  run again afterwards, an early return on "the notes are already excluded" sent
  it home before it looked at `AGENTS.md`. The pointer stayed for the next
  `git add -A`, the mismatch finding fired, and somebody edited
  `.git/info/exclude` by hand — which is what 4.27.0 exists to prevent, defeated
  by the order the two commands happened to run in.

  The command is about the decision, not about one directory: it checks all
  three every time, appends what is missing, and says there is nothing to do
  only when all three are listed.

## 4.30.0

- **The notes are found from anywhere inside the project.** Discovery looked in
  cwd and nowhere else, so every command run from a subdirectory reported that
  the project had no notes at all — and work happens in a subdirectory far more
  often than in a project root. Noticed when a session standing in `.git` found
  nothing and worked around it by writing "run kb from the project root" into
  the entry point, which is a note about a defect rather than a fix for one.

  `./kb`, then `./.kb`, then the same two in every directory above. The walk is
  bounded, because walking to the filesystem root would adopt a stranger's
  notes: the repository root ends it when there is one, and without a repository
  it stops before `$HOME`, where a kb is refused anyway. A save from a
  subdirectory joins the stream around it instead of starting a second kb down
  there.

  The confinement check called that ancestor "outside cwd" and refused it — the
  one place it was wrong, since nothing was reached across to. It accepts a
  stream cwd is standing inside; a sibling is still refused.

- **The tool stops answering questions it cannot ask.** The refusal on an
  occupied directory opened with "Put the notes in ./.kb instead" — an
  imperative — and it was carried out twice without anybody being asked, against
  a skill rule that says to ask. The git question printed as `note:` and was
  likewise treated as settled. Both now state the situation, list the options
  without preferring one, and say the choice belongs to the person.

  Prose lost to tool output four times in one day. That is recorded in
  `kb/04-llm-failure-modes.md` with the mechanism: the command's words arrive at
  the moment of deciding, the skill's rule was read ten turns earlier.

## 4.29.1

- **A relative `--dir` left the project nameless.** `Path(".kb").parent` is
  `Path(".")` and its name is the empty string, so an overview scaffolded that
  way came out titled `# ` — carrying nothing, in the first line of the first
  file anyone opens. `--dir .kb` is the ordinary way to type the second name
  4.28.0 had just introduced, so the two shipped together and the second broke
  the first. The root is resolved before anything is derived from its parent.

- **A note could carry two `# ` headings.** `--body-file` dropped a body's own
  heading only when it matched the title exactly; any other wording stayed and
  the note had two, with the index showing one. kb writes the title heading
  itself, so the body's is dropped whatever it says — and said out loud, because
  dropping it silently would lose the only thing it carried.

  Both found by a human reading the two files a save produces, on the release
  that introduced them.

## 4.29.0

- **`kb add --body-file <path|->` writes the note in one call.** The body had
  nowhere to go, so every save created the file empty and then overwrote it
  whole: two tool calls where one does. Measured on a real save — sixteen calls
  against a context of about 105 000 tokens, so a round trip costs the entire
  conversation again, while the longest section of `references/save.md` is worth
  roughly 800 tokens. Shortening prose is not where the cost is, and the measured
  numbers are in `kb/16-cost-is-round-trips.md` so the idea stops coming back.

  It also closes a trap that had to be warned about in prose: a file a command
  has just created exists, has never been read, and looks new — and a `Write`
  over it is refused *after* the whole body has been sent.

  With a body the section skeleton is skipped; the headings are the writer's. A
  body that repeats the `# title` heading does not get a second one.

## 4.28.0

- **kb no longer writes into a directory it did not make.** `kb` is an ordinary
  directory name and a project may already have one — source, a mount, a
  placeholder. The old test was "is there an overview here", the answer for such
  a directory is no, and the scaffold went in beside whatever was there.
  Measured on a directory holding two source files, which afterwards held two
  source files and an index. Nothing was overwritten, and that is not the point:
  the directory belonged to somebody and the tool took it without asking.

  Empty counts as taken. A directory somebody made is a placeholder for what
  they are about to put in it, and "it was empty" is not consent.

  The refusal names the alternatives and writes nothing. There is no silent
  fallback to another name either — choosing one is a decision about somebody
  else's directory, and making it quietly is the failure the guard exists to
  stop.

- **A second name, `.kb`, is searched.** A name nobody searches for is not an
  alternative: every later command would need `--dir` and nothing remembers it
  between sessions. Discovery is `./kb`, then `./.kb`, then the flat layout.

  The predicate deciding nested-from-flat was written out ten times as
  `root.name == "kb"`. One copy left unchanged would compute the project as the
  notes directory itself and send the entry point, the exclude rule and the
  work-ahead scan inside it. It is one function now, asked by all ten.

  `kb local` already derived its pattern from the real path, so it excludes
  whichever name is in use, with `AGENTS.md` and `CLAUDE.md` beside it.

## 4.27.0

- **`kb local` covers the file that points at the notes, not just the notes.**
  The notes and their pointer are one decision, and excluding only the notes
  left an `AGENTS.md` the next `git add -A` would commit — promising a clone a
  directory it will never get. The tool then reported that state as a finding,
  which is the worst arrangement of all: it created the mismatch and complained
  about it. Found on a real repository the first time the git branch was
  exercised, by a human who had answered the question correctly.

  Only files kb wrote are touched: an `AGENTS.md` without the markers belongs to
  somebody, and a `CLAUDE.md` holding anything but the import does too. Both are
  left alone and said so.

- **The mismatch finding said "committed" about a file that was untracked, in a
  repository with no commits at all.** What the check actually asks is whether
  the pointer is *excluded*, and it is not the same question: a file nobody has
  ever committed is still the file the next `git add -A` will take. Reported on
  a real repository the day the branch was first exercised — the reader was sent
  to undo a commit that did not exist. Both directions now say what git would
  say: not excluded, or tracked.

## 4.26.0

- **The language belongs to the kb, not to the machine.** `KB_LANG` was one
  variable for every directory on the host, so two streams in two languages
  could not coexist and a kb cloned onto a differently configured machine
  changed language under its owner. It is recorded in the `kb:begin` marker of
  the overview at scaffold time and read back by every command after that; a kb
  made before this picks up the mark on its next `kb sync`. `KB_LANG` now
  decides for a kb that has none.

- **Pointing the variable at an existing kb is reported, not obeyed.** Only part
  of the file is the tool's to write: the marker, the table header, the snapshot
  line and the generated block flip on the next sync, while every `title:`, the
  prose outside the markers and the filled sections of the entry point are
  written by hand and stay as they were. Flipping the setting alone leaves an
  English header over Russian titles. `check` prints the three things that have
  to be translated first and the order to do it in — at the moment somebody
  exports the variable, which is where that answer is acted on, rather than in a
  manual they are not reading at the time.

  There is no language migration command, and the finding says so.

## 4.25.0

- **The page that says how to fill the entry point was unreachable at the one
  moment it is needed.** 4.23.0 moved those instructions out of `save.md` and
  gated them on a `⚠`, which is right for every condition except the one 4.22.0
  had just added: a fresh `route` creates three empty slots and prints nothing,
  because nothing is wrong. So the save that must fill them is the save that
  cannot see the rules for filling them.

  Measured, not reasoned: the same stream was saved twice after the rules
  shipped, by a human following the procedure exactly, and both times the entry
  point came out with a command copied from a note and a line duplicating the
  generated block — the two things those rules forbid. The second run reported
  it plainly: no `⚠` was printed, so the page was never opened.

  Creating the slots is a condition now, reported by `route_findings()` like
  every other, which means `route` announces it in the turn that writes the
  file and `sync` and `verify` keep announcing it until the slots are answered.
  `verify` had carried its own copy of this check; it is gone — one
  implementation, three callers, the lesson of 4.19.3 applied to the check that
  had escaped it.

## 4.24.2

- **A filled slot could repeat what the generated block says a few lines below
  it.** Nothing forbade it, so the first entry point filled under 4.22.0 named
  `kb brief` twice in the same file — once by hand at the top, once inside the
  block — in a file loaded at the start of every session. The two copies drift
  the moment the block is regenerated. Read the block before filling the slots;
  everything it carries is already said.

## 4.24.1

- **Two tests now stand where discipline kept failing.** Examples lifted out of
  a live session reached the shipped skill four times in two days, each time
  written by whoever had just written the rule against it. `Shipped` asks two
  questions of every file that installs: does any path named here exist on this
  machine, and is any home-directory path one that is not kb's own.

  The first catches the mechanism — a leak happens by copying what is in front
  of the writer, and such a path resolves while an invented one does not. It has
  a hole, found by the leak that prompted the test: a docstring pointed into a
  home-directory tree that had been moved away the day before, so the path
  resolved to nothing and read as an invented example. The second test covers
  that hole by shape rather than by existence.

  Both were exercised against planted leaks of each kind before being believed.

- The docstring in question no longer names anybody's directory.

## 4.24.0

- **The tool is for any subject, and it had stopped saying so.** kb wrote into
  every project's `AGENTS.md` that "tests are the recorded expectation, the code
  is the actual implementation" — a sentence with no meaning for a kb of
  recipes, a case file, a renovation or a diet. The generated block now names
  only kb's own kinds: a `decision` is the intent, an active `plan` is a change
  not finished, a `state` is how things stood on its own date, and how they
  stand now is answered by a check rather than a note. Both languages.

  The commands slot said "how to bring it up and how to check it"; bringing a
  thing up is deployment. It asks what checks that the work is in good shape.

- **The skill prose carried the same bias, and worse, it carried examples
  lifted from whatever stream produced the rule.** A `tcpdump` line and a
  component directory from a live repository had been written into a tool that
  installs into three assistants and runs on every project — an example from
  one domain steers every save in every other. Removed, together with the
  product names and the software-shaped illustrations that had accumulated
  around them: a test runner, a linter, a release, "about to change the code",
  "documentation next to code", two example streams named after source
  directories.

  This class has a history in this repository: real paths leaking into examples
  was recorded three times in two days, in the documentation. This time it
  reached the shipped skill, and the author of the rule was the one who broke
  it.

## 4.23.1

- **The commands slot in the entry point is for what checks the work, not what
  the work is about.** A stream of `tcpdump` recipes had its own `tcpdump` line
  copied up into `AGENTS.md`, where it became a second copy of a command the
  note already carried, in a file loaded every session. A copy goes stale and
  the original does not — the rule that governs a note governs here too, and
  4.22.0 gave the slot no way to tell the two apart. The test that separates
  them: after running it, do I know whether the work is in good shape?

- **The entry point is written in the language of the notes.** `KB_LANG` already
  decides the generated block; the sections the assistant fills now match it, so
  one stream never asks its reader to switch languages. English beside Russian
  notes is marginally cheaper per session and worse to live with — and not even
  uniformly English, since the titles inside the generated block come from the
  front matter as written.

## 4.23.0

- **The entry-point instructions load on demand, and the tool says when.** They
  had grown to 1104 words inside `references/save.md` — a quarter of the file —
  and were paid on every save, including the ones where nothing is wrong with
  the entry point, which is most of them: `route` runs about once per project
  and the block keeps itself current after that. Measured across releases, that
  block is where a save went from 3722 words to 5138, a 38% rise since 4.15.4.

  They now live in `references/entry-point.md`, and the condition for loading it
  travels with the finding rather than sitting in prose: every command that
  prints a `⚠` about `AGENTS.md` prints the filename beside it. Prose asking the
  reader to notice a condition is the thing that gets skipped — an output line
  arrives whether or not anyone was looking for it. A save with a clean entry
  point now loads 4352 words instead of 5138, and a save with a finding loads
  what it did before.

- `release.sh` compared four files per installed copy, by name, and a fifth
  reference file would not have been compared at all — a copy could differ in it
  and still be reported as a match. It asks the source what it ships now. Same
  defect as the prose that enumerates tool output, in a shell script.

## 4.22.1

- `SKILL.md` carried the rule both halves share — "everything outside the
  markers was written by a human, do not rewrite it" — and 4.22.0 had just told
  the save half to write in exactly that region. A `kb:fill` comment is kb's own
  placeholder, not anybody's text, and the rule now says so. Left as it was, the
  page a half reads first contradicted the page it reads second, which is how an
  instruction gets ignored.

## 4.22.0

- **The save half fills the `kb:fill` slots instead of handing them back.**
  `route` leaves three — what the work is, the commands that check it, what
  proves it done — and the instruction said they were the human's. So a save on
  a fresh stream ended by asking the human to go and write them, which is the
  one outcome nobody wants: they asked for a save and got homework, and the
  next session reads a heading with no answer under it.

  The material was already there and unused. The overview paragraph answers the
  first slot, the commands the session actually ran answer the second, and the
  shape of a good result from those commands answers the third. That is
  derivation from what was just written, not invention.

  The guard that produced the old wording stays, narrowed to where it belongs:
  a stream where nothing was run and the note names no command has no honest
  answer for the commands slot. Ask for that one slot, say why, fill the rest —
  and never write a command that changes anything, for the same reason a note's
  check block holds only read-only commands.

## 4.21.1

- The restore half enumerated the entry-point findings and 4.21.0 added one to
  the list, so the subdirectory chain was reported by the tool and absent from
  the instructions that say what to do about it. Prose that enumerates tool
  output is exactly what goes stale — the same defect 4.16.1 fixed, one release
  later.

## 4.21.0

- **The context budget is per launch directory, not per file.** It measured the
  pair at the project root, which is the only place a session never actually
  starts in a layered repository. The host loads `CLAUDE.md` from the launch
  directory and every directory above it, so a component's own instruction file
  is charged **on top of** its ancestors — a sum belonging to no single file, and
  therefore to no check. Found by a human reading the tree: a component at 124
  lines under a root at 100 overran the 200-line budget while neither file broke
  it alone.

  `route_chains()` walks the project, prunes what the work-ahead check already
  prunes (ignored directories, nested streams, `SCAN_SKIP`), and reports the
  worst three chains. The root finding stays first: the root file is in every
  chain, so shortening it shortens all of them.

  Run against three real cluster repositories it named one overrun the same
  manual pass had missed — 215 lines, because the chain pulls an `@AGENTS.md`
  the eye does not add up.

- **`CLAUDE.local.md` counts.** Loaded straight after `CLAUDE.md` in the same
  directory, uncommitted, and until now absent from every number kb printed. A
  personal file is still context, and the one measured here carried 15 lines of
  it into every session started in that component.

- **`verify` scans the entry point for dead paths, and `~/…` is a path.** Two
  pointers to a directory moved that morning survived a sweep of the notes and
  the code, because they sat in a `CLAUDE.md` — which git ignores in those
  repositories, so no commit hook saw them either. Both were found by a human
  reading the file.

  `~/…` was excluded from `checkable_paths()` as shell syntax rather than a
  path, which exempted the one shape people write for a file in their home
  directory. Expanded before the root test now, so the first two components are
  still what decides.

## 4.20.0

- **The context budget follows `@`-imports now, up to four hops.** It counted the
  two files at the project root and nothing else, so a `CLAUDE.md` of two lines
  importing 633 more reported 35 and stayed quiet. An import is expanded into
  context at launch — the lines are paid for wherever they are written — which
  makes the un-followed case exactly the one that overruns worst. Measured on a
  real repository: three EKS clusters were loading 481, 471 and 381 lines each
  against a 200-line budget, and kb had nothing to say about any of them.

  Four hops because that is where Claude Code stops expanding; counting further
  would report lines that never arrive. A file reached twice is counted once —
  `CLAUDE.md` imports `AGENTS.md` in the layout `route` writes, so the seed
  matters.

- **`references/save.md` gains the table that says where moved text goes.** The
  instruction was "move what is not routing into a note", which is right for one
  of the four cases and wrong for the rest. The destination is chosen by *when*
  the file loads: a convention tied to a file type belongs in a rule with `paths:`
  frontmatter, a procedure shared across projects belongs in a skill, and
  anything reached by `@path` belongs nowhere — moving text there saves nothing
  and only makes the entry point look shorter.

## 4.19.5

- **The reverse mismatch is reported by `route` alone, not by `sync` and
  `verify`.** Its first use on a real repository landed on a state that was
  deliberate: notes committed next to the code on purpose, and every AI artifact
  excluded by a policy written long before kb existed. A finding that repeats
  every session against an intended state is furniture, and this file has the
  note explaining why that is the expensive kind of noise.

  The two directions are not equally bad, which is what the split now says. A
  committed pointer to excluded notes ships a promise nothing can keep, and that
  one still surfaces everywhere. Notes committed without their pointer ships the
  notes and omits the signpost — the reader has everything; it also follows from
  a choice `add` already put to the human.

  Stated in the code because it is a real cost: `route` runs about once per
  project, so this may go unseen. That is the trade.

## 4.19.4

- **A refusal on `AGENTS.md` no longer cancels the `CLAUDE.md` step.** `route`
  died when it found an `AGENTS.md` it had not written, and dying skipped
  everything after — so a project with a hand-written `AGENTS.md` and no
  `CLAUDE.md` came away with nothing at all, which is the worst of the three
  possible outcomes: Claude Code reads `CLAUDE.md` and not `AGENTS.md`, so it saw
  neither the notes nor the instructions already sitting there.

  The refusal is still a refusal — the file is not touched and the exit code is
  1 — but the import is written, because it links an instruction file that
  already exists to the assistant that cannot otherwise see it, whether or not
  that file carries a kb block.

## 4.19.3

- **The mismatch between the notes and their pointer was only checked in one
  direction.** 4.16.2 reported a pointer committed while its notes are excluded;
  the opposite arrangement — notes committed, pointer ignored — went unreported,
  and that is the one a real repository had. Its `.gitignore` excludes every AI
  artifact by policy (`CLAUDE.md`, `AGENTS.md`, `.claude/`, `.cursor/`,
  `GEMINI.md`) and simply had not heard of `kb/`, so a first save there would
  have shipped the notes to everyone while the file pointing at them stayed
  local. Both directions are reported now.

- `kb route` carried its own copy of the git check and its own copy of the
  budget check, separate from the ones `sync` and `verify` ask for. That is how
  the missing direction shipped: adding a condition to `route_findings()` left
  `route` itself blind to it. One implementation, three callers.

- The nested-`CLAUDE.md` question was settled against Anthropic's documentation
  rather than guessed: files in subdirectories are "included when Claude reads
  files in those subdirectories", not at launch, so the budget is right to count
  only the pair at the project root. The same page puts the recommendation at
  "under 200 lines", which is where `ROUTE_BUDGET` already sat. Block-level HTML
  comments are stripped before injection, so the markers are counted and not
  paid for — two lines in a real file, left alone rather than special-cased.

## 4.19.2

- **Everything the entry point can be wrong about is now reported by every
  command that touches it.** Four conditions were known to `kb route` alone: the
  200-line context budget, a missing `CLAUDE.md`, a `CLAUDE.md` that does not
  import, and a pointer committed while its notes are excluded. `route` runs once
  per project and then effectively never again, so each was announced in a single
  turn nobody revisits — and 4.18.0 made that worse by moving the writing to
  `sync`, which reported none of them. A file could grow past the budget one save
  at a time with the tool rewriting it each time and saying nothing.

  They are conditions rather than events: a pointer committed while its notes are
  not stays wrong until somebody fixes it. `route_findings()` collects them once
  and both `sync` and `verify` ask, so a save reports them at the moment of
  writing and a restore reports them at the start of every session.

- **The skill now fixes them rather than relaying them.** `references/save.md`
  gains a table: over budget → move the prose that is not routing into a note and
  leave a pointer, naming what moved; `CLAUDE.md` missing → write the import
  outright, since without it the entry point reaches Claude Code at all; no
  markers or a committed-vs-excluded mismatch → name the options and ask, because
  both belong to somebody else. Moving a section is an edit and is reported, never
  silent. The check commands and the definition of done never move: they are why
  the file exists.

## 4.19.1

- Both manuals described `verify`'s path and age checks and said nothing about
  the third one. "Work ahead of the notes" existed only as a row in the command
  table, so what it compares and what it skips were nowhere a reader could find
  them — and 4.19.0 had just changed both. Documented in both languages.

- The Russian text was rewritten after a reader called it unreadable, and the
  English followed so the two would not diverge. Three defects ran through
  everything added this session: the subject named by hint rather than by word
  ("пока их немного, всё сходится"), a pointer at where the text sits on the
  page rather than at what was done ("ниже — три механизма"), and actions with
  no actor ("файлы добавляются", "начинается расхождение"). All three are now
  rules 9-11 in the `ru-tech-docs` skill, found on this repository's own README.

  The archaeology went with them. Half the added prose argued with a previous
  release the reader never saw — "пока обновление зависело от явного `route`",
  "раньше это исключение действовало и здесь". That belongs in this file, not
  in a manual, which is why it is here.

- Both installers were checked at the end of the run: `install.sh` passes
  syntax, ShellCheck and the custom audit with nothing to report, and
  `install.ps1` parses clean. Their flags differ by `--version`, which the
  Windows one does not have and the README does not promise it does.

## 4.19.0

Three findings from one sweep of `kb verify` across eleven real streams. Nine
were clean afterwards; the two that were not are a genuine signal and a
documented false positive, which is the noise floor this check was supposed to
have.

- **The overview was never scanned for dead paths.** `load_notes()` skips it —
  it has no `kind` and belongs in no generated table — and that exemption
  silently followed the set into the path check. So the file whose whole job is
  "where to start" and "that subject lives in the other kb" was the only one
  never asked whether those paths still exist, and a pointer to a deleted kb sat
  in the first file every reader opens, in two separate streams. Exactly the
  shape of the link check in 4.15.4: a set assembled for one purpose, reused for
  a second without asking whether its members still belong.

- **A nested kb counted as the parent's work.** A stream inside a stream had its
  notes and its entry point reported as evidence that the outer one had moved
  on. Neither is true of either. Both layouts are recognised now — a loose
  overview, and the usual `<dir>/kb/00-overview.md`; testing only for the first
  pruned the notes and left the `AGENTS.md` beside them still counting.

- **Generated output counted as work.** A backup pipeline rewrote two hundred
  files under an ignored directory on every run, so its notes could never stop
  looking stale and the finding became furniture. Directories git is told to
  ignore are now pruned — one `check-ignore --stdin` call, and only where a
  repository answers. Where there is none the behaviour is exactly what it was,
  which is the point: most streams here are not repositories, and a check that
  cannot run must not change its answer.

## 4.18.1

- The generated block left two blank lines where the pointers go when a kb has
  neither a charter nor a snapshot — which is every kb on its first day, and the
  state `route` is most often run in. The newline sat in the template rather
  than in the value, so an empty group could not collapse. Found by reading a
  filled-in entry point in another stream, not by any check: nothing here
  compares whitespace, and nothing should.

## 4.18.0

- **The entry point kept itself up to date with nothing.** `kb add` rebuilt the
  index inside `kb/` and left `AGENTS.md` at the project root naming a snapshot
  that a later save had superseded, with a note count to match. Nothing reported
  it: every staleness check kb had looked inside the notes directory, and this
  file sits outside it. The one copy of those facts a fresh session reads first
  was the one copy allowed to rot.

  `kb sync` now refreshes that block, so `kb add` and therefore every save carry
  it along — the same treatment the index has always had, for the same derived
  facts. Only between the markers, and only when the markers are there: a file
  at the project root that kb did not write is still never touched, by this or
  anything else.

  Drift reaching `check` now means `sync` was not run — front matter edited by
  hand, or the block itself — and it reads as the finding it is, worded like the
  stale index table it mirrors.

- `shipped_leaks()` looked for a path into this checkout with `"$SRC[...]"`,
  which is how an array index is written, so shellcheck read it as one (SC1087,
  its only error-level finding here). It worked by accident — `SRC` is a plain
  string and the brackets stayed literal — and a construct that only works by
  accident is one refactor away from not. Braces, and an unused `base` dropped
  from the same function. The detector was re-exercised against both kinds of
  planted leak, a checkout path and a file that never installs, since a fix
  inside a check that is not re-run on broken input is not a verified fix.
  `install.sh` was validated at the same time and is clean outright.

## 4.17.0

- **`release.sh check` now runs the tool before calling a release agreed.**
  Every check it had compared a record with a record; the unit tests build a
  world per case, one command at a time. Three of the four releases on
  2026-09-13 fixed a defect that needed neither — a directory with a decision
  already taken, or a second command run after a first — and both were found by
  hand, after shipping, on a real directory.

  `smoke()` copies the live kb into `mktemp`, backdates it, makes a repository
  of it and runs the sequence a session actually uses: `route`, `verify`,
  `local`, `route`. It names the two regressions it exists to catch rather than
  reporting a generic failure. Nothing touches the real notes: a copy, a
  redirected registry, and a delete guarded on a path this function created.

  The backdating is the part that earns its keep. The first version of this gate
  **passed** with the 4.16.3 defect deliberately put back, because it copied
  notes written minutes earlier and `verify` only calls work "ahead of the
  notes" past `UNWRITTEN_HOURS`. A fixture in which the condition cannot arise
  is a green run carrying no information. The defect had originally surfaced on
  a stream whose notes were 94 hours old.

- **A `Sequence` class in the tests, one fixture carried through several
  commands.** Same reasoning, the other half of the gate: state has to survive
  from step to step, since that is the only condition under which either defect
  exists. It also pins the finding *clearing* — a pointer and its notes agreeing
  again silences the report, rather than the warning being permanent once seen.

## 4.16.3

- **`verify` counted `route`'s own output as work that had outrun the notes.**
  The two files kb writes are newer than every note by construction, so running
  `route` guaranteed the next `verify` would report them — naming the two files
  it had just created as evidence the work had moved on. Found on a stream that
  is not a git repository, which is where that check matters most: four of six
  live streams here are not repositories, and a check that cannot run reads as a
  check that passed.

  The same lesson as the overview and the link check in 4.15.4: a set assembled
  for one purpose cannot be reused for a second without asking whether the
  members still belong. The entry point is a pointer to the notes rather than
  the work, and it already has two findings of its own — empty slots and the
  context budget — so it is excluded from the one about the work.

## 4.16.2

- **A committed entry point pointing at excluded notes is now reported.** Found
  by running `kb route` on this repository, which is the only place the two
  halves meet: the notes here are deliberately kept out of git and the file
  `route` writes is not, so every clone would have received an `AGENTS.md`
  promising thirteen notes in a directory that is not there.

  Each half is defensible alone — local notes are the right call for a scratch
  stream, a shared entry point is the right call for a repository — and only the
  combination is broken. That is why nothing else would have caught it: no check
  here compares a decision about the notes with a decision about a file outside
  them. `route` now asks git about both and says which way to resolve it, commit
  the notes or exclude the pointer as well. It does not choose.

- The entry point was verified the one way that counts: generated for this
  repository, filled in, then read cold from Codex with the notes directory
  explicitly off limits. It recovered the project, its boundaries, all four check
  commands and the definition of done, including the release gate and the
  requirement to exercise a check against broken input — from `AGENTS.md` alone,
  on a model that had never loaded this skill.

## 4.16.1

- The restore half still described the previous release. 4.16.0 changed what
  `kb brief` prints and what `kb verify` finds, and only the save half was
  updated — so `references/restore.md` listed the index, the snapshot and the
  plans, with no charter among them, and gave no reading for either of the two
  new `verify` findings. The tool was right and the instructions beside it were
  a version behind, which is the arrangement most likely to be believed.

  Three edits, all of them saying what the output already contains: the charter
  is printed in full and **before** the snapshot, because a list of what is done
  means nothing to a reader who does not yet know what the work is for; the
  briefing template gains a "what this is" line, omitted rather than inferred
  when there is no charter; and the two entry-point findings — empty `kb:fill`
  slots, the 200-line budget — are marked as relay-only, since the answers
  belong to the human and the prose that overruns is theirs.

## 4.16.0

- **`charter`, a sixth kind.** A `state` says where the work stands and a `plan`
  says what comes next. Neither says what the work is *for*, where its boundaries
  are, or what is deliberately not being built — so a direction rejected months
  ago gets proposed again by whoever arrives next, and the reasoning has to be
  rebuilt from memory every time. One per kb: `add` refuses a second, because two
  charters split the answer to "what are we building" and, unlike two snapshots,
  carry no date to pick a winner by. `check` reports a pair written by hand.
  Printed by `brief` *before* the snapshot, on the grounds that a list of what is
  done and open means nothing to a reader who does not yet know what it is for.
  Re-check age 365 days — direction is meant to outlive a release, and flagging
  it sooner would train the reader to skip the whole report.

- **`kb route` — an entry point at the project root.** Everything in this tool
  assumed somebody would run `kb brief`. Nobody who does not already know the
  notes exist ever does, which made a kb invisible to exactly the reader who
  needs it most: a fresh session, another assistant, a new person. What every
  agent does read is the file at the root of the repository.

  Two files, one source. Claude Code reads `CLAUDE.md` and *not* `AGENTS.md`
  (verified against Anthropic's own memory documentation, which contradicts the
  common claim that it reads both); Codex and Opencode read `AGENTS.md`. So the
  content lives in `AGENTS.md` and `CLAUDE.md` holds one line, `@AGENTS.md` —
  the pattern Anthropic documents for this case. Detecting which assistant is
  running and writing only its file was considered and dropped: it breaks on the
  move that makes the feature worth having, which is starting in one tool and
  continuing in another. A symlink was dropped for needing Administrator or
  Developer Mode on Windows, where this ships an installer.

  Only what kb can derive goes between the markers. Check commands and the
  definition of done sit outside them, because kb does not know them and a
  placeholder inside the block would be erased on the next run. An existing
  `AGENTS.md` with no markers is refused rather than rewritten; an existing
  `CLAUDE.md` is never edited, only told what line to add. Those placeholders
  are now a `verify` finding too: `route` names them in the turn that wrote the
  file and nobody sees that message again, so an entry point promising an agent
  a way to check its work and holding a comment instead would rot in silence.

  `/kb save` runs it unasked in the one case where nothing can be damaged — the
  kb was created this turn and the project root has no `AGENTS.md`. Elsewhere it
  is offered, because that file belongs to somebody. The condition is announced
  by `kb add` in its own output rather than asked for in the skill's prose: four
  rewrites of an instruction in this repository produced four different failures,
  and a line in output the caller already reads does not have that problem.

- **A context budget on that entry point, advisory both ways.** Note thresholds
  are generous on purpose: a note is read when someone opens it, so length costs
  nothing until then. This file is the opposite — expanded into the context
  window at every session start and paid for on every request — so the 200-line
  rule for always-loaded instruction files applies to it, measured as the sum of
  both files, since the import brings one in alongside the other. `route` and
  `verify` report the overrun. Neither trims: what overruns is prose a human
  wrote, and silently shortening it is the edit this tool refuses everywhere
  else. Counted with `splitlines()` rather than the note counter's
  `count("\n") + 1`, which overstates a newline-terminated file by one — nobody
  notices that at a 400-line advisory and everybody would at 200.

- **`kb local`, and the question that precedes it.** Notes created inside a git
  repository are committed by default, and nobody chooses that — `git add -A`
  does. Scaffolding a kb now says so once, at the only moment the question can
  arise, and `kb local` writes `.git/info/exclude`. Not `.gitignore`: that file
  is itself committed, so it imposes one person's choice on everyone who clones.
  Nothing is stored about the answer — `kb status` asks git, because a stored
  flag is a second copy of a fact git already owns and the two part company at
  the first edit of an ignore rule. Refused once the notes are tracked, where an
  exclude rule would report success and change nothing.

## 4.15.4

- A note could not cite the overview. `load_notes()` skips `00-overview.md` on
  purpose — it has no kind and belongs in no generated table — and the same set
  was doing double duty as "files that exist" for the link check. So a note
  writing `` `00-overview.md` `` was told it links a missing file, and the file
  in question is the one `check` separately insists must be present and filled
  in. Found while writing a state note that pointed a reader at the map.

  The fix is one term: the overview joins `known`. Nothing else moves — the
  generated table still comes from notes alone, and a name listed in
  `supersedes:` is still history rather than a broken link. Two cases added: a
  note citing the overview, and the overview citing itself, both of which fail
  on the previous version.

## 4.15.3

- A title written the way strict YAML requires kept its quotes. The block is not
  YAML and never was — `---` fences and a split on the first colon — but it
  looks like one, so a value containing `": "` gets quoted by whoever edits it by
  hand, and the pair travelled verbatim into the index row. That row is what a
  reader sees before opening any file, and nothing in `check` reads the first
  character of a title, so the table was the only place it showed. Found while
  writing a `recipe` whose title had a colon in it. One pair of surrounding
  quotes is now dropped at parse time; quotes anywhere else in the line are left
  alone, and `kb add` still writes the value unquoted.

## 4.15.2

- Two facts in the documentation had gone stale over a day of releases, in all
  six files at once. The installer no longer copies aside every file it
  replaces — only content the repository does not already hold — and `verify`
  has a third finding, work that outran the notes. Both now say so, in both
  languages.

## 4.15.1

- Removing the note-numbering rule left `current_state` computed in `verify` and
  never used — the kind of leftover that has the next reader looking for the
  purpose of a line that has none. Gone, and the one case the drift check cannot
  answer is now named where it is skipped: a flat layout, where the notes and
  the work are the same files.

## 4.15.0

- The rule from 4.7.0 — notes numbered above the current snapshot — is gone. It
  fired on all three real kbs that have a snapshot, because an ordinary save
  writes a note and is not required to write a new `state`: the flag lit after
  every save. One true finding in its life, a snapshot claiming there were no
  tests with `07-tests.md` beside it, against a permanent glow.
- What remains says the same thing more directly: work went on and no note was
  written. It looks at the work rather than at the numbering of notes, and it
  measured quiet on the kbs where the notes are current.

## 4.14.2

- `save` requires the "what would they run" block to hold read-only commands
  only. An assistant told to brief and not to act read one and ran it — harmless
  there, because those commands only read. Somewhere else the same block would
  hold a `terraform apply`. The rule is not "write no commands": the block is
  what makes a note usable. Destructive steps are described in prose, never
  written as a line someone can lift and run.

## 4.14.1

- The drift rule added in 4.12.0 fired on every active day: notes written, a
  release shipped ten minutes later, and the next session opened with a
  suspicion nobody could act on — the false-positive ratio this project refuses
  to ship, found by a reader who said as much. It now compares the newest work
  against the newest *note* rather than the snapshot, and only past an hour. The
  claim narrows to what is worth saying: work went on and produced no note.

## 4.14.0

- `restore` begins with `kb brief` and nothing else. It used to open with three
  commands whose answers had to be held together, then a choice of which files
  to read — four chances to skip one, and the one skipped was `verify`, the only
  one that knows whether the notes still describe the work. `brief` does all of
  it deterministically and costs what reading the index and the snapshot costs
  anyway.
- The two halves are named as belonging to different parties: the tool shows the
  notes, the reader already has them, and the assistant's only job is saying
  what follows. Both failures seen this week come from doing one half — a
  retelling with an error in it, or a sentence confirming the output was
  verbatim and nothing more.

## 4.13.0

- `brief` runs `check` and `verify` itself and prints their verdict above the
  notes. Three commands to answer one question is three chances to skip the
  third, and the third is the one that knows whether the notes still describe
  the work — a stale kb must not read like a current one because nobody typed
  the last command.

## 4.12.0

- `verify` reports files in the work stream that are newer than the current
  snapshot. Every other check compares notes with notes — index against front
  matter, links against files, snapshots against each other — so a kb stays
  spotless while describing a state the work left seven releases ago. That is
  the most common drift there is and the only one nothing could see. Found by a
  reader who went and read the log, which nothing had asked him to do.
- Modification times, not git: four of six real work streams here are not
  repositories, and "cannot check" reads as "fine". Measured on the three that
  have a snapshot — one flagged, and it was the real one; the other two, where
  the work stopped before the snapshot was written, stayed quiet. Times are not
  history, a checkout moves them, so this is a suspicion and never a `check`.

## 4.11.3

- The line at the top of `brief` asks for both halves. "Report what it said"
  produced a paraphrase with an error in it — four releases rendered as five
  numbers. "Do not summarise it" produced the opposite failure: the output sat
  in a collapsed block and the assistant answered with one sentence saying the
  output above was verbatim, having read nothing. The display and the
  understanding are done by different parties, so both have to be asked for:
  the notes are shown by the tool, and what they mean for the work now is said
  after them.

## 4.11.2

- `brief` opens by telling whoever relays it not to summarise. `SKILL.md`
  already said a named command is run and reported, and an assistant summarised
  the output anyway — rendering four releases as "four releases (4.7.1, 4.7.2,
  4.8.0, 4.8.1, 4.9.0)", five numbers under the word four, which is the class of
  error the verbatim output exists to prevent. A rule in a file that may not be
  loaded is weaker than a line in the output that certainly is.

## 4.11.1

- `brief` lists the `plan` notes first and says the steps are in them. A
  snapshot answers where things stand; work that is sequenced but not yet done
  lives in a plan, and in a kb of twenty notes a plan listed among the
  references is a plan nobody opens. Tried on a real one: the two plans, one of
  them the working plan for the whole migration, sat eleventh and fourteenth in
  an undifferentiated list.
- They are named, not printed: one of those files is nineteen thousand tokens,
  several times the whole briefing.

## 4.11.0

- `kb brief` — the overview and the current snapshot printed verbatim, plus why
  that snapshot is the current one and a list of every other note by the question
  it answers. No model in the loop: the same files produce the same bytes.
  `restore` is a briefing — selective by design, phrased by whoever writes it —
  which is the wrong shape for "show me what the notes say", the question asked
  when work resumes after days away.
- `status` and `brief` say why a snapshot is current instead of only naming it.
  The rule is the latest date in a filename, ties broken by note number; with
  three snapshots on one day the date column shows the same value three times
  and the answer reads as arbitrary unless the tie-break is printed with it.

## 4.10.1

- The rule about stale numbers did not cover the place they do most harm: the
  block that says what to expect from a command. "Run this, expect 62 tests"
  invalidates itself on the next test written, and it is read as current by the
  one person looking at the number and the command together. `save` now asks for
  the shape of a good result — `OK`, `clean`, an empty output — not its size.

## 4.10.0

- `release.sh check` refuses to call a release ready when a shipped file names
  something that exists only here: a path into this checkout, a script of ours
  that is never installed, a version out of this changelog. Four times a local
  detail has reached a file written for other people, and every one was found by
  a reader rather than by the release.
- Not a word list — the test is whether the thing named exists here and ships.
  Verified against the text that leaked: two findings, and the current files
  come back clean. Two rules of its own were wrong on the first run: a bare
  `tests` matched the English word in prose, and a word-boundary pattern missed
  `./release.sh`, which is how the leak was actually written.

## 4.9.2

- The rule added in 4.9.1 illustrated itself with this repository's own release
  script and a version number from its changelog. `references/save.md` ships to
  every user in three assistants; none of them has that script. The rule stands,
  the example no longer names anything that exists only here.

## 4.9.1

- `save` says a number a command can print belongs beside that command, and
  never in a title. A version, a file count, a replica count: true when typed,
  and nothing tells the reader when it stops being true. "Released 4.8.1" was
  wrong twenty minutes later — found by a reader in another harness, from a
  title the index shows to someone who opens nothing.

## 4.9.0

- `kb add` refuses a title another note already carries, and `check` reports the
  ones written before that. The title IS the index row and that column answers
  "what do I need?" — answered twice identically it answers nothing. Three
  snapshots taken in one day looked exactly like that: same title, same date in
  the name, told apart only by a number that means nothing to a reader.
- Refused at creation rather than reported later: at that moment the writer
  knows what distinguishes the two, and ten notes later nobody does. Measured
  over 43 real notes in six directories — one group flagged, and it was real.

## 4.8.1

- With no assistant installed, `check` said "installed copies: 0, all at 4.8.0"
  — a check that compared nothing, worded as one that passed. It now says
  nothing was there to compare. A fresh clone is the normal case for that.

## 4.8.0

- `release.sh check` compares every installed copy on the machine against the
  source — the three assistant directories, plus anything named in `KB_MIRRORS`.
  A copy that is behind is a copy that will be read: a config canon holding its
  own mirror of the skill sat two releases behind twice in one evening, and both
  times a reader found it a day later, not the release.
- Machine-specific paths go in `.release.local`, which is not tracked. A public
  repository has no business knowing where anyone keeps their config.

## 4.7.2

- `*.bak.*` is ignored. `install.sh` and any hand edit of a live file leave
  timestamped copies; untracked, they hide the one thing `git status` is for —
  a change nobody meant to make. An outside reader found exactly that: a stray
  `install.sh.bak.*` against a snapshot promising an empty `git status`.

## 4.7.1

- `install.sh` backs up an overwritten file only when its content is NOT in the
  source repository. A backup of something `git checkout` can produce is worth
  nothing: two days of releases left 172 of them across three assistants, every
  one byte-identical to a tagged version, burying the four files actually
  installed. A hand edit — the one thing git cannot give back — is still copied
  aside, and the message says which case it was.

## 4.7.0

- `verify` reports the topics written after the current `state`. The snapshot
  never saw them, and it is what `restore` reads as "the situation now" — a
  briefing built from a file that predates the work reads as current and is not.
  Numbers are exact where dates are not: this happens inside one day and
  `updated` counts days, so every date variant of the rule was measured and
  found nothing.
- In `verify` and never in `check`: the snapshot may well still hold, and only
  the reader can say. Measured over the three real kbs that have a `state`: 3
  flags, one of them a snapshot that claimed there were no tests while
  `07-tests.md` sat next to it.

## 4.6.1

- Two sections in `save.md` were numbered as steps they were not: "Step 2 —
  append or new file" and "Step 3 — write the title" both explain how to carry
  out step 3. They are now "Inside step 3 — …". A pointer that misroutes is the
  defect this project exists to prevent; it had one of its own.

## 4.6.0

- `save` gets a fifth step: grep the subject of what changed across the whole kb
  before `check`. A note is written true and goes false when the world moves, and
  nothing in the tool can see that — `check` compares notes with each other,
  never a sentence with the world. The case: tests were added, a note about them
  written, the `state` updated, and a third note kept saying "there are no tests"
  — in the file the index recommends for "I am about to change the code".
- Automating the judgement was measured and refused: an absence-phrase check
  fired 20 times over 34 real notes, effectively none of them stale prose.

## 4.5.0

- `tests/test_kb.py` — 59 tests, standard library only, each run in a temporary
  directory with its own `HOME` and `KB_REGISTRY`. They cover the guards and the
  bugs that shipped once; each regression names its version. Whether a note is
  *useful* stays unchecked, deliberately.
- `--dir` is accepted after the subcommand as well as before it. `kb check --dir
  X` used to exit 2 with `unrecognized arguments` — including the order the
  tool's own error message recommends, `kb init --dir <path>`. Found by the
  tests on their first run.

## 4.4.0

- `kb add` writes headings for the kind: a `decision` gets "what was rejected"
  and "when to revisit", a `reference` gets "where it lives" and "what breaks
  silently". `kind` said when a note expires and never what belongs in it, so
  bodies filled with reasoning and skipped location.
- `check` reports a heading left unanswered. Deleting one is a decision;
  leaving it blank is not.

## 4.3.0

- `save` ends by asking whether someone could *work* from the notes or only
  understand them, and requires anything missing to be named rather than quietly
  left out. Twice an outside reader found the same shape of gap: plenty of
  *why*, nothing about *where*.

## 4.2.0

- `check` reports two things `restore` reads and nothing made `save` write: an
  overview still holding its placeholder, and a kb of three or more notes with
  no `state`. The halves disagreed in silence — a briefing said "the situation
  now" with nothing to take it from.

## 4.1.0

- `release.sh check` compares HEAD against the tag. The three records could
  agree while the tag sat behind, and "agreed" read as "released" — five commits
  of release machinery once sat unreleased under that word.
- Tags carry their changelog section, so `git tag -n99` answers what changed.

## 4.0.2

- A save that finds its earlier note missing writes it again and says so, rather
  than producing a theory about what removed it.

## 4.0.1

- `kb add --dir <fresh directory>` scaffolded nothing and ended in a traceback.
  A `--dir` with no notes in it now behaves like an empty working directory.

## 4.0.0 — breaking

- **kb does not touch a directory you are not standing in.** Every command
  taking `--dir` refuses a path outside the current one, reading included.
  `KB_ALLOW_OUTSIDE=1` restores the sweep for cron jobs that need it.

## 3.2.0

- `save` leads with a five-step procedure; the prose behind it is demoted to
  reasons, read when a step is ambiguous.

## 3.1.1

- The check for an existing note is two `ls` in the stream's own directory.
  Not a filesystem search.

## 3.1.0

- `kb streams` reads only sessions bound to the current directory. It used to
  take the newest transcript on the machine, which meant reporting another
  project's work.
- Default rose to five sessions per source.

## 3.0.1

- The rule against concluding "nothing to save" from memory is stated in
  `SKILL.md` as well, since harnesses differ on whether they load a skill's
  reference files.

## 3.0.0 — breaking

- Writing is confined to the working directory: `add`, `sync`, `adopt`, `hook`
  refuse a `--dir` outside it.

## 2.9.0

- `$HOME`, any directory on `PATH` and the system roots are refused as places to
  scaffold notes.
- Restored: with no kb anywhere, creating one is not decided silently.

## 2.8.0

- The five kinds and the writing rules move from `SKILL.md` into
  `references/save.md`. `/kb check` costs 30% less, `/kb restore` 19%.

## 2.7.0

- `adopt` verifies each backup against the file it guards, then removes it.
  `--keep-backups` restores the old behaviour.

## 2.6.0

- `kb streams` — which directories a session touched, read from the harness's
  own transcript rather than from recall. Handles Claude Code, Codex and
  Opencode without external helpers.

## 2.5.0

- The work-stream list comes from the transcript, not from memory of the
  session.

## 2.4.0

- A claim about the system gets a command before it gets written; a `decision`
  gets a search for an existing answer first.

## 2.3.0

- One session often touches several work streams. `save` enumerates them and
  asks which to write, instead of assuming the directory it happens to be in.

## 2.2.0

- `supersedes:` marks both index rows — `decision ⤺ 01` on the replacing note,
  `⤺ (reversed by 03)` on the replaced one.

## 2.1.0

- `check` follows links between notes, not only from the overview.
- `supersedes:` earns a job: a name declared superseded is history, not a broken
  link.
- `adopt` registers the directory it retrofits; `list --prune` stops printing a
  hint that repeats the command being run.

## 2.0.0

- The two skills merge into one directory and the CLI ships inside it — nothing
  depends on `PATH` or on `~/.local/bin`, which does not exist on Windows.
