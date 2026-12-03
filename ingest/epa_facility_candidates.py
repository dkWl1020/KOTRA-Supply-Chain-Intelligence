"""Bounded, paginated EPA ECHO facility candidate discovery.

No curated data is changed. --max-records limits retrieved features, not
confirmed factories. A truncated request is clearly identified in output.
"""
import argparse
import csv
import hashlib
import json
import math
import time
from datetime import datetime, timezone
from pathlib import Path
from urllib.parse import urlencode
from urllib.request import Request, urlopen

BASE = 'https://echogeo.epa.gov/arcgis/rest/services/ECHO/Facilities/MapServer'
STATES = {'WA':'53','OR':'41','ID':'16','WY':'56','MT':'30','AK':'02','CA':'06'}
SOUTH_CA = {'025','029','037','059','065','071','073','079','083','111'}
NORTH_CA = {f'{n:03d}' for n in range(1,116,2)} - SOUTH_CA
FIELDS = ['candidate_id','record_type','name','region_id','source_url','source_title',
          'source_publisher','evidence_excerpt','company_website','operator_company_id',
          'owner_company_id','latitude','longitude','address','epa_registry_id','county_fips','naics_codes','epa_object_id']


def _json(url, opener=urlopen, retries=2):
    request = Request(url, headers={'User-Agent':'KOTRA-research/1.0 (public-data-review)', 'Accept':'application/json'})
    for attempt in range(retries + 1):
        try:
            with opener(request, timeout=45) as response:
                payload = response.read(8 * 1024 * 1024 + 1)
            if len(payload) > 8 * 1024 * 1024:
                raise ValueError('EPA response exceeds size limit')
            result = json.loads(payload)
            if not isinstance(result, dict) or 'error' in result:
                raise ValueError('EPA service returned an error')
            return result
        except (OSError, TimeoutError) as exc:
            if attempt == retries:
                raise ValueError('EPA request failed after retries') from exc
            time.sleep(min(2 ** attempt, 4))


def _choose_layer(opener):
    info = _json(BASE + '?f=json', opener)
    for layer in info.get('layers', []):
        lid = layer.get('id')
        if not isinstance(lid, int):
            continue
        meta = _json(f'{BASE}/{lid}?f=json', opener)
        names = {f.get('name') for f in meta.get('fields', [])}
        name = next((x for x in ('FAC_NAME','FACILITY_NAME') if x in names), None)
        state = next((x for x in ('FAC_STATE','FAC_STATE_ABBR') if x in names), None)
        fips = next((x for x in ('FAC_FIPS_CODE','FAC_FIPS') if x in names), None)
        if name and state and fips:
            oid = meta.get('objectIdField') or next((f.get('name') for f in meta.get('fields', []) if f.get('type') == 'esriFieldTypeOID'), None)
            return lid, {'name':name,'state':state,'fips':fips,
                         'lat':next((x for x in ('FAC_LAT','LATITUDE') if x in names),None),
                         'lon':next((x for x in ('FAC_LONG','LONGITUDE') if x in names),None),
                         'id':next((x for x in ('REGISTRY_ID','FAC_FRS_ID','FRS_ID') if x in names),None),
                         'naics':next((x for x in ('FAC_NAICS_CODES','FAC_NAICS','NAICS_CODE') if x in names),None),
                         'address_fields': [x for x in ('FAC_STREET','FAC_ADDRESS','FAC_CITY','FAC_ZIP','FAC_ZIP_CODE') if x in names],
                         'oid':oid if oid in names else None,
                         'page_size':min(max(int(meta.get('maxRecordCount') or 1000), 1), 1000)}
    raise ValueError('No compatible EPA ECHO facility layer; inspect current service schema')


def _candidate(attr, fields, state, layer, seen):
    name = str(attr.get(fields['name']) or '').strip()
    raw_fips = str(attr.get(fields['fips']) or '').strip()
    if not name or not raw_fips.isdigit() or len(raw_fips)!=5 or raw_fips[:2]!=STATES[state]:
        return None
    if state=='CA' and raw_fips[2:] not in NORTH_CA:
        return None
    source_id = str(attr.get(fields['id']) or '').strip() if fields['id'] else ''
    key = source_id or name.casefold()+'|'+raw_fips
    if key in seen:
        return None
    seen.add(key)
    coords=[]
    for axis in ('lat','lon'):
        val=attr.get(fields[axis]) if fields[axis] else None
        try:
            v=float(val)
            if not math.isfinite(v) or abs(v)>(90 if axis=='lat' else 180):
                raise ValueError
            coords.append(str(v))
        except (TypeError,ValueError):
            coords.append('')
    if bool(coords[0]) != bool(coords[1]):
        coords=['','']
    fingerprint=hashlib.sha256((state+'|'+key).encode()).hexdigest()[:16]
    address_parts = [str(attr.get(x) or '').strip() for x in fields.get('address_fields', [])]
    address = ', '.join(x for x in address_parts if x)
    naics = str(attr.get(fields['naics']) or '').strip() if fields['naics'] else ''
    oid = str(attr.get(fields['oid']) or '').strip() if fields['oid'] else ''
    return dict(zip(FIELDS,[f'EPA-{fingerprint}','facilities',name,
        'US-CA-NORTH' if state=='CA' else 'US-'+state,
        f'{BASE}/{layer}', 'EPA ECHO facility map record','US EPA',
        f'EPA listed facility {name}; county FIPS {raw_fips}; registry identifier {source_id or "not supplied"}. Regulatory listing does not prove manufacturing activity.',
        '','','',coords[0],coords[1], address, source_id, raw_fips, naics, oid]))


def collect(*, state, max_records=100, opener=urlopen, manufacturing_only=False, page_size=500, county_fips=None):
    if state not in STATES or not isinstance(max_records,int) or isinstance(max_records,bool) or not 1 <= max_records <= 100000:
        raise ValueError('state or max_records invalid')
    if not isinstance(page_size,int) or isinstance(page_size,bool) or not 1 <= page_size <= 1000:
        raise ValueError('page_size must be 1..1000')
    if county_fips is not None and (state != 'CA' or not isinstance(county_fips, str)
            or len(county_fips) != 5 or not county_fips.isdigit()
            or county_fips[:2] != '06' or county_fips[2:] not in NORTH_CA):
        raise ValueError('county_fips must be a northern California county')
    layer, fields = _choose_layer(opener)
    if manufacturing_only and not fields['naics']:
        raise ValueError('EPA layer lacks NAICS field; cannot safely filter manufacturing')
    columns = ','.join(dict.fromkeys(x for x in fields.values() if isinstance(x,str)))
    where = f"{fields['state']}='{state}'"
    if county_fips is not None:
        where += f" AND {fields['fips']}='{county_fips}'"
    if manufacturing_only:
        # NAICS 31-33 = manufacturing. Field may contain multiple codes.
        col=fields['naics']
        where += f" AND ({col} LIKE '31%' OR {col} LIKE '32%' OR {col} LIKE '33%')"
    endpoint=f'{BASE}/{layer}/query?'
    def url(params):
        return endpoint + urlencode({'where':where,'f':'json', **params})
    count_result=_json(url({'returnCountOnly':'true'}),opener)
    total=count_result.get('count')
    if not isinstance(total, int) or total < 0:
        # Legacy/single-page services may omit count support. Only accept a
        # complete response without a transfer-limit flag; never paginate it.
        if 'features' not in count_result:
            raise ValueError('EPA did not return a valid result count')
        features = count_result['features']
        if not isinstance(features, list) or count_result.get('exceededTransferLimit'):
            raise ValueError('EPA single-page response is incomplete')
        if len(features) > max_records or len(features) > min(page_size, fields['page_size']):
            raise ValueError('EPA single-page result exceeds limit')
        seen = set()
        rows = []
        for feature in features:
            attr = feature.get('attributes') if isinstance(feature, dict) else None
            if not isinstance(attr, dict):
                raise ValueError('Unexpected EPA feature')
            candidate = _candidate(attr, fields, state, layer, seen)
            if candidate:
                rows.append(candidate)
        return {'rows': rows, 'source': endpoint, 'state': state,
                'retrieved_at': datetime.now(timezone.utc).isoformat(),
                'total_matches': len(features), 'fetched_features': len(features),
                'truncated': False,
                'warning': 'EPA regulatory listings are unverified facility candidates, not confirmed manufacturers.'}
    if not fields['oid'] and total > 0:
        raise ValueError('EPA layer lacks object ID required for reliable pagination')
    rows=[]
    seen=set()
    offset=0
    fetched=0
    last_oid=None
    # Bound number of fetched features, not number of filtered candidates.
    while fetched < min(total,max_records):
        batch=min(page_size,fields['page_size'],max_records-fetched,total-fetched)
        query=url({'outFields':columns,'returnGeometry':'false','resultOffset':offset,
                   'resultRecordCount':batch,'orderByFields':fields['oid']+' ASC'})
        result=_json(query,opener)
        features=result.get('features')
        if not isinstance(features,list) or not features or len(features)>batch:
            raise ValueError('EPA pagination returned empty or invalid page; no partial candidates saved')
        oids=[]
        for feature in features:
            attr=feature.get('attributes') if isinstance(feature,dict) else None
            if not isinstance(attr,dict):
                raise ValueError('Unexpected EPA feature')
            oid=attr.get(fields['oid'])
            if not isinstance(oid,int) or (last_oid is not None and oid <= last_oid):
                raise ValueError('EPA pagination order changed; no partial candidates saved')
            last_oid=oid
            oids.append(oid)
            candidate=_candidate(attr,fields,state,layer,seen)
            if candidate:
                rows.append(candidate)
        fetched += len(features)
        offset += len(features)
        if len(features)<batch and offset<total:
            raise ValueError('EPA returned short page before advertised total; no partial candidates saved')
    return {'rows':rows,'source':endpoint,'state':state,
            'retrieved_at':datetime.now(timezone.utc).isoformat(),
            'total_matches':total,'fetched_features':fetched,'truncated':fetched<total,
            'warning':'EPA regulatory listings are unverified facility candidates, not confirmed manufacturers.'}


def main():
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--state',choices=list(STATES),required=True)
    parser.add_argument('--max-records',type=int,default=100)
    parser.add_argument('--page-size',type=int,default=500)
    parser.add_argument('--manufacturing-only',action='store_true')
    parser.add_argument('--output',type=Path,default=Path('runtime/epa_facility_candidates.csv'))
    args=parser.parse_args()
    if args.output.resolve().is_relative_to((Path.cwd()/'data').resolve()):
        parser.error('Cannot write directly into curated data/ directory')
    result=collect(state=args.state,max_records=args.max_records,
                   manufacturing_only=args.manufacturing_only,page_size=args.page_size)
    args.output.parent.mkdir(parents=True,exist_ok=True)
    with args.output.open('w',encoding='utf-8',newline='') as f:
        writer=csv.DictWriter(f,fieldnames=FIELDS)
        writer.writeheader()
        writer.writerows(result['rows'])
    print(json.dumps({'candidates':len(result['rows']),'output':str(args.output),
                      'total_matches':result['total_matches'],
                      'fetched_features':result['fetched_features'],
                      'truncated':result['truncated'],'warning':result['warning']},ensure_ascii=False,indent=2))

if __name__=='__main__':
    main()
