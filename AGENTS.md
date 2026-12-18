# AGENTS.md — Veneto Weather Alert Publisher

## Purpose and project context

- This is an independent, unofficial self-hosted tool for sharing Regione del Veneto CFD weather bulletins. It does not replace official sources, institutional warnings or emergency channels.
- The users are volunteer civil-protection associations and other maintainers deploying their own instance. Keep the installation simple: Python 3.12, Docker Engine and Docker Compose v2.
- The released baseline for these guardrails is `v0.1.1` (December 18, 2026), which refactored validation, publication, storage and HTTP handling and expanded the regression suite. Treat the current source, tests and documented configuration as authoritative for later changes.
- Preserve the existing functionality unless the maintainer explicitly requests a behavior change. No automatic AI issue agent is configured or requested at this time.

## Development conventions

- Prefer clear names, Python type hints, docstrings for public interfaces and non-obvious decisions, consistent indentation and readable formatting. Keep functions focused and avoid unnecessary dependencies.
- Keep provider-specific behavior separate from bulletin evaluation, persistence, the polling loop and other providers. Use shared code only for genuinely common behavior. The connector interface is `target`, `units(images)`, and `publish(caption, images)`; the factory `connectors.create(name, options)` is the application's entry point.
- Preserve public imports (for example `from weather_alert_publisher.connectors import Facebook`) when reorganizing internals. Importing the package never requires provider credentials.
- Do not silently change documented configuration, template variables, command line arguments, connector names, environment variables, API payloads or endpoints. Document intentional changes and test them.
- Use English for source names and technical comments, Italian for user-facing repository documentation and sample text where the existing files do.
- Keep unrelated edits out of commits. Inspect the current remote branch before editing; preserve concurrent maintainer work. Never force-push or overwrite a published tag.

## Source and alert safety

- Use the official Veneto portal and its machine-readable `BLMultiCfd` JSON; validate origin, bulletin identity/revision, validity interval, selected areas and risk levels. Retain the stable-page check across the two portal reads. Do not infer the association of images to JSON solely from the page snapshot.
- Preserve local timezone `Europe/Rome`, the special interpretation of `24:00`, and the documented handling of today/tomorrow and expired bulletins.
- Do not guess a municipality's alert zone. Keep zone selection explicit and empty by default; no publication from an unconfigured zone or from green/level 0.
- Validate the relevant data before sending. Fail closed if data are missing, malformed, contradictory or stale. Do not invent weather alerts, alter official bulletins or re-upload official images into the repository.
- Cessation is disabled by default; require a dedicated template and evidence of no qualifying risks, not merely expiry. Preserve the existing observed-update behavior unless explicitly requested otherwise.

## Publication safeguards

- All connectors remain optional and disabled by default; initialize a provider only when it is needed. `publishing.dry_run` must default to true.
- `--preview` is read-only with respect to delivery state and must never initialize clients, call social APIs or publish. Offline fixtures and simulated time are allowed only with offline preview. Dry run also must not reserve delivery records or make social API calls.
- Caption templates remain user-configurable with direct access to JSON field names via Jinja2, strict undefined checks and sandboxed rendering. Preserve `config`, `source` and `event` contexts and image order.
- Preserve Facebook single-photo and album publication, Instagram single-image/carousel and login modes (Instagram, Facebook and Unified), WAHA group per-image delivery, official WhatsApp Cloud 1:1 template with one image, and Telegram single-photo/album semantics. Do not claim WAHA is an official Meta API, or that official WhatsApp Cloud in this project can send to existing groups.
- Instagram requires compatible publicly reachable JPEG images. Do not silently transform or host regional media. Provider endpoint/version or permission changes require official documentation verification.
- Distinguish preparatory requests from final publication. Explicit rejection may be retried under configured policy; ambiguous final outcomes or unexpected failures are quarantined. No automatic retry of an unknown delivery. Never publish to a real social network in development tests.
- A failure in one connector should not prevent independent configured connectors from processing.

## Persistence and secrets

- SQLite is the local authoritative delivery state. Preserve its schema and identifiers unless a deliberate migration is agreed. The volume survives upgrades; never remove it to force retries.
- Keep the canonical SHA-256 bulletin fingerprint (sorted matches, JSON `sort_keys=True`), event ID (`number|revision|fingerprint|active`), and destination ID (`connector:sha256(target)[:16]`) compatible with the released baseline.
- Preserve distinct delivery units (`post` or numbered WAHA image messages) and their statuses: sending, sent, failed and unknown. On restart, interrupted sending records become unknown. Never reset a sent/unknown record without explicit, manual reconciliation. Do not run multiple publishers against the same volume.
- Never commit `.env`, real tokens, personal recipient data, session files or databases. Keep credentials in the user's local environment; redact secrets, URLs containing credentials, sensitive recipient IDs and provider response bodies from logs. Tests use synthetic fixtures and mocked requests.

## Tests, deployment and releases

- Run tests after changes from the project root (Linux/macOS):
  ```bash
  pip install -r requirements.txt
  PYTHONPATH=src python -m unittest discover -s tests -v
  ```
- Extend regression tests for changed behavior. Cover provider payloads, local preview, optional credentials, image ordering, source consistency, retries, unknown outcomes and persistent event identity. Never access live Meta/Telegram/WAHA or publish real content during CI.
- Build the local image with Docker Compose; verify the image tag and the internal Python version agree. Do not push an application image to a registry.
- Stable releases use semantic versioning: `MAJOR.MINOR.PATCH`, with Git tag `vMAJOR.MINOR.PATCH` and Docker image `veneto-weather-alert-publisher:vMAJOR.MINOR.PATCH`. For a new release, synchronize `src/weather_alert_publisher/__init__.py`, `docker-compose.yml` and `CHANGELOG.md`. Update documentation when necessary.
- The GitHub Actions workflow runs tests, validates the tag, builds and checks the image, then creates a release on `main` only if the version has not yet been released. Never move an existing release tag. Keep release permissions limited and the release pointed at the tested commit.
- Verify the GitHub Action result and release before reporting success. Disclose skipped tests, lack of live end-to-end testing or any compatibility/performance uncertainty.
