from datetime import datetime, timezone

from kubernetes import client, config


def get_k8s_client() -> client.CoreV1Api:
    try:
        config.load_incluster_config()
    except config.ConfigException:
        config.load_kube_config()
    return client.CoreV1Api()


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
