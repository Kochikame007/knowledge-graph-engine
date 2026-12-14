// Renders the full graph and handles zoom, navigation, and the evidence inspector.

const mapCanvas = byId("full-diagram");
const mapInk = mapCanvas.getContext("2d");
const miniCanvas = byId("map-mini-diagram");
const miniInk = miniCanvas.getContext("2d");
const mapFamilies = {
  Go:["Go code","#75cee4"], Docs:["Documentation","#f0bc73"], Modules:["Modules","#b6a4fa"],
  Workflows:["Workflows","#82d9a9"], Application:["Application","#f2a0bd"],
  References:["References","#9faec8"], Files:["Other files","#c8d3de"]
};
const incomingInk = "#ffc37f", outgoingInk = "#88dff2";
const clusterPalette = ["#b6a4fa", "#75cee4", "#f0bc73", "#82d9a9", "#f2a0bd", "#92b7f3",
  "#e0d387", "#9eddc7", "#e4a6f1", "#b4d994", "#f4aa8c", "#b4bdd7"];
let mapLayout;
const mapState = {width:1,height:1,scale:1,x:0,y:0,fit:1,selected:null,edge:null,
  hover:null,drag:null,frame:null,focusedGroup:null,page:0,neighbors:[],trace:false};
const connectionPageSize = 12;
const traceEdges = (presentation?.trace ?? []).map(id => bundle.edges.find(edge => edge.id === id));

// Prepare the layout once and give each animation frame a bounded amount of work.
function initializeMap() {
  mapLayout = createClusterLayout({graph:bundle, sourceEdges:base.edges, nodes, incoming, outgoing, category});
  if (!presentation?.colorClusters) {
    for (const [family, positions] of mapLayout.families) {
      const [name, color] = mapFamilies[family] ?? mapFamilies.Files;
      addMapKey(name, color, positions.length);
    }
  }
  for (const [index, group] of mapLayout.groups.entries()) {
    const [type, color] = mapFamilies[group.family] ?? mapFamilies.Files;
    group.color = presentation?.colorClusters ? clusterPalette[index % clusterPalette.length] : color;
    group.name = group.path === "." ? type + " in root" : group.path || type;
    if (presentation?.colorClusters) addMapKey(group.name, group.color, group.positions.length);
    const option = element(byId("map-group"), "option", group.name + " (" + group.positions.length + ")");
    option.value = group.key;
  }
  byId("full-graph").dataset.layout = mapLayout.limit ? "settling" : "ready";
}

function addMapKey(name, color, count) {
  const key = element(byId("map-key"), "span", name + " · " + count);
  key.style.setProperty("--swatch", color);
}

function requestMapFrame() {
  if (mapState.frame || byId("full-graph").hidden) return;
  mapState.frame=requestAnimationFrame(() => {
    mapState.frame=null;
    if (byId("full-graph").hidden) return;
    const deadline=performance.now()+6, start=mapLayout.tick;
    while (mapLayout.tick<mapLayout.limit && performance.now()<deadline && mapLayout.tick-start<4) stepClusterLayout(mapLayout, bundle.edges);
    if (mapLayout.tick!==start && (mapLayout.tick===mapLayout.limit || mapLayout.tick%10<4)) updateHulls(mapLayout.groups);
    if (mapLayout.tick===mapLayout.limit) byId("full-graph").dataset.layout="ready";
    paintFullGraph();
    if (mapLayout.tick<mapLayout.limit) requestMapFrame();
  });
}

// Translate between repository coordinates and the current browser viewport.
function openingCamera(bounds) {
  const [left,top,right,bottom]=bounds;
  const padding=18;
  const scale=Math.max(.001,Math.min((mapState.width-padding*2)/(right-left),
    (mapState.height-padding*2)/(bottom-top)));
  return {scale,x:(mapState.width-(left+right)*scale)/2,y:(mapState.height-(top+bottom)*scale)/2};
}

function updateMapZoom() {
  text("map-zoom",Math.round(mapState.scale/mapState.fit*100)+"%");
}

function fitMap(clearGroup = true) {
  Object.assign(mapState,openingCamera(mapLayout.bounds));
  if (clearGroup) {
    mapState.trace=false;
    mapState.focusedGroup=null;
    byId("map-group").value="";
    if (!mapState.selected) renderMapInspector();
  }
  updateMapZoom();
  requestMapFrame();
}

function resizeMap() {
  if (byId("full-graph").hidden || !mapLayout) return;
  const {width,height}=mapCanvas.getBoundingClientRect();
  if (!width || !height) return;
  const dpr=Math.min(2,devicePixelRatio || 1);
  if (mapState.width===width && mapState.height===height && mapState.dpr===dpr) return;
  const first=mapState.dpr===undefined;
  const cx=(mapState.width/2-mapState.x)/mapState.scale;
  const cy=(mapState.height/2-mapState.y)/mapState.scale;
  const ratio=mapState.scale/mapState.fit;
  Object.assign(mapState,{width,height,dpr});
  mapCanvas.width=Math.round(width*dpr);
  mapCanvas.height=Math.round(height*dpr);
  mapState.fit=openingCamera(mapLayout.bounds).scale;
  if (first) fitMap(false);
  else {
    mapState.scale=mapState.fit*ratio;
    mapState.x=width/2-cx*mapState.scale;
    mapState.y=height/2-cy*mapState.scale;
    updateMapZoom();
    requestMapFrame();
  }
}

function openFullGraph() {
  if (!mapLayout) initializeMap();
  resizeMap();
  renderMapInspector();
  requestMapFrame();
}

// Draw the repository canvas and minimap from the same layout.
function drawGroup(group) {
  const {scale,focusedGroup}=mapState;
  const {hull,x,y,radius,color}=group;
  const active=group===focusedGroup;
  mapInk.fillStyle=color+(active?"22":"0c");
  mapInk.strokeStyle=color+(active?"c9":"55");
  mapInk.lineWidth=(active?1.35:.8)/scale;
  mapInk.beginPath();
  if (hull.length<3) mapInk.arc(x,y,radius-7,0,Math.PI*2);
  else {
    const last=hull.at(-1), first=hull[0];
    mapInk.moveTo((last[0]+first[0])/2,(last[1]+first[1])/2);
    hull.forEach(([cx,cy],i) => {
      const [nx,ny]=hull[(i+1)%hull.length];
      mapInk.quadraticCurveTo(cx,cy,(cx+nx)/2,(cy+ny)/2);
    });
    mapInk.closePath();
  }
  mapInk.fill(); mapInk.stroke();
}

function pointColor(position) {
  const kind=position.node.kind;
  if (kind==="File" || kind==="Document") return "#f0e8d1";
  if (kind==="Symbol" && !position.node.name.startsWith("(")) return "#a5e5f2";
  return position.group.color;
}

function mapDot(position, active) {
  const scale=mapState.scale;
  const radius=Math.max(1.25/scale,position.radius)*(active?1.25:1);
  mapInk.fillStyle=pointColor(position);
  mapInk.beginPath();
  mapInk.arc(position.x,position.y,radius,0,Math.PI*2);
  mapInk.fill();
  if(active) {
    mapInk.strokeStyle="#f4f9ff"; mapInk.lineWidth=1.55/scale; mapInk.stroke();
  }
}

function drawMapLabel(value,x,y,color,boxes) {
  const {scale,width:screenWidth,height:screenHeight,x:left,y:top}=mapState;
  mapInk.font="600 "+(11.5/scale)+"px system-ui";
  mapInk.textBaseline="middle";
  const width=mapInk.measureText(value).width+12/scale;
  const height=18/scale;
  const rightEdge=(screenWidth-left-3)/scale;
  const leftEdge=(3-left)/scale;
  if (x+width>rightEdge) x-=width+7/scale;
  if (x<leftEdge || x+width>rightEdge) return;
  for (const offset of [0,-22,22]) {
    const yStart=y+offset/scale-height/2, yEnd=yStart+height;
    if (yStart*scale+top<1 || yEnd*scale+top>screenHeight-1) continue;
    if (boxes.some(b=>x<b[2] && x+width>b[0] && yStart<b[3] && yEnd>b[1])) continue;
    boxes.push([x,yStart,x+width,yEnd]);
    drawLabelPlate(value,x,yStart,width,height,color);
    return;
  }
}

function drawLabelPlate(value,x,top,width,height,color) {
  const scale=mapState.scale;
  mapInk.fillStyle="#0b111be8";
  mapInk.beginPath();
  mapInk.roundRect(x,top,width,height,4/scale);
  mapInk.fill();
  mapInk.fillStyle=color;
  mapInk.fillText(value,x+6/scale,top+height/2);
}

function drawZoomLabels(active, relevant, boxes) {
  const {scale,fit,x,y,width,height}=mapState;
  if (scale/fit<2) return;
  const occupied=new Set();
  const entries=active ? [...relevant].map(id=>[id,mapLayout.points.get(id)]) : mapLayout.points;
  for (const [id,point] of entries) {
    if (id===active || !point) continue;
    const sx=point.x*scale+x,sy=point.y*scale+y;
    if (sx<0 || sx>width-25 || sy<0 || sy>height-20) continue;
    const cell=Math.floor(sx/126)+","+Math.floor(sy/28);
    if (occupied.has(cell)) continue;
    occupied.add(cell);
    const name=label(point.node);
    drawMapLabel(name.length>39?name.slice(0,38)+"…":name,point.x+7/scale,point.y+14/scale,pointColor(point),boxes);
  }
}

function edgeGeometry(edge) {
  const from=mapLayout.points.get(edge.from),to=mapLayout.points.get(edge.to);
  const dx=to.x-from.x,dy=to.y-from.y,distance=Math.hypot(dx,dy);
  if (distance<.001) return {from,to,loop:true};
  const scale=mapState.scale, max=Math.min(distance*.32,Math.max(to.radius,2/scale)+1/scale);
  return {from,to,x:to.x-dx/distance*max,y:to.y-dy/distance*max,angle:Math.atan2(dy,dx)};
}

function mapEdgePath(edge, arrow = false) {
  const path=edgeGeometry(edge);
  if (path.loop) {
    const radius=path.to.radius+3;
    mapInk.moveTo(path.to.x+radius,path.to.y-radius);
    mapInk.arc(path.to.x,path.to.y-radius,radius,0,2*Math.PI);
    if (arrow) drawArrow(path.to.x-radius,path.to.y-radius,-Math.PI/2);
    return;
  }
  mapInk.moveTo(path.from.x,path.from.y);
  mapInk.lineTo(arrow?path.x:path.to.x,arrow?path.y:path.to.y);
  if (arrow) drawArrow(path.x,path.y,path.angle);
}

function drawArrow(x,y,angle) {
  const length=7/mapState.scale;
  for (const turn of [-.42,.42]) {
    mapInk.moveTo(x-length*Math.cos(angle+turn),y-length*Math.sin(angle+turn));
    mapInk.lineTo(x,y);
  }
}

function paintFullGraph() {
  const {width,height,dpr,scale,x,y,selected,hover,focusedGroup}=mapState;
  mapInk.setTransform(dpr,0,0,dpr,0,0);
  mapInk.clearRect(0,0,width,height);
  mapInk.setTransform(scale*dpr,0,0,scale*dpr,x*dpr,y*dpr);
  for (const group of mapLayout.groups) drawGroup(group);
  const active=selected ?? hover;
  mapInk.strokeStyle=active?"#7895b233":"#7895b24a";
  mapInk.lineWidth=.68/scale;
  mapInk.beginPath();
  for (const edge of bundle.edges) mapEdgePath(edge);
  mapInk.stroke();
  const relations=selected?mapState.neighbors:graphConnections(active);
  const relevant=new Set(relations.map(item=>item.neighbor));
  for (const {edge,orientation} of relations) {
    const emphasized=edge.id===mapState.edge;
    mapInk.strokeStyle=emphasized?"#f6f8fc":orientation==="incoming"?incomingInk:outgoingInk;
    mapInk.lineWidth=(emphasized?2.5:1.3)/scale;
    mapInk.beginPath();
    mapEdgePath(edge,true);
    mapInk.stroke();
  }
  if (mapState.trace) {
    mapInk.strokeStyle="#f4d88e";
    mapInk.lineWidth=2.6/scale;
    mapInk.beginPath();
    for (const edge of traceEdges) {
      mapEdgePath(edge,true);
      relevant.add(edge.from);
      relevant.add(edge.to);
    }
    mapInk.stroke();
  }
  for (const [id,point] of mapLayout.points) {
    const unrelated=id!==active && !relevant.has(id);
    const dim=unrelated && (active || (focusedGroup && point.group!==focusedGroup));
    mapInk.globalAlpha=dim ? (selected ? .32 : .55) : 1;
    mapDot(point,id===active);
  }
  mapInk.globalAlpha=1;
  const labelBoxes=[];
  if (mapState.trace) {
    for (const id of new Set(traceEdges.flatMap(edge=>[edge.from,edge.to]))) {
      const point=mapLayout.points.get(id);
      drawMapLabel(point.node.mapLabel ?? label(point.node),point.x+9/scale,point.y+14/scale,"#f4d88e",labelBoxes);
    }
  }
  if (active && !mapState.trace) {
    const position=mapLayout.points.get(active);
    if (position) drawMapLabel(label(position.node),position.x+9/scale,position.y+14/scale,"#f6f8fc",labelBoxes);
  }
  const emphasized=relations.find(item=>item.edge.id===mapState.edge)?.edge;
  if (emphasized) {
    const p=edgeGeometry(emphasized);
    drawMapLabel(verbs[emphasized.type] ?? emphasized.type,(p.from.x+p.to.x)/2+5/scale,
      (p.from.y+p.to.y)/2-13/scale,"#f6f8fc",labelBoxes);
  }
  for (const group of mapLayout.groups) {
    if (group.radius*scale<10 || (mapLayout.groups.length>34 && group.positions.length<15 && group!==focusedGroup && scale/mapState.fit<1.75)) continue;
    drawMapLabel(group.name,group.labelX,group.labelY-11/scale,group.color,labelBoxes);
  }
  drawZoomLabels(active,relevant,labelBoxes);
  paintMiniMap();
}

function miniProjection() {
  const [left,top,right,bottom]=mapLayout.bounds;
  const scale=Math.min((miniCanvas.width-8)/(right-left),(miniCanvas.height-8)/(bottom-top));
  return {scale,x:(miniCanvas.width-(left+right)*scale)/2,y:(miniCanvas.height-(top+bottom)*scale)/2};
}

function paintMiniMap() {
  const {scale,x,y}=miniProjection();
  miniInk.setTransform(1,0,0,1,0,0);
  miniInk.clearRect(0,0,miniCanvas.width,miniCanvas.height);
  for (const group of mapLayout.groups) {
    miniInk.fillStyle=group.color+"88";
    miniInk.beginPath();
    miniInk.arc(x+group.x*scale,y+group.y*scale,Math.max(1.2,group.radius*scale*.83),0,Math.PI*2);
    miniInk.fill();
  }
  miniInk.strokeStyle="#edfafc";
  miniInk.lineWidth=1.2;
  const camera=mapState.scale;
  const left=x-mapState.x/camera*scale,top=y-mapState.y/camera*scale;
  const right=Math.min(miniCanvas.width-1,left+mapState.width/camera*scale);
  const bottom=Math.min(miniCanvas.height-1,top+mapState.height/camera*scale);
  if (right>Math.max(1,left) && bottom>Math.max(1,top)) {
    miniInk.strokeRect(Math.max(1,left),Math.max(1,top),right-Math.max(1,left),bottom-Math.max(1,top));
  }
}

// Selection keeps its camera and shares the neighborhood view's citation renderers.
function renderMapLinks() {
  const offset=mapState.page*connectionPageSize, list=byId("map-connections");
  list.replaceChildren();
  for (const item of mapState.neighbors.slice(offset,offset+connectionPageSize)) {
    const row=element(list,"li");
    const control=element(row,"button");
    control.type="button";
    control.dataset.edge=item.edge.id;
    control.setAttribute("aria-pressed",String(item.edge.id===mapState.edge));
    const inbound = item.orientation === "incoming";
    element(control,"strong",inbound?"Incoming":"Outgoing",inbound?"map-incoming":"map-outgoing");
    control.append(" · "+(verbs[item.edge.type] ?? item.edge.type)+" · "+label(nodes.get(item.neighbor)));
    control.addEventListener("click",() => inspectMapEdge(item.edge,true));
  }
  const total=mapState.neighbors.length;
  text("map-connection-count",total>connectionPageSize?"Showing "+(offset+1)+"–"+Math.min(offset+connectionPageSize,total)+" of "+total
    :total?total+" relationships":"No relationships in this graph.");
  byId("map-previous").hidden=!mapState.page;
  byId("map-next").hidden=offset+connectionPageSize>=total;
}

function renderMapInspector() {
  const {selected,focusedGroup}=mapState;
  const position=mapLayout.points.get(selected);
  const details=byId("map-details");
  details.replaceChildren();
  byId("map-neighborhood").hidden=!position;
  byId("map-node-detail").hidden=!position;
  byId("map-connection-list").hidden=!position;
  byId("map-link-inspector").hidden=!mapState.edge;
  if (position) {
    text("map-inspector-heading",label(position.node));
    element(details,"p",position.group.name,"scope");
    renderNode(selected,byId("map-node-detail"));
    renderMapLinks();
  } else if (focusedGroup) {
    text("map-inspector-heading",focusedGroup.name);
    element(details,"p",focusedGroup.positions.length+" extracted nodes in this group.");
    element(details,"p","Select a node or find it by name to see its relationships.","scope");
  } else {
    text("map-inspector-heading","Inspect the graph");
    element(details,"p","Select a node to highlight its relationships without leaving the map.");
    const key=element(details,"p",undefined,"scope");
    element(key,"span","Incoming","map-incoming");
    key.append(" and ");
    element(key,"span","outgoing","map-outgoing");
    key.append(" arrows use different colors.");
  }
}

function inspectMapEdge(edge, focus) {
  mapState.edge=edge.id;
  byId("map-link-inspector").hidden=false;
  renderEdge(edge,mapState.selected,byId("map-edge-detail"));
  for (const control of byId("map-connections").querySelectorAll("button")) {
    control.setAttribute("aria-pressed",String(control.dataset.edge===edge.id));
  }
  if (focus) byId("map-edge-heading").focus();
  requestMapFrame();
}

function selectMapNode(id, center = false) {
  const position=mapLayout.points.get(id);
  if (!position) return;
  Object.assign(mapState,{selected:id,edge:null,hover:null,page:0,neighbors:graphConnections(id)});
  byId("search-results").hidden=true;
  text("map-selection","");
  if (center) {
    mapState.scale=Math.max(mapState.scale,mapState.fit*1.9);
    mapState.x=mapState.width/2-position.x*mapState.scale;
    mapState.y=mapState.height/2-position.y*mapState.scale;
    updateMapZoom();
  }
  renderMapInspector();
  if (center) byId("map-inspector-heading").focus();
  requestMapFrame();
}

function focusMapGroup(key) {
  const group=mapLayout.groups.find(item=>item.key===key);
  Object.assign(mapState,{focusedGroup:group,selected:null,edge:null,hover:null,neighbors:[],trace:false});
  if (!group) {
    fitMap();
    return;
  }
  const r=group.radius+20;
  Object.assign(mapState,openingCamera([group.x-r,group.y-r,group.x+r,group.y+r]));
  mapState.scale=Math.min(mapState.scale,mapState.fit*10);
  mapState.x=mapState.width/2-group.x*mapState.scale;
  mapState.y=mapState.height/2-group.y*mapState.scale;
  updateMapZoom();
  renderMapInspector();
  requestMapFrame();
}

function zoomMap(factor,cx=mapState.width/2,cy=mapState.height/2) {
  const scale=Math.max(mapState.fit*.7,Math.min(mapState.fit*10,mapState.scale*factor));
  const ratio=scale/mapState.scale;
  mapState.x=cx-(cx-mapState.x)*ratio;
  mapState.y=cy-(cy-mapState.y)*ratio;
  mapState.scale=scale;
  updateMapZoom();
  requestMapFrame();
}

// Pointer hit testing uses screen coordinates and the same camera as the renderer.
function eventPoint(event,canvas) {
  const rect=canvas.getBoundingClientRect();
  return [event.clientX-rect.left,event.clientY-rect.top];
}

function nearestMapNode(x,y) {
  const {scale,x:left,y:top}=mapState;
  const sx=(x-left)/scale,sy=(y-top)/scale;
  let nearest,distance=Infinity;
  for (const [id,point] of mapLayout.points) {
    const current=(sx-point.x)**2+(sy-point.y)**2;
    if (current<distance && current<=Math.max(6/scale,point.radius+2/scale)**2) {
      distance=current; nearest=id;
    }
  }
  return nearest;
}

function nearestMapEdge(x,y) {
  const scale=mapState.scale, sx=(x-mapState.x)/scale, sy=(y-mapState.y)/scale;
  let nearest, distance=6/scale;
  for (const {edge} of mapState.neighbors) {
    const {from,to,loop}=edgeGeometry(edge);
    const dx=to.x-from.x,dy=to.y-from.y;
    const ratio=loop ? 0 : Math.max(0,Math.min(1,((sx-from.x)*dx+(sy-from.y)*dy)/(dx*dx+dy*dy)));
    const current=loop ? Math.abs(Math.hypot(sx-from.x,sy-from.y+from.radius+3)-from.radius-3)
      : Math.hypot(sx-from.x-dx*ratio,sy-from.y-dy*ratio);
    if (current<distance) { distance=current; nearest=edge; }
  }
  return nearest;
}

function updateMapHover(x,y) {
  const id=nearestMapNode(x,y);
  if (id===mapState.hover) return;
  mapState.hover=id;
  const point=mapLayout.points.get(id);
  text("map-selection",point?typeOf(point.node)+" · "+label(point.node):"");
  requestMapFrame();
}

function pageMapLinks(step) {
  mapState.page+=step;
  renderMapLinks();
  byId("map-connections").querySelector("button")?.focus();
}

// Controls and the direct link to the full graph.
const formatMapCount=new Intl.NumberFormat();
const mapFileCount=presentation?.representedPaths
  ?? new Set(bundle.nodes.filter(node=>node.kind==="File" && node.path).map(node=>node.path)).size;
text("full-counts",formatMapCount.format(bundle.nodes.length)+" extracted nodes · "
  +formatMapCount.format(bundle.edges.length)+" relationships"
  +(Number.isInteger(trackedEntries)?" · "+formatMapCount.format(mapFileCount)+" of "+formatMapCount.format(trackedEntries)+" tracked paths represented":""));
byId("map-group").addEventListener("change",event=>focusMapGroup(event.target.value));
byId("zoom-in").addEventListener("click",()=>zoomMap(1.3));
byId("zoom-out").addEventListener("click",()=>zoomMap(1/1.3));
byId("map-fit").addEventListener("click",()=>fitMap());
if (traceEdges.length && traceEdges.every(Boolean)) {
  const traceButton=byId("map-trace");
  traceButton.hidden=false;
  traceButton.textContent=presentation.traceLabel;
  traceButton.addEventListener("click",()=>{
    fitMap();
    selectMapNode(traceEdges[0].from);
    inspectMapEdge(traceEdges[0],false);
    mapState.trace=true;
    requestMapFrame();
  });
}
byId("map-neighborhood").addEventListener("click",()=>{
  if (!mapState.selected) return;
  byId("direction").value="both";
  byId("relation").value="";
  choose(mapState.selected);
});
byId("map-previous").addEventListener("click",()=>pageMapLinks(-1));
byId("map-next").addEventListener("click",()=>pageMapLinks(1));
byId("map-minimap").addEventListener("click",event=>{
  if (event.detail===0) { fitMap(); return; }
  const [px,py]=eventPoint(event,miniCanvas),rect=miniCanvas.getBoundingClientRect(),view=miniProjection();
  const x=(px*miniCanvas.width/rect.width-view.x)/view.scale;
  const y=(py*miniCanvas.height/rect.height-view.y)/view.scale;
  mapState.x=mapState.width/2-x*mapState.scale;
  mapState.y=mapState.height/2-y*mapState.scale;
  requestMapFrame();
});
mapCanvas.addEventListener("pointerdown",event=>{
  if (event.button!==0 || mapState.drag) return;
  mapState.drag={id:event.pointerId,origin:eventPoint(event,mapCanvas),x:mapState.x,y:mapState.y,moved:false};
  mapCanvas.setPointerCapture(event.pointerId);
});
mapCanvas.addEventListener("pointermove",event=>{
  const [x,y]=eventPoint(event,mapCanvas),drag=mapState.drag;
  if (drag?.id === event.pointerId) {
    const dx=x-drag.origin[0],dy=y-drag.origin[1];
    if (!drag.moved && Math.hypot(dx,dy)<4) return;
    drag.moved=true;
    mapState.x=drag.x+dx; mapState.y=drag.y+dy; mapState.hover=null;
    mapCanvas.dataset.dragging="true";
    text("map-selection","");
    requestMapFrame();
  } else if (!drag) updateMapHover(x,y);
});
mapCanvas.addEventListener("pointerup",event=>{
  const drag=mapState.drag;
  if (drag?.id!==event.pointerId) return;
  mapState.drag=null;
  delete mapCanvas.dataset.dragging;
  if (drag.moved) return;
  const point=eventPoint(event,mapCanvas), id=nearestMapNode(...point);
  if (id) selectMapNode(id);
  else {
    const edge=nearestMapEdge(...point);
    if (edge) inspectMapEdge(edge,false);
  }
});
mapCanvas.addEventListener("lostpointercapture",()=>{mapState.drag=null;delete mapCanvas.dataset.dragging;});
mapCanvas.addEventListener("pointerleave",()=>{
  if (mapState.drag) return;
  mapState.hover=null;
  text("map-selection","");
  requestMapFrame();
});
mapCanvas.addEventListener("wheel",event=>{
  if (!event.ctrlKey) return;
  event.preventDefault();
  zoomMap(event.deltaY<0?1.15:1/1.15,...eventPoint(event,mapCanvas));
},{passive:false});
mapCanvas.addEventListener("keydown",event=>{
  const pans={ArrowLeft:[45,0],ArrowRight:[-45,0],ArrowUp:[0,45],ArrowDown:[0,-45]};
  if (Object.hasOwn(pans,event.key)) {
    mapState.x+=pans[event.key][0]; mapState.y+=pans[event.key][1];
    requestMapFrame();
  } else if (event.key==="+" || event.key==="=") zoomMap(1.3);
  else if (event.key==="-") zoomMap(1/1.3);
  else if (event.key==="Home") fitMap();
  else return;
  event.preventDefault();
});
new ResizeObserver(resizeMap).observe(mapCanvas);
const interactiveViewer = byId("interactive-viewer");
interactiveViewer.hidden = false;
try {
  if (presentation?.openFull || location.hash === "#all") showView("full", false);
  byId("static-review").hidden = true;
} catch (error) {
  interactiveViewer.hidden = true;
  throw error;
}
