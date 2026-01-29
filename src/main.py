from pathlib import Path

from fastapi import FastAPI, Request
from fastapi.responses import HTMLResponse
from fastapi.templating import Jinja2Templates

from . import k8s_utils

app = FastAPI(title="k3s Dashboard")
templates = Jinja2Templates(directory=Path(__file__).resolve().parent.parent / "templates")


@app.get("/", response_class=HTMLResponse)
async def dashboard(request: Request):
    return templates.TemplateResponse(request, "base.html")


@app.get("/pods", response_class=HTMLResponse)
async def pods(request: Request):
    pod_list = k8s_utils.list_pods()
    return templates.TemplateResponse(request, "partials/pods.html", {"pods": pod_list})


@app.get("/registry", response_class=HTMLResponse)
async def registry(request: Request):
    info = k8s_utils.get_registry_info()
    return templates.TemplateResponse(request, "partials/registry.html", {"registry": info})
