# GitHub Repository Auditor

Automated Python script and GitHub Actions workflow that polls the authenticated user's **public** GitHub repositories for commits from the previous 24 hours and appends deduplicated daily summaries to [`audit.md`](audit.md).

## How It Works

1. `.github/workflows/run-audit.yml` runs on a schedule (`17 1,7,13 * * *` UTC — `09:17`, `15:17`, and `21:17` `Asia/Manila` / UTC+8) and via manual `workflow_dispatch`.
2. `audit.py` calls `https://api.github.com/user/repos?per_page=100&sort=updated&visibility=public`, explicitly skips any repository where `private` is truthy or `visibility` is not `"public"` (or `None`), and exits non-zero (`sys.exit(1)`) on GitHub API or network errors.
3. For each public repository, it queries commits since `now - 24h` (UTC), extracts the first line of each commit message and 7-character SHA, and deduplicates against SHAs already recorded in `audit.md`.
4. New commits are appended under `## Activity for YYYY-MM-DD` (in `Asia/Manila` time), replacing the `*No commits recorded across repositories today.*` placeholder if commits appear later the same day.
5. In CI, changes to `audit.md` are committed and pushed using an ephemeral `http.https://github.com/.extraheader` authorization header (`persist-credentials: false`).

## Repository Layout

- `audit.py` — Standalone auditor script (`requests` dependency)
- `audit.md` — Generated append-only daily activity log
- `.github/workflows/run-audit.yml` — Scheduled and manual GitHub Actions workflow

## Setup & Local Usage

### GitHub Actions

1. Fork or clone this repository.
2. *(Optional)* Create a repository secret named `GH_PAT` (Settings > Secrets and variables > Actions) if you want a Personal Access Token used instead of the default `GITHUB_TOKEN` (`${{ secrets.GH_PAT || github.token }}`).
3. Ensure workflow permissions allow `contents: write` (configured in `run-audit.yml`). Trigger manually from the **Actions** tab or wait for the next scheduled cron run.

### Running Locally

Requires Python 3.10+ and `requests`:

```bash
pip install requests
GH_PAT="<your-token>" TZ=Asia/Manila python audit.py
```

### Environment Variables

- `GH_PAT` / `GITHUB_TOKEN` — GitHub token sent as `Authorization: token <TOKEN>` (falls back to `GITHUB_TOKEN` if `GH_PAT` is unset)
- `TZ` — Timezone used by the workflow (`Asia/Manila`); `audit.py` explicitly formats `## Activity for YYYY-MM-DD` in `UTC+8` (`PHT`)

## Security & Privacy Notes

- **Public-Only Guarantee:** `audit.py` requests `visibility=public` and performs a second defensive check (`if repo.get('private') or repo.get('visibility') not in (None, 'public')`) so private repository names and commit messages are never logged to `audit.md`.
- **Fail-Closed API Handling:** Non-200 responses or network failures from `/user/repos` terminate with exit code `1` rather than writing partial error output.
