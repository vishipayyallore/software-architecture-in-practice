# Folder Structure

> **Core Principle:** Notes are for understanding. Decision records are for reasoning. Source code is for reusable
> implementations. Projects are for complete systems. Tests are for verification.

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

## 📂 Directory Responsibilities

| Directory | Responsibility |
| :--- | :--- |
| `docs/learning-notes/` | Numbered topics with concepts, diagrams, trade-offs and exercises (planned). |
| `docs/adr/` | Architecture decision records (planned). |
| `docs/ai/` | AI governance notes, shared memory and session state. |
| `docs/images/` | Images that Mermaid cannot express, referenced from the documentation. |
| `.claude/`, `.github/`, `.githooks/`, `.vscode/` | AI rules, skills, agents, enforcement and CI. See [governance](ai/governance.md). |
| `projects/` | End-to-end example systems that combine several ideas. |
| `src/software_architecture_in_practice/` | Reusable, tested implementations of patterns. |
| `tests/` | Automated tests. |
| `tools/py/` | Repository automation, kept separate from the code in `src/`. |

## 📄 Root Files

| File | Description |
| :--- | :--- |
| `AGENTS.md`, `CLAUDE.md` | Instructions for AI tools; `AGENTS.md` is the source. |
| `CONVENTIONS.md`, `CORRECTIONS.md` | Standing conventions, and mistakes with the rule that prevents a repeat. |
| `.gitattributes`, `.gitignore` | Line endings, and files kept out of Git. |
| `.markdownlint-cli2.jsonc`, `lychee.toml` | Markdown lint and offline link check settings. |
| `.python-version` | Pins Python `3.12`, aligned with `requires-python`. |
| `pyproject.toml`, `uv.lock` | Project metadata, dependencies and their locked versions. |

## 🗺️ Target Structure (Incremental Evolution)

The root-level structure is frozen. Subfolders appear only when they have content. The topic names below are a plan:

```text
docs/
├── adr/
│   └── NNNN-kebab-case-title.md
└── learning-notes/
    ├── 01-architectural-principles/
    ├── 02-design-patterns/
    ├── 03-system-design/
    ├── 04-distributed-systems/
    ├── 05-scalability/
    ├── 06-cloud-native-engineering/
    └── 07-architectural-decision-making/
```

## 📐 Conventions & Verification Checklist

1. Number notes in sequence within each topic, and decision records in sequence across the repository.
2. Keep reusable code in `src/`, complete systems in `projects/` and repository scripts in `tools/`.
3. Define dependencies in `pyproject.toml` through `uv`, never by hand-editing `uv.lock`.
4. Remove a `.gitkeep` once its folder has real files, after Swamy approves it by name.
5. Add `__init__.py` to new Python package folders.
6. Update the current tree in this file when the layout changes.
