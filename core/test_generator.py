from langchain_core.prompts import PromptTemplate
from langchain_ollama import ChatOllama  # <-- Use new package
from langchain_openai import ChatOpenAI
import ast
import json
import os
from core.utils import log

# --- CONFIG ---
# Ensure your OPENAI_API_KEY is set as an environment variable (optional fallback)
# ---

def get_llm():
    """ Tries Ollama first, falls back to OpenAI if available. """
    try:
        # Check if Ollama server is reachable (simple check)
        import requests
        requests.get("http://localhost:11434", timeout=1)

        log("Using local Ollama (codellama) for test generation.")
        # Ensure model="codellama" is used here
        return ChatOllama(model="codellama", temperature=0)
    except Exception as e:
        log(f"Ollama connection failed ({e}). Checking for OpenAI fallback.")
        if os.getenv("OPENAI_API_KEY"):
            log("Using OpenAI (gpt-4o) as fallback.")
            return ChatOpenAI(model_name='gpt-4o', temperature=0)
        else:
            log("Ollama not running and OPENAI_API_KEY not set. Cannot generate tests.")
            raise ConnectionError("No valid LLM available (Ollama connection failed and OpenAI key not found).")


def generate_api_test(endpoint_details: dict):
    """
    Generates a single pytest function for a specific API endpoint using the best available LLM.
    """
    try:
        llm = get_llm() # Get Ollama or OpenAI

        template = """
        You are an expert Python developer specializing in testing FastAPI applications.
        Write ONLY the Python code for a single pytest function to test the specified endpoint.

        **CRITICAL INSTRUCTIONS:**
        1. Function Signature: MUST be `def test_{method}_{sanitized_path}(client):`. Include the `client` fixture.
        2. Use `client`: Make the request using the `client` variable (e.g., `client.get(...)`).
        3. Path Parameters: If the path contains parameters like `{{some_id}}`, REPLACE the placeholder with a realistic, VALID example value in the URL string (e.g., `"/items/123"` for `"/items/{{item_id}}"`, or `"/check_prime/7"` for `"/check_prime/{{number}}"`). Use simple integers like 1, 7, 123 for integer parameters.
        4. Request Body: If a `requestBody` schema is defined in the details below, create a VALID JSON payload dictionary that STRICTLY follows the schema's required fields and types. Assign it to a variable (e.g., `payload = {{...}}`) and pass it using `json=payload`. If no `requestBody` is defined, DO NOT send a JSON payload.
        5. Status Code: Assert the MOST LIKELY successful HTTP status code based on the method (e.g., 200 for GET, 201 for POST creating a resource, 200 or 204 for others). Use the details below to guide you.
        6. Keep Assertions Simple: ONLY assert the status code. Do NOT add extra assertions about the response body content.
        7. NO EXTRA CODE: Output ONLY the raw Python code for the function. No comments, no imports, no setup, no ```python ... ```.

        **Endpoint Details:**
        - Path: `{path}`
        - Method: `{method}`
        - Full OpenAPI Details:
        ```json
        {details}
        ```

        Your generated pytest function code:
        """

        # Sanitize path for a valid Python function name
        sanitized_path = endpoint_details['path'].replace('/', '_').replace('{', '').replace('}', '').replace('-', '_').strip('_')
        if not sanitized_path:
            sanitized_path = "root" # Handle root path "/"

        prompt = PromptTemplate(
            input_variables=["path", "method", "details", "sanitized_path"],
            template=template
        )

        chain = prompt | llm

        response = chain.invoke({
            "path": endpoint_details['path'],
            "method": endpoint_details['method'].lower(),
            "details": json.dumps(endpoint_details, indent=2),
            "sanitized_path": f"{endpoint_details['method'].lower()}_{sanitized_path}"
        })

        # --- Cleanup AI Response ---
        generated_code = sanitize_generated_test_code(response.content)
        # --- End Cleanup ---

        log(f"Generated test for {endpoint_details['method']} {endpoint_details['path']}")
        log(f"--- Generated Code Start ---\n{generated_code}\n--- Generated Code End ---")

        return generated_code

    except Exception as e:
        log(f"[ERROR] LLM test generation failed: {e}")
        # Add more specific error handling if needed
        if "OPENAI_API_KEY" in str(e):
             log("Check if your OPENAI_API_KEY is valid and has funds.")
        elif "Connection refused" in str(e) or "Ollama" in str(e):
             log("Is the Ollama application running?")
        return None


def sanitize_generated_test_code(raw_content: str) -> str:
    """Normalize LLM output and keep only syntactically valid Python test code."""
    if not raw_content:
        return ""

    cleaned = raw_content.replace("```python", "").replace("```", "").strip()
    lines = cleaned.splitlines()

    # Start from the first pytest function line if the model prepends explanation text.
    start_idx = 0
    for i, line in enumerate(lines):
        if line.strip().startswith("def test_"):
            start_idx = i
            break

    candidate_lines = lines[start_idx:]

    # Remove obvious prose lines that can appear after the generated function.
    filtered = []
    for line in candidate_lines:
        stripped = line.strip()
        if not filtered:
            filtered.append(line)
            continue

        is_top_level = line == line.lstrip()
        allowed_top_level = (
            stripped.startswith("def ")
            or stripped.startswith("@")
            or stripped.startswith("import ")
            or stripped.startswith("from ")
            or stripped == ""
        )

        # Once function body exists, a random top-level sentence is almost certainly prose.
        if is_top_level and not allowed_top_level and filtered:
            break

        filtered.append(line)

    # Ensure the result is valid Python by trimming trailing invalid lines if needed.
    while filtered:
        candidate = "\n".join(filtered).strip()
        try:
            ast.parse(candidate)
            return candidate
        except SyntaxError:
            filtered.pop()

    return ""

def get_expected_success_code(method: str, responses: dict) -> int:
    """ Determines the most likely success status code. """
    success_codes = [int(code) for code in responses.keys() if code.startswith('2')]
    if success_codes:
        return min(success_codes) # Prefer 200, 201, 204 etc.
    # Fallback based on method
    if method.upper() == 'POST':
        return 201 # Often 'Created'
    elif method.upper() == 'DELETE':
        return 204 # Often 'No Content'
    return 200 # Default to 'OK'

