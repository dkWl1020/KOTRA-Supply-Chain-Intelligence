import json
import unittest
from urllib.parse import parse_qs, urlsplit
from ingest.epa_facility_candidates import BASE, collect

class Response:
    def __init__(self, data): self.data=json.dumps(data).encode()
    def __enter__(self): return self
    def __exit__(self,*args): return False
    def read(self,n): return self.data

class Tests(unittest.TestCase):
    def opener(self, request, timeout):
        u=request.full_url
        if u==BASE+'?f=json': return Response({'layers':[{'id':4}]})
        if u==BASE+'/4?f=json': return Response({'objectIdField':'OBJECTID','maxRecordCount':2,'fields':[{'name':x} for x in ['OBJECTID','FAC_NAME','FAC_STATE','FAC_FIPS_CODE']]})
        q=parse_qs(urlsplit(u).query)
        if 'returnCountOnly' in q: return Response({'count':3})
        offset=int(q.get('resultOffset',['0'])[0]); size=int(q.get('resultRecordCount',['2'])[0])
        rows=[{'attributes':{'OBJECTID':i+1,'FAC_NAME':f'Facility {i}','FAC_STATE':'WA','FAC_FIPS_CODE':'53001'}} for i in range(3)]
        return Response({'features':rows[offset:offset+size]})
    def test_pagination(self):
        r=collect(state='WA',max_records=10,page_size=2,opener=self.opener)
        self.assertEqual(len(r['rows']),3)
        self.assertFalse(r['truncated'])
    def test_bounded(self):
        r=collect(state='WA',max_records=2,page_size=2,opener=self.opener)
        self.assertEqual(len(r['rows']),2)
        self.assertTrue(r['truncated'])
    def test_invalid(self):
        with self.assertRaises(ValueError): collect(state='WA',page_size=0,opener=self.opener)
        with self.assertRaises(ValueError): collect(state='WA',manufacturing_only=True,opener=self.opener)
if __name__=='__main__': unittest.main()
