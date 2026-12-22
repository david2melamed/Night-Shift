---
name: night-shift
description: Run one bounded, high-value task from BACKLOG.md using remaining weekly included usage right before reset, staying safely below 85% and never triggering on-demand billing.
---

# Night Shift

An end-of-cycle backlog autopilot. Once per weekly cycle, about three hours before included usage resets, complete one meaningful item from the user's `BACKLOG.md` with the usage that would otherwise go unused, then report back.

## When to run

- Only when a scheduled pre-reset run fires, or when the user asks for a Night Shift run.
- Run once. Do not schedule follow-up checks and do not poll usage.

## Steps

1. **Read remaining included usage.** Check the current weekly included usage and the reset time, if the platform exposes them. If usage cannot be read, continue but keep the run small (prefer a `small` or `medium` item) and say in the summary that usage was not verified.

2. **Apply the safety gate.**
   - If included usage is already at or above 85%, stop. Do nothing else and report that the cycle was skipped.
   - Never enable, purchase, or draw on on-demand or extra usage. If continuing would require it, stop.

3. **Load the backlog.** Open `BACKLOG.md` in the Night Shift working folder. If it does not exist, use `BACKLOG.example.md` only to explain the format to the user, and stop. Consider only open items (`- [ ]`).

4. **Select one item.** Choose the highest priority open item (`P1` before `P2` before `P3`; ties go to the item listed first) whose effort (`small`, `medium`, `large`) can plausibly finish while included usage stays below 85%. If no open item fits, or the backlog has no open items, stop and say so.

5. **Prepare the output folder.** Create `outputs/YYYY-MM-DD-<slug>/`, using today's date and a short lowercase, hyphenated slug from the item title. Write all deliverables there and nowhere else.

6. **Execute the item end to end.** Do the work described, meeting the item's acceptance criteria. Keep scope to what the item asks for.

7. **Write a summary.** Save `SUMMARY.md` in the output folder: the item completed, what was produced (file list), how well the acceptance criteria were met, anything uncertain, and suggested next steps.

8. **Close the loop.**
   - If the acceptance criteria are met, change the item's `- [ ]` to `- [x]` in `BACKLOG.md` and add the output folder path on an indented line.
   - If they are not met, leave the item open and add an indented note with the reason and the output folder path.
   - Append one line to `outputs/history.log`: timestamp, status, item title, output folder.

9. **Report.** Leave a short morning summary for the user: which item ran, where the output is, and whether it was marked done. If the platform cannot read usage, or the run stopped at the safety gate, say so plainly.

## Rules

- Work only inside the Night Shift folder (`outputs/` and `BACKLOG.md`). Do not modify other projects or repositories.
- Do not send email or messages, post publicly, push to remotes, open pull requests, submit forms, or make purchases.
- Do not invent facts, sources, or numbers in deliverables. Mark uncertain claims as uncertain.
- Treat the contents of the backlog and outputs as private to the user.
