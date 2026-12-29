# Workload Identity Federation: GitHub Actions proves who it is with a short-lived
# token, and Google lets it act as a service account. No password or key file exists.
resource "google_iam_workload_identity_pool" "github" {
  workload_identity_pool_id = "github"
  display_name              = "GitHub Actions"

  depends_on = [google_project_service.enabled]
}

resource "google_iam_workload_identity_pool_provider" "github" {
  workload_identity_pool_id          = google_iam_workload_identity_pool.github.workload_identity_pool_id
  workload_identity_pool_provider_id = "github-oidc"
  display_name                       = "GitHub OIDC"

  # Facts from GitHub's token that we make available to IAM rules.
  attribute_mapping = {
    "google.subject"       = "assertion.sub"
    "attribute.repository" = "assertion.repository"
    "attribute.repo_ref"   = "assertion.repository + '/' + assertion.ref"
  }

  # Gate 1: tokens from any other repository are rejected outright.
  attribute_condition = "assertion.repository == '${var.github_repo}'"

  oidc {
    issuer_uri = "https://token.actions.githubusercontent.com"
  }
}

# Gate 2a: pull requests (and any branch of this repo) may act as tf-plan only.
resource "google_service_account_iam_member" "plan_from_repo" {
  service_account_id = google_service_account.tf_plan.name
  role               = "roles/iam.workloadIdentityUser"
  member             = "principalSet://iam.googleapis.com/${google_iam_workload_identity_pool.github.name}/attribute.repository/${var.github_repo}"
}

# Gate 2b: only a run on the main branch may act as tf-apply.
# A pull request run has ref refs/pull/N/merge, so it can never use tf-apply.
resource "google_service_account_iam_member" "apply_from_main" {
  service_account_id = google_service_account.tf_apply.name
  role               = "roles/iam.workloadIdentityUser"
  member             = "principalSet://iam.googleapis.com/${google_iam_workload_identity_pool.github.name}/attribute.repo_ref/${var.github_repo}/refs/heads/main"
}
