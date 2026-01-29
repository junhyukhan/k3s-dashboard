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
    """Fetch catalog from the in-cluster registry."""
    import urllib.request
    import json

    try:
        with urllib.request.urlopen(
            "http://docker-registry.operations:5000/v2/_catalog", timeout=3
        ) as resp:
            data = json.loads(resp.read())
        repositories = data.get("repositories", [])
        return {"status": "online", "repositories": repositories}
    except Exception:
        return {"status": "offline", "repositories": []}
