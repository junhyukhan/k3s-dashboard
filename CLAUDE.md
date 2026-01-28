# CLAUDE.md

This file provides guidance to Claude Code (claude.ai/code) when working with code in this repository.

## Project Overview

A lightweight k3s dashboard using a hypermedia-first stack: **FastAPI** backend, **HTMX** for dynamic UI, and **Tailwind CSS** for styling. The dashboard authenticates with the k3s API Server using a ServiceAccount and renders HTML fragments for HTMX swaps.

## Development Commands

```bash
# Install dependencies (using uv)
uv sync

# Run development server
uv run uvicorn src.main:app --reload --host 0.0.0.0 --port 8000

# Build and push to local registry
docker build -t localhost:5000/k3s-dashboard:latest .
docker push localhost:5000/k3s-dashboard:latest
```

## Architecture

### Data Flow
1. Browser requests dashboard via Cloudflare Tunnel
2. FastAPI pod authenticates with k3s API Server using local ServiceAccount
3. Backend fetches Kubernetes data, renders HTML fragments, returns to browser for HTMX swapping

### Project Structure
- `src/main.py` - FastAPI routes and HTMX logic
- `src/k8s_utils.py` - Kubernetes API interactions (CoreV1Api)
- `templates/base.html` - Main HTML shell with Tailwind styling
- `templates/partials/` - HTML fragments for HTMX swaps (pods.html, registry.html)

### Kubernetes Configuration
- Uses in-cluster config when deployed, falls back to local kubeconfig for development
- Requires `dash-sa` ServiceAccount with `view` ClusterRole for read-only cluster access

## Deployment

Deployment manifests live in the separate `homelab` repository under `operations/k3s-dashboard/`, following the Kustomize pattern:

```
homelab/operations/k3s-dashboard/
├── kustomization.yaml   # namespace: operations, lists resources
├── deployment.yaml      # references localhost:5000/k3s-dashboard image
├── service.yaml         # ClusterIP service on port 8000
└── rbac.yaml            # ServiceAccount + ClusterRoleBinding (view role)
```

Deploy with:
```bash
kubectl apply -k ../homelab/operations/k3s-dashboard/
```

## Key Metrics
Dashboard prioritizes: tunnel health (cloudflared status), registry storage usage, and pod age.
