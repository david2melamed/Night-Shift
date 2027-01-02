# Night Shift

An end-of-cycle backlog autopilot for Grok Bot and Claude Code.

Most people who pay for an AI subscription finish the week with included usage they never touched. Night Shift puts that remainder to work on things you actually meant to do. You keep a prioritized `BACKLOG.md` of research memos, prototypes, audits, and engineering experiments you never quite get to. Once per cycle, three hours before your weekly usage resets, a single scheduled run checks how much included usage is left, picks the highest-priority item that fits, finishes it, and leaves the result in a folder for you to read in the morning.

It is deliberately small. One run per cycle. No polling. No spending beyond what you already pay for.

## How it works

```
                 weekly usage cycle
   |--------------------------------------------------|
   start                                          reset
                                                    ^
                                          T-3h      |
                                            |       |
                                            v       |
   BACKLOG.md ---->  [ 1. Read remaining included usage ]
                            |
                            v
                     [ 2. Safety gate ]
                       usage >= 85% of included?  --> stop, do nothing
                       on-demand billing needed?  --> stop, do nothing
                            |
                            v
                     [ 3. Select task ]
                       highest priority open item whose
                       effort (small/medium/large) fits
                       the remaining budget
                            |
                            v
                     [ 4. Execute end to end ]
                       write only inside
                       outputs/YYYY-MM-DD-<slug>/
                            |
                            v
                     [ 5. Close the loop ]
                       mark item done in BACKLOG.md
                       append to outputs/history.log
                       leave a short morning summary
```

## Safety guardrails

| Guardrail | What it means |
| --- | --- |
| Single pre-reset run | One scheduled run, three hours before the weekly reset. Nothing runs in between, so the autopilot itself costs almost nothing. |
| No polling | Usage is read once, at the start of that run. |
| 85% included-usage cap | If included usage is already at or above 85%, the run stops. The task it picks must also be sized to finish below that ceiling. |
| Overlapping runs | On systems with `flock` (util-linux), a second actual run from the same Night Shift directory exits without starting a task. Dry runs are still allowed. The lock is released automatically when the run ends. |
| Included usage only | Never enables, buys, or draws on on-demand or extra usage. If a step would require it, the run stops. |
| Local and reversible | Every deliverable is written to a new dated folder under `outputs/`. Nothing outside that folder or `BACKLOG.md` is modified. Delete the folder to undo a run. |
| No external actions | Never sends email or messages, never posts, never pushes to a remote, never opens pull requests, never makes purchases. |
| Your review | Items are marked done only when the acceptance criteria are met; otherwise they stay open with a note explaining why. |

## The backlog

`BACKLOG.md` is a plain checklist. Each open item is one line:

```
- [ ] [P1] [medium] Short, concrete title of the task
  - Goal: one or two sentences on what "done" looks like.
  - Deliverable: the files the run should produce.
  - Acceptance: checkable criteria.
```

| Field | Values | Meaning |
| --- | --- | --- |
| Checkbox | `[ ]` open, `[x]` done | Only open items are considered. |
| Priority | `[P1]`, `[P2]`, `[P3]` | `P1` is picked first. Ties go to the item listed first. |
| Effort | `[small]`, `[medium]`, `[large]` | Rough size, used to decide whether the item fits the remaining budget. |
| Notes | indented `-` lines | Goal, deliverable, and acceptance criteria. |

Start from [`BACKLOG.example.md`](BACKLOG.example.md). `BACKLOG.md` itself is gitignored, so your own list stays private if you publish the repository.

## Setup: Grok Bot

1. Copy `SKILL.md` into your skills folder as `night-shift/SKILL.md` (for example `~/.grok/skills/night-shift/SKILL.md`, or wherever your Grok Bot install keeps skills).
2. Create `BACKLOG.md` in your Night Shift working folder from `BACKLOG.example.md` and add your own items.
3. Find your weekly reset time in your usage settings.
4. Create **one** scheduled routine that runs three hours before that reset, weekly, with an instruction such as:
   > Run the night-shift skill on my BACKLOG.md. Stay below 85% of included weekly usage and never use on-demand usage.
5. In the morning, open the newest folder in `outputs/` and read `SUMMARY.md`.

## Setup: Claude Code

Requirements: `bash`, `claude` (Claude Code CLI, signed in), and `timeout` (GNU coreutils; on macOS, `brew install coreutils` and use `gtimeout`).

```bash
git clone https://github.com/david2melamed/Night-Shift night-shift
cd night-shift
cp BACKLOG.example.md BACKLOG.md
./night-shift.sh --dry-run     # shows the selected task and the exact command; runs nothing
```

Schedule it with cron, three hours before your weekly reset. For a reset on Monday at 09:00, that is Monday at 06:00:

```cron
0 6 * * 1 cd /path/to/night-shift && ./night-shift.sh >> outputs/cron.log 2>&1
```

Options and environment variables:

| Flag / variable | Default | Purpose |
| --- | --- | --- |
| `--dry-run` | off | Print the selected task, output folder, and command without running anything or writing files. |
| `--backlog FILE` | `BACKLOG.md` | Use a different backlog file. |
| `--timeout DURATION` | `45m` | Wall-clock limit for the run (`timeout` syntax). Must be a finite positive duration; zero is rejected because it disables the limit. |
| `--max-turns N` | `40` | Positive whole-number turn budget. Passed to `claude --max-turns` when your CLI supports it; always stated in the prompt. |
| `--model NAME` | CLI default | Model passed to `claude --model`. |
| `--usage-pct N` | unset | Current included weekly usage, in percent. At or above the cap, the run is skipped. |
| `NIGHT_SHIFT_USAGE_CMD` | unset | Command that prints only the current included usage as a percentage, such as `42`, `42.5`, or `42%`; used when `--usage-pct` is not given. If the command fails or prints anything else, Night Shift stops without running a task. |
| `NIGHT_SHIFT_CAP` | `85` | Safety ceiling, in percent of included usage. |

Claude Code does not expose subscription usage to scripts, so the usage check runs only when you supply `--usage-pct` or `NIGHT_SHIFT_USAGE_CMD`. Without either, the script says so and relies on the time and turn budgets. Either way, the run uses only your existing login and never enables extra usage.

If the run exits cleanly and writes `SUMMARY.md`, the item is marked `[x]` in `BACKLOG.md`. A timeout or error leaves the item open and records the outcome in `outputs/history.log`.

## Outputs

```
outputs/
  history.log                      one line per run: time, status, task, folder
  2026-12-28-map-open-dod-sbir/
    SUMMARY.md                     what was done, what to review, what is left
    ...                            the deliverable itself
```

## License

MIT. See [LICENSE](LICENSE).
