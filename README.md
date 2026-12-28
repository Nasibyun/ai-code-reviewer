<div align="center">

# CodeLens

### Static analysis meets AI-powered code review.

A developer-first code review platform that detects bugs, analyzes code structure, generates actionable fixes, and tracks improvements across Git revisions.

<br>

![Python](https://img.shields.io/badge/Python-3.12-3776AB?style=flat-square&logo=python&logoColor=white)
![FastAPI](https://img.shields.io/badge/FastAPI-009688?style=flat-square&logo=fastapi&logoColor=white)
![React](https://img.shields.io/badge/React-20232A?style=flat-square&logo=react&logoColor=61DAFB)
![TypeScript](https://img.shields.io/badge/TypeScript-3178C6?style=flat-square&logo=typescript&logoColor=white)
![Gemini](https://img.shields.io/badge/Gemini-8E75B2?style=flat-square&logo=googlegemini&logoColor=white)
![Docker](https://img.shields.io/badge/Docker-2496ED?style=flat-square&logo=docker&logoColor=white)

![Languages](https://img.shields.io/badge/Languages-12-8BC34A?style=flat-square)
![Rules](https://img.shields.io/badge/Analysis_Rules-22-8BC34A?style=flat-square)
![Tests](https://img.shields.io/badge/Tests-64_Passed-22C55E?style=flat-square)
![Version](https://img.shields.io/badge/Version-2.0.0-blue?style=flat-square)

<br>

[Features](#features) · [Architecture](#architecture) · [Getting Started](#getting-started) · [CLI](#command-line-interface) · [API](#api-reference)

</div>

---

## Overview

CodeLens combines deterministic static analysis with optional AI reasoning to help developers identify issues before they reach production.

At its core, CodeLens uses **Tree-sitter and Python's Abstract Syntax Tree (AST)** to analyze source code, detect problematic patterns, and measure structural complexity. Google Gemini extends the analysis with contextual feedback and optimization suggestions.

The entire local analysis pipeline works without an API key.

## Features

| Capability | Description |
| :--- | :--- |
| **Hybrid Analysis** | Combines syntax-tree analysis with optional Gemini-powered reviews. |
| **Intelligent Editor** | Multi-file workspace with syntax highlighting, inline diagnostics and keyboard shortcuts. |
| **Patch Generation** | Preview suggested changes through line-level diffs before applying them. |
| **Automatic Reanalysis** | Rechecks modified code and identifies resolved and newly introduced findings. |
| **Structural Metrics** | Measures function count, branching, loop count and nesting depth. |
| **Git Integration** | Compares revisions and detects newly introduced issues. |
| **Review History** | Restore previous review snapshots within the current browser session. |
| **Report Generation** | Export findings as Markdown, JSON, SARIF or unified patches. |
| **CI Integration** | Enforce configurable severity thresholds through GitHub Actions. |

## Supported Languages

<p align="center">
  <img src="https://skillicons.dev/icons?i=python,cpp,c,java,js,ts,cs,go,rust,php,kotlin,swift&perline=12" />
</p>

<div align="center">

Python · C++ · C · Java · JavaScript · TypeScript · C# · Go · Rust · PHP · Kotlin · Swift

</div>

<br>

All 12 languages support syntax-tree analysis. Python receives additional AST-based checks, with rule coverage varying across languages.

## Review in Action

Consider a function that processes customer orders.

```python
def process_order(items, discounts=[]):
    subtotal = sum([item["price"] for item in items])

    if subtotal >= 100:
        discounts.append(0.10)

    return subtotal * (1 - sum(discounts))
```

CodeLens identifies two issues.

| Severity | Finding | Impact |
| :--- | :--- | :--- |
| 🔴 High | Mutable default argument | Discounts can unintentionally persist between function calls. |
| 🟡 Medium | Unnecessary list allocation | Creates an intermediate list during aggregation. |

### Suggested Patch

```diff
- def process_order(items, discounts=[]):
-     subtotal = sum([item["price"] for item in items])
+ def process_order(items, discounts=None):
+     if discounts is None:
+         discounts = []
+
+     subtotal = sum(item["price"] for item in items)

      if subtotal >= 100:
          discounts.append(0.10)

      return subtotal * (1 - sum(discounts))
```

Each proposed patch is reparsed before being offered to the developer. Once applied, CodeLens runs another local review to measure the changes.

## Architecture

```mermaid
flowchart TD
    A[Source Code] --> B[FastAPI Backend]
    B --> C[Input Validation]
    C --> D[Static Analysis Engine]

    D --> E[Tree-sitter]
    D --> F[Python AST]

    E --> G[Rule Engine]
    F --> G

    C -. Optional .-> H[Gemini API]

    G --> I[Review Aggregator]
    H --> I

    I --> J[Scoring and Diagnostics]
    J --> K[Patch Validation]

    K --> L[Interactive Workspace]
    K --> M[CLI and CI Reports]
```

### Engineering Decisions

- **Deterministic analysis** provides reproducible findings independently of AI availability.
- **Syntax-tree parsing** distinguishes executable constructs from comments and string literals.
- **Evidence-based AI findings** require model suggestions to reference matching source lines.
- **Differential analysis** matches findings across revisions using rule identifiers and source evidence.
- **Non-executing analysis** inspects submitted source code without running user programs.

## Code Quality Scoring

CodeLens calculates a transparent quality score based on detected findings.

| Severity | Deduction |
| :--- | ---: |
| 🔴 High | −10 |
| 🟡 Medium | −5 |
| 🔵 Low | −2 |

$$
Score = \max(0,\ 100 - 10H - 5M - 2L)
$$

Where `H`, `M` and `L` represent the number of high, medium and low severity findings.

The score is a heuristic for tracking improvements. It does not guarantee software correctness.

## Tech Stack

| Layer | Technologies |
| :--- | :--- |
| Frontend | React, TypeScript, Vite |
| Code Editor | CodeMirror 6 |
| Backend | Python, FastAPI, Pydantic |
| Static Analysis | Tree-sitter, Python AST |
| Artificial Intelligence | Google Gemini |
| Testing | Pytest, Playwright, Ruff |
| DevOps | Docker, GitHub Actions, Render |

## Getting Started

### Prerequisites

- Python 3.12
- Node.js 24 for frontend development
- Google Gemini API key (optional)

### Installation

```bash
git clone https://github.com/Nasibyun/ai-code-reviewer.git
cd ai-code-reviewer
```

Create a virtual environment.

```bash
python -m venv .venv
```

**Windows**

```powershell
.venv\Scripts\activate
```

**Linux / macOS**

```bash
source .venv/bin/activate
```

Install dependencies and start the application.

```bash
pip install -r requirements.txt
python app.py
```

Open **[http://localhost:8000](http://localhost:8000)** in your browser.

The release includes a prebuilt frontend. Windows users can also launch the application directly using `Start-CodeLens.cmd`.

### Enable AI Reviews

Create a `.env` file in the project root.

```env
GOOGLE_API_KEY=your_api_key
GEMINI_MODEL=gemini-flash-latest
```

Restart the server and enable **Include Gemini Review** from the workspace settings.

Without an API key, CodeLens continues to operate using its local analysis engine.

## Command Line Interface

Review individual files directly from the terminal.

```bash
python -m src.cli app.py src/engine.py
```

### Review Git Changes

```bash
python -m src.cli --base HEAD --fail-on high
```

Compare the working tree against the main branch and generate a SARIF report.

```bash
python -m src.cli --base origin/main --format sarif --fail-on medium > review.sarif
```

### Exit Codes

| Code | Meaning |
| :---: | :--- |
| `0` | Review passed the configured threshold |
| `1` | Findings exceeded the severity threshold |
| `2` | Invalid input or incomplete analysis |

These exit codes allow CodeLens to act as a quality gate in automated CI pipelines.

## API Reference

| Method | Endpoint | Description |
| :--- | :--- | :--- |
| `GET` | `/health` | Service health and version |
| `GET` | `/api/config` | Supported languages, rules and configuration |
| `POST` | `/api/review` | Analyze submitted source code |

### Example Request

```json
{
  "filename": "example.py",
  "language": "python",
  "code": "def divide(a):\n    return a / 0",
  "ai": false
}
```

### Example Response (abbreviated)

```json
{
  "language": "python",
  "score": 90,
  "engine": "local",
  "issues": [
    {
      "rule": "GEN001",
      "severity": "high",
      "category": "Correctness",
      "title": "Division by zero",
      "line": 2
    }
  ]
}
```

## Testing

The project includes 64 automated tests covering language parsing, detection rules, patch validation, API behavior, Git comparisons and AI response handling.

```bash
pip install -r requirements-dev.txt
python -m pytest -q
```

Run frontend validation and build checks.

```bash
npm ci
npm run check
npm run build
```

The GitHub Actions workflow also runs browser integration tests and checks pull requests for newly introduced high-severity findings.

## Docker Deployment

```bash
docker build -t codelens .
docker run --rm -p 127.0.0.1:8000:8000 codelens
```

To enable Gemini inside the container:

```bash
docker run --rm -p 127.0.0.1:8000:8000 --env-file .env codelens
```

The repository includes a `render.yaml` blueprint for deploying the application as a single web service.

## Privacy and Limitations

- Submitted source code is analyzed without execution.
- Gemini integration is optional and sends the active file to Google when enabled.
- Review history remains in browser memory until the session is refreshed.
- Static analysis cannot detect every logical or runtime error.
- Suggested patches should be reviewed and tested before merging.

## Roadmap

- [ ] GitHub Pull Request integration
- [ ] Cross-file dependency analysis
- [ ] Custom user-defined analysis rules
- [ ] VS Code extension
- [ ] Repository-level quality dashboard
- [ ] Automated unit test generation

---

<div align="center">

**Built by [Nasib](https://github.com/Nasibyun)**

[GitHub](https://github.com/Nasibyun) · [LinkedIn](https://www.linkedin.com/in/nasibyun/) · [Report an Issue](https://github.com/Nasibyun/ai-code-reviewer/issues)

</div>
