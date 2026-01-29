# CLAUDE.md

This file provides guidance to Claude Code (claude.ai/code) when working with code in this repository.

## Project Overview

A lightweight k3s dashboard using a hypermedia-first stack: **FastAPI** backend, **HTMX** for dynamic UI, and **Tailwind CSS** for styling. The dashboard authenticates with the k3s API Server using a ServiceAccount and renders HTML fragments for HTMX swaps.

## Development Commands

```bash
# Install dependencies (using uv)
uv sync

# Run development server
make dev

# Build for amd64 and push to homelab registry (requires Tailscale)
make push

# Build, push, and restart the deployment
make deploy
```

### Prerequisites
- Tailscale connected to reach the k3s node
- `~/.kube/.k3s-config` with the k3s kubeconfig (see homelab README)
- `.env` file with `REGISTRY=<tailscale-ip>:30500` (copy from `.env.copy`)
- kubectl context set to k3s: `kubectl config use-context homeserver`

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

Deployment manifests live in the separate `homelab` repository under `observability/k3s-dashboard/`, following the Kustomize pattern:

```
homelab/observability/
├── kustomization.yaml          # namespace: observability
└── k3s-dashboard/
    ├── kustomization.yaml      # lists resources
    ├── deployment.yaml         # image: localhost:30500/k3s-dashboard
    ├── service.yaml            # NodePort on 30800
    └── rbac.yaml               # dash-sa ServiceAccount + view ClusterRoleBinding
```

### First-time deploy
```bash
kubectl create namespace observability
kubectl apply -k ~/dev/github/homelab/observability/
```

### Subsequent deploys (code changes only)
```bash
make deploy    # builds amd64 image, pushes to registry, restarts deployment
```

### Access
- **Tailscale**: `http://<tailscale-ip>:30800`
- **Cloudflare Tunnel**: configured in Zero Trust dashboard, target `http://localhost:30800`
- **Port-forward** (fallback): `kubectl port-forward -n observability svc/k3s-dashboard 8000:8000`

### Debugging
```bash
kubectl get pods -n observability
kubectl logs -n observability deployment/k3s-dashboard
kubectl describe pod -n observability <pod-name>
```

## Key Metrics
Dashboard prioritizes: tunnel health (cloudflared status), registry storage usage, and pod age.
