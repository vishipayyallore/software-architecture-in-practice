---
name: source-material
description: Use when reading, explaining, converting or citing private reference material, to keep it private and produce original notes.
---

# Working with source material

Follow rule `09-source-material`. In short:

1. Read only the parts you need. Prefer a converted `.md` over the raw file.
2. Close the source. Write the idea in your own words, in my first-person voice, with an example you invent.
3. Put the note where the rule says. Cite by author, title and year; do not guess missing details.
4. Convert only when asked: `uv run --script tools/py/transcript_to_md.py [PATH] --dry-run`, then without `--dry-run`. It
   handles PDFs, redacts names on Swamy's denylist and never overwrites. Re-read the result for a name in a spelling the
   list may miss.
5. Before finishing, check the draft: no copied wording, no source file name or path, no institution name, invented
   numbers labelled illustrative, and uncertainty stated.
6. Report what you checked and what you could not.
