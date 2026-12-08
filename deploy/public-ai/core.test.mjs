import test from 'node:test';
import assert from 'node:assert/strict';
import {providerError,publicEvidence,responseSchema,generate,selectAnalysis,validateResult,reserve,release,token,verify,sign,route,boundedText} from './core.mjs';

const a={issue_id:'ISS-1',analysis_id:'RA-1',input_sha256:'hash-1',title:'공식 이슈',as_of:'2026-12-08',temporal_state:'historical',facts:[{id:'F1',source_ids:['S1'],text:'과거 사실'}],actions:[{id:'A1',source_ids:['S2'],text:'조건별 대응'}],paths:[{company_id:'CO-A',company_name:'A',basis:'issue_subject',edge_ids:[],interpretation:'조사 맥락'}],scope_note:'조건부',gaps:[]};
const snapshot={version:'version',analyses:{'ISS-1':a},companies:['CO-A','CO-B'],products:['P1','P2'],issue_products:{'ISS-1':['P1']}};
const input={issue_id:'ISS-1',company_id:'',product_id:'',question:'공식 조건을 설명해 주세요.',input_sha256:'hash-1'};
const answer=()=>({findings:[{claim_id:'F1',interpretation:'과거 사실의 범위',evidence_ids:['S1']}],priorities:[{action_id:'A1',reason:'조건 대조',evidence_ids:['S2']}],questions:['적용 대상인가요?']});
const env={GEMINI_API_KEY:'offline-test-secret',SESSION_SECRET:'session-test-secret',GEMINI_MODEL:'gemini-test',AI_ENABLED:'true',ALLOWED_ORIGIN:'https://dkwl1020.github.io',DAILY_CALL_LIMIT:'10',IP_DAILY_LIMIT:'5',RESPONSE_SCHEMA:{type:'object',properties:{}}};
const response=value=>Response.json({candidates:[{finishReason:'STOP',content:{parts:[{text:JSON.stringify(value)}]}}]});
function storage(){let state={},queue=Promise.resolve();return{read:()=>structuredClone(state),transaction(fn){const run=queue.then(async()=>{const copy=structuredClone(state),tx={get:async k=>structuredClone(copy[k]),put:async(k,v)=>{copy[k]=structuredClone(v);}};const result=await fn(tx);state=copy;return result;});queue=run.catch(()=>{});return run;}};}
test('client evidence, unknown IDs and stale versions are rejected before AI',()=>{
 assert.throws(()=>selectAnalysis(snapshot,{...input,evidence:'injected'}));assert.throws(()=>selectAnalysis(snapshot,{...input,issue_id:'fake'}));assert.throws(()=>selectAnalysis(snapshot,{...input,input_sha256:'old'}));assert.throws(()=>selectAnalysis(snapshot,{...input,question:'x'.repeat(2001)}));assert.throws(()=>selectAnalysis(snapshot,{...input,company_id:'private-company'}));
 const scoped=selectAnalysis(snapshot,{...input,company_id:'CO-B',product_id:'P2'});assert.deepEqual(scoped.paths,[]);assert.equal(a.paths.length,1);
});
test('invented, cross-claim and duplicate citations cannot be displayed',()=>{
 assert.deepEqual(validateResult(answer(),a),answer());for(const bad of [()=>{const v=answer();v.findings[0].claim_id='fake';return v;},()=>{const v=answer();v.findings[0].evidence_ids=['S2'];return v;},()=>{const v=answer();v.findings.push(v.findings[0]);return v;}])assert.throws(()=>validateResult(bad(),a));
});
test('actual transport sends server key only to fixed Google endpoint and validates answer',async()=>{
 const result=await generate(a,input.question,env,async(url,options)=>{assert.match(url,/^https:\/\/generativelanguage.googleapis.com\/v1beta\/models\/gemini-test:generateContent$/);assert(!url.includes(env.GEMINI_API_KEY));assert.equal(options.headers['x-goog-api-key'],env.GEMINI_API_KEY);assert.equal(options.redirect,'error');const body=JSON.parse(options.body);assert(!('tools'in body));assert(!JSON.stringify(body).includes(env.GEMINI_API_KEY));return response(answer());});assert.equal(result.review_state,'needs_review');assert.equal(result.analysis_id,'RA-1');assert.deepEqual(result.result,answer());
});
test('503, quota, safety, truncation and wrong output do not silently retry',async()=>{
 for(const status of [400,401,403,404,429,500,503]){let calls=0;await assert.rejects(generate(a,'질문',env,async()=>{calls++;return new Response('private-error-key',{status});}),e=>e.code.startsWith('PROVIDER_HTTP_'+status+'_')&&e.status===(status===429?429:status===503?503:502)&&!e.message.includes('private-error-key'));assert.equal(calls,1);}
 await assert.rejects(generate(a,'질문',env,async()=>Response.json({candidates:[{finishReason:'MAX_TOKENS'}]})));
 await assert.rejects(generate(a,'질문',env,async()=>Response.json({promptFeedback:{blockReason:'SAFETY'}})));
 await assert.rejects(generate(a,'질문',env,async()=>response({invented:true})));
});
test('hard global/IP limits and concurrency persist across callers',async()=>{
 const db=storage(),ids=await Promise.all([reserve(db,'ip1','ask',env),reserve(db,'ip2','ask',env)]);await assert.rejects(reserve(db,'ip3','ask',env),e=>e.status===429);for(const id of ids)await release(db,id);
 for(let i=0;i<8;i++){const id=await reserve(db,'other'+i,'ask',env);await release(db,id);}await assert.rejects(reserve(db,'fresh-ip','ask',env),e=>e.status===429);assert.equal(db.read().state.calls,10);
 const perIp=storage();for(let i=0;i<5;i++){const id=await reserve(perIp,'same-ip','ask',env);await release(perIp,id);}await assert.rejects(reserve(perIp,'same-ip','ask',env));
});
test('failed calls stay charged, expired leases and UTC reset recover safely',async()=>{
 const db=storage(),now=Date.UTC(2026,11,8),one=await reserve(db,'ip','ask',env,now);await release(db,one);assert.equal(db.read().state.calls,1);
 await reserve(db,'ip','ask',env,now);await reserve(db,'other','ask',env,now);await assert.rejects(reserve(db,'third','ask',env,now));await reserve(db,'third','ask',env,now+121000);assert.equal(db.read().state.calls,4);
 await reserve(db,'ip','ask',env,now+86400000);assert.equal(db.read().state.calls,1);
});
test('reader session signatures bind role, expiry, origin and daily network identity',async()=>{
 const now=Date.now(),claims={role:'public_reader',origin:env.ALLOWED_ORIGIN,ip:'ip-hash',exp:now+60000},t=await token(env.SESSION_SECRET,claims);assert.equal((await verify(env.SESSION_SECRET,t,claims.origin,claims.ip,now)).role,'public_reader');
 for(const [origin,ip,time]of[['https://evil.test','ip-hash',now],[claims.origin,'other',now],[claims.origin,'ip-hash',now+120000]])await assert.rejects(verify(env.SESSION_SECRET,t,origin,ip,time));await assert.rejects(verify(env.SESSION_SECRET,t+'x',claims.origin,claims.ip,now));
});
test('body limits are enforced on actual bytes and not trusted content-length',async()=>{await assert.rejects(boundedText(new Response('x'.repeat(500)).body,100),e=>e.status===413);});
test('public boundary denies foreign origins, local admin routes, missing sessions and private fields',async()=>{
 let gateCalls=0;const gateway={...env,RISK_GATE:{idFromName:()=>0,get:()=>({fetch:async()=>{gateCalls++;return Response.json({ok:true});}})}};
 const req=(path,origin=env.ALLOWED_ORIGIN,body={},headers={})=>new Request('https://worker.test'+path,{method:'POST',headers:{Origin:origin,'Content-Type':'application/json','CF-Connecting-IP':'127.0.0.1',...headers},body:JSON.stringify(body)});
 assert.equal((await route(req('/v1/session','https://evil.test'),gateway,snapshot)).status,403);assert.equal((await route(req('/api/admin'),gateway,snapshot)).status,404);assert.equal((await route(req('/v1/ask'),gateway,snapshot)).status,401);assert.equal(gateCalls,0);
 const session=await(await route(req('/v1/session'),gateway,snapshot)).json();assert(session.token);assert.equal(gateCalls,1);assert(!JSON.stringify(session).includes(env.SESSION_SECRET));
 const denied=await route(req('/v1/ask',env.ALLOWED_ORIGIN,{...input,evidence:'injected'},{Authorization:'Bearer '+session.token}),gateway,snapshot);assert.equal(denied.status,400);assert.equal(gateCalls,1);
 const good=await route(req('/v1/ask',env.ALLOWED_ORIGIN,input,{Authorization:'Bearer '+session.token}),gateway,snapshot);assert.equal(good.status,200);assert.equal(gateCalls,2);
 const caps=await route(new Request('https://worker.test/v1/capabilities',{headers:{Origin:env.ALLOWED_ORIGIN}}),gateway,snapshot);const text=await caps.text();assert(!text.includes(env.GEMINI_API_KEY));assert(!text.includes(env.SESSION_SECRET));
});

test('compact generation schema constrains IDs while server still rejects cross-claim citations',()=>{
 const schema=responseSchema(a,{type:'object',properties:{questions:{type:'array'}}});
 assert.deepEqual(schema.properties.findings.items.properties.claim_id.enum,['F1']);
 assert.deepEqual(schema.properties.findings.items.properties.evidence_ids.items.enum,['S1']);
 assert.deepEqual(schema.properties.priorities.items.properties.action_id.enum,['A1']);
 assert.deepEqual(schema.properties.priorities.items.properties.evidence_ids.items.enum,['S2']);
 assert.equal(schema.properties.findings.maxItems,1);
});

test('public evidence deduplicates sources and preserves conditional action meaning',()=>{
 const source={id:'S1',url:'https://official.test/source',title:'Official',updated_at:'2026-12-01',claim_locations:['Scope'],private_note:'never-send'};
 const input=structuredClone(a);input.facts[0].sources=[source];input.actions[0]={...input.actions[0],source_ids:['S1'],sources:[source],applicability:'only covered entities',action_type:'conditional_obligation',private_note:'never-send'};
 const evidence=publicEvidence(input);
 assert.equal(Object.keys(evidence.sources).length,1);assert.equal(evidence.sources.S1.updated_at,'2026-12-01');
 assert.equal(evidence.actions[0].applicability,'only covered entities');assert.equal(evidence.actions[0].action_type,'conditional_obligation');
 assert.equal(evidence.as_of,a.as_of);assert(!JSON.stringify(evidence).includes('never-send'));assert(!('sources'in evidence.facts[0]));
});

test('provider diagnostics expose only bounded status classifications, never raw bodies',async()=>{
 const failure=await providerError(Response.json({error:{status:'UNAVAILABLE',message:'High demand private-secret https://private.test'}},{status:503}));
 assert.equal(failure.code,'PROVIDER_HTTP_503_UNAVAILABLE_CAPACITY');assert(!failure.message.includes('private-secret'));
 const hostile=await providerError(Response.json({error:{status:'private-secret',message:'private-secret'}},{status:400}));
 assert.equal(hostile.code,'PROVIDER_HTTP_400_UNKNOWN_OTHER');assert(!JSON.stringify(hostile).includes('private-secret'));
 const huge=await providerError(new Response('x'.repeat(9000),{status:403}));assert.equal(huge.status,502);assert.equal(huge.code,'PROVIDER_HTTP_403_UNKNOWN_OTHER');
});
