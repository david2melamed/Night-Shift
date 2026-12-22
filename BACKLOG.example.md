# Backlog

Prioritized list of work for Night Shift. One open item per line:
`- [ ] [priority] [effort] Title`, with indented notes for goal, deliverable, and acceptance.

- [ ] [P1] [medium] Benchmark three open-source vector databases on a 100k-document corpus
  - Goal: A fair, reproducible comparison of indexing time, query latency, and recall.
  - Deliverable: `benchmark.md` with a results table, the scripts used, and notes on setup.
  - Acceptance: Each database is run with the same dataset and queries; every number is traceable to a script output; limitations are stated.

- [ ] [P2] [medium] Write a design memo on rate limiting for a public read-only API
  - Goal: Compare fixed window, sliding window, and token bucket approaches for a small public API.
  - Deliverable: `design-memo.md` with trade-offs, a recommended approach, and a short reference implementation.
  - Acceptance: Each approach lists pros, cons, and failure modes; the recommendation is justified; the reference code runs.

- [ ] [P3] [small] Audit the README files of my public repositories for clarity
  - Goal: Make each README explain what the project is, why it matters, and how to run it within the first screen.
  - Deliverable: `readme-audit.md` with per-repository findings and suggested rewritten openings.
  - Acceptance: Every public repository is covered; suggestions are concrete and do not invent features.
