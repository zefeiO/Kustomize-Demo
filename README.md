# kind-demo: FastAPI + Bitnami Redis (Sentinel) via Kustomize

This demo deploys a minimal FastAPI app that reads/writes keys in Redis using **Sentinel**. Redis is installed via the **Bitnami Redis Helm chart**, rendered and applied through **Kustomize** with `--enable-helm`.

## Prereqs

- Docker Desktop running
- `kind`, `kubectl`, `kustomize`, `helm`

## Build and load the app image

```bash
cd /Users/jamesou/Desktop/Projects/kind-demo

# Build the app image
docker build -t kind-demo-app:latest app

# Load into kind
kind load docker-image kind-demo-app:latest --name kind-demo
```

## Deploy with Kustomize + Helm

```bash
kubectl config use-context kind-kind-demo

kustomize build k8s --enable-helm | kubectl apply -f -
```

This is safe to run repeatedly. Kubernetes will only update Redis resources if the rendered manifests changed.

## Change the service suffix

```bash
# edit the suffix in k8s/app-suffix-transformer.yaml
rg -n "value: demo-app-" k8s/app-suffix-transformer.yaml
# change demo-app-svc-a to demo-app-svc-b (or any suffix you want)

kustomize build k8s --enable-helm | kubectl apply -f -
```

Notes:

- Redis uses a **static name** (`fullnameOverride: redis`), so the Sentinel service is always `redis-sentinel` in the `kind-demo` namespace.
- If the Redis chart version fails to resolve, update `k8s/kustomization.yaml` to a version that exists in the Bitnami repo.

## Test the app

```bash
kubectl -n kind-demo port-forward svc/demo-app-svc-a 8080:80
```

In another terminal:

```bash
curl -X POST http://localhost:8080/set -H 'content-type: application/json' \
  -d '{"key":"hello","value":"world"}'

curl http://localhost:8080/get/hello
```

## Files

- `app/main.py`: FastAPI app using Redis Sentinel
- `app/Dockerfile`: container image
- `k8s/kustomization.yaml`: Redis Helm chart integration + app resources
- `k8s/app-suffix-transformer.yaml`: app-only suffix transformer (does not touch Redis)
- `k8s/redis-values.yaml`: enables Sentinel and fixes the Redis name
