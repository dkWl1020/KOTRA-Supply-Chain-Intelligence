import json
import shutil
import subprocess
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch
from scripts import prepare_public_ai


class PublicAiTests(unittest.TestCase):
    def test_worker_enables_fail_closed_redirects_on_compatibility_date(self):
        root=Path(__file__).resolve().parents[1]
        config=json.loads((root/'deploy/public-ai/wrangler.jsonc').read_text(encoding='utf8'))
        self.assertIn('fetch_redirect_error',config['compatibility_flags'])

    def test_worker_security_contracts_in_deployed_core(self):
        if not shutil.which('node'):
            self.skipTest('Node required for Worker contracts')
        root=Path(__file__).resolve().parents[1]
        result=subprocess.run(['node','--test',str(root/'deploy/public-ai/core.test.mjs')],capture_output=True,text=True,encoding='utf8')
        self.assertEqual(result.returncode,0,result.stdout+result.stderr)
        self.assertIn('pass 10',result.stdout)

    def test_artifact_requires_public_input_isolation_and_excludes_private_stores(self):
        source_root=prepare_public_ai.ROOT
        with tempfile.TemporaryDirectory()as temp,patch.object(prepare_public_ai.risk_ai,'settings',return_value={'key':'test-only-private-key'}):
            root=Path(temp)
            for folder in ('deploy/public-ai','schemas'):
                (root/folder).mkdir(parents=True)
            for name in ('worker.mjs','core.mjs','wrangler.jsonc'):
                shutil.copy2(source_root/'deploy/public-ai'/name,root/'deploy/public-ai'/name)
            shutil.copy2(source_root/'schemas/risk_ai_response.json',root/'schemas/risk_ai_response.json')
            source=root/'public-data.json'
            data={'scope':'reviewed_public_reference','risk':{'analyses':{}},'catalog':{'entities':[],'products':[]},'investigation':{'issues':[]}}
            source.write_text(json.dumps(data))
            with patch.object(prepare_public_ai,'ROOT',root):
                with self.assertRaises(ValueError):prepare_public_ai.prepare(source,root/'public')
                prepare_public_ai.prepare(source,root/'runtime/worker')
                names={p.name for p in (root/'runtime/worker').iterdir()}
                self.assertEqual(names,{'worker.mjs','core.mjs','wrangler.jsonc','schema.json','evidence.json'})
                self.assertNotIn(b'test-only-private-key',(root/'runtime/worker/evidence.json').read_bytes())
                data['scope']='private';source.write_text(json.dumps(data))
                with self.assertRaises(ValueError):prepare_public_ai.prepare(source,root/'runtime/other')
