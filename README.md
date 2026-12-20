# `egeengin/.github` — Central GitHub Pro Orchestrator

This public repository centralizes reusable GitHub Actions workflows and account-wide repository hygiene automation for `egeengin`.

## Reusable Workflows

- **Node.js CI** (`.github/workflows/reusable-node-ci.yml`): Typecheck, lint, unit tests, build, and cached Playwright E2E (artifacts uploaded only on failure, 5-day retention).
- **Python CI** (`.github/workflows/reusable-python-ci.yml`): Pip-cached `ruff` + `pytest` with 10-minute timeout.
- **Scheduled Browser Smoke** (`.github/workflows/reusable-browser-scheduled.yml`): Commit-gated weekly browser matrix (skips if no commits landed in the lookback window) with Playwright browser caching.
- **LaTeX PDF Build** (`.github/workflows/reusable-latex-build.yml`): On-demand (`workflow_dispatch`) PDF compilation with 14-day artifact retention.

## Account-Wide Sync (`scripts/sync_github_pro.py`)

```bash
# Read-only audit across all repos
python3 scripts/sync_github_pro.py --audit

# Apply Dependabot alerts/fixes, public secret scanning + push protection,
# protect-main rulesets on active repos, and archive stale repos
python3 scripts/sync_github_pro.py --apply --archive-before 2023-06-01
```
