## `README.md`

```markdown
# Autonomous AI Testing & Deployment Agent (Simplified)

This project is a FastAPI-based AI agent that can autonomously test and deploy other FastAPI applications. This version skips all user authentication and database logging for simplicity.

## Workflow

1.  **Analyze (`/api/analyze_repo`):** A user submits a Git repository URL.
    * The agent clones the repo.
    * It dynamically loads the FastAPI app and parses its `/openapi.json`.
    * It loops through each endpoint:
        * Generates a Pytest test using GPT-4o.
        * Appends the test to a file.
        * Runs `pytest`.
        * If the test fails, it stops and returns an error.
    * If all tests pass, it returns a success message.
2.  **Deploy (`/api/deploy`):** A user submits the repository name and a target Docker image name.
    * The agent builds a Docker container from the repo (as a background task).
    * It pushes the container to a registry.
    * It deploys the image to GCP Cloud Run.

## Setup & Running

### 1. External Dependencies (CRITICAL)

This agent **requires** the following command-line tools to be installed and configured on the server where it runs:

* **Git:** For cloning repositories.
* **Docker:** For building and pushing containers. Ensure the Docker daemon is running.
* **Google Cloud CLI (`gcloud`):** For deploying to Cloud Run. You must be authenticated (`gcloud auth login` or via a service account).

### 2. Python Environment

Create and activate a virtual environment:

```bash
python3 -m venv .venv
source .venv/bin/activate
```

### 3. Install Requirements

Install all Python packages:

```bash
pip install -r requirements.txt
```

### 4. Configuration

1.  Set your OpenAI API Key as an environment variable:
    ```bash
    export OPENAI_API_KEY="sk-..."
    ```
2.  Update `GCP_PROJECT_ID` in `api/endpoints.py` or load it from the environment.

### 5. Run the Server

```bash
uvicorn main:app --reload
```

The API will be available at `http://127.0.0.1:8000`.
You can access the interactive documentation at `http://127.0.0.1:8000/docs`.
