import json
import shutil
import subprocess
import unittest
from pathlib import Path


class GraphLabelTests(unittest.TestCase):
    def run_js(self, body):
        node = shutil.which('node')
        if not node:
            self.skipTest('Node is required for graph geometry contracts')
        source = (Path(__file__).resolve().parents[1] / 'web/workspace-layout.js').read_text(encoding='utf8')
        result = subprocess.run([node, '-e', source + '\n' + body], capture_output=True, text=True)
        self.assertEqual(result.returncode, 0, result.stderr)
        return json.loads(result.stdout)

    def test_names_avoid_other_names_and_nodes(self):
        self.assertTrue(self.run_js("""
const items=[{id:'root',cx:170,cy:190,r:29,width:158,height:26,root:true},{id:'left',cx:66,cy:230,r:23,width:100,height:24},{id:'right',cx:278,cy:210,r:23,width:120,height:24},{id:'upper',cx:185,cy:75,r:23,width:120,height:24}];
const placed=scPlaceLabels(items,{left:0,top:0,right:346,bottom:400}),boxes=Object.values(placed);
let okay=true;for(let i=0;i<boxes.length;i++){for(let j=i+1;j<boxes.length;j++)if(scBoxOverlap(boxes[i],boxes[j])>0)okay=false;for(const p of items)if(scBoxOverlap(boxes[i],{left:p.cx-p.r,top:p.cy-p.r,right:p.cx+p.r,bottom:p.cy+p.r})>0)okay=false;}console.log(JSON.stringify(okay));
"""))

    def test_viewport_clipping_and_determinism(self):
        self.assertTrue(self.run_js("""
const items=[{id:'long',cx:325,cy:390,r:23,width:190,height:40}],bounds={left:0,top:0,right:346,bottom:400},a=scPlaceLabels(items,bounds),b=scPlaceLabels(items,bounds),box=a.long;
console.log(JSON.stringify(JSON.stringify(a)===JSON.stringify(b)&&box.left>=0&&box.right<=346&&box.top>=0&&box.bottom<=400));
"""))

    def test_offscreen_nodes_do_not_take_visible_label_space(self):
        self.assertTrue(self.run_js("""
const root={id:'root',cx:170,cy:190,r:29,width:120,height:24,root:true},outside={id:'off',cx:-1000,cy:-1000,r:23,width:150,height:24},bounds={left:0,top:0,right:346,bottom:400};console.log(JSON.stringify(scPlaceLabels([root],bounds).root.left===scPlaceLabels([outside,root],bounds).root.left));
"""))
