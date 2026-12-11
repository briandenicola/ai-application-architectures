# AKS-hosted inventory agent

Application code only:

| Path | Purpose |
| --- | --- |
| `agent/` | Microsoft Agent Framework hosted agent and private HTTPS inventory tool |
| `api/` | Private HTTPS synthetic inventory API |
| `demo.py` | Exercise an already-deployed agent through Foundry, pinned to its Terraform version |
| `tests/` | Offline application tests and in-memory invocation mutations |

The two Dockerfiles are built remotely with `az acr build`; no local Docker
daemon is needed. The agent build includes only application code, dependencies,
and the generated public API CA. Private TLS keys never enter either build context.

Setup, infrastructure, image builds, Kubernetes deployment, permissions, and
state-derived runtime inputs are in
[`infrastructure/hosted-agents-aks`](../../../infrastructure/hosted-agents-aks/README.md).

From the repository root:

```text
task hosted-aks:up
task hosted-aks:deploy
task hosted-aks:ask -- How many WIDGET-001 units do we have?
```

No `.env` file or hand-copied resource identifiers are required.
The synthetic API has no app registration or application-level authentication;
it is reachable through its private HTTPS load balancer. Foundry/model access
still uses Entra identities.
