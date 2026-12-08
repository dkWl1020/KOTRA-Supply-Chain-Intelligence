import {DurableObject} from 'cloudflare:workers';
import snapshot from './evidence.json';
import schema from './schema.json';
import {json,ApiError,selectAnalysis,generate,reserve,release,route} from './core.mjs';

export class RiskGate extends DurableObject{
 constructor(ctx,env){super(ctx,env);this.ctx=ctx;this.env=env;}
 async reserve(ip,kind){return reserve(this.ctx.storage,ip,kind,this.env);}
 async fetch(request){
  try{
   const input=await request.json(),ip=input.ip;
   if(input.kind==='session'){await this.reserve(ip,'session');return json({ok:true});}
   const a=selectAnalysis(snapshot,input.body),id=await this.reserve(ip,'ask');
   try{return json({id,status:'completed',result:await generate(a,input.body.question,{...this.env,RESPONSE_SCHEMA:schema})});}
   finally{await release(this.ctx.storage,id);}
  }catch(e){return json({error:e instanceof ApiError?e.message:'분석 서버 요청을 처리하지 못했습니다.',code:e.code||null},e instanceof ApiError?e.status:500);}
 }
}
export default{async fetch(request,env){return route(request,env,snapshot);}};
