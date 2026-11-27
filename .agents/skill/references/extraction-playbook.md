# Evidence-backed repository extraction playbook

## Before reading

1. Confirm local repository and knowledge output paths, permission, and the single selected app code/project.
2. Pin the full Git commit. `git status --short`, `git branch --show-current`, `git rev-parse HEAD` are read-only. If dirty, record working-tree modifications as unversioned and do not silently equate findings to HEAD.
3. Use `inventory` for a shallow file list. Never follow symlinked code paths or open `.env`, `secrets`, keystores, certificates, customer exports, or log dumps.

## Java / Spring Boot

- Detect `@RestController`, `@RequestMapping`, `@GetMapping`, `@PostMapping` and related method annotations; map to their defining methods only after reading actual code.
- Resolve HTTP routes in layers: compose class-level mapping, method-level mapping, and `server.servlet.context-path` or `server.context-path` when present. Then inspect gateway or proxy route configuration for path forwarding and `stripPrefix` behavior. Do not equate a Feign client path with a controller path without this evidence.
- Record the effective route with file/line evidence and a stable operation identity. If class, context, gateway, or method mappings are missing or contradictory, mark the operation `UNRESOLVED` and do not guess a match.
- For `@FeignClient`, `WebClient`, `RestClient`, `RestTemplate`, and generated clients, follow the client interface, configuration, and invocation site. Injected class names alone do not establish the destination.
- When endpoints depend on environment variables, record `ConfigurationReference` as an unresolved property or annotation in provenance; **never ingest the resolved secret or private endpoint string** unless explicitly approved.
- Separate method `foo()` -> `bar()` static call from `bar()` -> external HTTP operation. Capture relevant conditional guards, retries, and exception handlers with line evidence.
- To prove an API owner, require an approved catalog/contract/config mapping. Do not infer the owning app code from Feign client name, package name, or URL substring alone.

## Angular / TypeScript

- Map route definitions to components and services, then trace `HttpClient`, generated API clients, interceptors and config references. If paths are dynamic, mark target unresolved.
- Distinguish route navigation, UI component call, SDK method invocation, and actual HTTP request.
- Look for conditional rendering of DDA/SDS but do not infer user-visible fallback semantics without inspecting the relevant mapping and error handling.

## API contracts

- OpenAPI: align operationId, path, method, response schema, and version; cross-check against code/config. Do not assume two `getAccountRestraint` methods are the same operation without a stable contract identifier.
- Internal vs external: based on the scoped project/repo ownership boundary. Services outside the selected project are `ExternalService`, even if they belong to a related app code.

## Business rules

Record separately: **implementation observed**, **intent documented**, **business owner approved**. If observed fallback returns DDA on error, say the code does that; do not assert an approved policy unless an approved business artifact supports it. Per-account vs aggregate SDS eligibility must be marked unknown if code evidence is absent.

## Graph creation

For each finding create candidate nodes + edges with stable IDs and source references. For example `CodeSymbol PERFORMS_INVOCATION APIInvocation`, `APIInvocation TARGETS_OPERATION ExternalAPIOperation`, `APIInvocation EXECUTES_WHEN Condition`. Evidence is attached to the relationship, not just the destination node.

## Required checks

- The call direction matches the code.
- Each condition is anchored to branch logic or a reported requirement.
- Error behavior is attributed to the correct service. A failing Switch Domain call may prevent RBIS being invoked.
- Graph relationships do not span unscanned downstream implementation as if inspected.
- Reruns update only changed facts and flag stale source references rather than duplicating nodes.
