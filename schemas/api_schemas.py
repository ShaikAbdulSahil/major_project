from pydantic import BaseModel, Field, HttpUrl
from typing import Optional, Dict

class RepoAnalyze(BaseModel):
    repo_url: HttpUrl
    app_instance: str = Field(
        default="main:app",
        description="The import string for the FastAPI app, e.g., 'main:app' or 'app.api:app'"
    )

# --- NEW: Schema for GitHub Actions Deployment ---
class GitHubActionsDeployRequest(BaseModel):
    repo_name: str = Field(..., description="The repository folder name in workspace (e.g., 'test_api')")
    target_owner: str = Field(..., description="GitHub username or org owning the target repo (e.g., 'ShaikAbdulSahil')")
    target_repo: str = Field(..., description="Name of the target repo on GitHub (e.g., 'test_api')")
    workflow_filename: str = Field(default="deploy.yml", description="Filename of the workflow in .github/workflows/ (e.g., 'deploy.yml')")
    branch: str = Field(default="main", description="Branch to trigger the workflow on")
    # Optional: Inputs to pass to the workflow_dispatch event
    workflow_inputs: Optional[Dict[str, str]] = Field(default=None, description="Optional key-value pairs to pass as inputs to the workflow")

