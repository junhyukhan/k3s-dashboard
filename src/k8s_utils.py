from datetime import datetime, timezone

from kubernetes import client, config


def get_k8s_client() -> client.CoreV1Api:
    try:
        config.load_incluster_config()
    except config.ConfigException:
        config.load_kube_config()
    return client.CoreV1Api()


def pod_age(creation_timestamp: datetime) -> str:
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
                "age": pod_age(pod.metadata.creation_timestamp),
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
