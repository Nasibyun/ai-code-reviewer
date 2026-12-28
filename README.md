# CodeLens

Review a file, preview a fix, and see which findings disappear. The same analysis engine runs in a browser workspace and on the command line. Gemini is optional.

**[Start locally](#start-locally) · [Review a Git change](#review-a-git-change) · [Configure Gemini](#configure-gemini) · [Deploy](#deploy)**

## Start locally

Use Python 3.12. The release includes the compiled React workspace. On Windows, double-click **Start-CodeLens.cmd** or run these commands from the extracted directory.

```powershell
py -3.12 -m venv .venv
.\.venv\Scripts\python.exe -m pip install -r requirements.txt
.\.venv\Scripts\python.exe app.py
```

On Linux or macOS use the following commands.

```sh
python3.12 -m venv .venv
source .venv/bin/activate
python -m pip install -r requirements.txt
python app.py
```

Open [127.0.0.1:8000](http://127.0.0.1:8000). First-time installation needs internet access. Local reviews work offline after installation.

### Try the checkout example

The sample `orders.py` has a subtle bug. A customer who qualifies for a discount can leave that discount in a shared default list for the next customer.

1. Open the first finding and inspect the diff. The replacement builds a fresh list when a caller omits `discounts`.
2. Choose **Apply fix**. CodeLens rechecks the edited file locally. The example drops from four findings to three.
3. Open **Changes** to see the resolved finding and export a unified diff. **Undo** restores the previous version.
4. Open **Metrics** to jump to a function by branch count. Try the JavaScript and C++ tabs or drop your own files into the workspace.

Use **Ctrl+Enter** or **Cmd+Enter** to review the active file. **Ctrl+F** or **Cmd+F** searches the editor. The download menu offers source, JSON, Markdown and, after changes, a patch. Exports may contain source code.

## How reviews work

| Component | Responsibility |
| --- | --- |
| React, TypeScript, CodeMirror 6 | File tabs, syntax highlighting, inline findings and patch previews |
| FastAPI | Input validation, same-origin API and compiled UI |
| Tree-sitter | Syntax trees, control-flow checks and per-function branch and nesting counts |
| Python AST | Python-specific checks and exact source edits using UTF-8 byte offsets |
| Optional Gemini | Additional reasoning and complexity estimates with validated, line-anchored findings |

**Language coverage.** Python has the most checks. JavaScript, TypeScript, C, C++, Java, C#, Go, Rust, PHP, Kotlin and Swift use a mix of structural and language-specific rules. The rule library describes the 22 local checks. Coverage varies by grammar. No submitted program is executed.

**Patches.** CodeLens reparses a proposed edit before displaying an Apply button. The editor verifies that the original lines still match. A successful parse cannot establish behavioral equivalence. Inspect each change and run your own tests.

**Scoring.** Start at 100 and deduct 10 per high, 5 per medium and 2 per low finding, with a floor of zero. A score of 100 means no enabled check reported a problem. The score is a heuristic, not a correctness guarantee. Branch counts are structural observations. Gemini complexity estimates depend on its assumptions.

## Review a Git change

With the virtual environment activated, run from the repository root.

```sh
python -m src.cli app.py src/engine.py
python -m src.cli --base HEAD --fail-on high
python -m src.cli --base origin/main --format sarif --fail-on medium > review.sarif
```

The CLI compares tracked additions and modifications against a Git ref. It matches findings by rule and trimmed source line, counting duplicates separately. Moving unchanged code within a file does not create a new finding. A rewritten line or renamed file can count as new. Untracked files need explicit paths. JSON and SARIF output are supported. The score covers the current file, while the exit threshold applies only to new findings in comparison mode.

| Exit | Meaning |
| --- | --- |
| 0 | No findings at the configured threshold |
| 1 | At least one finding at or above the threshold |
| 2 | Invalid input, unsupported explicit path, incomplete review or Git error |

The included GitHub Actions workflow runs the test suite, builds the UI, exercises Chromium and checks pull requests for new high-severity findings in the application source.

## Configure Gemini

Copy `.env.example` to `.env`, set `GOOGLE_API_KEY`, and restart the server. Set `GEMINI_MODEL` to a model available to your account if needed. Enable **Include Gemini review** in the workspace settings.

Explicit AI reviews send the active file to Google. Only send source you have permission to share. Model findings must cite an exact line. A timeout, invalid response or missing key leaves the local results visible. The server has a shared limit of 10 AI requests per minute per process. Automatic fix checks and the CLI use local rules only.

## Develop and test

Use Node 24 to rebuild the frontend after editing `frontend/`. During development, run `python app.py` in one terminal and `npm run dev` in another. Vite proxies `/api` to port 8000.

```sh
npm ci
npm run check
npm run build
python -m pip install -r requirements-dev.txt
python -m pytest -q
ruff check app.py src scripts tests
```

With the built app running on port 8000, run the browser smoke test separately.

```sh
python -m pip install playwright
python -m playwright install chromium
python scripts/browser_smoke.py
```

### HTTP API

```http
POST /api/review
Content-Type: application/json

{"filename":"demo.py","language":"python","code":"def add(x, items=[]):\n    items.append(x)\n    return items","ai":false}
```

`GET /api/config` returns language IDs, rule descriptions, scoring weights and AI availability. `GET /health` reports server status. The original `POST /review` path accepts the same request as `/api/review`. Version 2 replaces `/fix` with reviewed patches and removes the old `/run` endpoint.

Up to 15 open tabs, one file per request. Each file may contain up to 60,000 characters, 2,500 lines and 3,000 characters per line. The web report caps findings at 100 and tries up to 16 local patch candidates. Review history holds the most recent 25 snapshots in browser memory until reload. Only the theme preference persists.

## Deploy

```sh
docker build -t codelens .
docker run --rm -p 127.0.0.1:8000:8000 codelens
```

For Render, use the included `render.yaml` blueprint or deploy the Dockerfile as one web service. FastAPI serves both the frontend and API. Set secrets only on the host. Rebuild the release after frontend edits if you deploy without Docker.

The app has no built-in user authentication. Keep it private or place it behind access controls and request limits before exposing a paid key. The server processes each submission in memory. A hosted instance receives the source even in local-engine mode.

