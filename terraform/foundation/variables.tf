variable "project_id" {
  description = "The GCP project to build in. Pass with TF_VAR_project_id, never commit a value."
  type        = string
}

variable "region" {
  description = "Default region for regional resources."
  type        = string
  default     = "asia-south1"
}

variable "github_repo" {
  description = "The only GitHub repository allowed to authenticate to GCP (owner/name)."
  type        = string
  default     = "Rajmohan80/voice-platform-cicd"
}
