import { useEffect, useState } from 'react';
import { readableError, request, segment, type Run, type RunPhase } from './api';
import { ErrorNotice, graphRoute, Title, useResource } from './ui';

const phases: Record<RunPhase, string> = {
  queued: 'Queued', confirming: 'Confirm inputs', planning: 'Plan', building: 'Build graph',
  'attaching-documents': 'Attach documents', 'validating-output': 'Validate graph',
};
const stateLabels: Record<Run['state'], string> = {
  queued: 'Queued', running: 'Running', completed: 'Graph ready', failed: 'Failed', blocked: 'Needs attention', interrupted: 'Interrupted',
};

const runIsActive = (run: Run) => run.state === 'queued' || run.state === 'running';

function useRun(runId: string) {
  const [readout, setReadout] = useState<{ run?: Run; error?: string }>({});
  useEffect(() => {
    const controller = new AbortController();
    let timer: ReturnType<typeof setTimeout>;
    async function poll() {
      try {
        const run = await request<Run>(`runs/${segment(runId)}`, { signal: controller.signal });
        if (controller.signal.aborted) return;
        setReadout(previous => previous.run && previous.run.sequence > run.sequence ? previous : { run });
        if (runIsActive(run)) timer = setTimeout(poll, 750);
      } catch (error) {
        if (controller.signal.aborted) return;
        setReadout(previous => ({ ...previous, error: readableError(error) }));
        timer = setTimeout(poll, 2000);
      }
    }
    void poll();
    return () => {
      controller.abort();
      clearTimeout(timer);
    };
  }, [runId]);
  return readout;
}

export function RunDetail({ runId }: { runId: string }) {
  const { run, error } = useRun(runId);
  const flow: RunPhase[] = ['queued', 'confirming', 'planning', 'building'];
  if (run?.phase === 'attaching-documents' || run?.events?.some(event => event.phase === 'attaching-documents')) flow.push('attaching-documents');
  flow.push('validating-output');
  const phaseIndex = run?.phase && run.phase !== 'completed' ? flow.indexOf(run.phase) : -1;
  const completed = run?.state === 'completed';
  const liveLabel = run?.state === 'running' && run.phase && run.phase !== 'completed' ? phases[run.phase] : run ? stateLabels[run.state] : 'Loading run';
  const coverage = run?.result?.coverage;
  const tracked = coverage?.trackedEntries ?? coverage?.tracked;
  const represented = coverage?.representedEntries ?? coverage?.represented;
  return <>
    <Title title="Runs" description="Follow ingestion and open the verified graph when it is ready." action={<a className="button" href="#/ingest">New ingestion</a>} />
    <div className="layout">
      <section className="panel run-panel" aria-labelledby="run-title">
        <h2 id="run-title">{run?.repository || 'Repository ingestion'}</h2>
        <p className="mono muted">{runId}</p>
        {error && <ErrorNotice error={run ? `Connection interrupted. Checking for a newer update. ${error}` : error} />}
        <ol className="run-track" aria-label="Ingestion stages" style={{ '--phase-count': flow.length } as React.CSSProperties}>
          {flow.map((phase, index) => {
            const done = completed || index < phaseIndex;
            const current = !completed && index === phaseIndex;
            const state = done ? 'done' : current ? (run && runIsActive(run) ? 'active' : 'stopped') : 'waiting';
            return <li key={phase} data-state={state} aria-current={current ? 'step' : undefined}>
              <span aria-hidden="true" className="run-marker">{done ? '✓' : ''}</span>{phases[phase]}
              <span className="sr-only">. {done ? 'Complete' : state === 'active' ? 'In progress' : state === 'stopped' ? 'Stopped' : 'Waiting'}.</span>
            </li>;
          })}
        </ol>
        <div className="run-status" role="status"><strong>{liveLabel}</strong>
          {run && runIsActive(run) && <p>KGE reports the current stage as it runs.</p>}
          {tracked !== undefined && represented !== undefined && <p>{represented.toLocaleString()} of {tracked.toLocaleString()} tracked paths represented.</p>}
        </div>
        {run?.error && <ErrorNotice error={readableError(run.error)} />}
        {run?.state === 'blocked' && run.result?.reason && <p className="warning gap">{run.result.reason.replaceAll('_', ' ')}</p>}
        {completed && run.graphRef && <div className="actions"><a className="button primary" href={graphRoute(run.graphRef.graphId, run.graphRef.revision)}>Open graph</a></div>}
        {(run?.state === 'failed' || run?.state === 'blocked') && <div className="actions"><a className="button" href="#/ingest">Review inputs</a></div>}
      </section>
      <aside className="panel"><h2>Run activity</h2>
        {run?.events?.length ? <ol className="flow-list">{run.events.map(item => <li key={item.sequence}>
          {item.state === 'running' ? (phases[item.phase] ?? stateLabels[item.state]) : stateLabels[item.state]}
        </li>)}</ol> : <p className="muted small">{run ? `Latest update ${run.sequence}` : 'Waiting for KGE to report this run.'}</p>}
      </aside>
    </div>
  </>;
}

export function Runs() {
  const list = useResource<{ runs: Run[] }>('runs');
  return <>
    <Title title="Runs" description="Open a previous run or start ingestion from a new source." action={<a className="button" href="#/ingest">New ingestion</a>} />
    <section className="panel" aria-label="Run history">
      {list.loading && <p role="status">Loading runs…</p>}
      {list.error && <ErrorNotice error={list.error} retry={list.retry} />}
      {list.data && !list.data.runs.length && <p>No ingestion runs yet. <a href="#/ingest">Ingest sources</a></p>}
      {list.data?.runs.map(run => <div key={run.runId} className="row">
        <div><a href={`#/runs/${segment(run.runId)}`}><strong>{run.repository || 'Repository ingestion'}</strong></a><p className="mono muted">{run.runId}</p></div>
        <span className="status">{stateLabels[run.state]}</span>
      </div>)}
    </section>
  </>;
}
