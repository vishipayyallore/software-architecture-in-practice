# Folder Structure

> **Core Principle:** Sessions are the chronological record. Topics hold reusable technical material. Proofs of concept
> test assumptions. Decision records capture reasoning.

## 📁 Current Directory Tree

```text
software-architecture-in-practice/
├── .claude/                 (rules, skills, agents, settings)
├── .githooks/
├── .github/                 (generated Copilot files, hooks, workflows)
├── .vscode/
├── docs/
│   ├── ai/                  (governance.md, memory/, state/)
│   ├── images/
│   │   └── .gitkeep
│   └── 01-folder-structure.md
├── projects/
│   └── .gitkeep
├── src/
│   └── software_architecture_in_practice/
│       └── __init__.py
├── tests/
│   ├── unit/                (governance script tests)
│   └── conftest.py
├── tools/
│   ├── py/                  (governance scripts)
│   └── README.md
├── .gitattributes
├── .gitignore
├── .markdownlint-cli2.jsonc
├── .python-version
├── AGENTS.md
├── CLAUDE.md
├── CONVENTIONS.md
├── CORRECTIONS.md
├── LICENSE
├── README.md
├── lychee.toml
├── pyproject.toml
└── uv.lock
```

## 🗺️ Target Structure (Incremental Evolution)

These folders come from the [README](../README.md#-repository-organisation). Each one appears with its first content:

```text
software-architecture-in-practice/
├── sessions/
│   ├── 2026/
│   └── 2027/
├── topics/
│   ├── 00-transformer-attention/
│   ├── 01-kubernetes-gpu-pools/
│   └── ...
├── case-studies/
├── architecture-decision-records/
├── poc/
├── reference-materials/
└── resources/
```

## 📂 Directory Responsibilities

| Directory | Responsibility |
| :--- | :--- |
| `sessions/YYYY/` | Planned. The chronological record of mentoring sessions, following the README session structure. |
| `topics/NN-topic/` | Planned. Reusable material for a curriculum topic, shared by all four cycles. `NN` is its curriculum number. |
| `case-studies/` | Planned. Realistic enterprise scenarios. |
| `architecture-decision-records/` | Planned. One architecture decision per file. |
| `poc/` | Planned. Small, reproducible proofs of concept with their code, measurements and conclusions. |
| `reference-materials/` | Planned. Source lists and original summaries, never copies of copyrighted works. |
| `resources/` | Planned. Supporting assets such as templates and checklists. |
| `docs/` | This folder map, images, and AI governance with shared memory and session state. |
| `projects/` | An empty placeholder from the initial setup. The README layout does not use it. |
| `src/software_architecture_in_practice/` | Python code that is reused across proofs of concept. |
| `tests/` | Automated tests for `src/` and `tools/`. |
| `tools/py/` | Repository automation, kept separate from the code in `src/`. |
| `.claude/`, `.github/`, `.githooks/`, `.vscode/` | AI rules, skills, agents, enforcement and CI. See [governance](ai/governance.md). |

## 📄 Root Files

| File | Description |
| :--- | :--- |
| `README.md` | The programme charter: purpose, domains, curriculum and learning model. |
| `AGENTS.md`, `CLAUDE.md` | Instructions for AI tools; `AGENTS.md` is the source. |
| `CONVENTIONS.md`, `CORRECTIONS.md` | Standing conventions, and mistakes with the rule that prevents a repeat. |
| `.gitattributes`, `.gitignore` | Line endings, and files kept out of Git. |
| `.markdownlint-cli2.jsonc`, `lychee.toml` | Markdown lint and offline link check settings. |
| `.python-version` | Pins Python `3.12`, aligned with `requires-python`. |
| `pyproject.toml`, `uv.lock` | Project metadata, dependencies and their locked versions. |

## 📐 Conventions & Verification Checklist

1. Record each session once under `sessions/YYYY/`, and link to the topic, POC or decision record it produced.
2. Reuse the same topic folder in every cycle instead of creating a new one.
3. Keep experiments in `poc/`. Move Python code to `src/` only when more than one experiment needs it.
4. Define Python dependencies in `pyproject.toml` through `uv`, never by hand-editing `uv.lock`.
5. Remove a `.gitkeep` once its folder has real files, after Swamy approves it by name.
6. Update the current tree in this file when the layout changes.
