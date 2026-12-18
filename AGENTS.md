# AGENTS.md

## Context
- Python 3.9+ social content engine for ReLoved.
- `src/reloved_engine/`: core implementation.
- `scripts/`: operational entry points.
- `README.md`: setup, capabilities and daily workflows.
- `docs/WEEKLY_RUNBOOK.md`: weekly operations and recovery.
- `GOAL.md`: historical acceptance criteria and delivery evidence.
- Read only the documentation relevant to the task.
- Prefer current implementation over historical status reports.

## Working efficiently
- Start with `git status --short --branch`.
- Use targeted searches and file reads.
- Reuse `.venv` and existing dependencies.
- Avoid scanning generated assets, `jobs/`, `data/`
  and caches unless investigating a specific job.
- Keep changes scoped and preserve existing user changes.
- Preserve deterministic planning and job immutability.
- Use `reloved_engine.market_config` for market settings.

## Validation
From the repository root, using the existing virtualenv:
- `.venv/bin/python -m pytest -q`
- `.venv/bin/ruff check .`
- `.venv/bin/mypy src`
- `.venv/bin/reloved --help`
- `.venv/bin/python -m build --wheel` for packaging changes.
- `git diff --check`

During iteration, run the relevant tests first.
Use the affected quality gates before completion.
Use documented dry-run workflows for operational validation.
Avoid altering existing jobs or metrics during tests.

## Operational safety
- Follow the weekly runbook for approved workflows.
- Use the README for daily carousel and Reel operations.
- Default to local, non-billable validation.
- Never expose credentials or tokens.
- Require explicit authorisation for billable image generation,
  live publishing, hosting deployments or automatic approvals.
- Never deploy social assets to the main app's default
  Firebase Hosting site.
- Preserve human review and platform approval requirements.
- Check publication receipts before retrying.
- Do not force regeneration or republication without approval.
- No commits or pushes without explicit authorisation.

## Session continuity
For multi-step or unfinished tasks, maintain a short
checkpoint outside tracked files, or in the final response:
objective, branch, changed files, decisions, checks,
blockers and exact next action.

For operational jobs, also record the job path, seed,
completed stages and publication receipt paths.
Inspect existing state before resuming; use `--resume-job`
only with supported runners and valid jobs.

## Completion
Report changes, validation results and remaining risks
concisely. Update existing documentation only when
behaviour or operational procedures change.
