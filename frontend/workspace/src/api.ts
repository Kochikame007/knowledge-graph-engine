export type GraphRef = { graphId: string; revision: string; kind: string };

export type Configuration = {
  checkout: { repository: string; commit: string } | null;
  existingGraph: boolean;
  graphDocuments?: boolean;
  legacyUrl?: string;
};

export type ReviewChoice = 'entered' | 'note' | 'replacement' | 'default';
export type Review = {
  job: string;
  reviewId: string;
  repository: string;
  commit: string;
  tree: string;
  document: string | null;
  graphDocuments: string[];
  goal: {
    entered: string | null;
    candidates: { value: string; citation: { path: string; startLine: number; endLine: number } }[];
  };
  nextQuestion: { prompt?: string; choices: ReviewChoice[] } | null;
  existingGraphContext?: {
    existingGraph: { revision: string };
    linked: { graph: { module: string; endpoint: string; citations: { path: string; startLine?: number }[] }; noteExcerpt: string }[];
    unresolved: { reason: string }[];
  } | null;
};

export type RunPhase = 'queued' | 'confirming' | 'planning' | 'building' | 'attaching-documents' | 'validating-output';
export type RunState = 'queued' | 'running' | 'completed' | 'failed' | 'blocked' | 'interrupted';
export type Run = {
  runId: string;
  reviewId: string;
  sequence: number;
  state: RunState;
  phase: RunPhase | 'completed' | null;
  repository?: string;
  error?: ErrorDetail | string;
  graphRef?: GraphRef;
  result?: { coverage?: Coverage; planId?: string; reason?: string };
  events?: { sequence: number; phase: RunPhase; state: RunState }[];
};

export type ErrorDetail = { code?: string; message?: string; fields?: string[] };
export type Graph = GraphRef & {
  label: string;
  nodeCount: number;
  edgeCount: number;
  bindingCount?: number;
  unresolvedCount?: number;
  coverage?: Coverage;
  sourcePins?: SourcePin | SourcePin[];
};
export type SourcePin = { repository?: string; repositoryId?: string; id?: string; commit?: string; tree?: string; name?: string };
export type Coverage = {
  tracked?: number;
  trackedEntries?: number;
  representedEntries?: number;
  admittedEntries?: number;
  parsed?: number;
  represented?: number;
  skipped?: number;
  categories?: Record<string, { tracked?: number; parsed?: number; represented?: number; skipped?: number }>;
  dispositions?: { path: string; state: string; reason?: string }[];
  pathCoverage?: Record<string, { represented?: boolean; parsed?: boolean; outcome?: string }>;
  fileOutcomes?: Record<string, string>;
  sourcePins?: SourcePin[];
};

export type Node = { id: string; label: string; kind: string; owner?: string; path?: string; fileId?: string; citations: string[]; degree?: number; group?: string };
export type Relationship = {
  id: string;
  source: string;
  target: string;
  relation: string;
  citations: string[];
  binding?: boolean;
};
export type Unresolved = { id?: string; referenceId?: string; label?: string; state?: string; reason?: string; citations?: string[] };
export type Citation = {
  id: string;
  path?: string;
  startLine?: number;
  endLine?: number;
  commit?: string;
  digest?: string;
  sha256?: string;
  excerpt?: string;
};
export type Overview = { nodes: Node[]; edges: Relationship[]; bindings?: Relationship[]; truncated?: boolean };
export type NodePage = { nodes: Node[]; matched: number; nextCursor: string | null; total: number };
export type Neighbors = { edges: Relationship[]; bindings?: Relationship[]; nodes?: Node[]; incoming?: Relationship[]; outgoing?: Relationship[] };

export class ApiError extends Error {
  readonly code: string;

  constructor(code: string, message?: string) {
    super(message || code);
    this.name = 'ApiError';
    this.code = code;
  }
}

const explanations: Record<string, string> = {
  INVALID_GITHUB_URL: 'Enter the main page URL of a public GitHub repository.',
  PUBLIC_CLONE_FAILED: 'KGE could not fetch the repository or commit. Check the URL and network connection.',
  REVISION_UNAVAILABLE: 'KGE could not pin that commit. Check the full SHA and review again.',
  BROWSER_SOURCE_SCOPE_CHANGED: 'The configured checkout changed. Reopen KGE with the intended checkout.',
  ONBOARDING_STALE: 'The input changed after it was reviewed. Edit and review the source again.',
  BROWSER_REVIEW_ALREADY_USED: 'This review already started a run. Look for it in Runs.',
  BROWSER_REVIEW_NOT_FOUND: 'KGE could not find this review. Review the source again.',
  INVALID_ONBOARDING_REVIEW: 'KGE could not verify this review. Review the source again.',
  BROWSER_REVIEW_DOCUMENTS_CHANGED: 'The document list changed. Review the selected files again.',
  UNSUPPORTED_LOCAL_DOCUMENT_FORMAT: 'Choose a Markdown document with a .md or .markdown extension.',
  LOCAL_DOCUMENT_BUDGET_EXCEEDED: 'Choose a Markdown document of 64 KiB or less.',
  BROWSER_BUSY: 'KGE is working on another request. Try again when it finishes.',
};

export function readableError(error: unknown): string {
  const code = typeof error === 'string' ? error
    : error && typeof error === 'object' && 'code' in error ? String(error.code) : '';
  if (explanations[code]) return explanations[code];
  if (error && typeof error === 'object' && 'message' in error && typeof error.message === 'string') return error.message;
  return code || 'KGE did not return a result.';
}

export const segment = (value: string) => encodeURIComponent(value);
export const graphPath = (ref: Pick<GraphRef, 'graphId' | 'revision'>) => `graphs/${segment(ref.graphId)}/revisions/${segment(ref.revision)}`;
export const apiUrl = (resource: string) => `api/v1/${resource}`;

export async function request<T>(resource: string, options?: { body?: unknown; signal?: AbortSignal }): Promise<T> {
  const response = await fetch(apiUrl(resource), {
    credentials: 'same-origin',
    cache: 'no-store',
    signal: options?.signal,
    ...(options?.body === undefined ? {} : {
      method: 'POST',
      headers: { 'Content-Type': 'application/json' },
      body: JSON.stringify(options.body),
    }),
  });
  const result: T | { error?: ErrorDetail | string; message?: string } | undefined = await response.json().catch(() => undefined);
  if (!response.ok || result === undefined) {
    const envelope = result as { error?: ErrorDetail | string; message?: string } | undefined;
    const error = envelope?.error;
    throw new ApiError(typeof error === 'string' ? error : error?.code || `HTTP_${response.status}`,
      (typeof error === 'object' ? error.message : envelope?.message) || `KGE returned HTTP ${response.status}.`);
  }
  return result as T;
}

export async function encodeDocument(file: File): Promise<{ name: string; base64: string }> {
  if (!/\.(md|markdown)$/i.test(file.name)) throw new ApiError('UNSUPPORTED_LOCAL_DOCUMENT_FORMAT');
  if (file.size > 65536) throw new ApiError('LOCAL_DOCUMENT_BUDGET_EXCEEDED');
  const bytes = new Uint8Array(await file.arrayBuffer());
  let binary = '';
  for (let offset = 0; offset < bytes.length; offset += 8192) {
    binary += String.fromCharCode(...bytes.subarray(offset, offset + 8192));
  }
  return { name: file.name, base64: btoa(binary) };
}
