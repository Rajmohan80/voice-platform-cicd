# A private store for the container images (agent, ACP, MCP servers).
resource "google_artifact_registry_repository" "images" {
  location      = var.region
  repository_id = "voice-platform"
  format        = "DOCKER"
  description   = "Container images for the voice automation platform"

  depends_on = [google_project_service.enabled]
}
