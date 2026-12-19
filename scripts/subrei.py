"""Public SUBREI publication monitor. Only independently reviewed values enter the series."""
import datetime as dt
import hashlib
import html.parser
import json
import os
from pathlib import Path
import re
import subprocess
import sys
import unicodedata
import urllib.parse as up
import urllib.request as req
from concurrent.futures import ThreadPoolExecutor

ROOT = Path(__file__).resolve().parents[1]
OUT = ROOT/'data/chile_subrei.json'
SITE = 'https://www.subrei.gob.cl'
INDEX = {
    'news': '/sala-de-prensa/noticias',
    'monthly': '/estudios-y-documentos/minuta-mensual',
    'studies': '/estudios-y-documentos',
    'macro': '/estudios-y-documentos/informe-trimestral-macroeconomico',
    'los_lagos': '/estudios-y-documentos/fichas-regionales/detalle/los-lagos',
    'aysen': '/estudios-y-documentos/fichas-regionales/detalle/ays%C3%A9n',
    'magallanes': '/estudios-y-documentos/fichas-regionales/detalle/magallanes',
}
MONTHS = 'enero febrero marzo abril mayo junio julio agosto septiembre octubre noviembre diciembre'.split()
TOPICS = {'salmon':r'\bsalmon(?:es|idos)?\b','trout':r'\btrucha','fresh':r'fresc|refrigerad',
          'frozen':r'congelad','fillets':r'filete','tariffs':r'arancel','exporters':r'empresas exportadoras',
          'aquaculture':r'acuicultura|acuicola','trade':r'comercio exterior|exportaciones|informe comercial'}
def norm(s):
    return ' '.join(unicodedata.normalize('NFKD',s.lower()).encode('ascii','ignore').decode().split())
def valid(url):
    p=up.urlsplit(url)
    return p.scheme=='https' and p.netloc in ('www.subrei.gob.cl','subrei.gob.cl') and len(url)<1500
def canonical(url):
    p=up.urlsplit(url)
    path=up.quote(p.path,safe="/%._~-")
    query=up.urlencode([(k,v) for k,v in up.parse_qsl(p.query) if k.lower()!='sfvrsn'])
    return up.urlunsplit((p.scheme,p.netloc,path,query,''))
def relevant(u):
    path=norm(up.unquote(up.urlsplit(u).path)).replace('-','_')
    return bool(re.search('detalle_noticias/|detalle_informe/|minuta_mensual/|salmon|pesca|arancel|informe_comercial|comercio_exterior|liderazgo|loslagos|magallanes|aysen|brasil|macroeco|preinforme',path))
class SafeRedirect(req.HTTPRedirectHandler):
    def redirect_request(self,r,fp,code,msg,h,url):
        if not valid(url): raise ValueError('External redirect')
        return super().redirect_request(r,fp,code,msg,h,url)
def get(url):
    if not valid(url): raise ValueError('Invalid source')
    with req.build_opener(SafeRedirect).open(req.Request(url,headers={'User-Agent':'SalmonOutlook/1.0 (public economic data)'}),timeout=18) as f:
        raw=f.read(16000001)
    if not raw or len(raw)>16000000: raise ValueError('Size')
    return raw
class Page(html.parser.HTMLParser):
    def __init__(self,url,raw):
        super().__init__()
        self.url,self.links,self.words,self.skip=url,{},[],0
        self.feed(raw.decode('utf8','replace'))
    def handle_starttag(self,tag,attrs):
        if tag in ('script','style'): self.skip+=1
        if tag=='a':
            u=up.urljoin(self.url,dict(attrs).get('href') or '').split('#')[0]
            if valid(u) and ('/detalle-noticias/' in u or '.pdf' in u.lower() or '/detalle-informe/' in u):
                self.links[canonical(u)]=None
    def handle_endtag(self,tag):
        if tag in ('script','style'): self.skip=max(self.skip-1,0)
    def handle_data(self,t):
        if not self.skip:self.words.append(t)
def candidate(text):
    # Only the explicit salmon-only headline, never a salmon + trout table.
    text=norm(text)
    hits=set()
    for m in re.finditer(r'\bsalmon\b(?!\s+(?:y|o)\s+trucha)([^.;]{0,115}?)us\$\s*([0-9]{1,3}(?:\.\d{3})*)\s+millones',text):
        if 'trucha' in m[1]:continue
        pm=re.findall(r'enero\s*(?:-|a|y)\s*('+'|'.join(MONTHS)+r')\s+(?:de\s+)?(20\d\d)',text[:900])
        if len(set(pm))==1:
            mon,y=pm[0]
            hits.add((int(y)*100+MONTHS.index(mon)+1,int(m[2].replace('.',''))))
    if len(hits)==1:
        period,value=hits.pop()
        return {'period':period,'salmon_ytd_usd_m':value,'status':'review_required'}
def inspect(url,raw):
    if raw.startswith(b'%PDF'):
        txt=subprocess.run(['pdftotext','-layout','-','-'],input=raw,stdout=subprocess.PIPE,stderr=subprocess.DEVNULL,check=True,timeout=30).stdout.decode('utf8','replace')
        digest=hashlib.sha256(raw).hexdigest()
        links=[]
    else:
        if '.pdf' in url.lower():raise ValueError('PDF expected')
        p=Page(url,raw)
        txt=' '.join(p.words)
        if not re.search('subrei|relaciones economicas internacionales',norm(txt)):raise ValueError('Unexpected page')
        links=list(p.links)
        digest=hashlib.sha256(norm(txt).encode()).hexdigest()
    if len(txt.strip())<100:raise ValueError('Unreadable')
    plain=norm(txt)
    row={'sha256':digest,'topics':[k for k,v in TOPICS.items() if re.search(v,plain)]}
    signal=candidate(txt)
    if signal:row['candidate']=signal
    return row,links
def estimates(rows):
    dates={r['period']:r for r in rows}
    result=[]
    for k,r in sorted(dates.items()):
        if k%100==1:prev={'ytd':0,'delta_yoy':0}
        elif k-1 in dates:prev=dates[k-1]
        else:continue
        v=r['ytd']-prev['ytd']
        old=v-r['delta_yoy']+prev['delta_yoy']
        if old>0 and v>=0:
            result.append({'period':k,'usd_m':v,'prev_usd_m':old,'yoy_pct':round(100*(v/old-1),1),'status':'estimate_from_rounded_cumulatives'})
    return result
def monitor(db,fetch=get):
    today=dt.datetime.now(dt.timezone.utc).date()
    docs=db['documents']
    for u in list(docs):
        v=canonical(u)
        if v!=u and (v not in docs or docs[v]['sha256']==docs[u]['sha256']):
            docs.setdefault(v,docs[u])
            del docs[u]
    pending={canonical(u) for u in db.get('pending',[]) if relevant(u)}
    db['estimates']=estimates(db['reviewed'])
    db['meta']['last']=max(x['period'] for x in db['reviewed'])
    found=set()
    errors={}
    healthy=[]
    def download(url):
        try:return fetch(url)
        except Exception as e:
            errors[url]=str(getattr(e,'code',type(e).__name__))
    with ThreadPoolExecutor(max_workers=2) as pool:
        keys=list(INDEX) if today.day in (1,15) or not db['checks'] or today.weekday()==0 else ['news','monthly']
        for k,raw in zip(keys,pool.map(download,[SITE+INDEX[k] for k in keys])):
            url=SITE+INDEX[k]
            if raw is None:continue
            page=Page(url,raw)
            links=list(page.links)
            if not links or not re.search('subrei|relaciones economicas internacionales',norm(' '.join(page.words))):
                errors[url]='unrecognized index'
                continue
            if k=='news' and not any('/detalle-noticias/' in x for x in links):errors[url]='no news';continue
            if k=='monthly' and not any('.pdf' in x.lower() or 'detalle-informe' in x for x in links):errors[url]='no reports';continue
            healthy.append(k)
            db['checks'][k]={'last_ok':str(today),'links':len(links)}
            for link in links:

                if relevant(link):
                    found.add(link)
        known={r['source'] for r in db['reviewed']}|{x['url'] for x in db['bulletins']}|set(db['additional'])
        def due(u):
            return docs.get(u,{}).get('checked','')<str(today-dt.timedelta(days=6))
        def priority(u):
            match=re.search(r'/detalle-noticias/(20\d\d/\d\d/\d\d)',u)
            date=int(match[1].replace('/','')) if match else 0
            return (u in docs, u not in known, -date, not any(str(y) in u for y in [today.year,today.year-1]),u)
        urls=sorted(filter(due,found|known|pending),key=priority)[:24]
        extra=set()
        for u,raw in zip(urls,pool.map(download,urls)):
            if raw is None:continue
            try:row,links=inspect(u,raw)
            except Exception as e:errors[u]=type(e).__name__;continue
            old=docs.get(u,{})
            history=old.get('versions',[])
            if old and row['sha256']!=old['sha256']:
                history=history+[{k:v for k,v in old.items() if k!='versions'}]
            docs[u]={**row,'first':old.get('first',str(today)),'checked':str(today),'versions':history}
            extra.update(v for v in links if '.pdf' in v.lower() and relevant(v))
    db['pending']=sorted((extra|found|pending)-set(docs),key=priority)[:120]
    db['last_check']={'date':str(today),'ok':healthy,'errors':errors}
    print('Indexes:',healthy,'Documents:',len(docs),'Errors:',len(errors),'Pending:',len(db['pending']))
    for u,e in list(errors.items())[:5]:print(up.urlsplit(u).path[:70],e)
    return 'news' in healthy and 'monthly' in healthy and bool(docs)
if __name__=='__main__':
    db=json.loads(OUT.read_text())
    ok=monitor(db)
    tmp=OUT.with_suffix('.tmp')
    tmp.write_text(json.dumps(db,ensure_ascii=False,indent=2,sort_keys=True)+'\n')
    os.replace(tmp,OUT)
    if not ok:sys.exit('Incomplete SUBREI coverage. Reviewed figures preserved.')
