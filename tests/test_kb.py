#!/usr/bin/env python3
"""Tests for the kb CLI. Standard library only, like the tool itself.

    python3 tests/test_kb.py            all of it, a few seconds
    python3 tests/test_kb.py -v         one line per test
    python3 tests/test_kb.py Guards     one group

What is covered, and why these and not others: every case below is either a
guard the tool exists to enforce, or a bug that actually shipped once. The
regressions have their version in the docstring — `kb add --dir <fresh>` ended
in a traceback (4.0.1), `streams` read another directory's transcript (3.1.0),
Codex support was a claim no one had run (2.6.0). Each was found by a human
hitting it.

Not covered, deliberately: whether a note is *useful*. That was tried, measured
on nineteen real notes, and abandoned — see kb/02-guards-beat-prose.md.

Every run is confined to a temporary directory with its own HOME and its own
KB_REGISTRY, so the machine's real notes and registry are never touched. PATH is
cut to /usr/bin:/bin, which keeps gitleaks and trufflehog out of the run: the
secret tests are about the built-in patterns, and an external scanner would make
the result depend on what happens to be installed.
"""
import importlib.machinery
import importlib.util
import json
import re
import os
import shutil
import subprocess
import sys
import tempfile
import time
import unittest
from datetime import date, timedelta
from pathlib import Path

REPO = Path(__file__).resolve().parent.parent
KB = REPO / "skills" / "kb" / "scripts" / "kb"


def load_kb_module():
    """Import the CLI as a module. It has no .py suffix, hence the loader.

    Without dont_write_bytecode the loader caches the compiled module beside
    the source, in skills/kb/scripts/__pycache__/ -- the directory that ships.
    Every class run by tests/run.sh wrote it again, mid-run, while Shipped was
    scanning that directory for paths of this machine, and found one in the
    .pyc: the suite failed or passed by timing."""
    sys.dont_write_bytecode = True
    loader = importlib.machinery.SourceFileLoader("kb_cli", str(KB))
    spec = importlib.util.spec_from_loader("kb_cli", loader)
    mod = importlib.util.module_from_spec(spec)
    loader.exec_module(mod)
    return mod


kb_cli = load_kb_module()


class Base(unittest.TestCase):
    def setUp(self):
        self.tmp = Path(tempfile.mkdtemp(prefix="kbtest-"))
        self.home = self.tmp / "home"
        self.home.mkdir()
        self.proj = self.tmp / "proj"
        self.proj.mkdir()

    def tearDown(self):
        shutil.rmtree(self.tmp, ignore_errors=True)

    def kb(self, *argv, cwd=None, expect=None, env=None):
        environ = {
            "HOME": str(self.home),
            "KB_REGISTRY": str(self.tmp / "registry.txt"),
            "PATH": "/usr/bin:/bin",
            "LC_ALL": "C.UTF-8",
            "PYTHONIOENCODING": "utf-8",
        }
        environ.update(env or {})
        # None means "unset this one", which is the only way to ask what the
        # tool does when a variable is absent rather than merely different.
        environ = {k: v for k, v in environ.items() if v is not None}
        res = subprocess.run(
            [sys.executable, str(KB), *argv],
            cwd=str(cwd or self.proj), env=environ,
            capture_output=True, text=True, timeout=120)
        if expect is not None:
            self.assertEqual(
                res.returncode, expect,
                f"\n$ kb {' '.join(argv)}\nexit {res.returncode}, "
                f"expected {expect}\n--- stdout ---\n{res.stdout}"
                f"\n--- stderr ---\n{res.stderr}")
        return res

    # helpers ---------------------------------------------------------------

    def make_kb(self, cwd=None):
        self.kb("init", cwd=cwd, expect=0)
        return (cwd or self.proj) / "kb"

    def write_note(self, root, name, kind="reference", title=None,
                   updated=None, body="text", supersedes=None):
        # Derived from the filename, because two notes promising the reader the
        # same thing is now a finding of its own.
        title = title or name.removesuffix(".md")
        fm = ["---", f"title: {title}", f"kind: {kind}",
              f"updated: {updated or date.today().isoformat()}"]
        if supersedes:
            fm.append(f"supersedes: {supersedes}")
        fm += ["---", "", f"# {title}", "", body, ""]
        path = root / name
        path.write_text("\n".join(fm), encoding="utf-8")
        return path

    def fill_overview(self, root):
        """Answer the placeholder so `check` has nothing to say about it."""
        text = (root / "00-overview.md").read_text(encoding="utf-8")
        text = text.replace(
            "<!-- one paragraph: what the work is, where it ends, "
            "what does NOT go here -->",
            "The logging pipeline. Cluster work does not go here.")
        (root / "00-overview.md").write_text(text, encoding="utf-8")


# ── the guards: why the rules live in the binary ────────────────────────────

class Guards(Base):
    """Confinement. Prose asking for this was evaded four times, each by a
    different wording of the same judgement; the binary is not persuadable."""

    def test_write_outside_cwd_refused(self):
        other = self.tmp / "other"
        other.mkdir()
        res = self.kb("add", "x", "--kind", "state", "--dir", str(other / "kb"))
        self.assertNotEqual(res.returncode, 0)
        self.assertIn("outside", res.stderr)
        self.assertFalse((other / "kb").exists(), "refused but wrote anyway")

    def test_read_outside_cwd_refused(self):
        """Reading is confined too: a tool that reaches anywhere gets used to."""
        other = self.tmp / "other"
        other.mkdir()
        self.make_kb(cwd=other)
        res = self.kb("check", "--dir", str(other / "kb"))
        self.assertNotEqual(res.returncode, 0)
        self.assertIn("outside", res.stderr)

    def test_allow_outside_env_lifts_it(self):
        """The escape exists for cron, and says so in the environment."""
        other = self.tmp / "other"
        other.mkdir()
        self.make_kb(cwd=other)
        self.kb("status", "--dir", str(other / "kb"),
                env={"KB_ALLOW_OUTSIDE": "1"}, expect=0)

    def test_filesystem_root_authorises_nothing(self):
        """Standing at / would otherwise put every path 'under' the cwd."""
        res = self.kb("init", cwd="/")
        self.assertNotEqual(res.returncode, 0)
        self.assertIn("authorises nothing", res.stderr)

    def test_home_directory_refused(self):
        """Real incident: notes about a project landed in $HOME."""
        res = self.kb("init", cwd=self.proj,
                      env={"HOME": str(self.tmp)})
        self.assertNotEqual(res.returncode, 0)
        self.assertIn("home directory", res.stderr)

    def test_directory_on_path_refused(self):
        """Real incident: a kb created among sixty executables in ~/.local/bin."""
        res = self.kb("init", cwd=self.proj,
                      env={"PATH": f"/usr/bin:/bin:{self.proj}"})
        self.assertNotEqual(res.returncode, 0)
        self.assertIn("PATH", res.stderr)

    def test_dir_pointing_at_a_file_is_refused(self):
        """`--dir <file>` reached `iterdir()` and ended in a traceback."""
        f = self.proj / "afile"
        f.write_text("x\n", encoding="utf-8")
        res = self.kb("add", "n", "--kind", "reference", "--title", "t",
                      "--dir", str(f))
        self.assertEqual(res.returncode, 1)
        self.assertIn("is a file, not a directory", res.stderr)
        self.assertNotIn("Traceback", res.stderr)
        # The override says "this directory is for the notes"; it cannot say
        # that about a file, so it must not turn the refusal into a `mkdir`
        # failure one frame later.
        res = self.kb("add", "n", "--kind", "reference", "--title", "t",
                      "--dir", str(f), env={"KB_ALLOW_EXISTING": "1"})
        self.assertEqual(res.returncode, 1)
        self.assertIn("is a file, not a directory", res.stderr)

    def test_system_directory_refused(self):
        res = self.kb("init", cwd="/tmp")
        self.assertNotEqual(res.returncode, 0)
        self.assertIn("system directory", res.stderr)
        self.assertFalse(Path("/tmp/kb").exists())


# ── creating notes ──────────────────────────────────────────────────────────

class Add(Base):
    def test_empty_directory_gets_scaffolded(self):
        res = self.kb("add", "pipeline", "--kind", "reference", expect=0)
        self.assertIn("created", res.stdout)
        self.assertTrue((self.proj / "kb" / "00-overview.md").is_file())
        self.assertTrue((self.proj / "kb" / "01-pipeline.md").is_file())

    def test_fresh_dir_argument_gets_scaffolded(self):
        """4.0.1: --dir at a directory with no notes ended in a traceback."""
        target = self.proj / "sub" / "kb"
        res = self.kb("add", "x", "--kind", "reference", "--dir", str(target),
                      expect=0)
        self.assertNotIn("Traceback", res.stderr)
        self.assertTrue((target / "00-overview.md").is_file())
        self.assertTrue((target / "01-x.md").is_file())

    def test_numbers_increment_and_gaps_are_never_reused(self):
        root = self.make_kb()
        self.kb("add", "one", expect=0)
        self.kb("add", "two", expect=0)
        (root / "01-one.md").unlink()
        self.kb("add", "three", expect=0)
        self.assertTrue((root / "03-three.md").is_file(),
                        "a freed number was reused; references to it survive")

    def test_whitespace_in_slug_refused(self):
        self.make_kb()
        res = self.kb("add", "two words")
        self.assertNotEqual(res.returncode, 0)
        self.assertIn("whitespace", res.stderr)

    def test_state_gets_todays_date_in_its_name(self):
        root = self.make_kb()
        self.kb("add", "snapshot", "--kind", "state", expect=0)
        today = date.today().isoformat()
        self.assertTrue((root / f"01-snapshot-{today}.md").is_file())

    def test_unknown_kind_refused(self):
        self.make_kb()
        res = self.kb("add", "x", "--kind", "notakind")
        self.assertNotEqual(res.returncode, 0)

    def test_front_matter_and_title_written(self):
        root = self.make_kb()
        self.kb("add", "x", "--kind", "decision", "--title", "why: the choice",
                expect=0)
        text = (root / "01-x.md").read_text(encoding="utf-8")
        self.assertIn("kind: decision", text)
        self.assertIn("title: why: the choice", text)

    def test_headings_match_the_kind(self):
        """4.4.0: `kind` said when a note expires, never what belongs in it."""
        root = self.make_kb()
        self.kb("add", "d", "--kind", "decision", expect=0)
        self.kb("add", "r", "--kind", "reference", expect=0)
        decision = (root / "01-d.md").read_text(encoding="utf-8")
        reference = (root / "02-r.md").read_text(encoding="utf-8")
        self.assertIn("## When to revisit", decision)
        self.assertIn("## What was rejected and why", decision)
        self.assertIn("## Where it lives", reference)
        self.assertNotIn("When to revisit", reference)
        self.assertIn("kb:fill", decision)

    def test_a_title_already_taken_is_refused(self):
        """The index column answers "what do I need?" — twice identically it
        answers nothing. Three snapshots in one day looked exactly like that."""
        self.make_kb()
        self.kb("add", "a", "--title", "what is done and what is open", expect=0)
        res = self.kb("add", "b", "--title", "what is done and what is open")
        self.assertNotEqual(res.returncode, 0)
        self.assertIn("already promises the reader", res.stderr)
        self.assertFalse((self.proj / "kb" / "02-b.md").exists(),
                         "refused but created the file anyway")

    def test_supersedes_must_name_a_file_that_is_here(self):
        """A typo used to disable the mechanism without one message: the index
        drops a reference it cannot resolve, and `check` reads the same name as
        a retired file and allows links to it."""
        self.kb("add", "one", "--kind", "decision", "--title", "one", expect=0)
        res = self.kb("add", "two", "--kind", "decision", "--title", "two",
                      "--supersedes", "01-nope.md")
        self.assertEqual(res.returncode, 1)
        self.assertIn("01-nope.md", res.stderr)
        self.assertFalse((self.proj / "kb" / "02-two.md").exists())

    def test_supersedes_a_file_that_is_here_is_accepted_and_marked(self):
        self.kb("add", "one", "--kind", "decision", "--title", "one", expect=0)
        self.kb("add", "two", "--kind", "decision", "--title", "two",
                "--supersedes", "01-one.md", expect=0)
        overview = (self.proj / "kb" / "00-overview.md").read_text(encoding="utf-8")
        self.assertIn("⤺", overview)

    def test_a_different_title_is_fine(self):
        self.make_kb()
        self.kb("add", "a", "--title", "morning: before the tests", expect=0)
        self.kb("add", "b", "--title", "evening: after the release", expect=0)


# ── the generated index ─────────────────────────────────────────────────────

    def test_add_takes_the_body_at_creation(self):
        root = self.make_kb()
        body = self.tmp / "body.md"
        body.write_text("First paragraph.\n\n## A section\n\nText.\n",
                        encoding="utf-8")
        self.kb("add", "note", "--kind", "recipe", "--title", "a trap",
                "--body-file", str(body), expect=0)
        # Without this the note is created empty and overwritten whole: two
        # round trips, and in a long session a round trip costs the whole
        # context again -- measured at ~105k against 16 calls for one save.
        text = (root / "01-note.md").read_text(encoding="utf-8")
        self.assertIn("First paragraph.", text)
        self.assertIn("## A section", text)
        self.assertNotIn("kb:fill", text)
        self.assertEqual(text.count("# a trap"), 1)

    def test_a_body_repeating_the_heading_does_not_double_it(self):
        root = self.make_kb()
        body = self.tmp / "body.md"
        body.write_text("# a trap\n\nText.\n", encoding="utf-8")
        self.kb("add", "note", "--kind", "recipe", "--title", "a trap",
                "--body-file", str(body), expect=0)
        # Two `# ` lines for one index row is what a reader sees otherwise.
        self.assertEqual(
            (root / "01-note.md").read_text(encoding="utf-8").count("# a trap"), 1)

    def test_without_the_flag_the_skeleton_is_still_written(self):
        root = self.make_kb()
        self.kb("add", "note", "--kind", "recipe", "--title", "a trap", expect=0)
        self.assertIn("kb:fill",
                      (root / "01-note.md").read_text(encoding="utf-8"))


    def test_a_relative_dir_still_names_the_project(self):
        # `Path(".kb").parent` is `Path(".")`, whose name is the empty string —
        # so the overview came out titled `# `, carrying nothing. `--dir .kb` is
        # the ordinary way to type it, which is how this shipped.
        self.kb("add", "note", "--kind", "recipe", "--title", "t",
                "--dir", ".kb", expect=0)
        first = (self.proj / ".kb" / "00-overview.md").read_text(
            encoding="utf-8").splitlines()[0]
        self.assertIn(self.proj.name, first)

    def test_one_h1_per_note_whatever_the_body_says(self):
        root = self.make_kb()
        body = self.tmp / "body.md"
        body.write_text("# its own heading\n\nText.\n", encoding="utf-8")
        res = self.kb("add", "note", "--kind", "recipe", "--title", "a trap",
                      "--body-file", str(body), expect=0)
        text = (root / "01-note.md").read_text(encoding="utf-8")
        self.assertEqual(len([l for l in text.splitlines()
                              if l.startswith("# ")]), 1)
        self.assertIn("# a trap", text)
        # Dropping it silently would lose the only thing it said.
        self.assertIn("its own heading", res.stderr)


    def test_notes_are_found_from_a_subdirectory(self):
        root = self.make_kb()
        deep = self.proj / "src" / "deep"
        deep.mkdir(parents=True)
        # Work happens in a subdirectory far more often than in a project root,
        # and every command run from one used to report no notes at all.
        out = self.kb("status", cwd=deep, expect=0).stdout
        self.assertIn(str(root), out)

    def test_a_save_from_a_subdirectory_joins_the_stream(self):
        root = self.make_kb()
        sub = self.proj / "src"
        sub.mkdir()
        self.kb("add", "note", "--kind", "recipe", "--title", "t", cwd=sub,
                expect=0)
        # A second kb down there would split the notes in two.
        self.assertTrue((root / "01-note.md").is_file())
        self.assertFalse((sub / "kb").exists())

    def test_the_walk_stops_at_the_repository_root(self):
        outer = self.make_kb()
        inner = self.proj / "vendor" / "other"
        inner.mkdir(parents=True)
        subprocess.run(["git", "init", "-q", "."], cwd=str(inner),
                       capture_output=True,
                       env={"HOME": str(self.home), "PATH": "/usr/bin:/bin"},
                       timeout=60)
        # Outside the repository is another project, whose notes are not ours.
        res = self.kb("status", cwd=inner)
        self.assertNotEqual(res.returncode, 0)
        self.assertNotIn(str(outer), res.stdout)

    def test_the_refusal_recommends_nothing(self):
        (self.proj / "kb").mkdir()
        err = self.kb("add", "n", "--kind", "recipe", "--title", "t").stderr
        # "Put the notes in ./.kb instead" is an imperative, and it was carried
        # out twice without anybody being asked: the tool's words arrive closer
        # to the moment of acting than the skill's rule to ask.
        self.assertIn("decision for the person", err)
        self.assertIn("Ask which", err)
        self.assertNotIn("instead,", err)

    def test_the_git_question_is_worded_as_one(self):
        subprocess.run(["git", "init", "-q", "."], cwd=str(self.proj),
                       capture_output=True,
                       env={"HOME": str(self.home), "PATH": "/usr/bin:/bin"},
                       timeout=60)
        err = self.kb("add", "n", "--kind", "recipe", "--title", "t",
                      expect=0).stderr
        # As "note:" it read as information, and two sessions running applied
        # an answer given earlier for a different directory instead of asking.
        self.assertIn("UNANSWERED", err)
        self.assertIn("Ask the person", err)


class Index(Base):
    PROSE = ("The marker looks like `<!-- kb:begin lang=en git=committed -->` "
             "and ends at `<!-- kb:end -->`.")

    def overview_with_quoted_marker(self):
        """A line ABOVE the block that quotes both markers. Until the review
        of 2026-11-17 the first `kb:begin` anywhere in the text was the block:
        `sync` deleted the rest of this line and the real marker line, and
        `git_mark` read the quoted `git=committed` as the owner's decision."""
        root = self.make_kb()
        self.fill_overview(root)
        self.write_note(root, "01-a.md")
        overview = root / "00-overview.md"
        text = overview.read_text(encoding="utf-8")
        overview.write_text(text.replace("## Where to start reading",
                                         self.PROSE + "\n\n## Where to start reading"),
                            encoding="utf-8")
        return root, overview

    def test_a13_a_marker_quoted_in_prose_survives_sync(self):
        root, overview = self.overview_with_quoted_marker()
        self.kb("sync", expect=0)
        text = overview.read_text(encoding="utf-8")
        self.assertIn(self.PROSE + "\n", text)
        self.assertIn("`01-a.md`", text)
        self.assertIsNone(kb_cli.git_mark(text))
        self.kb("check", expect=0)

    def test_the_scaffold_writes_no_date_it_will_not_keep(self):
        """`Updated <today>` sat outside the markers, so no `sync` ever touched
        it: the line read as freshness and was only ever the scaffold date."""
        root = self.make_kb()
        text = (root / "00-overview.md").read_text(encoding="utf-8")
        self.assertNotIn("Updated", text)

    def test_an_old_dated_line_outside_the_block_is_a_suspicion(self):
        root = self.make_kb()
        self.write_note(root, "01-a.md")
        self.kb("sync", expect=0)
        overview = root / "00-overview.md"
        text = overview.read_text(encoding="utf-8")
        for line in ("Updated 2000-01-01.", "Обновлён 2000-01-01."):
            overview.write_text(text.replace("\n\n", f"\n\n{line}\n\n", 1),
                                encoding="utf-8")
            res = self.kb("verify", expect=3)
            self.assertIn(line, res.stdout)
            self.assertEqual(overview.read_text(encoding="utf-8").count(line), 1,
                             "verify must not rewrite the human's line")
        today = date.today().isoformat()
        overview.write_text(text.replace("\n\n", f"\n\nUpdated {today}.\n\n", 1),
                            encoding="utf-8")
        self.assertNotIn(f"Updated {today}", self.kb("verify").stdout)

    def test_table_is_regenerated_from_front_matter(self):
        root = self.make_kb()
        self.write_note(root, "01-a.md", kind="recipe", title="traps worth knowing")
        self.kb("sync", expect=0)
        text = (root / "00-overview.md").read_text(encoding="utf-8")
        self.assertIn("traps worth knowing", text)
        self.assertIn("`01-a.md`", text)
        self.assertIn("recipe", text)

    def test_prose_outside_the_markers_is_never_touched(self):
        root = self.make_kb()
        overview = root / "00-overview.md"
        text = overview.read_text(encoding="utf-8")
        overview.write_text(text + "\n## Hand-written\n\nDo not rewrite this.\n",
                            encoding="utf-8")
        self.write_note(root, "01-a.md")
        self.kb("sync", expect=0)
        after = overview.read_text(encoding="utf-8")
        self.assertIn("Do not rewrite this.", after)
        self.assertIn("## Hand-written", after)

    def test_current_snapshot_is_computed_and_earlier_ones_marked(self):
        root = self.make_kb()
        self.write_note(root, "01-state-2026-01-01.md", kind="state")
        self.write_note(root, "02-state-2026-06-01.md", kind="state")
        self.kb("sync", expect=0)
        text = (root / "00-overview.md").read_text(encoding="utf-8")
        self.assertIn("Current snapshot: `02-state-2026-06-01.md`", text)
        self.assertIn("earlier snapshot", text)

    def test_name_date_beats_updated_for_which_snapshot_is_current(self):
        """`updated` moves on a typo fix; the snapshot itself does not."""
        root = self.make_kb()
        self.write_note(root, "01-state-2026-01-01.md", kind="state",
                        updated="2026-12-31")
        self.write_note(root, "02-state-2026-06-01.md", kind="state",
                        updated="2026-06-01")
        notes = kb_cli.load_notes(root)
        self.assertEqual(kb_cli.current_state(notes).name,
                         "02-state-2026-06-01.md")

    def test_supersedes_marks_both_rows(self):
        root = self.make_kb()
        self.write_note(root, "01-old.md", kind="decision", title="old choice")
        self.write_note(root, "02-new.md", kind="decision", title="new choice",
                        supersedes="01-old.md")
        self.kb("sync", expect=0)
        text = (root / "00-overview.md").read_text(encoding="utf-8")
        self.assertIn("reversed by 02", text)
        self.assertIn("⤺ 01", text)

    def test_sync_is_idempotent(self):
        root = self.make_kb()
        self.write_note(root, "01-a.md")
        self.kb("sync", expect=0)
        res = self.kb("sync", expect=0)
        self.assertIn("already current", res.stdout)


# ── check: what it catches and what it must not ─────────────────────────────

class Check(Base):
    def clean_kb(self):
        root = self.make_kb()
        self.fill_overview(root)
        self.write_note(root, "01-a.md", kind="reference")
        self.write_note(root, f"02-state-{date.today().isoformat()}.md",
                        kind="state")
        self.kb("sync", expect=0)
        return root

    def test_clean_kb_exits_zero(self):
        self.clean_kb()
        res = self.kb("check", expect=0)
        self.assertIn("clean:", res.stdout)

    def test_stale_index_is_drift_and_sync_fixes_it(self):
        root = self.clean_kb()
        self.write_note(root, "03-late.md")
        res = self.kb("check", expect=3)
        self.assertIn("stale", res.stdout)
        self.kb("sync", expect=0)
        self.kb("check", expect=0)

    def test_missing_link_target_reported(self):
        root = self.clean_kb()
        overview = root / "00-overview.md"
        overview.write_text(
            overview.read_text(encoding="utf-8") + "\nSee `09-gone.md`.\n",
            encoding="utf-8")
        res = self.kb("check", expect=3)
        self.assertIn("09-gone.md", res.stdout)

    def test_link_between_notes_is_checked_too(self):
        root = self.clean_kb()
        note = root / "01-a.md"
        note.write_text(note.read_text(encoding="utf-8") + "\nSee `08-gone.md`.\n",
                        encoding="utf-8")
        res = self.kb("check", expect=3)
        self.assertIn("01-a.md links a missing file: 08-gone.md", res.stdout)

    def test_a_note_may_point_at_the_overview(self):
        """The overview is not a note, which once made a link to it "missing".

        load_notes() skips 00-overview.md on purpose -- it has no kind and
        belongs in no generated table -- and the same set was being used as
        "files that exist". So the one file check separately insists must be
        present was the one a note could not cite.
        """
        root = self.clean_kb()
        note = root / "01-a.md"
        note.write_text(note.read_text(encoding="utf-8") + "\nSee `00-overview.md`.\n",
                        encoding="utf-8")
        self.kb("sync", expect=0)
        self.kb("check", expect=0)

    def test_the_overview_may_point_at_itself(self):
        root = self.clean_kb()
        overview = root / "00-overview.md"
        overview.write_text(
            overview.read_text(encoding="utf-8") + "\nThis file is `00-overview.md`.\n",
            encoding="utf-8")
        self.kb("check", expect=0)

    def test_a_superseded_name_is_history_not_a_broken_link(self):
        root = self.clean_kb()
        self.write_note(root, "03-new.md", kind="decision",
                        supersedes="03-deleted.md",
                        body="Replaces `03-deleted.md`, which is gone.")
        self.kb("sync", expect=0)
        self.kb("check", expect=0)

    def test_unanswered_heading_reported(self):
        """4.4.0: deleting a heading is a decision, leaving it blank is not."""
        root = self.clean_kb()
        self.kb("add", "d", "--kind", "decision", expect=0)
        res = self.kb("check", expect=3)
        self.assertIn("still empty", res.stdout)

    def test_a_quoted_placeholder_is_not_an_unanswered_section(self):
        # A note about kb itself names the marker in prose and in examples;
        # only a line that IS the marker is a slot nobody answered (F801).
        root = self.clean_kb()
        self.write_note(root, "01-a.md", body=(
            "The slot looks like `<!-- kb:fill — … -->`.\n\n"
            "```\n<!-- kb:fill — fill this in or delete the section -->\n```"))
        self.kb("sync", expect=0)
        self.kb("check", expect=0)

    def test_overview_placeholder_reported(self):
        root = self.make_kb()
        self.write_note(root, "01-a.md")
        self.kb("sync", expect=0)
        res = self.kb("check", expect=3)
        self.assertIn("placeholder", res.stdout)

    def test_notes_without_a_state_reported(self):
        """`restore` says 'the situation now' and needs somewhere to read it."""
        root = self.make_kb()
        self.fill_overview(root)
        for i in (1, 2, 3):
            self.write_note(root, f"0{i}-a{i}.md", kind="reference")
        self.kb("sync", expect=0)
        res = self.kb("check", expect=3)
        self.assertIn("no `state`", res.stdout)

    def test_updated_that_is_not_a_date_reported(self):
        root = self.clean_kb()
        note = root / "01-a.md"
        note.write_text(note.read_text(encoding="utf-8")
                        .replace(f"updated: {date.today().isoformat()}",
                                 "updated: yesterday"), encoding="utf-8")
        res = self.kb("check", expect=3)
        self.assertIn("not a date", res.stdout)

    def test_note_without_front_matter_reported(self):
        root = self.clean_kb()
        (root / "03-bare.md").write_text("# bare\n\ntext\n", encoding="utf-8")
        res = self.kb("sync", expect=0)
        res = self.kb("check", expect=3)
        self.assertIn("no front matter", res.stdout)

    def test_file_outside_the_naming_scheme_reported(self):
        root = self.clean_kb()
        (root / "notes.md").write_text("# loose\n", encoding="utf-8")
        res = self.kb("check", expect=3)
        self.assertIn("not in the NN-slug.md scheme", res.stdout)

    def test_duplicate_titles_reported(self):
        """`add` refuses them now; these are the ones written earlier or
        edited by hand afterwards."""
        root = self.clean_kb()
        self.write_note(root, "03-b.md", title="the same promise")
        self.write_note(root, "04-c.md", title="the same promise")
        self.kb("sync", expect=0)
        res = self.kb("check", expect=3)
        self.assertIn("promise the reader 'the same promise'", res.stdout)
        self.assertIn("03-b.md", res.stdout)
        self.assertIn("04-c.md", res.stdout)

    def test_whitespace_in_a_filename_reported(self):
        root = self.clean_kb()
        self.write_note(root, "03-two words.md")
        res = self.kb("check", expect=3)
        self.assertIn("whitespace in the filename", res.stdout)


class Secrets(Base):
    """Exit 4 is its own code: a stale table and a private key in a note are
    not the same news, and anything automating this must tell them apart.

    The sample below is assembled at runtime rather than written out. A
    correctly formatted key in this file would be a real finding to every
    scanner that later touches the repository — fake or not."""

    def test_credential_gets_its_own_exit_code(self):
        root = self.make_kb()
        self.fill_overview(root)
        token = "xox" + "b-" + "2" * 12 + "-" + "a" * 10
        self.write_note(root, "01-a.md", body=f"token is {token} here")
        self.kb("sync", expect=0)
        res = self.kb("check", expect=4)
        self.assertIn("SECRETS", res.stdout)
        self.assertIn("01-a.md", res.stdout)

    def test_ordinary_technical_prose_is_not_a_finding(self):
        """The ratio is the product: a report that cries wolf gets ignored."""
        root = self.make_kb()
        self.fill_overview(root)
        self.write_note(root, "01-a.md", kind="reference", body=(
            "Log path `/var/log/fluent-bit/tail.db`, pod "
            "`fluent-bit-7d9c6f8b4-x2kqp`, commit 4de62bc39f1.\n"
            "The credential lives in the cluster as `kube-system/logging-creds` "
            "and is mounted as an env var; the value is not written down here.\n"
            "Checksum e3b0c44298fc1c149afbf4c8996fb92427ae41e4649b934c.\n"))
        self.write_note(root, f"02-state-{date.today().isoformat()}.md",
                        kind="state", body="Nothing open.")
        self.kb("sync", expect=0)
        self.kb("check", expect=0)

    def test_patterns_fire_on_shape_not_on_the_word(self):
        self.assertTrue(kb_cli.scan_line("password = " + '"' + "s" * 12 + '"'))
        self.assertFalse(kb_cli.scan_line("the password is stored in Vault"))
        self.assertFalse(kb_cli.scan_line("see `/etc/kubernetes/admin.conf`"))

    def test_gitlab_tavily_and_current_atlassian_tokens(self):
        # Three prefixes this scanner did not have. Measured before adding: a
        # note carrying all three was reported clean by the built-in patterns,
        # and only the external scanner saw them -- which is not installed
        # everywhere and is explicitly layer 2.
        #
        # Assembled from parts rather than written out, because a correctly
        # shaped key in a test file is a real finding to every scanner that
        # later touches this repository, invented or not.
        body = "AbCdEfGhIj1234567890"
        self.assertTrue(kb_cli.scan_line("token: " + "glpat-" + body))
        self.assertTrue(kb_cli.scan_line("key: " + "tvly-" + body))
        self.assertTrue(kb_cli.scan_line("auth " + "ATATT" + "3xFfGF0" + body))

    def test_a_model_name_is_not_an_openai_key(self):
        # `\b` in front of `sk-` matched inside `zai-sk-glm-...`: the character
        # before `sk` is a hyphen and a word boundary sits there too, so a
        # model name read as a key. The lookbehind is what fixed it; the real
        # shape has a space, a quote, `=`, `:` or the line start in front.
        self.assertFalse(kb_cli.scan_line("model: zai-sk-glm-4-6-turbo-preview-edition"))
        self.assertFalse(kb_cli.scan_line("see also anthropic-sk-naming-conventions-doc"))
        # ...and the key itself still goes.
        self.assertTrue(kb_cli.scan_line("key: " + "sk-" + "ant-" + "A1b2C3d4E5f6G7h8I9j0"))
        self.assertTrue(kb_cli.scan_line("sk-" + "A1b2C3d4E5f6G7h8I9j0"))

    def test_a_cloud_key_with_no_prefix_is_caught_by_its_name(self):
        # 20 upper-case characters and 40 of base62 are also a git SHA and half
        # the identifiers in ordinary output, so the name has to carry it --
        # the same trade already made for aws_secret_access_key.
        val = "A1b2C3d4E5f6G7h8I9j0A1b2C3d4E5f6G7h8I9j0"
        self.assertTrue(kb_cli.scan_line("HW_SECRET_ACCESS_KEY = " + val))
        self.assertTrue(kb_cli.scan_line("os_secret_key: " + val))
        # The name alone is not a finding, and neither is a SHA of that shape
        # with an ordinary name beside it.
        self.assertFalse(kb_cli.scan_line("set HW_SECRET_ACCESS_KEY in the cluster"))
        self.assertFalse(kb_cli.scan_line("commit = " + val))

    def fake_scanner(self):
        """A `gitleaks` on PATH that only records that it was run."""
        bin_dir = self.tmp / "bin"
        bin_dir.mkdir()
        ran = self.tmp / "gitleaks-ran"
        fake = bin_dir / "gitleaks"
        fake.write_text(f"#!/bin/sh\ntouch '{ran}'\nexit 0\n", encoding="utf-8")
        fake.chmod(0o755)
        return {"PATH": f"{bin_dir}:/usr/bin:/bin"}, ran

    def test_brief_into_a_closed_pipe_is_not_a_traceback(self):
        """`kb brief | head` ended in BrokenPipeError (2026-11-30)."""
        root = self.make_kb()
        # Past the 64 KB a pipe buffers: smaller, every byte is written before
        # the reader closes, and the test passes on the broken code too.
        for i in range(1, 400):
            self.write_note(root, f"{i:03d}-n{i}.md",
                            title=f"note {i} " + "words in a long index title " * 6)
        self.kb("sync", expect=0)
        env = {"HOME": str(self.home), "KB_REGISTRY": str(self.tmp / "r.txt"),
               "PATH": "/usr/bin:/bin", "LC_ALL": "C.UTF-8"}
        proc = subprocess.Popen([sys.executable, str(KB), "brief"],
                                cwd=str(self.proj), env=env,
                                stdout=subprocess.PIPE, stderr=subprocess.PIPE)
        proc.stdout.readline()
        proc.stdout.close()                         # what `head -1` does
        err = proc.stderr.read().decode()
        proc.wait(timeout=60)
        self.assertNotIn("Traceback", err)
        self.assertNotIn("BrokenPipeError", err)

    def test_a_git_that_stops_reading_does_not_kill_kb(self):
        """`kb verify` died without a word (exit -13) when git left before it
        had read the list of paths: SIGPIPE was fatal for every pipe, not only
        for kb's own output (F1004, since 5.3.4)."""
        root = self.make_kb()
        self.fill_overview(root)
        bin_ = self.tmp / "bin"
        bin_.mkdir()
        (bin_ / "git").write_text("#!/bin/sh\nexit 128\n", encoding="utf-8")
        (bin_ / "git").chmod(0o755)
        # Past the 64 KB a pipe buffers, so the write cannot win the race.
        d = "/".join(["src", "x" * 200, "y" * 200])
        (self.proj / d).mkdir(parents=True)
        for i in range(200):
            (self.proj / d / f"f{i}.py").write_text("", encoding="utf-8")
        self.write_note(root, "01-a.md",
                        body=" ".join(f"`{d}/f{i}.py`" for i in range(200)))
        self.kb("sync", expect=0)
        res = self.kb("verify", env={"PATH": f"{bin_}:/usr/bin:/bin"}, expect=0)
        self.assertIn("01-a.md", res.stdout)

    def test_a_short_output_into_a_closed_pipe_is_silent(self):
        # Written only at exit, where the error is raised outside `main`.
        self.make_kb()
        env = {"HOME": str(self.home), "KB_REGISTRY": str(self.tmp / "r.txt"),
               "PATH": "/usr/bin:/bin", "LC_ALL": "C.UTF-8"}
        r, w = os.pipe()
        os.close(r)
        proc = subprocess.run([sys.executable, str(KB), "status"],
                              cwd=str(self.proj), env=env, stdout=w,
                              stderr=subprocess.PIPE, timeout=60)
        os.close(w)
        self.assertEqual(proc.stderr.decode(), "")

    def test_brief_leaves_the_external_scanner_to_check(self):
        """gitleaks costs about 2.4 s of startup whatever it scans, and `brief`
        runs at every restore over notes the last `check` already scanned."""
        root = self.make_kb()
        self.write_note(root, "01-a.md")
        self.kb("sync", expect=0)
        env, ran = self.fake_scanner()
        res = self.kb("brief", env=env, expect=0)
        self.assertFalse(ran.exists(), "brief ran the external scanner")
        self.assertNotIn("+ gitleaks", res.stdout)
        self.kb("check", env=env)
        self.assertTrue(ran.exists(), "check no longer runs the external scanner")

    def test_brief_still_stops_on_a_credential_without_the_scanner(self):
        root = self.make_kb()
        self.fill_overview(root)
        token = "xox" + "b-" + "2" * 12 + "-" + "a" * 10
        self.write_note(root, "01-a.md", body=f"token is {token} here")
        self.kb("sync", expect=0)
        env, ran = self.fake_scanner()
        res = self.kb("brief", env=env, expect=0)
        self.assertIn("A CREDENTIAL", res.stdout)
        self.assertIn("kb check` runs gitleaks", res.stdout)
        self.assertFalse(ran.exists())


# ── the rest of the commands ────────────────────────────────────────────────

class Commands(Base):
    def test_status_names_the_current_snapshot(self):
        root = self.make_kb()
        self.write_note(root, "01-state-2026-01-01.md", kind="state")
        self.write_note(root, "02-b.md", kind="recipe")
        self.kb("sync", expect=0)
        res = self.kb("status", expect=0)
        self.assertIn("current state: 01-state-2026-01-01.md", res.stdout)
        self.assertIn("recipe", res.stdout)

    def test_verify_flags_a_path_that_vanished(self):
        root = self.make_kb()
        self.write_note(root, "01-a.md",
                        body="Config at `/usr/share/kb-test-not-here/conf.yml`.")
        self.kb("sync", expect=0)
        res = self.kb("verify", expect=3)
        self.assertIn("/usr/share/kb-test-not-here/conf.yml", res.stdout)

    def test_verify_sees_the_work_moving_past_the_snapshot(self):
        """The one drift every other check is blind to: notes consistent with
        each other and seven releases behind the thing they describe."""
        import os, time
        root = self.make_kb()
        self.write_note(root, "01-state-2026-06-01.md", kind="state")
        self.kb("sync", expect=0)

        # Work minutes after a note is the normal shape of an active day and
        # must stay quiet; the first version of this rule fired on it every time.
        (self.proj / "app.py").write_text("changed right after the note\n")
        res = self.kb("verify", expect=0)
        self.assertIn("nothing suspicious", res.stdout)

        # Hours of work with nothing written down is the case worth reporting.
        later = time.time() + 3 * 3600
        os.utime(self.proj / "app.py", (later, later))
        res = self.kb("verify", expect=3)
        self.assertIn("work went on for 3h", res.stdout)
        self.assertIn("app.py", res.stdout)

    def test_verify_ignores_the_notes_themselves(self):
        """Writing a note is not the work moving on."""
        root = self.make_kb()
        self.write_note(root, "01-state-2026-06-01.md", kind="state")
        self.kb("sync", expect=0)
        self.write_note(root, "02-a.md", kind="reference", title="written later")
        self.kb("sync", expect=0)
        res = self.kb("verify", expect=0)
        self.assertNotIn("work went on for", res.stdout)

    def test_verify_is_quiet_when_paths_resolve(self):
        root = self.make_kb()
        self.write_note(root, "01-a.md", body="Python lives at `/usr/bin/python3`.")
        self.kb("sync", expect=0)
        res = self.kb("verify", expect=0)
        self.assertIn("nothing suspicious", res.stdout)

    def test_verify_reports_a_stale_reference(self):
        root = self.make_kb()
        old = (date.today() - timedelta(days=400)).isoformat()
        self.write_note(root, "01-a.md", kind="reference", updated=old)
        self.kb("sync", expect=0)
        res = self.kb("verify", expect=3)
        self.assertIn("not revisited", res.stdout)

    def test_brief_prints_the_overview_and_the_snapshot_verbatim(self):
        root = self.make_kb()
        self.fill_overview(root)
        self.write_note(root, "01-a.md", kind="reference", title="how it works",
                        body="a line only this file has")
        self.write_note(root, "02-state-2026-06-01.md", kind="state",
                        title="where things stand", body="the situation now")
        self.kb("sync", expect=0)
        res = self.kb("brief", expect=0)
        self.assertIn("The logging pipeline", res.stdout)     # overview prose
        self.assertIn("the situation now", res.stdout)        # snapshot body
        self.assertIn("01-a.md", res.stdout)                  # listed, not printed
        self.assertNotIn("a line only this file has", res.stdout)

    # ── 5.4.0: brief on a large kb (report of 2026-11-30, 315 notes) ────────

    def test_brief_lists_each_note_once(self):
        """The overview's generated table and the list after it named every
        note twice: 98 000 + 90 000 characters on a 315-note kb."""
        root = self.make_kb()
        self.fill_overview(root)
        self.write_note(root, "01-a.md", title="how it works")
        self.write_note(root, "02-state-2026-06-01.md", kind="state", title="now")
        self.kb("sync", expect=0)
        out = self.kb("brief", expect=0).stdout
        self.assertEqual(1, out.count("01-a.md"), out)
        self.assertIn("The logging pipeline", out)       # the prose stays

    def big_kb(self, notes=315, states=59):
        root = self.make_kb()
        self.fill_overview(root)
        for i in range(1, notes + 1):
            if i <= states:
                d = f"2026-{1 + i % 11:02d}-{1 + i % 27:02d}"
                self.write_note(root, f"{i:03d}-s-{d}.md", kind="state",
                                title=f"snapshot {i}: what was done and open " * 2)
            elif i == states + 1:
                self.write_note(root, f"{i:03d}-plan.md", kind="plan",
                                title="the plan nobody may miss")
            else:
                self.write_note(root, f"{i:03d}-r.md",
                                title=f"reference {i}: how one part works " * 3)
        self.kb("sync", expect=0)
        return root

    def test_brief_on_a_large_kb_fits_what_a_tool_call_returns(self):
        """225-262 KB, of which Claude Code showed the first 2 KB and saved
        the rest to a file read back in pieces: 18 briefs, 65 reads."""
        self.big_kb()
        out = self.kb("brief", expect=0).stdout
        self.assertLess(len(out.encode()), 25_000, out[-3000:])
        self.assertIn("the plan nobody may miss", out)    # plans stay listed
        self.assertIn("earlier snapshots", out)           # counted, not listed
        self.assertNotIn("snapshot 3:", out)
        self.assertIn("00-overview.md", out)              # where the rest is

    def test_brief_shortens_a_long_verify_and_points_at_it(self):
        """verify's detail went into every brief whole: 64 000 characters
        of stale lines, hints and dead paths on the 315-note kb."""
        root = self.make_kb()
        self.fill_overview(root)
        (self.proj / "src").mkdir()
        old = time.time() - 10 * 86400
        for i in range(1, 41):
            p = self.write_note(root, f"{i:02d}-r.md", title=f"ref {i}")
            p.write_text(p.read_text(encoding="utf-8").replace(
                "kind: reference", f"kind: reference\nsources: src/m{i}.py"),
                encoding="utf-8")
            os.utime(p, (old, old))
            (self.proj / "src" / f"m{i}.py").write_text("x\n", encoding="utf-8")
        self.kb("sync", expect=0)
        for p in root.glob("*-r.md"):                  # sync must not age them
            os.utime(p, (old, old))
        full = self.kb("verify", expect=3).stdout
        self.assertIn("src/m40.py changed", full)
        out = self.kb("brief", expect=0).stdout
        self.assertIn("kb verify", out)
        self.assertLess(out.count(" changed "), 20)

    def test_brief_tells_the_relayer_not_to_summarise(self):
        """The skill file says it; an assistant summarised anyway, turning four
        releases into a list of five. The output is read for certain."""
        root = self.make_kb()
        self.fill_overview(root)
        self.write_note(root, "01-state-2026-06-01.md", kind="state")
        self.kb("sync", expect=0)
        head = "\n".join(self.kb("brief", expect=0).stdout.split("\n")[:3])
        self.assertIn("Do not retell", head)
        self.assertIn("what the work is", head)
        self.assertIn("would open", head)

    def test_brief_is_byte_identical_between_runs(self):
        """The point of the command: no model, no phrasing, no variation."""
        root = self.make_kb()
        self.fill_overview(root)
        self.write_note(root, "01-state-2026-06-01.md", kind="state")
        self.kb("sync", expect=0)
        first = self.kb("brief", expect=0).stdout
        second = self.kb("brief", expect=0).stdout
        self.assertEqual(first, second)

    def test_brief_says_why_this_snapshot_is_current(self):
        """Three snapshots on one date show the same date three times; the tie
        is broken by a number, which reads as arbitrary unless it is said."""
        root = self.make_kb()
        self.fill_overview(root)
        self.write_note(root, "01-state-2026-06-01.md", kind="state", title="one")
        self.write_note(root, "02-state-2026-06-01.md", kind="state", title="two")
        self.kb("sync", expect=0)
        res = self.kb("brief", expect=0)
        self.assertIn("02-state-2026-06-01.md", res.stdout)
        self.assertIn("highest number wins", res.stdout)

    def test_brief_separates_the_plans(self):
        """A snapshot says where things stand; the sequenced work not yet done
        lives in a `plan`, and among twenty references nobody opens it."""
        root = self.make_kb()
        self.fill_overview(root)
        self.write_note(root, "01-how.md", kind="reference", title="how it works")
        self.write_note(root, "02-next.md", kind="plan", title="the migration steps")
        self.write_note(root, "03-state-2026-06-01.md", kind="state", title="now")
        self.kb("sync", expect=0)
        out = self.kb("brief", expect=0).stdout
        self.assertIn("planned work", out)
        # Every filename also appears in the index table printed above, so the
        # order is only meaningful inside the trailer.
        tail = out[out.index("planned work"):]
        self.assertLess(tail.index("planned work"), tail.index("the rest"))
        self.assertLess(tail.index("02-next.md"), tail.index("01-how.md"))

    def test_brief_on_a_kb_with_no_snapshot_says_so(self):
        root = self.make_kb()
        self.fill_overview(root)
        self.write_note(root, "01-a.md", kind="reference")
        self.kb("sync", expect=0)
        res = self.kb("brief", expect=0)
        self.assertIn("no state note", res.stdout)

    def test_outline_maps_the_sections(self):
        root = self.make_kb()
        self.write_note(root, "01-a.md",
                        body="## First\n\ntext\n\n## Second\n\nmore\n")
        self.kb("sync", expect=0)
        res = self.kb("outline", "01-a.md", expect=0)
        self.assertIn("First", res.stdout)
        self.assertIn("Second", res.stdout)

    def test_list_shows_a_registered_kb(self):
        self.make_kb()
        res = self.kb("list", expect=0)
        self.assertIn(str(self.proj / "kb"), res.stdout)

    def scratch(self):
        """A temp directory beside HOME, as on a real machine. The fixture's own
        HOME sits under /tmp, and a temp directory that holds HOME is exactly
        the case the rule must not apply to (A10), so TMPDIR points here."""
        tmpdir = self.tmp / "scratch"
        proj = tmpdir / "proj"
        proj.mkdir(parents=True)
        return proj, {"KB_REGISTRY": None, "TMPDIR": str(tmpdir)}

    def test_a_kb_in_temp_stays_out_of_the_default_registry(self):
        # The default registry lives under HOME; the project is in temp, as a
        # `mktemp -d` experiment is. Only an explicit KB_REGISTRY records it.
        proj, env = self.scratch()
        self.kb("init", cwd=proj, expect=0, env=env)
        default = self.home / ".local/state/kb/registry.txt"
        self.assertFalse(default.exists() and str(proj) in default.read_text())
        res = self.kb("list", cwd=proj, expect=0, env=env)
        self.assertNotIn(str(proj / "kb"), res.stdout)

    def test_a_temp_dir_that_holds_home_does_not_hide_every_kb(self):
        # TMPDIR is whatever the environment says. Set to $HOME, the temp rule
        # skipped every project under it, and `kb list` stayed empty with no
        # word about why (review 2026-11-05, A10).
        work = self.home / "work" / "p"
        work.mkdir(parents=True)
        env = {"KB_REGISTRY": None, "TMPDIR": str(self.home)}
        self.kb("init", cwd=work, expect=0, env=env)
        res = self.kb("list", cwd=work, expect=0, env=env)
        self.assertIn(str(work / "kb"), res.stdout)

    def test_scan_records_what_it_reports(self):
        # `--scan` is an explicit request: it records a kb under temp too, and
        # the count says what was written. It used to print "1 new" and record
        # nothing, the temp rule having returned early (review 2026-11-05, A9).
        proj, env = self.scratch()
        self.kb("init", cwd=proj, expect=0, env=env)
        res = self.kb("list", "--scan", str(proj.parent), cwd=proj, expect=0, env=env)
        self.assertIn(": 1 new", res.stdout)
        self.assertIn(str(proj / "kb"), res.stdout)
        default = self.home / ".local/state/kb/registry.txt"
        self.assertIn(str((proj / "kb").resolve()), default.read_text())

    def test_reading_a_directory_that_is_not_a_kb_says_so(self):
        res = self.kb("check")
        self.assertNotEqual(res.returncode, 0)
        self.assertIn("kb init", res.stderr)

    def test_hook_dry_run_writes_nothing(self):
        self.make_kb()
        subprocess.run(["git", "init", "-q", "."], cwd=str(self.proj),
                       capture_output=True, timeout=60,
                       env={"HOME": str(self.home), "PATH": "/usr/bin:/bin"})
        self.kb("hook", "--dry-run", expect=0)
        self.assertFalse((self.proj / ".git" / "hooks" / "pre-commit").exists())

    def test_hook_install_blocks_on_exit_four(self):
        self.make_kb()
        subprocess.run(["git", "init", "-q", "."], cwd=str(self.proj),
                       capture_output=True, timeout=60,
                       env={"HOME": str(self.home), "PATH": "/usr/bin:/bin"})
        self.kb("hook", "--install", expect=0)
        hook = self.proj / ".git" / "hooks" / "pre-commit"
        self.assertTrue(hook.is_file())
        self.assertIn("-eq 4", hook.read_text(encoding="utf-8"))


class Adopt(Base):
    """Retrofitting a hand-made directory. The descriptions a human wrote are
    the thing worth keeping — an H1 answers a different question."""

    def hand_made(self):
        d = self.proj / "notes"
        d.mkdir()
        (d / "00-overview.md").write_text(
            "# notes\n\n| file | what |\n|---|---|\n"
            "| `01-pipeline.md` | how the pipeline actually works |\n",
            encoding="utf-8")
        (d / "01-pipeline.md").write_text("# Pipeline\n\ntext\n", encoding="utf-8")
        return d

    def test_preview_moves_nothing(self):
        d = self.hand_made()
        res = self.kb("adopt", "--dir", str(d), expect=0)
        self.assertIn("preview only", res.stdout)
        self.assertTrue((d / "01-pipeline.md").is_file())
        self.assertFalse((d / "kb").exists())

    def test_apply_moves_into_kb_and_keeps_the_written_description(self):
        d = self.hand_made()
        self.kb("adopt", "--dir", str(d), "--apply", expect=0)
        moved = d / "kb" / "01-pipeline.md"
        self.assertTrue(moved.is_file())
        self.assertIn("title: how the pipeline actually works",
                      moved.read_text(encoding="utf-8"))
        self.assertIn("kb:begin",
                      (d / "kb" / "00-overview.md").read_text(encoding="utf-8"))


# ── transcripts: which directories a session touched ────────────────────────

class Transcripts(Base):
    """Unit-level, because the alternative is a fixture per harness and a
    subprocess to read it. Three formats, two of them found broken only after
    someone ran them."""

    def jsonl(self, name, records):
        path = self.tmp / name
        path.write_text("\n".join(json.dumps(r) for r in records) + "\n",
                        encoding="utf-8")
        return path

    def test_claude_format(self):
        path = self.jsonl("claude.jsonl", [
            {"type": "user", "cwd": "/srv/api",
             "message": {"role": "user", "content": "work in /srv/api"}},
            {"type": "assistant", "message": {"role": "assistant",
                                              "content": "not a user turn"}},
        ])
        got = list(kb_cli._user_messages(path))
        self.assertEqual(got, ["work in /srv/api"])

    def test_codex_format(self):
        """2.6.0 claimed Codex support; the parser keyed on the envelope, and
        Codex writes `response_item` with the role inside the payload."""
        path = self.jsonl("codex.jsonl", [
            {"type": "session_meta", "payload": {"cwd": "/srv/gateway"}},
            {"type": "response_item", "payload": {
                "role": "user",
                "content": [{"type": "input_text", "text": "deploy /srv/gateway"}]}},
        ])
        got = list(kb_cli._user_messages(path))
        self.assertEqual(got, ["deploy /srv/gateway"])

    def test_transcript_cwd_from_both_shapes(self):
        claude = self.jsonl("c.jsonl", [{"type": "user", "cwd": "/srv/api",
                                         "message": {"content": "x"}}])
        codex = self.jsonl("x.jsonl", [{"type": "session_meta",
                                        "payload": {"cwd": "/srv/gateway"}}])
        self.assertEqual(kb_cli._transcript_cwd(claude), "/srv/api")
        self.assertEqual(kb_cli._transcript_cwd(codex), "/srv/gateway")

    def test_a_transcript_with_no_cwd_is_not_claimed(self):
        """3.1.0: the newest transcript on the machine won, so a session in one
        directory reported another's work."""
        orphan = self.jsonl("o.jsonl", [{"type": "user",
                                         "message": {"content": "x"}}])
        self.assertIsNone(kb_cli._transcript_cwd(orphan))

    def test_broken_lines_do_not_stop_the_read(self):
        path = self.tmp / "mixed.jsonl"
        path.write_text('not json\n'
                        + json.dumps({"type": "user",
                                      "message": {"role": "user",
                                                  "content": "kept"}}) + "\n",
                        encoding="utf-8")
        self.assertEqual(list(kb_cli._user_messages(path)), ["kept"])

    def test_no_transcript_for_this_directory_says_so(self):
        res = self.kb("streams")
        self.assertNotEqual(res.returncode, 0)
        self.assertIn("no transcript", res.stdout)
        self.assertIn("from memory", res.stdout)

    def test_the_directory_of_this_session_is_named_without_a_transcript(self):
        """Measured on a real save: the sweep listed skill paths and transcript
        files, and not the directory the notes were written to, because nobody
        had typed its name. It is not an extraction — it is where we stand."""
        root = self.make_kb()
        self.write_note(root, "01-a.md")
        res = self.kb("streams")
        self.assertIn(f"here: {self.proj.resolve()}", res.stdout)
        self.assertIn("kb at kb", res.stdout)
        self.assertIn("1 note(s)", res.stdout)

    def test_that_line_says_when_there_is_no_kb(self):
        res = self.kb("streams")
        self.assertIn(f"here: {self.proj.resolve()} — no kb yet", res.stdout)

    def test_claude_transcripts_are_read_from_this_project_only(self):
        """Claude Code files a session under ~/.claude/projects/<cwd with every
        non-alphanumeric as '-'>. `streams` opened every transcript on the
        machine to read its cwd: 292 files, 954M on 2026-11-05 (review C5).
        A newer transcript filed under another project, even one stamped with
        this cwd, is not this directory's session and is not opened."""
        import re as _re
        here = str(self.proj.resolve())
        projects = self.home / ".claude" / "projects"
        own = projects / _re.sub(r"[^A-Za-z0-9]", "-", here)
        other = projects / "-somewhere-else"
        own.mkdir(parents=True)
        other.mkdir(parents=True)
        rec = lambda text: {"type": "user", "cwd": here,
                            "message": {"role": "user", "content": text}}
        (own / "s.jsonl").write_text(json.dumps(rec("see /srv/own/app")) + "\n",
                                     encoding="utf-8")
        foreign = other / "f.jsonl"
        foreign.write_text(json.dumps(rec("see /srv/foreign/app")) + "\n",
                           encoding="utf-8")
        later = time.time() + 60
        os.utime(foreign, (later, later))
        res = self.kb("streams", expect=0)
        self.assertIn("/srv/own", res.stdout)
        self.assertNotIn("/srv/foreign", res.stdout)
        self.assertIn("claude ×1", res.stdout)

    def transcript(self, *turns):
        import re as _re
        here = str(self.proj.resolve())
        own = self.home / ".claude" / "projects" / _re.sub(r"[^A-Za-z0-9]", "-", here)
        own.mkdir(parents=True, exist_ok=True)
        (own / "s.jsonl").write_text("".join(json.dumps(
            {"type": "user", "cwd": here,
             "message": {"role": "user", "content": t}}) + "\n" for t in turns),
            encoding="utf-8")

    def test_f770_a_turn_after_a_system_reminder_is_read(self):
        """Claude Code prepends <system-reminder> blocks to a user turn after
        a resume. The whole turn was dropped as harness noise: 22 of 70 turns
        in one session, 11 of them naming a path (F770, 2026-12-10)."""
        self.transcript(
            "<system-reminder>Rules in /etc/rules/one.md changed.</system-reminder>\n"
            "deploy from /srv/deploy/monolith/app now",
            "<command-message>kb</command-message><command-name>/kb</command-name>"
            "<command-args>save /srv/charts/universal</command-args>")
        out = self.kb("streams", expect=0).stdout
        self.assertIn("/srv/deploy", out)
        self.assertIn("/srv/charts", out)
        self.assertNotIn("/etc/rules", out)            # the reminder is noise

    def test_f771_skill_text_and_request_copies_are_not_the_persons(self):
        """A loaded skill arrives as a user turn marked isMeta, and Claude
        Code also files api-request-blob records with role user. Both were
        read as typed: /arxiv.org/abs and /scripts/kb topped one session's
        list (F771, 2026-12-10)."""
        import re as _re
        here = str(self.proj.resolve())
        own = self.home / ".claude" / "projects" / _re.sub(r"[^A-Za-z0-9]", "-", here)
        own.mkdir(parents=True, exist_ok=True)
        recs = [
            {"type": "user", "isMeta": True, "cwd": here, "message": {
                "role": "user", "content": [{"type": "text", "text":
                    "Base directory for this skill: /srv/skills/kb ..."}]}},
            {"type": "api-request-blob", "message": {
                "role": "user", "content": [{"type": "text", "text":
                    "<system-reminder>x</system-reminder> see /srv/blob/rules"}]}},
            {"type": "user", "cwd": here, "message": {
                "role": "user", "content": "fix /srv/work/app please"}},
        ]
        (own / "s.jsonl").write_text(
            "".join(json.dumps(r) + "\n" for r in recs), encoding="utf-8")
        out = self.kb("streams", expect=0).stdout
        self.assertIn("/srv/work", out)
        self.assertNotIn("/srv/skills", out)
        self.assertNotIn("/srv/blob", out)

    def test_f770_a_cut_list_says_how_much_was_cut(self):
        """--top cut the list without a word, ties kept in first-seen order:
        late paths mentioned once vanished while early ones stayed."""
        self.transcript(*[f"work in /srv/p{i:02d}/x" for i in range(15)])
        out = self.kb("streams", "--top", "12", expect=0).stdout
        self.assertIn("3 more", out)
        self.assertIn("--top", out)

    def test_d3_flat_kbs_under_one_parent_are_separate_streams(self):
        """A flat kb -- a loose 00-overview.md, no .git, no kb/ -- was not a
        stream marker, so two of them fell back to the first two components
        and came out as one line (review 2026-11-17, D3)."""
        import re as _re
        work = self.tmp / "work"
        for name in ("flat", "plain"):
            (work / name).mkdir(parents=True)
            (work / name / "00-overview.md").write_text("x\n", encoding="utf-8")
        here = str(self.proj.resolve())
        own = self.home / ".claude" / "projects" / _re.sub(r"[^A-Za-z0-9]", "-", here)
        own.mkdir(parents=True)
        text = f"edit {work}/flat/01-a.md and {work}/plain/02-b.md"
        (own / "s.jsonl").write_text(json.dumps(
            {"type": "user", "cwd": here,
             "message": {"role": "user", "content": text}}) + "\n", encoding="utf-8")
        res = self.kb("streams", expect=0)
        self.assertIn(f"  {work}/flat\n", res.stdout)
        self.assertIn(f"  {work}/plain\n", res.stdout)

    def test_projects_under_one_parent_are_separate_streams(self):
        """The stream was the first two path components, which was the project
        while repositories sat in /home/<name>. Moved to /home/repos/<name>,
        every project came out as one line, `/home/repos`. The project is the
        nearest directory with `.git` or `kb/`, on disk, at any depth."""
        import re as _re
        repos = self.tmp / "repos"
        (repos / "alpha" / ".git").mkdir(parents=True)
        (repos / "beta" / "kb").mkdir(parents=True)
        (repos / "beta" / "kb" / "00-overview.md").write_text("x\n", encoding="utf-8")
        here = str(self.proj.resolve())
        own = self.home / ".claude" / "projects" / _re.sub(r"[^A-Za-z0-9]", "-", here)
        own.mkdir(parents=True)
        text = (f"fix {repos}/alpha/src/x.py and {repos}/beta/docs/y.md, "
                "then skills/kb/SKILL.md")
        (own / "s.jsonl").write_text(json.dumps(
            {"type": "user", "cwd": here,
             "message": {"role": "user", "content": text}}) + "\n", encoding="utf-8")
        res = self.kb("streams", expect=0)
        self.assertIn(f"  {repos}/alpha\n", res.stdout)
        self.assertIn(f"  {repos}/beta\n", res.stdout)
        self.assertNotIn("/kb/SKILL.md", res.stdout)


# ── parsing ─────────────────────────────────────────────────────────────────

class Parsing(Base):
    def test_a_title_may_contain_a_colon(self):
        meta, body = kb_cli.parse_front_matter(
            "---\ntitle: why: the choice\nkind: decision\n---\n\n# h\n")
        self.assertEqual(meta["title"], "why: the choice")
        self.assertEqual(meta["kind"], "decision")
        self.assertIn("# h", body)

    def test_a_hand_quoted_title_loses_the_quotes(self):
        # The block looks like YAML, so a human editing it quotes a value with
        # a colon. Without dequoting, the quotes reach the index row.
        for quoted, plain in (('"why: the choice"', "why: the choice"),
                              ("'why: the choice'", "why: the choice")):
            meta, _ = kb_cli.parse_front_matter(
                f"---\ntitle: {quoted}\nkind: decision\n---\n\n# h\n")
            self.assertEqual(meta["title"], plain)

    def test_quotes_that_are_not_surrounding_are_kept(self):
        meta, _ = kb_cli.parse_front_matter(
            '---\ntitle: the "quoted" word inside\nkind: reference\n---\n\n# h\n')
        self.assertEqual(meta["title"], 'the "quoted" word inside')

    def test_text_without_front_matter_survives_intact(self):
        meta, body = kb_cli.parse_front_matter("# just a heading\n")
        self.assertEqual(meta, {})
        self.assertEqual(body, "# just a heading\n")

    def test_links_are_found_in_backticks_and_in_markdown(self):
        found = kb_cli.linked_files("see `01-a.md` and [b](02-b.md), not 03-c.md")
        self.assertEqual(found, {"01-a.md", "02-b.md"})

    def test_replace_block_reports_absent_markers(self):
        self.assertIsNone(kb_cli.replace_block("no markers here", "x"))

    def test_checkable_paths_ignores_prose_and_fragments(self):
        text = ("`/usr/share/doc` is real, /usr/share/doc in prose is not, "
                "`/v1alpha1/status` is an API path, `/usr/.../doc` is elided")
        self.assertEqual(kb_cli.checkable_paths(text), {"/usr/share/doc"})


# ── one direction per stream ────────────────────────────────────────────────

class Charter(Base):
    def test_a_second_charter_is_refused(self):
        self.make_kb()
        self.kb("add", "why", "--kind", "charter", "--title", "why we build it",
                expect=0)
        res = self.kb("add", "why2", "--kind", "charter", "--title", "other way",
                      expect=1)
        self.assertIn("already the charter", res.stderr)

    def test_two_hand_written_charters_are_a_finding(self):
        root = self.make_kb()
        self.fill_overview(root)
        self.write_note(root, "01-a.md", kind="charter", title="one direction")
        self.write_note(root, "02-b.md", kind="charter", title="another")
        self.kb("sync", expect=0)
        res = self.kb("check", expect=3)
        self.assertIn("2 charters", res.stdout)

    def test_brief_prints_the_charter_before_the_snapshot(self):
        root = self.make_kb()
        self.fill_overview(root)
        self.write_note(root, "01-now-2026-01-02.md", kind="state",
                        title="where it stands")
        self.write_note(root, "02-why.md", kind="charter", title="why it exists")
        self.kb("sync", expect=0)
        out = self.kb("brief", expect=0).stdout
        # A list of what is done means nothing before the reader knows what the
        # work is for, so the order is the point, not the presence.
        self.assertLess(out.index("02-why.md ─"), out.index("01-now-2026-01-02.md ─"))


# ── the entry point at the project root ─────────────────────────────────────

class Route(Base):
    def test_it_writes_both_files_with_the_content_in_only_one(self):
        self.make_kb()
        self.kb("route", expect=0)
        agents = (self.proj / "AGENTS.md").read_text(encoding="utf-8")
        self.assertIn("kb brief", agents)
        # Claude Code reads CLAUDE.md and not AGENTS.md, so both must exist --
        # but a second copy of the text is what goes stale, hence the import.
        self.assertEqual((self.proj / "CLAUDE.md").read_text(encoding="utf-8"),
                         "@AGENTS.md\n")

    def test_it_names_the_charter_and_the_current_snapshot(self):
        root = self.make_kb()
        self.write_note(root, "01-why.md", kind="charter", title="why")
        self.write_note(root, "02-now-2026-01-02.md", kind="state", title="now")
        self.kb("route", expect=0)
        agents = (self.proj / "AGENTS.md").read_text(encoding="utf-8")
        self.assertIn("kb/01-why.md", agents)
        self.assertIn("kb/02-now-2026-01-02.md", agents)

    def test_prose_outside_the_markers_survives_a_rewrite(self):
        self.make_kb()
        (self.proj / "AGENTS.md").write_text(
            "# mine\n\nmy rule\n\n<!-- kb:begin -->\n<!-- kb:end -->\n\nafter\n",
            encoding="utf-8")
        self.kb("route", expect=0)
        text = (self.proj / "AGENTS.md").read_text(encoding="utf-8")
        self.assertIn("my rule", text)
        self.assertIn("after", text)
        self.assertIn("kb brief", text)

    def test_a_foreign_file_without_markers_is_refused(self):
        self.make_kb()
        (self.proj / "AGENTS.md").write_text("# hand written\n", encoding="utf-8")
        res = self.kb("route", expect=1)
        self.assertIn("no managed block", res.stdout)
        self.assertEqual((self.proj / "AGENTS.md").read_text(encoding="utf-8"),
                         "# hand written\n")

    def test_a_refused_agents_file_still_gets_its_claude_import(self):
        self.make_kb()
        mine = self.proj / "AGENTS.md"
        mine.write_text("# hand written\n\nmy rules\n", encoding="utf-8")
        res = self.kb("route", expect=1)
        # Dying on the refusal skipped the CLAUDE.md step too, so a project with
        # a hand-written AGENTS.md and no CLAUDE.md got nothing — and Claude
        # Code reads only the second one.
        self.assertEqual(mine.read_text(encoding="utf-8"),
                         "# hand written\n\nmy rules\n")
        self.assertEqual((self.proj / "CLAUDE.md").read_text(encoding="utf-8"),
                         "@AGENTS.md\n")
        self.assertIn("no managed block", res.stdout)

    def test_an_existing_claude_file_is_advised_not_edited(self):
        self.make_kb()
        (self.proj / "CLAUDE.md").write_text("# mine\n", encoding="utf-8")
        res = self.kb("route", expect=0)
        self.assertIn("@AGENTS.md", res.stdout)
        self.assertEqual((self.proj / "CLAUDE.md").read_text(encoding="utf-8"),
                         "# mine\n")

    def test_an_oversized_entry_point_is_reported_by_route_and_verify(self):
        self.make_kb()
        self.kb("route", expect=0)
        agents = self.proj / "AGENTS.md"
        agents.write_text(agents.read_text(encoding="utf-8")
                          + "\n".join(f"line {i}" for i in range(250)) + "\n",
                          encoding="utf-8")
        # Not a note: this is expanded into context at every session start, so
        # length is a running cost and the 200-line rule applies to it.
        self.assertIn("lines of context every session", self.kb("route", expect=0).stdout)
        self.assertIn("lines of context every session", self.kb("verify", expect=3).stdout)

    def test_prose_naming_the_marker_is_not_a_managed_block(self):
        """`route` needs both markers in order; `verify` tested for the first as
        a substring, so a file that merely mentions `kb:begin` in its text got
        "nothing suspicious" while `route` refused to write to it."""
        self.make_kb()
        (self.proj / "AGENTS.md").write_text(
            "# p\n\nsee `<!-- kb:begin` in the marker docs\n", encoding="utf-8")
        self.assertIn("no managed block", self.kb("route", expect=1).stdout)
        res = self.kb("verify", expect=3)
        self.assertIn("nothing in AGENTS.md points at kb/", res.stdout)

    def test_a_hand_written_pointer_to_the_notes_is_not_a_finding(self):
        """Markers keep derived facts current -- a count, a snapshot. A prose
        pointer states none of them, so nothing in it can go stale, and the
        old warning repeated at every restore with no way to settle it."""
        self.make_kb()
        (self.proj / "AGENTS.md").write_text(
            "# p\n\nWork notes are in `kb/`. Read them with `kb brief`.\n",
            encoding="utf-8")
        (self.proj / "CLAUDE.md").write_text("@AGENTS.md\n", encoding="utf-8")
        res = self.kb("verify")
        self.assertNotIn("markers", res.stdout)
        self.assertNotIn("points at", res.stdout)

    def test_a_hand_written_file_that_never_names_the_notes_says_so(self):
        self.make_kb()
        (self.proj / "AGENTS.md").write_text("# p\n\nBuild with make.\n",
                                             encoding="utf-8")
        (self.proj / "CLAUDE.md").write_text("@AGENTS.md\n", encoding="utf-8")
        res = self.kb("verify", expect=3)
        self.assertIn("nothing in AGENTS.md points at kb/", res.stdout)
        self.assertNotIn("nothing keeps it current", res.stdout)

    def test_scaffolding_says_the_project_root_has_no_pointer(self):
        # The condition for the automatic `route` arrives in the output of the
        # command the caller already ran, not in prose it has to remember.
        res = self.kb("add", "a", "--kind", "reference", "--title", "a", expect=0)
        self.assertIn("kb route", res.stderr)

    def test_that_note_is_absent_when_an_entry_point_exists(self):
        (self.proj / "AGENTS.md").write_text("# mine\n", encoding="utf-8")
        res = self.kb("add", "a", "--kind", "reference", "--title", "a", expect=0)
        self.assertNotIn("kb route", res.stderr)

    def test_verify_reports_entry_point_slots_left_empty(self):
        self.make_kb()
        self.kb("route", expect=0)
        # `route` says this once, in the turn that wrote the file, and nobody
        # sees that message again.
        res = self.kb("verify", expect=3)
        self.assertIn("nobody has answered", res.stdout)
        agents = self.proj / "AGENTS.md"
        text = agents.read_text(encoding="utf-8")
        while "<!-- kb:fill" in text:
            start = text.index("<!-- kb:fill")
            text = text[:start] + "answered" + text[text.index("-->", start) + 3:]
        agents.write_text(text, encoding="utf-8")
        self.assertNotIn("nobody has answered", self.kb("verify").stdout)

    def test_route_does_not_make_verify_report_its_own_output_as_work(self):
        root = self.make_kb()
        self.fill_overview(root)
        self.write_note(root, "01-now-2026-01-02.md", kind="state", title="now")
        self.kb("sync", expect=0)
        self.kb("route", expect=0)
        # The two files kb just wrote are newer than every note by construction,
        # so counting them would make `route` guarantee this finding.
        out = self.kb("verify").stdout
        self.assertNotIn("AGENTS.md", out.split("the entry point")[0])
        self.assertNotIn("work went on", out)

    def test_the_budget_follows_imports(self):
        self.make_kb()
        self.kb("route", expect=0)
        big = self.proj / "conventions.md"
        big.write_text("\n".join(f"line {i}" for i in range(250)) + "\n",
                       encoding="utf-8")
        claude = self.proj / "CLAUDE.md"
        claude.write_text(claude.read_text(encoding="utf-8")
                          + f"@{big}\n", encoding="utf-8")
        # An import is expanded into context at launch, so counting only the two
        # files at the project root reported 35 lines where 635 were loaded —
        # silent on exactly the files that overrun the budget worst.
        res = self.kb("route", expect=0)
        self.assertIn("conventions.md 250", res.stdout)
        self.assertIn("budget 200", res.stdout)

    def test_the_budget_covers_a_session_started_in_a_subdirectory(self):
        self.make_kb()
        self.kb("route", expect=0)
        # Neither file breaks the budget alone. The host loads both when the
        # session starts in the component directory, and that sum was nobody's.
        comp = self.proj / "component"
        comp.mkdir()
        (comp / "CLAUDE.md").write_text(
            "\n".join(f"line {i}" for i in range(150)) + "\n", encoding="utf-8")
        root_claude = self.proj / "CLAUDE.md"
        root_claude.write_text(root_claude.read_text(encoding="utf-8")
                               + "\n".join(f"pad {i}" for i in range(80)) + "\n",
                               encoding="utf-8")
        out = self.kb("route", expect=0).stdout
        self.assertIn("component/", out)
        self.assertIn("component/CLAUDE.md 150", out)
        self.assertIn("budget 200", out)

    def test_route_reports_the_slots_it_just_created(self):
        self.make_kb()
        # The instructions for filling them load on demand, gated on a finding.
        # With no finding here the page was unreachable at the one moment it is
        # needed, and two rules written into it were broken twice in a row by a
        # human following the procedure correctly.
        out = self.kb("route", expect=0).stdout
        self.assertIn("nobody has answered", out)
        self.assertIn("references/entry-point.md", out)

    def test_a_finding_names_the_file_that_says_what_to_do(self):
        self.make_kb()
        self.kb("route", expect=0)
        big = self.proj / "CLAUDE.md"
        big.write_text("\n".join(f"line {i}" for i in range(250)) + "\n",
                       encoding="utf-8")
        # The page of instructions is worth nothing on a save where the entry
        # point is fine, so it loads on demand -- and the condition for loading
        # it travels with the finding instead of sitting in prose nobody reads.
        out = self.kb("route", expect=0).stdout
        self.assertIn("budget 200", out)
        self.assertIn("references/entry-point.md", out)

    def test_a_clean_entry_point_names_no_file(self):
        self.make_kb()
        self.kb("route", expect=0)
        self.assertNotIn("references/entry-point.md",
                         self.kb("sync", expect=0).stdout)

    def test_a_subdirectory_under_the_budget_is_not_reported(self):
        self.make_kb()
        self.kb("route", expect=0)
        comp = self.proj / "2.CORE"
        comp.mkdir()
        (comp / "CLAUDE.md").write_text("small\n", encoding="utf-8")
        self.assertEqual(kb_cli.route_chains(self.proj), [])
        self.assertNotIn("2.CORE", self.kb("route", expect=0).stdout)

    def test_the_personal_file_is_part_of_the_bill(self):
        self.make_kb()
        self.kb("route", expect=0)
        before = kb_cli.route_weight(self.proj)[0]
        # Loaded straight after CLAUDE.md in the same directory, uncommitted and
        # therefore invisible to anything that reads the repository instead.
        (self.proj / "CLAUDE.local.md").write_text(
            "\n".join(f"mine {i}" for i in range(40)) + "\n", encoding="utf-8")
        total, parts = kb_cli.route_weight(self.proj)
        self.assertEqual(total, before + 40)
        self.assertIn("CLAUDE.local.md 40", parts)

    def test_a_file_imported_twice_is_counted_once(self):
        self.make_kb()
        self.kb("route", expect=0)
        # `CLAUDE.md` imports `AGENTS.md` in the layout `route` writes, so
        # AGENTS.md is both a root and an import.
        total, parts = kb_cli.route_weight(self.proj)
        self.assertEqual(len([p for p in parts if p.startswith("AGENTS.md")]), 1)
        self.assertEqual(total, sum(int(p.rsplit(" ", 1)[1]) for p in parts))

    def test_the_reported_size_is_the_one_wc_would_print(self):
        self.make_kb()
        self.kb("route", expect=0)
        expected = sum(len((self.proj / n).read_text(encoding="utf-8").splitlines())
                       for n in ("AGENTS.md", "CLAUDE.md"))
        self.assertEqual(kb_cli.route_weight(self.proj)[0], expected)

    def test_a_committed_pointer_to_excluded_notes_is_reported(self):
        subprocess.run(["git", "init", "-q", "."], cwd=str(self.proj),
                       capture_output=True,
                       env={"HOME": str(self.home), "PATH": "/usr/bin:/bin"},
                       timeout=60)
        self.make_kb()
        self.kb("local", expect=0)
        # Each half is defensible alone -- local notes, a shared entry point.
        # Only the combination ships a promise the clone cannot keep.
        res = self.kb("route", expect=0)
        self.assertIn("is not excluded while", res.stdout)
        # And it says what git would say. The word was "committed", in a
        # repository that had no commits at all: a finding that overstates the
        # state sends the reader to fix a situation that does not exist.
        self.assertNotIn("is committed", res.stdout)

    def test_the_reverse_mismatch_is_reported_too(self):
        env = {"HOME": str(self.home), "PATH": "/usr/bin:/bin"}
        def git(*a):
            subprocess.run(["git", "-c", "user.email=t@t", "-c", "user.name=t", *a],
                           cwd=str(self.proj), capture_output=True, env=env,
                           timeout=60)
        git("init", "-q", ".")
        (self.proj / ".gitignore").write_text("AGENTS.md\nCLAUDE.md\n",
                                              encoding="utf-8")
        self.make_kb()
        self.kb("route", expect=0)
        git("add", "-A")
        git("commit", "-qm", "notes")
        # The other half of the pair: notes ship, the pointer does not. Found on
        # a repository whose policy ignores every AI artifact and had not yet
        # named the notes.
        res = self.kb("route", expect=0)
        self.assertIn("nothing there points at them", res.stdout)
        # …and only there. The notes still reach a clone, the choice was already
        # made when `add` asked, and a repository that excludes every AI
        # artifact by policy answers it the same way every time — repeated each
        # session it would be furniture.
        self.assertNotIn("nothing there points at them", self.kb("verify").stdout)
        self.assertNotIn("nothing there points at them",
                         self.kb("add", "two", "--kind", "recipe",
                                 "--title", "a trap", expect=0).stdout)

    def test_no_such_report_when_both_are_excluded(self):
        subprocess.run(["git", "init", "-q", "."], cwd=str(self.proj),
                       capture_output=True,
                       env={"HOME": str(self.home), "PATH": "/usr/bin:/bin"},
                       timeout=60)
        self.make_kb()
        self.kb("local", expect=0)
        exclude = self.proj / ".git" / "info" / "exclude"
        exclude.write_text(exclude.read_text(encoding="utf-8")
                           + "/AGENTS.md\n/CLAUDE.md\n", encoding="utf-8")
        self.assertNotIn("is not excluded while", self.kb("route", expect=0).stdout)

    def test_running_it_twice_changes_nothing(self):
        self.make_kb()
        self.kb("route", expect=0)
        first = (self.proj / "AGENTS.md").read_text(encoding="utf-8")
        res = self.kb("route", expect=0)
        self.assertIn("already current", res.stdout)
        self.assertEqual((self.proj / "AGENTS.md").read_text(encoding="utf-8"),
                         first)


# ── sources: what a note describes, and when that moved on ─────────────────

class Sources(Base):
    """A note lists the files it describes; `verify` names it when one of them
    changed after the note. The time of a clean tracked file is its last
    commit, so a fresh clone, which gives every file a new mtime, does not
    flag every note at once (kb/24-sources-staleness.md)."""

    DAY = 86400

    def age(self, path, days):
        t = time.time() - days * self.DAY
        os.utime(path, (t, t))

    def note(self, root, sources, days=10, name="01-a.md"):
        path = self.write_note(root, name, body="text")
        text = path.read_text(encoding="utf-8").replace(
            "kind: reference", f"kind: reference\nsources: {sources}", 1)
        path.write_text(text, encoding="utf-8")
        self.age(path, days)
        return path

    def src(self, rel, days=0, base=None):
        path = (base or self.proj) / rel
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text("x\n", encoding="utf-8")
        if days:
            self.age(path, days)
        return path

    def git(self, *argv, days=0, cwd=None):
        env = dict(os.environ)
        if days:
            stamp = f"@{int(time.time() - days * self.DAY)} +0000"
            env.update(GIT_AUTHOR_DATE=stamp, GIT_COMMITTER_DATE=stamp)
        subprocess.run(["git", "-c", "user.email=t@t", "-c", "user.name=t", *argv],
                       cwd=str(cwd or self.proj), env=env, check=True,
                       capture_output=True)

    def kb_root(self):
        root = self.make_kb()
        self.fill_overview(root)
        return root

    def test_a_state_is_never_older_than_its_sources(self):
        """A `state` is true for its own date, and a later change to what it
        describes is the next snapshot's business. On a kb of 315 notes the
        59 snapshots took 49 000 characters of every `brief` (2026-11-30)."""
        root = self.kb_root()
        self.src("src/app.py", days=20)
        self.note(root, "src/app.py", name="01-old-2026-01-01.md")
        path = root / "01-old-2026-01-01.md"
        path.write_text(path.read_text(encoding="utf-8").replace(
            "kind: reference", "kind: state"), encoding="utf-8")
        self.age(path, 10)
        self.note(root, "src/app.py", name="02-ref.md")
        self.src("src/app.py")                      # changed after both
        out = self.kb("verify", expect=3).stdout
        self.assertIn("02-ref.md", out)
        self.assertNotIn("01-old-2026-01-01.md", out)

    def test_a_source_changed_after_the_note_is_named(self):
        root = self.kb_root()
        self.src("src/app.py", days=20)
        self.note(root, "src/app.py")
        self.src("src/app.py")                      # edited now
        res = self.kb("verify", expect=3)
        self.assertIn("01-a.md", res.stdout)
        self.assertIn("src/app.py changed", res.stdout)

    def test_a_source_older_than_the_note_is_quiet(self):
        root = self.kb_root()
        self.src("src/app.py", days=20)
        self.note(root, "src/app.py")
        res = self.kb("verify")
        self.assertNotIn("src/app.py", res.stdout)

    def test_a_fresh_clone_does_not_flag_everything(self):
        self.git("init", "-q", ".")
        root = self.kb_root()
        self.src("src/app.py")
        self.git("add", "src/app.py")
        self.git("commit", "-qm", "old", days=20)
        self.note(root, "src/app.py")              # mtime of the source: now
        res = self.kb("verify")
        self.assertNotIn("src/app.py changed", res.stdout)

    # ── review 2026-11-17: A12, A16 ─────────────────────────────────────────

    def test_a12_a_committed_change_under_a_hidden_directory_is_named(self):
        """The source walk pruned every dot-directory, so `src/.github/` never
        moved the time, and for a clean tracked directory the newer commit then
        lost to the older pruned mtime in `min(commit, mtime)`."""
        self.git("init", "-q", ".")
        root = self.kb_root()
        self.src("src/lib/a.py", days=2)
        self.src("src/.github/ci.yml", days=2)
        self.git("add", "src")
        self.git("commit", "-qm", "old", days=2)
        self.note(root, "src", days=1)
        self.assertNotIn("src changed", self.kb("verify").stdout)
        (self.proj / "src/.github/ci.yml").write_text("x\ny\n", encoding="utf-8")
        self.git("commit", "-qam", "ci")
        self.assertIn("src changed", self.kb("verify", expect=3).stdout)

    def test_a12_an_ignored_hidden_directory_stays_quiet(self):
        self.git("init", "-q", ".")
        root = self.kb_root()
        (self.proj / ".gitignore").write_text(".venv/\n", encoding="utf-8")
        self.src("src/lib/a.py", days=2)
        self.git("add", ".gitignore", "src")
        self.git("commit", "-qm", "old", days=2)
        self.note(root, "src", days=1)
        self.src("src/.venv/lib.py")                 # generated, ignored, now
        self.assertNotIn("src changed", self.kb("verify").stdout)

    def test_a17_a_path_outside_the_repository_keeps_the_ignore_filter(self):
        """All cited paths went to one `git check-ignore --stdin`. A `../` path
        made git exit 128, and the filter returned nothing for every path:
        ignored build output reached the hint, and from there `sources:`."""
        self.git("init", "-q", ".")
        root = self.kb_root()
        (self.proj / ".gitignore").write_text("build/\n", encoding="utf-8")
        self.src("build/out.txt")
        self.src("docs.txt")
        self.src("other/x.txt", base=self.tmp)
        path = self.write_note(root, "01-a.md",
                               body="See `build/out.txt`, `docs.txt` and "
                                    "`../other/x.txt`.")
        self.age(path, 1)
        out = self.kb("verify").stdout
        self.assertIn("docs.txt", out)
        self.assertNotIn("build/out.txt", out)

    # ── review 2026-11-17, D1: the note's own time under git ─────────────────

    def committed_note_then_source(self):
        """Note and source committed 10 days ago, the source changed and
        committed 5 days ago: the note was stale before anybody cloned."""
        self.git("init", "-q", ".")
        root = self.kb_root()
        self.src("src/app.py", days=20)
        note = self.note(root, "src/app.py", days=10)
        self.git("add", "-A")
        self.git("commit", "-qm", "note", days=10)
        (self.proj / "src/app.py").write_text("y\n", encoding="utf-8")
        self.age(self.proj / "src/app.py", 5)
        self.git("commit", "-qam", "src", days=5)
        return note

    def test_d1_a_note_stale_before_a_clone_stays_stale_after_it(self):
        """A clone gives the note a new mtime, and the note's side was always
        its mtime: a note already behind its source read as current, for good."""
        note = self.committed_note_then_source()
        self.assertIn("src/app.py changed", self.kb("verify", expect=3).stdout)
        self.age(note, 0)                            # what a clone does
        self.assertIn("src/app.py changed", self.kb("verify", expect=3).stdout)

    def test_d1_a_note_committed_with_its_source_is_quiet(self):
        self.git("init", "-q", ".")
        root = self.kb_root()
        self.src("src/app.py")
        self.note(root, "src/app.py", days=0)
        self.git("add", "-A")
        self.git("commit", "-qm", "both")
        self.assertNotIn("src/app.py changed", self.kb("verify").stdout)

    def test_d1_a_note_edited_after_its_commit_uses_its_mtime(self):
        note = self.committed_note_then_source()
        note.write_text(note.read_text(encoding="utf-8") + "\nchecked\n",
                        encoding="utf-8")              # dirty, written now
        self.assertNotIn("src/app.py changed", self.kb("verify").stdout)

    def test_c8_one_verify_walks_a_shared_source_once(self):
        """`stale_sources` and `unwatched_notes` timed every (note, path) pair:
        three notes citing one large directory walked it three times, and
        `brief` pays that at the start of every session."""
        root = self.kb_root()
        self.src("src/a.py", days=5)
        self.note(root, "src", name="01-a.md", days=1)
        self.note(root, "src", name="02-b.md", days=1)
        self.write_note(root, "03-c.md", body="Cites `src`.")
        walked = []
        real = kb_cli._newest_mtime
        kb_cli._newest_mtime = lambda p, cap=None: (walked.append(p), real(p, cap))[1]
        try:
            kb_cli.verify_findings(root, kb_cli.load_notes(root))
            kb_cli.verify_findings(root, kb_cli.load_notes(root))
        finally:
            kb_cli._newest_mtime = real
        # Once per call, not once per note -- and not once for ever either:
        # a second call must see edits made in between.
        self.assertEqual(2, sum(1 for p in walked if p.name == "src"), walked)

    def big_source(self, files=60):
        root = self.kb_root()
        for i in range(files):
            self.src(f"big/f{i:03d}.txt", days=2)
        self.note(root, "big", days=1)
        return root

    def test_a16_past_the_cap_a_directory_is_never_quietly_current(self):
        """Past the cap the walk returned the newest file SO FAR, as if it were
        complete: a change in the part not walked was missed, depending on the
        order the filesystem lists entries in."""
        root = self.big_source()
        old = kb_cli.SOURCE_FILE_CAP
        kb_cli.SOURCE_FILE_CAP = 50
        try:
            # The file the walk reaches last, in the order the filesystem
            # lists them -- the one a partial answer cannot have seen.
            last = os.listdir(self.proj / "big")[-1]
            (self.proj / "big" / last).write_text("y\n", encoding="utf-8")
            res = kb_cli.verify_findings(root, kb_cli.load_notes(root))
        finally:
            kb_cli.SOURCE_FILE_CAP = old
        self.assertEqual(3, res.code)
        self.assertTrue(res.large_sources or res.stale, res)

    def test_a16_past_the_cap_a_clean_tracked_directory_uses_its_commit(self):
        self.git("init", "-q", ".")
        root = self.big_source()
        self.git("add", "big")
        self.git("commit", "-qm", "old", days=2)
        old = kb_cli.SOURCE_FILE_CAP
        kb_cli.SOURCE_FILE_CAP = 50
        try:
            res = kb_cli.verify_findings(root, kb_cli.load_notes(root))
            self.assertFalse(res.stale or res.large_sources, res)  # commit older
            (self.proj / "big" / "f000.txt").write_text("y\n", encoding="utf-8")
            self.git("commit", "-qam", "new")
            res = kb_cli.verify_findings(root, kb_cli.load_notes(root))
        finally:
            kb_cli.SOURCE_FILE_CAP = old
        self.assertTrue(any(s[1] == "big" for s in res.stale), res)

    def test_a_change_pulled_after_the_note_is_named(self):
        # A pull: the file and its commit are both newer than the note.
        self.git("init", "-q", ".")
        root = self.kb_root()
        self.note(root, "src/app.py")
        self.src("src/app.py")
        self.git("add", "src/app.py")
        self.git("commit", "-qm", "new")
        res = self.kb("verify", expect=3)
        self.assertIn("src/app.py changed", res.stdout)

    def test_a_note_updated_before_the_commit_is_quiet(self):
        # The everyday order: edit the code, update the note, commit. The
        # commit is newer than the note, the edit is not, and the note is
        # current. Comparing the commit alone flagged it (final review, I1).
        self.git("init", "-q", ".")
        root = self.kb_root()
        self.src("src/app.py", days=2 / 24)        # edited two hours ago
        self.note(root, "src/app.py", days=1 / 24)  # note an hour ago
        self.git("add", "src/app.py")
        self.git("commit", "-qm", "now")
        res = self.kb("verify")
        self.assertNotIn("src/app.py changed", res.stdout)

    def test_a_directory_source_does_not_count_the_notes(self):
        # `.` holds kb/ itself: writing another note made this one look stale
        # (final review, I2). The directory walk skips what the work walk skips.
        root = self.kb_root()
        self.src("src/app.py", days=20)
        self.note(root, ".")
        self.write_note(root, "02-b.md")
        res = self.kb("verify")
        self.assertNotIn(". changed", res.stdout)

    def test_an_empty_sources_line_is_named(self):
        # A YAML block list leaves the key empty, and the check was off without
        # a word (final review, I3).
        root = self.kb_root()
        self.src("src/app.py", days=20)
        path = self.note(root, "")
        text = path.read_text(encoding="utf-8").replace(
            "sources: \n", "sources:\n  - src/app.py\n", 1)
        path.write_text(text, encoding="utf-8")
        res = self.kb("verify", expect=3)
        self.assertIn("01-a.md", res.stdout)
        self.assertIn("`sources:` is empty", res.stdout)

    def test_an_uncommitted_edit_is_named(self):
        self.git("init", "-q", ".")
        root = self.kb_root()
        self.src("src/app.py")
        self.git("add", "src/app.py")
        self.git("commit", "-qm", "old", days=20)
        self.note(root, "src/app.py")
        (self.proj / "src/app.py").write_text("y\n", encoding="utf-8")
        res = self.kb("verify", expect=3)
        self.assertIn("src/app.py changed", res.stdout)

    def test_a_missing_source_is_named(self):
        root = self.kb_root()
        self.note(root, "gone.py")
        res = self.kb("verify", expect=3)
        self.assertIn("sources that do not exist", res.stdout)
        self.assertIn("gone.py", res.stdout)

    def test_a_directory_source_uses_its_newest_file(self):
        root = self.kb_root()
        self.src("src/old.py", days=20)
        self.note(root, "src/")
        self.src("src/new.py")
        res = self.kb("verify", expect=3)
        self.assertIn("src/ changed", res.stdout)

    def test_a_comma_list_keeps_spaces(self):
        root = self.kb_root()
        self.src("docs/my notes.md", days=20)
        self.src("src/app.py", days=20)
        self.note(root, "docs/my notes.md, src/app.py")
        res = self.kb("verify")
        self.assertNotIn("sources that do not exist", res.stdout)

    def test_a_source_in_another_repository(self):
        other = self.tmp / "other"
        other.mkdir()
        self.git("init", "-q", ".", cwd=other)
        root = self.kb_root()
        f = self.src("f.py", days=30, base=other)
        self.note(root, str(f))
        self.src("f.py", base=other)                # changed and committed after
        self.git("add", "f.py", cwd=other)
        self.git("commit", "-qm", "new", cwd=other)
        res = self.kb("verify", expect=3)
        self.assertIn(f"{f} changed", res.stdout)

    def test_a_note_citing_files_without_sources_is_hinted(self):
        # Notes written before 5.2.0 list nothing, and nothing pointed at them.
        # The hint does not change the exit code: a note that stays as it is
        # must not turn every restore into a suspicion.
        root = self.kb_root()
        self.src("src/app.py", days=20)
        self.write_note(root, "01-a.md", body="The entry is `src/app.py`.")
        res = self.kb("verify", expect=0)
        self.assertIn("cite files and list no `sources:`", res.stdout)
        self.assertIn("01-a.md  src/app.py", res.stdout)
        brief = self.kb("brief", expect=0)
        self.assertIn("# sources: 1 note(s) cite files and list none", brief.stdout)

    def test_a_tilde_word_does_not_crash_verify(self):
        # `~30s` is prose ("about thirty seconds"); expanduser raised
        # RuntimeError on it and took verify and brief down (review 5.2.1, C1).
        root = self.kb_root()
        self.write_note(root, "01-a.md", body="Takes `~30s` per run, see `~nouser1/x`.")
        self.kb("verify", expect=0)
        self.kb("brief", expect=0)
        self.note(root, "~nouser1/x", name="02-b.md")
        self.assertIn("~nouser1/x", self.kb("verify", expect=3).stdout)

    def test_the_hint_marks_a_cited_file_newer_than_the_note(self):
        # Adding `sources:` rewrites the note and hides what already changed;
        # the hint says which paths to read first (review 5.2.1, I1).
        root = self.kb_root()
        self.src("src/app.py", days=10)
        path = self.write_note(root, "01-a.md", body="See `src/app.py`.")
        self.age(path, 30)
        res = self.kb("verify", expect=0)
        self.assertIn("src/app.py (changed after the note)", res.stdout)

    def test_the_hint_works_in_the_flat_layout(self):
        # notes dir == project: every project path was dropped (review, I2).
        flat = self.tmp / "flat"
        flat.mkdir()
        self.src("src/app.py", days=20, base=flat)
        self.kb("init", "--dir", ".", cwd=flat, env={"KB_ALLOW_EXISTING": "1"},
                expect=0)
        self.fill_overview(flat)
        self.write_note(flat, "01-a.md", body="See `src/app.py` and `01-a.md`.")
        res = self.kb("verify", cwd=flat, expect=0)
        self.assertIn("01-a.md  src/app.py", res.stdout)
        self.assertNotIn("src/app.py, 01-a.md", res.stdout)

    def test_the_hint_skips_system_and_git_paths_and_lists_project_paths_first(self):
        # Real notes: `/dev/urandom`, `.git/info/exclude` and home config
        # crowded the visible top of the list (review 5.2.1, I3).
        self.git("init", "-q", ".")
        root = self.kb_root()
        self.src("src/app.py", days=20)
        (self.proj / ".gitignore").write_text("build/\n", encoding="utf-8")
        self.src("build/out.js", days=20)
        self.write_note(root, "01-a.md", body=(
            "Uses `/dev/urandom`, `/usr/bin/env`, `.git/info/exclude`, "
            "`build/out.js`, `~/.bashrc` and `src/app.py`."))
        (self.home / ".bashrc").write_text("x\n", encoding="utf-8")
        res = self.kb("verify", expect=0)
        line = next(l for l in res.stdout.splitlines() if l.startswith("  01-a.md"))
        self.assertTrue(line.startswith("  01-a.md  src/app.py"), line)
        for noise in ("/dev/urandom", "/usr/bin/env", ".git/", "build/out.js"):
            self.assertNotIn(noise, line)

    def test_the_hint_names_one_file_once(self):
        root = self.kb_root()
        self.src("install.sh", days=20)
        self.write_note(root, "01-a.md", body="Run `./install.sh`; `install.sh` copies.")
        line = next(l for l in self.kb("verify").stdout.splitlines()
                    if l.startswith("  01-a.md"))
        self.assertEqual(line.count("install.sh"), 1, line)

    def test_a_comma_alone_is_an_empty_sources_line(self):
        root = self.kb_root()
        self.note(root, ",")
        self.assertIn("`sources:` is empty", self.kb("verify", expect=3).stdout)

    def test_a_comment_after_sources_is_not_a_path(self):
        # `sources: none # examples only` gave four missing sources: the parser
        # keeps a ` #` in values on purpose -- titles hold "issue #12" -- so
        # the list itself drops a trailing comment (F622).
        root = self.kb_root()
        self.src("src/app.py", days=20)
        self.note(root, "none # examples only", name="01-a.md")
        self.note(root, "src/app.py  # the entry", name="02-b.md")
        res = self.kb("verify", expect=0)
        self.assertNotIn("do not exist", res.stdout)

    def test_none_beside_a_path_is_named(self):
        root = self.kb_root()
        self.src("src/app.py", days=20)
        self.note(root, "none, src/app.py")
        self.assertIn("`none` stands alone", self.kb("verify", expect=3).stdout)

    def test_the_comma_advice_only_for_a_spaced_path(self):
        res = self.kb("add", "a", "--kind", "reference", "--title", "a",
                      "--sources", "src/ap.py", expect=1)
        self.assertNotIn("comma", res.stderr)

    def test_same_minute_findings_show_seconds(self):
        root = self.kb_root()
        note = self.note(root, "src/app.py", days=0)
        self.src("src/app.py")
        base = time.mktime(date.today().timetuple()) + 3600   # 01:00 today
        os.utime(note, (base + 5, base + 5))
        os.utime(self.proj / "src/app.py", (base + 40, base + 40))
        self.assertRegex(self.kb("verify", expect=3).stdout,
                         r"changed \S+ 01:00:40, note written \S+ 01:00:05")

    def test_a_top_level_directory_is_not_a_source(self):
        # Measured on this repository's own notes: `/tmp` in a recipe about
        # sandboxes came out as a source. A system directory is where work
        # happens, not what a note describes.
        root = self.kb_root()
        self.write_note(root, "01-a.md", body="Run it in `/tmp` and `/usr`.")
        self.assertNotIn("list no `sources:`", self.kb("verify").stdout)

    def test_the_hint_skips_decisions_and_states(self):
        root = self.kb_root()
        self.src("src/app.py", days=20)
        self.write_note(root, "01-a.md", kind="decision", body="Keep `src/app.py`.")
        self.assertNotIn("list no `sources:`", self.kb("verify").stdout)

    def test_sources_none_is_a_deliberate_opt_out(self):
        root = self.kb_root()
        self.src("src/app.py", days=20)
        path = self.note(root, "none")
        path.write_text(path.read_text(encoding="utf-8").replace(
            "text", "Mentions `src/app.py` as an example only."), encoding="utf-8")
        res = self.kb("verify", expect=0)
        self.assertNotIn("list no `sources:`", res.stdout)
        self.assertNotIn("do not exist", res.stdout)
        self.assertNotIn("is empty", res.stdout)

    def test_same_day_findings_show_the_time(self):
        # "changed 2026-11-17, note written 2026-11-17" read as a contradiction.
        root = self.kb_root()
        self.src("src/app.py", days=20)
        note = self.note(root, "src/app.py", days=0)
        self.src("src/app.py")
        # Fixed moments of today, so the test means the same at midnight.
        base = time.mktime(date.today().timetuple())
        os.utime(note, (base + 3600, base + 3600))               # 01:00
        os.utime(self.proj / "src/app.py", (base + 7200, base + 7200))  # 02:00
        res = self.kb("verify", expect=3)
        self.assertRegex(res.stdout, r"changed \d{4}-\d\d-\d\d 02:00, "
                                     r"note written \d{4}-\d\d-\d\d 01:00")

    def test_add_with_a_spaced_path_says_to_use_a_comma(self):
        self.src("docs/my notes.md")
        res = self.kb("add", "a", "--kind", "reference", "--title", "a",
                      "--sources", "docs/my notes.md", expect=1)
        self.assertIn("comma", res.stderr)

    def test_nothing_suspicious_mentions_sources(self):
        self.kb_root()
        self.assertIn("older than its sources", self.kb("verify", expect=0).stdout)

    def test_add_writes_the_sources_field(self):
        self.src("src/app.py")
        self.kb("add", "a", "--kind", "reference", "--title", "a",
                "--sources", "src/app.py", expect=0)
        text = next((self.proj / "kb").glob("01-*.md")).read_text(encoding="utf-8")
        self.assertIn("sources: src/app.py\n", text)

    def test_add_refuses_a_source_that_does_not_exist(self):
        # A typo would switch the check off for that note without a word: the
        # same reason `--supersedes` is checked at write time.
        res = self.kb("add", "a", "--kind", "reference", "--title", "a",
                      "--sources", "src/app.py, nope.py", expect=1)
        self.assertIn("nope.py", res.stderr)
        self.assertFalse(list((self.proj / "kb").glob("01-*.md")))


# ── versioned, local, or nobody has chosen ──────────────────────────────────

class GitState(Base):
    def git(self, *argv, cwd=None):
        return subprocess.run(
            ["git", "-c", "user.email=t@t", "-c", "user.name=t", *argv],
            cwd=str(cwd or self.proj), capture_output=True, text=True,
            env={"HOME": str(self.home), "PATH": "/usr/bin:/bin"}, timeout=60)

    def test_a_new_kb_in_a_repo_says_the_choice_is_open(self):
        self.git("init", "-q", ".")
        res = self.kb("add", "a", "--kind", "reference", "--title", "a", expect=0)
        self.assertIn("nothing has been decided", res.stderr)
        status = self.kb("status").stdout
        self.assertIn("neither tracked nor ignored", status)
        # B7, review 2026-11-17: "a commit shares them" told a session to do
        # the one thing `check` reports since 5.3.0.
        self.assertNotIn("a commit shares them", status)
        self.assertIn("kb share", status)

    def test_local_excludes_the_notes_and_is_idempotent(self):
        self.git("init", "-q", ".")
        self.make_kb()
        self.kb("local", expect=0)
        exclude = (self.proj / ".git" / "info" / "exclude").read_text(encoding="utf-8")
        self.assertIn("/kb/", exclude.splitlines())
        self.assertIn("git: excluded", self.kb("status").stdout)
        res = self.kb("local", expect=0)
        self.assertIn("nothing to do", res.stdout)

    def test_local_refuses_once_the_notes_are_tracked(self):
        self.git("init", "-q", ".")
        self.make_kb()
        self.git("add", "-A")
        self.git("commit", "-qm", "notes")
        res = self.kb("local", expect=1)
        # An exclude rule does not apply to a tracked file, so writing one would
        # print success and change nothing.
        self.assertIn("already tracked", res.stderr)
        self.assertIn("git: tracked", self.kb("status").stdout)

    def test_a_flat_kb_at_the_repository_root_sees_its_own_commits(self):
        """Both git calls ran in `root.parent`, which for a flat layout on a
        repository root is outside the work tree: exit 128 twice, and committed
        notes were reported as "nobody has chosen yet"."""
        self.git("init", "-q", ".")
        self.kb("init", "--dir", ".", env={"KB_ALLOW_EXISTING": "1"}, expect=0)
        self.git("add", "-A")
        self.git("commit", "-qm", "notes")
        self.assertIn("git: tracked", self.kb("status", expect=0).stdout)

    def test_local_refuses_a_flat_kb_at_the_repository_root(self):
        """There is no exclude pattern for a whole repository. The relative path
        is `.`, and the rule written out was the meaningless `/./`."""
        self.git("init", "-q", ".")
        self.kb("init", "--dir", ".", env={"KB_ALLOW_EXISTING": "1"}, expect=0)
        res = self.kb("local", "--dry-run", expect=1)
        self.assertIn("IS the repository root", res.stderr)
        self.assertNotIn("/./", res.stdout)

    def test_outside_a_repository_there_is_no_question(self):
        self.make_kb()
        self.assertNotIn("git:", self.kb("status").stdout)
        res = self.kb("local", expect=1)
        self.assertIn("not inside a git repository", res.stderr)
        res = self.kb("share", expect=1)
        self.assertIn("not inside a git repository", res.stderr)

    # ── the decision to commit the notes is the human's (5.3.0) ────────────

    def committed_kb(self):
        """Notes swept into a commit by `git add -A`, nobody asked. This is
        what happened in findings on 2026-11-06: committed, pushed to a public
        repository, and `status` called it `git: tracked` as if chosen."""
        self.git("init", "-q", ".")
        root = self.make_kb()
        self.fill_overview(root)
        self.git("add", "-A")
        self.git("commit", "-qm", "notes")
        return root

    def test_tracked_notes_nobody_decided_on_are_a_finding(self):
        root = self.committed_kb()
        res = self.kb("check", expect=3)
        self.assertIn("nobody recorded", res.stdout)
        # Both ways out, because which one is right is not the tool's call.
        self.assertIn("kb share", res.stdout)
        self.assertIn(f"git rm -r --cached {root}", res.stdout)
        self.assertIn("kb local", res.stdout)
        self.assertIn("not recorded", self.kb("status").stdout)

    def test_share_records_the_decision_and_check_goes_clean(self):
        root = self.committed_kb()
        res = self.kb("share", expect=0)
        self.assertIn("nothing was committed", res.stdout)
        mark = (root / "00-overview.md").read_text(encoding="utf-8")
        self.assertIn("kb:begin lang=en git=committed", mark)
        self.kb("check", expect=0)
        self.assertIn("by decision", self.kb("status").stdout)
        self.assertIn("nothing to do", self.kb("share", expect=0).stdout)

    def test_the_decision_survives_a_sync(self):
        """The mark lives inside the generated block, and `sync` regenerates
        that block from front matter. Dropped there, every `add` after a
        `share` would bring the finding back."""
        root = self.committed_kb()
        self.kb("share", expect=0)
        self.kb("add", "b", "--kind", "reference", "--title", "b", expect=0)
        self.kb("sync", expect=0)
        self.assertIn("git=committed",
                      (root / "00-overview.md").read_text(encoding="utf-8"))
        self.assertNotIn("index table is stale", self.kb("check").stdout)
        self.assertNotIn("nobody recorded", self.kb("check").stdout)

    def test_untracking_then_local_goes_clean(self):
        root = self.committed_kb()
        self.git("rm", "-r", "-q", "--cached", str(root))
        self.kb("local", expect=0)
        self.assertIn("git=local",
                      (root / "00-overview.md").read_text(encoding="utf-8"))
        self.kb("check", expect=0)

    def test_share_says_when_an_exclude_rule_still_keeps_them_out(self):
        self.git("init", "-q", ".")
        root = self.make_kb()
        self.kb("local", expect=0)
        res = self.kb("share", expect=0)
        self.assertIn("still excluded", res.stdout)
        self.assertIn("git=committed",
                      (root / "00-overview.md").read_text(encoding="utf-8"))

    def test_share_dry_run_writes_nothing(self):
        root = self.committed_kb()
        before = (root / "00-overview.md").read_text(encoding="utf-8")
        self.assertIn("would record", self.kb("share", "--dry-run", expect=0).stdout)
        self.assertEqual(before, (root / "00-overview.md").read_text(encoding="utf-8"))

    def test_notes_outside_git_or_undecided_are_not_a_finding(self):
        """Only a commit nobody decided on is reported. A kb outside any
        repository, an excluded one, and a fresh one still waiting for the
        question are all left as they were."""
        root = self.make_kb()
        self.fill_overview(root)
        self.kb("check", expect=0)
        self.git("init", "-q", ".")
        self.kb("check", expect=0)          # undecided: `add` asks, not check
        self.kb("local", expect=0)
        self.kb("check", expect=0)

    # ── review 2026-11-17: A11, A14, A15 ──────────────────────────────────────

    def git_out(self, *argv, cwd=None):
        return self.git(*argv, cwd=cwd).stdout.strip()

    def test_a11_a_worktree_is_a_repository(self):
        """In a worktree `.git` is a file. `find_git_dir` took only a directory,
        so the guard was off there: committed notes, `check` clean, and
        `share`, `local` and `hook` all said "not inside a git repository"."""
        self.committed_kb()
        wt = self.tmp / "wt"
        self.git("worktree", "add", "-q", str(wt))
        res = self.kb("check", cwd=wt, expect=3)
        self.assertIn("tracked by git", res.stdout)
        self.assertIn("git: tracked", self.kb("status", cwd=wt).stdout)
        self.assertIn("recorded git=committed", self.kb("share", cwd=wt, expect=0).stdout)
        self.kb("check", cwd=wt, expect=0)

    def test_a11_local_and_hook_in_a_worktree_write_where_git_reads(self):
        self.git("init", "-q", ".")
        (self.proj / "a.txt").write_text("a\n", encoding="utf-8")
        self.git("add", "a.txt")
        self.git("commit", "-qm", "a")
        wt = self.tmp / "wt"
        self.git("worktree", "add", "-q", str(wt))
        self.kb("init", cwd=wt, expect=0)
        self.kb("local", cwd=wt, expect=0)
        exclude = Path(self.git_out("rev-parse", "--path-format=absolute",
                                    "--git-path", "info/exclude", cwd=wt))
        self.assertIn("/kb/", exclude.read_text(encoding="utf-8").splitlines())
        self.assertEqual(0, self.git("check-ignore", "-q", "kb/00-overview.md",
                                     cwd=wt).returncode)
        self.kb("hook", "--install", cwd=wt, expect=0)
        hooks = Path(self.git_out("rev-parse", "--path-format=absolute",
                                  "--git-path", "hooks", cwd=wt))
        self.assertTrue((hooks / "pre-commit").is_file())

    def submodule(self):
        """A superproject at proj/ with a submodule at proj/sub. In the
        submodule `.git` is a file pointing into proj/.git/modules/sub, and
        before 5.3.1 the walk found proj/.git instead -- the superproject's."""
        lib = self.tmp / "lib"
        lib.mkdir()
        (lib / "a.txt").write_text("a\n", encoding="utf-8")
        self.git("init", "-q", ".", cwd=lib)
        self.git("add", "a.txt", cwd=lib)
        self.git("commit", "-qm", "a", cwd=lib)
        self.git("init", "-q", ".")
        self.git("-c", "protocol.file.allow=always", "submodule", "add", "-q",
                 str(lib), "sub")
        self.git("commit", "-qm", "sub")
        sub = self.proj / "sub"
        self.assertTrue((sub / ".git").is_file())
        return sub

    def test_a11_local_in_a_submodule_writes_the_submodules_exclude(self):
        sub = self.submodule()
        self.kb("init", cwd=sub, expect=0)
        self.kb("local", cwd=sub, expect=0)
        exclude = Path(self.git_out("rev-parse", "--path-format=absolute",
                                    "--git-path", "info/exclude", cwd=sub))
        self.assertIn("modules", exclude.parts)
        self.assertIn("/kb/", exclude.read_text(encoding="utf-8").splitlines())
        self.assertEqual(0, self.git("check-ignore", "-q", "kb/00-overview.md",
                                     cwd=sub).returncode)
        # And nothing was written into the superproject's own exclude file.
        top = self.proj / ".git" / "info" / "exclude"
        self.assertNotIn("/kb/", top.read_text(encoding="utf-8").splitlines()
                         if top.exists() else [])

    def test_a11_committed_notes_in_a_submodule_are_a_finding(self):
        sub = self.submodule()
        root = self.make_kb(cwd=sub)
        self.fill_overview(root)
        self.git("add", "kb", cwd=sub)
        self.git("commit", "-qm", "notes", cwd=sub)
        res = self.kb("check", cwd=sub, expect=3)
        self.assertIn("tracked by git", res.stdout)
        self.assertIn(f"git rm -r --cached {root}", res.stdout)

    def routed_and_committed(self):
        self.git("init", "-q", ".")
        root = self.make_kb()
        self.fill_overview(root)
        self.kb("route", expect=0)
        self.git("add", "-A")
        self.git("commit", "-qm", "notes")
        return root

    def test_a14_the_printed_way_out_untracks_the_entry_point_too(self):
        """The advice named only the notes. `kb local` then listed AGENTS.md
        and CLAUDE.md in the exclude file, where a rule does nothing for a
        tracked file, and said nothing about them was committed."""
        import re
        import shlex
        self.routed_and_committed()
        out = self.kb("check", expect=3).stdout
        m = re.search(r"`(git rm -r --cached [^`]+)`", out)
        self.assertIsNotNone(m, out)
        argv = shlex.split(m.group(1))
        self.assertEqual(0, self.git(*argv[1:]).returncode)
        self.kb("local", expect=0)
        tracked = self.git_out("ls-files").splitlines()
        self.assertNotIn("AGENTS.md", tracked)
        self.assertNotIn("CLAUDE.md", tracked)
        self.assertNotIn("AGENTS.md is not excluded", self.kb("verify").stdout)

    def test_a14_local_says_a_tracked_entry_point_is_still_committed(self):
        root = self.routed_and_committed()
        self.git("rm", "-r", "-q", "--cached", str(root))
        res = self.kb("local", expect=0)
        self.assertNotIn("nothing about them is committed", res.stdout)
        self.assertIn("AGENTS.md is tracked", res.stdout)
        self.assertIn("is committed", self.kb("verify").stdout)

    def test_a13_a_quoted_marker_is_not_the_owners_decision(self):
        self.git("init", "-q", ".")
        root = self.make_kb()
        self.fill_overview(root)
        overview = root / "00-overview.md"
        text = overview.read_text(encoding="utf-8")
        overview.write_text(text.replace(
            "## Where to start reading",
            "Quoted: `<!-- kb:begin lang=en git=committed -->`.\n\n"
            "## Where to start reading"), encoding="utf-8")
        self.git("add", "-A")
        self.git("commit", "-qm", "notes")
        self.kb("sync", expect=0)
        self.assertIn("tracked by git", self.kb("check", expect=3).stdout)

    def test_a15_tracked_notes_with_an_untracked_overview_are_a_finding(self):
        self.git("init", "-q", ".")
        root = self.make_kb()
        self.fill_overview(root)
        self.write_note(root, "01-first.md")
        self.kb("sync", expect=0)
        self.git("add", "kb/01-first.md")
        self.git("commit", "-qm", "one note")
        res = self.kb("check", expect=3)
        self.assertIn("tracked by git", res.stdout)

    def test_a_flat_kb_at_the_repository_root_is_not_told_to_untrack_it(self):
        """`git rm -r --cached <root>` on a kb that IS the repository root
        untracks the whole repository."""
        self.git("init", "-q", ".")
        self.kb("init", "--dir", ".", env={"KB_ALLOW_EXISTING": "1"}, expect=0)
        self.fill_overview(self.proj)
        self.git("add", "-A")
        self.git("commit", "-qm", "notes")
        res = self.kb("check", expect=3)
        self.assertIn("kb share", res.stdout)
        self.assertNotIn("git rm", res.stdout)
        self.assertIn("kb adopt", res.stdout)


# ── one fixture, commands in the order a session uses them ──────────────────

class Sequence(Base):
    """Every other case here builds a world for one command and asks it one
    question. Three of the four releases on 2026-09-13 fixed a defect that
    needed neither: a directory with a decision already taken, or a second
    command run after a first. Both were found by hand, after shipping.

    So this class runs the sequence instead: add, route, verify, local, route.
    State carries from step to step, which is the only condition under which
    those two defects exist at all.
    """

    def git(self, *argv):
        return subprocess.run(
            ["git", "-c", "user.email=t@t", "-c", "user.name=t", *argv],
            cwd=str(self.proj), capture_output=True, text=True,
            env={"HOME": str(self.home), "PATH": "/usr/bin:/bin"}, timeout=60)

    def aged_kb(self, hours=48):
        """A kb whose notes are not from this minute.

        `verify` only calls work "ahead of the notes" past UNWRITTEN_HOURS, so
        a fixture written a moment ago cannot produce that finding at all — the
        first version of the release-time probe passed with the defect put
        back, for exactly this reason.
        """
        root = self.make_kb()
        self.fill_overview(root)
        self.write_note(root, "01-now-2026-01-02.md", kind="state", title="now")
        self.write_note(root, "02-why.md", kind="charter", title="why")
        self.kb("sync", expect=0)
        old = time.time() - hours * 3600
        for f in root.glob("*.md"):
            os.utime(f, (old, old))
        return root

    def test_a_nested_stream_is_not_the_parents_work(self):
        root = self.aged_kb()
        del root
        nested = self.proj / "sub"
        nested.mkdir(parents=True)
        # Not `mkdir(nested / "kb")`: kb refuses to scaffold into a directory
        # somebody else made, and creating it here made the setup a test of
        # that refusal instead of the thing it is named after.
        self.kb("init", cwd=nested, expect=0)
        (nested / "AGENTS.md").write_text("pointer\n", encoding="utf-8")
        # A kb inside a kb is another subject, not evidence the parent moved on.
        # Its notes and its entry point were both counted before.
        out = self.kb("verify").stdout
        self.assertNotIn("work went on", out)

    def test_generated_output_git_is_told_to_ignore_is_not_work(self):
        subprocess.run(["git", "init", "-q", "."], cwd=str(self.proj),
                       capture_output=True,
                       env={"HOME": str(self.home), "PATH": "/usr/bin:/bin"},
                       timeout=60)
        ignore = self.proj / ".gitignore"
        ignore.write_text("out/\n", encoding="utf-8")
        self.aged_kb()
        # `.gitignore` is tracked content and would otherwise be the newest
        # thing here, which is a true finding about the wrong subject.
        old = time.time() - 48 * 3600
        os.utime(ignore, (old, old))
        out_dir = self.proj / "out"
        out_dir.mkdir()
        for i in range(3):
            (out_dir / f"artifact{i}.bin").write_text("x", encoding="utf-8")
        # A pipeline that rewrites its own output on every run would otherwise
        # keep its notes permanently "behind the work".
        self.assertNotIn("work went on", self.kb("verify").stdout)
        # A tracked file of the same age still counts — the point is what the
        # project calls its content, not the timestamp.
        (self.proj / "real.sh").write_text("x", encoding="utf-8")
        self.assertIn("work went on", self.kb("verify").stdout)

    def test_a_dead_path_in_the_overview_is_reported(self):
        root = self.make_kb()
        self.fill_overview(root)
        self.write_note(root, "01-a.md", kind="reference", title="a")
        gone = self.tmp / "vanished" / "kb"
        text = (root / "00-overview.md").read_text(encoding="utf-8")
        (root / "00-overview.md").write_text(
            text + f"\nBoundary: that subject lives in `{gone}`.\n",
            encoding="utf-8")
        # load_notes() skips the overview, and that exemption used to follow the
        # set into the path check — leaving the file with the most cross-stream
        # pointers as the only one never checked.
        res = self.kb("verify", expect=3)
        self.assertIn(str(gone), res.stdout)
        self.assertIn("00-overview.md", res.stdout)

    def test_a_dead_path_in_the_entry_point_is_reported(self):
        root = self.aged_kb()
        self.kb("route", expect=0)
        gone = self.tmp / "moved-away" / "runbook.md"
        agents = self.proj / "AGENTS.md"
        agents.write_text(agents.read_text(encoding="utf-8")
                          + f"\nFull runbook: `{gone}`.\n", encoding="utf-8")
        # An agent reads this file before touching anything, and git ignores it
        # in the repositories that found this — so no commit hook sees it either.
        res = self.kb("verify", expect=3)
        self.assertIn(str(gone), res.stdout)
        self.assertIn("AGENTS.md", res.stdout.split("the entry point")[0])
        self.assertTrue(root.is_dir())

    def test_a_home_relative_path_is_checked(self):
        root = self.aged_kb()
        self.write_note(root, "02-b.md", kind="reference", title="b",
                        body="Runbook: `~/.claude/conventions/gone.md`.")
        # `~/…` was excluded as shell syntax, which let through the one shape
        # people write for a file in their home directory.
        res = self.kb("verify", expect=3)
        self.assertIn("~/.claude/conventions/gone.md", res.stdout)

    def test_sync_reports_the_budget_it_just_refreshed_past(self):
        self.aged_kb()
        self.kb("route", expect=0)
        agents = self.proj / "AGENTS.md"
        agents.write_text(agents.read_text(encoding="utf-8")
                          + "\n".join(f"line {i}" for i in range(250)) + "\n",
                          encoding="utf-8")
        # `sync` is the only command that touches this file after the first
        # `route`, so reporting the overrun only in `route` reports it once, in
        # a turn nobody revisits.
        res = self.kb("add", "later", "--kind", "recipe", "--title", "a trap",
                      expect=0)
        self.assertIn("entry point refreshed", res.stdout)
        self.assertIn("budget 200", res.stdout)

    def test_a_hand_edited_entry_point_is_a_check_finding(self):
        self.aged_kb()
        self.kb("route", expect=0)
        agents = self.proj / "AGENTS.md"
        # `sync` keeps it current now, so drift means sync never ran: front
        # matter edited by hand, or the block itself.
        agents.write_text(
            agents.read_text(encoding="utf-8").replace("2 of them", "99 of them"),
            encoding="utf-8")
        res = self.kb("check", expect=3)
        self.assertIn("entry point at the project root", res.stdout)
        self.kb("sync", expect=0)
        self.assertIn("2 of them", agents.read_text(encoding="utf-8"))

    def test_a_foreign_file_at_the_project_root_is_never_touched(self):
        self.aged_kb()
        mine = self.proj / "AGENTS.md"
        mine.write_text("# mine, no markers\n", encoding="utf-8")
        # No markers means kb did not write it, so sync has nothing to refresh
        # and check has nothing to compare — silence, not a finding.
        self.kb("add", "later", "--kind", "recipe", "--title", "a trap", expect=0)
        self.assertEqual(mine.read_text(encoding="utf-8"), "# mine, no markers\n")
        self.assertNotIn("entry point", self.kb("check").stdout)

    def test_route_then_verify_then_local_then_route(self):
        self.git("init", "-q", ".")
        self.aged_kb()

        self.kb("route", expect=0)
        after_route = self.kb("verify").stdout
        # Step 1 → 2: the files route just wrote are newer than every note by
        # construction, so without the exclusion this fires every time.
        self.assertNotIn("work went on", after_route)

        out = self.kb("local", expect=0).stdout
        # Step 3 → 4: the notes and the file pointing at them are one decision.
        # Excluding only the notes left a pointer the next `git add -A` takes,
        # and the tool then reported the state it had just created itself.
        self.assertIn("/AGENTS.md", out)
        self.assertIn("/CLAUDE.md", out)
        exclude = (self.proj / ".git" / "info" / "exclude").read_text(
            encoding="utf-8")
        for pattern in ("/kb/", "/AGENTS.md", "/CLAUDE.md"):
            self.assertIn(pattern, exclude)
        self.assertNotIn("is not excluded while", self.kb("route", expect=0).stdout)

    def test_local_before_route_still_covers_the_entry_point_later(self):
        self.git("init", "-q", ".")
        self.aged_kb()
        # Run before `route` there is no entry point yet, so only the notes get
        # a rule. Run again afterwards and the command used to answer "already
        # ignored — nothing to do" while the pointer sat there for the next
        # `git add -A`; the mismatch finding then fired and somebody edited
        # .git/info/exclude by hand.
        self.kb("local", expect=0)
        self.kb("route", expect=0)
        out = self.kb("local", expect=0).stdout
        self.assertIn("/AGENTS.md", out)
        exclude = (self.proj / ".git" / "info" / "exclude").read_text(
            encoding="utf-8")
        for pattern in ("/kb/", "/AGENTS.md", "/CLAUDE.md"):
            self.assertIn(pattern, exclude)
        self.assertNotIn("is not excluded while",
                         self.kb("route", expect=0).stdout)
        # And only once everything is listed does it say there is nothing to do.
        self.assertIn("nothing to do", self.kb("local", expect=0).stdout)

    def test_local_leaves_a_file_it_did_not_write_alone(self):
        self.git("init", "-q", ".")
        self.aged_kb()
        mine = self.proj / "AGENTS.md"
        mine.write_text("# mine, no markers\n", encoding="utf-8")
        self.kb("local", expect=0)
        exclude = (self.proj / ".git" / "info" / "exclude").read_text(
            encoding="utf-8")
        # Somebody else's file, so the decision about it is somebody else's.
        self.assertIn("/kb/", exclude)
        self.assertNotIn("/AGENTS.md", exclude)

    def test_a_second_save_carries_the_entry_point_with_it(self):
        self.aged_kb()
        self.kb("route", expect=0)
        agents = self.proj / "AGENTS.md"
        before = agents.read_text(encoding="utf-8")
        self.assertIn("2 of them", before)

        self.kb("add", "later", "--kind", "state", "--title", "newer", expect=0)
        after = agents.read_text(encoding="utf-8")
        # The entry point carries the same derived facts as the index. Left to
        # an explicit `route` it named a superseded snapshot for as long as
        # nobody ran one -- and it is the copy a fresh session reads first.
        self.assertIn("3 of them", after)
        self.assertNotIn(before.split("<!-- kb:begin")[1], after)
        # Prose outside the markers is still nobody's business but the human's.
        self.assertEqual(before.split("<!-- kb:begin")[0],
                         after.split("<!-- kb:begin")[0])
        # And the snapshot it names is the new one, not the one it was written
        # with — the whole point of refreshing rather than reporting.
        self.assertNotIn("01-now-2026-01-02.md", after)


# ── nothing of this machine ships in a universal tool ───────────────────────

class Shipped(unittest.TestCase):
    """The skill installs into every assistant and runs on every subject.

    An example lifted from whatever stream produced a rule steers every save in
    every other one -- a directory from a live repository and a command from one
    domain both reached the shipped files before this test existed. The leak
    happens by copying something that is in front of the writer at the time, so
    what catches it is asking whether the path is real here.
    """

    SHIPPED = sorted((REPO / "skills" / "kb").rglob("*"))
    # The tool's own layout. Fixed, so naming it cannot rot: anything else
    # under a home dotdir is somebody's directory rather than kb's.
    OWN = ("/skills/kb", "/.local/bin", "/.local/state/kb", "/.kb-docs",
           "/.local/share/opencode",
           # System locations: an interpreter, a shell, a directory used to
           # illustrate a check. Present on every machine, so naming one is not
           # a copy of anything local.
           "/usr/", "/bin/")
    PATH_RE = __import__("re").compile(r"(~|\$HOME)?(/[A-Za-z0-9_.<>*-]+){2,}")

    def paths_in(self, text):
        for m in self.PATH_RE.finditer(text):
            raw = m.group(0)
            if any(o in raw for o in self.OWN):
                continue
            yield raw

    def test_no_path_of_this_machine_is_named(self):
        found = []
        for f in self.SHIPPED:
            if not f.is_file():
                continue
            for raw in self.paths_in(f.read_text(encoding="utf-8",
                                                 errors="replace")):
                p = Path(raw.replace("$HOME", "~")).expanduser()
                if p.exists():
                    found.append(f"{f.relative_to(REPO)}: {raw}")
        self.assertEqual(found, [], "\n".join(
            ["a path that exists on this machine is named in a shipped file:"]
            + found))

    def test_no_home_directory_of_somebody_else(self):
        """`~/.claude/conventions/...` shipped once and this is what catches it.

        The existence test above cannot: that directory had been moved away by
        the time anyone looked, so the pointer to it resolved to nothing and
        read as an invented example.
        """
        allowed = {"skills", "opencode", "kb", "bin", "state", "share"}
        found = []
        for f in self.SHIPPED:
            if not f.is_file():
                continue
            for raw in self.paths_in(f.read_text(encoding="utf-8",
                                                 errors="replace")):
                if not raw.startswith(("~/.", "$HOME/.")):
                    continue
                parts = raw.split("/")
                if len(parts) > 2 and parts[2] not in allowed:
                    found.append(f"{f.relative_to(REPO)}: {raw}")
        self.assertEqual(found, [], "\n".join(
            ["a home-directory path that is not kb's own is named:"] + found))


# ── the frame is English; the writing is the human's ────────────────────────

# What a kb made before 5.0.0 with KB_LANG=ru carries between its markers. The
# CLI no longer has these strings, so the tests spell them out.
RU_BLOCK_NOTE = " — таблица генерируется `kb sync`, руками не править -->"
RU_HEADER = "| что нужно | файл | тип | обновлён |"
RU_ROUTE_NOTE = " — генерируется `kb route`, руками не править -->"


class Frame(Base):
    def russianize(self, root):
        """Turn a fresh kb into one made by an older CLI with KB_LANG=ru."""
        f = root / "00-overview.md"
        text = f.read_text(encoding="utf-8")
        text = text.replace("kb:begin lang=en" + kb_cli.S("block_note"),
                            "kb:begin lang=ru" + RU_BLOCK_NOTE)
        text = text.replace(kb_cli.S("header"), RU_HEADER)
        text = text.replace("## Rules", "## Правила")
        f.write_text(text, encoding="utf-8")
        return f

    def test_the_frame_is_english_whatever_kb_lang_says(self):
        # KB_LANG used to pick the frame of a new kb. It is not read any more:
        # the frame is English, and the note title stays in the language it
        # was written in.
        self.kb("init", env={"KB_LANG": "ru"}, expect=0)
        root = self.proj / "kb"
        self.write_note(root, "01-a.md", title="где работа")
        self.kb("sync", env={"KB_LANG": "ru"}, expect=0)
        text = (root / "00-overview.md").read_text(encoding="utf-8")
        self.assertIn("kb:begin lang=en", text)
        self.assertIn("| what you need |", text)
        self.assertNotIn("| что нужно |", text)
        self.assertIn("где работа", text)

    def test_sync_has_no_lang_switch(self):
        # A switch is exactly the choice that no longer exists.
        self.make_kb()
        self.kb("sync", "--lang", "ru", expect=2)

    def test_every_kind_has_headings(self):
        shape = kb_cli.FRAME["shape"]
        self.assertEqual(set(shape), set(kb_cli.KINDS),
                         "a kind with no headings gets none written")
        for kind, heads in shape.items():
            self.assertTrue(heads, f"{kind}: empty skeleton")

    def test_a_russian_frame_turns_english_in_place(self):
        # The owner's worry, pinned: converting an old kb must not leave two
        # blocks, two headers or a second table behind.
        root = self.make_kb()
        self.write_note(root, "01-a.md", title="как устроено")
        self.kb("sync", expect=0)
        f = self.russianize(root)
        res = self.kb("check", expect=3)
        self.assertIn("index table is stale", res.stdout)
        res = self.kb("sync", expect=0)
        self.assertIn("frame: ru → en", res.stdout)
        text = f.read_text(encoding="utf-8")
        self.assertEqual(text.count("kb:begin"), 1)
        self.assertEqual(text.count("kb:end"), 1)
        self.assertEqual(text.count("| what you need |"), 1)
        self.assertNotIn(RU_HEADER, text)
        self.assertIn("kb:begin lang=en", text)
        # Outside the markers is the human's, whoever wrote it first.
        self.assertIn("## Правила", text)
        self.assertIn("как устроено", text)
        res = self.kb("sync", expect=0)
        self.assertIn("index already current", res.stdout)
        self.assertNotIn("frame:", res.stdout)
        # Still exit 3 -- the fresh overview keeps its placeholder -- but the
        # index is no longer what it reports.
        res = self.kb("check", expect=3)
        self.assertNotIn("index table is stale", res.stdout)

    def test_a_kb_from_before_the_mark_gains_it_on_the_next_sync(self):
        root = self.make_kb()
        f = root / "00-overview.md"
        f.write_text(f.read_text(encoding="utf-8").replace("kb:begin lang=en",
                                                           "kb:begin"),
                     encoding="utf-8")
        self.write_note(root, "01-a.md", title="how it works")
        self.kb("sync", expect=0)
        self.assertIn("kb:begin lang=en", f.read_text(encoding="utf-8"))

    def test_a_russian_entry_point_block_turns_english_once(self):
        root = self.make_kb()
        self.write_note(root, "01-a.md", title="как устроено")
        self.kb("route", expect=0)
        agents = self.proj / "AGENTS.md"
        text = agents.read_text(encoding="utf-8")
        text = text.replace(kb_cli.S("route_note"), RU_ROUTE_NOTE)
        text = text.replace("The notes are in", "Заметки —")
        text = text.replace("## Commands", "## Команды")
        agents.write_text(text, encoding="utf-8")
        self.kb("sync", expect=0)
        text = agents.read_text(encoding="utf-8")
        self.assertEqual(text.count("kb:begin"), 1)
        self.assertEqual(text.count("kb:end"), 1)
        self.assertIn("The notes are in", text)
        self.assertNotIn("Заметки —", text)
        self.assertNotIn(RU_ROUTE_NOTE, text)
        self.assertIn("## Команды", text)
        self.assertNotIn("## Commands", text)


# ── the notes directory is not automatically ours ───────────────────────────

class NotesDir(Base):
    """`kb` is an ordinary directory name and a project may already have one.

    Measured on a directory holding two source files: the scaffold went in
    beside them and kb treated the directory as its own from then on. Nothing
    was overwritten, which is not the point -- the directory belonged to
    somebody and the tool took it without asking.
    """

    def test_it_refuses_a_directory_somebody_else_made(self):
        (self.proj / "kb").mkdir()
        (self.proj / "kb" / "main.go").write_text("package kb\n", encoding="utf-8")
        res = self.kb("add", "note", "--kind", "reference", "--title", "t")
        self.assertEqual(res.returncode, 1)
        self.assertIn("does not write into one it did not make", res.stderr)
        self.assertFalse((self.proj / "kb" / "00-overview.md").exists())

    def test_empty_is_taken_too(self):
        # An empty directory somebody made is a placeholder for the thing they
        # are about to put in it. "It was empty" is not consent.
        (self.proj / "kb").mkdir()
        res = self.kb("add", "note", "--kind", "reference", "--title", "t")
        self.assertEqual(res.returncode, 1)
        self.assertIn("is empty", res.stderr)

    def test_the_human_can_say_it_is_for_the_notes(self):
        (self.proj / "kb").mkdir()
        self.kb("add", "note", "--kind", "reference", "--title", "t",
                env={"KB_ALLOW_EXISTING": "1"}, expect=0)
        self.assertTrue((self.proj / "kb" / "00-overview.md").is_file())

    def test_markdown_inside_names_adopt(self):
        (self.proj / "kb").mkdir()
        (self.proj / "kb" / "notes.md").write_text("# mine\n", encoding="utf-8")
        self.assertIn("kb adopt", self.kb(
            "add", "n", "--kind", "reference", "--title", "t").stderr)

    def test_dir_does_not_bypass_it(self):
        # `--dir src` with a typo is the same situation as somebody else's kb/.
        (self.proj / "src").mkdir()
        (self.proj / "src" / "main.go").write_text("x\n", encoding="utf-8")
        res = self.kb("add", "n", "--kind", "reference", "--title", "t",
                      "--dir", "src")
        self.assertEqual(res.returncode, 1)
        self.assertFalse((self.proj / "src" / "00-overview.md").exists())

    def test_the_second_name_is_found_without_dir(self):
        (self.proj / "kb").mkdir()
        (self.proj / "kb" / "main.go").write_text("x\n", encoding="utf-8")
        self.kb("add", "note", "--kind", "reference", "--title", "t",
                "--dir", ".kb", expect=0)
        # A name nobody searches for is not an alternative: every later command
        # would need --dir, and nothing remembers it between sessions.
        self.assertIn("/.kb", self.kb("status", expect=0).stdout)

    def test_the_entry_point_still_goes_to_the_project_root(self):
        (self.proj / "kb").mkdir()
        self.kb("add", "note", "--kind", "reference", "--title", "t",
                "--dir", ".kb", expect=0)
        self.kb("route", expect=0)
        # The predicate that decides nested-or-flat was written out ten times
        # before the second name existed. One copy left unchanged would compute
        # the project as the notes directory and write the pointer inside it.
        self.assertTrue((self.proj / "AGENTS.md").is_file())
        self.assertFalse((self.proj / ".kb" / "AGENTS.md").exists())

    def test_local_excludes_the_name_actually_used(self):
        subprocess.run(["git", "init", "-q", "."], cwd=str(self.proj),
                       capture_output=True,
                       env={"HOME": str(self.home), "PATH": "/usr/bin:/bin"},
                       timeout=60)
        (self.proj / "kb").mkdir()
        self.kb("add", "note", "--kind", "reference", "--title", "t",
                "--dir", ".kb", expect=0)
        self.kb("local", expect=0)
        exclude = (self.proj / ".git" / "info" / "exclude").read_text(
            encoding="utf-8")
        self.assertIn("/.kb/", exclude)
        self.assertNotIn("/kb/", exclude.replace("/.kb/", ""))


# ── history: a journal that is only appended to ─────────────────────────────

class History(Base):
    """`history` is the seventh kind: dated entries, appended, never rewritten.
    `sync` seals each new entry at the end with a hash of its text; `check`
    reports an entry whose text no longer matches its seal
    (kb/30-import-and-history.md)."""

    SEAL = "<!-- kb:entry sha="

    def journal(self, root, entries, name="01-log.md", head="", newline="\n"):
        """A history note written by hand: `entries` is (date, what, body)."""
        lines = ["---", "title: what happened, in order", "kind: history",
                 f"updated: {date.today().isoformat()}", "---", "",
                 "# what happened, in order", ""]
        if head:
            lines += [head, ""]
        for day, what, body in entries:
            lines += [f"## {day} — {what}", "", body, ""]
        path = root / name
        path.write_bytes(newline.join(lines).encode("utf-8"))
        return path

    def ready(self, entries, **kw):
        root = self.make_kb()
        self.fill_overview(root)
        path = self.journal(root, entries, **kw)
        return root, path

    def seals(self, path):
        return [line for line in path.read_text(encoding="utf-8").splitlines()
                if line.startswith(self.SEAL)]

    def test_add_history_writes_the_entry_shape(self):
        root = self.make_kb()
        self.kb("add", "log", "--kind", "history", "--title",
                "what happened, in order", expect=0)
        text = (root / "01-log.md").read_text(encoding="utf-8")
        self.assertRegex(text, r"(?m)^## \d{4}-\d{2}-\d{2} — ")

    def test_sync_seals_new_entries_at_the_end(self):
        root, path = self.ready([("2026-01-01", "first", "one"),
                                 ("2026-01-02", "second", "two")])
        self.kb("sync", expect=0)
        self.assertEqual(len(self.seals(path)), 2)
        self.kb("check", expect=0)

    def test_an_entry_appended_by_hand_is_a_finding_until_sync(self):
        # Unsealed, a new entry could still be changed without anyone seeing;
        # the same finding as a stale index, with the same answer.
        root, path = self.ready([("2026-01-01", "first", "one")])
        self.kb("sync", expect=0)
        with path.open("a", encoding="utf-8") as f:
            f.write("\n## 2026-01-02 — second\n\ntwo\n")
        res = self.kb("check", expect=3)
        self.assertIn("kb sync", res.stdout)
        self.kb("sync", expect=0)
        self.kb("check", expect=0)

    def test_editing_a_sealed_entry_is_a_finding(self):
        root, path = self.ready([("2026-01-01", "first", "one"),
                                 ("2026-01-02", "second", "two")])
        self.kb("sync", expect=0)
        text = path.read_text(encoding="utf-8")
        path.write_text(text.replace("\none\n", "\none, quietly changed\n"),
                        encoding="utf-8")
        res = self.kb("check", expect=3)
        self.assertIn("2026-01-01", res.stdout)
        self.assertIn("01-log.md", res.stdout)

    def test_unsealed_entry_before_sealed_ones_is_a_finding(self):
        root, path = self.ready([("2026-01-01", "first", "one"),
                                 ("2026-01-02", "second", "two")])
        self.kb("sync", expect=0)
        self.assertEqual(len(self.seals(path)), 2)
        text = path.read_text(encoding="utf-8")
        first_seal = self.seals(path)[0]
        path.write_text(text.replace(first_seal + "\n", "", 1), encoding="utf-8")
        # `sync` seals only at the end: an entry in the middle without a seal
        # was put there by hand, and sealing it would bless the insertion.
        self.kb("sync", expect=0)
        self.assertEqual(len(self.seals(path)), 1)
        res = self.kb("check", expect=3)
        self.assertIn("2026-01-01", res.stdout)

    def test_history_dates_must_not_decrease(self):
        root, path = self.ready([("2026-01-02", "later", "one"),
                                 ("2026-01-01", "earlier", "two")])
        self.kb("sync", expect=0)
        res = self.kb("check", expect=3)
        self.assertIn("2026-01-01", res.stdout)

    def test_history_same_date_twice_is_fine(self):
        # "Do not decrease" is not "increase": two things happen on one day.
        root, path = self.ready([("2026-01-01", "morning", "one"),
                                 ("2026-01-01", "evening", "two")])
        self.kb("sync", expect=0)
        self.assertEqual(len(self.seals(path)), 2)
        self.kb("check", expect=0)

    def test_history_hash_ignores_line_endings(self):
        # A journal sealed on Windows and opened on Linux, or the other way
        # round, is the same journal: a seal that moved with the line endings
        # would report every entry edited.
        root, path = self.ready([("2026-01-01", "first", "one  "),
                                 ("2026-01-02", "second", "two")],
                                newline="\r\n")
        self.kb("sync", expect=0)
        self.assertEqual(len(self.seals(path)), 2)
        lf = path.read_bytes().replace(b"\r\n", b"\n")
        path.write_bytes(lf.replace(b"\n", b"\r\n"))
        self.kb("check", expect=0)
        path.write_bytes(lf)
        self.kb("check", expect=0)

    def test_amend_reseals_one_entry(self):
        root, path = self.ready([("2026-01-01", "first", "one"),
                                 ("2026-01-02", "second", "two")])
        self.kb("sync", expect=0)
        before = self.seals(path)
        text = path.read_text(encoding="utf-8")
        path.write_text(text.replace("\none\n", "\none, typo fixed\n"),
                        encoding="utf-8")
        self.kb("check", expect=3)
        res = self.kb("amend", "01-log.md", "1", expect=0)
        self.assertIn("2026-01-01", res.stdout)
        after = self.seals(path)
        self.assertNotEqual(after[0], before[0])
        # The second entry's own hash stays; only its link to the first moves.
        sha = lambda seal: seal.split("sha=")[1].split()[0]
        self.assertEqual(sha(after[1]), sha(before[1]))
        self.assertIn("prev=" + sha(after[0]), after[1])
        self.kb("check", expect=0)

    def test_deleting_a_sealed_entry_is_a_finding(self):
        # Losing an entry is the loss the journal exists to prevent: each seal
        # names the entry before it, so a gap shows (review of 5.5.0, I3).
        root, path = self.ready([("2026-01-01", "first", "one"),
                                 ("2026-01-02", "second", "two"),
                                 ("2026-01-03", "third", "three")])
        self.kb("sync", expect=0)
        self.assertEqual(len(self.seals(path)), 3)
        text = path.read_text(encoding="utf-8")
        start = text.index("## 2026-01-02")
        end = text.index("## 2026-01-03")
        path.write_text(text[:start] + text[end:], encoding="utf-8")
        res = self.kb("check", expect=3)
        self.assertIn("2026-01-03", res.stdout)

    def test_an_unclosed_code_block_is_a_finding_and_is_never_sealed(self):
        # An open fence hides every heading and seal after it. Sealing then
        # wrote a new seal inside the fence on every run (review of 5.5.0, I1).
        root, path = self.ready([("2026-01-01", "first", "one"),
                                 ("2026-01-02", "second", "two")])
        self.kb("sync", expect=0)
        text = path.read_text(encoding="utf-8")
        path.write_text(text.replace("\none\n", "\none\n```\n", 1),
                        encoding="utf-8")
        res = self.kb("check", expect=3)
        self.assertIn("never closed", res.stdout)
        self.assertNotIn("run `kb sync`", res.stdout)
        once = path.read_text(encoding="utf-8")
        self.kb("sync", expect=0)
        self.assertEqual(path.read_text(encoding="utf-8"), once)

    def test_a_fence_with_an_info_string_does_not_close_a_block(self):
        body = "```\n```python\n## 2025-01-01 — quoted\n```"
        root, path = self.ready([("2026-01-01", "first", "one"),
                                 ("2026-01-03", "second", body)])
        self.kb("sync", expect=0)
        self.assertEqual(len(self.seals(path)), 2)
        self.kb("check", expect=0)

    def test_a_shorter_fence_does_not_close_a_longer_one(self):
        body = "````\n```\n## 2025-01-01 — quoted\n```\n````"
        root, path = self.ready([("2026-01-01", "first", body)])
        self.kb("sync", expect=0)
        self.assertEqual(len(self.seals(path)), 1)
        self.kb("check", expect=0)

    def test_a_heading_with_a_hyphen_is_a_finding_and_blocks_amend(self):
        # The em dash is not on a keyboard. With a hyphen the new entry became
        # the tail of the previous one, and `amend` sealed it there (I2).
        root, path = self.ready([("2026-01-01", "first", "one"),
                                 ("2026-01-02", "second", "two")])
        self.kb("sync", expect=0)
        with path.open("a", encoding="utf-8") as f:
            f.write("\n## 2026-01-03 - third\n\nthree\n")
        res = self.kb("check", expect=3)
        self.assertIn("2026-01-03 - third", res.stdout)
        self.assertIn(" — ", res.stdout)
        self.kb("amend", "01-log.md", "2", expect=1)

    def test_a_template_entry_holds_back_sealing(self):
        # `add` writes an entry with a placeholder. An entry appended after it
        # must not be sealed past it, and the advice must not be `amend` (I4).
        root = self.make_kb()
        self.fill_overview(root)
        self.kb("add", "log", "--kind", "history", "--title",
                "what happened, in order", expect=0)
        path = root / "01-log.md"
        with path.open("a", encoding="utf-8") as f:
            f.write(f"\n## {date.today().isoformat()} — real entry\n\nbody\n")
        self.kb("sync", expect=0)
        self.assertEqual(self.seals(path), [])
        res = self.kb("check", expect=3)
        self.assertIn("template", res.stdout)
        self.assertNotIn("kb amend", res.stdout)

    def test_a_journal_that_is_not_utf8_is_not_rewritten(self):
        # Notes are read with replacement characters; writing that back would
        # destroy the bytes the journal exists to keep (review of 5.5.0).
        root, path = self.ready([("2026-01-01", "first", "one")])
        raw = path.read_bytes().replace(b"one", b"caf\xe9")
        path.write_bytes(raw)
        self.kb("sync", expect=0)
        self.assertEqual(path.read_bytes(), raw)
        self.assertIn("UTF-8", self.kb("check", expect=3).stdout)

    def test_an_impossible_date_is_a_finding(self):
        root, path = self.ready([("2026-13-45", "never", "one")])
        self.kb("sync", expect=0)
        self.assertIn("2026-13-45", self.kb("check", expect=3).stdout)

    def test_amend_on_the_overview_says_it_is_not_a_journal(self):
        self.make_kb()
        res = self.kb("amend", "00-overview.md", "1", expect=1)
        self.assertIn("not a `history` note", res.stderr)

    def test_a_refused_sync_writes_nothing(self):
        # `sync` sealed the journal before it noticed the overview had no
        # managed block, so the command that refused had already written (F802).
        root, path = self.ready([("2026-01-01", "first", "one")])
        ov = root / "00-overview.md"
        text = ov.read_text(encoding="utf-8")
        start = text.index("<!-- kb:begin")
        end = text.index("<!-- kb:end -->") + len("<!-- kb:end -->")
        ov.write_text(text[:start] + text[end:], encoding="utf-8")
        before = path.read_bytes()
        self.kb("sync", expect=1)
        self.assertEqual(path.read_bytes(), before)

    def test_an_entry_quoting_the_placeholder_is_still_sealed(self):
        # A snapshot copied in verbatim may quote the marker; that is not a
        # template entry, and sealing must not stop at it (F801).
        body = "```\n<!-- kb:fill — fill this in or delete the section -->\n```"
        root, path = self.ready([("2026-01-01", "a snapshot, verbatim", body)])
        self.kb("sync", expect=0)
        self.assertEqual(len(self.seals(path)), 1)
        self.kb("check", expect=0)

    def test_a_fence_opened_before_the_first_entry_is_a_finding(self):
        # One stray fence above the entries hid all of them: no entry was
        # left to check, and an edit to any of them came out `clean` (C1).
        root, path = self.ready([("2026-01-01", "first", "one"),
                                 ("2026-01-02", "second", "two")])
        self.kb("sync", expect=0)
        text = path.read_text(encoding="utf-8")
        text = text.replace("# what happened, in order\n",
                            "# what happened, in order\n\n```\n", 1)
        path.write_text(text.replace("\ntwo\n", "\ntwo, edited\n"),
                        encoding="utf-8")
        self.assertIn("never closed", self.kb("check", expect=3).stdout)

    def test_a_trailing_non_breaking_space_keeps_the_seal_readable(self):
        # The seal was written after the space, where it was not found again:
        # every `sync` added one, and `amend` never cleared the finding (I1).
        root, path = self.ready([("2026-01-01", "first", "one"),
                                 ("2026-01-02", "second", "two\u00a0")])
        self.kb("sync", expect=0)
        once = path.read_text(encoding="utf-8")
        self.kb("sync", expect=0)
        self.assertEqual(path.read_text(encoding="utf-8"), once)
        self.assertEqual(len(self.seals(path)), 2)
        self.kb("check", expect=0)

    def test_only_a_newline_ends_a_line(self):
        # A form feed is not a line break in a note, so it cannot start an
        # entry; splitting on it made a freshly synced file fail `check` (I1).
        root, path = self.ready([("2026-01-01", "first",
                                  "one\x0c## 2026-01-02 — ff")])
        self.kb("sync", expect=0)
        self.assertEqual(len(self.seals(path)), 1)
        self.kb("check", expect=0)

    def test_amend_accepts_a_deliberate_removal(self):
        root, path = self.ready([("2026-01-01", "first", "one"),
                                 ("2026-01-02", "second", "two"),
                                 ("2026-01-03", "third", "three")])
        self.kb("sync", expect=0)
        text = path.read_text(encoding="utf-8")
        start = text.index("## 2026-01-02")
        end = text.index("## 2026-01-03")
        path.write_text(text[:start] + text[end:], encoding="utf-8")
        self.assertIn("kb amend 01-log.md 2", self.kb("check", expect=3).stdout)
        self.kb("amend", "01-log.md", "2", expect=0)
        self.kb("check", expect=0)

    def test_a_heading_with_a_colon_is_a_finding_too(self):
        root, path = self.ready([("2026-01-01", "first", "one")])
        self.kb("sync", expect=0)
        with path.open("a", encoding="utf-8") as f:
            f.write("\n## 2026-01-03: third\n\nthree\n")
        self.assertIn("2026-01-03: third", self.kb("check", expect=3).stdout)
        self.kb("amend", "01-log.md", "1", expect=1)

    def test_a_template_left_in_the_middle_is_not_sent_to_amend(self):
        root = self.make_kb()
        self.fill_overview(root)
        self.kb("add", "log", "--kind", "history", "--title",
                "what happened, in order", expect=0)
        path = root / "01-log.md"
        with path.open("a", encoding="utf-8") as f:
            f.write(f"\n## {date.today().isoformat()} — real entry\n\nbody\n")
        self.kb("amend", "01-log.md", "2", expect=0)
        res = self.kb("check", expect=3)
        self.assertIn("template", res.stdout)
        self.assertNotIn("kb amend 01-log.md 1", res.stdout)

    def test_a_lookalike_before_any_entry_is_named_as_such(self):
        root, path = self.ready([], head="## 2026-01-01 - the first one")
        self.kb("sync", expect=0)
        res = self.kb("check", expect=3)
        self.assertIn("2026-01-01 - the first one", res.stdout)
        self.assertNotIn("entry above", res.stdout)

    def test_verify_is_silent_about_history(self):
        # The past does not go stale: neither by age, nor by a source that
        # changed later, nor by a path that has since gone away.
        root = self.make_kb()
        self.fill_overview(root)
        (self.proj / "src.txt").write_text("x\n", encoding="utf-8")
        path = self.journal(root, [("2020-01-01", "moved the logs",
                                    "They lived in `/srv/gone/away.txt`.")])
        text = path.read_text(encoding="utf-8").replace(
            "kind: history",
            "kind: history\nsources: src.txt", 1).replace(
            f"updated: {date.today().isoformat()}", "updated: 2020-01-01", 1)
        path.write_text(text, encoding="utf-8")
        old = time.time() - 400 * 86400
        os.utime(path, (old, old))
        self.kb("sync", expect=0)
        os.utime(path, (old, old))
        res = self.kb("verify", expect=0)
        self.assertNotIn("01-log.md", res.stdout)

    def test_brief_lists_history_with_its_last_entry_date(self):
        root, path = self.ready([("2026-01-01", "first", "one"),
                                 ("2026-01-03", "third", "three")])
        self.kb("sync", expect=0)
        out = self.kb("brief", expect=0).stdout
        line = next(l for l in out.splitlines() if "01-log.md" in l)
        self.assertIn("2026-01-03", line)

    def test_entry_body_may_hold_its_own_level_two_headings(self):
        # A snapshot copied verbatim brings its own `## Open`, and a code block
        # may quote an entry heading; neither starts a new entry.
        body = ("## Open\n\n- one thing\n\n```\n## 2026-01-01 — quoted\n```")
        root, path = self.ready([("2026-02-01", "a snapshot, verbatim", body)])
        self.kb("sync", expect=0)
        self.assertEqual(len(self.seals(path)), 1)
        self.kb("check", expect=0)

    def test_history_is_exempt_from_size_and_link_checks(self):
        # A journal grows by design, and an old entry naming a note that has
        # since been renumbered is history, not a broken link.
        body = "\n".join(f"line {i}" for i in range(1300)) + "\nsee 07-gone.md"
        root, path = self.ready([("2026-01-01", "a long day", body)])
        self.kb("sync", expect=0)
        self.kb("check", expect=0)


# ── import: carry notes from one kb into another ────────────────────────────

class Import(Base):
    """`kb import <source> --plan` writes a plan file and changes nothing;
    `kb import --apply <file>` carries out exactly that plan
    (kb/30-import-and-history.md, kb/31 iterations 2-4)."""

    def setUp(self):
        super().setUp()
        # The plan goes to the temp directory; each test gets its own.
        self.env = {"TMPDIR": str(self.tmp)}
        self.src_proj = self.tmp / "alpha"
        self.src_proj.mkdir()

    def note(self, root, name, kind="reference", title=None, body="text",
             **extra):
        title = title or name.removesuffix(".md")
        fm = ["---", f"title: {title}", f"kind: {kind}",
              f"updated: {extra.pop('updated', '2026-01-05')}"]
        fm += [f"{k}: {v}" for k, v in extra.items()]
        fm += ["---", "", f"# {title}", "", body, ""]
        path = root / name
        path.write_text("\n".join(fm), encoding="utf-8")
        return path

    def source(self):
        root = self.make_kb(cwd=self.src_proj)
        self.fill_overview(root)
        return root

    def target(self):
        root = self.make_kb()
        self.fill_overview(root)
        self.note(root, "01-now-2026-02-01.md", kind="state",
                  title="where the target stands",
                  body="## Done\n\nnothing\n\n## Open\n\nnothing")
        self.kb("sync", expect=0)
        return root

    def imp(self, *argv, expect=None, cwd=None):
        return self.kb("import", *argv, expect=expect, env=self.env, cwd=cwd)

    def plan(self, src_root, expect=0, cwd=None):
        res = self.imp(str(src_root), "--plan", expect=expect, cwd=cwd)
        line = next((l for l in res.stdout.splitlines()
                     if l.startswith("plan: ")), None)
        return res, (Path(line[6:].strip()) if line else None)

    def snapshot(self, *dirs):
        return {p: p.read_bytes() for d in dirs for p in sorted(d.rglob("*"))
                if p.is_file()}

    # iteration 2: --plan ----------------------------------------------------

    def test_plan_writes_a_file_and_a_short_summary(self):
        src = self.source()
        for i in range(1, 301):
            self.note(src, f"{i:03d}-n{i}.md", title=f"note number {i}")
        self.target()
        res, path = self.plan(src)
        self.assertLessEqual(len(res.stdout.splitlines()), 20)
        self.assertIsNotNone(path)
        rows = [l for l in path.read_text(encoding="utf-8").splitlines()
                if l.endswith("  import")]
        self.assertEqual(len(rows), 300)

    def test_plan_changes_nothing(self):
        src = self.source()
        self.note(src, "01-a.md", body="a fact")
        tgt = self.target()
        before = self.snapshot(src, tgt)
        self.plan(src)
        self.assertEqual(self.snapshot(src, tgt), before)

    def test_plan_default_fates(self):
        src = self.source()
        self.note(src, "01-a.md")
        self.note(src, "02-why.md", kind="decision")
        self.note(src, "03-then-2026-01-01.md", kind="state")
        self.note(src, "04-next.md", kind="plan", body="**Done:** all of it")
        self.target()
        text = self.plan(src)[1].read_text(encoding="utf-8")
        for row in ("01-a.md  import", "02-why.md  import",
                    "03-then-2026-01-01.md  history", "04-next.md  history"):
            self.assertIn(row, text)

    def test_plan_conflict_for_a_link_to_a_skipped_note(self):
        find = getattr(kb_cli, "find_conflicts", None)
        self.assertIsNotNone(find, "find_conflicts is missing")
        src = self.source()
        self.note(src, "01-a.md", body="see `02-b.md`")
        self.note(src, "02-b.md")
        notes = kb_cli.load_notes(src)
        items = [kb_cli.ImportItem(src / "01-a.md", "import"),
                 kb_cli.ImportItem(src / "02-b.md", "skip")]
        found = find(notes, items, [], self.src_proj, src)
        self.assertEqual([(c.kind, c.note) for c in found], [("link", "01-a.md")])

    def test_plan_conflict_for_a_path_inside_the_source_project(self):
        src = self.source()
        self.note(src, "01-a.md", body=f"The entry is `{self.src_proj}/app/main.py`.")
        self.target()
        text = self.plan(src)[1].read_text(encoding="utf-8")
        self.assertIn("] path in 01-a.md", text)

    def test_plan_conflict_for_open_work_of_the_current_state(self):
        src = self.source()
        self.note(src, "01-now-2026-01-01.md", kind="state",
                  body="## Done\n\nx\n\n## Open\n\n- switch the gateway off")
        self.target()
        text = self.plan(src)[1].read_text(encoding="utf-8")
        self.assertIn("switch the gateway off", text)
        self.assertIn("] open in 01-now-2026-01-01.md", text)

    def test_plan_finds_open_work_under_a_russian_heading(self):
        # A real snapshot wrote "## Что открыто"; only "## Open" was read.
        src = self.source()
        self.note(src, "01-now-2026-01-01.md", kind="state",
                  body="## Что сделано\n\nx\n\n## Что открыто\n\n- выключить шлюз")
        self.target()
        self.assertIn("выключить шлюз", self.plan(src)[1].read_text(encoding="utf-8"))

    def test_an_open_section_without_bullets_is_one_conflict(self):
        # The same snapshot kept its open work as a numbered list in a code
        # block. Nothing to split into items, and nothing may go unasked.
        src = self.source()
        self.note(src, "01-now-2026-01-01.md", kind="state",
                  body="## Open\n\n```\n1  first thing\n2  second thing\n```")
        self.note(src, "02-later-2026-01-02.md", kind="state",
                  body="## Open\n\n1. numbered one\n2. numbered two")
        self.target()
        text = self.plan(src)[1].read_text(encoding="utf-8")
        self.assertEqual(text.count("] open in 02-later-2026-01-02.md"), 2)
        src2 = self.tmp / "beta"
        src2.mkdir()
        root = self.make_kb(cwd=src2)
        self.fill_overview(root)
        self.note(root, "01-now-2026-01-01.md", kind="state",
                  body="## Open\n\n```\n1  first thing\n2  second thing\n```")
        text = self.plan(root)[1].read_text(encoding="utf-8")
        self.assertEqual(text.count("] open in 01-now-2026-01-01.md"), 1)

    def test_plan_conflict_for_an_unfinished_plan(self):
        src = self.source()
        self.note(src, "01-next.md", kind="plan", body="## Order\n\n1. later")
        self.target()
        self.assertIn("] open in 01-next.md",
                      self.plan(src)[1].read_text(encoding="utf-8"))

    def test_plan_conflict_for_overlap(self):
        src = self.source()
        self.note(src, "01-logs.md", sources="app/log.py")
        tgt = self.target()
        self.note(tgt, "02-logging.md", sources="app/log.py")
        self.kb("sync", expect=0)
        text = self.plan(src)[1].read_text(encoding="utf-8")
        self.assertIn("] overlap in 01-logs.md", text)
        self.assertIn("02-logging.md", text)

    def test_plan_refuses_a_secret(self):
        src = self.source()
        token = "xox" + "b-" + "2" * 12 + "-" + "a" * 10
        self.note(src, "01-a.md", body=f"token {token}")
        self.target()
        res, path = self.plan(src, expect=4)
        self.assertIsNone(path)

    def test_plan_summary_counts_conflicts(self):
        src = self.source()
        self.note(src, "01-a.md", body=f"`{self.src_proj}/x/y.py`")
        self.note(src, "02-next.md", kind="plan", body="1. later")
        self.target()
        self.assertIn("conflicts: 2", self.plan(src)[0].stdout)

    def test_plan_from_a_flat_source(self):
        flat = self.tmp / "flat"
        flat.mkdir()
        self.kb("init", "--dir", ".", cwd=flat,
                env={"KB_ALLOW_EXISTING": "1"}, expect=0)
        self.fill_overview(flat)
        self.note(flat, "01-a.md")
        self.target()
        res, path = self.plan(flat)
        self.assertIn("01-a.md  import", path.read_text(encoding="utf-8"))
        self.assertIn("kb-import-flat-", path.name)

    def test_plan_files_of_two_kb_dirs_do_not_collide(self):
        paths = []
        for name in ("a", "b"):
            proj = self.tmp / "srv" / name
            proj.mkdir(parents=True)
            root = self.make_kb(cwd=proj)
            self.fill_overview(root)
            self.note(root, "01-x.md", title=f"x of {name}")
        self.target()
        for name in ("a", "b"):
            paths.append(self.plan(self.tmp / "srv" / name / "kb")[1])
        self.assertNotEqual(paths[0], paths[1])

    # iteration 3: --apply ---------------------------------------------------

    def answer(self, path, **choices):
        """`choices` maps a conflict number (as `c1`, `c2`) to its answer."""
        out, num = [], None
        for line in path.read_text(encoding="utf-8").splitlines():
            if line.startswith("[conflict "):
                num = int(line.split()[1].rstrip("]"))
            if line.startswith("choice:") and f"c{num}" in choices:
                line = f"choice: {choices[f'c{num}']}"
            out.append(line)
        path.write_text("\n".join(out) + "\n", encoding="utf-8")

    def fate(self, path, name, fate):
        text = path.read_text(encoding="utf-8")
        text = re.sub(rf"(?m)^{re.escape(name)}\s+\S+$", f"{name}  {fate}", text)
        path.write_text(text, encoding="utf-8")

    def apply(self, path, expect=0, cwd=None):
        return self.imp("--apply", str(path), expect=expect, cwd=cwd)

    def tnote(self, tgt, start):
        return next(p for p in sorted(tgt.glob("*.md"))
                    if p.name.startswith(start))

    def test_apply_copies_with_new_numbers_and_origin(self):
        src = self.source()
        self.note(src, "01-a.md", kind="decision", title="why a",
                  updated="2026-01-03")
        tgt = self.target()
        self.apply(self.plan(src)[1])
        text = (tgt / "02-a.md").read_text(encoding="utf-8")
        self.assertIn("kind: decision", text)
        self.assertIn("updated: 2026-01-03", text)
        self.assertIn(f"origin: {self.src_proj}/01-a.md, ", text)

    def test_apply_warns_about_sources_missing_in_target(self):
        src = self.source()
        self.note(src, "01-a.md", sources="app/x.py")
        self.target()
        res = self.apply(self.plan(src)[1])
        self.assertIn("app/x.py", res.stdout)

    def test_apply_leaves_no_path_into_the_source(self):
        src = self.source()
        self.note(src, "01-a.md", body=f"The entry is `{self.src_proj}/app/main.py`.")
        tgt = self.target()
        path = self.plan(src)[1]
        self.answer(path, c1="relocate /srv/new/main.py")
        self.apply(path)
        for p in tgt.glob("*.md"):
            for line in p.read_text(encoding="utf-8").splitlines():
                if str(self.src_proj) in line:
                    self.assertTrue(line.startswith("origin: "), f"{p.name}: {line}")
        self.assertIn("/srv/new/main.py", (tgt / "02-a.md").read_text(encoding="utf-8"))

    def test_handover_and_journal_name_the_source_by_name_only(self):
        # Found on a copy of a real kb: the handover's first line carried the
        # source's absolute path, outside any `origin:`.
        src = self.source()
        self.note(src, "01-now-2026-01-01.md", kind="state",
                  body="## Done\n\nx\n\n## Open\n\n- one thing")
        tgt = self.target()
        path = self.plan(src)[1]
        self.answer(path, c1="carry")
        self.apply(path)
        for p in tgt.glob("*.md"):
            for line in p.read_text(encoding="utf-8").splitlines():
                if str(self.src_proj) in line:
                    self.assertTrue(line.startswith("origin: "), f"{p.name}: {line}")

    def test_apply_rewrites_links_in_code_blocks(self):
        src = self.source()
        self.note(src, "01-a.md")
        self.note(src, "02-b.md", body="see `01-a.md`\n\n```\nopen 01-a.md\n```",
                  supersedes="01-a.md")
        tgt = self.target()
        self.apply(self.plan(src)[1])
        text = (tgt / "03-b.md").read_text(encoding="utf-8")
        self.assertNotIn("01-a.md", text)
        self.assertEqual(text.count("02-a.md"), 3)

    def test_apply_refuses_after_the_source_changed(self):
        src = self.source()
        self.note(src, "01-a.md")
        tgt = self.target()
        path = self.plan(src)[1]
        (src / "01-a.md").write_text((src / "01-a.md").read_text(
            encoding="utf-8") + "\nmore\n", encoding="utf-8")
        before = self.snapshot(tgt)
        self.assertIn("changed since", self.apply(path, expect=1).stderr)
        self.assertEqual(self.snapshot(tgt), before)

    def test_apply_refuses_a_plan_for_another_kb(self):
        src = self.source()
        self.note(src, "01-a.md")
        self.target()
        path = self.plan(src)[1]
        other = self.tmp / "other"
        other.mkdir()
        self.make_kb(cwd=other)
        before = self.snapshot(other)
        self.assertIn("this plan is for", self.apply(path, expect=1, cwd=other).stderr)
        self.assertEqual(self.snapshot(other), before)

    def test_as_history_keeps_each_state_verbatim(self):
        src = self.source()
        body = "## Done\n\n- `02-x.md` moved\n\n## Open\n\nnothing open"
        state = self.note(src, "01-then-2026-01-01.md", kind="state",
                          title="how it stood", body=body)
        tgt = self.target()
        self.apply(self.plan(src)[1])
        journal = next(p for p in tgt.glob("*.md")
                       if "kind: history" in p.read_text(encoding="utf-8"))
        text = journal.read_text(encoding="utf-8")
        self.assertIn("## 2026-01-01 — how it stood", text)
        verbatim = state.read_text(encoding="utf-8").split("---\n", 2)[2].strip()
        self.assertIn(verbatim, text)

    def test_reimport_of_the_same_origin_is_refused(self):
        src = self.source()
        self.note(src, "01-a.md")
        self.target()
        self.apply(self.plan(src)[1])
        # The spec: a refusal for that note, not for the whole plan -- a note
        # added to the source later can still be carried (review M8).
        self.note(src, "02-new.md")
        res, path = self.plan(src)
        text = path.read_text(encoding="utf-8")
        self.assertIn("01-a.md  skip", text)
        self.assertIn("02-new.md  import", text)
        self.assertIn("already in the target: 1", res.stdout)
        self.fate(path, "01-a.md", "import")
        self.assertIn("already imported", self.apply(path, expect=1).stderr)

    def test_after_apply_check_is_clean(self):
        src = self.source()
        self.note(src, "01-a.md", title="how the pipeline works")
        self.note(src, "02-why.md", kind="decision", title="why fluent bit",
                  body="see `01-a.md`")
        self.note(src, "03-then-2026-01-01.md", kind="state", title="then",
                  body="## Done\n\nx\n\n## Open\n\nnothing")
        self.target()
        self.apply(self.plan(src)[1])
        self.kb("check", expect=0)

    def test_apply_refuses_an_unanswered_conflict(self):
        src = self.source()
        self.note(src, "01-a.md", body=f"`{self.src_proj}/app/x.py`")
        tgt = self.target()
        before = self.snapshot(tgt)
        res = self.apply(self.plan(src)[1], expect=1)
        self.assertIn("[1] path", res.stderr)
        self.assertEqual(self.snapshot(tgt), before)

    def test_apply_carry_puts_open_work_into_the_handover(self):
        src = self.source()
        self.note(src, "01-now-2026-01-01.md", kind="state",
                  body="## Done\n\nx\n\n## Open\n\n- switch the gateway off")
        tgt = self.target()
        path = self.plan(src)[1]
        self.answer(path, c1="carry")
        self.apply(path)
        handover = self.tnote(tgt, "03-")
        text = handover.read_text(encoding="utf-8")
        self.assertIn("kind: plan", text)
        self.assertIn("switch the gateway off", text)

    def test_apply_unlink_and_relocate_rewrite_the_text(self):
        src = self.source()
        self.note(src, "01-a.md", body=f"see `02-b.md` and `{self.src_proj}/x.py`")
        self.note(src, "02-b.md", title="the b note")
        tgt = self.target()
        path = self.plan(src)[1]
        self.fate(path, "02-b.md", "skip")
        self.apply(path, expect=1)          # the edit created a link conflict
        text = path.read_text(encoding="utf-8")
        self.assertIn("] link in 01-a.md", text)
        num = int(re.search(r"\[conflict (\d+)\] link", text).group(1))
        self.answer(path, c1="relocate /srv/x.py", **{f"c{num}": "unlink"})
        self.apply(path)
        out = (tgt / "02-a.md").read_text(encoding="utf-8")
        self.assertIn("the b note", out)
        self.assertNotIn("02-b.md", out)
        self.assertIn("/srv/x.py", out)

    def test_apply_accepts_a_choice_by_number_or_name(self):
        src = self.source()
        self.note(src, "01-a.md", body=f"`{self.src_proj}/x.py`")
        self.note(src, "02-next.md", kind="plan", body="1. later")
        self.target()
        path = self.plan(src)[1]
        self.answer(path, c1="2", c2="drop")
        self.apply(path)

    def test_apply_refuses_a_conflict_the_edited_plan_creates(self):
        src = self.source()
        self.note(src, "01-a.md", body="see `02-b.md`")
        self.note(src, "02-b.md")
        tgt = self.target()
        path = self.plan(src)[1]
        self.fate(path, "02-b.md", "skip")
        before = self.snapshot(tgt)
        res = self.apply(path, expect=1)
        self.assertIn("link", res.stderr)
        self.assertEqual(self.snapshot(tgt), before)

    def test_history_entries_are_not_rewritten(self):
        src = self.source()
        self.note(src, "01-a.md")
        self.note(src, "02-then-2026-01-01.md", kind="state", title="then",
                  body=f"see `01-a.md` and `{self.src_proj}/app/x.py`")
        tgt = self.target()
        self.apply(self.plan(src)[1])
        journal = self.tnote(tgt, "03-")
        text = journal.read_text(encoding="utf-8")
        self.assertIn("see `01-a.md`", text)
        self.assertIn(f"{self.src_proj}/app/x.py", text)

    def test_carry_writes_a_plan_and_the_current_state_stays(self):
        src = self.source()
        self.note(src, "01-now-2026-03-01.md", kind="state",
                  body="## Done\n\nx\n\n## Open\n\n- one thing")
        self.target()
        path = self.plan(src)[1]
        self.answer(path, c1="carry")
        self.apply(path)
        self.assertIn("current snapshot: 01-now-2026-02-01.md",
                      self.kb("brief", expect=0).stdout)

    def test_overlap_source_choice_keeps_the_displaced_text_in_history(self):
        src = self.source()
        self.note(src, "01-logs.md", sources="app/log.py", body="the new fact")
        tgt = self.target()
        self.note(tgt, "02-logging.md", sources="app/log.py", body="the old fact")
        self.kb("sync", expect=0)
        path = self.plan(src)[1]
        self.answer(path, c1="source")
        self.apply(path)
        imported = (tgt / "03-logs.md").read_text(encoding="utf-8")
        self.assertIn("supersedes: 02-logging.md", imported)
        journals = [p.read_text(encoding="utf-8") for p in tgt.glob("*.md")
                    if "kind: history" in p.read_text(encoding="utf-8")]
        self.assertTrue(any("the old fact" in t for t in journals))

    def test_imported_note_mtime_is_its_updated(self):
        src = self.source()
        self.note(src, "01-a.md", updated="2026-01-05")
        tgt = self.target()
        self.apply(self.plan(src)[1])
        mtime = (tgt / "02-a.md").stat().st_mtime
        self.assertEqual(date.fromtimestamp(mtime).isoformat(), "2026-01-05")

    # final review of iterations 2-4 -----------------------------------------

    def test_a_choice_that_imports_a_note_brings_its_conflicts(self):
        # C1: `import` on a link conflict brings a note whose own path was
        # never asked about, and the path went into the target.
        src = self.source()
        self.note(src, "01-a.md", body="see `02-b.md`")
        self.note(src, "02-b.md", body=f"runs `{self.src_proj}/x.py`")
        self.target()
        path = self.plan(src)[1]
        self.fate(path, "02-b.md", "skip")
        self.apply(path, expect=1)
        text = path.read_text(encoding="utf-8")
        num = int(re.search(r"\[conflict (\d+)\] link", text).group(1))
        self.answer(path, **{f"c{num}": "import"})
        res = self.apply(path, expect=1)
        self.assertIn("path in 02-b.md", res.stderr)

    def test_a_choice_that_skips_a_note_brings_its_conflicts(self):
        # C1: `skip` on the linking note left a third note linking to it.
        src = self.source()
        self.note(src, "01-a.md", body="see `02-b.md`")
        self.note(src, "02-b.md")
        self.note(src, "03-c.md", body="see `01-a.md`")
        self.target()
        path = self.plan(src)[1]
        self.fate(path, "02-b.md", "skip")
        self.apply(path, expect=1)
        self.answer(path, c1="skip")
        res = self.apply(path, expect=1)
        self.assertIn("link in 03-c.md", res.stderr)

    def test_note_names_inside_paths_and_longer_names_are_left_alone(self):
        # I2: `keep` promised "as text", and the rewrite made up a path.
        src = self.source()
        self.note(src, "01-a.md")
        self.note(src, "02-b.md", body="`/srv/other/kb/01-a.md`, `01-a.md.bak`, `01-a.md`")
        tgt = self.target()
        self.apply(self.plan(src)[1])
        text = (tgt / "03-b.md").read_text(encoding="utf-8")
        self.assertIn("/srv/other/kb/01-a.md", text)
        self.assertIn("01-a.md.bak", text)
        self.assertIn("`02-a.md`", text)

    def test_an_imported_history_note_keeps_its_seals(self):
        # I3: a journal went through the link rewrite and broke its seals.
        src = self.source()
        self.note(src, "01-b.md")
        self.note(src, "02-log.md", kind="history", title="what happened",
                  body="## 2026-01-01 — first\n\nsee `01-b.md`")
        self.kb("sync", cwd=self.src_proj, expect=0)
        tgt = self.target()
        self.apply(self.plan(src)[1])
        self.assertIn("see `01-b.md`", (tgt / "03-log.md").read_text(encoding="utf-8"))
        self.kb("check", expect=0)

    def test_a_note_missing_from_the_plan_is_refused(self):
        # I4: a deleted line meant a note silently not imported.
        src = self.source()
        self.note(src, "01-a.md")
        self.note(src, "02-b.md")
        self.target()
        path = self.plan(src)[1]
        text = path.read_text(encoding="utf-8").replace("02-b.md  import\n", "")
        path.write_text(text, encoding="utf-8")
        self.assertIn("02-b.md", self.apply(path, expect=1).stderr)

    def test_a_fate_line_may_carry_a_comment(self):
        src = self.source()
        self.note(src, "01-a.md")
        tgt = self.target()
        path = self.plan(src)[1]
        text = path.read_text(encoding="utf-8").replace(
            "01-a.md  import", "01-a.md  import  # the pipeline")
        path.write_text(text, encoding="utf-8")
        self.apply(path)
        self.assertTrue((tgt / "02-a.md").is_file())

    def test_apply_with_into_is_refused(self):
        src = self.source()
        self.note(src, "01-a.md")
        self.target()
        path = self.plan(src)[1]
        self.imp("--apply", str(path), "--into", str(self.tmp), expect=1)

    def test_apply_refuses_a_target_without_an_index_block(self):
        # M6: the notes were written, then `sync` died on the missing block.
        src = self.source()
        self.note(src, "01-a.md")
        tgt = self.target()
        ov = tgt / "00-overview.md"
        text = ov.read_text(encoding="utf-8")
        start, end = text.index("<!-- kb:begin"), text.index("<!-- kb:end -->") + 15
        ov.write_text(text[:start] + text[end:], encoding="utf-8")
        path = self.plan(src)[1]
        before = self.snapshot(tgt)
        self.apply(path, expect=1)
        self.assertEqual(self.snapshot(tgt), before)

    def test_an_answered_plan_is_not_overwritten(self):
        src = self.source()
        self.note(src, "01-a.md", body=f"`{self.src_proj}/x.py`")
        self.target()
        path = self.plan(src)[1]
        self.answer(path, c1="keep")
        self.plan(src, expect=1)
        self.assertIn("choice: keep", path.read_text(encoding="utf-8"))

    def test_links_to_a_displaced_note_follow_it(self):
        # M9: the replaced target note was deleted and links to it dangled.
        src = self.source()
        self.note(src, "01-logs.md", sources="app/log.py")
        tgt = self.target()
        self.note(tgt, "02-logging.md", sources="app/log.py", body="old")
        self.note(tgt, "03-d.md", body="see `02-logging.md`")
        self.kb("sync", expect=0)
        path = self.plan(src)[1]
        self.answer(path, c1="source")
        self.apply(path)
        self.assertIn("`04-logs.md`", (tgt / "03-d.md").read_text(encoding="utf-8"))
        journal = next(p for p in tgt.glob("*.md")
                       if "kind: history" in p.read_text(encoding="utf-8"))
        self.assertIn(f"origin: {self.proj}/02-logging.md, ",
                      journal.read_text(encoding="utf-8"))

    def test_unlink_replaces_a_markdown_link_with_its_text(self):
        src = self.source()
        self.note(src, "01-a.md", body="see [the b note](02-b.md) and `02-b.md`")
        self.note(src, "02-b.md", title="the b note")
        tgt = self.target()
        path = self.plan(src)[1]
        self.fate(path, "02-b.md", "skip")
        self.apply(path, expect=1)
        self.answer(path, c1="unlink")
        self.apply(path)
        text = (tgt / "02-a.md").read_text(encoding="utf-8")
        self.assertNotIn("](", text)
        self.assertNotIn("02-b.md", text)

    def test_the_handover_names_target_files_only(self):
        # M11: "(from 01-gw-plan.md)" named a file that is not in the target.
        src = self.source()
        self.note(src, "01-gw-plan.md", kind="plan", body="1. switch it off")
        tgt = self.target()
        path = self.plan(src)[1]
        self.answer(path, c1="carry")
        self.apply(path)
        handover = next(p for p in tgt.glob("*handover*"))
        self.assertNotIn("01-gw-plan.md", handover.read_text(encoding="utf-8"))

    def test_relocate_leaves_a_longer_path_alone(self):
        # M14: relocating /p/a also rewrote /p/a/b, which had its own conflict.
        src = self.source()
        self.note(src, "01-a.md",
                  body=f"one `{self.src_proj}/web`\n\ntwo `{self.src_proj}/web/app`")
        tgt = self.target()
        path = self.plan(src)[1]
        self.answer(path, c1="relocate /srv/new/web", c2="cut")
        self.apply(path)
        text = (tgt / "02-a.md").read_text(encoding="utf-8")
        self.assertIn("one `/srv/new/web`", text)
        self.assertNotIn("two", text)

    # review of the fixes (5.6.2): what the target holds, not only refusals ---

    def text(self, path):
        return path.read_text(encoding="utf-8")

    def skipped_link(self, body="see `02-b.md`", **b):
        """01-a links 02-b, 02-b set to skip, and the link conflict asked."""
        src = self.source()
        self.note(src, "01-a.md", body=body)
        self.note(src, "02-b.md", **b)
        tgt = self.target()
        path = self.plan(src)[1]
        self.fate(path, "02-b.md", "skip")
        self.apply(path, expect=1)
        return tgt, path

    def test_link_answered_import_brings_the_note(self):
        tgt, path = self.skipped_link()
        self.answer(path, c1="import")
        self.apply(path)
        self.assertTrue((tgt / "03-b.md").is_file())
        self.assertIn("see `03-b.md`", self.text(tgt / "02-a.md"))
        self.kb("check", expect=0)

    def test_link_answered_skip_leaves_the_linking_note_behind(self):
        tgt, path = self.skipped_link()
        self.answer(path, c1="skip")
        self.apply(path)
        self.assertEqual([p.name for p in sorted(tgt.glob("*.md"))],
                         ["00-overview.md", "01-now-2026-02-01.md"])

    def test_overlap_answered_target_goes_to_the_journal_only(self):
        src = self.source()
        self.note(src, "01-logs.md", sources="app/log.py", body="the new fact")
        tgt = self.target()
        self.note(tgt, "02-logging.md", sources="app/log.py", body="the old fact")
        self.kb("sync", expect=0)
        path = self.plan(src)[1]
        self.answer(path, c1="target")
        self.apply(path)
        self.assertEqual(list(tgt.glob("*-logs.md")), [])
        journal = self.text(tgt / "03-history-from-alpha.md")
        self.assertIn("the new fact", journal)
        self.assertIn("the old fact", self.text(tgt / "02-logging.md"))
        self.kb("check", expect=0)

    def test_answers_that_contradict_each_other_are_refused(self):
        # 01-a was dropped for its link to 02-b, then asked back by 03-c.
        src = self.source()
        self.note(src, "01-a.md", body="see `02-b.md`")
        self.note(src, "02-b.md")
        self.note(src, "03-c.md", body="see `01-a.md`")
        tgt = self.target()
        path = self.plan(src)[1]
        self.fate(path, "02-b.md", "skip")
        self.apply(path, expect=1)
        self.answer(path, c1="skip")
        self.apply(path, expect=1)
        self.answer(path, c2="import")
        before = self.snapshot(tgt)
        self.assertIn("contradict", self.apply(path, expect=1).stderr)
        self.assertEqual(self.snapshot(tgt), before)
        self.answer(path, c1="unlink")
        self.apply(path)
        self.assertNotIn("02-b.md", self.text(tgt / "02-a.md"))

    def test_relocate_and_cut_work_next_to_punctuation(self):
        p = self.src_proj
        src = self.source()
        self.note(src, "01-a.md", body="\n".join([
            f"Entry is {p}/web.", f"{p}/web: main", f"--config={p}/web",
            f"|{p}/web|x|", f"**{p}/web**", f"«{p}/web»", f"why {p}/web?",
            f"longer {p}/web/app", f"drop {p}/old.", "keep this line"]))
        tgt = self.target()
        path = self.plan(src)[1]
        self.assertEqual(self.text(path).count("[conflict "), 3)
        self.answer(path, c1="relocate /srv/new", c2="keep", c3="cut")
        self.apply(path)
        got = self.text(tgt / "02-a.md").split("# 01-a\n\n")[1].strip()
        self.assertEqual(got.split("\n"), [
            "Entry is /srv/new.", "/srv/new: main", "--config=/srv/new",
            "|/srv/new|x|", "**/srv/new**", "«/srv/new»", "why /srv/new?",
            f"longer {p}/web/app", "keep this line"])

    def test_two_notes_may_replace_one_target_note(self):
        src = self.source()
        self.note(src, "01-x.md", sources="app/log.py", body="x fact")
        self.note(src, "02-y.md", sources="app/log.py", body="y fact")
        tgt = self.target()
        self.note(tgt, "02-logging.md", sources="app/log.py", body="the old fact")
        self.kb("sync", expect=0)
        path = self.plan(src)[1]
        self.answer(path, c1="source", c2="source")
        self.apply(path)
        self.assertFalse((tgt / "02-logging.md").exists())
        journal = self.text(next(tgt.glob("*-history-from-*.md")))
        self.assertEqual(journal.count("the old fact"), 1)
        self.kb("check", expect=0)

    def test_backslashes_are_text_not_a_pattern(self):
        tgt, path = self.skipped_link(
            body=f"see `02-b.md` at `{self.src_proj}/web`", title=r"regex \d+")
        num = {k: int(re.search(rf"\[conflict (\d+)\] {k}", self.text(path))
                      .group(1)) for k in ("link", "path")}
        self.answer(path, **{f"c{num['link']}": "unlink",
                             f"c{num['path']}": r"relocate D:\new\table"})
        self.apply(path)
        self.assertIn("see `regex \\d+` at `D:\\new\\table`",
                      self.text(tgt / "02-a.md"))

    def test_links_through_the_notes_directory_are_links(self):
        src = self.source()
        self.note(src, "01-a.md")
        self.note(src, "02-b.md", body="`kb/01-a.md` [a](./01-a.md#part) "
                  "`other/kb/01-a.md` `/srv/x/kb/01-a.md`")
        tgt = self.target()
        self.apply(self.plan(src)[1])
        self.assertIn("`kb/02-a.md` [a](./02-a.md#part) `other/kb/01-a.md` "
                      "`/srv/x/kb/01-a.md`", self.text(tgt / "03-b.md"))

    def test_unlink_takes_the_directory_and_the_anchor_along(self):
        tgt, path = self.skipped_link(
            body="[the b](kb/02-b.md#part), `./02-b.md`", title="bee")
        self.answer(path, c1="unlink")
        self.apply(path)
        self.assertIn("the b, `bee`", self.text(tgt / "02-a.md"))

    def displace(self, **kw):
        """An imported note replaces 02-logging; 03-d links the old one."""
        src = self.source()
        self.note(src, "01-logs.md", sources="app/log.py")
        tgt = self.target()
        self.note(tgt, "02-logging.md", sources="app/log.py", body="old")
        d = self.note(tgt, "03-d.md", body="see `02-logging.md`")
        d.write_bytes(kw.get("raw", lambda b: b)(d.read_bytes()))
        ov = tgt / "00-overview.md"
        ov.write_text(self.text(ov) + "\nStart with `02-logging.md`.\n",
                      encoding="utf-8")
        self.kb("sync", expect=0)
        old = time.time() - 40 * 86400
        os.utime(d, (old, old))
        path = self.plan(src)[1]
        self.answer(path, c1="source")
        return tgt, d, old, self.apply(path)

    def test_an_edited_target_note_keeps_its_line_endings_and_time(self):
        tgt, d, old, res = self.displace(raw=lambda b: b.replace(b"\n", b"\r\n"))
        self.assertIn(b"see `04-logs.md`\r\n", d.read_bytes())
        self.assertNotIn(b"\n", d.read_bytes().replace(b"\r\n", b""))
        self.assertAlmostEqual(d.stat().st_mtime, old, delta=2)
        self.assertIn("03-d.md", res.stdout)
        self.assertIn("Start with `04-logs.md`", self.text(tgt / "00-overview.md"))

    def test_a_target_note_that_is_not_utf8_is_named_not_rewritten(self):
        word = "заметка".encode("cp1251")
        tgt, d, _, res = self.displace(raw=lambda b: b + word + b"\n")
        self.assertIn(word, d.read_bytes())
        self.assertIn(b"02-logging.md", d.read_bytes())
        self.assertRegex(res.stdout, r"warning: 03-d\.md.*UTF-8")

    def test_a_source_note_that_is_not_utf8_is_refused(self):
        src = self.source()
        p = self.note(src, "01-a.md")
        p.write_bytes(p.read_bytes() + "заметка".encode("cp1251"))
        tgt = self.target()
        path = self.plan(src)[1]
        before = self.snapshot(tgt)
        self.assertIn("UTF-8", self.apply(path, expect=1).stderr)
        self.assertEqual(self.snapshot(tgt), before)

    def test_an_applied_plan_does_not_block_the_next_one(self):
        src = self.source()
        self.note(src, "01-a.md", body=f"`{self.src_proj}/x.py`")
        self.target()
        path = self.plan(src)[1]
        self.answer(path, c1="keep")
        self.apply(path)
        self.assertFalse(path.exists())
        kept = list(path.parent.glob(path.stem + "-*.applied"))
        self.assertEqual(len(kept), 1)
        self.assertIn("choice: keep", self.text(kept[0]))
        self.note(src, "02-new.md")
        self.assertIn("02-new.md  import", self.text(self.plan(src)[1]))

    def test_an_edited_fate_is_not_overwritten(self):
        src = self.source()
        self.note(src, "01-a.md")
        self.target()
        path = self.plan(src)[1]
        self.fate(path, "01-a.md", "skip")
        self.plan(src, expect=1)
        self.assertIn("01-a.md  skip", self.text(path))

    def test_an_edited_plan_gone_stale_is_set_aside(self):
        # `--apply` said "plan again" and `--plan` said "apply it".
        src = self.source()
        self.note(src, "01-a.md")
        self.target()
        path = self.plan(src)[1]
        self.fate(path, "01-a.md", "skip")
        self.note(src, "02-new.md")
        self.apply(path, expect=1)
        res, path = self.plan(src)
        self.assertIn("02-new.md  import", self.text(path))
        kept = list(path.parent.glob(path.stem + "*.old"))
        self.assertEqual(len(kept), 1)
        self.assertIn("01-a.md  skip", self.text(kept[0]))
        self.assertIn(str(kept[0]), res.stdout)

    def test_a_new_note_links_what_an_earlier_import_brought(self):
        src = self.source()
        self.note(src, "01-a.md")
        self.note(src, "02-then-2026-01-01.md", kind="state", title="then")
        tgt = self.target()
        self.apply(self.plan(src)[1])
        self.note(src, "03-c.md", body="see `01-a.md`, `02-then-2026-01-01.md`")
        res, path = self.plan(src)
        self.assertIn("conflicts: 0", res.stdout)
        self.apply(path)
        self.assertIn("see `02-a.md`, `03-history-from-alpha.md`",
                      self.text(tgt / "04-c.md"))
        self.kb("check", expect=0)

    def chain(self, answers):
        """01-x links 02-r, 03-y links both, 02-r is skipped. `answers` maps
        (linking, linked) to a choice; conflicts are answered as they appear."""
        src = self.source()
        self.note(src, "01-x.md", body="see `02-r.md`")
        self.note(src, "02-r.md")
        self.note(src, "03-y.md", body="see `02-r.md` and `01-x.md`")
        tgt = self.target()
        path = self.plan(src)[1]
        self.fate(path, "02-r.md", "skip")
        for _ in range(4):
            res = self.apply(path, expect=None)
            if "new conflict" not in res.stderr:
                break
            for num, note, ref in re.findall(
                    r"\[conflict (\d+)\] link in (\S+): «links (\S+),",
                    self.text(path)):
                self.answer(path, **{f"c{num}": answers[note[3], ref[3]]})
        return res, tgt

    def test_a_note_left_out_and_asked_back_is_refused(self):
        # x is left out for its link to r; y asks for both r and x.
        res, tgt = self.chain({("x", "r"): "skip", ("y", "r"): "import",
                               ("y", "x"): "import"})
        self.assertEqual(res.returncode, 1)
        self.assertIn("contradict", res.stderr)
        self.assertEqual(len(list(tgt.glob("*.md"))), 2)

    def test_opposite_answers_about_one_note_are_refused_in_any_order(self):
        src = self.source()
        self.note(src, "01-x.md", body="see `02-p.md`, `03-q.md`")
        self.note(src, "02-p.md")
        self.note(src, "03-q.md")
        tgt = self.target()
        path = self.plan(src)[1]
        self.fate(path, "02-p.md", "skip")
        self.fate(path, "03-q.md", "skip")
        self.apply(path, expect=1)
        before = self.snapshot(tgt)
        for first, second in (("import", "skip"), ("skip", "import")):
            self.answer(path, c1=first, c2=second)
            self.assertIn("contradict", self.apply(path, expect=1).stderr)
            self.assertEqual(self.snapshot(tgt), before)

    def test_target_and_source_about_one_note_are_refused(self):
        src = self.source()
        self.note(src, "01-x.md", sources="app/log.py")
        tgt = self.target()
        self.note(tgt, "02-l.md", sources="app/log.py")
        self.note(tgt, "03-m.md", sources="app/log.py")
        self.kb("sync", expect=0)
        path = self.plan(src)[1]
        self.answer(path, c1="target", c2="source")
        self.assertIn("contradict", self.apply(path, expect=1).stderr)
        self.assertTrue((tgt / "03-m.md").is_file())

    def test_a_snapshot_asked_back_by_a_link_goes_to_the_journal(self):
        # Imported as a `state` it became the target's current snapshot.
        src = self.source()
        self.note(src, "01-x.md", body="see `02-now-2026-08-01.md`")
        self.note(src, "02-now-2026-08-01.md", kind="state", title="then")
        tgt = self.target()
        path = self.plan(src)[1]
        self.fate(path, "02-now-2026-08-01.md", "skip")
        self.apply(path, expect=1)
        self.answer(path, c1="import")
        self.apply(path)
        self.assertIn("current snapshot: 01-now-2026-02-01.md",
                      self.kb("brief", expect=0).stdout)
        self.assertIn("see `03-history-from-alpha.md`", self.text(tgt / "02-x.md"))
        self.assertIn("## 2026-08-01 — then",
                      self.text(tgt / "03-history-from-alpha.md"))

    def test_the_overview_is_named_only_when_its_text_changed(self):
        src = self.source()
        self.note(src, "01-logs.md", sources="app/log.py")
        tgt = self.target()
        self.note(tgt, "02-logging.md", sources="app/log.py")
        self.kb("sync", expect=0)
        path = self.plan(src)[1]
        self.answer(path, c1="source")
        self.assertNotIn("links updated", self.apply(path).stdout)

    # iteration 4: an overlap stays a finding until it is resolved ----------

    def overlapping(self, choice):
        src = self.source()
        self.note(src, "01-logs.md", sources="app/log.py", body="the new fact")
        tgt = self.target()
        self.note(tgt, "02-logging.md", sources="app/log.py", body="the old fact")
        self.kb("sync", expect=0)
        path = self.plan(src)[1]
        self.answer(path, c1=choice)
        self.apply(path)
        return tgt

    def test_overlap_after_import_is_a_finding(self):
        self.overlapping("manual")
        res = self.kb("check", expect=3)
        self.assertIn("03-logs.md", res.stdout)
        self.assertIn("02-logging.md", res.stdout)

    def test_supersedes_resolves_an_overlap(self):
        tgt = self.overlapping("manual")
        p = tgt / "03-logs.md"
        p.write_text(p.read_text(encoding="utf-8").replace(
            "kind: reference", "kind: reference\nsupersedes: 02-logging.md", 1),
            encoding="utf-8")
        self.kb("sync", expect=0)
        self.kb("check", expect=0)

    def test_distinct_resolves_an_overlap(self):
        self.overlapping("distinct")
        self.kb("check", expect=0)

    def test_overlap_without_origin_is_not_checked(self):
        # Kbs that never imported anything are not touched by this check.
        tgt = self.target()
        self.note(tgt, "02-a.md", sources="app/log.py")
        self.note(tgt, "03-b.md", sources="app/log.py")
        self.kb("sync", expect=0)
        self.kb("check", expect=0)

    def test_two_notes_of_one_source_sharing_sources_are_clean(self):
        src = self.source()
        self.note(src, "01-a.md", sources="app/log.py", title="parsing")
        self.note(src, "02-b.md", sources="app/log.py", title="shipping")
        self.target()
        self.apply(self.plan(src)[1])
        self.kb("check", expect=0)


if __name__ == "__main__":
    unittest.main(verbosity=2 if "-v" in sys.argv else 1)
