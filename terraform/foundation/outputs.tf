# Values we will paste into GitHub (as repository variables, not secrets) later.
output "workload_identity_provider" {
  description = "Goes into the GitHub workflow as workload_identity_provider."
  value       = google_iam_workload_identity_pool_provider.github.name
}

output "tf_plan_service_account" {
  value = google_service_account.tf_plan.email
}

output "tf_apply_service_account" {
  value = google_service_account.tf_apply.email
}

output "registry_path" {
  value = "${var.region}-docker.pkg.dev/${var.project_id}/${google_artifact_registry_repository.images.repository_id}"
}
