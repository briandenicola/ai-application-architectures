# Foundry hosted agents on your own AKS

Task sets up and deploys the environment. Terraform owns Azure resources.
[`demo.py`](../../src/hosted_agents/aks/demo.py) only exercises the deployed agent.
There is no `.env` file to maintain and no Python deployment wrapper.

## Run

Sign in to Azure CLI and select the intended subscription. From the repository root:

```text
task hosted-aks:up
task hosted-aks:deploy
task hosted-aks:ask -- How many WIDGET-001 units do we have?
task hosted-aks:inspect
```

Or run `task up`, `task deploy`, and so on from this directory.
`up` defaults to `canadacentral`; `task hosted-aks:up -- eastus2` creates/selects
that region's Terraform workspace. Subsequent tasks use the selected workspace.
`up` and agent deployment use Terraform auto-approval, matching the existing
Task workflow: inspect the commands/plan before executing.

Required tools: Task 3.45+, Terraform 1.7+, Azure CLI, kubectl, Azure kubelogin,
OpenSSL 3, jq, Git, Python 3.13+, and the POSIX utilities used explicitly in
Taskfile (`sed`, `cmp`, `seq`, `cp`, `cat`, `mkdir`). No local Docker
daemon or azd is needed. Task executes the inline shell commands; these are
not PowerShell scripts.

Azure prerequisites are BYO-AKS preview availability, regional AKS/Kata
capacity and model quota, and Azure resource/RBAC creation permissions.
There is no custom API app registration, Microsoft Graph grant, or directory
administrator prerequisite. Foundry and AKS use their platform-managed identities.

## Conventions, not environment configuration

| Value | Derived from |
| --- | --- |
| Subscription/tenant/operator | Active Azure CLI identity, through Terraform provider client configuration |
| Region | Terraform workspace, selected by `up` |
| Resource names | Existing `random_pet` + `random_id` convention |
| Operator API-server allowlist | Terraform HTTP public-IPv4 discovery |
| Cluster/VNet/identities | The demo-local `modules` AKS implementation and its outputs |
| API subnet/address | Reserved subnet 2 of the module's generated VNet; host 4 |
| ACR name/server, project endpoint | Terraform `platform` output |
| Model | `gpt-5.5-mini`, OpenAI format, GlobalStandard, capacity 10 |
| Model version | Newest non-deprecated regional catalog version supporting GlobalStandard, resolved during Terraform plan |
| Image tags | Git commit SHA |
| Deployed images | ACR-resolved immutable SHA-256 digests |
| Agent name, model deployment, API URL | Platform Terraform outputs |
| Agent version/image for invocation | Agent Terraform outputs in the matching region workspace |

`task models` shows the model versions/SKUs Azure reports for the workspace
region. A missing `gpt-5.5-mini` deployment option fails the Terraform plan
explicitly; the demo does not silently change model or region. Model catalog
availability is not a quota guarantee. "Latest" is resolved to a concrete version,
not sent as the literal model version `latest`.

The existing Terraform VM/node-count/monitoring defaults remain in
`variables.tf`. System nodes use its ephemeral-disk-capable
`Standard_D4ads_v5` default. The separate sandbox pool uses `Standard_D8as_v5`
with managed disks. There are no parallel Task defaults overriding those values.

## How AKS is associated with Foundry

The connection is the **Foundry account's ARM configuration**, in
[`foundry.tf`](foundry.tf):

```hcl
agentHostingConfigurations = [{
  name                                = "aks"
  hostingType                         = "ManagedCluster"
  clusterResourceId                   = module.cluster.AKS_CLUSTER_ID
  hostingManagementIdentityResourceId = azurerm_user_assigned_identity.hosting.id
  workloadIdentityResourceId          = azurerm_user_assigned_identity.workload.id
  storageAccountResourceId            = azurerm_storage_account.sessions.id
}]
```

`clusterResourceId` identifies **your cluster**, using the real module output.
The hosting identity can read/manage the integration on that cluster, including
extension installation and Run Command onboarding. Foundry installs and owns
its runtime components in `foundry-system`, including `foundry-router`.
The separate workload identity has access to the required session storage.

The account/project, AKS cluster, registry, and storage are provisioned in the
same subscription and region. Configure AKS hosting when creating the Foundry
account; the preview hosting configuration cannot convert an existing
fully-managed hosting account in place.

The local AKS module is preserved, with these Foundry-specific changes:

- Standard control-plane tier rather than Free.
- Run Command enabled for Foundry onboarding.
- A separate Azure Linux user pool with `KataVmIsolation` and the
  `agents.ai.azure.com/sandbox-node=true` label.
- Hosting-management RBAC and the documented inbound HTTPS NSG rule.

OIDC, Workload Identity, Entra RBAC, CNI Overlay, Cilium, generated networking,
system-pool autoscaling, and the optional monitoring pattern remain in place.
No commands directly manage the AKS node resource group.

## What `azapi_data_plane_resource` does

[`agent/main.tf`](agent/main.tf) uses:

```hcl
resource "azapi_data_plane_resource" "agent" {
  type      = "Microsoft.Foundry/agents@v1"
  name      = local.platform.agent_name
  parent_id = trimprefix(trimsuffix(local.platform.project_endpoint, "/"), "https://")
  # body declares the hosted agent, image digest, protocol, CPU/memory, and environment.
}
```

This calls the **Foundry project data-plane agent API**, under
`https://<account>.services.ai.azure.com/api/projects/<project>/agents/<name>`.
It creates/manages the logical agent and its versioned definition in Terraform
state. The body tells Foundry which container digest to run and how to serve it.

It **does not create AKS, associate AKS with Foundry, build a container, or apply
a Kubernetes Deployment**. Foundry uses the account's AKS hosting connection
above to place agent sessions on the sandbox pool. Updating the agent definition
through this resource produces the release that Task/demo inspect and invoke.

`azapi_resource` in the platform root manages ARM resources, such as the Foundry
account/project/model. `azapi_data_plane_resource` in the agent root manages the
agent **inside** that project.

The two Terraform roots avoid a bootstrap cycle:

```text
Platform Terraform -> ACR exists -> az acr build -> resolve image digest
                   -> Agent Terraform -> Foundry runs sessions on connected AKS
```

The agent root reads the platform's local state using `terraform_remote_state`
and the same workspace. Task supplies the built digest automatically through an
ignored generated tfvars file. It is not a user-maintained configuration file.
No targeted Terraform applies or dummy initial images are used.

## Task responsibilities

All commands are visible in [`Taskfile.yaml`](Taskfile.yaml).

| Target | Responsibility |
| --- | --- |
| `up` / `plan` / `apply` | Initialize/select workspace and run Terraform directly |
| `creds` | Derive cluster details from state and create a workspace-local kubeconfig |
| `deploy` | Run `creds`, `cluster-check`, `tls`, `build`, `api`, `agent`, `access` in order |
| `cluster-check` | Check required cluster/pool settings, minimum Kata image, ready nodes, and router |
| `tls` | OpenSSL private CA/server certificate, API TLS Secret, and additive Foundry CA trust |
| `build` | Two remote `az acr build` calls using the application Dockerfiles; capture image digests |
| `api` | Render/apply the API manifest and check rollout/private load-balancer IP |
| `agent` | Apply the separate agent Terraform root in the matching workspace |
| `access` | Grant the agent instance model/project access using Azure RBAC |
| `ask` | Install local client dependencies and invoke `demo.py` with state-derived inputs |
| `inspect` | Read Foundry agent status, nodes, pods, services, and API logs |
| `check` | Run offline tests, in-memory invocation mutations, formatting, and Terraform provider/schema validation |
| `down` | Destroy the matching agent state before the platform; requires Task and Terraform approval |

The agent's **instance identity** is distinct from the project, hosting, and
storage identities. `access` reads `instance_identity.principal_id` from
Foundry. It grants model access on the Foundry account and project access on the
project. These are Azure RBAC assignments; no Microsoft Graph calls are made.
Allow Entra propagation before invoking.

## Demo and trust boundary

```text
Client -> Foundry Agent Service -> foundry-router on your AKS
       -> VM-isolated agent session on sandbox pool
       -> private HTTPS inventory API on system pool
```

Model inference stays in Foundry, not AKS. Foundry invocation and model access
remain Entra-authenticated. The synthetic inventory API uses private networking
and HTTPS, with **no application-level authentication or app registration**.
Its response includes quantity, warehouse, actual API pod name, and a call ID
for correlation with API logs.

Ask about `WIDGET-001` (17 units), `WIDGET-002` (zero), and `UNKNOWN-001` (404).
Match the returned call ID against `task inspect`. A successful answer alone
does not prove Kata isolation; inspect the sandbox nodes/pod placement too.
Each invocation creates a new session pinned to the Terraform agent version.

Generated files live under ignored `.local/<workspace>`: kubeconfig, private CA
signing key, server key/certificate, rendered manifest, image receipts, and REST
payloads. Protect this directory with local permissions/ACLs. Only the public CA
is copied to the agent build context. Existing/mismatched/expiring TLS material
is not silently rotated. The Foundry additional-CA bundle is preserved and
extended; application TLS verification stays enabled.

This is not a private-everywhere architecture: the API is private, but Foundry
and ACR use public authenticated endpoints. Optional AKS monitoring remains
available; no Foundry Application Insights integration or egress deny policy
is claimed. Session storage is required by onboarding; memory snapshot support
is not implied.

Run `task check` before provisioning. It installs local dependencies and
initializes Terraform providers, which can download packages, but does not
apply resources. The tamper runner checks completed-response, image-digest, and
pinned-session validation in memory and records results under the application's
ignored `.demo` directory.
Existing local Terraform states are not migrated or deleted by this refactor.
If the superseded source-tree infrastructure was previously applied, migrate
its state deliberately before using a new root.

## References

- [BYO-AKS announcement](https://devblogs.microsoft.com/foundry/hosted-agents-on-your-own-aks-public-preview/)
- [AKS requirements](https://learn.microsoft.com/azure/foundry/agents/how-to/hosted-agent-own-aks-prerequisites)
- [Foundry-to-AKS onboarding and agent model access](https://learn.microsoft.com/azure/foundry/agents/quickstarts/quickstart-hosted-agent-own-aks)
- [AzAPI data-plane resource](https://registry.terraform.io/providers/Azure/azapi/latest/docs/resources/data_plane_resource)
- [Editable diagram](../../assets/foundry-hosted-agents-aks.excalidraw) and [SVG](../../assets/foundry-hosted-agents-aks.svg)
