'use strict';
let layoutGraphObserver=null;
// Keep company names and targets readable in CSS pixels even when fitting a graph.
function scReadableGraph(svg,g,layout,scale){
 if(g.layout==='flow')return;
 const unit=1/Math.max(.12,scale);
 svg.querySelectorAll('[data-node]').forEach(el=>{const p=layout.positions[el.dataset.node],root=el.dataset.node===g.root;p.baseRadius??=p.radius;p.radius=Math.max(p.baseRadius,(root?29:23)*unit);el.querySelector('.sc25-node-body')?.setAttribute('r',p.radius);el.querySelector('.sc25-node-halo')?.setAttribute('r',p.radius+5*unit);const text=el.querySelector('.sc25-node-label');if(text){text.style.fontSize=(root?18:16)*unit+'px';text.setAttribute('y',p.radius+21*unit);text.querySelectorAll('tspan').forEach((t,i)=>t.setAttribute('dy',i?20*unit:0));}const glyph=el.querySelector('.sc25-node-glyph');if(glyph){const factor=Math.max(1,.9*unit);glyph.setAttribute('transform',`translate(${-14*factor},${-14*factor}) scale(${factor})`);}});
 const pairs=new Map();g.edges.forEach(e=>{const key=e.from+'|'+e.to;if(!pairs.has(key))pairs.set(key,[]);pairs.get(key).push(e.id);});
 svg.querySelectorAll('[data-edge]').forEach(el=>{const e=g.edges.find(row=>row.id===el.dataset.edge),group=pairs.get(e.from+'|'+e.to),curve=scCurve(layout.positions[e.from],layout.positions[e.to],(group.indexOf(e.id)-(group.length-1)/2)*42,e.from===e.to);el.querySelectorAll('path').forEach(path=>path.setAttribute('d',curve.path));const caption=el.querySelector('.sc24-edge-caption');if(caption)caption.setAttribute('transform',`translate(${curve.label.x},${curve.label.y}) scale(${unit})`);});
}
// Keep company names and targets readable in CSS pixels even when fitting a graph.
function scReadableGraph(svg,g,layout,scale){
 if(g.layout==='flow')return;
 const unit=1/Math.max(.12,scale);
 svg.querySelectorAll('[data-node]').forEach(el=>{const p=layout.positions[el.dataset.node],root=el.dataset.node===g.root;p.baseRadius??=p.radius;p.radius=Math.max(p.baseRadius,(root?29:23)*unit);el.querySelector('.sc25-node-body')?.setAttribute('r',p.radius);el.querySelector('.sc25-node-halo')?.setAttribute('r',p.radius+5*unit);const text=el.querySelector('.sc25-node-label');if(text){text.style.fontSize=(root?18:16)*unit+'px';text.setAttribute('y',p.radius+21*unit);text.querySelectorAll('tspan').forEach((t,i)=>t.setAttribute('dy',i?20*unit:0));}const glyph=el.querySelector('.sc25-node-glyph');if(glyph){const factor=Math.max(1,.9*unit);glyph.setAttribute('transform',`translate(${-14*factor},${-14*factor}) scale(${factor})`);}});
 const pairs=new Map();g.edges.forEach(e=>{const key=e.from+'|'+e.to;if(!pairs.has(key))pairs.set(key,[]);pairs.get(key).push(e.id);});
 svg.querySelectorAll('[data-edge]').forEach(el=>{const e=g.edges.find(row=>row.id===el.dataset.edge),group=pairs.get(e.from+'|'+e.to),curve=scCurve(layout.positions[e.from],layout.positions[e.to],(group.indexOf(e.id)-(group.length-1)/2)*42,e.from===e.to);el.querySelectorAll('path').forEach(path=>path.setAttribute('d',curve.path));const caption=el.querySelector('.sc24-edge-caption');if(caption)caption.setAttribute('transform',`translate(${curve.label.x},${curve.label.y}) scale(${unit})`);});
}
function layoutCompactContext(){
 const bar=$('case-context');if(!bar||bar.querySelector('.layout-context-details'))return;
 const main=bar.querySelector('.case-context-main'),editor=main.querySelector('details'),tags=bar.querySelector('.case-context-tags'),settings=document.createElement('details');settings.className='layout-context-details';settings.innerHTML='<summary>조사 설정</summary>';
 const heading=main.querySelector('p');heading.title=heading.textContent;
 main.append(settings);settings.append(editor,tags);
}
// Layout changes preserve the existing forms, handlers and investigation records.
function layoutAfterRender(route){
 layoutGraphObserver?.disconnect();layoutGraphObserver=null;
 document.body.dataset.workspaceRoute=route.split('/')[1]||'dashboard';syncMenu();layoutCompactContext();
 const view=$('view');
 if(route==='/dashboard'&&!query().has('view')){
  const watch=view.querySelector('.risk-watchline'),lead=view.querySelector('.iv-lead');
  if(watch)view.prepend(watch);
  if(lead){const more=document.createElement('details');more.className='layout-home-search';more.innerHTML='<summary>품목·기업으로 조사 시작하기</summary>';lead.before(more);more.append(lead);}
 }
 if(route==='/discovery'&&!query().get('product')&&!query().has('registry')){
  const form=$('iv-filters');if(form){
   const fields=[...form.querySelectorAll(':scope > .field')],extra=document.createElement('details');extra.className='layout-more-filters';
   const selected=fields.slice(3).some(f=>f.querySelector('select')?.value);extra.open=selected;
   extra.innerHTML='<summary>추가 필터'+(selected?' · 적용 중':'')+'</summary><div></div>';
   fields[3]?.before(extra);fields.slice(3).forEach(f=>extra.lastElementChild.append(f));
   const applied=document.createElement('p');applied.className='layout-filter-state';applied.setAttribute('role','status');applied.textContent='현재 조건: '+(fields.map(f=>{const select=f.querySelector('select');return select?.value?select.selectedOptions[0].textContent:'';}).filter(Boolean).join(' · ')||'전체 지역 · 전체 품목 · 전체 산업');form.after(applied);
  }
  const input=$('iv-q');if(input){input.placeholder='현재 탐색 조건에서 검색';input.setAttribute('aria-label','현재 탐색 조건에서 검색');$('iv-search').querySelector('button').textContent='결과 검색';}
  const products=$('iv-results-products'),issues=$('iv-results-issues');if(issues&&products)products.before(issues);
 }
 if(route==='/supply-chain'&&!query().has('tool')){
  const intro=view.querySelector('.sc24-intro'),showcases=view.querySelector('.sc24-showcases'),options=view.querySelector('.sc24-local-options');
  // Keep the network immediately below its primary controls; examples remain reachable.
  if(intro){const more=document.createElement('details');more.className='layout-supply-help';more.innerHTML='<summary>탐색 안내·산업별 예시</summary>';view.append(more);more.append(intro);if(showcases)more.append(showcases);}
  if(options){const more=document.createElement('details');more.className='layout-network-options';more.innerHTML='<summary>관계 표시 설정</summary>';options.before(more);more.append(options);}
  const form=$('sc-filters');if(form){const extra=document.createElement('details');extra.className='layout-supply-filters';extra.innerHTML='<summary>방향·깊이·관계 범위</summary><div></div>';form.append(extra);form.querySelectorAll(':scope > .field:not(.grow)').forEach(f=>extra.lastElementChild.append(f));}
  const tools=view.querySelector('.sc24-tools');if(tools){const extra=document.createElement('details');extra.className='layout-graph-tools';extra.innerHTML='<summary>찾기·배치·다운로드</summary><div></div>';tools.append(extra);['sc-node-find','sc-node-options','sc-find-node','sc-layout','sc-labels','sc-readable','sc-export-svg','sc-export-png'].forEach(id=>{const el=$(id);if(el){const label=tools.querySelector('label[for="'+id+'"]');if(label)extra.lastElementChild.append(label);extra.lastElementChild.append(el);}});}
  if($('sc-labels'))$('sc-labels').textContent='선택 관계명 표시';
  const back=view.querySelector(':scope > .iv-anchor-nav');if(back)back.classList.add('layout-back-context');
  const canvas=$('sc-network');if(canvas&&typeof ResizeObserver!=='undefined'){let last='';layoutGraphObserver=new ResizeObserver(()=>{if(!canvas.isConnected){layoutGraphObserver?.disconnect();return;}const rect=canvas.getBoundingClientRect(),size=Math.round(rect.width)+'x'+Math.round(rect.height);if(size!==last){last=size;canvas.dispatchEvent(new Event('sc-frame-readable'));}});layoutGraphObserver.observe(canvas);}
 }
}
