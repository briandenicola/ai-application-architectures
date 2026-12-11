import argparse
import base64
import ipaddress
import json
import os
import re
import shutil
import subprocess
import sys
import time
import uuid
import venv
from datetime import datetime, timedelta, timezone
from pathlib import Path
from string import Template
from urllib.parse import quote, urlencode
from urllib.request import urlopen

ROOT = Path(__file__).resolve().parents[1]
STATE = ROOT / ".demo"
AGENT = "aks-inventory-assistant"


def run(args, *, capture=False, input_text=None, cwd=ROOT, timeout=600):
    print("+", " ".join(str(arg) for arg in args), flush=True)
    result = subprocess.run(
        [shutil.which(str(args[0])) or str(args[0]), *[str(arg) for arg in args[1:]]],
        cwd=cwd,
        input=input_text,
        text=True,
        stdout=subprocess.PIPE if capture else None,
        check=True,
        timeout=timeout,
    )
    return result.stdout.strip() if capture else None


def az(*args):
    return json.loads(run(
        ["az", *args, "--output", "json", "--only-show-errors"], capture=True
    ))


def write_json(path, value):
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(json.dumps(value, indent=2) + "\n", encoding="utf-8")


def required(name):
    value = os.environ.get(name, "").strip()
    if not value:
        raise ValueError(f"Set {name} in .env before running this task.")
    return value


def tools(*names):
    missing = [name for name in names if not shutil.which(name)]
    if missing:
        raise RuntimeError(f"Install the required tools first: {', '.join(missing)}.")


def select_subscription():
    tools("az")
    subscription = required("AZURE_SUBSCRIPTION_ID")
    uuid.UUID(subscription)
    run(["az", "account", "set", "--subscription", subscription])
    return subscription


def platform():
    result = json.loads(run(
        ["terraform", "-chdir=infra", "output", "-json", "platform"], capture=True
    ))
    if result["subscription_id"] != required("AZURE_SUBSCRIPTION_ID"):
        raise RuntimeError("The .env subscription differs from this directory's Terraform state.")
    return result


def setup():
    if sys.version_info < (3, 13):
        raise RuntimeError("Use Python 3.13 or later for this demo.")
    target = ROOT / ".venv"
    if not target.exists():
        venv.EnvBuilder(with_pip=True).create(target)
    python = target / ("Scripts/python.exe" if os.name == "nt" else "bin/python")
    run([python, "-m", "pip", "install", "-r", "requirements-dev.txt"])
    if not (ROOT / ".env").exists():
        shutil.copyfile(ROOT / ".env.example", ROOT / ".env")
    print("Fill in .env before running plan or up.")


def configure_infrastructure():
    tools("terraform", "az")
    values = {
        "location": required("AZURE_LOCATION"),
        "kubernetes_version": required("KUBERNETES_VERSION"),
        "model_name": required("MODEL_NAME"),
        "model_version": required("MODEL_VERSION"),
    }
    subscription = select_subscription()
    # Decode only our locally acquired CLI token to identify the operator; never log it.
    token = az(
        "account", "get-access-token", "--resource", "https://management.azure.com"
    )["accessToken"]
    segment = token.split(".")[1]
    claims = json.loads(base64.urlsafe_b64decode(segment + "=" * (-len(segment) % 4)))
    operator = str(uuid.UUID(claims["oid"]))
    with urlopen("https://api.ipify.org", timeout=15) as response:
        operator_ip = str(ipaddress.IPv4Address(response.read().decode().strip()))
    values.update({
        "subscription_id": subscription,
        "operator_object_id": operator,
        "operator_ip": operator_ip,
    })
    for env_name, key in (
        ("MODEL_FORMAT", "model_format"),
        ("MODEL_SKU", "model_sku"),
        ("SYSTEM_VM_SIZE", "system_vm_size"),
        ("SANDBOX_VM_SIZE", "sandbox_vm_size"),
    ):
        if os.environ.get(env_name):
            values[key] = os.environ[env_name]
    if os.environ.get("MODEL_CAPACITY"):
        values["model_capacity"] = int(os.environ["MODEL_CAPACITY"])
    write_json(ROOT / "infra" / "demo.auto.tfvars.json", values)
    run(["terraform", "-chdir=infra", "init", "-input=false"])
    run(["terraform", "-chdir=infra", "validate"])


def infrastructure(apply=False):
    configure_infrastructure()
    providers = (
        "Microsoft.ContainerService", "Microsoft.CognitiveServices",
        "Microsoft.KubernetesConfiguration", "Microsoft.ContainerRegistry",
        "Microsoft.Storage", "Microsoft.ManagedIdentity", "Microsoft.Network",
    )
    for namespace in providers:
        state = az("provider", "show", "--namespace", namespace, "--query", "registrationState")
        if state != "Registered":
            if not apply:
                raise RuntimeError(
                    f"{namespace} is not registered. task up registers providers before presenting its plan."
                )
            print(f"Registering {namespace} in the explicitly selected subscription.")
            run(["az", "provider", "register", "--namespace", namespace, "--wait"], timeout=1800)
    run(["terraform", "-chdir=infra", "plan", "-out=demo.tfplan"], timeout=1800)
    if apply:
        answer = input("Apply this infrastructure plan? Type 'yes' to continue: ")
        if answer != "yes":
            raise RuntimeError("Infrastructure apply was not approved.")
        run(["terraform", "-chdir=infra", "apply", "demo.tfplan"], timeout=5400)
        validate_cluster(platform())


def validate_cluster(config):
    cluster = az("aks", "show", "--ids", config["cluster_id"])
    pool = az(
        "aks", "nodepool", "show", "--resource-group", config["resource_group"],
        "--cluster-name", config["cluster_name"], "--name", "sandbox",
    )
    network = cluster["networkProfile"]
    if (
        cluster["provisioningState"] != "Succeeded"
        or cluster["sku"]["tier"] != "Standard"
        or network["networkPlugin"] != "azure"
        or network.get("networkPluginMode") != "overlay"
        or not network.get("networkPolicy")
        or not cluster["oidcIssuerProfile"]["enabled"]
        or not cluster["securityProfile"]["workloadIdentity"]["enabled"]
    ):
        raise RuntimeError("The cluster is not ready or lacks the preview networking/identity configuration.")
    if (
        pool["provisioningState"] != "Succeeded"
        or pool["mode"] != "User"
        or pool["osSku"] != "AzureLinux"
        or pool.get("workloadRuntime") != "KataVmIsolation"
        or pool["count"] < 1
        or pool["nodeLabels"].get("agents.ai.azure.com/sandbox-node") != "true"
    ):
        raise RuntimeError("The sandbox pool does not meet the BYO-AKS requirements.")
    image = pool["nodeImageVersion"]
    image_date = re.search(r"-(\d{6})\.(\d{2})\.(\d+)$", image)
    if (
        not image.startswith("AKSAzureLinux-V3katagen2-")
        or not image_date
        or tuple(map(int, image_date.groups())) < (202608, 14, 0)
    ):
        raise RuntimeError(f"Sandbox node image is not preview-qualified: {image}.")


def credentials(config):
    STATE.mkdir(exist_ok=True)
    os.environ["KUBECONFIG"] = str(STATE / "kubeconfig")
    run([
        "az", "aks", "get-credentials", "--resource-group", config["resource_group"],
        "--name", config["cluster_name"], "--file", os.environ["KUBECONFIG"],
        "--overwrite-existing", "--only-show-errors",
    ])
    run(["kubelogin", "convert-kubeconfig", "-l", "azurecli"])


def certificates(config):
    from cryptography import x509
    from cryptography.hazmat.primitives import hashes, serialization
    from cryptography.hazmat.primitives.asymmetric import rsa
    from cryptography.x509.oid import ExtendedKeyUsageOID, NameOID

    ca_file = ROOT / "agent" / "api-ca.pem"
    leaf_file = STATE / "tls.crt"
    key_file = STATE / "tls.key"
    files = (ca_file, leaf_file, key_file)
    if any(path.exists() for path in files):
        if not all(path.exists() for path in files):
            raise RuntimeError("Incomplete TLS material. Restore the matching certificate/key files before deploying.")
        leaf = x509.load_pem_x509_certificate(leaf_file.read_bytes())
        if leaf.not_valid_after_utc <= datetime.now(timezone.utc) + timedelta(days=1):
            raise RuntimeError("The demo TLS certificate is expiring. Approve a coordinated certificate rotation before redeploying.")
        addresses = leaf.extensions.get_extension_for_class(x509.SubjectAlternativeName).value
        if ipaddress.ip_address(config["api_ip"]) not in addresses.get_values_for_type(x509.IPAddress):
            raise RuntimeError("The existing TLS certificate belongs to a different API address.")
        return ca_file, leaf_file, key_file

    now = datetime.now(timezone.utc)
    ca_key = rsa.generate_private_key(public_exponent=65537, key_size=2048)
    ca_name = x509.Name([x509.NameAttribute(NameOID.COMMON_NAME, "Inventory demo private CA")])
    ca = (
        x509.CertificateBuilder().subject_name(ca_name).issuer_name(ca_name)
        .public_key(ca_key.public_key()).serial_number(x509.random_serial_number())
        .not_valid_before(now - timedelta(minutes=5)).not_valid_after(now + timedelta(days=30))
        .add_extension(x509.BasicConstraints(ca=True, path_length=0), critical=True)
        .add_extension(x509.KeyUsage(
            digital_signature=True, content_commitment=False, key_encipherment=False,
            data_encipherment=False, key_agreement=False, key_cert_sign=True,
            crl_sign=True, encipher_only=False, decipher_only=False,
        ), critical=True)
        .sign(ca_key, hashes.SHA256())
    )
    key = rsa.generate_private_key(public_exponent=65537, key_size=2048)
    leaf = (
        x509.CertificateBuilder()
        .subject_name(x509.Name([x509.NameAttribute(NameOID.COMMON_NAME, "inventory-api")]))
        .issuer_name(ca_name).public_key(key.public_key())
        .serial_number(x509.random_serial_number())
        .not_valid_before(now - timedelta(minutes=5)).not_valid_after(now + timedelta(days=30))
        .add_extension(x509.BasicConstraints(ca=False, path_length=None), critical=True)
        .add_extension(x509.SubjectAlternativeName([
            x509.IPAddress(ipaddress.ip_address(config["api_ip"])),
        ]), critical=False)
        .add_extension(x509.ExtendedKeyUsage([ExtendedKeyUsageOID.SERVER_AUTH]), critical=False)
        .sign(ca_key, hashes.SHA256())
    )
    ca_file.write_bytes(ca.public_bytes(serialization.Encoding.PEM))
    leaf_file.write_bytes(leaf.public_bytes(serialization.Encoding.PEM))
    with open(os.open(key_file, os.O_CREAT | os.O_EXCL | os.O_WRONLY, 0o600), "wb") as stream:
        stream.write(key.private_bytes(
            serialization.Encoding.PEM, serialization.PrivateFormat.PKCS8,
            serialization.NoEncryption(),
        ))
    return ca_file, leaf_file, key_file


def apply_manifest(document):
    run([
        "kubectl", "apply", "--server-side", "--field-manager=inventory-demo",
        "-f", "-",
    ], input_text=document)


def configure_tls(config):
    ca_file, leaf_file, key_file = certificates(config)
    apply_manifest(json.dumps({
        "apiVersion": "v1", "kind": "Namespace", "metadata": {"name": "inventory-demo"}
    }))
    secret = run([
        "kubectl", "-n", "inventory-demo", "create", "secret", "tls", "inventory-tls",
        "--cert", leaf_file, "--key", key_file, "--dry-run=client", "-o", "json",
    ], capture=True)
    apply_manifest(secret)
    existing = run([
        "kubectl", "-n", "foundry-system", "get", "secret",
        "egress-proxy-ca-bundle-extension", "--ignore-not-found", "-o", "json",
    ], capture=True)
    data = json.loads(existing).get("data", {}) if existing else {}
    bundle = base64.b64decode(data.get("ca-bundle.pem", "")).decode()
    certificate = ca_file.read_text(encoding="ascii")
    if certificate.strip() not in bundle:
        data["ca-bundle.pem"] = base64.b64encode(
            (bundle.rstrip() + "\n" + certificate).encode()
        ).decode()
        if existing:
            run([
                "kubectl", "-n", "foundry-system", "patch", "secret",
                "egress-proxy-ca-bundle-extension", "--type=merge",
                "--patch", json.dumps({"data": {"ca-bundle.pem": data["ca-bundle.pem"]}}),
            ])
        else:
            apply_manifest(json.dumps({
                "apiVersion": "v1", "kind": "Secret",
                "metadata": {"name": "egress-proxy-ca-bundle-extension", "namespace": "foundry-system"},
                "type": "Opaque", "data": data,
            }))


def build_image(config, directory, repository, tag):
    run([
        "az", "acr", "build", "--registry", config["registry_name"],
        "--image", f"{repository}:{tag}", "--platform", "linux/amd64",
        "--file", "Dockerfile", ".",
    ], cwd=ROOT / directory, timeout=3600)
    digest = az(
        "acr", "repository", "show", "--name", config["registry_name"],
        "--image", f"{repository}:{tag}", "--query", "digest",
    )
    if not isinstance(digest, str) or not re.fullmatch(r"sha256:[0-9a-f]{64}", digest):
        raise RuntimeError("ACR did not return an immutable image digest.")
    return f"{config['registry_server']}/{repository}@{digest}"


def foundry(config, method, path, body=None):
    args = [
        "rest", "--method", method, "--resource", "https://ai.azure.com",
        "--url", f"{config['project_endpoint'].rstrip('/')}/agents/{AGENT}{path}?api-version=v1",
    ]
    if body is not None:
        request = STATE / "request.json"
        write_json(request, body)
        args += ["--body", f"@{request}"]
    return az(*args)


def wait_version(config, version, image):
    deadline = time.monotonic() + 900
    while time.monotonic() < deadline:
        result = foundry(config, "GET", f"/versions/{quote(version, safe='')}")
        status = result["status"]
        print(f"Agent version {version}: {status}", flush=True)
        if status == "active":
            if result["definition"]["container_configuration"]["image"] != image:
                raise RuntimeError("The candidate image does not match this release.")
            return
        if status != "creating":
            raise RuntimeError(f"Candidate cannot serve requests: {status}. Inspect the version in Foundry.")
        time.sleep(10)
    raise TimeoutError("The candidate did not become active within 15 minutes.")


def grant_api_access(config):
    record = foundry(config, "GET", "")
    principal = str(uuid.UUID(record["instance_identity"]["principal_id"]))
    resource = config["api_principal_id"]
    role = config["api_role_id"]
    base = f"https://graph.microsoft.com/v1.0/servicePrincipals/{resource}/appRoleAssignedTo"
    query = urlencode({"$filter": f"principalId eq {principal}"})
    assignments = az(
        "rest", "--method", "GET", "--resource", "https://graph.microsoft.com",
        "--url", f"{base}?{query}",
    )["value"]
    if not any(item["principalId"] == principal and item["appRoleId"] == role for item in assignments):
        request = STATE / "role-assignment.json"
        write_json(request, {"principalId": principal, "resourceId": resource, "appRoleId": role})
        az(
            "rest", "--method", "POST", "--resource", "https://graph.microsoft.com",
            "--url", base, "--body", f"@{request}",
        )
    print(f"Inventory.Read is assigned to agent principal {principal}.")


def deploy():
    tools("terraform", "az", "kubectl", "kubelogin")
    select_subscription()
    config = platform()
    validate_cluster(config)
    credentials(config)
    run([
        "kubectl", "wait", "nodes", "-l", "agents.ai.azure.com/sandbox-node=true",
        "--for=condition=Ready", "--timeout=600s",
    ], timeout=660)
    run(["kubectl", "-n", "foundry-system", "get", "service", "foundry-router"])
    configure_tls(config)
    tag = datetime.now(timezone.utc).strftime("%Y%m%d%H%M%S") + "-" + uuid.uuid4().hex[:8]
    api_image = build_image(config, "api", "inventory-api", tag)
    manifest = Template((ROOT / "k8s" / "inventory.yaml").read_text(encoding="utf-8")).substitute(
        API_IMAGE=api_image, API_IP=config["api_ip"], API_SUBNET=config["api_subnet"],
        API_CLIENT_ID=config["api_client_id"], TENANT_ID=config["tenant_id"],
    )
    apply_manifest(manifest)
    run([
        "kubectl", "-n", "inventory-demo", "rollout", "status",
        "deployment/inventory-api", "--timeout=300s",
    ], timeout=360)
    service = json.loads(run([
        "kubectl", "-n", "inventory-demo", "get", "service", "inventory-api", "-o", "json",
    ], capture=True))
    ingress = service.get("status", {}).get("loadBalancer", {}).get("ingress", [])
    deadline = time.monotonic() + 300
    while not ingress and time.monotonic() < deadline:
        time.sleep(5)
        service = json.loads(run([
            "kubectl", "-n", "inventory-demo", "get", "service", "inventory-api", "-o", "json",
        ], capture=True))
        ingress = service.get("status", {}).get("loadBalancer", {}).get("ingress", [])
    if [item.get("ip") for item in ingress] != [config["api_ip"]]:
        raise RuntimeError("The API internal load balancer did not receive its expected private IP.")
    image = build_image(config, "agent", "inventory-agent", tag)
    write_json(ROOT / "release" / "demo.auto.tfvars.json", {"image_uri": image})
    run(["terraform", "-chdir=release", "init", "-input=false"])
    run(["terraform", "-chdir=release", "validate"])
    run(["terraform", "-chdir=release", "apply"], timeout=1800)
    version = json.loads(run([
        "terraform", "-chdir=release", "output", "-json", "agent_version",
    ], capture=True))
    write_json(STATE / "candidate.json", {"version": version, "image": image})
    wait_version(config, version, image)
    grant_api_access(config)
    print("Candidate active and API access assigned. Allow Entra role propagation, then run task ask.")


def response_text(response):
    if response.get("status") != "completed":
        raise RuntimeError(f"Invocation did not complete successfully: {response.get('status')}.")
    text = "\n".join(
        part["text"]
        for item in response.get("output", [])
        if item.get("type") == "message"
        for part in item.get("content", [])
        if part.get("type") == "output_text"
    )
    if not text.strip():
        raise RuntimeError("Invocation completed without assistant text.")
    return text


def ask():
    select_subscription()
    config = platform()
    question = required("DEMO_QUESTION")
    candidate = json.loads((STATE / "candidate.json").read_text(encoding="utf-8"))
    wait_version(config, candidate["version"], candidate["image"])
    session_id = str(uuid.uuid4())
    foundry(config, "POST", "/endpoint/sessions", {
        "agent_session_id": session_id,
        "version_indicator": {"type": "version_ref", "agent_version": candidate["version"]},
    })
    response = foundry(config, "POST", "/endpoint/protocols/openai/responses", {
        "input": question, "stream": False, "agent_session_id": session_id,
    })
    text = response_text(response)
    if response.get("agent_session_id") != session_id:
        raise RuntimeError("The response did not confirm the requested session.")
    write_json(STATE / "last-response.json", response)
    print(f"Candidate: {candidate['version']}  Session: {session_id}")
    print(text)


def inspect():
    select_subscription()
    config = platform()
    credentials(config)
    print(json.dumps({
        "cluster_id": config["cluster_id"],
        "project_endpoint": config["project_endpoint"],
        "api_url": f"https://{config['api_ip']}",
    }, indent=2))
    run(["kubectl", "get", "nodes", "-L", "agentpool,agents.ai.azure.com/sandbox-node"])
    run(["kubectl", "get", "pods", "-A", "-o", "wide"])
    run(["kubectl", "-n", "foundry-system", "get", "service", "foundry-router"])
    run(["kubectl", "-n", "inventory-demo", "get", "service", "inventory-api"])
    run(["kubectl", "-n", "inventory-demo", "logs", "deployment/inventory-api", "--tail=30"])


def check():
    tools("terraform")
    run([sys.executable, "-m", "unittest", "discover", "-s", "tests", "-v"])
    run([sys.executable, "tests/tamper.py"])
    run(["terraform", "fmt", "-check", "-recursive"])
    for stack in ("infra", "release"):
        run(["terraform", f"-chdir={stack}", "init", "-backend=false", "-input=false"])
        run(["terraform", f"-chdir={stack}", "validate"])


def main():
    parser = argparse.ArgumentParser(description="User-run Foundry BYO-AKS demo tasks.")
    parser.add_argument("command", choices=["setup", "plan", "up", "deploy", "ask", "inspect", "check"])
    args = parser.parse_args()
    if args.command != "setup":
        python = ROOT / ".venv" / ("Scripts/python.exe" if os.name == "nt" else "bin/python")
        if not python.is_file():
            raise RuntimeError("Run task setup first.")
        if Path(sys.prefix).resolve() != (ROOT / ".venv").resolve():
            run([python, Path(__file__), args.command], timeout=None)
            return
    commands = {
        "setup": setup, "plan": infrastructure, "up": lambda: infrastructure(apply=True),
        "deploy": deploy, "ask": ask, "inspect": inspect, "check": check,
    }
    commands[args.command]()


if __name__ == "__main__":
    try:
        main()
    except (ValueError, KeyError, OSError, RuntimeError, subprocess.SubprocessError) as error:
        print(f"Demo failed: {error}", file=sys.stderr)
        sys.exit(1)
