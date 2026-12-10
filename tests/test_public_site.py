"""Public graph semantics, official directory scope, and portable report exports."""
import base64
import io
import json
from pathlib import Path
import shutil
import subprocess
import tempfile
import unittest
import xml.etree.ElementTree as ET
import zipfile

from api.supply_chain_data import company_profile
from scripts.build_public_site import clean, public_product, versioned_assets
import test_supply_chain_workspace as fixtures

ROOT = Path(__file__).resolve().parents[1]


class DirectoryTests(unittest.TestCase):
    setUp = fixtures.SupplyChainTests.setUp
    write = fixtures.SupplyChainTests.write
    def test_directory_does_not_create_owner_or_coordinates(self):
        from api.supply_chain_data import company
        self.ref['facilities'] = [dict(facility_id='office', facility_name='Official office',
            related_company_id='0', owner_company_id=None, operator_company_id=None,
            status='reported', source_ids=['s'], latitude=42, longitude=-120)]
        self.write([])
        facility = company(self.db, '0', self.root)['facilities'][0]
        self.assertIsNone(facility['owner_company_id'])
        self.assertIsNone(facility['operator_company_id'])
        self.assertIsNone(facility['coordinates'])
        self.ref['facilities'][0]['status'] = 'unverified'
        self.write([])
        self.assertEqual(company(self.db, '0', self.root)['facilities'], [])


class PublicTests(unittest.TestCase):
    def test_changed_asset_url_bypasses_prior_release_cache(self):
        markup='<script src="/site/app.js" defer></script><link href="/site/app.css" rel="stylesheet"><a href="https://official.test/source">source</a>'
        with tempfile.TemporaryDirectory() as folder:
            root=Path(folder)
            (root/'app.js').write_text('old',encoding='utf8')
            (root/'app.css').write_text('style',encoding='utf8')
            before=versioned_assets(markup,root,'/site/')
            (root/'app.js').write_text('new',encoding='utf8')
            after=versioned_assets(markup,root,'/site/')
            self.assertNotEqual(before,after)
            self.assertIn('https://official.test/source',after)
            self.assertEqual(versioned_assets(after,root,'/site/'),after)
            self.assertIn('/site/app.css?v=',after)

    def node(self, script):
        if not shutil.which('node'):
            self.skipTest('Node unavailable; public JS verification requires Node')
        result = subprocess.run(['node', '-e', script], cwd=ROOT, capture_output=True, text=True, encoding='utf8')
        self.assertEqual(result.returncode, 0, result.stderr)
        return result.stdout

    def test_input_is_not_described_as_manufactured_product(self):
        e = {'from': 'a', 'to': 'b', 'type': 'supply', 'product': 'chip',
             'id': 'edge', 'evidence': [{'url': 'https://official.example/product'}]}
        p = company_profile({'id': 'b', 'name': 'Buyer'}, [e], {'a': 'Supplier', 'b': 'Buyer'})
        self.assertEqual(p['portfolio'][0]['role'], 'input')
        manual = {'overview': 'Reviewed', 'portfolio': []}
        self.assertEqual(company_profile({'profile': manual}, [], {})['overview'], 'Reviewed')

    def test_collection_metadata_removed_recursively_but_dates_preserved(self):
        self.assertEqual(clean({'rows': [{'ingested_at': 'private', 'published_at': '2026-01-01'}]}),
                         {'rows': [{'published_at': '2026-01-01'}]})

    def test_product_uses_only_the_sanitized_public_catalog(self):
        safe = {'entities': [{'id': 'a'}, {'id': 'b'}], 'relationships': [
            {'id': 'reviewed', 'from': 'a', 'to': 'b', 'product_id': 'p', 'evidence': []}]}
        result = public_product(safe, {'product_id': 'p'})
        self.assertEqual({n['id'] for n in result['companies']}, {'a', 'b'})
        self.assertEqual([e['id'] for e in result['relationships']], ['reviewed'])

    def test_link_observer_does_not_rewrite_pdf_label_forever(self):
        text = (ROOT / 'web/public-runtime.js').read_text(encoding='utf8')
        start = text.index(' const fixLinks=')
        stop = text.index('\n new MutationObserver', start)
        script = """let writes=0,label='PDF 내려받기';const a={get textContent(){return label;},set textContent(v){writes++;label=v;},removeAttribute(){}};const document={querySelectorAll:q=>q.includes('format=pdf')?[a]:[]};"""
        script += text[start:stop] + "fixLinks();fixLinks();fixLinks();require('assert').equal(writes,1);"
        self.node(script)

    def test_public_graph_direction_parallel_edges_dates_and_invalid_dates(self):
        script = (ROOT / 'web/public-model.js').read_text(encoding='utf8') + """
const assert=require('assert');const scSupplyTypes=new Set(['supply']);
const catalog={industries:[{industry_id:'X'}],entities:['a','b','c'].map(id=>({id,industries:['X']})),facilities:[],relationships:[
{id:'ab',from:'a',to:'b',type:'supply'}, {id:'parallel',from:'a',to:'b',type:'supply'},
{id:'bc',from:'b',to:'c',type:'supply'}, {id:'cycle',from:'c',to:'a',type:'supply'},
{id:'future',from:'a',to:'c',type:'supply',valid_from:'2099-01-01'}]};
const graph=p=>publicGraph(catalog,new URLSearchParams({company:'a',as_of:'2026-12-02',...p}));
assert.deepEqual(graph({hops:1,direction:'downstream'}).edges.map(e=>e.id),['ab','parallel']);
assert.deepEqual(graph({hops:1,direction:'upstream'}).edges.map(e=>e.id),['cycle']);
assert.equal(graph({hops:3}).nodes.length,3);
assert.throws(()=>graph({as_of:'2026-02-30'}));assert.throws(()=>graph({hops:4}));
assert.throws(()=>publicCompany(catalog,'private-canary'));console.log('OK');
"""
        self.assertIn('OK', self.node(script))

    def test_public_docx_is_valid_zip_xml_with_escaped_citations(self):
        script = (ROOT / 'web/public-runtime.js').read_text(encoding='utf8')
        # Test the pure export functions without browser/network initialization.
        script = script[script.index('async function publicDocx'):script.index('function publicStart')]
        script += """
const doc={title:'기업 & 공급망',sections:[{heading:'관계',text:'공급 < 고객'}],tables:[],citations:[{title:'공식 원문',url:'https://example.org/?a=1&b=2'}],limitations:['공개자료']};
publicDocx(doc).then(blob=>blob.arrayBuffer()).then(b=>console.log(Buffer.from(b).toString('base64')));
"""
        raw = base64.b64decode(self.node(script))
        with zipfile.ZipFile(io.BytesIO(raw)) as z:
            self.assertIsNone(z.testzip())
            for name in z.namelist():
                ET.fromstring(z.read(name))
            self.assertIn('공급 &lt; 고객', z.read('word/document.xml').decode())

    def test_reviewed_reference_sources_and_facilities_resolve(self):
        ref = json.loads((ROOT / 'data/supply_chain_reference.json').read_text(encoding='utf8'))
        sources = {s['id']: s for s in ref['sources']}
        self.assertEqual(len(sources), len(ref['sources']))
        for f in ref.get('facilities', []):
            self.assertTrue(f['source_ids'])
            self.assertTrue(all(s in sources for s in f['source_ids']))
            self.assertIsNone(f['coordinates'])
            self.assertNotIn(f['facility_type'], ('registered_contact_address', 'privacy_contact_address'))
        for n in ref['entities']:
            for product in n.get('profile', {}).get('portfolio', []):
                self.assertTrue(product['url'].startswith('https://'))


if __name__ == '__main__':
    unittest.main()
