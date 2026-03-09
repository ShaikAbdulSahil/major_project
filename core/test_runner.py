import subprocess, os, json
from core.utils import log
import time # <-- Import the time module

def run_tests(repo_path):
    # --- FIX: Use absolute path for robustness ---
    absolute_repo_path = os.path.abspath(repo_path)
    result_file = os.path.join(absolute_repo_path, "test_results.json")
    # --- END OF FIX ---
    
    # Ensure the previous report is removed if it exists
    if os.path.exists(result_file):
        os.remove(result_file)
        
    log(f"Running pytest in {absolute_repo_path}") # Log the absolute path
    process = subprocess.run(
        # Use the absolute path for the report file argument too
        ["pytest", "--json-report", f"--json-report-file={result_file}"], 
        cwd=absolute_repo_path, # Run pytest from the absolute path
        capture_output=True,
        text=True # Ensure output is decoded as text
    )

    # Log stdout and stderr regardless of outcome for debugging
    stdout_log = process.stdout.strip()
    stderr_log = process.stderr.strip()
    if stdout_log:
        log(f"Pytest stdout:\n{stdout_log}")
    if stderr_log:
        log(f"Pytest stderr:\n{stderr_log}")

    # --- FIX: Increase delay slightly ---
    time.sleep(0.3) # Wait 300 milliseconds
    # --- END OF FIX ---

    # Try parsing the report FIRST
    data = None
    parse_error = None
    # Check existence using the absolute path
    if os.path.exists(result_file):
        try:
            # Open using the absolute path
            with open(result_file) as f:
                data = json.load(f)
            log("Successfully parsed test_results.json.")
        except json.JSONDecodeError as e:
            parse_error = f"Pytest generated invalid JSON report: {e}"
            log(f"[ERROR] {parse_error}")
        except Exception as e: # Catch other potential file reading errors
            parse_error = f"Error reading test_results.json: {e}"
            log(f"[ERROR] {parse_error}")
    else:
        # Report file genuinely doesn't exist
        parse_error = "Pytest failed to generate report file."
        log(f"[ERROR] {parse_error} (Checked path: {result_file})") # Log the path checked

    # If parsing failed OR the file didn't exist, report the error using captured output
    if data is None:
        error_output = stderr_log or stdout_log or "No output captured"
        # Include the path in the error message for clarity
        final_error_message = f"{parse_error} at path '{result_file}'. Captured output: {error_output}"
        log(f"[FAILURE] Reporting failure: {final_error_message}")
        return {"all_passed": False, "failed_tests": [final_error_message]}

    # If parsing succeeded, use the report data as the source of truth
    summary = data.get('summary', {})
    total_tests = summary.get('total', 0)
    
    if total_tests == 0:
         if process.returncode != 0:
             error_output = stderr_log or stdout_log or "No output captured"
             log(f"[WARN] No tests were run, but pytest exited with error. Captured output: {error_output}")
             return {"all_passed": False, "failed_tests": [f"Pytest collected 0 tests and failed. Captured output: {error_output}"]}
         else:
             log("[WARN] No tests were collected or run by pytest, but pytest exited cleanly.")
             return {"all_passed": True, "failed_tests": []}

    passed_tests = summary.get('passed', 0)
    all_passed = (passed_tests == total_tests)
    
    failed_tests_list = [
        f"{test.get('nodeid', 'Unknown Test')}: {test.get('outcome', 'Unknown Outcome').upper()} - {test.get('longrepr', {}).get('reprcrash', {}).get('message', 'No message')}"
        for test in data.get('tests', []) 
        if test.get('outcome') == 'failed'
    ]

    if not all_passed and stderr_log:
         failed_tests_list.append(f"Pytest stderr captured during failed run: {stderr_log}")
         
    log(f"Test summary from JSON: {summary}")
        
    return {"all_passed": all_passed, "failed_tests": failed_tests_list}

