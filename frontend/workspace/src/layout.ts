import type { Node, Relationship } from './api';

export type Point = { x: number; y: number };
export type Group = { name: string; count: number; x: number; y: number; width: number; height: number };
export type Layout = { width: number; height: number; points: Record<string, Point>; groups: Group[] };
export type LayoutInput = { nodes: Node[]; edges: Relationship[]; focus?: string };

export function nodeGroup(node: Node): string {
  return node.group || node.owner || 'Unassigned';
}

export function arrange({ nodes, edges, focus }: LayoutInput): Layout {
  const points: Record<string, Point> = Object.create(null);
  if (focus) {
    const width = 900;
    const incoming = new Set(edges.filter(edge => edge.target === focus).map(edge => edge.source));
    const left = nodes.filter(node => node.id !== focus && incoming.has(node.id));
    const right = nodes.filter(node => node.id !== focus && !incoming.has(node.id));
    const height = Math.max(400, Math.max(left.length, right.length) * 45 + 100);
    points[focus] = { x: 450, y: height / 2 };
    for (const [side, x] of [[left, 205], [right, 695]] as const) {
      side.forEach((node, index) => {
        points[node.id] = { x, y: 50 + (height - 100) * (index + 1) / (side.length + 1) };
      });
    }
    return { width, height, points, groups: [] };
  }

  const groups = new Map<string, Node[]>();
  for (const node of nodes) {
    const name = nodeGroup(node);
    const members = groups.get(name) || [];
    members.push(node);
    groups.set(name, members);
  }
  const columns = Math.max(1, Math.min(3, groups.size));
  const width = 900;
  const rowHeight = 290;
  const columnWidth = width / columns;
  const bounds = [...groups].map(([name, members], index) => {
    const x = index % columns * columnWidth + 16;
    const y = Math.floor(index / columns) * rowHeight + 15;
    const w = columnWidth - 32;
    const h = rowHeight - 28;
    members.sort((left, right) => (right.degree ?? 0) - (left.degree ?? 0) || left.label.localeCompare(right.label) || left.id.localeCompare(right.id));
    for (const [memberIndex, node] of members.entries()) {
      const radius = Math.sqrt(memberIndex / Math.max(1, members.length - 1));
      const angle = memberIndex * 2.399963 + 0.55;
      points[node.id] = {
        x: x + w / 2 + Math.cos(angle) * radius * (w / 2 - 29),
        y: y + h * 0.55 + Math.sin(angle) * radius * (h / 2 - 47),
      };
    }
    return { name, count: members.length, x, y, width: w, height: h };
  });
  return { width, height: Math.max(330, Math.ceil(groups.size / columns) * rowHeight + 20), points, groups: bounds };
}
