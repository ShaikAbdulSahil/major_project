## `README.md`

```markdown
# Autonomous AI Testing and Deployment Agent

This project is a FastAPI-based agent that helps you validate and deploy FastAPI repositories with minimal manual effort.

At a high level, it:

1. Clones a target repository.
2. Parses the FastAPI app and discovers endpoints from OpenAPI.
3. Uses an LLM to generate endpoint-focused pytest tests.
4. Runs tests incrementally after each generated test is appended.
5. Stops immediately on failure and reports the exact breakage.
6. Can trigger a GitHub Actions workflow for deployment.

## What This Project Is (And Is Not)

This project currently supports:

- Automated test generation for FastAPI endpoints.
- Incremental test execution with JSON reports.
- GitHub Actions trigger-based deployment.
- A browser UI to run analyze/deploy flows and inspect logs/reports.

This project does not currently include:

- Persistent database storage for deployment jobs.
- Full deployment run tracking from GitHub workflow start to completion.
- Authentication/authorization around endpoints.

## Architecture

Core modules:

- `main.py`: App bootstrap, environment loading, route mounting, UI static mount.
- `api/endpoints.py`: Analyze/deploy/status/UI API endpoints and test-code validation.
- `core/repo_handler.py`: Cloning repositories into `workspace/`.
- `core/code_parser.py`: Dynamic app import and OpenAPI extraction.
- `core/test_generator.py`: LLM prompt + generated pytest function sanitization.
- `core/test_runner.py`: Pytest execution and JSON report parsing.
- `core/deployer.py`: GitHub Actions workflow dispatch API call.
- `core/utils.py`: In-memory timestamped logging helpers.
- `schemas/api_schemas.py`: Request models.
- `ui/`: Frontend control panel.

## How It Works (Deep Flow)

### 1) Analyze Flow (`POST /api/analyze_repo`)

1. Accepts `repo_url` and `app_instance` (example: `main:app`).
2. Clones the repo to `workspace/<repo_name>`.
3. Imports the app dynamically and builds OpenAPI using FastAPI internals.
4. Iterates endpoint-by-endpoint.
5. For each endpoint:
     - Generates a pytest function using LLM.
     - Validates/corrects code (fixture, assertions, syntax cleanup).
     - Appends test to `tests/test_generated_api.py` in the target repo.
     - Runs pytest immediately and parses `test_results.json`.
6. If any step fails, the process stops and returns a detailed error.
7. If all endpoints pass, returns success.

Why incremental execution matters:

- It isolates the first failing generated test quickly.
- It prevents large batches of broken tests from accumulating.
- It improves debuggability from both API and UI logs.

### 2) Deploy Flow (`POST /api/deploy`)

1. Accepts target GitHub details (`owner`, `repo`, `workflow`, `branch`, optional inputs).
2. Creates a job ID and stores status in an in-memory dictionary.
3. Runs a background task that calls GitHub Actions workflow dispatch API.
4. Marks status as `triggered` or `failed`.
5. Exposes status through `GET /api/deploy_status/{job_id}`.

Important behavior:

- This endpoint triggers the workflow only. It does not stream workflow logs.
- Job status storage is in-memory and resets on server restart.

## LLM Strategy

The generator tries local Ollama first, then falls back to OpenAI:

1. Ollama at `http://localhost:11434` with model `codellama`.
2. If unavailable, OpenAI model `gpt-4o` (requires `OPENAI_API_KEY`).

Generated output is sanitized to remove markdown/prose and keep only valid Python code.

## API Endpoints

### `POST /api/analyze_repo`

Request body:

```json
{
    "repo_url": "https://github.com/owner/repo.git",
    "app_instance": "main:app"
}
```

Success response (200):

```json
{
    "status": "success",
    "message": "All tests passed successfully.",
    "repo_name": "repo"
}
```

### `POST /api/deploy`

Request body:

```json
{
    "repo_name": "test_api",
    "target_owner": "your-org-or-user",
    "target_repo": "test_api",
    "workflow_filename": "deploy.yml",
    "branch": "main",
    "workflow_inputs": {
        "environment": "prod"
    }
}
```

Accepted response (202):

```json
{
    "job_id": "<uuid>",
    "status": "accepted",
    "message": "GitHub Actions deployment trigger started..."
}
```

### `GET /api/deploy_status/{job_id}`

Returns current in-memory status and an Actions URL.

### UI helper endpoints

- `GET /api/ui/logs?limit=250`
- `GET /api/ui/deploy_jobs`
- `GET /api/ui/reports/{repo_name}`

## How To Use This Project

### 1) Prerequisites

- Python 3.10+
- Git
- `pytest` will be installed from requirements
- Optional local LLM: Ollama (`codellama`)
- GitHub Personal Access Token for deployment trigger (`repo` and `workflow` scopes)

### 2) Install

```bash
python3 -m venv .venv
source .venv/bin/activate
pip install -r requirements.txt
```

### 3) Configure Environment

Create or update `.env`:

```env
OPENAI_API_KEY=your_openai_key_here
GITHUB_PAT=your_github_pat_here
```

Notes:

- `OPENAI_API_KEY` is required only when Ollama is unavailable.
- `GITHUB_PAT` is required for `POST /api/deploy`.

### 4) Run Server

```bash
uvicorn main:app --reload
```

Then open:

- API root: `http://127.0.0.1:8000/`
- Swagger docs: `http://127.0.0.1:8000/docs`
- UI dashboard: `http://127.0.0.1:8000/ui`

### 5) Use Via UI

1. Open `/ui`.
2. In Analyze section, provide:
     - Repo URL
     - App instance (example: `main:app`)
3. Click `Run Analyze`.
4. Watch:
     - Status logs
     - Generated report data
     - Generated test file content
5. In Deploy section, provide target GitHub workflow details and click `Run Deploy`.
6. Track job state in Deployment Jobs.

### 6) Use Via API (cURL Examples)

Analyze:

```bash
curl -X POST "http://127.0.0.1:8000/api/analyze_repo" \
    -H "Content-Type: application/json" \
    -d '{
        "repo_url": "https://github.com/ShaikAbdulSahil/test_api.git",
        "app_instance": "main:app"
    }'
```

Deploy trigger:

```bash
curl -X POST "http://127.0.0.1:8000/api/deploy" \
    -H "Content-Type: application/json" \
    -d '{
        "repo_name": "test_api",
        "target_owner": "ShaikAbdulSahil",
        "target_repo": "test_api",
        "workflow_filename": "deploy.yml",
        "branch": "main"
    }'
```

Check deploy status:

```bash
curl "http://127.0.0.1:8000/api/deploy_status/<job_id>"
```

## Output Artifacts

After analysis, the cloned repo under `workspace/<repo_name>/` typically contains:

- `tests/test_generated_api.py`
- `test_results.json`
- optionally `detailed_incident_report.json` (if created by your flow/extensions)

## Common Issues

### App import/parsing failed

- Ensure `app_instance` format is `module_name:app_variable`.
- Ensure the target app is a real FastAPI instance.

### No LLM available

- Start Ollama and pull model `codellama`, or
- Set valid `OPENAI_API_KEY`.

### Deploy trigger failed

- Ensure `GITHUB_PAT` is set.
- Ensure PAT has `repo` + `workflow` scopes.
- Ensure workflow file exists in target repo under `.github/workflows/`.

## Limitations and Production Notes

- Deployment statuses are in-memory only and are lost on restart.
- Analyze flow is synchronous and can be slow for large APIs.
- Generated tests focus on status-code success and are intentionally lightweight.

Recommended production improvements:

1. Persist deploy jobs in Redis/PostgreSQL.
2. Add auth for analyze/deploy endpoints.
3. Add GitHub run polling/webhooks for end-to-end deploy tracking.
4. Add retries/circuit-breakers for LLM and GitHub API calls.
