#!/usr/bin/env bash
# Night Shift: run one bounded task from BACKLOG.md with Claude Code.
# Local only. Never pushes, posts, or sends messages.
set -euo pipefail

ROOT="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
BACKLOG="$ROOT/BACKLOG.md"
DRY_RUN=0
TIMEOUT="${NIGHT_SHIFT_TIMEOUT:-45m}"
MAX_TURNS="${NIGHT_SHIFT_MAX_TURNS:-40}"
MODEL="${NIGHT_SHIFT_MODEL:-}"
USAGE_PCT="${NIGHT_SHIFT_USAGE_PCT:-}"
CAP="${NIGHT_SHIFT_CAP:-85}"

usage() {
  cat <<'EOF'
Usage: night-shift.sh [options]

  --dry-run            Show the selected task and command; run and write nothing
  --backlog FILE       Backlog file (default: BACKLOG.md next to this script)
  --timeout DURATION   Wall-clock limit, timeout(1) syntax (default: 45m)
  --max-turns N        Turn budget (default: 40)
  --model NAME         Model passed to claude --model
  --usage-pct N        Current included weekly usage, in percent
  -h, --help           Show this help

Environment: NIGHT_SHIFT_USAGE_CMD (prints included usage %), NIGHT_SHIFT_CAP (default 85)
EOF
}

die() { echo "night-shift: $*" >&2; exit 1; }

while [ $# -gt 0 ]; do
  case "$1" in
    --dry-run) DRY_RUN=1 ;;
    --backlog) [ $# -ge 2 ] || die "--backlog needs a file"; BACKLOG="$2"; shift ;;
    --timeout) [ $# -ge 2 ] || die "--timeout needs a value"; TIMEOUT="$2"; shift ;;
    --max-turns) [ $# -ge 2 ] || die "--max-turns needs a value"; MAX_TURNS="$2"; shift ;;
    --model) [ $# -ge 2 ] || die "--model needs a value"; MODEL="$2"; shift ;;
    --usage-pct) [ $# -ge 2 ] || die "--usage-pct needs a value"; USAGE_PCT="$2"; shift ;;
    -h|--help) usage; exit 0 ;;
    *) usage >&2; die "unknown option: $1" ;;
  esac
  shift
done

[ -f "$BACKLOG" ] || die "backlog not found: $BACKLOG (copy BACKLOG.example.md to BACKLOG.md)"
# Claude runs from the output folder, so a relative path in its prompt would not
# resolve there. Anchor it to the directory the user started from.
case "$BACKLOG" in
  /*) ;;
  *) BACKLOG="$PWD/$BACKLOG" ;;
esac
[[ "$MAX_TURNS" =~ ^[0-9]+$ ]] || die "--max-turns must be a whole number"
# This is a bounded runner: GNU timeout treats zero as unlimited.
[[ "$MAX_TURNS" =~ [1-9] ]] || die "--max-turns must be greater than zero"

# Validate finite, positive durations, including GNU timeout's scientific and
# hexadecimal notation. Call with the numeric part, without a time unit.
check_timeout_number() {
  local number="$1" mantissa
  local decimal='([0-9]+([.][0-9]*)?|[.][0-9]+)'
  local hex='0[xX]([0-9a-fA-F]+([.][0-9a-fA-F]*)?|[.][0-9a-fA-F]+)([pP][+-]?[0-9]+)?'
  if [[ "$number" =~ ^[[:space:]]*\+?${hex}$ ]]; then
    mantissa="${number%%[pP]*}"
    mantissa="${mantissa#*[xX]}"
    if [[ "$mantissa" =~ [1-9a-fA-F] ]]; then TIMEOUT_VALID=positive; return 0; fi
  elif [[ "$number" =~ ^[[:space:]]*\+?${decimal}([eE][+-]?[0-9]+)?$ ]]; then
    mantissa="${number%%[eE]*}"
    if [[ "$mantissa" =~ [1-9] ]]; then TIMEOUT_VALID=positive; return 0; fi
  else
    return 0
  fi
  TIMEOUT_VALID=zero
}
TIMEOUT_VALID=invalid
check_timeout_number "$TIMEOUT"
# A final 'd' may be either a hexadecimal digit or the unit for days.
if [ "$TIMEOUT_VALID" = invalid ]; then
  case "$TIMEOUT" in
    *[smhd]) check_timeout_number "${TIMEOUT%?}" ;;
  esac
fi
case "$TIMEOUT_VALID" in
  positive) ;;
  zero) die "timeout must be greater than zero; zero disables the time limit" ;;
  *) die "invalid timeout: $TIMEOUT (use a positive duration such as 90s, 45m, or 1.5h)" ;;
esac
[[ "$CAP" =~ ^[0-9]+$ ]] || die "NIGHT_SHIFT_CAP must be a whole number"

# --- Prevent overlapping runs ---------------------------------------------------
# Two simultaneous runs would otherwise select and execute the same backlog item.
# Lock the script's directory itself so no additional lock file is needed.
# The operating system releases this lock even if the process is killed.
if [ "$DRY_RUN" -eq 0 ] && command -v flock >/dev/null 2>&1; then
  exec 9< "$ROOT"
  lock_status=0
  flock -n -E 75 9 || lock_status=$?
  case "$lock_status" in
    0) ;;
    75) die "another Night Shift run is already active; not running" ;;
    *) die "could not acquire the run lock (exit $lock_status); not running" ;;
  esac
fi

# --- Safety gate: included usage ------------------------------------------------
USAGE_NOTE=""
if [ -z "$USAGE_PCT" ] && [ -n "${NIGHT_SHIFT_USAGE_CMD:-}" ]; then
  # A configured usage check must never be skipped silently: if it fails or
  # returns something other than a percentage, stop before running any task.
  usage_raw=""
  usage_status=0
  usage_raw="$(bash -c "$NIGHT_SHIFT_USAGE_CMD")" || usage_status=$?
  [ "$usage_status" -eq 0 ] || die "NIGHT_SHIFT_USAGE_CMD failed (exit $usage_status); not running"
  # Trim surrounding whitespace and accept an optional trailing percent sign.
  usage_raw="${usage_raw#"${usage_raw%%[![:space:]]*}"}"
  usage_raw="${usage_raw%"${usage_raw##*[![:space:]]}"}"
  usage_raw="${usage_raw%%%}"
  usage_raw="${usage_raw%"${usage_raw##*[![:space:]]}"}"
  [[ "$usage_raw" =~ ^[0-9]+(\.[0-9]+)?$ ]] || die "NIGHT_SHIFT_USAGE_CMD did not print a usage percentage; not running"
  USAGE_PCT="$usage_raw"
fi
if [ -n "$USAGE_PCT" ]; then
  [[ "$USAGE_PCT" =~ ^[0-9]+(\.[0-9]+)?$ ]] || die "usage percentage is not a number: $USAGE_PCT"
  if awk -v u="$USAGE_PCT" -v c="$CAP" 'BEGIN { exit !(u >= c) }'; then
    echo "Included usage is ${USAGE_PCT}% (cap ${CAP}%). Skipping this cycle."
    exit 0
  fi
  USAGE_NOTE="Included usage at start: ${USAGE_PCT}% (cap ${CAP}%)."
else
  USAGE_NOTE="Included usage was not checked (no --usage-pct or NIGHT_SHIFT_USAGE_CMD). The run is bounded by the time and turn budgets only."
fi

# --- Select the highest-priority open item --------------------------------------
# Line format: - [ ] [P1] [medium] Title
BEST_LINE=""
BEST_PRIO=99
while IFS= read -r line || [ -n "$line" ]; do
  if [[ "$line" =~ ^[[:space:]]*-[[:space:]]\[[[:space:]]\][[:space:]]\[P([0-9]+)\] ]]; then
    prio="${BASH_REMATCH[1]}"
    if [ "$prio" -lt "$BEST_PRIO" ]; then
      BEST_PRIO="$prio"
      BEST_LINE="$line"
    fi
  fi
done < "$BACKLOG"

if [ -z "$BEST_LINE" ]; then
  echo "No open items in $BACKLOG. Nothing to do."
  exit 0
fi

EFFORT="unspecified"
if [[ "$BEST_LINE" =~ \][[:space:]]\[(small|medium|large)\] ]]; then
  EFFORT="${BASH_REMATCH[1]}"
fi
TITLE="$(printf '%s' "$BEST_LINE" | sed -E 's/^[[:space:]]*-[[:space:]]\[[[:space:]]\][[:space:]]*//; s/^\[P[0-9]+\][[:space:]]*//; s/^\[(small|medium|large)\][[:space:]]*//')"

SLUG="$(printf '%s' "$TITLE" | tr '[:upper:]' '[:lower:]' | sed -E 's/[^a-z0-9]+/-/g; s/^-+//; s/-+$//' | cut -c1-48 | sed -E 's/-+$//')"
[ -n "$SLUG" ] || SLUG="task"
DATE="$(date +%Y-%m-%d)"
OUT_REL="outputs/${DATE}-${SLUG}"
OUT="$ROOT/$OUT_REL"
n=2
while [ -e "$OUT" ]; do OUT_REL="outputs/${DATE}-${SLUG}-${n}"; OUT="$ROOT/$OUT_REL"; n=$((n+1)); done

PROMPT="You are Night Shift, an end-of-cycle backlog autopilot. Complete exactly one backlog item.

Item: ${TITLE}
Priority: P${BEST_PRIO}
Effort: ${EFFORT}

Read the item's notes (goal, deliverable, acceptance criteria) in ${BACKLOG}.

Rules:
- Write every deliverable inside ${OUT}/ and nowhere else. Do not modify any other file or repository, including the backlog.
- Write ${OUT}/SUMMARY.md: what you did, the files produced, how each acceptance criterion was met, anything uncertain, and next steps.
- Budget: at most ${MAX_TURNS} turns and ${TIMEOUT} of wall-clock time. Finish within it; if you cannot, write what you have plus what remains to SUMMARY.md.
- Work only within the user's existing included usage. Never enable or purchase extra or on-demand usage.
- Do not send email or messages, post, push to remotes, open pull requests, submit forms, or make purchases.
- Do not invent facts, sources, or numbers. Mark uncertain claims as uncertain."

CMD=(claude -p "$PROMPT" --permission-mode acceptEdits
     --allowedTools "Read" "Write" "Edit" "Glob" "Grep" "WebSearch" "WebFetch" "Bash(ls:*)" "Bash(mkdir:*)" "Bash(cat:*)"
     --disallowedTools "Bash(git push:*)" "Bash(git remote:*)" "Bash(gh:*)" "Bash(curl:*)" "Bash(wget:*)" "Bash(ssh:*)")
[ -n "$MODEL" ] && CMD+=(--model "$MODEL")
TURNS_FLAG="no"
if claude --help 2>/dev/null | grep -q -- '--max-turns'; then
  CMD+=(--max-turns "$MAX_TURNS"); TURNS_FLAG="yes"
fi

TIMEOUT_BIN="timeout"
command -v timeout >/dev/null 2>&1 || TIMEOUT_BIN="gtimeout"

echo "Night Shift"
echo "  Backlog:   $BACKLOG"
echo "  Selected:  [P${BEST_PRIO}] [${EFFORT}] ${TITLE}"
echo "  Output:    $OUT_REL/"
echo "  Budget:    timeout ${TIMEOUT}, max turns ${MAX_TURNS}$([ "$TURNS_FLAG" = no ] && echo ' (enforced in prompt; this claude CLI has no --max-turns)')"
echo "  Usage:     $USAGE_NOTE"

if [ "$DRY_RUN" -eq 1 ]; then
  echo
  echo "Dry run. Command that would run:"
  printf '  %q ' "$TIMEOUT_BIN" --kill-after=60s "$TIMEOUT"; printf '%q ' "${CMD[@]}"; echo
  echo "Nothing was run and no files were written."
  exit 0
fi

command -v claude >/dev/null 2>&1 || die "claude CLI not found"
command -v "$TIMEOUT_BIN" >/dev/null 2>&1 || die "timeout command not found (install GNU coreutils)"

mkdir -p "$OUT"
HISTORY="$ROOT/outputs/history.log"
log() { printf '%s\t%s\t%s\t%s\n' "$(date '+%Y-%m-%d %H:%M:%S %Z')" "$1" "$TITLE" "$OUT_REL/" >> "$HISTORY"; }

set +e
( cd "$OUT" && "$TIMEOUT_BIN" --kill-after=60s "$TIMEOUT" "${CMD[@]}" ) > "$OUT/run.log" 2>&1
STATUS=$?
set -e

if [ "$STATUS" -eq 0 ] && [ -s "$OUT/SUMMARY.md" ]; then
  # Mark the first matching open line done, and note the output folder.
  # Update the target of a symlinked backlog rather than replacing the link.
  BACKLOG_DEST="$BACKLOG"
  while [ -L "$BACKLOG_DEST" ]; do
    link="$(readlink "$BACKLOG_DEST")"
    case "$link" in
      /*) BACKLOG_DEST="$link" ;;
      *) BACKLOG_DEST="$(dirname "$BACKLOG_DEST")/$link" ;;
    esac
  done
  tmp="$(mktemp "$(dirname "$BACKLOG_DEST")/.night-shift.XXXXXX")"
  trap 'rm -f "$tmp"' EXIT
  # Copying first preserves the original permissions (the backlog may be private).
  cp -p "$BACKLOG_DEST" "$tmp"
  update_status=0
  # ENVIRON, unlike awk -v, passes backslashes through without interpreting them.
  NIGHT_SHIFT_TARGET="$BEST_LINE" awk -v out="$OUT_REL/" '
    BEGIN { target = ENVIRON["NIGHT_SHIFT_TARGET"] }
    !done && $0 == target {
      ending = ($0 ~ /\r$/) ? "\r" : ""
      sub(/-[[:space:]]\[[[:space:]]\]/, "- [x]")
      print
      print "  - Completed by Night Shift: " out ending
      done = 1
      next
    }
    { print }
    END { if (!done) exit 3 }
  ' "$BACKLOG_DEST" > "$tmp" || update_status=$?
  if [ "$update_status" -eq 0 ]; then
    mv "$tmp" "$BACKLOG_DEST"
    trap - EXIT
    log "done"
    echo "Done. Marked complete in $(basename "$BACKLOG"). See $OUT_REL/SUMMARY.md"
  else
    rm -f "$tmp"
    trap - EXIT
    log "done-unmarked"
    echo "The deliverable was written to $OUT_REL/SUMMARY.md, but the backlog was not updated. If the item changed during the run, mark it done manually." >&2
    exit 1
  fi
elif [ "$STATUS" -eq 124 ] || [ "$STATUS" -eq 137 ]; then
  log "timeout"
  echo "Run hit the ${TIMEOUT} time limit. Item left open. See $OUT_REL/run.log" >&2
  exit 124
else
  log "incomplete(exit=$STATUS)"
  echo "Run did not finish cleanly (exit $STATUS, or no SUMMARY.md). Item left open. See $OUT_REL/run.log" >&2
  exit 1
fi
