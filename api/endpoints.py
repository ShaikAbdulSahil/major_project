from fastapi import FastAPI, HTTPException, BackgroundTasks, APIRouter
from core.repo_handler import clone_repo
from core.code_parser import parse_fastapi_app
from core.test_generator import generate_api_test, get_expected_success_code
from core.test_runner import run_tests
# --- Use NEW GitHub Actions trigger function ---
from core.deployer import trigger_github_action_deployment # <-- Correct import
# --- Use NEW GitHub schema ---
from schemas.api_schemas import RepoAnalyze, GitHubActionsDeployRequest # <-- Correct import
from dotenv import load_dotenv
import os
import re
import ast
import json
import uuid
from core.utils import log, get_recent_logs
from typing import Dict # Import Dict for status checking

# --- Load environment variables from .env file ---
load_dotenv()
GITHUB_PAT = os.getenv("GITHUB_PAT") # <-- Load GitHub PAT
# --- ---

router = APIRouter()
WORKSPACE_DIR = './workspace'

# --- In-memory storage for deployment trigger statuses ---
# WARNING: This simple dictionary will reset if the server restarts.
deployment_statuses: Dict[str, Dict] = {}

# --- Validation Function (Keep As Is) ---
def validate_and_correct_test_code(generated_code: str, endpoint_details: dict) -> str | None:
    # (Keep the existing validation logic exactly as it is)
    if not generated_code or not generated_code.strip():
        log("[VALIDATION ERROR] AI returned empty code.")
        return None

    # Robustly remove conditional comment blocks
    lines = generated_code.splitlines()
    cleaned_lines = []
    in_bad_block = False
    for line in lines:
        stripped_line = line.strip()
        # Detect start of unwanted blocks
        if stripped_line == "# If Request Body Exists is True:":
            if bool(endpoint_details.get("requestBody")): continue
            else: in_bad_block = True; continue
        elif stripped_line == "# If Request Body Exists is False:":
             if not bool(endpoint_details.get("requestBody")): continue
             else: in_bad_block = True; continue

        # If we are inside a block marked for removal, skip the line
        if in_bad_block:
            # Check if this line signals the end of the unwanted block
            if not stripped_line or stripped_line.startswith("def "):
                 in_bad_block = False
                 if stripped_line: cleaned_lines.append(line)
            continue
        cleaned_lines.append(line)

    generated_code = "\n".join(cleaned_lines).strip()
    if not generated_code:
        log("[VALIDATION ERROR] AI generated only conditional comments.")
        return None

    # Check for client fixture
    if not re.search(r"def\s+test_\w+\(client\):", generated_code):
        log("[VALIDATION WARNING] AI missed 'client' fixture. Attempting to add.")
        generated_code = re.sub(r"(def\s+test_\w+)\(\):", r"\1(client):", generated_code, count=1)
        if not re.search(r"def\s+test_\w+\(client\):", generated_code):
             log("[VALIDATION ERROR] Failed to add 'client' fixture.")
             return None

    # Check status code assertion
    expected_code = get_expected_success_code(endpoint_details['method'], endpoint_details.get('responses', {}))
    status_code_match = re.search(r"assert\s+response\.status_code\s*==\s*(\d+)", generated_code)
    if status_code_match:
        found_code = int(status_code_match.group(1))
        if found_code != expected_code:
            log(f"[VALIDATION WARNING] AI asserted {found_code} but expected {expected_code}. Correcting.")
            generated_code = generated_code.replace(f"== {found_code}", f"== {expected_code}")
    else:
        log("[VALIDATION WARNING] Could not find status code assertion. Adding default assertion.")
        lines = generated_code.splitlines()
        last_request_line_index = -1
        for i, line in reversed(list(enumerate(lines))):
             if re.search(r"^\s*client\.(get|post|put|delete|patch)\(", line):
                 last_request_line_index = i
                 break
        if last_request_line_index != -1:
             indentation = re.match(r"(\s*)", lines[last_request_line_index]).group(1)
             lines.insert(last_request_line_index + 1, f"{indentation}assert response.status_code == {expected_code}")
             generated_code = "\n".join(lines)
        else:
             generated_code += f"\n    assert response.status_code == {expected_code}"

    # Remove markdown backticks
    generated_code = generated_code.replace("```python", "").replace("```", "").strip()

    # Final safety pass: trim trailing lines until code parses.
    lines = generated_code.splitlines()
    while lines:
        candidate = "\n".join(lines).strip()
        try:
            ast.parse(candidate)
            generated_code = candidate
            break
        except SyntaxError:
            lines.pop()

    if not lines:
        log("[VALIDATION ERROR] Generated code is not valid Python after cleanup.")
        return None

    return generated_code


# --- analyze_repo endpoint (Keep As Is) ---
@router.post('/analyze_repo', status_code=200, response_model=dict)
async def api_analyze(repo: RepoAnalyze):
    # (Keep the existing analyze_repo logic exactly as it is)
    try:
        log(f"Received request to analyze: {repo.repo_url}, app: {repo.app_instance}")
        os.makedirs(WORKSPACE_DIR, exist_ok=True)
        repo_path, repo_name = clone_repo(str(repo.repo_url), WORKSPACE_DIR)
        log(f"Repo cloned to {repo_path}")

        log(f"Parsing app instance: {repo.app_instance}")
        endpoints = parse_fastapi_app(repo_path, repo.app_instance)
        if not endpoints:
            raise HTTPException(status_code=400, detail="Could not find or parse a valid FastAPI app in the repository.")

        tests_dir = os.path.join(repo_path, "tests")
        os.makedirs(tests_dir, exist_ok=True)
        test_file_path = os.path.join(tests_dir, "test_generated_api.py")

        with open(test_file_path, 'w') as f:
            log(f"Writing test file header to: {test_file_path}")
            f.write("import sys\nimport os\n")
            f.write("project_root = os.path.abspath(os.path.join(os.path.dirname(__file__), '..'))\n")
            f.write("if project_root not in sys.path:\n    sys.path.insert(0, project_root)\n\n")
            f.write("from fastapi.testclient import TestClient\n")
            try:
                module_name, app_name = repo.app_instance.split(':')
                f.write(f"from {module_name} import {app_name} as app\n\n")
                f.write("import pytest\n\n")
                f.write("@pytest.fixture(scope='module')\ndef client():\n    with TestClient(app) as c:\n        yield c\n\n")
            except ValueError: raise HTTPException(status_code=400, detail=f"Invalid app_instance format: {repo.app_instance}.")
            except ImportError as e: raise HTTPException(status_code=400, detail=f"Could not import app '{repo.app_instance}': {e}")

        log(f"Starting test generation and execution loop for {len(endpoints)} endpoints...")
        for i, endpoint in enumerate(endpoints):
            log(f"--- Endpoint {i+1}/{len(endpoints)}: {endpoint['method']} {endpoint['path']} ---")
            raw_test_code = generate_api_test(endpoint)
            if not raw_test_code: raise HTTPException(status_code=500, detail=f"AI failed to generate test code for endpoint: {endpoint['method']} {endpoint['path']}")
            validated_code = validate_and_correct_test_code(raw_test_code, endpoint)
            if not validated_code: raise HTTPException(status_code=500, detail=f"AI generated invalid code for endpoint: {endpoint['method']} {endpoint['path']}")
            with open(test_file_path, 'a') as f: f.write(validated_code + "\n\n")
            log(f"Appended test for {endpoint['method']} {endpoint['path']} to {test_file_path}")
            log(f"Running pytest...")
            results = run_tests(repo_path)
            if results is None: raise HTTPException(status_code=500, detail="Pytest failed to execute properly.")
            if not results['all_passed']:
                log(f"[FAILURE] Pytest reported failures: {results['failed_tests']}")
                raise HTTPException(status_code=422, detail={"message": f"Tests failed after adding test for endpoint: {endpoint['method']} {endpoint['path']}", "failed_tests": results['failed_tests']})
            else: log(f"Pytest passed for tests up to {endpoint['method']} {endpoint['path']}")

        return {"status": "success", "message": "All tests passed successfully.", "repo_name": repo_name}

    except Exception as e:
        log(f"[HTTP EXCEPTION] Status: {getattr(e, 'status_code', 500)}, Detail: {getattr(e, 'detail', str(e))}")
        if isinstance(e, HTTPException): raise e
        raise HTTPException(status_code=500, detail=f"An unexpected error occurred: {str(e)}")


# --- UPDATED /deploy endpoint using GitHub Actions ---
@router.post('/deploy', status_code=202, response_model=dict)
async def api_deploy(deploy_request: GitHubActionsDeployRequest, background_tasks: BackgroundTasks): # <-- Use new schema
    if not GITHUB_PAT: # <-- Check for GitHub PAT
        raise HTTPException(status_code=500, detail="GITHUB_PAT environment variable not set.")

    # We don't necessarily need the repo_path locally to trigger the action,
    # but it confirms the analysis step was likely run.
    repo_path = os.path.join(WORKSPACE_DIR, deploy_request.repo_name)
    if not os.path.exists(repo_path):
         log(f"[WARNING] Local workspace folder {repo_path} not found for repo '{deploy_request.repo_name}'. Triggering action based on provided details.")
         # Allow triggering even if local analysis wasn't run or workspace was cleared.
         # Remove this warning if you *require* analysis before deployment trigger.
         # raise HTTPException(status_code=404, detail=f"Repository '{deploy_request.repo_name}' analysis results not found. Please analyze it first.")

    # Generate Job ID
    job_id = str(uuid.uuid4())
    deployment_statuses[job_id] = {
        "status": "pending",
        "action": "trigger_github_workflow",
        "owner": deploy_request.target_owner,
        "repo": deploy_request.target_repo,
        "workflow": deploy_request.workflow_filename,
        "branch": deploy_request.branch
        }

    def trigger_deploy_task(current_job_id: str):
        try:
            log(f"Starting background task to trigger GitHub Action (Job ID: {current_job_id})")
            # --- Call the NEW GitHub Actions trigger function ---
            success = trigger_github_action_deployment(
                owner=deploy_request.target_owner,
                repo=deploy_request.target_repo,
                workflow_filename=deploy_request.workflow_filename,
                branch=deploy_request.branch,
                github_pat=GITHUB_PAT,
                inputs=deploy_request.workflow_inputs
            )
            # Update status based on the *trigger attempt* outcome
            if success:
                deployment_statuses[current_job_id]["status"] = "triggered"
                deployment_statuses[current_job_id]["message"] = "GitHub Actions workflow successfully triggered. Monitor progress on GitHub."
                log(f"Successfully triggered GitHub Action (Job ID: {current_job_id}).")
            else:
                 # This case should ideally not be reached if trigger_github_action_deployment raises exceptions
                 deployment_statuses[current_job_id]["status"] = "failed"
                 deployment_statuses[current_job_id]["error"] = "GitHub API call failed to trigger workflow (unexpected non-204 response without exception)."
                 log(f"[ERROR] Triggering GitHub Action failed unexpectedly (Job ID: {current_job_id}).")

        except Exception as e:
            error_message = str(e)
            deployment_statuses[current_job_id]["status"] = "failed"
            deployment_statuses[current_job_id]["error"] = error_message
            log(f"[ERROR] Background task failed to trigger GitHub Action (Job ID: {current_job_id}): {error_message}")

    background_tasks.add_task(trigger_deploy_task, job_id)
    log(f"GitHub Action trigger task added to background (Job ID: {job_id}) for {deploy_request.target_owner}/{deploy_request.target_repo}")

    # Return Job ID immediately
    return {"job_id": job_id, "status": "accepted", "message": f"GitHub Actions deployment trigger started for {deploy_request.target_owner}/{deploy_request.target_repo}. Check status using /deploy_status/{job_id}"}


# --- Status Check Endpoint (Updated slightly) ---
@router.get('/deploy_status/{job_id}', response_model=dict)
async def get_deploy_status(job_id: str):
    log(f"Checking deployment status for Job ID: {job_id}")
    status_info = deployment_statuses.get(job_id)
    if not status_info:
        log(f"Job ID not found: {job_id}")
        raise HTTPException(status_code=404, detail="Deployment job ID not found.")

    log(f"Returning status for Job ID {job_id}: {status_info}")
    # Add link to GitHub Actions run page
    owner = status_info.get('owner')
    repo = status_info.get('repo')
    if owner and repo:
        # Link directly to the Actions tab for that repository
        status_info["actions_url"] = f"https://github.com/{owner}/{repo}/actions"
        # Getting the specific run URL requires more complex GitHub API interaction
        # or webhook feedback from the action itself.

    return status_info


@router.get('/ui/logs', response_model=dict)
async def get_ui_logs(limit: int = 200):
    safe_limit = max(1, min(limit, 1000))
    return {"logs": get_recent_logs(safe_limit)}


@router.get('/ui/deploy_jobs', response_model=dict)
async def get_deploy_jobs():
    jobs = []
    for job_id, details in deployment_statuses.items():
        item = {"job_id": job_id}
        item.update(details)
        jobs.append(item)
    jobs.sort(key=lambda x: x.get("job_id", ""), reverse=True)
    return {"jobs": jobs}


@router.get('/ui/reports/{repo_name}', response_model=dict)
async def get_ui_reports(repo_name: str):
    repo_path = os.path.join(WORKSPACE_DIR, repo_name)
    result = {
        "repo_name": repo_name,
        "test_results": None,
        "incident_report": None,
        "generated_test": None,
    }

    test_results_path = os.path.join(repo_path, "test_results.json")
    incident_report_path = os.path.join(repo_path, "detailed_incident_report.json")
    generated_test_path = os.path.join(repo_path, "tests", "test_generated_api.py")

    if os.path.exists(test_results_path):
        try:
            with open(test_results_path, "r", encoding="utf-8") as f:
                result["test_results"] = json.load(f)
        except Exception as e:
            result["test_results"] = {"error": str(e)}

    if os.path.exists(incident_report_path):
        try:
            with open(incident_report_path, "r", encoding="utf-8") as f:
                result["incident_report"] = json.load(f)
        except Exception as e:
            result["incident_report"] = {"error": str(e)}

    if os.path.exists(generated_test_path):
        try:
            with open(generated_test_path, "r", encoding="utf-8") as f:
                result["generated_test"] = f.read()
        except Exception as e:
            result["generated_test"] = f"Error reading generated test: {e}"

    return result

