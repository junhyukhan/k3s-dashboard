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


@app.get("/nodes", response_class=HTMLResponse)
async def nodes(request: Request):
    node_list = k8s_utils.list_nodes()
    return templates.TemplateResponse(request, "partials/nodes.html", {"nodes": node_list})


@app.get("/events", response_class=HTMLResponse)
async def events(request: Request):
    event_list = k8s_utils.list_events()
    return templates.TemplateResponse(request, "partials/events.html", {"events": event_list})


@app.get("/deployments", response_class=HTMLResponse)
async def deployments(request: Request):
    deploy_list = k8s_utils.list_deployments()
    return templates.TemplateResponse(request, "partials/deployments.html", {"deployments": deploy_list})


@app.get("/services", response_class=HTMLResponse)
async def services(request: Request):
    svc_list = k8s_utils.list_services()
    return templates.TemplateResponse(request, "partials/services.html", {"services": svc_list})


@app.get("/namespaces", response_class=HTMLResponse)
async def namespaces(request: Request):
    ns_list = k8s_utils.list_namespaces()
    return templates.TemplateResponse(request, "partials/namespaces.html", {"namespaces": ns_list})


@app.get("/pvcs", response_class=HTMLResponse)
async def pvcs(request: Request):
    pvc_list = k8s_utils.list_pvcs()
    return templates.TemplateResponse(request, "partials/pvcs.html", {"pvcs": pvc_list})


@app.get("/tunnel", response_class=HTMLResponse)
async def tunnel(request: Request):
    tunnel_info = k8s_utils.get_tunnel_status()
    return templates.TemplateResponse(request, "partials/tunnel.html", {"tunnel": tunnel_info})


@app.get("/summary", response_class=HTMLResponse)
async def summary(request: Request):
    stats = k8s_utils.get_summary_stats()
    return templates.TemplateResponse(request, "partials/summary.html", {"stats": stats})
