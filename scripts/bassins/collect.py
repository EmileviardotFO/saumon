"""python3 scripts/bassins/collect.py [--core|--watch]. Ecrit uniquement data/bassins/."""
import argparse
import concurrent.futures
import datetime as dt
import json
from pathlib import Path
import os
import re
import sys

from commerce import britain, check, cimt, formats, mowi, norway, retail, seafish, production
from sources import BCCH_API, chile, buoy, contracts, fetch, ihn, monitor, pdf, px, seafiles

ROOT = Path(__file__).resolve().parents[2]
OUT = ROOT/'data/bassins'
SITES = json.loads(Path(__file__).with_name('sources.json').read_text())
TODAY = dt.datetime.now(dt.timezone.utc).date()
CIMT = 'https://www150.statcan.gc.ca/n1/pub/71-607-x/2021004/zip/CIMT-CICM_Dom_Exp_{}.zip'
RETAIL = 'https://www150.statcan.gc.ca/n1/tbl/csv/18100245-fra.zip'
PRODUCTION = "https://www150.statcan.gc.ca/n1/tbl/csv/32100107-eng.zip"
ATL = 'https://www.smartatlantic.ca/erddap/tabledap/SMA_saint_john.csv?time,surface_temp_avg&time%3E=max(time)-7days'
PX = {'FO':'https://statbank.hagstova.fo/api/v1/en/H2/UH/UH01/uh_mcs_t.px',
      'IS':'https://px.hagstofa.is/pxen/api/v1/en/Atvinnuvegir/sjavarutvegur/fiskeldi/SJA07003.px'}


def write(path, item):
    text = json.dumps(item, ensure_ascii=False, allow_nan=False, indent=None, sort_keys=True)+'\n'
    if path.exists() and path.read_text()==text:
        return
    tmp = path.with_suffix('.tmp')
    tmp.write_text(text)
    tmp.replace(path)


def store(name, url, result):
    path = OUT/(name+'.json')
    old = json.loads(path.read_text()) if path.exists() else {}
    if old.get('latest'):
        check(result.get('latest','') >= old['latest'], 'recul de période')
    if old.get('rows') and name.startswith(('ca_trade','ca_retail','gb_hmrc','no_')):
        check(len(result['rows']) >= len(old['rows'])*0.9, 'perte de couverture')
    write(path, dict(result,source=url))


def attempt(name, url, reader, mode='data', required=False):
    status = dict(mode=mode,url=url,checked=TODAY.isoformat(),required=required)
    try:
        result=reader()
        check(result, 'résultat vide')
        url=result.get('url',url)
        store(name,url,result)
        status.update(state='ok', latest=result.get('latest'), rows=len(result.get('rows',[])),
                      excluded=len(result.get('excluded',[])))
        if name=='ca_buoy' and (TODAY-dt.date.fromisoformat(result['latest'][:10])).days>3:
            status['state']='stale'
    except Exception as exc:
        status.update(state='failed',error=type(exc).__name__)
        if isinstance(exc,(ValueError,KeyError)):
            status['reason']=str(exc)[:95]
        if getattr(exc,'stderr',None):
            code=re.search(rb'error: (\d{3})',exc.stderr)
            if code:
                status['http']=int(code[1])
    if status['state']!='ok':
        print(f"::warning::{name} {status['state']} {status.get('error','')} {status.get('http','')}",flush=True)
    else:
        print(name, mode, status['rows'], status['latest'],flush=True)
    return name,status


def reports(key):
    url=SITES['seafish' if key=='seafish_formats' else key][2]
    body=fetch(url).decode()
    if key=='mowi':
        period,target=contracts(url,body)
        result=mowi(pdf(fetch(target),'-raw'))
        check(period==result['latest'],'période Mowi')
    else:
        ext='xlsx' if key=='seafish_formats' else 'pdf'
        targets=seafiles(url,body)[ext]
        target=max(targets,key=lambda u:re.findall(r'20\d\d(?:-\d\d)?',u))
        raw=fetch(target)
        result=formats(raw) if ext=='xlsx' else seafish(pdf(raw))
    return dict(result,url=target)


def core():
    tasks=[]
    for year in (TODAY.year-1,TODAY.year):
        if year==TODAY.year and (TODAY.month==1 or (TODAY.month==2 and TODAY.day<6)):
            continue
        url=CIMT.format(year)
        tasks.append((f'ca_trade_{year}',url,lambda y=year,u=url:cimt(fetch(u),y)))
    tasks.append(('ca_retail',RETAIL,lambda:retail(fetch(RETAIL))))
    hmrc=ROOT/'data/national_trade.json'
    tasks.append(('gb_hmrc','data/national_trade.json',lambda:britain(json.loads(hmrc.read_text()))))
    files=sorted((ROOT/'farming/donnees_no').glob('nsc_ukestat_????_??.txt'))
    for path in files:
        y,w=map(int,path.stem.split('_')[-2:])
        tasks.append((f'no_{y}_{w:02}',str(path.relative_to(ROOT)),
                      lambda p=path,a=y,b=w:norway(p.read_text(),a,b)))
    for k in ['seafish_formats','seafish','mowi']:
        tasks.append(('gb_'+k,SITES['seafish' if k=='seafish_formats' else k][2],lambda key=k:reports(key)))
    with concurrent.futures.ThreadPoolExecutor(4) as pool:
        results=dict(pool.map(lambda row:attempt(*row,required=True),tasks))
    if not files:
        results['no_inputs']=dict(state='failed',required=True)
    for k,v in results.items():
        if not v.get('latest'):
            continue
        if k.startswith('no_'):
            if k!=max(n for n in results if n.startswith('no_')):
                continue
            date=dt.date.fromisoformat(v['latest'])
            days=21
        elif k in ('gb_hmrc','ca_retail',f'ca_trade_{TODAY.year}'):
            date=dt.datetime.strptime(v['latest'].replace('-',''),'%Y%m').date()
            days=110
        else:
            continue
        if (TODAY-date).days>days:
            v['state']='stale'
            print('::warning::Retard', k, v['latest'])
    return results


def watch():
    jobs=[]
    for k,(_,_,url) in SITES.items():
        jobs.append(('watch_'+k,url,lambda key=k,u=url:monitor(key,u,fetch(u)),'document'))
    jobs += [('ca_production',PRODUCTION,lambda:production(fetch(PRODUCTION)),'data'),
             ('ca_ihn',SITES['ca6'][2],lambda:ihn(fetch(SITES['ca6'][2]).decode()),'data'),
             ('ca_buoy',ATL,lambda:buoy(fetch(ATL)),'data')]
    for key,url in PX.items():
        jobs.append((key.lower()+'_px',url,lambda k=key,u=url:px(u,k),'experimental'))
    with concurrent.futures.ThreadPoolExecutor(5) as pool:
        results = dict(pool.map(lambda row:attempt(*row),jobs))
    token = os.getenv('BCCH_TOKEN')
    if token:
        key, status = attempt('cl_fob', BCCH_API, lambda:chile(token,TODAY))
        results[key] = status
    else:
        results['cl_fob'] = dict(mode='data',state='needs_token',checked=TODAY.isoformat(),
                                 required=False,url=BCCH_API)
    return results


def main():
    parser=argparse.ArgumentParser()
    group=parser.add_mutually_exclusive_group()
    group.add_argument('--core',action='store_true')
    group.add_argument('--watch',action='store_true')
    args=parser.parse_args()
    OUT.mkdir(parents=True,exist_ok=True)
    failed=False
    for fn in ([core] if args.core else [watch] if args.watch else [core,watch]):
        results=fn()
        write(OUT/('status_'+fn.__name__+'.json'),results)
        failed |= any(v['required'] and v['state']!='ok' for v in results.values())
    sys.exit(int(failed))


if __name__=='__main__':
    main()
