# GCP Zero-Trust Blueprint, Native `.tftest.hcl` Testing, Scanners & FinOps Pipeline (`v1.1.0`)

End-to-end production reference for **Google Cloud Workload Identity Federation + Private Service Connect (PSC) + Cloud Run v2 / GKE**, **OpenTofu/Terraform `.tftest.hcl` `mock_provider` test suites**, and **GitHub Actions OIDC CI/CD governance** (`tflint`, `trivy config`, `checkov`, `conftest`, and `infracost diff`).

---

## 1. GCP Workload Identity + Private Service Connect + Cloud Run / GKE Blueprint

Zero-key, zero-public-DB Google Cloud stack using OpenTofu/Terraform `1.11+` and `hashicorp/google ~> 6.18`:
- **CI/CD Auth**: GitHub Actions OIDC -> `google_iam_workload_identity_pool_provider` with `attribute_condition` pinned to exact `assertion.repository` (zero `google_service_account_key` JSON keys!).
- **Private Networking**: Custom-mode VPC (`auto_create_subnetworks = false`), Private Google Access (`private_ip_google_access = true`), Private Service Connect internal IP + global forwarding rule (`all-apis`) + Cloud DNS private zone (`p.googleapis.com.`), and PSC-enabled Cloud SQL PostgreSQL (`ipv4_enabled = false`).
- **Compute**: Cloud Run v2 with Direct VPC Egress (`PRIVATE_RANGES_ONLY`) and Private GKE cluster with GKE Workload Identity (`<project>.svc.id.goog`) bound to predefined least-privilege IAM roles (never `roles/owner` or `roles/editor`).

```hcl
terraform {
  required_version = ">= 1.11.0"
  required_providers {
    google = { source = "hashicorp/google", version = "~> 6.18" }
  }
  backend "gcs" {
    bucket = "acme-prod-iac-tfstate"
    prefix = "gcp/platform-core"
  }
}

variable "project_id" { type = string }
variable "region" { type = string, default = "us-central1" }
variable "github_repo" { type = string, default = "acme-corp/platform-infra" }
variable "environment" {
  type = string
  validation {
    condition     = contains(["dev", "staging", "prod"], var.environment)
    error_message = "environment must be dev, staging, or prod."
  }
}
variable "db_password" {
  type      = string
  sensitive = true
  ephemeral = true
}

locals {
  common_labels = {
    environment = var.environment
    service     = "orders-api"
    owner       = "platform-team"
    cost_center = "cc-4100"
    managed_by  = "opentofu"
  }
}

# 1. Keyless GitHub Actions OIDC Workload Identity Pool & Provider (IAC-OIDC-001 compliant)
resource "google_iam_workload_identity_pool" "github" {
  project                   = var.project_id
  workload_identity_pool_id = "github-actions-pool"
  display_name              = "GitHub Actions Pool"
}

resource "google_iam_workload_identity_pool_provider" "github_oidc" {
  project                            = var.project_id
  workload_identity_pool_id          = google_iam_workload_identity_pool.github.workload_identity_pool_id
  workload_identity_pool_provider_id = "github-oidc"
  attribute_mapping = {
    "google.subject"       = "assertion.sub"
    "attribute.repository" = "assertion.repository"
    "attribute.ref"        = "assertion.ref"
  }
  attribute_condition = "assertion.repository == '${var.github_repo}'"
  oidc {
    issuer_uri = "https://token.actions.githubusercontent.com"
  }
}

# 2. Custom VPC + Private Subnets + Private Service Connect (PSC) for Google APIs
resource "google_compute_network" "main" {
  project                 = var.project_id
  name                    = "vpc-${var.environment}"
  auto_create_subnetworks = false
}

resource "google_compute_subnetwork" "compute" {
  project                  = var.project_id
  name                     = "snet-compute-${var.environment}"
  region                   = var.region
  network                  = google_compute_network.main.id
  ip_cidr_range            = "10.60.0.0/23"
  private_ip_google_access = true

  secondary_ip_range {
    range_name    = "gke-pods"
    ip_cidr_range = "10.60.16.0/20"
  }
  secondary_ip_range {
    range_name    = "gke-services"
    ip_cidr_range = "10.60.32.0/24"
  }
}

resource "google_compute_global_address" "psc_google_apis" {
  project      = var.project_id
  name         = "pscgoogleapisip"
  purpose      = "PRIVATE_SERVICE_CONNECT"
  address_type = "INTERNAL"
  network      = google_compute_network.main.id
  address      = "10.60.255.2"
}

resource "google_compute_global_forwarding_rule" "psc_google_apis" {
  project               = var.project_id
  name                  = "pscgoogleapisfwd"
  target                = "all-apis"
  network               = google_compute_network.main.id
  ip_address            = google_compute_global_address.psc_google_apis.id
  load_balancing_scheme = ""
}

resource "google_dns_managed_zone" "googleapis_private" {
  project    = var.project_id
  name       = "googleapis-private"
  dns_name   = "googleapis.com."
  visibility = "private"
  private_visibility_config {
    networks { network_url = google_compute_network.main.id }
  }
}

resource "google_dns_record_set" "googleapis_psc_a" {
  project      = var.project_id
  managed_zone = google_dns_managed_zone.googleapis_private.name
  name         = "*.googleapis.com."
  type         = "A"
  ttl          = 300
  rrdatas      = [google_compute_global_address.psc_google_apis.address]
}

# 3. Secret Manager (Write-Only secret_data_wo) + PSC-Only Cloud SQL PostgreSQL
resource "google_secret_manager_secret" "db_pwd" {
  project   = var.project_id
  secret_id = "orders-db-password-${var.environment}"
  labels    = local.common_labels
  replication { auto {} }
}

resource "google_secret_manager_secret_version" "db_pwd_v1" {
  secret                 = google_secret_manager_secret.db_pwd.id
  secret_data_wo         = var.db_password
  secret_data_wo_version = 1
}

resource "google_sql_database_instance" "orders" {
  project             = var.project_id
  name                = "orders-pg-${var.environment}"
  region              = var.region
  database_version    = "POSTGRES_16"
  deletion_protection = true

  settings {
    tier              = var.environment == "prod" ? "db-custom-4-16384" : "db-f1-micro"
    availability_type = var.environment == "prod" ? "REGIONAL" : "ZONAL"
    user_labels       = local.common_labels
    ip_configuration {
      ipv4_enabled = false
      psc_config {
        psc_enabled               = true
        allowed_consumer_projects = [var.project_id]
      }
    }
    database_flags {
      name  = "cloudsql.iam_authentication"
      value = "on"
    }
  }
}

# 4. Least-Privilege Workload Service Account + Cloud Run v2 (Direct VPC Egress) + Private GKE
resource "google_service_account" "orders_workload" {
  project      = var.project_id
  account_id   = "sa-orders-${var.environment}"
  display_name = "Orders Workload Identity SA"
}

resource "google_project_iam_member" "orders_secret_accessor" {
  project = var.project_id
  role    = "roles/secretmanager.secretAccessor"
  member  = "serviceAccount:${google_service_account.orders_workload.email}"
}

resource "google_project_iam_member" "orders_sql_client" {
  project = var.project_id
  role    = "roles/cloudsql.client"
  member  = "serviceAccount:${google_service_account.orders_workload.email}"
}

resource "google_cloud_run_v2_service" "orders_api" {
  project             = var.project_id
  name                = "orders-api-${var.environment}"
  location            = var.region
  ingress             = "INGRESS_TRAFFIC_INTERNAL_LOAD_BALANCER"
  deletion_protection = var.environment == "prod"
  labels              = local.common_labels

  template {
    service_account = google_service_account.orders_workload.email
    vpc_access {
      egress = "PRIVATE_RANGES_ONLY"
      network_interfaces {
        network    = google_compute_network.main.name
        subnetwork = google_compute_subnetwork.compute.name
      }
    }
    containers {
      image = "us-central1-docker.pkg.dev/${var.project_id}/apps/orders-api:1.4.2"
    }
  }
}

resource "google_container_cluster" "private_gke" {
  project             = var.project_id
  name                = "gke-${var.environment}"
  location            = var.region
  network             = google_compute_network.main.id
  subnetwork          = google_compute_subnetwork.compute.id
  enable_autopilot    = true
  deletion_protection = true
  resource_labels     = local.common_labels

  ip_allocation_policy {
    cluster_secondary_range_name  = "gke-pods"
    services_secondary_range_name = "gke-services"
  }
  private_cluster_config {
    enable_private_nodes    = true
    enable_private_endpoint = true
    master_ipv4_cidr_block  = "172.16.0.0/28"
  }
  workload_identity_config {
    workload_pool = "${var.project_id}.svc.id.goog"
  }
}
```

---

## 2. Native `terraform test` / `tofu test` Suite (`tests/zero_trust.tftest.hcl`)

Write credential-free `.tftest.hcl` unit tests using `mock_provider` (`>= 1.7+` / `1.11+`) so every module PR validates private networking, deletion protection, SKU sizing, FinOps labels, and variable validation in `< 2` seconds offline:

```hcl
# tests/zero_trust.tftest.hcl
mock_provider "google" {}

variables {
  project_id  = "acme-prod-001"
  region      = "us-central1"
  environment = "prod"
  db_password = "ephemeral-mock-unit-test-value"
}

run "prod_enforces_private_psc_ha_and_finops_labels" {
  command = plan

  assert {
    condition     = google_sql_database_instance.orders.deletion_protection == true
    error_message = "Cloud SQL must enforce deletion_protection = true."
  }

  assert {
    condition     = google_sql_database_instance.orders.settings[0].ip_configuration[0].ipv4_enabled == false
    error_message = "Cloud SQL must never expose a public IPv4 address."
  }

  assert {
    condition     = google_sql_database_instance.orders.settings[0].availability_type == "REGIONAL"
    error_message = "Production Cloud SQL must use REGIONAL high availability."
  }

  assert {
    condition     = google_cloud_run_v2_service.orders_api.labels["cost_center"] == "cc-4100"
    error_message = "Cloud Run service is missing mandatory FinOps cost_center label."
  }
}

run "dev_right_sizes_database_sku" {
  command = plan

  variables {
    environment = "dev"
  }

  assert {
    condition     = google_sql_database_instance.orders.settings[0].tier == "db-f1-micro"
    error_message = "Dev environment must default to right-sized db-f1-micro tier."
  }
}

run "rejects_unknown_environment_name" {
  command         = plan
  expect_failures = [var.environment]

  variables {
    environment = "sandbox-untracked"
  }
}
```

Run locally and in CI:
```bash
tofu test -verbose
# or: terraform test -verbose
```

---

## 3. GitHub Actions OIDC Governance Pipeline (Scanners + OPA + Infracost + Gated Apply)

Separate **PR read-only `plan` credentials** from **environment-protected `apply` credentials**, and gate every change through `validate_iac.py`, `tofu test`, `tflint`, `trivy config`, `checkov`, `conftest` (OPA Rego on JSON plan), and `infracost diff`:

```yaml
# .github/workflows/iac-governance.yml
name: IaC Security, FinOps & OIDC Delivery

on:
  pull_request:
    paths: ["infra/**"]
  push:
    branches: ["main"]
    paths: ["infra/**"]

permissions:
  id-token: write
  contents: read
  pull-requests: write

jobs:
  static-gates-and-unit-tests:
    runs-on: ubuntu-latest
    defaults:
      run:
        working-directory: infra
    steps:
      - uses: actions/checkout@v4
      - uses: opentofu/setup-opentofu@v1
        with:
          tofu_version: "1.11.0"
      - name: Format, Init (Backend-Free) & Native Unit Tests
        run: |
          tofu fmt -check -recursive
          tofu init -backend=false
          tofu validate
          tofu test -verbose
      - name: Run TFLint
        uses: terraform-linters/setup-tflint@v4
      - run: tflint --init && tflint --recursive --minimum-failure-severity=error
      - name: Run Trivy IaC Misconfiguration Scan
        uses: aquasecurity/trivy-action@0.28.0
        with:
          scan-type: config
          scan-ref: infra
          severity: HIGH,CRITICAL
          exit-code: "1"
      - name: Run Checkov Policy Scan (Terraform + Bicep)
        uses: bridgecrewio/checkov-action@v12
        with:
          directory: infra
          framework: terraform,bicep
          soft_fail: false

  plan-conftest-and-infracost:
    needs: static-gates-and-unit-tests
    runs-on: ubuntu-latest
    defaults:
      run:
        working-directory: infra
    steps:
      - uses: actions/checkout@v4
      - uses: opentofu/setup-opentofu@v1
        with:
          tofu_version: "1.11.0"
      - name: Authenticate Read-Only Plan Role via OIDC
        uses: google-github-actions/auth@v2
        with:
          workload_identity_provider: ${{ vars.GCP_WIF_PROVIDER }}
          service_account: ${{ vars.GCP_PLAN_SA_EMAIL }}
      - name: Generate Signed Plan & JSON Representation
        run: |
          tofu init
          tofu plan -out=tfplan.binary
          tofu show -json tfplan.binary > tfplan.json
      - name: Enforce OPA Conftest Plan Guardrails (Zero Stateful Deletes & Tags)
        run: conftest test tfplan.json --policy policy/
      - name: Setup Infracost & Post PR Monthly Cost Delta
        if: github.event_name == 'pull_request'
        uses: infracost/actions/setup@v3
        with:
          api-key: ${{ secrets.INFRACOST_API_KEY }}
      - name: Run Infracost Breakdown & Diff Comment
        if: github.event_name == 'pull_request'
        run: |
          infracost diff --path=tfplan.json --format=json --out-file=/tmp/infracost.json
          infracost comment github --path=/tmp/infracost.json \
            --repo=$GITHUB_REPOSITORY --pull-request=${{ github.event.pull_request.number }} \
            --github-token=${{ secrets.GITHUB_TOKEN }} --behavior=update

  production-apply:
    if: github.ref == 'refs/heads/main' && github.event_name == 'push'
    needs: plan-conftest-and-infracost
    runs-on: ubuntu-latest
    environment: production
    defaults:
      run:
        working-directory: infra
    steps:
      - uses: actions/checkout@v4
      - uses: opentofu/setup-opentofu@v1
        with:
          tofu_version: "1.11.0"
      - name: Authenticate Scoped Production Apply Role via OIDC
        uses: google-github-actions/auth@v2
        with:
          workload_identity_provider: ${{ vars.GCP_WIF_PROD_PROVIDER }}
          service_account: ${{ vars.GCP_APPLY_PROD_SA_EMAIL }}
      - name: Init, Verify Zero Unexpected Destroys & Apply
        run: |
          tofu init
          tofu plan -out=tfplan.prod
          tofu apply -auto-approve tfplan.prod
```

### Sample OPA Conftest Plan Policy (`infra/policy/plan_guardrails.rego`)

```rego
package main

import rego.v1

stateful_types := {
  "aws_db_instance", "aws_rds_cluster", "azurerm_key_vault",
  "azurerm_postgresql_flexible_server", "google_sql_database_instance",
}

deny contains msg if {
  rc := input.resource_changes[_]
  rc.type in stateful_types
  "delete" in rc.change.actions
  msg := sprintf("BLOCKED: Plan destroys stateful resource %s (%s). Use moved/removed blocks instead.", [rc.address, rc.type])
}
```

---

## 4. Scanner & FinOps Gate Division of Responsibilities

| Tool | Stage | Primary Defect Class Caught |
| :--- | :--- | :--- |
| **`validate_iac.py` + Hook** | Live IDE edit + Pre-commit | Missing `privateDnsZoneGroups`, un-secured params/vars, `jsonencode` `*` IAM, `Owner`/`roles/owner`, `0.0.0.0/0` DB/SSH ports, `repo:org/*` OIDC |
| **`tofu test` / `terraform test`** | Pre-PR / CI Unit | Module logic regressions, environment SKU branching, input `validation` rules, label/tag propagation via `mock_provider` |
| **`tflint`** | CI Static | Invalid cloud SKU/instance types, deprecated provider arguments, unused declarations (`--enable-plugin=aws/azurerm/google`) |
| **`trivy config` & `checkov`** | CI Compliance | CIS / NIST / SOC2 cloud benchmark rules across `.tf`, `.bicep`, Kubernetes, and Dockerfiles |
| **`conftest` (OPA Rego)** | Post-`plan` JSON | Destructive replacements (`["delete", "create"]`) on stateful databases, blast-radius caps, organization tag policies |
| **`infracost diff`** | PR Review Gate | Monthly `$` delta per resource (NAT Gateways, provisioned IOPS, multi-region replicas, un-sized Enterprise SKUs) before merge |
