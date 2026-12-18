'use strict';
function ivReportChart(chart){
 if(chart.hidden)return '';const labels=chart.labels||[],width=800,height=Math.max(260,labels.length*34+60),palette=['#36748f','#739b9d','#b19e76','#8194b2','#8f9c76','#a78b99'];let drawing='';
 if(chart.kind==='map'){
  const points=(chart.points||[]).filter(p=>Number.isFinite(p.latitude)&&Number.isFinite(p.longitude));if(!points.length)return '';
  const xs=points.map(p=>p.longitude),ys=points.map(p=>p.latitude),left=Math.min(...xs)-1,right=Math.max(...xs)+1,bottom=Math.min(...ys)-1,top=Math.max(...ys)+1;
  return `<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 800 420" role="img" aria-label="${esc(chart.heading)}"><rect width="800" height="420" fill="#f0f5f6"/><path d="M50 20V370H780" fill="none" stroke="#91abb4"/><text x="50" y="400" font-size="12">저장된 시설 좌표 · 경도 ${left.toFixed(1)}~${right.toFixed(1)} / 위도 ${bottom.toFixed(1)}~${top.toFixed(1)}</text>${points.map(p=>{const x=70+(p.longitude-left)/(right-left)*680,y=350-(p.latitude-bottom)/(top-bottom)*300;return `<circle cx="${x}" cy="${y}" r="7" fill="#36748f"/><text x="${x+10}" y="${y}" font-size="11">${esc(p.name)}</text>`;}).join('')}</svg>`;
 }
 if(chart.kind==='network'){
  const ids=chart.node_ids||[],points=ids.map((id,i)=>({id,x:400+270*Math.cos(i/ids.length*Math.PI*2),y:190+140*Math.sin(i/ids.length*Math.PI*2)}));
  drawing=(chart.edges||[]).map(e=>{const a=points.find(p=>p.id===e.from),b=points.find(p=>p.id===e.to);return a&&b?`<path d="M${a.x} ${a.y} Q400 190 ${b.x} ${b.y}" fill="none" stroke="#91aeb8" stroke-width="2" marker-end="url(#iv-arrow)"/>`:'';}).join('')+points.map((p,i)=>`<circle cx="${p.x}" cy="${p.y}" r="9" fill="${palette[i%6]}"/><text x="${p.x}" y="${p.y+25}" text-anchor="middle" font-size="13">${esc(labels[i])}</text>`).join('');
  return `<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 800 400" role="img" aria-label="${esc(chart.heading)}"><defs><marker id="iv-arrow" markerWidth="8" markerHeight="8" refX="8" refY="4" orient="auto"><path d="M0 0L8 4L0 8" fill="#91aeb8"/></marker></defs><rect width="800" height="400" fill="white"/>${drawing}</svg>`;
 }
 const values=chart.values||[],max=Math.max(...values.filter(v=>typeof v==='number'),1);
 drawing=labels.map((label,i)=>{const y=30+i*34,v=values[i],n=typeof v==='number'?v:null;return `<text x="10" y="${y+14}" font-size="12">${esc(label)}</text><rect x="235" y="${y}" width="${n===null?0:Math.max(0,n/max*420)}" height="22" rx="4" fill="${palette[i%6]}"/><text x="670" y="${y+15}" font-size="12">${n===null?'미확인':esc(new Intl.NumberFormat('ko-KR',{maximumFractionDigits:0}).format(n))}</text>`;}).join('');
 return `<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 ${width} ${height}" role="img" aria-label="${esc(chart.heading)}"><rect width="800" height="${height}" fill="white"/>${drawing}</svg>`;
}
function ivReportInEnglish(){return typeof ivHomeEn==='function' && ivHomeEn();}
function ivReportEnglish(text){
 if(typeof text!=='string')return text;
 const suffixes={' 시간 흐름':' timeline',' 공급망 브리핑':' supply chain briefing',' 품목 리포트':' product report',' 조사 브리핑':' issue briefing'};
 for(const [suffix,label] of Object.entries(suffixes)){
  if(text.endsWith(suffix))return ivReportEnglish(text.slice(0,-suffix.length))+label;
 }
 return text.split(/(\n+| · | → )/).map(part=>{
  const exact=ivEnglish(part);
  if(exact)return exact;
  const prefix=part.match(/^(조사 대상|관련 통계 HS|저장된 관계)[: ]+(.+)$/);
  if(prefix)return ({'조사 대상':'Research subject','관련 통계 HS':'Related HS code','저장된 관계':'Saved relationships'})[prefix[1]]+' · '+(ivEnglish(prefix[2])||prefix[2]);
  if(part.endsWith(' 조사 보고서'))return (ivEnglish(part.slice(0,-6))||part.slice(0,-6))+' research report';
  return part;
 }).join('');
}
function ivReportLanguage(doc){
 if(!ivReportInEnglish())return doc;
 const translate=ivReportEnglish;
 return {...doc,title:translate(doc.title),
  sections:doc.sections.map(section=>({...section,heading:translate(section.heading),text:translate(section.text)})),
  tables:(doc.tables||[]).map(table=>({...table,heading:translate(table.heading),columns:table.columns.map(translate),rows:table.rows.map(row=>row.map(translate))})),
  charts:(doc.charts||[]).map(chart=>({...chart,heading:translate(chart.heading),labels:(chart.labels||[]).map(translate),points:chart.points?.map(point=>({...point,name:translate(point.name)}))})),
  citations:doc.citations.map(cite=>({...cite,title:translate(cite.title)})),limitations:doc.limitations.map(translate)};
}
function ivReportHtml(doc){
 doc=ivReportLanguage(doc);
 return '<!doctype html><html lang="'+(ivReportInEnglish()?'en':'ko')+'"><meta charset="utf-8"><title>'+esc(doc.title)+'</title><style>h1{border-top:5px solid #245eda;padding-top:18px;font-size:26px;line-height:1.35}h2{font-size:18px;color:#17488c;break-after:avoid}th{background:#eef4ff}a{color:#2359ac}body{font:15px/1.7 sans-serif;max-width:900px;margin:35px auto;padding:20px;color:#243b50}table{border-collapse:collapse;width:100%}td,th{padding:8px;border:1px solid #cbd5df;text-align:left}p{white-space:pre-wrap;overflow-wrap:anywhere}svg{width:100%;height:auto}h2{margin-top:30px}figure{margin:25px 0;break-inside:avoid}@media print{body{margin:0}h2{break-after:avoid}tr{break-inside:avoid}}</style><body><strong style="color:#2359ac;letter-spacing:.06em">KOTRA</strong><h1>'+esc(doc.title)+'</h1>'+doc.sections.map(s=>'<h2>'+esc(s.heading)+'</h2><p>'+esc(s.text)+'</p>').join('')+(doc.charts||[]).filter(c=>!c.hidden).map(c=>'<figure><h2>'+esc(c.heading)+'</h2>'+ivReportChart(c)+'</figure>').join('')+(doc.tables||[]).map(t=>'<h2>'+esc(t.heading)+'</h2><table><tr>'+t.columns.map(v=>'<th>'+esc(v)+'</th>').join('')+'</tr>'+t.rows.map(r=>'<tr>'+r.map(v=>'<td>'+esc(v)+'</td>').join('')+'</tr>').join('')+'</table>').join('')+'<h2>'+(ivReportInEnglish()?'Sources':'출처')+'</h2>'+doc.citations.map(c=>'<p><a href="'+esc(safeUrl(c.url))+'">'+esc(c.title)+'</a> '+esc(c.url)+'</p>').join('')+'<h2>'+(ivReportInEnglish()?'Interpretation':'자료 해석')+'</h2>'+doc.limitations.map(t=>'<p>'+esc(t)+'</p>').join('')+'</body></html>';
}
async function ivResearchTools(token){
 if(token!==generation)return;const report=query().get('report');
 if(report){const b=document.createElement('button');b.type='button';b.textContent='저장된 보고서 미리보기';$('report-editor').querySelector('.actions').append(b);b.onclick=async()=>{try{const result=await get(researchApi+'/reports/'+encodeURIComponent(report)),doc=result.document,dialog=document.createElement('dialog');dialog.className='iv-report-preview';const close=document.createElement('button');close.textContent='닫기';const frame=document.createElement('iframe');frame.title='저장된 보고서 미리보기';frame.setAttribute('sandbox','');frame.srcdoc=ivReportHtml(doc);dialog.append(close,frame);document.body.append(dialog);close.onclick=()=>dialog.remove();dialog.addEventListener('cancel',()=>dialog.remove());dialog.showModal();}catch(e){notice(e.message,true);}};return;}
 if(typeof publicNotebook==='undefined')return;
 const tools=document.createElement('div');tools.className='actions iv-backup-tools';tools.innerHTML='<button id="iv-backup">자료 백업</button><label class="button" for="iv-import">백업 가져오기</label><input id="iv-import" type="file" accept="application/json,.json" hidden>';$('view').querySelector('.iv-flow-title').after(tools);
 $('iv-backup').onclick=()=>publicDownload(new Blob([JSON.stringify({format:'kotra-notebook-v1',notebook:publicNotebook(),calendar_notes:ivStorage('kotra-calendar-notes',{}),interests:ivStorage('kotra-sc-dates',[]),analysis:ivStorage('kotra-analysis-history',[])},null,2)],{type:'application/json'}),'kotra-personal-research.json');
 $('iv-import').onchange=async e=>{try{const f=e.target.files[0];if(!f)return;if(f.size>10000000)throw Error('백업은 10MB 이하여야 합니다.');const imported=JSON.parse(await f.text());ivValidateBackup(imported);const current=publicNotebook(),incoming=imported.notebook;for(const key of ['items','reports']){const ids=new Set(current[key].map(r=>r.id));for(const row of incoming[key])if(!ids.has(row.id)){current[key].push(row);ids.add(row.id);}}publicStore(current);if(imported.analysis?.length){const history=ivStorage('kotra-analysis-history',[]),seen=new Set(history.map(t=>JSON.stringify(t)));ivStore('kotra-analysis-history',[...history,...imported.analysis.filter(t=>!seen.has(JSON.stringify(t)))].slice(-20));}const notes=ivStorage('kotra-calendar-notes',{});ivStore('kotra-calendar-notes',{...imported.calendar_notes,...notes});ivStore('kotra-sc-dates',[...new Set([...ivStorage('kotra-sc-dates',[]),...imported.interests])]);await render();notice('백업을 병합했습니다. 같은 ID의 기존 자료는 보존했습니다.');}catch(err){notice(err.message,true);}};
}
function ivValidateBackup(value){
 if(value?.format!=='kotra-notebook-v1'||!Array.isArray(value.notebook?.items)||!Array.isArray(value.notebook?.reports)||!Array.isArray(value.interests)||typeof value.calendar_notes!=='object'||value.calendar_notes===null)throw Error('지원하는 조사 백업 파일이 아닙니다.');
 if(value.notebook.items.length>1000||value.notebook.reports.length>500)throw Error('백업 자료가 너무 많습니다.');
 for(const item of value.notebook.items){if(!/^[a-f0-9]{32}$/.test(item.id)||!Number.isInteger(item.version)||item.version<1||typeof item.title!=='string'||typeof item.kind!=='string'||typeof item.entity_id!=='string'||typeof item.note!=='string'||typeof item.tags!=='string'||typeof item.snapshot!=='object'||!Array.isArray(JSON.parse(item.source_urls_json)))throw Error('저장 자료 형식 오류');}
 for(const report of value.notebook.reports){const d=report.document;if(!/^[a-f0-9]{32}$/.test(report.id)||!Number.isInteger(report.version)||report.version<1||typeof report.title!=='string'||typeof d?.title!=='string'||!Array.isArray(d.sections)||!d.sections.every(s=>typeof s.heading==='string'&&typeof s.text==='string')||!Array.isArray(d.citations)||!d.citations.every(s=>typeof s.title==='string'&&typeof s.url==='string')||!Array.isArray(d.limitations))throw Error('보고서 형식 오류');}
 if(!Object.entries(value.calendar_notes).every(([k,v])=>/^\d{4}-\d{2}$/.test(k)&&typeof v==='string'&&v.length<=10000)||!value.interests.every(s=>typeof s==='string'&&s.length<200))throw Error('일정 백업 형식 오류');
 if(value.analysis!==undefined&&(!Array.isArray(value.analysis)||value.analysis.length>20||!value.analysis.every(t=>typeof t.question==='string'&&typeof t.result?.scope==='string'&&Array.isArray(t.result.sections)&&t.result.sections.every(s=>typeof s.title==='string'&&Array.isArray(s.facts)&&s.facts.every(f=>typeof f.text==='string'&&Array.isArray(f.citations))))))throw Error('분석 기록 형식 오류');
 return true;
}

function ivAnalysisTurn(question,result){return `<article class="sc-chat-question"><strong>조사 질문</strong><p>${esc(question)}</p></article><article class="sc-chat-answer"><p class="sc-slim-note">${esc(result.scope)}</p>${result.sections.map(s=>`<section><h3>${esc(s.title)}</h3>${s.facts.map(f=>`<p>${esc(f.text)}</p>${scSources(f.citations)}`).join('')}${s.note?`<details><summary>내 조사 메모</summary><p>${esc(s.note)}</p></details>`:''}</section>`).join('')}<details><summary>후속 조사 방향</summary><p>원문의 대상·시점·예외를 비교하고, 연결 기업의 제품·시설 원문에서 조사 범위를 좁혀보세요.</p><a href="/discovery">품목·기업·이슈 탐색 →</a></details></article>`;}
