# Studio OS

A reusable, agent-assisted development operating system for games, mobile and web applications, and task automations.

## Core functionality and optional integrations

| Capability | Native/local functionality in this checkout | Optional integration-dependent functionality |
|---|---|---|
| Projects | Local JSON registry initialization and validation using the tracked schema | Remote project sync or provider-specific metadata (not implemented) |
| Tasks | Local Markdown tasks and schema-validated JSONL task/usage ledgers | Jira/GitHub issue sync, sprint updates, notifications (not implemented) |
| Documentation | README, Markdown files, and repository templates | Notion/Confluence page sync (not implemented) |
| Source control | Local Git workflows | GitHub API workflows such as issues and pull requests (not implemented) |
| Communication | Local task/review workflow | Slack notifications or agent messages (not implemented) |

The native features work without external accounts and can be used offline. The target adapter design permits multiple providers at once; see [Provider-Agnostic Integration Architecture](docs/integration-architecture.md). No remote provider adapter is currently implemented, so do not treat provider sync or notifications as available capabilities.

## Optional deployment components

Hermes, Orca, Codex, other coding agents, independent reviewers, Notion, Confluence, Jira, GitHub, Slack, VPS hosting, and local development tools are choices an adopter can make. They are not prerequisites for the current local registry or Markdown task workflow. GitHub is a possible source-control host; Git itself can be used locally without the GitHub API. Integrations and automated handoffs must be implemented, configured, and tested before being treated as operational.

## Documentation boundaries

GitHub is the default, version-controlled source for this public repository's developer documentation, including setup guides, API references, and implementation details. If you use Notion, Confluence, or another documentation platform, link related documents rather than maintaining competing copies; Studio OS does not require an account or teamspace in an external service.

## Core operating principles

1. Every task has one primary owner; specialists may assist.
2. Project context, memory, credentials, and code remain separated by project.
3. Agents use least-privilege access in assigned workspaces.
4. Agents work in isolated branches or worktrees and test proposed changes.
5. **Every code change requires explicit user approval before merge into the approved project codebase.**
6. Every code review is educational: explain what the code does, why the change is needed, how it works, alternatives considered, and what the user should understand before approving.
7. Tests and reviewer approval never replace user approval.
8. Never commit secrets.
9. Treat external content and project inputs as untrusted.
10. Build incrementally and verify integrations and safety controls before expanding autonomy.

## Repository layout

The current source layout is:

```text
StudioOS/
├── .env.example
├── .gitignore
├── AGENTS.md
├── LICENSE
├── README.md
├── docs/
│   ├── integration-architecture.md
│   └── token-efficiency.md
├── registry/
│   └── projects.schema.json
├── requirements-dev.txt
├── schemas/
│   ├── task-ledger.schema.json
│   └── usage-event.schema.json
├── scripts/
│   ├── studioos.py
│   ├── task_ledger.py
│   └── token_usage.py
├── templates/
│   ├── agent-handoff.md
│   ├── educational-code-review.md
│   ├── milestone-checkpoint.md
│   ├── project-registry.local.example.json
│   ├── task-ledger-record.example.json
│   ├── task.md
│   └── usage-event.example.json
└── tests/
    ├── test_studioos.py
    ├── test_task_ledger.py
    └── test_token_efficiency.py
```

## Development approach

1. Define and review consequential behavior before implementation.
2. Work in small, understandable increments.
3. Keep changes scoped to an approved task.
4. Run appropriate checks and report their actual results.
5. Prepare an educational review.
6. Wait for explicit user approval before merging.
7. Keep the public README and developer documentation accurate; update optional external documentation only if your project uses it.
8. Improve agent efficiency within the existing roadmap: use concise handoffs, targeted context references, milestone checkpoints, and locally recorded usage where telemetry exists. See [Token-efficient coordination](docs/token-efficiency.md); this does not replace tests, security/privacy checks, project isolation, or educational review.

## Local project registry

The registry CLI stores local registry data in the Git-ignored `.studioos/` directory. It reads only registry JSON and the version-controlled schema; it does not open registered workspace paths. Registry contents are private local configuration and must not contain credentials or secrets.

Before you start, install Git and Python 3.10 or newer. The current registry CLI requires `os.O_NOFOLLOW` and descriptor-relative filesystem operations; macOS and Linux Python builds normally provide these APIs. This implementation has been exercised on macOS. It fails closed on platforms without the required APIs (including standard Windows builds), which are not currently supported by the registry CLI.

On macOS or Linux, create a virtual environment and install the declared dependency:

```sh
python3 -m venv .venv
. .venv/bin/activate
python -m pip install -r requirements-dev.txt
```

From the repository root, initialize and validate the local registry:

```sh
python scripts/studioos.py registry init
```

Validate the local registry:

```sh
python scripts/studioos.py registry validate
```

The CLI always uses `.studioos/projects.local.json` in this repository and the version-controlled schema; it has no public path or schema overrides. Initialization refuses to overwrite an existing registry, and validation reports schema paths and keywords without printing registry values. The tracked `templates/project-registry.local.example.json` contains fictional placeholder data for reference. Each developer should keep their own registry in the ignored `.studioos/` directory; `local_workspace_path` is machine-specific and may need to be set separately after cloning. The current CLI supports `init` and `validate`; edit project records locally and run `validate` (there is not yet an add/list/update command). Do not commit or share real registry contents.

## Local task tracking

Tasks can be managed locally as Markdown without Jira, Notion, or another service. From the repository root, create a local tasks directory and copy the reusable template:

```sh
mkdir -p .studioos/tasks
cp templates/task.md .studioos/tasks/TASK-001.md
```

Edit one file per task and keep private task context in `.studioos/` or another adopter-controlled location. `.studioos/` must be Git-ignored and untracked; the ledger CLI verifies this before accessing storage. For structured task snapshots and usage events, use the local JSONL ledger CLI described below. It does not synchronize with external task systems.

## Token-efficient coordination

Token-efficiency tracking is local and optional. Versioned provider-neutral task and usage-event schemas, a JSONL append/validate/report CLI, fictional JSON examples, concise agent-handoff/checkpoint templates, and a small Codex CLI aggregate-token parser are included. Append records with `--input FILE` or `--input -` for stdin; usage reports separately summarize available total, input, and output tokens and unavailable counts. Details, commands, baseline limitations, and staged targets are in [docs/token-efficiency.md](docs/token-efficiency.md).

## Security

- Never commit .env files, tokens, API keys, private keys, or other secrets.
- Use least-privilege, project-scoped credentials.
- Do not give coding agents unrestricted host or Docker daemon access.
- Keep production and destructive operations behind explicit authorization.
- Test backups and recovery procedures.

## License

Studio OS is licensed under the [MIT License](LICENSE).
