# The agent service on Cloud Run. Runs the container image we pushed by hand.
locals {
  # environment variable name -> secret drawer it is read from at start time
  agent_secrets = {
    WEBEX_BOT_TOKEN     = "webex-bot-token"
    WEBHOOK_SECRET      = "webex-webhook-secret"
    GROQ_API_KEY        = "groq-api-key"
    WEBEX_CLIENT_ID     = "webex-client-id"
    WEBEX_CLIENT_SECRET = "webex-client-secret"
    WEBEX_REFRESH_TOKEN = "webex-refresh-token"
    WXCC_ORG_ID         = "wxcc-org-id"
  }
}

resource "google_cloud_run_v2_service" "agent" {
  name                = "voice-platform-agent"
  location            = "asia-south1"
  deletion_protection = false

  template {
    service_account = google_service_account.agent_runtime.email

    # Scale to zero when idle (no cost), never more than one copy (no surprises).
    scaling {
      min_instance_count = 0
      max_instance_count = 1
    }

    containers {
      image = "asia-south1-docker.pkg.dev/${var.project_id}/voice-platform/agent:v3"

      resources {
        cpu_idle = true
        limits = {
          cpu    = "1"
          memory = "256Mi"
        }
      }

      env {
        name  = "WXCC_API_BASE"
        value = "https://api.wxcc-us1.cisco.com"
      }

      dynamic "env" {
        for_each = local.agent_secrets
        content {
          name = env.key
          value_source {
            secret_key_ref {
              secret  = env.value
              version = "latest"
            }
          }
        }
      }
    }
  }

  depends_on = [
    google_project_service.enabled,
    google_secret_manager_secret_iam_member.runtime_reads_secret,
  ]

  # Google fills in a service-level scaling block itself; ignore that harmless noise.
  lifecycle {
    ignore_changes = [scaling]
  }
}

# Webex must be able to reach the webhook address, so the door is open to the
# internet. Every webhook call is rejected unless its signature is valid, and
# nothing in the agent can change the contact center.
resource "google_cloud_run_v2_service_iam_member" "public_invoker" {
  name     = google_cloud_run_v2_service.agent.name
  location = google_cloud_run_v2_service.agent.location
  role     = "roles/run.invoker"
  member   = "allUsers"
}

# The address of the service.
output "agent_url" {
  value = google_cloud_run_v2_service.agent.uri
}
