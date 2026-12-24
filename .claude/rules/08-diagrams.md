---
paths:
  - "docs/**/*.md"
  - "projects/**/*.md"
---

# Diagrams

- Draw diagrams as Mermaid in a fenced `mermaid` block next to the text they explain, so changes can be reviewed.
- Use an image in `docs/images/` only when Mermaid cannot express it. Give it alt text and a kebab-case name.
- One question per diagram. Say which level it shows: context, container, component or code.
- Label every arrow with what flows and, where it matters, whether the call is synchronous or asynchronous.
- Use the same names in the diagram, the text and the code.
