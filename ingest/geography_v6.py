"""Cache official Census 2024 display boundaries without changing project geography."""
import csv
import hashlib
import json
from contextlib import closing
from datetime import datetime,timezone
from pathlib import Path
from urllib.parse import urlencode
from urllib.request import Request,urlopen

BASE='https://tigerweb.geo.census.gov/arcgis/rest/services/Generalized_ACS2024/State_County/MapServer/'


def collect(root,fetch=None):
    root=Path(root);out=root/'runtime/v6_geography';out.mkdir(parents=True,exist_ok=True)
    def download(url):
        with urlopen(Request(url,headers={'User-Agent':'KOTRA-local-research/1.0'}),timeout=90)as r:return r.read()
    fetch=fetch or download;manifest={}
    for name,layer,where,fields in [('ca_counties',13,"STATE='06'",'GEOID,STATE,COUNTY,BASENAME,NAME'),
                                   ('states',9,"STATE IN ('02','06','16','30','41','53','56')",'GEOID,STATE,NAME')]:
        url=BASE+str(layer)+'/query?'+urlencode({'where':where,'outFields':fields,'outSR':4326,'f':'geojson','returnGeometry':'true'})
        raw=fetch(url);data=json.loads(raw)
        if data.get('type')!='FeatureCollection' or len(data.get('features',[]))!=(58 if name=='ca_counties'else 7):raise ValueError('Incomplete Census boundary response')
        if any(f.get('geometry',{}).get('type')not in('Polygon','MultiPolygon')for f in data['features']):raise ValueError('Invalid boundary geometry')
        digest=hashlib.sha256(raw).hexdigest();(out/(name+'_'+digest+'.geojson')).write_bytes(raw)
        manifest[name]={'file':name+'_'+digest+'.geojson','sha256':digest,'source_url':url,'features':len(data['features'])}
    with (root/'data/region_memberships.csv').open(encoding='utf-8-sig',newline='')as stream:memberships=list(csv.DictReader(stream))
    county_ids={f['properties']['GEOID']for f in json.loads((out/manifest['ca_counties']['file']).read_bytes())['features']}
    scopes={key:[r['member_region_id'].split('-')[-1]for r in memberships if r['research_region_id']==key]for key in('US-CA-NORTH','US-CA-BAY9')}
    if len(set(scopes['US-CA-NORTH']))!=48 or len(set(scopes['US-CA-BAY9']))!=9:raise ValueError('Project membership count mismatch')
    if not set(scopes['US-CA-BAY9'])<=set(scopes['US-CA-NORTH'])<=county_ids:raise ValueError('Census/project FIPS mismatch')
    manifest.update(vintage='2024-01-01',display_scale='1:20,000,000',collected_at=datetime.now(timezone.utc).isoformat(),scopes=scopes,
                    note='Official Census county IDs/geometries; selection of 48 counties is a project operational definition.')
    temporary=out/'manifest.tmp';temporary.write_text(json.dumps(manifest,ensure_ascii=False,indent=2),encoding='utf8');temporary.replace(out/'manifest.json');return manifest


if __name__=='__main__':
    result=collect(Path(__file__).resolve().parents[1]);print(json.dumps({'county_fips_validated':True,'north':len(result['scopes']['US-CA-NORTH']),'bay9':len(result['scopes']['US-CA-BAY9'])}))
