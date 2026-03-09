import requests
import os
from core.utils import log
from typing import Optional, Dict

def trigger_github_action_deployment(
    owner: str,
    repo: str,
    workflow_filename: str,
    branch: str,
    github_pat: str,
    inputs: Optional[Dict[str, str]] = None
) -> bool:
    """
    Triggers a GitHub Actions workflow_dispatch event.

    Args:
        owner: GitHub username or organization.
        repo: Repository name.
        workflow_filename: The name of the workflow file (e.g., 'deploy.yml').
        branch: The branch to trigger the workflow on.
        github_pat: GitHub Personal Access Token with repo and workflow scopes.
        inputs: Optional dictionary of inputs to pass to the workflow.

    Returns:
        True if the API call was accepted (status 204), False otherwise.

    Raises:
        Exception on network errors or non-204 responses.
    """
    api_url = f"https://api.github.com/repos/{owner}/{repo}/actions/workflows/{workflow_filename}/dispatches"
    headers = {
        "Accept": "application/vnd.github.v3+json",
        "Authorization": f"token {github_pat}",
        "X-GitHub-Api-Version": "2022-11-28" # Good practice to specify API version
    }
    # Ensure inputs is a dictionary, even if empty or None
    payload = {
        "ref": branch,
        "inputs": inputs if inputs is not None else {}
    }

    log(f"Triggering GitHub Action: {workflow_filename} on {owner}/{repo} branch {branch}")
    log(f"API URL: {api_url}")
    # Be cautious logging payload if inputs might contain secrets
    log(f"Payload ref: {payload['ref']}") # Log ref separately

    try:
        response = requests.post(api_url, headers=headers, json=payload, timeout=30) # Add timeout

        log(f"GitHub API Response Status Code: {response.status_code}")
        # GitHub returns 204 No Content on success for dispatch events
        if response.status_code == 204:
            log("Successfully triggered GitHub Actions workflow.")
            return True
        else:
            log(f"[ERROR] Failed to trigger workflow. Status: {response.status_code}, Response: {response.text}")
            # Raise an exception with details from GitHub
            response.raise_for_status() # This will raise an HTTPError for bad statuses
            # In case raise_for_status doesn't raise for some reason (unlikely for non-2xx)
            raise Exception(f"GitHub API returned unexpected status {response.status_code}: {response.text}")

    except requests.exceptions.RequestException as e:
        log(f"[ERROR] Network error calling GitHub API: {e}")
        raise Exception(f"Network error calling GitHub API: {e}") from e
    except Exception as e:
        log(f"[ERROR] Unexpected error triggering GitHub Action: {e}")
        raise e # Re-raise other unexpected errors

