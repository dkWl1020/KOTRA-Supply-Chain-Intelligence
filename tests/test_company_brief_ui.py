"""Exercise presentation data boundaries without writing operational stores."""
import shutil
import subprocess
import unittest
from pathlib import Path


@unittest.skipUnless(shutil.which('node'), 'Node required for UI model tests')
class CompanyBriefUITests(unittest.TestCase):
    def run_js(self, assertions):
        root = Path(__file__).resolve().parents[1]
        setup = r"""
        const fs=require('fs'),vm=require('vm'),assert=require('assert');
        const root=process.argv[1];
        for(const name of ['workspace-network-visuals.js','workspace-company-brief.js'])
          vm.runInThisContext(fs.readFileSync(root+'/web/'+name,'utf8'));
        function esc(x){return String(x??'').replace(/[&<>\"]/g,c=>({'&':'&amp;','<':'&lt;','>':'&gt;','"':'&quot;'}[c]));}
        function source(url,title){return '<a href="'+esc(url)+'">'+esc(title)+'</a>';}
        function scPhase(e){return e.realization||'공개된 관계';}
        function scSources(s){return s.map(v=>source(v.url,v.title)).join('');}
        const proof=[{url:'https://official.example/contract',title:'Official fixture',published_at:'2024-01-01'}];
        const edges=[{from:'power',to:'memory',type:'electricity_supply',type_name:'전력 공급',product:'power input',evidence:proof},
          {from:'memory',to:'gpu',type:'component_integration',type_name:'부품 탑재',product:'memory output',evidence:proof},
          {from:'owner',to:'memory',type:'business_unit',type_name:'사업부',product:'',evidence:proof}];
        const d={id:'memory',name:'<img onerror=evil()>',name_en:'Fixture',role:'Memory',country:'US',industries:['IND-SEMI'],
          products:['power input','memory output'],product_labels:['power input','memory output'],relationships:edges,
          facilities:[],official_url:'https://official.example',source_links:proof};
        const catalog={entities:['power','memory','gpu','owner'].map(id=>({id,name:id}))};
        """
        result = subprocess.run(['node', '-e', setup + assertions, str(root)], capture_output=True, text=True)
        self.assertEqual(result.returncode, 0, result.stdout + result.stderr)

    def test_supply_inputs_outputs_ownership_and_escaping_stay_distinct(self):
        self.run_js("""
        const facts=scCompanyFacts(d,catalog);
        assert.equal(facts.inputs[0].product,'power input');assert.equal(facts.outputs[0].product,'memory output');
        assert.equal(facts.other[0].type,'business_unit');
        const markup=scBriefMarkup(d,catalog);
        assert(!markup.includes('<img onerror='));assert(markup.includes('&lt;img'));
        assert(markup.includes('기업 개요'));assert(markup.includes('원문'));
        """)

    def test_sparse_company_does_not_borrow_another_company_profile(self):
        self.run_js("""
        const markup=scBriefMarkup({...d,relationships:[],products:[],product_labels:[],source_links:proof},catalog);
        assert(!markup.includes('Boise'));assert(!markup.includes('headquarters'));
        assert(!markup.includes('undefined'));assert(markup.includes('https://official.example/contract'));
        """)

    def test_organic_layout_separates_labels_and_preserves_flow_option(self):
        self.run_js("""
        const graph={root:'0',nodes:Array.from({length:37},(_,i)=>({id:String(i)})),
          edges:Array.from({length:36},(_,i)=>({from:'0',to:String(i+1)}))};
        const compact=scNetworkLayout(graph),flow=scNetworkLayout({...graph,layout:'flow'});
        assert(compact.height<flow.height);
        const cells=Object.values(compact.positions);
        for(let i=0;i<cells.length;i++)for(let j=i+1;j<cells.length;j++)
          assert(Math.hypot((cells[i].x-cells[j].x)/180,(cells[i].y-cells[j].y)/128)>.96);
        assert.equal(new Set(cells.map(p=>p.x+','+p.y)).size,37);
        assert.deepEqual(scNetworkLayout(graph),compact);assert(new Set(cells.map(p=>p.x.toFixed(1))).size>30);assert(new Set(cells.map(p=>p.y.toFixed(1))).size>30);
        """)
