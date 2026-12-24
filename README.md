# Software Architecture in Practice

![Python](https://img.shields.io/badge/Language-Python-5B8FB9?style=flat-square&logo=python&logoColor=white)
![Diagrams](https://img.shields.io/badge/Diagrams-Mermaid-4D9A8E?style=flat-square&logo=mermaid&logoColor=white)
![Focus](https://img.shields.io/badge/Focus-Software%20Architecture-8E7CC3?style=flat-square)
![Domain](https://img.shields.io/badge/Domain-Distributed%20Systems-C4768E?style=flat-square)
[![License: MIT](https://img.shields.io/badge/License-MIT-B89A58?style=flat-square)](./LICENSE)

A structured, practice-oriented journey through software architecture, exploring architectural principles, design
patterns, system design, distributed systems, scalability, cloud-native engineering, and real-world architectural
decision-making.

## ⚠️ Disclaimer

This repository is an independent learning and experimentation initiative. The implementations and notes are
maintained for educational and knowledge-sharing purposes. Examples are simplified for clarity and are not production
templates.

## 🎯 Learning Objectives

- Explain architectural principles and the quality attributes they protect.
- Recognize common design and architecture patterns, and when not to use them.
- Work through system design problems from requirements to a justified design.
- Reason about consistency, failure and communication in distributed systems.
- Estimate capacity and plan for scale.
- Understand cloud-native building blocks and their trade-offs.
- Record architectural decisions with their context, options and consequences.

## 🗺️ Learning Roadmap

The topics are planned. Each folder appears under `docs/learning-notes/` with its first note.

| Topic | Focus |
| :--- | :--- |
| 01 Architectural principles | Coupling, cohesion, boundaries, quality attributes |
| 02 Design patterns | Patterns in code, and the problems they solve |
| 03 System design | Requirements, estimation, high-level design |
| 04 Distributed systems | Consistency, messaging, partial failure |
| 05 Scalability | Caching, partitioning, replication, load balancing |
| 06 Cloud-native engineering | Containers, resilience, observability |
| 07 Architectural decision-making | Trade-off analysis and decision records |

## 🚀 Learning Approach

1. **Understand** the problem and the idea in plain English.
2. **Draw** it as a Mermaid diagram.
3. **Implement** it in Python, test first, when code makes it clearer.
4. **Decide** by comparing options and recording the trade-offs.
5. **Combine** the ideas in end-to-end example systems.

## 📁 Repository Structure

| Folder | Purpose |
| :--- | :--- |
| `docs/` | Folder map and AI governance; learning notes and decision records as they are written |
| `src/software_architecture_in_practice/` | Reusable pattern implementations |
| `projects/` | End-to-end example systems |
| `tests/` | Automated tests |
| `tools/` | Repository automation |

See the [folder structure](docs/01-folder-structure.md) for the full map and planned layout.

## ⚙️ Getting Started

You need [uv](https://docs.astral.sh/uv/) and Git. The project uses Python 3.12.

```powershell
uv sync
uv run python -m pytest
uv run python -m ruff check .
```

## 🤖 AI Governance

Claude Code and GitHub Copilot share rules from [AGENTS.md](AGENTS.md): AI tools never commit, and edit
only on the day's work branch. See [shared workflows and client checks](docs/ai/governance.md).

After cloning, enable the Claude Code commit backstop once from your own terminal:

```powershell
git config core.hooksPath .githooks
git config --get core.hooksPath
```

The second command should print `.githooks`. This backstop does not verify Copilot enforcement.
Run the [acceptance checks](docs/ai/governance.md#acceptance-checks) separately for each client.

## 📋 Prerequisites

- Basic Python: functions, classes and modules.
- Familiarity with web applications, REST APIs and databases.

## 📜 License

This repository is available under the [MIT License](LICENSE).
