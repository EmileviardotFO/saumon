"""Small, public, product-specific import feeds. No credentials or portal automation."""
import csv, datetime as dt, io, json, math, time, os
from urllib.error import HTTPError
from pathlib import Path
from urllib.request import Request, urlopen

ROOT = Path(__file__).resolve().parents[1]
OUT = ROOT/'data/route_imports.json'
REPORTERS = {'JP':392,'HK':344,'IL':376,'SG':702,'VN':704,'TH':764,'ID':360,'KR':410,'CN':156}
ORIGINS = {234:'FO',579:'NO',578:'NO',826:'GB',152:'CL',124:'CA',352:'IS',36:'AU'}
HS = {'030214':'0','030313':'1','030441':'2','030481':'3','030541':'5'}
API = 'https://comtradeapi.un.org/public/v1/preview/C/M/HS'
EU = 'https://ec.europa.eu/eurostat/api/comext/dissemination/sdmx/2.1/data/DS-045409'

def months(today):
    i = today.year*12+today.month-1
    return [(j//12)*100+j%12+1 for j in [i-1,i-2]]

def fetch(url):
    with urlopen(Request(url,headers={'User-Agent':'SalmonOutlook/1.0 (monthly trade statistics)'}),timeout=35) as res:
        return res.read().decode('utf-8-sig')

def comtrade(d,k):
    url=f"{API}?period={k}&reporterCode={REPORTERS[d]}&cmdCode={','.join(HS)}&flowCode=M&partner2Code=0&customsCode=C00&motCode=0"
    rows=json.loads(fetch(url))['data']
    if len(rows)>=500: raise ValueError('truncated')
    data={}
    for r in rows:
        if (r['reporterCode']!=REPORTERS[d] or int(r['period'])!=k or r['flowCode']!='M' or
            r['partner2Code']!=0 or r['motCode']!=0 or r['customsCode']!='C00'): raise ValueError('scope')
        o=ORIGINS.get(r['partnerCode'])
        if not o or r.get('isNetWgtEstimated') is not False or r.get('isReported') is not True: continue
        kg=r.get('netWgt')
        if not kg or not math.isfinite(kg) or kg<0: continue
        key=(HS[r['cmdCode']],o)
        if key in data: raise ValueError('duplicate')
        data[key]=kg/1000
    return data

def eurostat(k):
    p=f'{k//100}-{k%100:02d}'
    codes='+'.join(h+'00' for h in HS)
    url=f"{EU}/M.EU27_2020.{'+'.join(dict.fromkeys(ORIGINS.values()))}.{codes}.1.QUANTITY_IN_100KG?startPeriod={p}&endPeriod={p}&format=SDMX-CSV"
    data={}
    for r in csv.DictReader(io.StringIO(fetch(url))):
        if r['TIME_PERIOD']!=p or r['reporter']!='EU27_2020' or r['indicators']!='QUANTITY_IN_100KG':raise ValueError('scope')
        o=r['partner']
        if o not in ORIGINS.values() or not r.get('OBS_VALUE'):continue
        key=(HS[r['product'][:6]],o)
        t=float(r['OBS_VALUE'])/10
        if key in data: raise ValueError('duplicate')
        if math.isfinite(t) and t>0:data[key]=t
    return data

def main():
    today=dt.datetime.now(dt.timezone.utc).date()
    periods=months(today)
    old=json.loads(OUT.read_text()) if OUT.exists() else {'feeds':{}}
    feeds={}
    for d in ['EU',*REPORTERS]:
        for k in periods:
            key=f'{d}-{k}'
            if os.getenv('RETRY_MISSING') and key in old['feeds']:
                feeds[key]=old['feeds'][key]
                continue
            try:
                data=eurostat(k) if d=='EU' else comtrade(d,k)
                feeds[key]={'checked':str(today),'rows':[[f,o,t] for (f,o),t in sorted(data.items())]}
                print(key,len(data),flush=True)
            except Exception as exc:
                print('::warning::',key,type(exc).__name__,str(exc)[:90],flush=True)
                if isinstance(exc,HTTPError) and exc.code==429:
                    time.sleep(max(60,int(exc.headers.get('Retry-After','60')) if exc.headers.get('Retry-After','').isdigit() else 60))
                if key in old['feeds']:feeds[key]=old['feeds'][key]
            time.sleep(12)
    if not any(v['rows'] for v in feeds.values()):raise RuntimeError('No usable data')
    out=OUT.with_suffix('.tmp')
    out.write_text(json.dumps({'feeds':feeds},separators=(',',':'),sort_keys=True))
    out.replace(OUT)

if __name__=='__main__':main()
