'use strict';
// Shared browser-only read model. Paths describe research context, never damage propagation.
const IV_STATUS={historical:'과거 사례',resolved:'종료',monitoring:'정책·상황 검토',upcoming:'예정'};
const IV_KINDS={labor:'노사·생산',safety:'안전·검사',policy:'정책·규제',energy:'전력·인프라',food:'식품·추적',weather:'기상·재난',quality:'품질·프로젝트',continuity:'공급 연속성',logistics:'운항·물류'};
function ivIssueRisk(issue){return issue.status==='historical'||issue.status==='resolved'?null:issue.assessment?.level||null;}
function ivCurrent(issue){return !['historical','resolved'].includes(issue.status);}
function ivHomeGroups(issues,filters,catalog){
 const matched=issues.filter(i=>ivMatch(i,filters,catalog));
 const direct=i=>i.scope_type!=='national_policy_context'&&(!filters.region||i.region_ids?.some(r=>ivRegions(filters.region).includes(r)));
 return {local:matched.filter(i=>ivCurrent(i)&&direct(i)),common:matched.filter(i=>ivCurrent(i)&&!direct(i)),history:matched.filter(i=>!ivCurrent(i))};
}
function ivRegions(region){return region==='US-CA-NORTH'?['US-CA-NORTH','US-CA-BAY9']:[region];}
// Keep Aleutian coordinates beside mainland Alaska across the date line.
function ivMapCoordinate(coordinates,region){const [lon,lat,alt]=coordinates;return [lat,region==='US-AK'&&lon>0?lon-360:lon,...(alt===undefined?[]:[alt])];}
function ivHomeTopicOptions(c,p){
 const product=p.get('product'),industry=p.get('industry');
 return `<option value="">전체 산업·품목</option>${c.industries.map(i=>`<option value="${i.industry_id}" ${industry===i.industry_id&&!product?'selected':''}>${esc(i.industry_name)}</option>`).join('')}${product?`<option value="${esc(product)}" selected>세부 품목 · ${esc(ivProductName(c,product))}</option>`:''}`;
}
function ivCompanyRegions(catalog,id){return [...new Set(catalog.facilities.filter(f=>[f.related_company_id,f.owner_company_id,f.operator_company_id].includes(id)).map(f=>f.region_id).filter(Boolean))];}
function ivPaths(catalog,issue,maxHops=2){
 const names=new Set(catalog.entities.map(n=>n.id)),paths=new Map(),queue=[];
 for(const id of issue.company_ids||[])if(names.has(id)){paths.set(id,{company_id:id,hops:0,edges:[],basis:'이슈 원문의 관련 기업'});queue.push(id);}
 while(queue.length){const id=queue.shift(),current=paths.get(id);if(current.hops>=maxHops)continue;
  for(const edge of catalog.relationships){if(!scSupplyTypes.has(edge.type)||!edge.evidence?.length)continue;const today=new Date().toISOString().slice(0,10);if(edge.valid_from&&edge.valid_from>today||edge.valid_to&&edge.valid_to<today)continue;
   const next=edge.from===id?edge.to:edge.to===id?edge.from:null;if(!next||paths.has(next))continue;
   paths.set(next,{company_id:next,hops:current.hops+1,edges:[...current.edges,edge],basis:'공식 기업 관계에 따른 조사 연결'});queue.push(next);
   if(paths.size>=100)return [...paths.values()];
  }
 }
 return [...paths.values()];
}
function ivMatch(issue,filters,catalog){
 const {region='',product='',industry='',company='',q='',status='',kind='',risk=''}=filters;
 if(status&&issue.status!==status||kind&&issue.kind!==kind||risk&&(ivIssueRisk(issue)||'unknown')!==risk)return false;
 if(product&&!issue.product_ids?.includes(product))return false;
 if(industry&&!issue.industry_ids?.includes(industry))return false;
 if(company&&!ivPaths(catalog,issue).some(p=>p.company_id===company))return false;
 if(region&&issue.scope_type!=='national_policy_context'&&!issue.region_ids?.some(id=>ivRegions(region).includes(id))&&!ivPaths(catalog,issue).some(p=>ivCompanyRegions(catalog,p.company_id).some(id=>ivRegions(region).includes(id))))return false;
 if(q){const needle=q.toLocaleLowerCase(),companies=catalog.entities.filter(n=>issue.company_ids?.includes(n.id)),products=catalog.products.filter(p=>issue.product_ids?.includes(p.product_id));
  const text=[issue.title,issue.summary,...(issue.facts||[]).map(f=>f.text),...companies.map(n=>n.name+' '+n.name_en),...products.map(p=>p.product_name+' '+(p.related_hs6||''))].join(' ').toLocaleLowerCase();if(!text.includes(needle))return false;}
 return true;
}
function ivCalendarRows(issues,asOf,legacy=[]){
 const today=new Date(asOf+'T00:00:00Z');const curated=issues.flatMap(issue=>(issue.calendar||[]).map(row=>({...row,issue_id:issue.id,issue_title:issue.title,region_ids:issue.region_ids,product_ids:issue.product_ids,event_kind:issue.kind,days:Math.round((new Date(row.date+'T00:00:00Z')-today)/86400000)}))).sort((a,b)=>a.date.localeCompare(b.date));
 const seen=new Set(curated.map(r=>r.date+'|'+r.sources?.[0]?.url));const extras=legacy.filter(r=>!seen.has(r.date+'|'+r.sources?.[0]?.url)&&!(r.id?.startsWith('REG-RISK-FOOD:')&&r.date==='2028-07-20')).map(r=>({...r,scope_note:r.scope_note||'공식 정책의 '+r.kind+' 일정',product_ids:r.product_ids||[],days:Math.round((new Date(r.date+'T00:00:00Z')-today)/86400000)}));return [...curated,...extras].sort((a,b)=>a.date.localeCompare(b.date));
}
function ivIcs(rows){
 const escape=s=>String(s??'').replace(/\\/g,'\\\\').replace(/\r?\n/g,'\\n').replace(/,/g,'\\,').replace(/;/g,'\\;');
 const fold=s=>{const encoder=new TextEncoder();let lines=[],part='';for(const char of s){if(encoder.encode(part+char).length>73){lines.push(part);part=' '+char;}else part+=char;}lines.push(part);return lines.join('\r\n');};
 const stamp=new Date().toISOString().replace(/[-:]/g,'').replace(/\.\d{3}/,'');
 const lines=['BEGIN:VCALENDAR','VERSION:2.0','PRODID:-//KOTRA Research//Public Calendar//KO','CALSCALE:GREGORIAN'];
 for(const row of rows){if(!/^\d{4}-\d{2}-\d{2}$/.test(row.date))throw Error('일정 날짜 오류');const end=new Date(row.date+'T00:00:00Z');if(!Number.isFinite(end.getTime())||end.toISOString().slice(0,10)!==row.date)throw Error('일정 날짜 오류');end.setUTCDate(end.getUTCDate()+1);
  lines.push('BEGIN:VEVENT','UID:'+escape(row.id)+'@kotra-research','DTSTAMP:'+stamp,'DTSTART;VALUE=DATE:'+row.date.replaceAll('-',''),'DTEND;VALUE=DATE:'+end.toISOString().slice(0,10).replaceAll('-',''),'SUMMARY:'+escape(row.title),'DESCRIPTION:'+escape([row.kind,row.scope_note,...(row.sources||[]).map(s=>s.url)].filter(Boolean).join('\n')),'END:VEVENT');}
 return [...lines,'END:VCALENDAR'].map(fold).join('\r\n')+'\r\n';
}

const IV_ISSUE_SUMMARIES={"ISS-BOEING-IAM-2024":"2024년 IAM 파업 종료·생산 재개 경과","ISS-FAA-7379-2024":"특정 737-9 검사·시정조치 및 증산 제한 경과","ISS-MICRON-IDAHO-CAPACITY-ENERGY":"Boise 신규 fab 전력 계약·승인 요금표·증설 일정","ISS-CHIPS-GUARDRAILS":"CHIPS 협약 수혜자의 해외 투자·기술협력 요건","ISS-FDA-FOOD-TRACEABILITY":"대상 식품·사업자 추적기록 및 집행 유예 기준","ISS-BIS-REMOTE-ACCESS-2026":"첨단 반도체·해외 데이터센터 원격 접근 수출통제","ISS-FAA-SUPPLIER-OVERSIGHT-2026":"항공기 제조·공급사 품질보증 감독 및 의심 부품 대응","ISS-FAA-737-STRUCTURE-2026":"특정 737 MAX 기체 구조 검사·조치 요건","ISS-VESTAS-OFFSHORE-QUALITY":"해상풍력 프로젝트 운영비 증가·공급사 품질 조건","ISS-LONZA-SUPPLY-CONTINUITY":"핵심 원료·대체 공급사·제조거점의 공급 연속성","ISS-TRIDENT-RECALL-2021":"2021년 연어버거 특정 로트의 금속 이물 가능성·자발적 회수","ISS-AMD-EXPORT-LICENSES":"Instinct MI308·MI325 제품별 수출 허가·출하 조건","ISS-MAERSK-SUEZ-ROUTING":"AE1·AE2·AE3 수에즈 경유 전환 계획·보안 조건"};
const ivIssueSummary=issue=>IV_ISSUE_SUMMARIES[issue.id||issue.issue_id]||issue.summary||'';
