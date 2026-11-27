# KG-01 — Architecture boundaries and OKF profile

**Status:** Implemented; native Linux/macOS validation pending  
**Depends on:** None

## Objective
Establish one authoritative application knowledge bundle and distinguish it from source repositories, feature requirements and harness run state.

## Implementation tasks
Inspect the existing architecture proposal and official pinned OKF specification before claiming compatibility. Define app identity, app-code mapping, registered source repositories and profile version. Resolve overlapping folder hierarchies and document which artifacts are authored versus generated. Keep index.md and log.md roles explicit.

## Deliverables
A manifest identifies one application and approved repositories; every knowledge category has one canonical location; compatibility gaps are documented; no database or new infrastructure.

## Acceptance criteria and tests
A fixture with two source repositories and one application resolves correctly; unknown repository paths fail closed.

## Cross-platform architecture contract
Use **Knowledge Graph Engine (KGE)** as the project name; the skill is only one interface. Declare Windows, macOS (Intel and Apple Silicon), and Linux support targets. Other Unix variants and WSL are conditional on runtime/dependency support and testing. Record the supported runtime versions and dependencies. Use native path APIs, UTF-8, repository-relative POSIX locators, portable filenames, explicit case/Unicode collision policy, and shell-independent process invocation. Keep machine-local absolute paths outside authoritative graph data. No mandatory container, LLM provider, vector database or external runtime service. Establish trusted CI on native Windows/macOS/Linux runners as early as possible; distinguish target support from verified support.

## Execution instructions
- Inspect the current implementation and remaining architecture sections available locally before changing anything. Identify already implemented capabilities and avoid duplicate work.
- Propose a small plan and affected files; implement only this task. Preserve backward compatibility where practical or document migration.
- Use file-based Git/Markdown/YAML/JSON storage and deterministic local tools. No vector database, embeddings pipeline, graph database or external service.
- Do not inspect unapproved repositories, execute untrusted project scripts, or weaken access/approval controls.
- Preserve the Knowledge Graph Engine cross-platform contract (KG-01). Consult CROSS-PLATFORM-TESTING.md.
- Run relevant trusted tests and record actual results. Do not mark untested behavior as verified.

## Review handoff
Record changed files, design decisions, tests and results, remaining gaps, compatibility issues and any deviations. Stop at this task boundary for review before proceeding.
