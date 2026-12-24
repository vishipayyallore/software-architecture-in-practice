---
name: architecture-decision
description: Use when choosing between architectural options or recording a design decision as an ADR under architecture-decision-records/.
---

# Architecture decision

1. State the problem, constraints and decision drivers. Ask once if a driver that changes the outcome is missing.
2. List at least two real options, including doing nothing when that is viable.
3. Compare every option against the same drivers. Cite facts and label estimates, following rule
   `04-technical-accuracy`.
4. Recommend one option, and say what evidence would change the recommendation.
5. Write `architecture-decision-records/NNNN-kebab-case-title.md` using rule `05-architecture-decisions`, with status
   `Proposed`.
6. Update the current tree in `docs/01-folder-structure.md` when this is the first record.
