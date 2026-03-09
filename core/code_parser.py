import json
from importlib import import_module, reload
import sys
import os
from core.utils import log
# Import FastAPI and the utility function
from fastapi import FastAPI
from fastapi.openapi.utils import get_openapi

def parse_fastapi_app(repo_path: str, app_instance_str: str):
    """
    Dynamically loads a FastAPI app and extracts its OpenAPI schema
    using fastapi.openapi.utils.get_openapi to avoid route pollution.
    """
    log(f"Parsing FastAPI app: {app_instance_str} in {repo_path}")
    
    # Temporarily add the repo path to Python's path to allow importing
    if repo_path not in sys.path:
        sys.path.insert(0, repo_path)
    
    app_object = None
    try:
        module_name, app_name = app_instance_str.split(':')
        
        # Ensure fresh import if module was already loaded
        if module_name in sys.modules:
            module = import_module(module_name)
            module = reload(module) # Force reload
        else:
            module = import_module(module_name)
            
        # Get the target app object
        app_object = getattr(module, app_name)
        
        # --- FIX: Use get_openapi directly on the app object ---
        # This avoids using TestClient which might pick up other routes
        if isinstance(app_object, FastAPI):
             schema = get_openapi(
                 title=app_object.title,
                 version=app_object.version,
                 openapi_version=app_object.openapi_version,
                 description=app_object.description,
                 routes=app_object.routes, # Pass only the routes of the target app
             )
             log("Successfully generated OpenAPI schema using get_openapi.")
        else:
             # Fallback or raise error if it's not a FastAPI instance
             log(f"[ERROR] Loaded object '{app_name}' is not a FastAPI instance.")
             return []
        # --- END OF FIX ---
        
    except (ModuleNotFoundError, AttributeError, ValueError, Exception) as e:
        log(f"[ERROR] Error loading FastAPI app or generating schema: {e}")
        import traceback
        log(traceback.format_exc())
        return []
    finally:
        # Clean up the path
        if repo_path in sys.path:
            sys.path.remove(repo_path)

    # Extract relevant details for the test generator
    endpoints = []
    for path, methods in schema.get('paths', {}).items():
        # Skip FastAPI's own internal/docs paths
        if path in ["/openapi.json", "/docs", "/docs/oauth2-redirect", "/redoc"]:
            continue
            
        for method, details in methods.items():
            # Ensure details is a dictionary before accessing keys
            if isinstance(details, dict):
                 endpoints.append({
                     "path": path,
                     "method": method.upper(),
                     "summary": details.get('summary', ''),
                     "requestBody": details.get('requestBody', {}),
                     "responses": details.get('responses', {})
                 })
            else:
                 log(f"[WARN] Unexpected format for endpoint details at {method.upper()} {path}. Skipping.")

    log(f"Found {len(endpoints)} relevant endpoints in the target app schema.")
    return endpoints

