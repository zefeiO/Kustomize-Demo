import json
import os
import shutil
import subprocess
import sys
import tempfile


SERVICE_SUFFIXES = ("-itest-a", "-itest-b")


def _cmd_ok(args, *, capture_output=True, input_text=None, workdir=None):
    try:
        return subprocess.run(
            args,
            check=True,
            text=True,
            input=input_text,
            capture_output=capture_output,
            cwd=workdir,
        )
    except subprocess.CalledProcessError as exc:
        stdout = exc.stdout or ""
        stderr = exc.stderr or ""
        msg = [
            f"command failed: {' '.join(args)}",
        ]
        if stdout.strip():
            msg.append(f"stdout:\n{stdout}")
        if stderr.strip():
            msg.append(f"stderr:\n{stderr}")
        raise RuntimeError("\n".join(msg)) from exc


def _skip_if_missing_tools():
    missing = [tool for tool in ("kubectl", "kustomize") if not shutil.which(tool)]
    if missing:
        print(f"SKIP: missing required tools: {', '.join(missing)}")
        return True
    return False


def _skip_if_no_cluster():
    try:
        _cmd_ok(["kubectl", "cluster-info"])
    except Exception:
        print("SKIP: no reachable Kubernetes cluster")
        return True
    return False


def _cleanup_test_resources():
    # Cleanup Redis chart resources created by this kustomization.
    subprocess.run(
        [
            "kubectl",
            "-n",
            "kind-demo",
            "delete",
            "statefulset,service,configmap,pvc",
            "-l",
            "app.kubernetes.io/name=redis",
            "--ignore-not-found=true",
        ],
        text=True,
        capture_output=True,
    )
    # Cleanup app resources created with test suffixes.
    for suffix in SERVICE_SUFFIXES:
        name = f"demo-app{suffix}"
        subprocess.run(
            ["kubectl", "-n", "kind-demo", "delete", "deployment", name, "--ignore-not-found=true"],
            text=True,
            capture_output=True,
        )
        subprocess.run(
            ["kubectl", "-n", "kind-demo", "delete", "service", name, "--ignore-not-found=true"],
            text=True,
            capture_output=True,
        )


def _build_with_explicit_suffix(suffix):
    with tempfile.TemporaryDirectory() as tmpdir:
        workdir = os.path.join(tmpdir, "k8s")
        shutil.copytree("k8s", workdir)
        transformer_path = os.path.join(workdir, "app-suffix-transformer.yaml")
        with open(transformer_path, encoding="utf-8") as f:
            transformer = f.read()
        lines = transformer.splitlines()
        replaced = False
        for i, line in enumerate(lines):
            if line.strip().startswith("value: demo-app-"):
                lines[i] = f"    value: demo-app{suffix}"
                replaced = True
                break
        if not replaced:
            raise RuntimeError("app name value field not found in app-suffix-transformer.yaml")
        with open(transformer_path, "w", encoding="utf-8") as f:
            f.write("\n".join(lines) + "\n")
        rendered = _cmd_ok(["kustomize", "build", workdir, "--enable-helm"]).stdout
        return rendered


def test_kustomize_apply_twice_redis_stable():
    if _skip_if_missing_tools() or _skip_if_no_cluster():
        return 0

    _cleanup_test_resources()
    try:
        # Deploy two distinct app suffixes, each including Redis render.
        for _ in range(2):
            for suffix in SERVICE_SUFFIXES:
                rendered = _build_with_explicit_suffix(suffix)
                _cmd_ok(["kubectl", "apply", "-f", "-"], input_text=rendered)

        # Verify Redis resources exist and are ready.
        sts = _cmd_ok(
            [
                "kubectl",
                "-n",
                "kind-demo",
                "get",
                "statefulset",
                "-l",
                "app.kubernetes.io/name=redis",
                "-o",
                "json",
            ]
        )
        data = json.loads(sts.stdout)
        assert len(data.get("items", [])) == 1, "expected exactly one Redis statefulset"

        # Verify both app deployments and services exist.
        expected_deployments = {f"demo-app{suffix}" for suffix in SERVICE_SUFFIXES}
        expected_services = {f"demo-app{suffix}" for suffix in SERVICE_SUFFIXES}

        deployments = _cmd_ok(
            ["kubectl", "-n", "kind-demo", "get", "deployment", "-o", "json"]
        )
        deployment_names = {
            item["metadata"]["name"]
            for item in json.loads(deployments.stdout).get("items", [])
        }
        missing_deployments = expected_deployments - deployment_names
        assert not missing_deployments, (
            f"missing deployments: {sorted(missing_deployments)}"
        )

        services = _cmd_ok(["kubectl", "-n", "kind-demo", "get", "service", "-o", "json"])
        service_names = {
            item["metadata"]["name"] for item in json.loads(services.stdout).get("items", [])
        }
        missing_services = expected_services - service_names
        assert not missing_services, f"missing services: {sorted(missing_services)}"

        name = data["items"][0]["metadata"]["name"]
        _cmd_ok(
            [
                "kubectl",
                "-n",
                "kind-demo",
                "rollout",
                "status",
                f"statefulset/{name}",
                "--timeout=180s",
            ],
        )
    finally:
        _cleanup_test_resources()
    return 0


if __name__ == "__main__":
    try:
        sys.exit(test_kustomize_apply_twice_redis_stable())
    except Exception as exc:
        print(str(exc))
        sys.exit(1)
