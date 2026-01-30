# k3s-dashboard

A lightweight Kubernetes dashboard for my homelab k3s cluster. Built with FastAPI + HTMX + Tailwind CSS.

## Features

- **Cluster overview**: Nodes, namespaces, deployments, pods, services, PVCs
- **Cloudflare Tunnel status**: Connection health and request metrics
- **Registry browser**: Images, tags, and sizes from the private registry
- **Event feed**: Recent cluster events with warning highlighting
- **Auto-refresh**: HTMX-powered live updates every 10-30s
- **Namespace filtering**: Hides system namespaces (kube-system, etc.)

## Quick Start

### Prerequisites

- [uv](https://github.com/astral-sh/uv) for Python package management
- [Tailscale](https://tailscale.com/) connected to reach the k3s node
- kubectl configured with k3s context

### Setup

```bash
# Clone and install dependencies
git clone <repo-url>
cd k3s-dashboard
uv sync

# Configure environment
cp .env.copy .env
# Edit .env with your Tailscale IP

# Run locally
make dev
# Open http://localhost:8000
```

## Commands

| Command | Description |
|---------|-------------|
| `make dev` | Run local dev server with hot reload |
| `make push` | Build amd64 image and push to registry |
| `make deploy` | Push + restart deployment in cluster |

## Deploying to k3s

Manifests live in the [homelab](https://github.com/junhyukhan/homelab) repo under `observability/k3s-dashboard/`.

```bash
# First time
kubectl create namespace observability
kubectl apply -k ~/dev/github/homelab/observability/

# After code changes
make deploy
```

## Access

| Method | URL |
|--------|-----|
| Tailscale | `http://<tailscale-ip>:30800` |
| Cloudflare Tunnel | Configure in Zero Trust dashboard |
| Port-forward | `kubectl port-forward -n observability svc/k3s-dashboard 8000:8000` |

## Debugging

```bash
# Check pod status
kubectl get pods -n observability

# View logs
kubectl logs -n observability deployment/k3s-dashboard

# Describe pod for events
kubectl describe pod -n observability -l app=k3s-dashboard

# Restart deployment
kubectl rollout restart deployment k3s-dashboard -n observability
```

## Architecture

```
Browser → Cloudflare Tunnel → k3s-dashboard pod → k8s API Server
                                    ↓
                              HTML fragments (HTMX)
```

- **Backend**: FastAPI with Jinja2 templates
- **Frontend**: HTMX for dynamic updates, Tailwind CSS (CDN)
- **Auth**: ServiceAccount with read-only cluster permissions
