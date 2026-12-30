# The agent service on Cloud Run. Runs the container image we pushed by hand.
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
      image = "asia-south1-docker.pkg.dev/${var.project_id}/voice-platform/agent:v1"

      resources {
        cpu_idle = true
        limits = {
          cpu    = "1"
          memory = "256Mi"
        }
      }
    }
  }

  depends_on = [google_project_service.enabled]

  # Google fills in a service-level scaling block itself; ignore that harmless noise.
  lifecycle {
    ignore_changes = [scaling]
  }
}

# The address of the service. No public access is granted: callers need a login.
output "agent_url" {
  value = google_cloud_run_v2_service.agent.uri
}