# Where Terraform keeps its memory (the state): the private bucket from Layer 0.
# The bucket name is NOT written here. It is passed at "terraform init" time,
# so the project ID stays out of git:
#   terraform init -backend-config="bucket=<project-id>-tfstate" -backend-config="prefix=foundation"
terraform {
  backend "gcs" {}
}
