"""Normalize official cached NWSA workbook without Excel/runtime dependencies."""
import json,hashlib,zipfile,xml.etree.ElementTree as E
from pathlib import Path

def normalize(path,source_url):
    path=Path(path);ns={'m':'http://schemas.openxmlformats.org/spreadsheetml/2006/main'}
    with zipfile.ZipFile(path) as z:
        ss=[''.join(x.itertext())for x in E.fromstring(z.read('xl/sharedStrings.xml')).findall('m:si',ns)]
        rows=[]
        for row in E.fromstring(z.read('xl/worksheets/sheet1.xml')).findall('m:sheetData/m:row',ns):
            cells={}
            for c in row:
                v=c.find('m:v',ns);value=v.text if v is not None else None
                if c.get('t')=='s' and value is not None:value=ss[int(value)]
                cells[''.join(x for x in c.get('r') if x.isalpha())]=value
            rows.append(cells)
    header=next(r for r in rows if r.get('C')=='2015' and r.get('D')=='2016')
    years={k:int(v)for k,v in header.items() if v and v.isdigit() and 2015<=int(v)<=2026}
    months={m:i for i,m in enumerate(('Jan','Feb','Mar','Apr','May','Jun','Jul','Aug','Sep','Oct','Nov','Dec'),1)}
    result=[];month=None
    for r in rows:
        if r.get('A'):month=months.get(r['A'].strip())
        if not month or r.get('B')not in ('International Imports Full','International Exports Full','Total TEUs'):continue
        kind={'International Imports Full':'laden_imports','International Exports Full':'laden_exports','Total TEUs':'total_teu'}[r['B']]
        for col,year in years.items():
            v=r.get(col)
            if v is None:continue
            value=float(v)
            if value<=0:continue # no fabricated future-month zeros from cached formulas
            result.append({'period':f'{year}-{month:02d}','metric':kind,'value':value,'unit':'TEU'})
    if len({(r['period'],r['metric'])for r in result})!=len(result):raise ValueError('Duplicate port observation')
    return {'geography':'NWSA Seattle/Tacoma managed facilities','source_url':source_url,'sha256':hashlib.sha256(path.read_bytes()).hexdigest(),'rows':result}

if __name__=='__main__':
    p=Path('runtime/dashboard_finish_20261202/nwsa.xlsx');source=json.loads(p.with_suffix('.xlsx.meta.json').read_text())['source_url']
    output=Path('runtime/dashboard_sources/ports/nwsa.json');output.parent.mkdir(parents=True,exist_ok=True)
    d=normalize(p,source);output.write_text(json.dumps(d,indent=2),encoding='utf8');print(len(d['rows']))
