---
name: kge-python-development
description: Implement an authorized KGE Python change with focused regression and compatibility checks.
---
# KGE Python Development

Follow the repository's [shared agent instructions](../../../AGENTS.md) and the linked approved task.

1. Inspect existing callers, contracts and tests at the starting commit. Use the repository's documented Python and Git test entry points.
2. Reproduce a defect or establish positive and negative expected behavior. Add focused tests when required by the task or needed to catch behavior existing tests miss.
3. Reuse the existing mechanism or lifecycle boundary. Preserve deterministic ordering, resource bounds, fail-closed behavior and compatibility with existing records.
4. Run focused tests and required regression controls. Review the diff for scope, evidence integrity and accidental workflow changes.
5. Record commands, results, skips, environment, commit and digest where applicable. Hand off implementation evidence for independent QA and disposition.
