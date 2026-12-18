# Repackage the reviewed public dataset without opening any private store.
import hashlib
import json
from urllib.request import urlopen
from scripts.build_public_site import ROOT, write_public

URL = 'https://raw.githubusercontent.com/dkWl1020/KOTRA-Supply-Chain-Intelligence/5218cca861ae9c245bb124ba6443705d1697dbed/workspace-preview/public-data.json'
DIGEST = 'c4c90c33c4c467236f12d3feccda199197a17aa529a95a53dc4ef8c76a657c84'


def build(payload):
    if hashlib.sha256(payload).hexdigest() != DIGEST:
        raise ValueError('Unexpected dataset')
    dest = ROOT/'runtime/render-site'
    dest.mkdir(parents=True, exist_ok=True)
    write_public(dest, '/', payload, json.loads(payload)['catalog'])
    index = dest/'index.html'
    index.write_text(index.read_text(encoding='utf8').replace('<head>', '<head><meta name="hosted-ai" content="enabled">'),encoding='utf8')


if __name__ == '__main__':
    with urlopen(URL,timeout=45) as response:
        build(response.read(64000000))
