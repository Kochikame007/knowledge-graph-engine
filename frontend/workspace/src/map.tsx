import { useEffect, useLayoutEffect, useMemo, useRef, useState, type PointerEvent } from 'react';
import type { Node, Relationship } from './api';
import { arrange, nodeGroup, type Layout, type Point } from './layout';

type Props = {
  nodes: Node[];
  edges: Relationship[];
  total: number;
  focus?: string;
  selected?: string;
  unresolved: Set<string>;
  onNode: (id: string) => void;
  onEdge: (edge: Relationship) => void;
};

function typeFamily(kind: string): string {
  if (/reference/i.test(kind)) return 'reference';
  return /endpoint|symbol|handler|function|method|operation/i.test(kind) ? 'semantic' : 'structural';
}

function draw(canvas: HTMLCanvasElement, width: number, height: number, edges: Relationship[], points: Map<string, Point>, selected?: string) {
  const resolution = Math.min(devicePixelRatio || 1, 2);
  canvas.width = Math.ceil(width * resolution);
  canvas.height = Math.ceil(height * resolution);
  const context = canvas.getContext('2d');
  if (!context) return;
  context.scale(resolution, resolution);
  const highlight = (edge: Relationship) => edge.source === selected || edge.target === selected || !!edge.binding;
  for (const edge of [...edges].sort((left, right) => Number(highlight(left)) - Number(highlight(right)))) {
    const source = points.get(edge.source);
    const target = points.get(edge.target);
    if (!source || !target) continue;
    const { x, y } = source;
    const dx = target.x - x;
    const dy = target.y - y;
    if (!dx && !dy) continue;
    const bend = Math.min(.14, 18 / Math.hypot(dx, dy));
    const cx = x + dx / 2 + dy * bend;
    const cy = y + dy / 2 - dx * bend;
    const direction = Math.atan2(target.y - cy, target.x - cx);
    const tipX = target.x - Math.cos(direction) * 10;
    const tipY = target.y - Math.sin(direction) * 10;
    const ink = edge.binding ? '#f3bd8b' : highlight(edge) ? '#bcebd9' : '#6a838c';
    context.strokeStyle = ink;
    context.fillStyle = ink;
    context.lineWidth = highlight(edge) ? 1.8 : 1;
    context.setLineDash(edge.binding ? [5, 4] : []);
    context.beginPath();
    context.moveTo(x, y);
    context.quadraticCurveTo(cx, cy, tipX, tipY);
    context.stroke();
    const arrow = highlight(edge) ? 7 : 4;
    context.beginPath();
    context.moveTo(tipX, tipY);
    context.lineTo(tipX - arrow * Math.cos(direction - .52), tipY - arrow * Math.sin(direction - .52));
    context.lineTo(tipX - arrow * Math.cos(direction + .52), tipY - arrow * Math.sin(direction + .52));
    context.closePath();
    context.fill();
  }
}

export function GraphMap({ nodes, edges, total, focus, selected, unresolved, onNode, onEdge }: Props) {
  const viewport = useRef<HTMLDivElement>(null);
  const canvas = useRef<HTMLCanvasElement>(null);
  const [layout, setLayout] = useState<Layout>();
  const [viewportSize, setViewportSize] = useState({ width: 1, height: 1 });
  const [zoom, setZoom] = useState(1);
  const [group, setGroup] = useState('');
  const center = useRef<Point | undefined>(undefined);
  const drag = useRef<{ id: number; x: number; y: number; left: number; top: number } | undefined>(undefined);

  useEffect(() => {
    const input = { nodes, edges, focus };
    let worker: Worker | undefined;
    setLayout(undefined);
    try {
      worker = new Worker(new URL('./layout-worker.js', import.meta.url), { type: 'module' });
      worker.onmessage = (message: MessageEvent<Layout>) => setLayout(message.data);
      worker.onerror = () => setLayout(arrange(input));
      worker.postMessage(input);
    } catch {
      setLayout(arrange(input));
    }
    return () => worker?.terminate();
  }, [nodes, edges, focus]);

  useLayoutEffect(() => {
    const element = viewport.current;
    if (!element) return;
    const observe = () => setViewportSize({ width: element.clientWidth, height: element.clientHeight });
    const observer = new ResizeObserver(observe);
    observer.observe(element);
    observe();
    return () => observer.disconnect();
  }, []);

  const fit = layout ? Math.min(viewportSize.width / layout.width, viewportSize.height / layout.height) : 1;
  const scale = fit * zoom;
  const width = Math.max(viewportSize.width, Math.floor((layout?.width ?? 1) * scale));
  const height = Math.max(viewportSize.height, Math.floor((layout?.height ?? 1) * scale));
  const left = ((width - (layout?.width ?? 1) * scale) / 2);
  const top = ((height - (layout?.height ?? 1) * scale) / 2);
  const points = useMemo(() => new Map(Object.entries(layout?.points ?? {}).map(([id, point]) => [id, { x: point.x * scale + left, y: point.y * scale + top }])), [layout, scale, left, top]);

  useLayoutEffect(() => {
    if (!layout || !viewport.current || !canvas.current) return;
    draw(canvas.current, width, height, edges, points, selected);
    if (center.current) {
      viewport.current.scrollLeft = center.current.x * scale + left - viewport.current.clientWidth / 2;
      viewport.current.scrollTop = center.current.y * scale + top - viewport.current.clientHeight / 2;
      center.current = undefined;
    }
  }, [layout, width, height, edges, points, selected, scale, left, top]);

  function fitMap() {
    setZoom(1);
    setGroup('');
    if (viewport.current) viewport.current.scrollTo(0, 0);
  }

  function changeZoom(multiplier: number) {
    const element = viewport.current;
    if (!element || !layout || !scale) return;
    const next = Math.max(1, Math.min(4, zoom * multiplier));
    if (next === zoom) return;
    if (next === 1) return fitMap();
    center.current = { x: (element.scrollLeft + element.clientWidth / 2 - left) / scale, y: (element.scrollTop + element.clientHeight / 2 - top) / scale };
    setZoom(next);
  }

  function panStart(event: PointerEvent<HTMLDivElement>) {
    if (zoom === 1 || event.pointerType !== 'mouse' || event.button !== 0 || (event.target as HTMLElement).closest('button')) return;
    const element = event.currentTarget;
    drag.current = { id: event.pointerId, x: event.clientX, y: event.clientY, left: element.scrollLeft, top: element.scrollTop };
    element.setPointerCapture(event.pointerId);
    element.dataset.panning = 'true';
  }

  function panMove(event: PointerEvent<HTMLDivElement>) {
    if (drag.current?.id !== event.pointerId) return;
    event.currentTarget.scrollLeft = drag.current.left - event.clientX + drag.current.x;
    event.currentTarget.scrollTop = drag.current.top - event.clientY + drag.current.y;
  }

  const local = new Set(edges.filter(edge => edge.source === selected || edge.target === selected).flatMap(edge => [edge.source, edge.target]));
  return <section aria-label="Graph canvas">
    {layout && !focus && <div className="map-scopes" role="group" aria-label="Map groups">
      <button className="scope-button" aria-pressed={!group} onClick={fitMap}>All groups</button>
      {layout.groups.map(bounds => <button key={bounds.name} className="scope-button" aria-pressed={group === bounds.name} onClick={() => {
        center.current = { x: bounds.x + bounds.width / 2, y: bounds.y + bounds.height / 2 };
        setZoom(Math.min(4, Math.max(1.4, Math.min(viewportSize.width / (bounds.width + 42), viewportSize.height / (bounds.height + 38)) / fit)));
        setGroup(bounds.name);
      }}>{bounds.name} · {bounds.count}</button>)}
    </div>}
    <div ref={viewport} className="map-viewport" tabIndex={0} aria-label="Scrollable graph map" data-mode={focus ? 'neighborhood' : 'overview'} data-zoomed={zoom > 1}
      onPointerDown={panStart} onPointerMove={panMove} onLostPointerCapture={event => { drag.current = undefined; delete event.currentTarget.dataset.panning; }}>
      <div className="map-stage" style={{ width, height }}>
        {layout?.groups.map(bounds => <div key={bounds.name} aria-hidden="true">
          <div className={`plot-band${group === bounds.name ? ' active' : ''}`} style={{ left: left + bounds.x * scale, top: top + bounds.y * scale, width: bounds.width * scale, height: bounds.height * scale }} />
          <div className="plot-caption" style={{ left: left + (bounds.x + bounds.width / 2) * scale, top: top + (bounds.y + 10) * scale }}>{bounds.name}<small>{bounds.count} nodes</small></div>
        </div>)}
        {focus && ['Incoming', 'Selected', 'Outgoing'].map((text, index) => <div key={text} aria-hidden="true" className="plot-caption" style={{ left: left + (205 + index * 245) * scale, top: top + 24 }}>{text}</div>)}
        <canvas ref={canvas} aria-hidden="true" />
        {nodes.map(node => {
          const point = points.get(node.id);
          if (!point) return null;
          const labelVisible = !!focus || node.id === selected || local.has(node.id) || (group && nodeGroup(node) === group && zoom >= 2 && nodes.length <= 30);
          return <button key={node.id} className="map-node" type="button" data-node-id={node.id} data-family={typeFamily(node.kind)} data-labeled={!!labelVisible}
            data-unresolved={unresolved.has(node.id)} style={{ left: point.x, top: point.y }} aria-pressed={selected === node.id}
            aria-label={`${node.label}, ${node.kind}${node.owner ? `, ${node.owner}` : ''}`} title={node.label} onClick={() => onNode(node.id)}>
            <span className="map-marker" aria-hidden="true" /><span className="map-label" aria-hidden="true">{node.label}</span>
          </button>;
        })}
        {edges.filter(edge => focus || edge.binding).map(edge => {
          const a = points.get(edge.source);
          const b = points.get(edge.target);
          if (!a || !b || (a.x === b.x && a.y === b.y)) return null;
          return <button type="button" key={edge.id} className="map-edge" data-binding={!!edge.binding} style={{ left: (a.x + b.x) / 2, top: (a.y + b.y) / 2 }} onClick={() => onEdge(edge)}>{edge.binding ? 'Approved binding' : edge.relation.replaceAll('_', ' ')}</button>;
        })}
        {!layout && <p className="map-loading" role="status">Arranging the loaded graph…</p>}
      </div>
    </div>
    <div className="map-camera"><button className="button" aria-label="Zoom out" onClick={() => changeZoom(1 / 1.35)} disabled={zoom <= 1}>−</button>
      <button className="button" aria-label="Zoom in" onClick={() => changeZoom(1.35)} disabled={zoom >= 4}>+</button><button className="button" onClick={fitMap}>Fit</button><span className="small muted">{Math.round(zoom * 100)}% of fit</span></div>
    <div className="map-key" aria-label="Graph legend"><span><i className="legend-mark" aria-hidden="true" /> Scope and config</span><span><i className="legend-mark round" aria-hidden="true" /> Endpoint and code</span>
      <span><i className="legend-mark diamond" aria-hidden="true" /> External reference</span><span><i className="legend-mark dashed" aria-hidden="true" /> Approved binding</span></div>
    <p className="map-info">{focus ? `${nodes.length} nodes in focus · ${edges.length} relationships` : `${nodes.length.toLocaleString()} of ${total.toLocaleString()} nodes in view. Node search covers the full revision.`}</p>
  </section>;
}
