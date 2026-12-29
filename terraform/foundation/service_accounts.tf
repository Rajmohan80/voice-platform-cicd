# Two identities for Terraform when it runs in GitHub Actions:
#   tf-plan  read-only, used on pull requests
#   tf-apply can change things, used only after approval, only from main
locals {
  state_bucket = "${var.project_id}-tfstate"

  # Least privilege for apply: only the services this platform uses.
  apply_roles = [
    "roles/serviceusage.serviceUsageAdmin",
    "roles/iam.serviceAccountAdmin",
    "roles/iam.serviceAccountUser",
    "roles/iam.workloadIdentityPoolAdmin",
    "roles/resourcemanager.projectIamAdmin",
    "roles/artifactregistry.admin",
    "roles/secretmanager.admin",
    "roles/run.admin",
    "roles/datastore.owner",
    "roles/viewer",
    "roles/iam.securityReviewer",
  ]
}

resource "google_service_account" "tf_plan" {
  account_id   = "tf-plan"
  display_name = "Terraform plan (read-only, pull requests)"

  depends_on = [google_project_service.enabled]
}

resource "google_service_account" "tf_apply" {
  account_id   = "tf-apply"
  display_name = "Terraform apply (after approval, main only)"

  depends_on = [google_project_service.enabled]
}

# ---- tf-plan: can look at everything, change nothing ----
resource "google_project_iam_member" "plan_viewer" {
  project = var.project_id
  role    = "roles/viewer"
  member  = "serviceAccount:${google_service_account.tf_plan.email}"
}

resource "google_project_iam_member" "plan_security_reviewer" {
  project = var.project_id
  role    = "roles/iam.securityReviewer"
  member  = "serviceAccount:${google_service_account.tf_plan.email}"
}

resource "google_storage_bucket_iam_member" "plan_state_read" {
  bucket = local.state_bucket
  role   = "roles/storage.objectViewer"
  member = "serviceAccount:${google_service_account.tf_plan.email}"
}

# ---- tf-apply: can change what this platform uses ----
resource "google_project_iam_member" "apply_roles" {
  for_each = toset(local.apply_roles)

  project = var.project_id
  role    = each.value
  member  = "serviceAccount:${google_service_account.tf_apply.email}"
}

resource "google_storage_bucket_iam_member" "apply_state_write" {
  bucket = local.state_bucket
  role   = "roles/storage.objectAdmin"
  member = "serviceAccount:${google_service_account.tf_apply.email}"
}
