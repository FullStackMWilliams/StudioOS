# Provider-Agnostic Integration Architecture

## Status

This document defines the target boundary for optional integrations. It is an architecture specification, not a claim that provider adapters or remote synchronization are already implemented. In Milestone 2 Phase 1, the native local registry commands and file-based task workflow work without any external service.

## Core owns the workflow

The core should own provider-neutral project and task records, validation, local persistence, permissions, command behavior, and user-visible conflict/error reporting. It must remain usable offline. Provider-specific API fields and IDs must not become required fields in the core project/task schemas.

Current native capabilities are intentionally small:

- `registry init` creates a private local registry; `registry validate` checks it against the tracked JSON Schema.
- A developer can keep tasks as Markdown files created from `templates/task.md` or structured task snapshots/usage events in the local JSONL ledgers, without a task-tracker account.
- `.studioos/` is per-checkout, Git-ignored local data. Git ignore is not access control; users remain responsible for filesystem and backup security.

## Adapter boundary

When integration code is introduced, core use cases should depend on capability-oriented interfaces, not provider SDKs. An adapter implements one or more capabilities such as:

- documentation and knowledge pages (for example Notion or Confluence);
- issues, tasks, and sprints (for example Jira or GitHub Issues);
- source-control operations (for example GitHub);
- communication and notifications (for example Slack).

The integration host must accept a collection of independently configured adapter instances, not a single hard-coded provider. Multiple providers may be active at once, and users may omit all of them. The local provider remains available regardless of remote configuration. Adding an adapter should require implementing the relevant capability interface and mapping provider records to stable core IDs; it must not require changing core project/task semantics.

## Data and synchronization rules

1. Keep stable Studio OS IDs as the canonical identity. Store any remote IDs and mappings in adapter-owned metadata, not as mandatory core fields.
2. Make synchronization opt-in per adapter and per capability. Never require an external account to create, edit, list, or validate local records.
3. Define the source of truth and conflict behavior explicitly for each sync direction. Prefer idempotent operations; surface conflicts instead of silently overwriting user changes.
4. Keep provider configuration per user in ignored local state. Store secret references, not secret values, in configuration; resolve credentials through an OS keychain or an explicitly configured secret manager. Never place credentials in project/task records, tracked examples, logs, or error messages.
5. Treat provider responses and webhooks as untrusted input and validate them at the adapter boundary.
6. Let users disable or remove an adapter without losing local records.

## Current support boundary

The architecture is designed to host several adapters, but no Notion, Confluence, Jira, GitHub API, or Slack adapter is implemented in Milestone 2 Phase 1. GitHub may host the repository and ordinary Git workflows remain possible, but Studio OS does not currently synchronize GitHub issues or pull requests. The `.env.example` file is guidance only; no service variables are required by the current local CLI.

Before implementing remote adapters, define capability interfaces, local configuration schema, credential resolution, ID mapping, sync direction/conflict rules, and isolated adapter tests. Do not add provider SDKs or request service credentials until a specific adapter is approved.
