import subprocess, os, shutil

def clone_repo(repo_url: str, workspace: str):
    repo_name = repo_url.split('/')[-1].replace('.git', '')
    repo_path = os.path.join(workspace, repo_name)

    if os.path.exists(repo_path):
        shutil.rmtree(repo_path)

    result = subprocess.run(["git", "clone", repo_url, repo_path], capture_output=True, text=True)
    if result.returncode != 0:
        raise Exception(f"Git clone failed: {result.stderr}")

    return repo_path, repo_name
