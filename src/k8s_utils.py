from datetime import datetime, timezone

from kubernetes import client, config


def _load_config():
    try:
        config.load_incluster_config()
    except config.ConfigException:
        config.load_kube_config()


def get_k8s_client() -> client.CoreV1Api:
    _load_config()
    return client.CoreV1Api()


def get_apps_client() -> client.AppsV1Api:
    _load_config()
    return client.AppsV1Api()


def format_age(creation_timestamp: datetime) -> str:
    delta = datetime.now(timezone.utc) - creation_timestamp
    days = delta.days
    if days > 0:
        return f"{days}d"
    hours = delta.seconds // 3600
    if hours > 0:
        return f"{hours}h"
    minutes = delta.seconds // 60
    return f"{minutes}m"


def pod_status(pod: client.V1Pod) -> str:
    if pod.metadata.deletion_timestamp:
        return "Terminating"
    for cs in pod.status.container_statuses or []:
        if cs.state.waiting and cs.state.waiting.reason:
            return cs.state.waiting.reason
    return pod.status.phase or "Unknown"


def total_restarts(pod: client.V1Pod) -> int:
    return sum(
        cs.restart_count for cs in (pod.status.container_statuses or [])
    )


def list_pods() -> list[dict]:
    v1 = get_k8s_client()
    pods = v1.list_pod_for_all_namespaces()
    result = []
    for pod in pods.items:
        status = pod_status(pod)
        result.append(
            {
                "name": pod.metadata.name,
                "namespace": pod.metadata.namespace,
                "status": status,
                "age": format_age(pod.metadata.creation_timestamp),
                "restarts": total_restarts(pod),
                "ready": _ready_count(pod),
            }
        )
    return result


def _ready_count(pod: client.V1Pod) -> str:
    containers = pod.status.container_statuses or []
    total = len(containers)
    ready = sum(1 for c in containers if c.ready)
    return f"{ready}/{total}"


def list_nodes() -> list[dict]:
    v1 = get_k8s_client()
    nodes = v1.list_node()
    result = []
    for node in nodes.items:
        # Get node status from conditions
        status = "Unknown"
        conditions = {}
        for cond in node.status.conditions or []:
            conditions[cond.type] = cond.status == "True"
            if cond.type == "Ready":
                status = "Ready" if cond.status == "True" else "NotReady"

        # Get k3s version from kubelet version
        version = node.status.node_info.kubelet_version if node.status.node_info else "?"

        # Get capacity info
        capacity = node.status.capacity or {}
        allocatable = node.status.allocatable or {}

        result.append({
            "name": node.metadata.name,
            "status": status,
            "version": version,
            "age": format_age(node.metadata.creation_timestamp),
            "conditions": {
                "disk_pressure": conditions.get("DiskPressure", False),
                "memory_pressure": conditions.get("MemoryPressure", False),
                "pid_pressure": conditions.get("PIDPressure", False),
            },
            "capacity": {
                "cpu": capacity.get("cpu", "?"),
                "memory": _format_memory(capacity.get("memory", "0")),
                "pods": capacity.get("pods", "?"),
            },
            "allocatable": {
                "cpu": allocatable.get("cpu", "?"),
                "memory": _format_memory(allocatable.get("memory", "0")),
                "pods": allocatable.get("pods", "?"),
            },
        })
    return result


def _format_memory(mem_str: str) -> str:
    """Convert Kubernetes memory string (e.g., '8145252Ki') to human readable."""
    if mem_str.endswith("Ki"):
        kb = int(mem_str[:-2])
        gb = kb / (1024 * 1024)
        return f"{gb:.1f} GB"
    elif mem_str.endswith("Mi"):
        mb = int(mem_str[:-2])
        gb = mb / 1024
        return f"{gb:.1f} GB"
    elif mem_str.endswith("Gi"):
        return f"{mem_str[:-2]} GB"
    return mem_str


def list_events(limit: int = 10) -> list[dict]:
    v1 = get_k8s_client()
    events = v1.list_event_for_all_namespaces()

    # Sort by last timestamp, most recent first
    sorted_events = sorted(
        events.items,
        key=lambda e: e.last_timestamp or e.event_time or e.metadata.creation_timestamp,
        reverse=True,
    )

    result = []
    for event in sorted_events[:limit]:
        timestamp = event.last_timestamp or event.event_time or event.metadata.creation_timestamp
        result.append({
            "type": event.type,  # Normal or Warning
            "reason": event.reason,
            "message": event.message,
            "namespace": event.metadata.namespace,
            "object": event.involved_object.name,
            "age": format_age(timestamp) if timestamp else "?",
            "count": event.count or 1,
        })
    return result


def list_deployments() -> list[dict]:
    apps = get_apps_client()
    deployments = apps.list_deployment_for_all_namespaces()
    result = []
    for dep in deployments.items:
        desired = dep.spec.replicas or 0
        ready = dep.status.ready_replicas or 0
        available = dep.status.available_replicas or 0
        updated = dep.status.updated_replicas or 0

        # Determine health status
        if ready == desired and available == desired:
            status = "Healthy"
        elif ready == 0:
            status = "Unavailable"
        elif ready < desired:
            status = "Degraded"
        else:
            status = "Progressing"

        result.append({
            "name": dep.metadata.name,
            "namespace": dep.metadata.namespace,
            "replicas": f"{ready}/{desired}",
            "status": status,
            "age": format_age(dep.metadata.creation_timestamp),
            "updated": updated == desired,
        })
    return result


def list_services() -> list[dict]:
    v1 = get_k8s_client()
    services = v1.list_service_for_all_namespaces()
    result = []
    for svc in services.items:
        ports = []
        for port in svc.spec.ports or []:
            port_str = f"{port.port}"
            if port.node_port:
                port_str += f":{port.node_port}"
            if port.name:
                port_str = f"{port.name}={port_str}"
            ports.append(port_str)

        result.append({
            "name": svc.metadata.name,
            "namespace": svc.metadata.namespace,
            "type": svc.spec.type,
            "cluster_ip": svc.spec.cluster_ip or "-",
            "ports": ", ".join(ports) if ports else "-",
        })
    return result


def list_namespaces() -> list[dict]:
    v1 = get_k8s_client()
    apps = get_apps_client()

    namespaces = v1.list_namespace()
    pods = v1.list_pod_for_all_namespaces()
    deployments = apps.list_deployment_for_all_namespaces()

    # Count resources per namespace
    pod_counts = {}
    running_counts = {}
    for pod in pods.items:
        ns = pod.metadata.namespace
        pod_counts[ns] = pod_counts.get(ns, 0) + 1
        if pod.status.phase == "Running":
            running_counts[ns] = running_counts.get(ns, 0) + 1

    deploy_counts = {}
    for dep in deployments.items:
        ns = dep.metadata.namespace
        deploy_counts[ns] = deploy_counts.get(ns, 0) + 1

    result = []
    for ns in namespaces.items:
        name = ns.metadata.name
        total_pods = pod_counts.get(name, 0)
        running_pods = running_counts.get(name, 0)

        result.append({
            "name": name,
            "status": ns.status.phase,
            "pods": f"{running_pods}/{total_pods}",
            "deployments": deploy_counts.get(name, 0),
            "age": format_age(ns.metadata.creation_timestamp),
        })
    return result


def list_pvcs() -> list[dict]:
    v1 = get_k8s_client()
    pvcs = v1.list_persistent_volume_claim_for_all_namespaces()
    result = []
    for pvc in pvcs.items:
        capacity = pvc.status.capacity or {}
        storage = capacity.get("storage", "-")

        result.append({
            "name": pvc.metadata.name,
            "namespace": pvc.metadata.namespace,
            "status": pvc.status.phase,
            "capacity": storage,
            "access_modes": ", ".join(pvc.spec.access_modes or []),
            "storage_class": pvc.spec.storage_class_name or "-",
            "age": format_age(pvc.metadata.creation_timestamp),
        })
    return result


def get_registry_info() -> dict:
    """Fetch images, tags, and sizes from the in-cluster registry."""
    import os
    import urllib.request
    import json

    registry_host = os.environ.get("REGISTRY", "docker-registry.operations:5000")
    base_url = f"http://{registry_host}"

    def fetch_json(path: str, headers: dict | None = None) -> dict | None:
        req = urllib.request.Request(f"{base_url}{path}", headers=headers or {})
        try:
            with urllib.request.urlopen(req, timeout=5) as resp:
                return json.loads(resp.read())
        except Exception:
            return None

    def get_manifest_size(repo: str, tag: str) -> int | None:
        headers = {"Accept": "application/vnd.docker.distribution.manifest.v2+json"}
        manifest = fetch_json(f"/v2/{repo}/manifests/{tag}", headers)
        if not manifest:
            return None
        size = manifest.get("config", {}).get("size", 0)
        for layer in manifest.get("layers", []):
            size += layer.get("size", 0)
        return size

    def format_size(size_bytes: int | None) -> str:
        if size_bytes is None:
            return "?"
        if size_bytes < 1024:
            return f"{size_bytes} B"
        elif size_bytes < 1024 * 1024:
            return f"{size_bytes / 1024:.1f} KB"
        elif size_bytes < 1024 * 1024 * 1024:
            return f"{size_bytes / (1024 * 1024):.1f} MB"
        else:
            return f"{size_bytes / (1024 * 1024 * 1024):.2f} GB"

    catalog = fetch_json("/v2/_catalog")
    if catalog is None:
        return {"status": "offline", "images": []}

    images = []
    for repo in catalog.get("repositories", []):
        tags_data = fetch_json(f"/v2/{repo}/tags/list")
        tags = tags_data.get("tags", []) if tags_data else []

        tag_info = []
        for tag in tags:
            size = get_manifest_size(repo, tag)
            tag_info.append({"name": tag, "size": format_size(size)})

        images.append({"name": repo, "tags": tag_info})

    return {"status": "online", "images": images}


def get_tunnel_status() -> dict:
    """Fetch cloudflared tunnel status from metrics endpoint."""
    import os
    import urllib.request
    import re

    # Get metrics URL - try env var first, then discover node IP
    metrics_url = os.environ.get("CLOUDFLARED_METRICS_URL")

    if not metrics_url:
        # Discover node IP from k8s API
        try:
            v1 = get_k8s_client()
            nodes = v1.list_node()
            if nodes.items:
                for addr in nodes.items[0].status.addresses or []:
                    if addr.type == "InternalIP":
                        metrics_url = f"http://{addr.address}:2000"
                        break
        except Exception:
            pass

    if not metrics_url:
        return {"status": "unknown", "message": "Could not determine metrics URL"}

    # Check /ready endpoint
    try:
        req = urllib.request.Request(f"{metrics_url}/ready", method="GET")
        with urllib.request.urlopen(req, timeout=3) as resp:
            ready = resp.status == 200
    except Exception:
        return {"status": "offline", "message": "Tunnel not responding"}

    # Fetch /metrics for detailed stats
    metrics = {
        "status": "connected" if ready else "disconnected",
        "total_requests": 0,
        "requests_by_code": {},
        "errors": 0,
    }

    try:
        with urllib.request.urlopen(f"{metrics_url}/metrics", timeout=3) as resp:
            content = resp.read().decode("utf-8")

        # Parse Prometheus metrics
        for line in content.split("\n"):
            if line.startswith("#"):
                continue

            # Total requests
            if "cloudflared_tunnel_total_requests" in line and "{" not in line:
                match = re.search(r"(\d+(?:\.\d+)?)", line.split()[-1] if line.split() else "0")
                if match:
                    metrics["total_requests"] = int(float(match.group(1)))

            # Response codes
            if "cloudflared_tunnel_response_by_code" in line:
                code_match = re.search(r'status_code="(\d+)"', line)
                count_match = re.search(r"}\s+(\d+(?:\.\d+)?)", line)
                if code_match and count_match:
                    code = code_match.group(1)
                    count = int(float(count_match.group(1)))
                    metrics["requests_by_code"][code] = count

            # Errors
            if "cloudflared_tunnel_request_errors" in line and "{" not in line:
                match = re.search(r"(\d+(?:\.\d+)?)", line.split()[-1] if line.split() else "0")
                if match:
                    metrics["errors"] = int(float(match.group(1)))

    except Exception:
        pass  # Metrics parsing is optional, /ready is enough

    return metrics
