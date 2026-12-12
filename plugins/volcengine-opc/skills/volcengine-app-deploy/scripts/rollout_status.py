"""Check one Kubernetes Deployment and its intended container image without dumping its spec."""
import argparse
import json
import subprocess
import sys


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    for name in ("context", "namespace", "deployment", "container", "image"):
        parser.add_argument("--" + name, required=True)
    args = parser.parse_args()
    cmd = ["kubectl", "--context", args.context, "--namespace", args.namespace,
           "--request-timeout=15s", "get", "deployment", args.deployment, "-o", "json"]
    result = subprocess.run(cmd, capture_output=True, check=False)
    if result.returncode:
        sys.exit(f"kubectl get deployment failed (exit {result.returncode}); check context and permissions")
    obj = json.loads(result.stdout)
    spec, status = obj["spec"], obj.get("status", {})
    desired = spec.get("replicas", 1)
    target = next((c["image"] for c in spec["template"]["spec"]["containers"]
                   if c["name"] == args.container), None)
    ready = (target == args.image and desired > 0
             and status.get("observedGeneration") == obj["metadata"]["generation"]
             and all(status.get(k, 0) == desired for k in
                     ("updatedReplicas", "readyReplicas", "availableReplicas", "replicas")))
    print(json.dumps({"deployment": args.deployment, "container": args.container,
                      "image_matches": target == args.image, "desired": desired,
                      "available": status.get("availableReplicas", 0), "ready": ready}))
    return 0 if ready else 1


if __name__ == "__main__":
    try:
        sys.exit(main())
    except (OSError, KeyError, ValueError) as error:
        sys.exit(f"Could not read Deployment status: {type(error).__name__}")
