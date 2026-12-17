'use strict';
// Same public reference graph as the local API. No server or shared write store.
function publicGraph(catalog,params,ecosystem=false){
 const asOf=params.get('as_of')||new Date().toISOString().slice(0,10),relation=params.get('relation')||'supply',industry=params.get('industry')||'',root=params.get('company')||'CO-NVIDIA',direction=params.get('direction')||'both',hops=Number(params.get('hops')||2);
 const instant=new Date(asOf);
 if(!/^\d{4}-\d{2}-\d{2}$/.test(asOf)||!Number.isFinite(instant.getTime())||instant.toISOString().slice(0,10)!==asOf||!['supply','all'].includes(relation)||!['both','upstream','downstream'].includes(direction)||!Number.isInteger(hops)||hops<1||hops>3)throw Error('관계망 조회 조건을 확인하세요.');
 if(industry&&!catalog.industries.some(i=>i.industry_id===industry))throw Error('산업을 찾지 못했습니다.');
 const byId=Object.fromEntries(catalog.entities.map(n=>[n.id,n])),members=new Set(catalog.entities.filter(n=>!industry||n.industries.includes(industry)).map(n=>n.id));
 const eligible=catalog.relationships.filter(e=>(relation==='all'||scSupplyTypes.has(e.type))&&(!e.valid_from||e.valid_from.slice(0,10)<=asOf)&&(!e.valid_to||e.valid_to.slice(0,10)>=asOf));
 const distance=new Map(),selected=new Map();let truncated=false;
 if(ecosystem){
  for(const e of eligible.filter(e=>members.has(e.from)||members.has(e.to)).sort((a,b)=>a.id.localeCompare(b.id))){
   const peers=new Set([...distance.keys(),e.from,e.to]);if(peers.size>150||selected.size>=300){truncated=true;continue;}
   distance.set(e.from,null);distance.set(e.to,null);selected.set(e.id,e);
  }
  for(const id of [...members].sort())if(!distance.has(id)){if(distance.size>=150){truncated=true;break;}distance.set(id,null);}
 }else{
  if(!byId[root])throw Error('기업을 찾지 못했습니다.');distance.set(root,0);const queue=[root];
  while(queue.length){const id=queue.shift();if(distance.get(id)>=hops)continue;
   for(const e of eligible){const next=direction!=='upstream'&&e.from===id?e.to:direction!=='downstream'&&e.to===id?e.from:null;if(next===null)continue;
    if(selected.size>=300||(!distance.has(next)&&distance.size>=150)){truncated=true;continue;}
    selected.set(e.id,e);if(!distance.has(next)){distance.set(next,distance.get(id)+1);queue.push(next);}
   }
  }
 }
 return {root:ecosystem?null:root,...(ecosystem?{scope:'industry',industry}:{hops,direction}),relation,as_of:asOf,nodes:[...distance].map(([id,hop])=>({...byId[id],hop})),edges:[...selected.values()],truncated,semantics:'공식 자료에 기록된 기업 관계입니다. 동일 제품·물량의 연속 이동을 뜻하지 않습니다.'};
}
function publicCompany(catalog,id){
 const node=catalog.entities.find(n=>n.id===id);if(!node)throw Error('기업을 찾지 못했습니다.');
 return {...node,facilities:catalog.facilities.filter(f=>[f.owner_company_id,f.operator_company_id,f.related_company_id].includes(id)),relationships:catalog.relationships.filter(e=>e.from===id||e.to===id)};
}
