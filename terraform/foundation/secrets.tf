locals {
  secret_names = [
    "groq-api-key",
    "google-ai-studio-key",
    "webex-client-id",
    "webex-client-secret",
    "webex-refresh-token",
    "acp-api-token",
    "webex-bot-token",
    "webex-webhook-secret",
    "github-bot-token",
    "wxcc-org-id",
  ]
}

# Empty drawers only. Values are added by hand and never stored in Terraform.
resource "google_secret_manager_secret" "slots" {
  for_each  = toset(local.secret_names)
  secret_id = each.value

  labels = {
    managed-by = "terraform"
  }

  replication {
    user_managed {
      replicas {
        location = "asia-south1"
      }
    }
  }

  depends_on = [google_project_service.enabled]
}