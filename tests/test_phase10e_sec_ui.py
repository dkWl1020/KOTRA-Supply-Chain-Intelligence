"""Phase 10-E: SEC candidate UI contract and JS rendering regression tests."""
import json
import re
import shutil
import subprocess
import unittest
from pathlib import Path

HTML = Path(__file__).resolve().parents[1] / 'web' / 'company_explorer.html'


class SecCandidateUiTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.html = HTML.read_text(encoding='utf-8')
        match = re.search(r'<script\b[^>]*>(.*?)</script\s*>', cls.html, re.S | re.I)
        assert match, 'inline JavaScript not found'
        cls.script = match.group(1)

    def test_ui_contract(self):
        self.assertIn('secCandidatesHtml(d.sec_candidates)', self.script)
        self.assertIn('${secSection}', self.script)
        self.assertIn('법인 동일성 미확인', self.script)
        self.assertIn('reported_relationships', self.script)
        self.assertIn('facility_total', self.script)
        self.assertIn('grid-template-columns:minmax(320px,390px)', self.html)

    @unittest.skipUnless(shutil.which('node'), 'Node.js not installed')
    def test_sec_candidate_rendering(self):
        # Extract only pure rendering helpers; do not execute page startup or HTTP calls.
        start = self.script.index('function secText(')
        end = self.script.index('async function showDetail()', start)
        helpers = self.script[start:end]
        escape_start = self.script.index('const esc=')
        escape_end = self.script.index(';const pageSize=', escape_start)
        escape_def = self.script[escape_start:escape_end] + ';'
        harness = r"""
const assert = require('node:assert/strict');
const vm = require('node:vm');
const source = JSON.parse(process.argv[1]);
const context = {URL};
vm.createContext(context);
vm.runInContext(source, context);
const render = vm.runInContext('secCandidatesHtml', context);
assert.equal(render([]), '');
assert.equal(render(null), '');
const candidate = {
  cik: '1234', official_name: '<script>alert(1)</script>',
  review_status: 'pending', identity_confirmed: false,
  sic: '3344', sic_description: 'Manufacturing',
  entity_type: 'operating', business_address: {city: 'Seattle', stateOrCountry: 'WA'},
  former_names: [{name: 'Former Co'}],
  source_url: 'https://www.sec.gov/Archives/example'
};
const html = render([candidate]);
assert.match(html, /SEC 발행인 연결 후보/);
assert.match(html, /법인 동일성 미확인/);
assert.match(html, /0000001234/);
assert.match(html, /Seattle/);
assert.match(html, /Manufacturing/);
assert.match(html, /Former Co/);
assert.match(html, /https:\/\/www\.sec\.gov/);
assert.ok(!html.includes('<script>'));
assert.match(html, /noopener noreferrer/);
const noLink = render([{...candidate, source_url:'javascript:alert(1)'}]);
assert.ok(!noLink.includes('href="javascript:'));
assert.match(noLink, /SEC 원문 링크 없음/);
console.log('SEC UI rendering assertions passed');
"""
        result = subprocess.run(
            ['node', '-e', harness, json.dumps(escape_def + helpers, ensure_ascii=False)],
            capture_output=True, text=True, encoding='utf-8', timeout=15,
        )
        self.assertEqual(result.returncode, 0, result.stdout + result.stderr)


if __name__ == '__main__':
    unittest.main()
