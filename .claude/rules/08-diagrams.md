---
paths:
  - "docs/**/*.md"
  - "topics/**/*.md"
  - "sessions/**/*.md"
  - "case-studies/**/*.md"
  - "architecture-decision-records/**/*.md"
  - "poc/**/*.md"
---

# Diagrams

- Draw diagrams as Mermaid in a fenced `mermaid` block next to the text they explain, so changes can be reviewed.
- Use an image in `docs/images/` only when Mermaid cannot express it. Give it alt text, a kebab-case name and
  a text version beneath it.
- One question per diagram. Say which level it shows: context, container, component or code.
- Label every arrow with what flows and, where it matters, whether the call is synchronous or asynchronous.
- Use soft to medium colours that read in light and dark themes, and the ELK layout where the renderer supports it.
- Explain each diagram in a sentence or two of plain language.
- Use the same names in the diagram, the text and the code.
