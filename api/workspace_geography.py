"""Official display geometry and explicit project selections, read only."""
import hashlib
import json
from pathlib import Path


def boundary(root,region):
    folder=Path(root)/'runtime/v6_geography';path=folder/'manifest.json'
    if not path.is_file():return {'type':'FeatureCollection','features':[],'ready':False,'note':'Boundary cache unavailable'}
    manifest=json.loads(path.read_text(encoding='utf8'))
    if region not in ('US-CA-NORTH','US-CA-BAY9','US-CA','US-WA','US-OR','US-ID','US-WY','US-MT','US-AK'):raise ValueError('Invalid boundary region')
    source=manifest['ca_counties'if region in manifest['scopes']else'states']
    raw=(folder/source['file']).read_bytes()
    if hashlib.sha256(raw).hexdigest()!=source['sha256']:raise ValueError('Boundary snapshot checksum mismatch')
    data=json.loads(raw)
    if region in manifest['scopes']:features=[f for f in data['features']if f['properties']['GEOID']in manifest['scopes'][region]]
    else:
        state={'US-CA':'06','US-WA':'53','US-OR':'41','US-ID':'16','US-WY':'56','US-MT':'30','US-AK':'02'}[region]
        features=[f for f in data['features']if f['properties']['STATE']==state]
    return {'type':'FeatureCollection','features':features,'ready':True,'source_url':source['source_url'],'vintage':manifest['vintage'],
            'region':region,'scope':'Project operational selection of Census counties'if region in manifest['scopes']else'Census state',
            'note':manifest['note']}
