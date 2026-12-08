'use strict';
// Original vector symbols describe an industry or product, never a corporate logo.
const SC_VISUALS={
 'IND-SEMI':{color:'#3478c7',name:'반도체',icon:'chip'},'IND-ICT':{color:'#7461bc',name:'AI·ICT',icon:'server'},
 'IND-AERO':{color:'#487ca6',name:'항공우주',icon:'plane'},'IND-BIO':{color:'#26978d',name:'바이오·헬스',icon:'bio'},
 'IND-PHOTO':{color:'#bf8643',name:'포토닉스·광학',icon:'optic'},'IND-MFG':{color:'#667c93',name:'제조',icon:'factory'},
 'IND-OIL':{color:'#9a7547',name:'석유·가스',icon:'gas'},'IND-MINING':{color:'#94759b',name:'광업·핵심광물',icon:'mineral'},
 'IND-POWER':{color:'#458c79',name:'전력·재생에너지',icon:'power'},'IND-FOREST':{color:'#568456',name:'임산업',icon:'tree'},
 'IND-FOOD':{color:'#b28a39',name:'농식품',icon:'food'},'IND-FISH':{color:'#398da9',name:'수산',icon:'fish'},
 'IND-LOGISTICS':{color:'#5275a1',name:'물류·항만',icon:'ship'}
};
function scVisual(node){return SC_VISUALS[node?.industries?.[0]]||{color:'#6e8295',name:'관련 기관',icon:'building'};}
function scIcon(icon,size=32){
 const paths={
  chip:'<rect x="8" y="8" width="24" height="24" rx="4"/><rect x="14" y="14" width="12" height="12" rx="2"/><path d="M13 3v5m7-5v5m7-5v5M13 32v5m7-5v5m7-5v5M3 13h5m-5 7h5m-5 7h5m24-14h5m-5 7h5m-5 7h5"/>',
  server:'<rect x="6" y="5" width="28" height="9" rx="3"/><rect x="6" y="16" width="28" height="9" rx="3"/><rect x="6" y="27" width="28" height="9" rx="3"/><path d="M12 10h1m4 0h1m-6 11h1m4 0h1m-6 11h1m4 0h1m7-22h4m-4 11h4m-4 11h4"/>',
  plane:'<path d="m5 24 13-7V7c0-5 4-5 4 0v10l13 7v4l-13-4v8l5 3v2l-7-2-7 2v-2l5-3v-8L5 28Z"/>',
  bio:'<path d="M14 4h12m-9 0v12L8 31q-2 5 4 5h16q6 0 4-5L23 16V4M12 27h16"/><path d="M18 28v6m-3-3h6M27 10h8m-4-4v8"/>',
  optic:'<path d="M4 11 16 16M4 29l12-5M4 20h12M25 7 16 20l9 13Z"/><path d="m26 15 10-6M27 20h9m-10 5 10 6"/>',
  factory:'<path d="M5 35V17l10 6V13l10 8V6h7l3 29ZM10 29h3m6 0h3m6 0h3M26 6V3h5"/>',
  gas:'<path d="M21 3c2 9-6 10-3 17 2-2 5-4 5-8 9 7 12 15 7 21-5 7-17 5-20-2-3-6 1-12 5-16-1 6 1 8 3 9"/>',
  mineral:'<path d="m6 17 8-11h13l8 11-15 19ZM6 17h29M14 6l-3 11 9 19 9-19-2-11M20 6v11"/>',
  power:'<path d="m23 3-15 21h11l-2 13 15-22H21Z"/>',
  tree:'<path d="m20 3-9 12h5L8 25h7l-7 8h24l-7-8h7l-8-10h5ZM20 33v5"/>',
  food:'<path d="M21 36V10m0 11C9 24 7 17 7 13c8-2 14 1 14 8Zm0 8c11 1 13-5 13-9-8-2-13 1-13 9ZM21 15c10 0 12-6 10-10-8 1-11 5-10 10Z"/>',
  fish:'<path d="M5 21c8-14 21-14 28 0-7 14-20 14-28 0Zm0 0-3-7v14Zm28 0 5-6v12ZM22 9l-7-5 1 7m6 22-7 4 1-7"/><circle cx="27" cy="19" r="1"/>',
  ship:'<path d="M5 25h30l-5 9H12Zm4 0V13h22v12M13 13V7h13v6M20 7V3M4 36q4 4 8 0 4 4 8 0 4 4 8 0 4 4 8 0M15 18h3m4 0h3"/>',
  building:'<path d="M5 36h30M8 36V10l12-6 12 6v26M14 14h3m6 0h3m-12 7h3m6 0h3m-12 7h3m6 0h3M18 36v-5h5v5"/>'
 };
 return `<svg width="${size}" height="${size}" viewBox="0 0 40 40" fill="none" stroke="currentColor" stroke-width="1.7" stroke-linecap="round" stroke-linejoin="round" aria-hidden="true">${paths[icon]||paths.building}</svg>`;
}
function scWrapLabel(text,limit=28,maxLines=2){
 const lines=[];let line='',units=0;
 for(const ch of String(text||'')){const count=/[^\x00-\x7F]/.test(ch)?2:1;if(units+count>limit){lines.push(line.trim());line='';units=0;if(lines.length===maxLines)return lines.map((v,i)=>i===maxLines-1?v.slice(0,-1)+'…':v);}line+=ch;units+=count;}
 if(line)lines.push(line.trim());return lines;
}
function scFlowLayout(graph){
 const nodes=[...graph.nodes].sort((a,b)=>a.id.localeCompare(b.id)),adj=new Map(nodes.map(n=>[n.id,[]]));
 for(const e of graph.edges)if(adj.has(e.from)&&adj.has(e.to))adj.get(e.from).push(e.to);
 let next=0;const index=new Map(),low=new Map(),stack=[],active=new Set(),components=[];
 function visit(id){index.set(id,next);low.set(id,next++);stack.push(id);active.add(id);for(const peer of adj.get(id)){if(!index.has(peer)){visit(peer);low.set(id,Math.min(low.get(id),low.get(peer)));}else if(active.has(peer))low.set(id,Math.min(low.get(id),index.get(peer)));}if(low.get(id)===index.get(id)){const c=[];let peer;do{peer=stack.pop();active.delete(peer);c.push(peer);}while(peer!==id);components.push(c.sort());}}
 nodes.forEach(n=>{if(!index.has(n.id))visit(n.id);});
 const componentOf=new Map();components.forEach((c,i)=>c.forEach(id=>componentOf.set(id,i)));
 const outgoing=components.map(()=>new Set()),indegree=components.map(()=>0),rank=components.map(()=>0);
 for(const e of graph.edges){const a=componentOf.get(e.from),b=componentOf.get(e.to);if(a===undefined||b===undefined||a===b||outgoing[a].has(b))continue;outgoing[a].add(b);indegree[b]++;}
 const queue=components.map((_,i)=>i).filter(i=>!indegree[i]);while(queue.length){const current=queue.shift();for(const peer of outgoing[current]){rank[peer]=Math.max(rank[peer],rank[current]+1);if(!--indegree[peer])queue.push(peer);}}
 const layers=[];nodes.forEach(n=>{const layer=rank[componentOf.get(n.id)];(layers[layer]||=[]).push(n.id);});
 const peers=new Map(nodes.map(n=>[n.id,[]]));graph.edges.forEach(e=>{if(peers.has(e.from)&&peers.has(e.to)){peers.get(e.from).push(e.to);peers.get(e.to).push(e.from);}});
 for(let pass=0;pass<5;pass++){const order=new Map();layers.forEach(list=>list.forEach((id,i)=>order.set(id,i)));for(const list of layers)list.sort((a,b)=>{const mean=id=>peers.get(id).length?peers.get(id).reduce((s,v)=>s+order.get(v),0)/peers.get(id).length:order.get(id);return mean(a)-mean(b)||a.localeCompare(b);});}
 const height=Math.max(550,...layers.map(list=>list.length*142+130)),width=Math.max(780,layers.length*340+50),positions={};
 layers.forEach((list,col)=>list.forEach((id,row)=>{positions[id]={x:165+col*340,y:110+row*142+(height-130-list.length*142)/2,layer:col};}));
 return {nodes,positions,layers,width,height,rootLayer:positions[graph.root]?.layer??null,cyclicComponents:components.filter(c=>c.length>1)};
}
// Deterministic spring/repulsion layout. Coordinates encode topology only.
// Primary references: d3js.org/d3-force and Cytoscape's layout guide (see phase25 notes).
function scNetworkLayout(graph){
 if(graph.layout==='flow')return scFlowLayout(graph);
 if(graph.layout==='focus')return scFocusLayout(graph);
 const base=scFlowLayout(graph),nodes=[...graph.nodes].sort((a,b)=>a.id.localeCompare(b.id)),ids=new Set(nodes.map(n=>n.id));
 const root=ids.has(graph.root)?graph.root:nodes.reduce((best,n)=>graph.edges.filter(e=>e.from===n.id||e.to===n.id).length>graph.edges.filter(e=>e.from===best||e.to===best).length?n.id:best,nodes[0]?.id);
 const moving=nodes.filter(n=>n.id!==root),positions={},golden=Math.PI*(3-Math.sqrt(5));
 if(root)positions[root]={x:0,y:0,vx:0,vy:0,radius:34};
 moving.forEach((n,i)=>{const angle=i*golden+.31,r=115*Math.sqrt(i+1);positions[n.id]={x:Math.cos(angle)*r*1.25,y:Math.sin(angle)*r*.85,vx:0,vy:0,radius:25};});
 const unique=new Map();for(const e of graph.edges)if(e.from!==e.to&&ids.has(e.from)&&ids.has(e.to))unique.set([e.from,e.to].sort().join('|'),e);
 const links=[...unique.values()],points=nodes.map(n=>positions[n.id]);
 function separate(strength){
  for(let i=0;i<points.length;i++)for(let j=i+1;j<points.length;j++){
   const a=points[i],b=points[j];let dx=b.x-a.x,dy=b.y-a.y;if(Math.abs(dx)+Math.abs(dy)<.01){dx=.1;dy=.13;}
   const q=Math.sqrt((dx/180)**2+(dy/128)**2);if(q>=1)continue;
   const shift=(1/q-1)*strength,ax=dx*shift,ay=dy*shift;
   if(a!==positions[root]){a.x-=ax;a.y-=ay;}if(b!==positions[root]){b.x+=ax;b.y+=ay;}
  }
 }
 for(let step=0;step<320;step++){
  const alpha=Math.max(.035,1-step/320);
  for(let i=0;i<points.length;i++)for(let j=i+1;j<points.length;j++){
   const a=points[i],b=points[j],dx=b.x-a.x,dy=b.y-a.y,dist=Math.max(12,Math.hypot(dx,dy)),force=8500/(dist*dist)*alpha;
   a.vx-=dx/dist*force;a.vy-=dy/dist*force;b.vx+=dx/dist*force;b.vy+=dy/dist*force;
  }
  for(const edge of links){const a=positions[edge.from],b=positions[edge.to],dx=b.x-a.x,dy=b.y-a.y,dist=Math.max(1,Math.hypot(dx,dy)),force=(dist-205)*.055*alpha;
   a.vx+=dx/dist*force;a.vy+=dy/dist*force;b.vx-=dx/dist*force;b.vy-=dy/dist*force;}
  for(const [id,p]of Object.entries(positions)){
   if(id===root){p.x=p.y=p.vx=p.vy=0;continue;}
   p.vx=(p.vx-p.x*.0018*alpha)*.68;p.vy=(p.vy-p.y*.0018*alpha)*.68;
   p.x+=Math.max(-16,Math.min(16,p.vx));p.y+=Math.max(-16,Math.min(16,p.vy));
  }
  separate(.4);
 }
 for(let i=0;i<65;i++)separate(.51);
 const minX=Math.min(0,...points.map(p=>p.x))-110,minY=Math.min(0,...points.map(p=>p.y))-75;
 const width=Math.max(550,Math.max(0,...points.map(p=>p.x))-minX+110),height=Math.max(400,Math.max(0,...points.map(p=>p.y))-minY+105);
 for(const p of points){p.x-=minX;p.y-=minY;delete p.vx;delete p.vy;p.layer=0;}
 return {...base,nodes,positions,width,height,layers:[],rootLayer:null};
}
function scCurve(a,b,offset=0,self=false){
 if(a.radius&&b.radius&&!self){
  const dx=b.x-a.x,dy=b.y-a.y,length=Math.max(1,Math.hypot(dx,dy)),ux=dx/length,uy=dy/length;
  const sx=a.x+ux*(a.radius+3),sy=a.y+uy*(a.radius+3),ex=b.x-ux*(b.radius+8),ey=b.y-uy*(b.radius+8);
  const bend=offset||Math.min(16,length*.05),cx=(sx+ex)/2-uy*bend,cy=(sy+ey)/2+ux*bend;
  return {path:`M${sx},${sy} Q${cx},${cy} ${ex},${ey}`,label:{x:(sx+2*cx+ex)/4,y:(sy+2*cy+ey)/4-8}};
 }
 let start,end,c1,c2;
 if(self){start={x:a.x+116,y:a.y-20};end={x:a.x+116,y:a.y+20};c1={x:a.x+230,y:a.y-100-offset};c2={x:a.x+230,y:a.y+100+offset};}
 else if(Math.abs(b.x-a.x)<150){const direction=b.y>=a.y?1:-1;start={x:a.x,y:a.y+46*direction};end={x:b.x,y:b.y-46*direction};const reach=Math.max(35,Math.abs(end.y-start.y)*.55);c1={x:start.x+offset,y:start.y+reach*direction};c2={x:end.x+offset,y:end.y-reach*direction};}
 else{const direction=b.x>a.x?1:-1;start={x:a.x+116*direction,y:a.y};end={x:b.x-116*direction,y:b.y};const reach=Math.max(45,Math.abs(end.x-start.x)*.45);c1={x:start.x+reach*direction,y:start.y+offset};c2={x:end.x-reach*direction,y:end.y+offset};}
 const label={x:(start.x+3*c1.x+3*c2.x+end.x)/8,y:(start.y+3*c1.y+3*c2.y+end.y)/8-9};
 return {path:`M${start.x},${start.y} C${c1.x},${c1.y} ${c2.x},${c2.y} ${end.x},${end.y}`,label};
}

// A directional organic fan keeps the chosen company legible without grid cells.
function scFocusLayout(graph){
 const nodes=[...graph.nodes],positions={},root=graph.root,seen=new Set([root]),groups={up:[],down:[]};
 const height=Math.max(400,nodes.length*48+120),center={x:480,y:height/2,radius:38};positions[root]=center;
 for(const n of nodes){if(n.id===root)continue;const incoming=graph.edges.some(e=>e.from===n.id&&e.to===root),outgoing=graph.edges.some(e=>e.from===root&&e.to===n.id);if(incoming||outgoing){groups[incoming?'up':'down'].push(n.id);seen.add(n.id);}}
 const place=(list,sign,far=false)=>list.sort().forEach((id,i)=>{const t=(i+.5)/list.length-.5,angle=t*Math.PI*.8;positions[id]={x:center.x+sign*(far?395:300)*Math.cos(angle),y:center.y+Math.min(230,height/2-55)*Math.sin(angle),radius:far?19:25};});
 place(groups.up,-1);place(groups.down,1);
 const remaining=nodes.filter(n=>!seen.has(n.id));
 remaining.forEach((n,i)=>{const edge=graph.edges.find(e=>e.from===n.id&&positions[e.to]||e.to===n.id&&positions[e.from]),peer=edge&&(positions[edge.from===n.id?edge.to:edge.from]),sign=peer&&peer.x<center.x?-1:1;positions[n.id]={x:center.x+sign*(365+(i%2)*35),y:65+i*Math.min(78,(height-150)/Math.max(1,remaining.length-1)),radius:19};});
 return {nodes,positions,width:960,height,layers:[],rootLayer:null};
}
