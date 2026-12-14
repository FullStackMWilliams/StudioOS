# Studio OS

A reusable, agent-assisted development operating system for games, mobile and web applications, and task automations.

## System responsibilities

| Component | Responsibility |
|---|---|
| Hermes | Studio manager: coordination, project registry, delegation, and consolidated status |
| Orca | Development workspace for remote coding agents, isolated worktrees, terminals, and review |
| Codex | Primary implementation agent |
| Grok | Independent reviewer |
| Slack | Communication, notifications, and approval interface |
| Notion | Primary documentation hub and master task tracker |
| GitHub | Source control, pull requests, and developer-facing documentation |
| VPS | Always-on services and remote worker capacity |
| Local Mac | Interactive development and desktop tools, including Godot |

These are intended responsibilities. Integrations and automated handoffs must be implemented and tested before being treated as operational.

## Documentation boundaries

Notion is the primary documentation hub:
- **Studio OS teamspace:** system architecture, infrastructure, agents, integrations, policies, and operations.
- **Project teamspace:** documentation for individual projects, maintained separately from Studio OS system documentation.

GitHub complements Notion with source code and version-controlled developer documentation such as README files, AGENTS.md, setup guides, API references, and implementation details. Link related documents rather than maintaining competing copies.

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

The repository will evolve as implementation progresses:

```text
StudioOS/
├── README.md
├── AGENTS.md
├── .gitignore
├── .env.example
├── agents/
├── profiles/
├── projects/
├── standards/
├── templates/
├── integrations/
└── infrastructure/
```

Add directories and services when their responsibilities are defined; avoid placeholders and unnecessary dependencies.

## Development approach

1. Define and review consequential behavior before implementation.
2. Work in small, understandable increments.
3. Keep changes scoped to an approved task.
4. Run appropriate checks and report their actual results.
5. Prepare an educational review.
6. Wait for explicit user approval before merging.
7. Update relevant Notion documentation and GitHub developer docs.

## Security

- Never commit .env files, tokens, API keys, private keys, or other secrets.
- Use least-privilege, project-scoped credentials.
- Do not give coding agents unrestricted host or Docker daemon access.
- Keep production and destructive operations behind explicit authorization.
- Test backups and recovery procedures.

## License

No license has been selected. Until one is added, do not assume this repository grants permission to reuse, distribute, or modify its contents.
