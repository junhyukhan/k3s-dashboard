include .env
export REGISTRY
export CLOUDFLARED_METRICS_URL

IMAGE = $(REGISTRY)/k3s-dashboard:latest

push:
	docker buildx build --platform linux/amd64 -t $(IMAGE) --push .

deploy: push
	kubectl rollout restart deployment k3s-dashboard -n observability

dev:
	uv run uvicorn src.main:app --reload --host 0.0.0.0 --port 8000
