# Changelog

## v0.1.2

- Added repository-level `AGENTS.md` to document project context and maintenance guardrails.
- Split the connector implementation into a package with separate modules for Facebook, Instagram, Telegram, WAHA and WhatsApp Cloud, plus shared base and Meta modules.
- Preserved the connector factory, existing class imports, configuration, provider payloads and SQLite delivery identity.
- Added regression coverage of the package interface and credential-free imports.

## v0.1.1

- Refactoring of bulletin validation, delivery orchestration, HTTP requests and connector methods.
- Clearer names, type annotations, docstrings and consistently formatted Python code.
- Shared Meta publishing requests; separate single-image and multi-image operations.
- Additional regression tests for provider payloads, preview, retries, ambiguous delivery, source consistency and persisted event identity.
- No changes to the configuration format, SQLite schema, caption templates or connector endpoints.

## v0.1.0

- Initial self-hosted release with optional social connectors, versioned Docker Compose and persistent delivery state.
