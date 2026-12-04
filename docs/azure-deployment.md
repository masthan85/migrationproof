# Controlled Azure VM reference

This is a proposed deployment for one trusted engineering operator. The tested environment is described in the [local and CI record](deployment-evidence.md). Azure identity, private networking, telemetry export, VM sizing and billing have not been validated on an Azure subscription.

Use Ubuntu 24.04 LTS on a private VM. An initial estimate for one sequential job is 2 vCPUs, 8 GiB RAM and 32 GiB free disk. Measure image storage, peak memory and replay duration on the chosen VM before setting capacity or retention. The evaluator's enforced limits appear in the [runbook](deployment.md). Keep a separate encrypted persistent volume for restricted evidence and enable controlled backups. Use a short retention period for scratch data and set explicit retention for archived reports; a reasonable starting policy is 14 days for operational summaries and owner-approved archival for release evidence.

## Bootstrap a previously approved VM

Allow operator management only through the organization's private management channel. No public application ingress is needed. Allow controlled outbound HTTPS for GitHub, approved Python packages and Docker images during installation and preparation. Add Key Vault and the SIE endpoint only for an approved live workload. Configure vault firewall/private DNS according to the organization's private network design. Keep the Docker API local.

```sh
sudo apt-get update
sudo apt-get install -y python3.12 python3.12-venv git ca-certificates curl
```

Install Docker Engine using the vendor's Ubuntu apt repository instructions and verify `docker version` from the dedicated operator account. Membership in the Docker group is a host-administration privilege. Do not grant it to a model or untrusted CI workload on a persistent host. Use ephemeral CI runners for PRs. [Docker installation](https://docs.docker.com/engine/install/ubuntu/)

```sh
git clone https://github.com/masthan85/migrationproof.git
cd migrationproof
git fetch origin codex/deployment-hardening
git checkout --detach 88cf856
git rev-parse HEAD
```

This pinned commit is the first passing Linux integration revision. For the complete candidate choose the exact reviewed SHA from PR #21 and verify the printed SHA before proceeding. Use the [Linux installation and demonstration commands](deployment.md#installation-and-startup). The historical rc.1 tag predates these deployment commands.

## Identity, operations and rollback

The offline acceptance path needs no secrets. For separately authorized live reasoning, attach a system-assigned managed identity to the VM and grant only secret read access (Key Vault Secrets User) to a dedicated vault or the individual SIE secret. Keep role assignment and secret administration with a separate administrator. Do not grant the application identity permission to modify role assignments or secrets.

For a conventional Azure CLI installation on the VM, start a dedicated shell with tracing disabled. Verify the installed CLI's secret-read syntax against its documentation. Retrieve the value directly into the child process environment. Never echo it, pass it as an argument, or export the shell's environment into diagnostics. The core package needs no Azure SDK. The following pattern assumes the stable CLI with `az keyvault secret show --query value`; newer preview CLI variants require explicit plain-text selection.

```sh
set +x
az login --identity --output none
SIE_API_KEY="$(az keyvault secret show --vault-name "$VAULT_NAME" --name "$SECRET_NAME" --query value -o tsv)" || exit 1
test -n "$SIE_API_KEY" || exit 1
export SIE_API_KEY
# Run only the owner's separately authorized live command here.
unset SIE_API_KEY
az logout
```

Rotate by provisioning a new provider credential, updating the vault secret, starting a new process and verifying access under an approved budget. Then revoke the old provider key. For compromise, revoke at the provider first, stop affected jobs, remove identity access as needed and review restricted audit records. [Managed-identity guidance](https://learn.microsoft.com/en-us/cli/azure/tutorial-managed-identity?view=azure-cli-preview)

For optional Azure Monitor collection, target only the allowlisted fields in deployment summaries with a data collection rule. For Application Insights, instrument a separate exporter with run IDs, timings and verdicts. Exclude credentials, raw HTTP headers, prompts, private probes and detailed reports. No telemetry export was performed. [Azure Monitor Agent](https://learn.microsoft.com/en-us/azure/azure-monitor/agents/azure-monitor-agent-overview) · [Application Insights configuration](https://learn.microsoft.com/en-us/azure/azure-monitor/app/opentelemetry-configuration)

Start with the doctor, run the demo and retain its execution ID. Shut down by stopping the CLI and confirming container cleanup. Roll back using a separate checkout at the prior approved revision and its matching image; retain original evidence and approvals with their original run. For rc.1 use the runbook at that tag. Deallocate an approved test VM when idle. Disks, backups, log ingestion, retention, and network access can incur ongoing costs. Delete resources only after evidence export and owner approval. No cloud resources or public endpoints are created by these instructions themselves.
