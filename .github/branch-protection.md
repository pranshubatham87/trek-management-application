# Branch Protection Setup

GitHub branch protection rules cannot be committed as code — they are configured
in the repository **Settings → Branches** tab, or via the GitHub CLI commands below.

Run these once after pushing the workflows to GitHub.

## Required: GitHub CLI

```bash
gh auth login
```

## Protect `main`

```bash
gh api repos/{owner}/{repo}/branches/main/protection \
  --method PUT \
  --field required_status_checks='{"strict":true,"contexts":["Backend · Lint","Backend · Test","Frontend · Unit Tests","Frontend · Build","Docker · Build"]}' \
  --field enforce_admins=true \
  --field required_pull_request_reviews='{"required_approving_review_count":1,"dismiss_stale_reviews":true,"require_code_owner_reviews":true}' \
  --field restrictions=null \
  --field allow_force_pushes=false \
  --field allow_deletions=false
```

Replace `{owner}` and `{repo}` with your GitHub username and repository name.

## What this enforces

| Rule | Setting |
|---|---|
| Required CI checks | lint-backend, test-backend, test-frontend, build-frontend, docker-build |
| Strict status checks | Branch must be up to date with main before merging |
| Required reviewers | 1 (CODEOWNERS) |
| Dismiss stale reviews | Yes — a new push re-requires approval |
| Require CODEOWNER review | Yes |
| Allow force push | **No** |
| Allow branch deletion | **No** |

## GitHub Secrets to configure

Go to **Settings → Secrets and variables → Actions** and add:

| Secret | Description |
|---|---|
| `DEPLOY_HOST` | IP or hostname of the production server |
| `DEPLOY_USER` | SSH user on the server |
| `DEPLOY_SSH_KEY` | Private SSH key (RSA or Ed25519) |
| `DEPLOY_PATH` | Path to the compose project on the server, e.g. `/srv/trek-together` |
| `POSTGRES_PASSWORD` | Strong password forwarded to docker compose on deploy |
| `GRAFANA_PASSWORD` | Grafana admin password forwarded on deploy |

## GitHub Environment

Create a **production** environment at **Settings → Environments**:

- Required reviewers: yourself
- Deployment branches: `main` only
- This creates an approval gate before the deploy job runs

## GHCR image visibility

After the first CD run, make the packages public (or leave private for private repos):

```
Settings → Packages → trek-backend → Package settings → Change visibility
```
