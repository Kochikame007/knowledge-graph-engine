import { useCallback, useEffect, useLayoutEffect, useMemo, useRef, useState, type FormEvent, type KeyboardEvent } from 'react';
import {
  apiUrl, graphPath, readableError, request, segment,
  type Citation, type Coverage, type Graph, type Neighbors, type Node, type NodePage, type Overview, type Relationship, type Unresolved,
} from './api';
import { GraphMap } from './map';
import { ErrorNotice, graphRoute, LineExtent, Title, useResource } from './ui';

const tabs = [['map', 'Map'], ['nodes', 'Nodes'], ['coverage', 'Coverage'], ['unresolved', 'Unresolved']] as const;
const noNodes: Node[] = [];
const noEdges: Relationship[] = [];
type Tab = typeof tabs[number][0];
type Trace = { outcome: string; nodes: Node[]; edges: Relationship[]; truncated: boolean };

const titleCase = (value: string) => {
  const normalized = value.replaceAll('_', ' ').replace(/([a-z])([A-Z])/g, '$1 $2');
  return normalized === normalized.toUpperCase() ? normalized.toLowerCase().replace(/^./, char => char.toUpperCase()) : normalized;
};

export function GraphCatalog() {
  const catalog = useResource<{ graphs: Graph[] }>('graphs');
  return <>
    <Title title="Graphs" description="Open an available graph at its verified revision." action={<a className="button" href="#/ingest">Ingest sources</a>} />
    <section className="panel" aria-label="Available graph revisions">
      {catalog.loading && <p role="status">Loading graph revisions…</p>}
      {catalog.error && <ErrorNotice error={catalog.error} retry={catalog.retry} />}
      {catalog.data && !catalog.data.graphs.length && <p>No graph revisions yet. <a href="#/ingest">Ingest sources</a></p>}
      {catalog.data?.graphs.map(graph => <div className="row" key={`${graph.graphId}/${graph.revision}`}>
        <div><a href={graphRoute(graph.graphId, graph.revision)}><strong>{graph.label}</strong></a>
          <p className="small muted">{graph.nodeCount.toLocaleString()} nodes · {graph.edgeCount.toLocaleString()} relationships</p>
          <p className="mono muted">{graph.revision}</p></div>
        <a className="button" href={graphRoute(graph.graphId, graph.revision)}>Open graph</a>
      </div>)}
    </section>
  </>;
}

type WorkspaceProps = { graphId: string; revision: string; nodeId?: string };

export function GraphWorkspace({ graphId, revision, nodeId }: WorkspaceProps) {
  const resource = graphPath({ graphId, revision });
  const graph = useResource<Graph>(resource);
  const overview = useResource<Overview>(`${resource}/overview`);
  const issues = useResource<{ items: Unresolved[]; total: number }>(`${resource}/unresolved`);
  const [tab, setTab] = useState<Tab>('map');
  const [mapMode, setMapMode] = useState<'overview' | 'focus' | 'path'>('overview');
  const [openEvidence, setOpenEvidence] = useState(false);
  const [selectedEdge, setSelectedEdge] = useState<Relationship>();
  const [trace, setTrace] = useState<Trace>();
  const [tracePending, setTracePending] = useState(false);
  const [traceError, setTraceError] = useState('');
  const traceRequest = useRef<AbortController | undefined>(undefined);
  const nodes = overview.data?.nodes ?? noNodes;
  const edges = overview.data?.edges ?? noEdges;
  const defaultNode = nodes.find(node => /endpoint|operation/i.test(node.kind)) || nodes[0];
  const id = nodeId || defaultNode?.id;
  const clearTrace = useCallback(() => {
    traceRequest.current?.abort();
    traceRequest.current = undefined;
    setTrace(undefined);
    setTracePending(false);
    setTraceError('');
    setMapMode(mode => mode === 'path' ? 'overview' : mode);
  }, []);
  useLayoutEffect(() => {
    clearTrace();
    return () => traceRequest.current?.abort();
  }, [id, clearTrace]);
  const node = useResource<{ node: Node }>(id ? `${resource}/nodes/${segment(id)}` : null);
  const relation = useResource<Neighbors>(id ? `${resource}/nodes/${segment(id)}/relationships` : null);
  const neighborEdges = useMemo(() => {
    const incoming = relation.data?.incoming ?? noEdges;
    const outgoing = relation.data?.outgoing ?? noEdges;
    const unique = new Map([...incoming, ...outgoing].map(edge => [edge.id, edge]));
    return [...unique.values()];
  }, [relation.data]);
  const lookup = useMemo(() => new Map(nodes.map(item => [item.id, item])), [nodes]);
  const missing = useMemo(() => {
    if (!id || mapMode !== 'focus') return [];
    return [...new Set(neighborEdges.flatMap(edge => [edge.source, edge.target]))].filter(item => item !== id && !lookup.has(item)).slice(0, 48);
  }, [neighborEdges, id, mapMode, lookup]);
  const [neighbors, setNeighbors] = useState<Node[]>([]);
  useEffect(() => {
    setNeighbors([]);
    if (!missing.length) return;
    const controller = new AbortController();
    Promise.allSettled(missing.map(item => request<{ node: Node }>(`${resource}/nodes/${segment(item)}`, { signal: controller.signal }))).then(results => {
      if (!controller.signal.aborted) setNeighbors(results.flatMap(result => result.status === 'fulfilled' ? [result.value.node] : []));
    });
    return () => controller.abort();
  }, [missing, resource]);

  const displayLookup = useMemo(() => new Map([...nodes, ...neighbors, ...(trace?.nodes ?? []), ...(node.data ? [node.data.node] : [])].map(item => [item.id, item])), [nodes, neighbors, trace, node.data]);
  const focusNodes = useMemo(() => {
    const ids = new Set([id, ...neighborEdges.flatMap(edge => [edge.source, edge.target])]);
    return [...displayLookup.values()].filter(item => ids.has(item.id));
  }, [id, neighborEdges, displayLookup]);
  const displayNodes = useMemo(() => {
    const visible = mapMode === 'focus' ? focusNodes : mapMode === 'path' ? (trace?.nodes ?? noNodes) : nodes;
    return visible.map(item => {
      const sourcePath = item.path || displayLookup.get(item.fileId ?? '')?.path;
      const pathGroup = sourcePath && (sourcePath.includes('/') ? sourcePath.split('/')[0] : 'Repository root');
      return { ...item, group: item.group || displayLookup.get(item.owner ?? '')?.label || item.owner || pathGroup };
    });
  }, [mapMode, focusNodes, nodes, trace, displayLookup]);
  const unresolved = useMemo(() => new Set((issues.data?.items ?? []).map(item => item.referenceId || item.id).filter((item): item is string => !!item)), [issues.data]);

  function chooseNode(value: string, focus = false) {
    setSelectedEdge(undefined);
    setOpenEvidence(false);
    clearTrace();
    if (focus) setMapMode('focus');
    setTab('map');
    window.location.hash = graphRoute(graphId, revision, value);
  }

  function chooseEdge(edge: Relationship) {
    setSelectedEdge(edge);
    setOpenEvidence(true);
  }

  function keyboardTab(event: KeyboardEvent<HTMLButtonElement>, index: number) {
    const next = event.key === 'ArrowRight' ? (index + 1) % tabs.length
      : event.key === 'ArrowLeft' ? (index + tabs.length - 1) % tabs.length : event.key === 'Home' ? 0 : event.key === 'End' ? tabs.length - 1 : -1;
    if (next < 0) return;
    event.preventDefault();
    setTab(tabs[next][0]);
    document.getElementById(`tab-${tabs[next][0]}`)?.focus();
  }

  async function findPath(event: FormEvent<HTMLFormElement>) {
    event.preventDefault();
    if (!id || traceRequest.current) return;
    const fields = new FormData(event.currentTarget);
    const controller = new AbortController();
    traceRequest.current = controller;
    setTracePending(true);
    setTraceError('');
    try {
      const result = await request<Trace>(`${resource}/paths`, {
        signal: controller.signal,
        body: { seed: id, target: fields.get('target'), direction: fields.get('direction') },
      });
      if (controller.signal.aborted) return;
      setTrace(result);
      if (result.outcome === 'matched') setMapMode('path');
    } catch (problem) {
      if (!controller.signal.aborted) setTraceError(readableError(problem));
    } finally {
      if (!controller.signal.aborted) {
        traceRequest.current = undefined;
        setTracePending(false);
      }
    }
  }

  if (graph.error) return <ErrorNotice error={graph.error} retry={graph.retry} />;
  if (!graph.data) return <p role="status">Loading graph revision…</p>;
  const snapshot = graph.data;
  return <>
    <div className="graph-header"><div><h1>{snapshot.label}</h1><p>{snapshot.nodeCount.toLocaleString()} nodes · {snapshot.edgeCount.toLocaleString()} relationships</p>
      <p className="mono muted">{snapshot.revision}</p></div>
      <div className="actions"><a className="button" href="#/graphs">Graph catalog</a><a className="button" href={apiUrl(`${resource}/offline`)}>Open offline export</a></div>
    </div>
    <div className="tabs" role="tablist" aria-label="Graph views">{tabs.map(([key, label], index) => <button key={key} id={`tab-${key}`} role="tab" aria-controls={`view-${key}`}
      aria-selected={tab === key} tabIndex={tab === key ? 0 : -1} className="tab" onClick={() => setTab(key)} onKeyDown={event => keyboardTab(event, index)}>
      {label}{key === 'unresolved' && issues.data ? ` (${issues.data.total})` : ''}</button>)}</div>
    {tab === 'map' && <div id="view-map" role="tabpanel" aria-labelledby="tab-map" className="map-layout">
      <div><div className="map-toolbar"><div className="actions">
        <button className="button" aria-pressed={mapMode === 'overview'} onClick={() => setMapMode('overview')}>Overview</button>
        <button className="button" aria-pressed={mapMode === 'focus'} disabled={!id} onClick={() => setMapMode('focus')}>Focus on selection</button>
        {trace?.outcome === 'matched' && <button className="button" aria-pressed={mapMode === 'path'} onClick={() => setMapMode('path')}>Trace result</button>}
      </div><button className="button subtle" onClick={() => { setTab('nodes'); requestAnimationFrame(() => document.getElementById('node-search')?.focus()); }}>Find a node</button></div>
        {overview.loading && <p role="status">Loading graph overview…</p>}
        {overview.error && <ErrorNotice error={overview.error} retry={overview.retry} />}
        {overview.data && <GraphMap key={`${mapMode}/${mapMode === 'focus' ? id : ''}`} nodes={displayNodes}
          edges={mapMode === 'focus' ? neighborEdges : mapMode === 'path' ? (trace?.edges ?? noEdges) : edges} total={snapshot.nodeCount}
          focus={mapMode === 'focus' ? id : undefined} selected={id} unresolved={unresolved} onNode={value => chooseNode(value)} onEdge={chooseEdge} />}
        {id && <details className="trace-control"><summary>Trace to another node</summary>
          <form onSubmit={findPath}><label className="form-label" htmlFor="trace-target">Target node ID</label>
            <input id="trace-target" name="target" type="text" required maxLength={200} placeholder="Copy the node ID from Nodes" />
            <label className="form-label" htmlFor="trace-direction">Direction</label><select id="trace-direction" name="direction" defaultValue="outgoing"><option value="outgoing">Outgoing</option><option value="incoming">Incoming</option><option value="both">Both</option></select>
            <div className="actions"><button className="button" disabled={tracePending}>{tracePending ? 'Tracing…' : 'Find path'}</button></div>
          </form>
          {traceError && <ErrorNotice error={traceError} />}
          {trace && <p className="gap" role="status">{trace.outcome === 'matched' ? `${trace.edges.length} relationships in the path.` : 'KGE found no matching path.'}{trace.truncated && ' The search reached its limit.'}</p>}
        </details>}
      </div>
      <aside className="panel inspector" aria-label="Graph inspector">
        {node.loading && <p role="status">Loading node…</p>}
        {node.error && <ErrorNotice error={node.error} retry={node.retry} />}
        {!node.data && !node.loading && !node.error && <p>Select a node or relationship to see its details.</p>}
        {node.data && <>
          <h2>{node.data.node.label}</h2>
          <p className="small muted">{titleCase(node.data.node.kind)}{node.data.node.owner && ` · ${displayLookup.get(node.data.node.owner)?.label || node.data.node.owner}`}</p>
          {unresolved.has(node.data.node.id) && <p className="unresolved-note">KGE reports this reference as unresolved.</p>}
          <div className="actions compact">
            <button className="button" aria-pressed={!openEvidence} onClick={() => setOpenEvidence(false)}>Details</button>
            <button className="button" aria-pressed={openEvidence} onClick={() => setOpenEvidence(true)}>Evidence</button>
          </div>
          {openEvidence ? <Evidence key={selectedEdge?.id || node.data.node.id} resource={resource} node={node.data.node} edge={selectedEdge} labels={displayLookup} /> : <>
            <h3 className="gap">Relationships</h3>
            {relation.error && <ErrorNotice error={relation.error} retry={relation.retry} />}
            {relation.loading && <p role="status">Loading relationships…</p>}
            {!relation.loading && !relation.error && !neighborEdges.length && <p className="small muted">No graph relationships for this node.</p>}
            <ul className="link-list relation-list">{neighborEdges.map(edge => {
              const outgoing = edge.source === id;
              const other = outgoing ? edge.target : edge.source;
              return <li key={edge.id} className="relation-row" data-binding={!!edge.binding}>
                <span className="direction">{outgoing ? 'Outgoing' : 'Incoming'}</span>
                <button className="text-button" onClick={() => chooseEdge(edge)}>{edge.binding ? 'Approved binding' : titleCase(edge.relation)}</button>
                <button className="text-button endpoint" onClick={() => chooseNode(other, true)}>{displayLookup.get(other)?.label || other}</button>
              </li>;
            })}</ul>
          </>}
          <p className="mono muted gap">{node.data.node.id}</p>
        </>}
      </aside>
    </div>}
    {tab === 'nodes' && <div id="view-nodes" role="tabpanel" aria-labelledby="tab-nodes"><Nodes resource={resource} choices={nodes} onNode={value => chooseNode(value, true)} /></div>}
    {tab === 'coverage' && <div id="view-coverage" role="tabpanel" aria-labelledby="tab-coverage"><CoverageView resource={resource} snapshot={snapshot} /></div>}
    {tab === 'unresolved' && <section id="view-unresolved" className="panel" role="tabpanel" aria-labelledby="tab-unresolved">
      <h2>Unresolved references</h2>
      {issues.loading && <p role="status">Loading unresolved references…</p>}
      {issues.error && <ErrorNotice error={issues.error} retry={issues.retry} />}
      {issues.data && !issues.data.items.length && <p>KGE reports no unresolved references for this revision.</p>}
      {issues.data?.items.map((item, index) => {
        const reference = item.referenceId || item.id;
        return <div className="row" key={reference || index}><div>
          <strong className="warning">{item.label || (reference && displayLookup.get(reference)?.label) || reference || 'Unresolved reference'}</strong>
          <p className="small muted">{titleCase(item.reason || item.state || 'Unresolved')}</p>
        </div>{reference && (item.referenceId || displayLookup.has(reference)) && <button className="button" onClick={() => chooseNode(reference, true)}>Show reference</button>}</div>;
      })}
    </section>}
  </>;
}

function Nodes({ resource, choices, onNode }: { resource: string; choices: Node[]; onNode: (id: string) => void }) {
  const [search, setSearch] = useState('');
  const [filters, setFilters] = useState({ q: '', kind: '', owner: '' });
  const [cursor, setCursor] = useState('');
  const [history, setHistory] = useState<string[]>([]);
  const params = new URLSearchParams({ limit: '60' });
  if (filters.q) params.set('q', filters.q);
  if (filters.kind) params.set('kind', filters.kind);
  if (filters.owner) params.set('owner', filters.owner);
  if (cursor) params.set('cursor', cursor);
  const page = useResource<NodePage>(`${resource}/nodes?${params}`);
  const nextCursor = page.data?.nextCursor;
  const kinds = [...new Set(choices.map(node => node.kind))].sort();
  const ownerNames = new Map(choices.map(node => [node.id, node.label]));
  const owners = [...new Set(choices.flatMap(node => node.owner ? [node.owner] : []))].sort();
  function apply(value: typeof filters) {
    setFilters(value);
    setCursor('');
    setHistory([]);
  }
  return <section className="panel"><h2>All nodes in this revision</h2>
    <p className="small muted">Search by name, source path or exact node ID. Results include disconnected nodes.</p>
    <form className="catalog-filters" onSubmit={event => { event.preventDefault(); apply({ ...filters, q: search.trim() }); }}>
      <div className="inline-search"><input id="node-search" type="search" aria-label="Search nodes" maxLength={200} placeholder="Search nodes" value={search} onChange={event => { const value = event.target.value; setSearch(value); if (!value) apply({ ...filters, q: '' }); }} />
        <button className="button">Search</button></div>
      <select aria-label="Node type" value={filters.kind} onChange={event => apply({ ...filters, kind: event.target.value })}><option value="">All types</option>{kinds.map(kind => <option key={kind} value={kind}>{titleCase(kind)}</option>)}</select>
      <select aria-label="Owner" value={filters.owner} onChange={event => apply({ ...filters, owner: event.target.value })}><option value="">All owners</option>{owners.map(owner => <option key={owner} value={owner}>{ownerNames.get(owner) || owner}</option>)}</select>
    </form>
    {page.loading && <p role="status">Searching nodes…</p>}
    {page.error && <ErrorNotice error={page.error} retry={page.retry} />}
    {page.data && <>
      <p className="small muted" role="status">{page.data.matched.toLocaleString()} of {page.data.total.toLocaleString()} nodes match.</p>
      {page.data.nodes.length > 0 && <div className="table-scroll"><table className="catalog"><thead><tr><th>Node</th><th>Type</th><th>Owner</th><th>Action</th></tr></thead>
        <tbody>{page.data.nodes.map(node => <tr key={node.id}><td><strong>{node.label}</strong><details className="small"><summary>Node ID</summary><code className="mono">{node.id}</code></details></td>
          <td>{titleCase(node.kind)}</td><td>{node.owner && (ownerNames.get(node.owner) || node.owner)}</td><td><button className="text-button" onClick={() => onNode(node.id)}>Show on map</button></td></tr>)}</tbody></table></div>}
      {(history.length > 0 || nextCursor) && <div className="actions"><button className="button" disabled={!history.length} onClick={() => {
        setCursor(history.at(-1) || ''); setHistory(history.slice(0, -1));
      }}>Previous</button><button className="button" disabled={!nextCursor} onClick={() => { setHistory([...history, cursor]); setCursor(nextCursor || ''); }}>Next</button></div>}
    </>}
  </section>;
}

function CoverageView({ resource, snapshot }: { resource: string; snapshot: Graph }) {
  const readout = useResource<{ coverage: Coverage }>(`${resource}/coverage`);
  const coverage = readout.data?.coverage || snapshot.coverage;
  const [shown, setShown] = useState(40);
  const represented = coverage?.represented ?? coverage?.representedEntries;
  const tracked = coverage?.tracked ?? coverage?.trackedEntries;
  const pins = Array.isArray(snapshot.sourcePins) ? snapshot.sourcePins : snapshot.sourcePins ? [snapshot.sourcePins] : [];
  const dispositions = coverage?.dispositions ?? Object.entries(coverage?.pathCoverage ?? {}).map(([path, record]) => ({
    path, state: record.represented ? 'Represented' : 'Unrepresented', reason: record.outcome,
  }));
  return <section className="panel"><h2>Coverage and sources</h2>
    {readout.loading && !coverage && <p role="status">Loading coverage…</p>}
    {readout.error && <ErrorNotice error={readout.error} retry={readout.retry} />}
    <dl className="key-value">
      {tracked !== undefined && <><dt>Tracked paths</dt><dd>{tracked.toLocaleString()}</dd></>}
      {coverage?.admittedEntries !== undefined && <><dt>Admitted paths</dt><dd>{coverage.admittedEntries.toLocaleString()}</dd></>}
      {represented !== undefined && <><dt>Represented paths</dt><dd>{represented.toLocaleString()}</dd></>}
      {coverage?.skipped !== undefined && <><dt>Skipped paths</dt><dd>{coverage.skipped.toLocaleString()}</dd></>}
      <dt>Nodes</dt><dd>{snapshot.nodeCount.toLocaleString()}</dd><dt>Relationships</dt><dd>{snapshot.edgeCount.toLocaleString()}</dd>
    </dl>
    {tracked === undefined && represented === undefined && <p className="small muted">File coverage counts were not reported for this revision.</p>}
    {!!dispositions.length && <details className="trace-control"><summary>Source outcomes ({dispositions.length})</summary>
      <ul className="flow-list">{dispositions.slice(0, shown).map(item => <li key={item.path}>{item.path} · {titleCase(item.state)}{item.reason && ` · ${item.reason.replaceAll('_', ' ')}`}</li>)}</ul>
      {shown < dispositions.length && <button className="button" onClick={() => setShown(shown + 40)}>Show more outcomes</button>}
    </details>}
    <h3 className="gap">Pinned inputs</h3>
    {pins.map((pin, index) => <div className="row" key={pin.commit || index}>
      <strong>{pin.name || pin.repository || pin.repositoryId || pin.id || 'Repository'}</strong><span className="mono">{pin.commit || 'Commit unavailable'}</span>
    </div>)}
    {!pins.length && <p className="small muted">KGE returned no source pins for this graph.</p>}
  </section>;
}

function Evidence({ resource, node, edge, labels }: { resource: string; node: Node; edge?: Relationship; labels: Map<string, Node> }) {
  const ids = edge?.citations ?? node.citations;
  return <div className="gap"><h3>{edge ? titleCase(edge.relation) : 'Source citations'}</h3>
    {edge && <p className="small muted">{labels.get(edge.source)?.label || edge.source} → {labels.get(edge.target)?.label || edge.target}</p>}
    {edge?.binding && <p className="small muted">Approved declaration binding. Runtime execution is unverified.</p>}
    {ids.length ? ids.map(id => <CitationBlock key={id} resource={resource} id={id} />) : <p className="small muted">KGE returned no source-file citation for this record.</p>}
  </div>;
}

function CitationBlock({ resource, id }: { resource: string; id: string }) {
  const evidence = useResource<{ citation: Citation; excerpt?: string }>(`${resource}/evidence/${segment(id)}`);
  if (evidence.error) return <ErrorNotice error={evidence.error} retry={evidence.retry} />;
  const cite = evidence.data?.citation;
  if (!cite) return <p className="small muted" role="status">Loading citation…</p>;
  return <details>
    <summary>{cite.path || 'Source citation'} · <LineExtent start={cite.startLine} end={cite.endLine} /></summary>
    <p className="mono">{cite.id}</p>{cite.commit && <p className="mono">Commit {cite.commit}</p>}
    {(cite.sha256 || cite.digest) && <p className="mono">SHA-256 {cite.sha256 || cite.digest}</p>}
    {evidence.data?.excerpt && <pre className="excerpt">{evidence.data.excerpt}</pre>}
  </details>;
}
