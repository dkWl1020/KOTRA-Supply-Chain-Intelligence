import json
import unittest
from ingest.epa_facility_candidates import collect, BASE

class Response:
    def __init__(self, obj): self.data=json.dumps(obj).encode()
    def __enter__(self): return self
    def __exit__(self,*args): return False
    def read(self,n): return self.data

class EPATests(unittest.TestCase):
    def opener(self,request,timeout):
        url=request.full_url
        if url==BASE+'?f=json': return Response({'layers':[{'id':4}]})
        if url==BASE+'/4?f=json': return Response({'fields':[{'name':x} for x in ['FAC_NAME','FAC_STATE','FAC_FIPS_CODE','FAC_LAT','FAC_LONG']]})
        return Response({'features':[{'attributes':{'FAC_NAME':'Example Plant','FAC_STATE':'CA','FAC_FIPS_CODE':'06001','FAC_LAT':37,'FAC_LONG':-122}},
                                     {'attributes':{'FAC_NAME':'Southern Plant','FAC_STATE':'CA','FAC_FIPS_CODE':'06037','FAC_LAT':34,'FAC_LONG':-118}}]})
    def test_northern_filter(self):
        result=collect(state='CA',max_records=10,opener=self.opener)
        self.assertEqual(len(result['rows']),1)
        self.assertEqual(result['rows'][0]['region_id'],'US-CA-NORTH')
        self.assertEqual(result['rows'][0]['record_type'],'facilities')
    def test_invalid(self):
        for limit in (0,100001,True):
            with self.assertRaises(ValueError): collect(state='WA',max_records=limit,opener=self.opener)
    def test_no_partial_on_overflow(self):
        def overflow(request,timeout):
            if '/query?' in request.full_url: return Response({'features':[],'exceededTransferLimit':True})
            return self.opener(request,timeout)
        with self.assertRaises(ValueError): collect(state='WA',opener=overflow)
