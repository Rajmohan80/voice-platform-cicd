# The identity the agent runtime will run as. It gets the minimum it needs.
resource "google_service_account" "agent_runtime" {
  account_id   = "agent-runtime"
  display_name = "Agent runtime (Cloud Run)"
  depends_on   = [google_project_service.enabled]
}

# It may read each secret drawer, and nothing else in Secret Manager.
resource "google_secret_manager_secret_iam_member" "runtime_reads_secret" {
  for_each  = google_secret_manager_secret.slots
  secret_id = each.value.secret_id
  role      = "roles/secretmanager.secretAccessor"
  member    = "serviceAccount:${google_service_account.agent_runtime.email}"
}

# It may read and write Firestore data (not manage the database).
resource "google_project_iam_member" "runtime_firestore" {
  project = var.project_id
  role    = "roles/datastore.user"
  member  = "serviceAccount:${google_service_account.agent_runtime.email}"
}

# One Firestore database, in Mumbai. The location cannot be changed later.
resource "google_firestore_database" "main" {
  project                 = var.project_id
  name                    = "(default)"
  location_id             = "asia-south1"
  type                    = "FIRESTORE_NATIVE"
  delete_protection_state = "DELETE_PROTECTION_ENABLED"
  depends_on              = [google_project_service.enabled]
}