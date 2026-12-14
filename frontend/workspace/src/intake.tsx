import { useEffect, useRef, useState, type FormEvent } from 'react';
import { ApiError, encodeDocument, readableError, request, segment, type Configuration, type Review, type ReviewChoice, type Run } from './api';
import { ErrorNotice, LineExtent, Title, useResource } from './ui';

const choiceLabels: Record<ReviewChoice, string> = {
  entered: 'Use the goal I entered',
  note: 'Use the goal from the document',
  replacement: 'Enter a different goal',
  default: 'Continue with the default',
};

export function Intake() {
  const config = useResource<Configuration>('configuration');
  const [review, setReview] = useState<Review>();
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState('');
  const [choice, setChoice] = useState<ReviewChoice>();
  const reviewTitle = useRef<HTMLHeadingElement>(null);
  const sourceTitle = useRef<HTMLHeadingElement>(null);
  const editFocus = useRef(false);
  const selectedDocuments = useRef<File[]>([]);
  const submission = useRef(new Map<string, string>());
  const requestActive = useRef(false);

  useEffect(() => {
    if (review) reviewTitle.current?.focus();
    else if (editFocus.current) sourceTitle.current?.focus();
  }, [review]);

  async function reviewInputs(event: FormEvent<HTMLFormElement>) {
    event.preventDefault();
    if (requestActive.current || !config.data) return;
    requestActive.current = true;
    setBusy(true);
    setError('');
    const form = new FormData(event.currentTarget);
    try {
      const document = form.get('document');
      const graphFiles = form.getAll('graphDocuments').filter((file): file is File => file instanceof File && !!file.name);
      if (graphFiles.length > 8) throw new ApiError('BROWSER_DOCUMENT_BATCH_LIMIT', 'Choose up to eight graph evidence documents.');
      for (const file of graphFiles) {
        if (!/\.(md|markdown)$/i.test(file.name)) throw new ApiError('UNSUPPORTED_LOCAL_DOCUMENT_FORMAT');
        if (file.size > 65536) throw new ApiError('LOCAL_DOCUMENT_BUDGET_EXCEEDED');
      }
      const result = await request<Review>('reviews', { body: {
        repository: form.get('repository') || '', commit: form.get('commit') || '', goal: form.get('goal') || '',
        document: document instanceof File && document.name ? await encodeDocument(document) : null,
        graphDocuments: graphFiles.map(file => file.name), useExistingGraph: form.has('useExistingGraph'),
      } });
      selectedDocuments.current = graphFiles;
      setChoice(undefined);
      setReview(result);
    } catch (problem) {
      setError(readableError(problem));
    } finally {
      setBusy(false);
      requestActive.current = false;
    }
  }

  async function start(event: FormEvent<HTMLFormElement>) {
    event.preventDefault();
    if (!review || requestActive.current) return;
    requestActive.current = true;
    setBusy(true);
    setError('');
    const form = new FormData(event.currentTarget);
    const replacement = choice === 'replacement' ? form.get('replacement') : null;
    const payload = { job: review.job, reviewId: review.reviewId, use: choice === 'replacement' ? null : choice ?? null, replacement };
    const signature = JSON.stringify(payload);
    try {
      const submissionKey = submission.current.get(signature) || crypto.randomUUID();
      submission.current.set(signature, submissionKey);
      const run = await request<Pick<Run, 'runId'>>('runs', { body: {
        ...payload, submissionKey, documents: await Promise.all(selectedDocuments.current.map(encodeDocument)),
      } });
      window.location.hash = `#/runs/${segment(run.runId)}`;
    } catch (problem) {
      setError(readableError(problem));
    } finally {
      setBusy(false);
      requestActive.current = false;
    }
  }

  const checkout = config.data?.checkout;
  return <>
    <Title title="Ingest sources" description="Review what KGE will use, then start ingestion from this workspace." />
    <div className="layout">
      <section className="panel">
        <ol className="steps" aria-label="Ingestion steps">
          <li aria-current={!review ? 'step' : undefined}>1. Sources</li>
          <li aria-current={review ? 'step' : undefined}>2. Review</li>
          <li>3. Run</li>
        </ol>
        {config.loading && <p role="status">Loading available inputs…</p>}
        {config.error && <ErrorNotice error={config.error} retry={config.retry} />}
        {config.data && <form onSubmit={reviewInputs} hidden={!!review}>
          <h2 ref={sourceTitle} tabIndex={-1}>Add sources</h2>
          {checkout ? <p className="field-result"><strong>Configured checkout</strong><br />{checkout.repository}</p> :
            <><label className="form-label" htmlFor="repository">Public GitHub URL</label>
              <input id="repository" name="repository" type="url" placeholder="https://github.com/owner/repository" required /></>}
          <label className="form-label" htmlFor="commit">Commit {checkout ? 'pinned by the launcher' : '· optional'}</label>
          <input id="commit" name="commit" type="text" defaultValue={checkout?.commit} readOnly={!!checkout} pattern="[a-fA-F0-9]{40}" maxLength={40} placeholder="Full commit SHA" />
          <label className="form-label" htmlFor="goal">Goal · optional</label>
          <input id="goal" name="goal" type="text" maxLength={2048} placeholder="What should KGE trace?" />
          <label className="form-label" htmlFor="document">Onboarding context · optional Markdown</label>
          <input id="document" name="document" type="file" accept=".md,.markdown" />
          <p className="field-help">Supplies a goal or scope for the review.</p>
          {config.data.graphDocuments === true && <>
            <label className="form-label" htmlFor="graph-documents">Graph evidence · optional Markdown</label>
            <input id="graph-documents" name="graphDocuments" type="file" accept=".md,.markdown" multiple />
            <p className="field-help">KGE evaluates whether passages can be linked with citations.</p>
          </>}
          {config.data.graphDocuments !== true && config.data.legacyUrl === 'legacy' && <p className="field-help gap"><a href="legacy">Open the standalone intake to attach graph evidence</a>.</p>}
          {config.data.existingGraph && <label className="form-check"><input name="useExistingGraph" type="checkbox" /> Use the configured existing graph</label>}
          {error && <ErrorNotice error={error} />}
          <div className="actions"><button className="button primary" type="submit" disabled={busy}>{busy ? 'Reviewing inputs…' : 'Review inputs'}</button></div>
        </form>}
        {review && <form onSubmit={start}>
          <h2 ref={reviewTitle} tabIndex={-1}>Review pinned inputs</h2>
          <dl className="key-value"><dt>Repository</dt><dd>{review.repository}</dd><dt>Commit</dt><dd className="mono">{review.commit}</dd>
            {review.document && <><dt>Context</dt><dd>{review.document}</dd></>}
            {review.graphDocuments.length > 0 && <><dt>Graph evidence</dt><dd>{review.graphDocuments.join(', ')}</dd></>}
            <dt>Goal</dt><dd>{review.goal.entered || (review.goal.candidates.length ? 'Proposed from onboarding context' : 'Use the default')}</dd>
          </dl>
          {!!review.goal.candidates.length && <ul className="flow-list">{review.goal.candidates.map(({ value, citation }, index) => <li key={index}>
            {value}<small>{citation.path}:<LineExtent start={citation.startLine} end={citation.endLine} /></small>
          </li>)}</ul>}
          {review.existingGraphContext && <div className="field-result"><h3>Existing graph context</h3>
            <p className="mono">{review.existingGraphContext.existingGraph.revision}</p>
            {review.existingGraphContext.linked.map((link, index) => <div className="gap" key={index}>
              <strong>{link.graph.module} · {link.graph.endpoint}</strong><p>{link.noteExcerpt}</p>
              <ul className="flow-list">{link.graph.citations.map((cite, citeIndex) => <li key={citeIndex}>{cite.path}{cite.startLine ? `:${cite.startLine}` : ''}</li>)}</ul>
            </div>)}
            {review.existingGraphContext.unresolved.map((item, index) => <p className="warning" key={index}>Unresolved · {item.reason.replaceAll('_', ' ')}</p>)}
          </div>}
          {review.nextQuestion && <fieldset><legend>{review.nextQuestion.prompt || 'Choose a goal'}</legend>
            {review.nextQuestion.choices.map(value => <label key={value} className="form-check">
              <input type="radio" value={value} name="choice" checked={choice === value} onChange={() => setChoice(value)} required /> {choiceLabels[value]}
            </label>)}
            {choice === 'replacement' && <><label className="form-label" htmlFor="replacement">Replacement goal</label><input id="replacement" name="replacement" type="text" maxLength={2048} required /></>}
          </fieldset>}
          {error && <ErrorNotice error={error} />}
          <div className="actions"><button className="button" disabled={busy} type="button" onClick={() => { editFocus.current = true; setReview(undefined); setError(''); }}>Edit inputs</button>
            <button className="button primary" type="submit" disabled={busy}>{busy ? 'Submitting…' : 'Start ingestion'}</button></div>
        </form>}
      </section>
      <aside className="panel"><h2>From source to graph</h2><ol className="flow-list">
        <li>Review the pinned source and the proposed goal.</li><li>Start ingestion and follow the run.</li><li>Open the completed graph in this workspace.</li>
      </ol></aside>
    </div>
  </>;
}
