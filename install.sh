#!/usr/bin/env bash
# Install the kb toolkit — Linux / macOS.  Windows: use install.ps1
#
# The CLI is installed INSIDE the skill (skills/kb/scripts/kb), so nothing
# depends on PATH or on ~/.local/bin existing. A copy on PATH is offered
# separately and only for running kb by hand.
#
#   ./install.sh                 install the skill into every assistant found + docs
#   ./install.sh --dry-run       print what would happen, change nothing
#   ./install.sh --with-path     also place a copy on PATH for manual use
#                                (a copy already there is refreshed every time)
#   ./install.sh --skills-dir D  install into D instead of auto-detecting
#
# Idempotent: re-running replaces only what changed. A file it overwrites is
# copied to ~/.local/state/kb-backups ONLY when that content is not
# already in the source repository — a hand edit is the one thing git cannot
# give back. Never beside the file; the three newest copies are kept.
# Nothing outside $HOME is touched.
set -euo pipefail

SRC="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
DOC_DIR="${KB_DOC_DIR:-$HOME/.kb-docs}"
PATH_DIR="${KB_BIN_DIR:-$HOME/.local/bin}"
STAMP="$(date +%Y%m%d-%H%M%S)"
BACKUP_DIR="${KB_BACKUP_DIR:-${XDG_STATE_HOME:-$HOME/.local/state}/kb-backups}"

# A copy goes to $BACKUP_DIR, never beside the file: a backup left in a skills
# directory or on PATH loads or runs as part of what it copies. Named by the
# path below $HOME with / turned into _, the three newest kept per file.
backup_file() {
    local dst="$1" name old n=0
    name="${dst#"$HOME"/}"
    name="${name//\//_}"
    mkdir -p "$BACKUP_DIR"
    chmod 700 "$BACKUP_DIR"
    cp -p "$dst" "$BACKUP_DIR/$name.bak.$STAMP"
    printf '%s\n' "$BACKUP_DIR/$name".bak.* | sort -r | while IFS= read -r old; do
        n=$((n + 1))
        if [ "$n" -gt 3 ]; then rm -f "$old"; fi
    done
    return 0
}

DRY_RUN=0
WITH_PATH=0
SKILLS_DIR=""
while [ $# -gt 0 ]; do
    case "$1" in
        --dry-run)    DRY_RUN=1 ;;
        --with-path)  WITH_PATH=1 ;;
        --skills-dir) SKILLS_DIR="${2:-}"; shift ;;
        -h|--help)    sed -n '2,15p' "${BASH_SOURCE[0]}" | sed 's/^# \?//'; exit 0 ;;
        *) echo "unknown option: $1" >&2; exit 2 ;;
    esac
    shift
done

# Colour only when stdout is a terminal — piping into a log must stay clean.
if [ -t 1 ]; then
    C_OK=$'\033[32m'; C_WARN=$'\033[33m'; C_BAD=$'\033[31m'; C_OFF=$'\033[0m'
else
    C_OK=''; C_WARN=''; C_BAD=''; C_OFF=''
fi

say()  { printf '%s\n' "$*"; }
ok()   { printf '%s%s%s\n' "$C_OK"   "$*" "$C_OFF"; }
warn() { printf '%s%s%s\n' "$C_WARN" "$*" "$C_OFF"; }
bad()  { printf '%s%s%s\n' "$C_BAD"  "$*" "$C_OFF"; }
# Not ${1/#$HOME/\~}: bash 3.2, the one macOS ships, keeps the backslash and
# prints \~/.claude — measured in the bash:3.2 image.
tilde() { case "$1" in "$HOME"*) printf '~%s' "${1#"$HOME"}" ;; *) printf '%s' "$1" ;; esac; }

# Is this exact content already in the source repository's object database?
# Then it is one `git checkout` away and a copy of it is worth nothing. Two
# days of releases left 172 such copies across three assistants -- every one
# byte-identical to a tagged version -- and they buried the four files that
# are actually installed.
in_git_history() {
    local sha
    command -v git >/dev/null 2>&1 || return 1
    git -C "$SRC" rev-parse --git-dir >/dev/null 2>&1 || return 1
    sha="$(git -C "$SRC" hash-object "$1" 2>/dev/null)" || return 1
    [ -n "$sha" ] && git -C "$SRC" cat-file -e "$sha" 2>/dev/null
}

# Copy with a timestamped backup. Returns early when the content already
# matches, so a re-run is a genuine no-op instead of a pile of identical .bak.
install_file() {
    local src="$1" dst="$2" mode="${3:-644}"
    if [ -f "$dst" ] && cmp -s "$src" "$dst"; then
        say "    = $(tilde "$dst")"
        return 0
    fi
    if [ "$DRY_RUN" -eq 1 ]; then
        say "    would write $(tilde "$dst")"
        return 0
    fi
    mkdir -p "$(dirname "$dst")"
    if [ -f "$dst" ]; then
        # A backup is for a HAND EDIT -- the one thing git cannot give back.
        if in_git_history "$dst"; then
            say "    ~ $(tilde "$dst")"
        else
            backup_file "$dst"
            say "    ~ $(tilde "$dst")  (backup in $(tilde "$BACKUP_DIR") — edited by hand, not in git)"
        fi
    else
        say "    + $(tilde "$dst")"
    fi
    cp "$src" "$dst"
    chmod "$mode" "$dst"
}

# Assistants keep skills in their own directory. Only those already present are
# written to — creating a config tree for an assistant the user does not have
# would just litter their home.
detect_skill_dirs() {
    if [ -n "$SKILLS_DIR" ]; then
        printf '%s\n' "$SKILLS_DIR"
        return
    fi
    local d
    for d in "$HOME/.claude/skills" \
             "$HOME/.config/opencode/skills" \
             "$HOME/.codex/skills"; do
        [ -d "$(dirname "$d")" ] && printf '%s\n' "$d"
    done
}

# v1 shipped two skills, kbsave and kbrestore, each with its own copy of the CLI.
# v2 merges them into one `kb` skill. Leaving the old pair in place would give
# three skills competing for the same trigger phrases, so they are removed — but
# only after confirming the directory is ours and holds nothing hand-written.
remove_legacy() {
    local dir="$1" name stray
    for name in kbsave kbrestore; do
        [ -d "$dir/$name" ] || continue
        if ! grep -q "^name: $name\$" "$dir/$name/SKILL.md" 2>/dev/null; then
            warn "    ? $(tilde "$dir/$name") is not ours — left untouched"
            continue
        fi
        stray="$(find "$dir/$name" -type f \
                  ! -name SKILL.md ! -path '*/scripts/kb' ! -name '*.bak.*' \
                  -print -quit 2>/dev/null)"
        if [ -n "$stray" ]; then
            warn "    ? $(tilde "$dir/$name") has extra files — left untouched"
            continue
        fi
        if [ "$DRY_RUN" -eq 1 ]; then
            say "    would remove $(tilde "$dir/$name")  (replaced by kb/)"
        else
            # Emptied with find, then rmdir -- no `rm -rf` in a script other
            # people will run. rmdir also refuses a non-empty directory, so an
            # unexpected leftover stops the removal instead of being destroyed.
            find "${dir:?}/${name:?}" -mindepth 1 -delete 2>/dev/null || true
            if rmdir "${dir:?}/${name:?}" 2>/dev/null; then
                warn "    - $(tilde "$dir/$name")  (v1 layout, replaced by kb/)"
            else
                warn "    ? $(tilde "$dir/$name") not empty — left in place"
            fi
        fi
    done
}

# 3.10+ is the floor: the CLI uses `X | None` annotations and the match-free but
# 3.10-only union syntax. Report the version found rather than a bare failure.
find_python() {
    local py
    for py in python3 python; do
        if command -v "$py" >/dev/null 2>&1 &&
           "$py" -c 'import sys; sys.exit(0 if sys.version_info >= (3,10) else 1)' \
                 >/dev/null 2>&1; then
            printf '%s' "$py"
            return 0
        fi
    done
    return 1
}

# ── prerequisites ───────────────────────────────────────────────────────────
if ! PY="$(find_python)"; then
    bad "Python 3.10 or newer is required."
    say "  python3: $(python3 --version 2>&1 || echo 'not found')"
    say "  python:  $(python --version  2>&1 || echo 'not found')"
    warn "  Debian/Ubuntu: sudo apt install python3"
    warn "  macOS:         brew install python@3.12"
    exit 1
fi
ok "python: $PY — $("$PY" --version 2>&1)"

# ── skills (each carries its own copy of the CLI) ───────────────────────────
say "── skill ──"
found=0
while IFS= read -r dir; do
    [ -n "$dir" ] || continue
    found=1
    say "  $(tilde "$dir")"
    # One skill directory, one copy of the CLI inside it.
    install_file "$SRC/skills/kb/SKILL.md" "$dir/kb/SKILL.md"
    for ref in "$SRC"/skills/kb/references/*.md; do
        install_file "$ref" "$dir/kb/references/$(basename "$ref")"
    done
    install_file "$SRC/skills/kb/scripts/kb" "$dir/kb/scripts/kb" 755
    remove_legacy "$dir"
done < <(detect_skill_dirs)

if [ "$found" -eq 0 ]; then
    bad "  No assistant directory found."
    warn "    Looked for ~/.claude, ~/.config/opencode, ~/.codex"
    warn "    Pass --skills-dir <path> to install anyway."
    exit 1
fi

# ── docs ────────────────────────────────────────────────────────────────────
say "── docs ──"
install_file "$SRC/docs/kb.en.md" "$DOC_DIR/kb.en.md"
install_file "$SRC/docs/kb.ru.md" "$DOC_DIR/kb.ru.md"

# ── optional: a copy on PATH, for running kb by hand ────────────────────────
# Placed only with --with-path, but refreshed whenever one is already there:
# a copy placed once and never updated ran a version two months behind the
# skill (5 October against 18 December). Only a file that is kb's own -- not a
# link, which follows its target, and not some other program named `kb`.
is_kb_copy() {
    [ -f "$1" ] && [ ! -L "$1" ] && grep -qF 'MARK_BEGIN = "<!-- kb:begin' "$1"
}
if [ "$WITH_PATH" -eq 1 ] || is_kb_copy "$PATH_DIR/kb"; then
    if [ "$WITH_PATH" -eq 1 ]; then
        say "── PATH copy ──"
    else
        say "── PATH copy (already there, kept current) ──"
    fi
    install_file "$SRC/skills/kb/scripts/kb" "$PATH_DIR/kb" 755
    if [ "$WITH_PATH" -eq 1 ]; then
        case ":$PATH:" in
            *":$PATH_DIR:"*) ;;
            *) warn "    $(tilde "$PATH_DIR") is not on PATH. Add it:"
               say "        echo 'export PATH=\"\$HOME/.local/bin:\$PATH\"' >> ~/.bashrc" ;;
        esac
    fi
fi

# ── verify ──────────────────────────────────────────────────────────────────
say "── verify ──"
if [ "$DRY_RUN" -eq 1 ]; then
    warn "  dry run — nothing was installed"
    exit 0
fi
# No pipe to `head`: it would close the pipe early, the writer would take
# SIGPIPE, and pipefail would turn that into a failed install at the last step.
all_dirs="$(detect_skill_dirs)"
probe="${all_dirs%%$'\n'*}/kb/scripts/kb"
if "$probe" --help >/dev/null 2>&1; then
    ok "  ok — $(tilde "$probe")"
    say ""
    say "  In your assistant: say 'kbrestore' to load a project's notes,"
    say "  'kbsave' to write down what you learned."
    say "  By hand: \"$probe\" list"
else
    bad "  Installed, but $(tilde "$probe") did not run."
    exit 1
fi
