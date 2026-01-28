This document outlines the complete architecture and implementation plan for building a custom, lightweight k3s dashboard using a "Hypermedia-first" stack (**FastAPI**, **HTMX**, and **Tailwind CSS**).

---

## 1. System Architecture

The system follows a separation between **Infrastructure** (The Stage) and **Application** (The Actor).

* **Repository A (`homelab`):** Static YAML manifests, cluster configuration, and Secret management.
* **Repository B (`k3s-dashboard`):** Application source code, `uv` environment, and container logic.

### The Data Flow

1. **Browser:** Requests the dashboard via a **Cloudflare Tunnel**.
2. **FastAPI Pod:** Authenticates with the **k3s API Server** using a local `ServiceAccount`.
3. **HTMX Logic:** The backend fetches raw Kubernetes data, renders it into **HTML Fragments**, and sends it back to the browser for instant swapping.

---

## 2. Development Workflow

To maintain a clean homelab, the deployment cycle uses your local Docker registry as the bridge.

| Phase | Action | Tooling |
| --- | --- | --- |
| **Develop** | Write logic/templates in Neovim | Python + `uv` |
| **Build** | Package the app into a container | Docker / BuildKit |
| **Push** | Upload to local registry | `docker push localhost:5000/...` |
| **Deploy** | Apply YAMLs from `homelab` repo | `kubectl apply -f ...` |

---

## 3. Project Structure (`k3s-dashboard` Repo)

Using `uv` ensures reproducible builds and fast dependency resolution.

```text
k3s-dashboard/
├── pyproject.toml      # Dependency management via uv
├── Dockerfile          # Multi-stage production build
├── src/
│   ├── main.py         # FastAPI routes and HTMX logic
│   └── k8s_utils.py    # Logic for interacting with v1.CoreV1Api
├── templates/
│   ├── base.html       # The "Shadcn-style" shell
│   └── partials/       # HTML fragments for HTMX swaps
│       ├── pods.html   # Live pod status cards
│       └── registry.html # Docker registry stats

```

---

## 4. Implementation Details

### The Backend: FastAPI + Kubernetes

The backend calculates resource pressure using the following logic for memory utilization:

```python
# src/main.py snippet
from fastapi import FastAPI, Request
from fastapi.templating import Jinja2Templates
from kubernetes import client, config

app = FastAPI()
templates = Jinja2Templates(directory="templates")

# Try cluster config first, fallback to local kubeconfig for dev
try:
    config.load_incluster_config()
except:
    config.load_kube_config()

v1 = client.CoreV1Api()

@app.get("/pods")
async def pod_list(request: Request):
    pods = v1.list_pod_for_all_namespaces().items
    return templates.TemplateResponse("partials/pods.html", {"request": request, "pods": pods})

```

### The Frontend: HTMX + Tailwind

To achieve the **shadcn** aesthetic, use Tailwind's utility classes. HTMX manages the "Live" feel via polling.

```html
<div class="p-6 bg-slate-50 min-h-screen">
    <h1 class="text-xl font-semibold mb-4">Cluster Overview</h1>
    
    <div hx-get="/pods" 
         hx-trigger="load, every 10s" 
         hx-swap="innerHTML" 
         class="grid grid-cols-1 md:grid-cols-2 lg:grid-cols-3 gap-4">
        <p>Loading cluster data...</p>
    </div>
</div>

```

---

## 5. Deployment manifests (`homelab` Repo)

To allow the dashboard to read cluster data, you must define **Role-Based Access Control (RBAC)**.

### RBAC Configuration

```yaml
apiVersion: v1
kind: ServiceAccount
metadata:
  name: dash-sa
---
apiVersion: rbac.authorization.k8s.io/v1
kind: ClusterRoleBinding
metadata:
  name: dash-read-only
subjects:
- kind: ServiceAccount
  name: dash-sa
  namespace: default
roleRef:
  kind: ClusterRole
  name: view  # Default k8s role for read-only access
  apiGroup: rbac.authorization.k8s.io

```

### Deployment Strategy

The deployment should point to your local registry.

```yaml
apiVersion: apps/v1
kind: Deployment
metadata:
  name: k3s-dashboard
spec:
  template:
    spec:
      serviceAccountName: dash-sa
      containers:
      - name: app
        image: <REGISTRY_IP>:5000/k3s-dashboard:latest
        ports:
        - containerPort: 8000

```

---

## 6. Key Metrics to Monitor

For a homelab, generic dashboards often miss the most relevant data. This custom build should prioritize:

1. **Tunnel Health:** Verify the `cloudflared` pod is not in a `CrashLoopBackOff`.
2. **Registry Storage:** Use the Docker Registry API to show disk usage on the Debian host.
3. **Pod Age:** Useful for identifying "ghost" pods that haven't been updated in months.

---

> [!IMPORTANT]
> **Next Step:** I have updated your task list with **"Initialize k3s-dashboard repository"** and **"Configure RBAC for Dashboard ServiceAccount."** >
> Would you like me to generate the **Dockerfile** specifically optimized for **uv** and **FastAPI** to get your build process started?