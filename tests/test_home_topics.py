"""Date-line display and broad topic selection without changing provenance."""
import shutil
import subprocess
import unittest
from pathlib import Path


class HomeTopicTests(unittest.TestCase):
    def test_date_line_and_legacy_topic(self):
        if not shutil.which('node'):
            self.skipTest('Node required')
        script = r"""
const fs=require('fs'),vm=require('vm'),assert=require('assert/strict');
vm.runInThisContext(fs.readFileSync('web/workspace-investigation-model.js','utf8'));
const original=[179,52,10];assert.deepEqual(ivMapCoordinate(original,'US-AK'),[52,-181,10]);
assert.deepEqual(original,[179,52,10]);assert.deepEqual(ivMapCoordinate([-153,63],'US-AK'),[63,-153]);
assert.deepEqual(ivMapCoordinate([179,52],'US-WA'),[52,179]);
global.esc=String;global.ivProductName=(c,id)=>c.products.find(p=>p.product_id===id).product_name;
const c={industries:[{industry_id:'IND-PHOTO',industry_name:'포토닉스·광학'}],products:[{product_id:'PRD-HYPER',product_name:'초분광 카메라'}]};
let html=ivHomeTopicOptions(c,new URLSearchParams('industry=IND-PHOTO'));
assert(html.includes('IND-PHOTO" selected'));assert(!html.includes('초분광 카메라'));
html=ivHomeTopicOptions(c,new URLSearchParams('product=PRD-HYPER'));
assert(html.includes('PRD-HYPER" selected'));assert(html.includes('IND-PHOTO'));
const issue={industry_ids:['IND-PHOTO'],product_ids:['OTHER'],company_ids:[],region_ids:[]};
assert(ivMatch(issue,{industry:'IND-PHOTO'},c));assert(!ivMatch(issue,{product:'PRD-HYPER'},c));
"""
        result = subprocess.run(['node', '-e', script], cwd=Path(__file__).resolve().parents[1],
                                capture_output=True, text=True, encoding='utf8')
        self.assertEqual(result.returncode, 0, result.stdout + result.stderr)
