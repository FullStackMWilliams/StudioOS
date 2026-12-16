# Token-efficient coordination (local-first roadmap addition)

This document adds incremental measurement and workflow improvements to the existing Studio OS roadmap. It does not create a separate product or require a provider, agent, database, or external service.

## Baseline status

A representative usage baseline has not yet been established. No representative sample of completed tasks has been collected, so there is no measured baseline or supported savings claim. Establish one prospectively from representative completed tasks, using verified provider-reported telemetry where available. Keep locally counted, estimated, and unavailable values distinct; do not infer missing input/output splits or costs.

## Local record format

- `schemas/task-ledger.schema.json` describes one provider-neutral task snapshot. Store one JSON object per line in `.studioos/tasks.jsonl`.
- `schemas/usage-event.schema.json` describes one agent/model run. Store one JSON object per line in `.studioos/usage-events.jsonl`.
- `templates/task-ledger-record.example.json` and `templates/usage-event.example.json` are fictional examples, not live tasks or usage.
- `.studioos/` is Git-ignored for convenience, not access control. Keep private task data local; do not share either ledger externally without explicit authorization for the named recipient and information.

The task record tracks milestone, state, owner, concise completed work, acceptance criteria, checks, and references to context files. References identify material to retrieve; do not duplicate full files, conversation transcripts, prompts, credentials, or private project details into the ledger. The usage record captures provider/model, phase, available token counts and cost, telemetry source, retries, tool calls, task result, and quality checks. Unknown telemetry is `null`; do not infer or fabricate it. Opaque context fingerprints may be used to compare repeated context without storing its content.

The local CLI in `scripts/task_ledger.py` appends schema-validated records, validates existing JSONL, and reports task record counts by status or usage result. Usage reports separately sum available total, input, and output tokens and count events where each value is unavailable. It does not collect usage automatically or synchronize remotely. Pass records through a file or stdin so private JSON is not exposed in shell history or process arguments. From the repository root, copy each fictional example into `.studioos/`, edit it for the actual task or usage event, then append the edited copy:

```sh
cp templates/task-ledger-record.example.json .studioos/task-record.json
# Edit .studioos/task-record.json before appending it.
python scripts/task_ledger.py task append --input .studioos/task-record.json
python scripts/task_ledger.py task validate
python scripts/task_ledger.py task report
cp templates/usage-event.example.json .studioos/usage-event.json
# Edit .studioos/usage-event.json before appending it.
python scripts/task_ledger.py usage append --input .studioos/usage-event.json
python scripts/task_ledger.py usage validate
python scripts/task_ledger.py usage report
```

Records are validated against the versioned schemas before append. The default targets are `.studioos/tasks.jsonl` and `.studioos/usage-events.jsonl`; the CLI has no public repository path override. It verifies that `.studioos/` is Git-ignored and has no tracked paths, requires a real directory with mode `0700`, and uses regular ledger files with mode `0600`. Errors omit record values. These task and usage JSONL ledgers support **single-writer usage only**: multiple processes must not append to the same ledger concurrently. Concurrent writes are not guaranteed safe. If an append fails, the current rollback is best-effort: it attempts to truncate the ledger to the size recorded before the write. If another writer appends during that operation, rollback may truncate that writer's record and cause data loss; rollback itself may also fail under severe filesystem errors. No locking or transactional multi-writer guarantee is implemented. Retain backups for valuable ledgers.

`scripts/token_usage.py` is a narrow Codex summary adapter: given captured CLI output containing exactly one `tokens used` summary, it returns the reported aggregate and leaves input/output counts unknown; absent or ambiguous summaries return `None`. It does not read shell history, logs, conversation stores, or private paths. No Hermes, Copilot, or Grok telemetry adapter is implemented because suitable telemetry was not verified.

## Concise handoffs and checkpoints

Use `templates/agent-handoff.md` when assigning a specialist and `templates/milestone-checkpoint.md` when pausing or handing off a milestone. Each should name the single owner, scope, acceptance criteria, relevant context references, completed work, checks actually run, and blockers. Do not paste conversation history or repeat files already available by reference. Preserve required educational code-review explanations; efficiency does not mean omitting review or security context.

## Measurement protocol

For each task and run, record the best telemetry actually available. Keep `provider_reported`, `locally_counted`, `estimated`, and `unavailable` distinct. Never combine unlike sources as if they were equivalent.

Report at least:

- total tokens per task and per accepted feature; input/output separately when supplied;
- number of runs, retries, tool calls, and independent reviews;
- context fingerprint reuse and duplicate-context ratio only when a consistent measurement method exists;
- cost only when provider-reported or calculated from a cited, current published rate;
- acceptance status, tests, security/privacy checks, and educational review completion alongside efficiency.

Compare cohorts with similar task types and quality gates. Use medians and report sample size; do not infer savings from one run or compare a review-only baseline with implementation tasks. Retain failed/cancelled runs to avoid survivorship bias.

## Incremental roadmap integration

1. **Foundation (this slice):** define versioned task and usage record schemas, local-only JSONL locations, reusable handoff/checkpoint templates, and a baseline measurement protocol. A representative usage baseline has not yet been established.
2. **Collection:** maintain validation and append/report behavior with tests that verify permission-conscious, privacy-minimized single-writer use in temporary directories. Add provider adapters only for documented telemetry formats and leave unsupported fields unknown.
3. **Retrieval and completion:** use task context references and completed-work/check results to load only relevant files and avoid repeating completed research or reviews. Preserve task/project isolation and review requirements.
4. **Orchestration tuning:** after a prospective baseline of at least 20 comparable tasks, test one change at a time (e.g., reduced duplicate context or fewer redundant review launches). Continue only when quality and security gates remain satisfied.

## Provisional targets (not measured outcomes)

After collecting a comparable baseline, evaluate a 20% reduction in median total tokens per accepted task, 50% fewer repeated context tokens, and 25% fewer avoidable launches/retries. These are hypotheses, not current results. Do not accept a token reduction if acceptance, test, security/privacy, project-isolation, or educational-review outcomes regress. Cost targets remain undefined until the relevant provider pricing and telemetry are known.
