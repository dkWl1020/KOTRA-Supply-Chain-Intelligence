"""Local-only HTTP API. The development server is not a multi-user deployment."""
import json,mimetypes,os,sqlite3,urllib.parse
from http.server import BaseHTTPRequestHandler,ThreadingHTTPServer
from pathlib import Path
from .store import *
from .services import *
from ingest.feeds import collect_usgs
from .census_stats import census_series
from .economic_stats import economic_series
from .research import Conflict as ResearchConflict
from . import operations
READABLE={'regions','region_memberships','industries','companies','facilities','products','activities','statistics','projects','relationships','routes','route_segments','risk_profiles','events','event_impacts','regulations','response_options','sources','evidence','metric_definitions','classification_mappings','relationship_routes','regulation_scopes','evaluation_cases','region_industries','collection_sources','company_contexts','watchlists','alerts','analysis_runs','review_history','reports','ingestion_runs','record_versions'}

def query_data(db,table,params):
    if table not in READABLE:raise ValueError('이 데이터셋은 조회할 수 없어요')
    rs=rows(db,table); q=params.get('q','').strip().casefold()
    if q:rs=[r for r in rs if q in ' '.join(str(v) for v in r.values() if v is not None).casefold()]
    region=params.get('region_id'); industry=params.get('industry_id')
    if region:
        members={region}
        # Bay9 is nested inside the 48-county Northern California research region.
        # Expand for record filtering only; never add nested aggregates together.
        if region=='US-CA-NORTH':members.add('US-CA-BAY9')
        memberships=rows(db,'region_memberships');regions=rows(db,'regions')
        while True:
            expanded=members|{r['member_region_id'] for r in memberships if r['research_region_id'] in members}|{r['region_id'] for r in regions if r.get('parent_id') in members}
            if expanded==members:break
            members=expanded
        facilities={r['facility_id'] for r in rows(db,'facilities') if r.get('region_id') in members}
        companies={r['operator_company_id'] for r in rows(db,'facilities') if r['facility_id'] in facilities}
        if table=='companies':rs=[r for r in rs if r['company_id'] in companies]
        elif table=='relationships':rs=[r for r in rs if r.get('from_company_id') in companies or r.get('to_company_id') in companies]
        elif 'region_id' in columns(db,table):rs=[r for r in rs if r.get('region_id') in members]
        elif table=='events':rs=[r for r in rs if r.get('location_ref') in members]
    if industry:
        if 'industry_id' in columns(db,table):rs=[r for r in rs if r.get('industry_id')==industry]
        elif table in ('companies','relationships'):
            ids={r['company_id'] for r in rows(db,'activities') if r.get('industry_id')==industry}
            rs=[r for r in rs if r['company_id'] in ids] if table=='companies' else [r for r in rs if r.get('from_company_id') in ids or r.get('to_company_id') in ids]
    for k,v in params.items():
        if k not in ('q','region_id','industry_id','limit','offset') and k in columns(db,table):rs=[r for r in rs if str(r.get(k,''))==v]
    total=len(rs);offset=max(0,int(params.get('offset',0)));limit=min(1000,max(1,int(params.get('limit',100))))
    return {'rows':rs[offset:offset+limit],'total':total}

class Handler(BaseHTTPRequestHandler):
    server_version='KSeattleLocal/1.0'
    def log_message(self,format,*args):pass
    def send(self,obj,status=200,ctype='application/json; charset=utf-8'):
        body=(dumps(obj) if ctype.startswith('application/json') else obj).encode() if not isinstance(obj,bytes) else obj
        self.send_response(status)
        for key,value in [('Content-Type',ctype),('Content-Length',str(len(body))),('X-Content-Type-Options','nosniff'),('Cache-Control','no-store'),('Referrer-Policy','strict-origin-when-cross-origin')]:self.send_header(key,value)
        self.send_header('Content-Security-Policy',"default-src 'self'; script-src 'self' 'unsafe-inline' https://unpkg.com; style-src 'self' 'unsafe-inline' https://unpkg.com; img-src 'self' data: https://*.tile.openstreetmap.org https://unpkg.com; connect-src 'self' https://*.tile.openstreetmap.org; frame-src 'self' https://www.openstreetmap.org; frame-ancestors 'none'; object-src 'none'; base-uri 'self'")
        for key,value in getattr(self,'response_headers',[]):self.send_header(key,value)
        self.end_headers();self.wfile.write(body)
        try:operations.audit(ROOT/'runtime'/'operations.sqlite',getattr(self,'request_role',None),getattr(self,'request_method','GET'),self.path,status)
        except (OSError,sqlite3.Error):pass
    def handle_request(self,method):
        db=None
        self.response_headers=[];self.request_method=method;self.request_role=None
        try:
            u=urllib.parse.urlsplit(self.path);path=u.path;params={k:v[-1] for k,v in urllib.parse.parse_qs(u.query).items()}
            host=self.headers.get('Host','').split(':')[0]
            if host not in ('localhost','127.0.0.1','[::1]'):return self.send({'error':'로컬 실행 주소만 허용해요'},403)
            data={}
            if method!='GET':
                origin=self.headers.get('Origin')
                if origin and urllib.parse.urlsplit(origin).netloc!=self.headers.get('Host'):return self.send({'error':'다른 사이트의 쓰기 요청은 허용하지 않아요'},403)
                if not self.headers.get('Content-Type','').startswith('application/json'):return self.send({'error':'JSON 요청이 필요해요'},415)
                length=int(self.headers.get('Content-Length',0))
                if not 0<=length<=2_000_000:return self.send({'error':'요청 크기 초과'},413)
                data=json.loads(self.rfile.read(length) or b'{}')
                if not isinstance(data,dict):raise ValueError('객체 형식 요청이 필요해요')
            if path=='/api/session':
                self.request_role=operations.role(self.headers)
                if method=='GET':return self.send({'mode':'roles'if operations.config()is not None else'local','role':self.request_role})
                if method=='POST':
                    session,who=operations.login(data.get('token'))
                    self.response_headers=[('Set-Cookie','kotra_session='+session+'; HttpOnly; SameSite=Strict; Path=/; Max-Age=28800')]
                    return self.send({'role':who})
                return self.send({'error':'경로 오류'},404)
            if path=='/api/session/logout' and method=='POST':
                from http.cookies import SimpleCookie
                cookie=SimpleCookie(self.headers.get('Cookie',''))
                if cookie.get('kotra_session'):operations.SESSIONS.pop(cookie['kotra_session'].value,None)
                self.response_headers=[('Set-Cookie','kotra_session=; HttpOnly; SameSite=Strict; Path=/; Max-Age=0')]
                return self.send({'status':'signed_out'})
            if path.startswith('/api/'):
                self.request_role=operations.role(self.headers)
                if not operations.allowed(self.request_role,method,path):
                    return self.send({'error':'로그인이 필요합니다.'if self.request_role is None else'이 역할에는 접근 권한이 없습니다.'},401 if self.request_role is None else 403)
            if not path.startswith('/api/'):
                if method!='GET':return self.send({'error':'경로 오류'},404)
                workspace_routes={'/','/dashboard','/discovery','/companies','/facilities',
                                  '/industries','/regions','/map','/supply-chain','/research','/events','/issues','/admin'}
                normalized=path.rstrip('/') or '/'
                is_detail=any(normalized.startswith(prefix) and len(normalized.split('/'))==3
                              for prefix in ('/companies/','/facilities/','/issuers/','/events/','/issues/'))
                rel=('workspace.html' if normalized in workspace_routes or is_detail
                     else urllib.parse.unquote(path.lstrip('/')))
                if rel=='company_candidates_template.csv':
                    return self.send((ROOT/'examples'/rel).read_bytes(),ctype='text/csv; charset=utf-8')
                file=(ROOT/'web'/rel).resolve()
                if not file.is_relative_to((ROOT/'web').resolve()) or not file.is_file():return self.send({'error':'파일이 없어요'},404)
                return self.send(file.read_bytes(),ctype=(mimetypes.guess_type(file.name)[0] or 'application/octet-stream')+'; charset=utf-8')
            # Route read-only explorer requests through the existing EPA/FRS handler.
            if path=='/api/workspace/boundaries' and method=='GET':
                from .workspace_geography import boundary
                return self.send(boundary(ROOT,params.get('region','US-CA-NORTH')))
            if path.startswith('/api/admin/intake'):
                from . import workspace_admin
                store=ROOT/'runtime'/'candidate_intake.sqlite'
                if path=='/api/admin/intake' and method=='GET':return self.send(workspace_admin.batches(store))
                if path=='/api/admin/intake/preview' and method=='POST':return self.send(workspace_admin.preview(store,ROOT,data))
                if path=='/api/admin/intake/commit' and method=='POST':return self.send(workspace_admin.commit(store,data))
                return self.send({'error':'관리 경로 오류'},404)
            if method=='GET' and path=='/api/workspace/industries':
                from .industry_scope import catalog
                return self.send(catalog())
            if method=='GET' and path=='/api/dashboard/summary':
                from .dashboard import summary
                return self.send(summary(db_path(),params))
            if path=='/api/supply-chain/risk' and method=='GET':
                from .risk_analysis import analyze as risk_analyze
                return self.send(risk_analyze(db_path(),params.get('issue',''),params.get('company',''),params.get('product','')))
            if path=='/api/supply-chain/risk-capabilities' and method=='GET':
                from .risk_ai import capabilities
                return self.send(capabilities())
            if path=='/api/supply-chain/risk-briefing' and method=='GET':
                from .risk_analysis import analyze as risk_brief_analyze
                from .risk_briefings import bundle
                analysis=risk_brief_analyze(db_path(),params.get('issue',''))
                return self.send({'briefing':bundle({analysis['issue_id']:analysis}).get(analysis['issue_id'])})
            if method=='GET' and path.startswith('/api/supply-chain/'):
                from . import supply_chain_data as sc
                if path=='/api/supply-chain/investigation':
                    from .investigation import load
                    return self.send(load())
                if path=='/api/supply-chain/activity':
                    from .supply_chain_events import activity
                    return self.send(activity(db_path(),params.get('region',''),params.get('company','')))
                if path=='/api/supply-chain/event':
                    from .supply_chain_events import detail
                    return self.send(detail(db_path(),params.get('id','')))
                if path=='/api/supply-chain/calendar':
                    from .supply_chain_events import calendar
                    return self.send(calendar(db_path(),params.get('as_of')))
                if path=='/api/supply-chain/product':
                    from .product_intelligence import product
                    return self.send(product(db_path(),params.get('id','')))
                if path=='/api/supply-chain/catalog':return self.send(sc.catalog(db_path()))
                if path=='/api/supply-chain/ecosystem':return self.send(sc.ecosystem(db_path(),params.get('industry',''),params.get('relation','supply'),params.get('as_of')))
                if path=='/api/supply-chain/company':return self.send(sc.company(db_path(),params.get('id','')))
                if path=='/api/supply-chain/network':return self.send(sc.network(db_path(),params.get('company','CO-MICRON'),int(params.get('hops',2)),params.get('direction','both'),params.get('as_of'),params.get('relation','supply')))
                return self.send({'error':'공급망 경로 오류'},404)
            if method=='GET' and path=='/api/workspace/events':
                from .workspace_events import events
                return self.send(events(ROOT/'runtime'/'events_v6.sqlite',params))
            if method=='GET' and path=='/api/workspace/event':
                from .workspace_events import detail as event_detail
                item=event_detail(ROOT/'runtime'/'events_v6.sqlite',params.get('id',''))
                return self.send(item if item else {'error':'사건이 없습니다.'},200 if item else 404)
            if path.startswith('/api/workspace/research/risk-analyses'):
                from . import risk_jobs
                from .risk_analysis import analyze as risk_analyze
                risk_store=ROOT/'runtime'/'risk_ai_jobs.sqlite'
                if method=='POST' and path=='/api/workspace/research/risk-analyses':
                    if self.client_address[0] not in ('127.0.0.1','::1'):
                        return self.send({'error':'AI 작업은 로컬 실행에서만 허용합니다.'},403)
                    analysis=risk_analyze(db_path(),data.get('issue_id',''),data.get('company_id',''),data.get('product_id',''))
                    return self.send(risk_jobs.create(risk_store,analysis,data.get('question','')),202)
                if method=='GET' and len(path.strip('/').split('/'))==5:
                    return self.send(risk_jobs.get(risk_store,path.rsplit('/',1)[-1]))
                return self.send({'error':'분석 작업 경로 오류'},404)
            if path=='/api/workspace/research/analyze' and method=='POST':
                from .research_analysis import analyze as analyze_saved_evidence
                return self.send(analyze_saved_evidence(ROOT/'runtime'/'research.sqlite',data))
            if path.startswith('/api/workspace/research/'):
                from . import research
                research_db=ROOT/'runtime'/'research.sqlite'
                facility_db=ROOT/'runtime'/'epa_facility_candidates.sqlite'
                pieces=path.strip('/').split('/')
                kind=pieces[3] if len(pieces)>3 else ''
                if kind not in ('items','reports'):return self.send({'error':'리서치 경로 오류'},404)
                if method=='GET' and len(pieces)==4:
                    return self.send(research.read(research_db,kind))
                if method=='GET' and kind=='reports' and len(pieces) in (5,6):
                    item=research.read(research_db,report_id=pieces[4])
                    if not item:return self.send({'error':'보고서가 없습니다.'},404)
                    if len(pieces)==6 and pieces[5]=='export':
                        from .document_export import export
                        format=params.get('format','html')
                        payload,mime=export(item['document'],format)
                        self.response_headers.append(('Content-Disposition','attachment; filename="kotra_report.'+format+'"'))
                        return self.send(payload,ctype=mime)
                    if len(pieces)==5:return self.send(item)
                if method=='POST' and len(pieces)==4:
                    result=(research.save(research_db,facility_db,db_path(),data) if kind=='items'
                            else research.create_report(research_db,data))
                    return self.send(result,201)
                if method=='PATCH' and len(pieces)==5:
                    result=(research.edit_item(research_db,pieces[4],data) if kind=='items'
                            else research.edit_report(research_db,pieces[4],data))
                    return self.send(result)
                return self.send({'error':'리서치 경로 오류'},404)
            if method=='GET' and path=='/api/supply-evidence':
                from .supply_evidence import browse as supply_browse
                return self.send(supply_browse(ROOT/'runtime'/'epa_facility_candidates.sqlite',params.get('kind','sec'),params.get('q',''),params.get('category',''),params.get('offset',0),params.get('limit',40)))
            if method=='GET' and path=='/api/workspace/network':
                from .evidence_graph import network
                return self.send(network(db_path(),params.get('company',''),int(params.get('hops',1)),params.get('as_of')))
            if method=='GET' and path.startswith('/api/workspace/'):
                from .workspace_data import browse, facility, issuer, map_data
                facility_db=ROOT/'runtime'/'epa_facility_candidates.sqlite'
                if path=='/api/workspace/search':return self.send(browse(facility_db,params))
                if path=='/api/workspace/map':return self.send(map_data(facility_db,params))
                if path=='/api/workspace/facility':
                    item=facility(facility_db,params.get('id',''))
                    return self.send(item if item else {'error':'시설을 찾을 수 없습니다.'},200 if item else 404)
                if path=='/api/workspace/issuer':
                    item=issuer(facility_db,params.get('cik',''))
                    return self.send(item if item else {'error':'발행인 자료가 없습니다.'},200 if item else 404)
                return self.send({'error':'지원하지 않는 경로입니다.'},404)
            # Keep the core API (including all write methods) on this handler.
            explorer_pages = {'/dashboard', '/discovery', '/supply-chain', '/research',
                              '/companies', '/explore', '/industry'}
            explorer_api = ('/api/companies/', '/api/epa/', '/api/unified/',
                            '/api/platform/', '/api/industry/')
            if method == 'GET' and (path.rstrip('/') in explorer_pages or
                                    path.startswith(explorer_api)):
                from ingest.epa_facility_platform import handler_factory, ROOT as explorer_root
                explorer_db = explorer_root / 'runtime' / 'epa_facility_candidates.sqlite'
                return handler_factory(explorer_db).do_GET(self)
            if method=='GET' and path=='/api/regional-economy/cbp':
                from .phase12_economy import series
                return self.send(series(db_path(),params.get('naics','00')))
            db=connect();parts=path.strip('/').split('/')
            if method=='GET':
                if path=='/api/economic/series':
                    def economic_year(name):
                        value=params.get(name)
                        if value is None:return None
                        if not value.isdecimal():raise ValueError('Invalid year')
                        return int(value)
                    return self.send(economic_series(db_path(),params.get('region_id',''),params.get('metric','gdp'),params.get('series_key'),economic_year('start_year'),economic_year('end_year')))
                if path=='/api/census/series':
                    def optional_year(name):
                        value=params.get(name)
                        if value is None:return None
                        if not value.isdecimal():raise ValueError('Invalid year')
                        return int(value)
                    return self.send(census_series(db_path(),params.get('region_id',''),params.get('metric','population'),optional_year('start_year'),optional_year('end_year')))
                if path=='/api/catalog':return self.send({'counts':{t:db.execute(f'SELECT COUNT(*) FROM "{t}"').fetchone()[0] for t in sorted(READABLE) if t in tables(db)},'datasets':sorted(READABLE),'mode':'single_operator','ai_configured':bool(os.environ.get('OPENAI_API_KEY') and os.environ.get('OPENAI_MODEL'))})
                if path.startswith('/api/data/'):return self.send(query_data(db,parts[2],params))
                if path=='/api/search':return self.send({'rows':search(db,params.get('q',''))})
                if path=='/api/map':return self.send({'facilities':[r for r in rows(db,'facilities') if r.get('latitude') is not None and r.get('longitude') is not None]})
                if len(parts)==4 and parts[1]=='reports' and parts[3]=='export':return self.send(export_report(db,parts[2]),ctype='text/html; charset=utf-8')
            if method=='POST':
                if path=='/api/analyze':return self.send(analyze(db,data))
                if path=='/api/reports':return self.send(make_report(db,data),201)
                if path=='/api/watchlists':return self.send(create_watchlist(db,data),201)
                if path=='/api/refresh-alerts':return self.send(refresh_alerts(db))
                if path=='/api/ingest/usgs':return self.send(collect_usgs(db))
                if len(parts)==4 and parts[1]=='reports' and parts[3]=='review':return self.send(review_report(db,parts[2],data))
            if method=='PATCH':
                if len(parts)==3 and parts[1]=='reports':return self.send(edit_report(db,parts[2],data))
                if len(parts)==3 and parts[1]=='alerts':return self.send(update_alert(db,parts[2],data))
            self.send({'error':'지원하지 않는 API 경로예요'},404)
        except ResearchConflict as exc:
            if db:db.rollback()
            self.send({'error':str(exc)},409)
        except (ValueError,KeyError,json.JSONDecodeError,sqlite3.IntegrityError) as exc:
            if db:db.rollback()
            self.send({'error':str(exc)},400)
        except Exception as exc:
            if db:db.rollback()
            self.send({'error':'작업에 실패했어요. 설정과 입력 자료를 점검해 주세요.','error_type':type(exc).__name__},500)
        finally:
            if db:db.close()
    def do_GET(self):self.handle_request('GET')
    def do_POST(self):self.handle_request('POST')
    def do_PATCH(self):self.handle_request('PATCH')
def serve(port=8000):
    print(f'KOTRA local prototype: http://127.0.0.1:{port} (Ctrl+C to stop)')
    ThreadingHTTPServer(('127.0.0.1',port),Handler).serve_forever()
