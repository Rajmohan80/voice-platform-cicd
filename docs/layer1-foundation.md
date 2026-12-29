# Layer 1: Foundation

Folder: `terraform/foundation/`. State path in the bucket: `foundation`.

## What it builds

| File | Builds | Why |
|---|---|---|
| `versions.tf` | Pins Terraform and the Google provider | Same result for everyone, every time |
| `backend.tf` | Points at the Layer 0 state bucket | Terraform's memory. The bucket name is passed at `init`, not written in git |
| `variables.tf` | `project_id`, `region`, `github_repo` | Reusable code, no real values committed |
| `apis.tf` | Enables 10 Google services | Services are off until switched on |
| `registry.tf` | Artifact Registry repo `voice-platform` | Private home for container images |
| `service_accounts.tf` | `tf-plan` (read-only) and `tf-apply` (can change) | Pull requests can look but never change |
| `github_oidc.tf` | Workload Identity Federation for GitHub | CI logs in with a short-lived token, no stored key |
| `outputs.tf` | Provider name, account emails, registry path | Values we copy into GitHub later |

## The security design in one picture

```
GitHub Actions run
   |  presents a short-lived signed token (OIDC)
   v
Gate 1  Provider condition: repository must equal Rajmohan80/voice-platform-cicd
   |
   +-- any branch or pull request  -> may act as tf-plan  (read-only)
   +-- ONLY refs/heads/main        -> may act as tf-apply (can change)
```

- A pull request run carries ref `refs/pull/N/merge`, so it can never become `tf-apply`.
- `main` is protected by the ruleset, so reaching `main` needs a pull request and a green check.
- Later we add a GitHub environment with you as required reviewer, so apply also waits for your approval.

## Known trade-offs (say these in an interview)

- `tf-apply` holds `projectIamAdmin`, which means it could grant itself more rights. We accept that for a lab, and the
  control is the approval gate plus main-only access. A production setup would split IAM changes into a separate, more
  tightly guarded pipeline.
- `tf-plan` has read-only access to state, so CI plans must run with `-lock=false`.
- The first apply of this layer is done by you from Cloud Shell. The pipeline identities don't exist yet, so someone
  with owner rights has to create them once.

## Run order (summary)

1. `export TF_VAR_project_id=$(gcloud config get-value project)`
2. `terraform init -backend-config="bucket=${TF_VAR_project_id}-tfstate" -backend-config="prefix=foundation"`
3. `terraform fmt -check` and `terraform validate`
4. `terraform plan` and read it
5. Pull request, green check, merge
6. `terraform apply`
7. `terraform output`, then store the outputs as GitHub repository variables

## Cost

APIs, service accounts and Workload Identity Federation are free. The registry charges a little per stored image, and it is empty now.
