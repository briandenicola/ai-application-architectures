# Foundry hosted agents on your own AKS

A code-only demo of the [December 2026 BYO-AKS public preview](https://devblogs.microsoft.com/foundry/hosted-agents-on-your-own-aks-public-preview/).
You run the Task targets below; authoring this sample does not create resources.

## Architecture diagram

![Foundry hosted agents on your own AKS](../../assets/foundry-hosted-agents-aks.svg)

[Editable Excalidraw source](../../assets/foundry-hosted-agents-aks.excalidraw).
Open the source file in [Microsoft Excalidraw](https://aka.ms/excalidraw).

## What the audience sees

Ask **"How many WIDGET-001 units do we have?"** through the Foundry endpoint.
Foundry starts the containerized Microsoft Agent Framework agent on your AKS
sandbox pool. The agent obtains an Entra token using its own Foundry agent
identity and calls an HTTPS inventory API through an **internal** AKS load
balancer. The response includes a real API pod name and a per-call ID that
you match against Kubernetes logs.

```text
Presenter / client
    | Entra-authenticated Foundry Responses API
    v
Foundry Agent Service               Microsoft-managed control plane
    | authenticated routing
    v
Your AKS cluster
    foundry-system                 Foundry-installed platform components
    sandbox user pool              Azure Linux + Kata VM isolation
        hosted inventory agent
            | HTTPS + Entra agent identity token
            v
    internal load balancer         10.42.1.4:443; no public API ingress
        inventory-api              system pool; synthetic data only
```

The **agent compute** and inventory API run on your cluster. Model inference
still runs on the selected Foundry model deployment, not on AKS. Foundry owns
the hosted-agent deployment and session lifecycle; this is not a custom agent
Deployment that bypasses Foundry.

## Layout

| Path | Purpose |
| --- | --- |
| `infra/` | Standalone Terraform: network, AKS, sandbox pool, ACR, hosting/workload identities, session storage, Foundry account/project/model, Entra API registration |
| `release/` | Separate Terraform state for the logical hosted agent and its image digest |
| `agent/` | Python Agent Framework Responses server and inventory tool |
| `api/` | Synthetic inventory with Entra JWT and application-role authorization |
| `k8s/` | Inventory API Deployment and private load-balancer Service |
| `scripts/demo.py` | Operator-run orchestration, image builds, certificates, release checks, API role assignment, invocation, inspection |
| `tests/` | Unit checks and in-memory authorization mutations; no Azure calls |

This adapts the conventions in
[`kubernetes/aks/basic`](https://github.com/briandenicola/kubernetes/tree/main/aks/basic)
without depending on a sibling checkout or modifying that repository:
generated `random_pet` + `random_id` names, Azure Linux, Entra-only cluster
access, user-assigned cluster/kubelet identities, CNI Overlay, Cilium,
OIDC, Workload Identity, and Task-driven Terraform.

Intentional preview differences:

- **Standard**, not Free, AKS tier; a dedicated labeled **KataVmIsolation**
  user pool with at least one node.
- **Run Command enabled**, unlike the basic baseline. Foundry onboarding may
  use it; the hosting identity receives both documented cluster-admin roles
  before Foundry account creation.
- A new Foundry account is connected to AKS **at creation**. This configuration
  is immutable; an existing fully managed account cannot be converted.
- Terraform runs **standalone**, not through `azd`. BYO-AKS doesn't currently
  support Terraform provisioning through `azd`.

No commands in this demo directly manage the AKS node resource group.

## Prerequisites and choices

Install **Task**, **Python 3.13+**, **Terraform 1.6+**, **Azure CLI 2.80+**,
**kubectl**, and **Azure kubelogin**. Docker and azd are not required:
the operator's `deploy` task builds Linux/AMD64 containers remotely in ACR.

Sign in to Azure CLI with the intended tenant. The subscription needs:

- BYO-AKS preview availability, AKS/Kata VM capacity, and model quota in the
  selected region. AKS, Foundry, ACR, and session storage use that same region
  and subscription.
- Resource provider registrations for AKS, Cognitive Services, Kubernetes
  Configuration, Container Registry, Storage, Managed Identity, and Network
  are automated by `up`. Complete any separate subscription/preview enablement
  required by Microsoft before provisioning. The code cannot grant preview
  access or quota.
- **Owner**, or **Contributor** plus **Role Based Access Control Administrator**,
  at subscription scope for infrastructure provisioning and role assignments.
- Permission to create the Entra application and service principal, and to
  grant its `Inventory.Read` application role to the Foundry-created agent
  identity. Azure subscription Owner does **not** imply directory permissions.
  For interactive delegated Microsoft Graph access, the role-assignment API
  requires `AppRoleAssignment.ReadWrite.All` and `Application.Read.All`, plus
  a supported directory administrator role (for example Cloud Application
  Administrator). Tenant consent policy still applies. See
  [Grant app roles to a service principal](https://learn.microsoft.com/graph/api/serviceprincipal-post-approleassignedto).

Application registration, service-principal creation, and the API application
role assignment are automated. There are no passwords, API keys, connection
strings, or manual app-registration steps. Directory permissions and
administrative consent remain tenant-administrator prerequisites.

## Run it

Work in this directory. Run `task setup` to create the virtual environment and
`.env` without overwriting an existing file, then fill in the subscription,
region, model name, and model version. The script refuses
missing inputs; it does not assume regional availability. Choose a
tool-capable model supported by `FoundryChatClient`; the GPT-OSS-specific
chat-completions compatibility adapter from the Microsoft sample is **not**
part of this demo.

Review the suggested Kubernetes version and VM sizes in `.env.example`.
The preview documentation currently qualifies AKS `1.36.3` and an Azure Linux
Kata image at least `AKSAzureLinux-V3katagen2-202608.14.0`. Regional availability
can change. `deploy` checks the cluster/pool configuration and image version
before building images.

```text
task setup
task check
task plan
task up
task deploy
task ask -- How many WIDGET-001 units do we have?
task inspect
```

| Target | Effects when **you** run it |
| --- | --- |
| `setup` | Creates `.venv`, installs local test/certificate dependencies, and copies `.env.example` if `.env` is absent. No Azure operations. |
| `check` | Runs unit and mutation checks, Terraform format checks, and provider/schema validation. Provider initialization can download plugins; no Azure API calls. |
| `plan` | Selects the configured CLI subscription, reads the operator token's object ID, discovers the operator's public IPv4 through ipify, and creates a Terraform plan. No resource apply. |
| `up` | Registers any missing resource providers, recreates the plan, requires you to type `yes`, then applies infrastructure. |
| `deploy` | Gets a **demo-local kubeconfig**, creates TLS material and Kubernetes secrets, builds two ACR images, deploys the private API, asks for Terraform release approval, waits for the captured version to be active, and assigns API access to the agent identity. |
| `ask` | Creates a fresh session pinned to the captured candidate version, invokes it, and prints completed assistant text plus the session ID. This is a billable runtime operation. |
| `inspect` | Reads nodes, pods, services, and recent synthetic API logs. No model invocation. |

From the repository root, the same targets are available as
`task hosted-aks:setup`, `task hosted-aks:check`, and so on.
If Python is installed as `python3`, append `PYTHON=python3` to Task commands.
On a new subscription, `plan` stops if a required provider is unregistered;
`up` registers it before presenting the plan. Terraform's implicit provider
registration is disabled so a standalone plan cannot register providers.

Terraform states are local and separate for platform and release. This
directory represents **one environment**; do not switch subscriptions or regions
against an existing state. Use isolated working directories and a protected
remote backend before adapting this for shared or production deployments.
Keep the provider lockfiles generated by `check`/`plan` in source control after
review. `.env`, plans, state, generated inputs, certificates, and release
receipts are ignored.

## Five-minute presentation

1. **Show the boundary.** Explain that the Foundry API remains Microsoft-managed
   while agent compute is on customer-owned AKS. Run `task inspect` and point to
   the `sandbox` pool label and the internal inventory service address.
2. **Perform a real tool call.** Run
   `task ask -- How many WIDGET-001 units do we have?`
   Expect `17`, `Seattle-demo`, an actual API pod name, and a call ID.
3. **Prove it reached AKS.** Immediately run `task inspect`. Match the answer's
   `call_id` with an `inventory_read` log entry. Its `caller_object_id` must
   match the agent principal printed during `deploy`. Inspect pod placement on
   the sandbox node separately; a successful answer alone does not prove
   placement or VM isolation.
4. **Show an honest edge case.** Ask about `WIDGET-002` (zero stock), then
   `UNKNOWN-001` (404). Zero must not become "not found"; a failed lookup must
   not become an invented quantity.
5. **Show a second session.** Ask about `GADGET-001` and compare session IDs and
   the corresponding sandbox pods. Foundry manages their lifecycle; the
   five-minute idle timeout does not scale your AKS node pool to zero.

`ask` saves the completed response to `.demo/last-response.json`.
Every call uses a **new** session; it does not demonstrate multi-turn memory.
Session continuity and conversation history are distinct Foundry concepts.
This walkthrough is not a Foundry quality evaluation or a load test.

## Identity, TLS, and networking

The API registration requests **v2 access tokens**. The API validates the
RS256 signature against tenant-specific Entra signing keys, issuer, tenant,
audience, expiration, and the `Inventory.Read` application role. Delegated
tokens are rejected. The agent uses `ManagedIdentityCredential`, which
accesses Foundry's hosted-agent token service; it is **not** the project
managed identity or the AKS hosting/workload identity.

`deploy` generates a 30-day private demo CA and server certificate for the
internal load-balancer IP. Only the **public CA** enters the agent image.
The server private key stays in ignored `.demo/tls.key` and the API namespace's
TLS Secret; it is never a Terraform output. Protect `.demo` with local file
permissions/ACLs. The CA signing key is not persisted.

The task also appends this public CA to the documented
`foundry-system/egress-proxy-ca-bundle-extension` Secret, preserving existing
bundle entries, so the platform proxy can validate the private API certificate.
This is the only explicit modification to a Foundry-system resource; the
demo does not deploy or replace Foundry's components. The agent preserves
Foundry's injected runtime CA trust and adds the demo API CA. TLS verification
is never disabled in the application clients. Kubernetes HTTPS health probes
use kubelet's normal probe behavior, independently of application TLS clients.

The API isn't exposed publicly, but this is **not** a private-everywhere
architecture: Foundry runtime ingress uses the preview's public
`foundry-router` path; the Foundry account and ACR are publicly reachable and
Entra-authenticated, and storage has shared-key access disabled. There is no
Azure Firewall, private endpoint deployment, deny-by-default egress policy,
custom content-safety guardrail, or configured Application Insights connection.
Use API console logs and Kubernetes placement for this demo; do not claim
distributed tracing or enforced outbound allowlisting.

The fixed, nonoverlapping demo CIDRs are in `infra/`. Change them consistently
before using peering or an overlapping corporate network.

## Validation and known preview failure modes

The authoring session does not execute setup, builds, tests, or Azure operations.
Run `task setup` and `task check` to establish the local baseline. The unit
checks cover authentication failures, zero versus missing inventory, fixed tool
destinations, error propagation, release image mismatches, and the distinction
between a completed response and a successful HTTP request.

`check` also deliberately disables the API role check, JWT audience check,
and signature check **in memory**, verifies the corresponding tests fail,
restores the original functions, and confirms those tests pass. It never
rewrites source files. A successful run records actual results in
`.demo/tamper-log.json`; until run, those guards are not tamper-verified.

| Symptom | Action |
| --- | --- |
| Preview not enabled / unsupported region or SKU | Stop before retrying. Verify subscription enablement, regional support and quota with Microsoft. |
| Foundry creation reports Run Command authorization failure | Check both hosting-identity cluster-admin roles and allow RBAC propagation. Inspect the failed resource; do not automatically delete or purge it. |
| Graph returns 403 when assigning the API role | Correct tenant Graph consent/directory privileges. Do not assign access to the project identity as a workaround. |
| API returns 401/403 just after deployment | Allow Entra role propagation, then invoke a fresh session with `task ask`. Inspect issuer/audience/role configuration if it persists. |
| Agent reports a private API TLS error | Verify the API cert, public CA bundle, and the documented egress-proxy custom-CA configuration have propagated before starting another session. Do not turn verification off. |
| `api-ca.pem` or TLS material is missing/expired | Restore the matching files or plan a coordinated certificate rotation and image redeployment; the script does not silently rotate trust. |
| Image pull fails | Check both kubelet and project AcrPull assignments and the project registry connection. |
| Candidate is failed or references another digest | Stop. Inspect that exact version; the workflow will not report it ready or invoke it. |
| Public IP changed | Run `task up` to review and update only the operator API-server allowlist, then retry. |

Initial resource readiness and successful Terraform writes do not establish
runtime correctness. The presentation's matching API log, identity, response,
and sandbox placement are the deployment acceptance evidence. Verify
authorization with the unit/mutation checks and live access behavior before
claiming the boundary is effective.

There is deliberately **no cleanup target**: deleting this environment requires
separate review and approval, including agent sessions, the Foundry account,
the Entra API registration, and Terraform ownership. Deleting Azure resources
alone does not remove a tenant app registration.

## Sources

- [Announcement](https://devblogs.microsoft.com/foundry/hosted-agents-on-your-own-aks-public-preview/)
- [Official sample](https://github.com/Azure-Samples/foundry-hosted-agents-on-your-aks)
- [AKS prerequisites](https://learn.microsoft.com/azure/foundry/agents/how-to/hosted-agent-own-aks-prerequisites)
- [BYO-AKS networking](https://learn.microsoft.com/azure/foundry/agents/how-to/byo-aks-network-and-firewall-rules)
- [Preview availability and limitations](https://learn.microsoft.com/azure/foundry/agents/concepts/hosted-agent-own-aks-feature-availability)
- [Foundry account hosting configuration](https://learn.microsoft.com/azure/templates/microsoft.cognitiveservices/accounts)
- [Standalone Terraform hosted-agent deployment](https://learn.microsoft.com/azure/foundry/agents/how-to/deploy-hosted-agent-terraform)
- [Hosted-agent identity/token service](https://learn.microsoft.com/azure/foundry/agents/concepts/hosted-agent-token-service)
- [Session version pinning](https://learn.microsoft.com/azure/foundry/agents/how-to/manage-hosted-sessions)
- [Custom proxy CA trust](https://learn.microsoft.com/azure/foundry/agents/how-to/byo-aks-network-and-firewall-rules#configure-outbound-traffic)
