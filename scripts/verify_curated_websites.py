"""Check explicit curated-company site candidates; retain failures and evidence separately."""
import hashlib,json,re,time
from pathlib import Path
from urllib.request import Request,urlopen
from urllib.error import HTTPError,URLError
from urllib.parse import urlsplit
from concurrent.futures import ThreadPoolExecutor
ROOT=Path(__file__).resolve().parents[1]
# Explicit research candidates, never generated from company names or domain guesses at runtime.
SITES={
 'CO-INTEL':('https://www.intel.com/','Intel'),'CO-LONZA':('https://www.lonza.com/','Lonza'),'CO-ROCHE':('https://www.roche.com/','Roche'),
 'CO-GENENTECH':('https://www.gene.com/','Genentech'),'CO-SKHYNIX':('https://www.skhynix.com/','SK hynix'),'CO-SAMSUNG':('https://www.samsung.com/','Samsung'),
 'CO-KAI':('https://www.koreaaero.com/','Korea Aerospace'),'CO-MICROSOFT':('https://www.microsoft.com/','Microsoft'),'CO-AMAZON':('https://www.aboutamazon.com/','Amazon'),
 'CO-UEC':('https://www.umatillaelectric.com/','Umatilla'),'CO-LH':('https://www.lnh.net/','L&H'),'CO-RESONON':('https://resonon.com/','Resonon'),
 'CO-BRIDGER':('https://www.bridgerphotonics.com/','Bridger'),'CO-AIDEA':('https://www.aidea.org/','Alaska Industrial'),'CO-CONOCOPHILLIPS':('https://www.conocophillips.com/','ConocoPhillips'),
 'CO-SIBANYE':('https://www.sibanyestillwater.com/','Sibanye'),'CO-WEYERHAEUSER':('https://www.weyerhaeuser.com/','Weyerhaeuser'),
 'CO-LAMBWESTON':('https://www.lambweston.com/','Lamb Weston'),'CO-PACIFIC':('https://www.pacificseafood.com/','Pacific Seafood'),
 'CO-TRIDENT':('https://www.tridentseafoods.com/','Trident'),'CO-SILVERBAY':('https://www.silverbayseafoods.com/','Silver Bay'),
 'CO-ECPHILLIPS':('https://www.ecphillipsalaska.com/','Phillips'),'CO-CALPINE':('https://www.calpine.com/','Calpine'),'CO-IDAHOPOWER':('https://www.idahopower.com/','Idaho Power'),
 'CO-SIERRAPACIFIC':('https://www.spi-ind.com/','Sierra Pacific'),'CO-NWSA':('https://www.nwseaportalliance.com/','Northwest Seaport'),
 'CO-OAKLAND':('https://www.portofoakland.com/','Oakland'),'CO-TOTE':('https://www.totemaritime.com/','TOTE'),
 'CO-MATSON':('https://www.matson.com/','Matson'),'CO-ALASKARR':('https://www.alaskarailroad.com/','Alaska Railroad')}
for old,new in {'CO-CONOCOPHILLIPS':'CO-CONOCO','CO-WEYERHAEUSER':'CO-WEYER','CO-SIERRAPACIFIC':'CO-SPI','CO-OAKLAND':'CO-PORTOAKLAND','CO-TOTE':'CO-RISK-TOTE','CO-MATSON':'CO-RISK-MATSON','CO-ALASKARR':'CO-RISK-AKRR'}.items():SITES[new]=SITES.pop(old)

def collect(root=ROOT):
 root=Path(root);folder=root/'runtime/sc_websites';folder.mkdir(parents=True,exist_ok=True)
 from api.supply_chain_data import catalog
 entities=catalog(root/'runtime/kotra.sqlite',root)['entities'];byname={n['name_en'].lower():n['id']for n in entities}
 # Resolve candidate keys only by the exact curated identifier; report mismatches instead of fuzzy matching.
 ids={n['id']for n in entities};jobs=[(key,*value)for key,value in SITES.items()if key in ids]
 def fetch(job):
  key,url,brand=job;path=folder/(key+'.json')
  if path.exists():
   cached=json.loads(path.read_text(encoding='utf8'))
   if re.search('blocked|access denied|captcha|forbidden',cached.get('page_title',''),re.I):
    cached['status']='access_blocked';path.write_text(json.dumps(cached,ensure_ascii=False,indent=2),encoding='utf8')
   return cached
  row={'company_id':key,'url':url,'expected_brand':brand,'status':'unverified','checked_on':'2026-12-02','legal_identity_verified':False}
  try:
   with urlopen(Request(url,headers={'User-Agent':'KOTRA local public-source research/1.0'}),timeout=20)as response:
    body=response.read(4_000_001);resolved=response.url
   if len(body)>4_000_000:raise ValueError('size_limit')
   text=body.decode('utf8',errors='replace');row['page_title']=' '.join(re.findall(r'<title[^>]*>(.*?)</title>',text,re.I|re.S))[:400]
   token=lambda s:re.sub('[^a-z0-9]','',s.lower())
   same_host=urlsplit(resolved).hostname.removeprefix('www.')==urlsplit(url).hostname.removeprefix('www.')
   if same_host and token(brand) in token(re.sub('<[^>]+>',' ',text)) and not re.search('blocked|access denied|captcha|forbidden',row['page_title'],re.I):
    digest=hashlib.sha256(body).hexdigest();(folder/(digest+'.html')).write_bytes(body);row.update(status='brand_page_confirmed',sha256=digest,resolved_url=resolved)
   else:row.update(status='manual_review',resolved_url=resolved)
  except HTTPError as exc:row.update(status='http_error',http_status=exc.code)
  except (URLError,TimeoutError,ValueError)as exc:row.update(status='failed',error_type=type(exc).__name__)
  path.write_text(json.dumps(row,ensure_ascii=False,indent=2),encoding='utf8');return row
 with ThreadPoolExecutor(max_workers=3)as pool:rows=list(pool.map(fetch,jobs))
 (folder/'manifest.json').write_text(json.dumps({'rows':rows,'unmatched_candidate_ids':sorted(set(SITES)-ids)},ensure_ascii=False,indent=2),encoding='utf8')
 print(json.dumps({'checked':len(rows),'brand_confirmed':sum(r['status']=='brand_page_confirmed'for r in rows),'unmatched_ids':sorted(set(SITES)-ids)}))
if __name__=='__main__':collect()
