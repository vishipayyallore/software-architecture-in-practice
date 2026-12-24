---
paths:
  - "topics/**"
  - "sessions/**"
  - "case-studies/**"
---

# Architecture notes

- Reusable notes live in `topics/NN-topic/NN-kebab-case.md`, where the folder's `NN` is the README curriculum number.
  A session is recorded once, in `sessions/YYYY/`, and links to the topic, decision or proof of concept it produced.
- Sessions follow the "Session Structure" in the README. Topic notes follow the order below. State prerequisites and
  one measurable objective.
- Order: the problem, the idea in plain English, a diagram, a worked example, trade-offs, when not to use it,
  a short summary, an exercise with a way to check the answer, references.
- Introduce one concept at a time and define a term before using it.
- Name the quality attributes a choice affects (for example availability, latency, cost, modifiability) and what it
  gives up. A pattern without its trade-offs is unfinished.
- Write original explanations. Cite sources by author, title and year; do not copy text or redraw a book's figures.
- Link to the code in `poc/` or `src/` that demonstrates the idea, when it exists.
