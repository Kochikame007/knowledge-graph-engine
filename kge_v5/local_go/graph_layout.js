// Computes deterministic clusters, hulls, and node positions from the embedded graph without browser state.

const goldenAngle = Math.PI * (3 - Math.sqrt(5));

function hashPosition(key) {
  let hash = 2166136261;
  for (let i = 0; i < key.length; i++) hash = Math.imul(hash ^ key.charCodeAt(i), 16777619);
  return (hash >>> 0) / 4294967296;
}

// Split dense folder buckets by child folder or file.
function partitionMap(groups, family, positions, depth = 0, prefix = "") {
  const buckets = new Map();
  for (const position of positions) {
    const parts = position.path.split("/");
    const isDirectory = parts.length > depth + 1;
    const local = isDirectory ? parts[depth] : depth === 0 ? "." : parts.at(-1);
    const key = local || "(no path)";
    if (!buckets.has(key)) buckets.set(key, {isDirectory, positions:[]});
    buckets.get(key).positions.push(position);
  }
  for (const [key, bucket] of buckets) {
    const name = prefix ? prefix + "/" + key : key;
    if ((bucket.isDirectory || key === ".") && bucket.positions.length > 100) {
      partitionMap(groups, family, bucket.positions, depth + 1, key === "." ? "" : name);
    } else {
      addMapGroup(groups, family, name, bucket.positions);
    }
  }
}

function addMapGroup(groups, family, path, positions) {
  const radius = 23 + 12 * Math.sqrt(positions.length);
  groups.push({key:family + ":" + path, family, path, radius, positions});
}

function createClusterLayout({graph, sourceEdges, nodes, incoming, outgoing, category}) {
  const paths = new Map();
  for (const edge of sourceEdges) {
    if (edge.type === "DECLARES") paths.set(edge.to, nodes.get(edge.from).path);
  }
  const points = new Map(), groups = [], families = new Map();
  for (const node of graph.nodes) {
    const family = node.clusterFamily ?? (node.kind === "Reference" ? "References" : category(node));
    const degree = (outgoing.get(node.id)?.length ?? 0) + (incoming.get(node.id)?.length ?? 0);
    const position = {node, path:node.path ?? paths.get(node.id) ?? "", radius:2.5 + Math.min(4, Math.sqrt(degree) * .8),
      x:0, y:0, vx:0, vy:0};
    if (!families.has(family)) families.set(family, []);
    families.get(family).push(position);
    points.set(node.id, position);
  }
  for (const [family, positions] of families) {
    positions.sort((a, b) => a.path.localeCompare(b.path) || a.node.id.localeCompare(b.node.id));
    if (positions.every(position => position.node.cluster)) {
      const clusters = new Map();
      for (const position of positions) {
        const name = position.node.cluster;
        if (!clusters.has(name)) clusters.set(name, []);
        clusters.get(name).push(position);
      }
      for (const [name, members] of clusters) addMapGroup(groups, family, name, members);
      continue;
    }
    if (family === "Go" || family === "Docs") partitionMap(groups, family, positions);
    else addMapGroup(groups, family, "", positions);
  }
  groups.sort((a, b) => b.radius - a.radius || a.key.localeCompare(b.key));
  positionGroups(groups);
  for (const group of groups) {
    // Each position belongs to one group. The ID jitter keeps placement repeatable.
    group.positions.forEach((position, i) => {
      const angle = i * goldenAngle + hashPosition(position.node.id) * .23;
      const distance = (group.radius - 15) * Math.sqrt((i + .4) / group.positions.length);
      position.x = group.x + Math.cos(angle) * distance;
      position.y = group.y + Math.sin(angle) * distance;
      position.homeX = position.x;
      position.homeY = position.y;
      position.group = group;
    });
  }
  updateHulls(groups);
  const limit = points.size <= 5000 && graph.edges.length <= 12000 ? 58 : 0;
  return {points, groups, families, bounds:graphBounds(groups), tick:0, limit};
}

// Seed circles in a spiral. Repositories with many groups use bounded row packing.
function positionGroups(groups) {
  let right = 0, bottom = 0;
  const rowWidth = Math.sqrt(groups.reduce((area,g) => area + (g.radius*2+18)**2,0)*1.9);
  let rowX = 0, rowY = 0;
  const placed = [];
  for (const group of groups) {
    const r = group.radius, diameter = r*2+18;
    if (groups.length > 100) {
      if (rowX + diameter > rowWidth) { rowX=0; rowY=bottom; }
      group.x=rowX+r; group.y=rowY+r; rowX+=diameter;
      bottom=Math.max(bottom,group.y+r+18);
      continue;
    }
    let x = right+r+18, y = 0;
    for (let i=0; i<1400; i++) {
      const angle = i*goldenAngle, distance = 12.7*Math.sqrt(i);
      const a = 1.42*Math.cos(angle)*distance, b = Math.sin(angle)*distance;
      if (placed.every(other => Math.hypot(a-other.x,b-other.y)>=r+other.radius+13)) {
        x=a; y=b;
        break;
      }
    }
    group.x=x; group.y=y;
    right=Math.max(right,x+r);
    placed.push(group);
  }
}

function graphBounds(groups) {
  if (!groups.length) return [-50,-50,50,50];
  return groups.reduce(([l,t,r,b],g) => {
    const margin=g.radius+18;
    return [Math.min(l,g.x-margin),Math.min(t,g.y-margin-13),
      Math.max(r,g.x+margin),Math.max(b,g.y+margin)];
  },[Infinity,Infinity,-Infinity,-Infinity]);
}

function convexHull(points) {
  const sorted = [...points].sort((a,b) => a[0]-b[0] || a[1]-b[1]);
  const half = order => {
    const result=[];
    for (const point of order) {
      while (result.length>=2) {
        const a=result.at(-2), b=result.at(-1);
        if ((b[0]-a[0])*(point[1]-a[1])>(b[1]-a[1])*(point[0]-a[0])) break;
        result.pop();
      }
      result.push(point);
    }
    return result.slice(0,-1);
  };
  return [...half(sorted),...half(sorted.reverse())];
}

function updateHulls(groups) {
  for (const group of groups) {
    group.hull = convexHull(group.positions.map(position => {
      const dx=position.x-group.x,dy=position.y-group.y,dist=Math.hypot(dx,dy) || 1;
      return [position.x+dx/dist*15,position.y+dy/dist*15];
    }));
    group.labelX=group.hull.length>=3?Math.min(...group.hull.map(point=>point[0])):group.x-group.radius;
    group.labelY=group.hull.length>=3?Math.min(...group.hull.map(point=>point[1])):group.y-group.radius;
  }
}

// Repel nearby nodes using a spatial grid, then apply springs along canonical edges.
function stepClusterLayout(layout, edges) {
  const grid = new Map(), size = 22, cooling = 1-layout.tick/(layout.limit+10);
  for (const point of layout.points.values()) {
    const x=Math.floor(point.x/size), y=Math.floor(point.y/size);
    for (let i=x-1;i<=x+1;i++) for (let j=y-1;j<=y+1;j++) {
      for (const other of grid.get(i+","+j) ?? []) {
        if (other.group !== point.group) continue;
        const dx=point.x-other.x,dy=point.y-other.y,dist=Math.hypot(dx,dy);
        const room=point.radius+other.radius+5;
        if (dist>=room || dist<.01) continue;
        const force=(room-dist)/dist*.15;
        point.vx+=dx*force; point.vy+=dy*force;
        other.vx-=dx*force; other.vy-=dy*force;
      }
    }
    const slot=x+","+y;
    if (!grid.has(slot)) grid.set(slot,[]);
    grid.get(slot).push(point);
  }
  for (const edge of edges) {
    const a=layout.points.get(edge.from),b=layout.points.get(edge.to);
    if (!a || !b || a===b) continue;
    const dx=b.x-a.x,dy=b.y-a.y,dist=Math.hypot(dx,dy);
    if (dist<.01) continue;
    const internal=a.group===b.group;
    const aim=internal?27:a.group.radius+b.group.radius+12;
    const force = Math.max(-2,Math.min(2,(dist-aim)*(internal ? .01 : .0018)))/dist;
    a.vx+=dx*force; a.vy+=dy*force; b.vx-=dx*force; b.vy-=dy*force;
  }
  for (const point of layout.points.values()) {
    const {group}=point;
    point.vx=(point.vx+(point.homeX-point.x)*.027)*.71;
    point.vy=(point.vy+(point.homeY-point.y)*.027)*.71;
    point.x+=point.vx*cooling; point.y+=point.vy*cooling;
    const dx=point.x-group.x,dy=point.y-group.y,limit=group.radius-10,dist=Math.hypot(dx,dy);
    if(dist>limit) { point.x=group.x+dx*limit/dist; point.y=group.y+dy*limit/dist; }
  }
  layout.tick++;
}

