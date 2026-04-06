from fastapi import FastAPI
from api.endpoints import router as api_router
from dotenv import load_dotenv
from fastapi.responses import FileResponse
from fastapi.staticfiles import StaticFiles

# Load all environment variables from .env file
# This must be done *before* other modules are imported
load_dotenv()

app = FastAPI(title="Autonomous AI Testing & Deployment Agent")
app.mount("/ui-static", StaticFiles(directory="ui"), name="ui_static")

# Include the routes from the router, prefixing them with /api
# This makes them appear in the main /docs
app.include_router(api_router, prefix="/api")

@app.get("/")
def read_root():
    return {"message": "Agent is running. Go to /docs to see API."}


@app.get("/ui")
def read_ui():
    return FileResponse("ui/index.html")