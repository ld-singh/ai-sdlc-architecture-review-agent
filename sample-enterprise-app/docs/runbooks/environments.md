# Environments Runbook

This runbook explains how the platform's deployment environments are created and
promoted. It describes the dev, staging and prod environments referenced by the
Terraform variables and the deploy workflow.

Note for the AI-SDLC review tool: this is sample platform documentation. You do
not need to create any of these environments to run the review tool. Nothing in
this sample app is deployed. The only environment the tool itself needs is the
local Python virtual environment in the project Quickstart.

## Environments

The platform uses three environments with a strict promotion path:

| Environment | Purpose | Sizing | Approval to deploy |
| --- | --- | --- | --- |
| dev | Integration and developer testing | Small, single AZ | Automatic on merge |
| staging | Pre-production validation | Mirrors prod, smaller | Team lead |
| prod | Live customer traffic | Multi AZ, scaled | Named approver, change record |

Promotion is one direction: dev, then staging, then prod. A build is only
promoted after it passes the checks in the previous environment.

## How an environment is created

Each environment is the same Terraform and Kubernetes definition parameterised by
the `environment` value. Nothing is hand-built in a console.

### 1. Infrastructure with Terraform

The `environment` variable in `infra/terraform/variables.tf` drives resource
naming and sizing (for example `multi_az` is enabled only for prod). Keep separate
state per environment so a change to one cannot affect another. Two common ways:

Workspaces:

```bash
cd infra/terraform
terraform workspace new dev      # once per environment
terraform workspace select dev
terraform init
terraform plan  -var "environment=dev"
terraform apply -var "environment=dev"
```

Or a separate backend and variables file per environment:

```bash
terraform init  -backend-config=backends/dev.hcl
terraform apply -var-file=envs/dev.tfvars
```

Repeat with `staging` and `prod`. Provision in order: dev first, prod last.

### 2. Kubernetes namespace and config

Use one namespace per environment and apply the manifests into it. The config map
holds non-secret values per environment.

```bash
kubectl create namespace orders-dev          # once per environment
kubectl -n orders-dev apply -f infra/k8s/configmap.yaml
kubectl -n orders-dev apply -f infra/k8s/worker-deployment.yaml
kubectl -n orders-dev apply -f infra/k8s/api-deployment.yaml
```

### 3. Secrets per environment

Secrets live in the secret manager, never in the config map and never in git.
Create the secret set for each environment and reference it from the deployment,
as the deployments already do with `secretKeyRef`.

```bash
kubectl -n orders-dev create secret generic orders-db \
  --from-literal=password='REPLACE_FROM_SECRET_MANAGER'
```

### 4. GitHub Environments for the deploy workflow

The deploy workflow takes an `environment` input. Configure matching GitHub
Environments under repository Settings, Environments:

- Create `dev`, `staging` and `prod`.
- Store per-environment secrets and variables on each environment.
- Add protection rules. For prod, require a named reviewer and, if used, a wait
  timer. This is the human-in-the-loop control for promotion to production.

The deploy workflow then runs against the chosen environment and inherits its
secrets and protection rules.

## Promotion flow

1. Merge to main deploys to dev automatically.
2. Validate in dev: service level indicators healthy, smoke tests pass.
3. Promote the same build to staging. Run integration and contract tests.
4. Promote to prod through the GitHub Environment that requires a named approver
   and a change record. Follow the deployment runbook for sequencing and rollback.

## Teardown

Non-prod environments can be destroyed to save cost. Never destroy prod from a
local shell. Use the pipeline and the change process.

```bash
terraform workspace select dev
terraform destroy -var "environment=dev"
```
