"""Industry boundaries, planned evidence and deterministic graph geometry."""
import json
import shutil
import subprocess
import unittest
from pathlib import Path
from unittest.mock import patch

from api.supply_chain_data import ecosystem


class EcosystemTests(unittest.TestCase):
    def fixture(self):
        return {'industries': [{'industry_id': 'X'}], 'entities': [
            {'id': 'a', 'industries': ['X']}, {'id': 'b', 'industries': ['Y']},
            {'id': 'c', 'industries': ['Y']}], 'relationships': [
            {'id': 'supply', 'from': 'a', 'to': 'b', 'type': 'supply'},
            {'id': 'ownership', 'from': 'a', 'to': 'c', 'type': 'business_unit'},
            {'id': 'future', 'from': 'a', 'to': 'c', 'type': 'supply', 'valid_from': '2099-01-01'},
            {'id': 'external', 'from': 'b', 'to': 'c', 'type': 'supply'}]}

    def test_direct_counterparty_keeps_own_industry_and_no_inferred_chain(self):
        with patch('api.supply_chain_data.catalog', return_value=self.fixture()):
            graph = ecosystem('unused', 'X', as_of='2026-12-02')
            self.assertEqual([e['id'] for e in graph['edges']], ['supply'])
            self.assertEqual(graph['nodes'][1]['industries'], ['Y'])
            self.assertEqual(len(ecosystem('unused', 'X', 'all')['edges']), 2)
            for kwargs in ({'industry': 'invalid'}, {'relation': 'guess'}, {'as_of': 'bad'}):
                with self.assertRaises(ValueError):
                    ecosystem('unused', **kwargs)

    def test_dense_industry_graph_is_bounded_without_dangling_edges(self):
        data = self.fixture()
        data['entities'] = [{'id': str(i), 'industries': ['X']} for i in range(180)]
        data['relationships'] = [{'id': str(i), 'from': '0', 'to': str(i), 'type': 'supply'} for i in range(1, 180)]
        with patch('api.supply_chain_data.catalog', return_value=data):
            graph = ecosystem('unused', 'X')
        ids = {n['id'] for n in graph['nodes']}
        self.assertEqual(len(ids), 150)
        self.assertTrue(graph['truncated'])
        self.assertTrue(all({e['from'], e['to']} <= ids for e in graph['edges']))

    def test_official_batch_has_distinct_identity_and_traceable_claims(self):
        data = json.loads((Path(__file__).resolve().parents[1] / 'data/supply_chain_reference.json').read_text(encoding='utf8'))
        sources = {s['id']: s for s in data['sources']}
        edges = [e for e in data['relationships'] if e['id'].startswith('SC24-')]
        self.assertGreaterEqual(len(edges), 30)
        for edge in edges:
            self.assertTrue(edge['scope_note'])
            self.assertTrue(any(sources[s]['status'] in ('reported', 'verified') for s in edge['source_ids']))
            self.assertNotIn('sc24-lh-aws', edge['source_ids'])
        self.assertEqual(next(e for e in edges if e['id'] == 'SC24-INTEL-MS')['realization'], 'announced')
        self.assertEqual(next(e for e in edges if e['id'] == 'SC24-TRIDENT-COSTCO')['realization'], 'historical')
        self.assertNotEqual(next(e for e in edges if e['id'] == 'SC24-SAMSUNGSEM-NVIDIA')['from'], 'CO-SAMSUNG')

    def test_saved_display_filter_preserves_history_and_excludes_only_explicit_plans(self):
        from api.research import snapshot_item
        data = self.fixture()
        data['facilities'] = []
        data['entities'] = [dict(n, name=n['id']) for n in data['entities']]
        graph = {'root': 'a', 'nodes': data['entities'], 'edges': [
            dict(data['relationships'][0], realization='historical', evidence=[]),
            dict(data['relationships'][2], realization='planned', evidence=[])]}
        with patch('api.supply_chain_data.catalog', return_value=data), patch('api.supply_chain_data.network', return_value=graph):
            _, saved, _ = snapshot_item('unused', 'unused', 'sc_network', 'a|3|both|supply|2026-12-02|hide_plans')
        self.assertEqual([e['id'] for e in saved['relationships']], ['supply'])
        self.assertEqual(saved['display_filter'], 'hide_plans')

    @unittest.skipUnless(shutil.which('node'), 'Node required for browser geometry test')
    def test_cycles_parallel_edges_and_isolates_have_finite_distinct_geometry(self):
        module = Path(__file__).resolve().parents[1] / 'web/workspace-network-visuals.js'
        script = """const fs=require('fs'),vm=require('vm'),assert=require('assert');
        vm.runInThisContext(fs.readFileSync(process.argv[1],'utf8'));
        const g={root:'b',nodes:['a','b','c','isolate'].map(id=>({id})),edges:[{from:'a',to:'b'},{from:'b',to:'a'},{from:'b',to:'c'},{from:'b',to:'c'}]};
        const p=scNetworkLayout(g),q=scNetworkLayout(g);
        assert.deepEqual(p,q);assert.equal(p.cyclicComponents.length,1);
        assert.equal(new Set(Object.values(p.positions).map(v=>v.x+','+v.y)).size,4);
        for(const v of Object.values(p.positions))assert(Number.isFinite(v.x)&&Number.isFinite(v.y));
        const a=p.positions.b,b=p.positions.c;
        assert.notEqual(scCurve(a,b,-21).path,scCurve(a,b,21).path);
        assert(!scCurve(a,a,0,true).path.includes('NaN'));
        """
        result = subprocess.run(['node', '-e', script, str(module)], capture_output=True, text=True)
        self.assertEqual(result.returncode, 0, result.stdout + result.stderr)
