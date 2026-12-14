import { createRoot } from 'react-dom/client';
import { Intake } from './intake';
import { GraphCatalog, GraphWorkspace } from './graphs';
import { RunDetail, Runs } from './runs';
import { useRoute } from './ui';

function Workspace() {
  const route = useRoute();
  const links = [['ingest', 'Ingest'], ['runs', 'Runs'], ['graphs', 'Graphs']] as const;
  return <>
    <header className="site">
      <a className="brand" href="#/ingest"><i aria-hidden="true" />KGE workspace</a>
      <nav className="main-nav" aria-label="Workspace">{links.map(([page, label]) => <a key={page} className="nav-button" href={`#/${page}`} aria-current={route.page === page ? 'page' : undefined}>{label}</a>)}</nav>
    </header>
    <main>
      {route.page === 'ingest' && <Intake />}
      {route.page === 'runs' && (route.runId ? <RunDetail key={route.runId} runId={route.runId} /> : <Runs />)}
      {route.page === 'graphs' && (route.graphId && route.revision ?
        <GraphWorkspace key={`${route.graphId}/${route.revision}`} graphId={route.graphId} revision={route.revision} nodeId={route.nodeId} /> : <GraphCatalog />)}
    </main>
  </>;
}

const app = document.getElementById('app');
if (app) createRoot(app).render(<Workspace />);
