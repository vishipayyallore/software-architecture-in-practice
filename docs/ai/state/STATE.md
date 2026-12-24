# State

## Focus

Governance now matches the README layout: sessions, topics, decision records and proofs of concept.

## Last completed

- Moved `AGENTS.md`, rules and skills from the old folders to the README layout.
- Added rules for source material, learning content and agent safety, the `source-material` skill and the
  `security-review` agent.
- The guard now blocks changes to private sources, for Claude and Copilot.
- Added the PDF converter `tools/py/transcript_to_md.py`, and removed `projects/.gitkeep` with Swamy's approval.
- Added CI badges and pinned the workflow actions to exact commits.

## Next step

Swamy reviews and commits, runs `git config core.hooksPath .githooks`, then records the first session and topic.

## Open questions

- Live hook enforcement in each client is unverified.
