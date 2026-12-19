"""Lecteurs publics complémentaires. Appelés par collect.py, sans session privée."""
import csv
import datetime as dt
import hashlib
import html
from html.parser import HTMLParser
import json
import re
import subprocess
from urllib.parse import urljoin, urlsplit
from commerce import check, table


def fetch(url, payload=None):
    args = ['curl','-q','-fsSL','--proto','=https','--proto-redir','=https',
            '--max-redirs','4','--connect-timeout','15','--max-time','240' if url.endswith(('.zip','.pdf','.xlsx')) else '65',
            '--max-filesize','90000000','--retry','1','-A','SalmonOutlook/1.0 (public statistics)']
    if payload:
        args += ['-H','Content-Type: application/json','--data-binary',json.dumps(payload)]
    return subprocess.run([*args,url], capture_output=True, check=True, timeout=510).stdout


def pdf(raw, layout="-layout"):
    check(raw.startswith(b'%PDF'), 'PDF attendu')
    return subprocess.run(['pdftotext',layout,'-','-'], input=raw, capture_output=True,
                          check=True, timeout=40).stdout.decode()


class Links(HTMLParser):
    def __init__(self, url):
        super().__init__()
        self.url = url
        self.links = set()

    def handle_starttag(self, tag, attrs):
        if tag != 'a':
            return
        target = urljoin(self.url, dict(attrs).get('href') or '')
        parsed = urlsplit(target)
        if parsed.scheme == 'https' and not parsed.username and not parsed.fragment and len(target)<380:
            if not parsed.query or re.fullmatch(r'(id=\d+|lang=en)', parsed.query):
                self.links.add(target)


def links(url, body, pattern, local=True):
    parser = Links(url)
    parser.feed(body)
    return sorted(u for u in parser.links if re.search(pattern,u,re.I) and
                  (not local or urlsplit(u).hostname == urlsplit(url).hostname))


def seafiles(url, body):
    found = {}
    for page in links(url,body,r'/document/\?id=\d+$')[:6]:
        landing = fetch(page).decode()
        for u in links(page,landing,r'/media/[^ ]+\.(pdf|xlsx)$'):
            if 'trade' in u.lower():
                found.setdefault(u.rsplit('.',1)[1], set()).add(u)
    return found


def contracts(url, body):
    options = []
    for link in links(url,body,r'Mowi_Q[1-4]_20\d\d_Report.pdf$'):
        q,y = re.search(r'_Q([1-4])_(20\d\d)_', link, re.I).groups()
        options.append((y+'Q'+q, link))
    return max(options)


def clean(body):
    s = re.sub(r'<(script|style|svg)\b.*?</\1>', ' ', body, flags=re.S|re.I)
    return ' '.join(html.unescape(re.sub('<[^>]+>', ' ', s)).split())


def monitor(key, url, raw):
    if raw.startswith(b'%PDF'):
        body = pdf(raw)
        urls = []
        text = ' '.join(body.split())
    else:
        body = raw.decode('utf-8', 'replace')
        text = clean(body)
        check(len(text)>80 and not re.search('access denied|just a moment|request rejected|verify you are human|not found - 404',
                                            text[:400],re.I), 'page non exploitable')
        urls = links(url,body,r'\.pdf$|\.xlsx?$|\.csv$|\.zip$|/news/|/document/|aquaculture|/fish|salmon|seafood|tableau|export|/reports|/market|/data/|/erddap/',False)
        if key == 'salmon_scotland':
            urls = [u for u in urls if '/news/' in u and not re.search('/page[0-9]',u)]
            check(urls, 'articles absents')
    result = dict(text_sha256=hashlib.sha256(text.encode()).hexdigest(), links=urls)
    if key == 'bc':
        meta = re.search(r'id="Export_Metadato"[^>]*value="([^"]+)"',body)
        check(meta and 'F068.B1.FLU.C13.0.C.N.Z.Z.Z.Z.6.0.D' in body, 'série BCCh')
        result['metadata'] = json.loads(html.unescape(meta[1]))
    return result


def ihn(body):
    check('Locations infected with infectious haematopoietic necrosis' in body,'maladie ACIA')
    rows=[]
    for tr in re.findall(r'<tr[^>]*>(.*?)</tr>',body,re.S):
        cells=[clean(v) for v in re.findall(r'<td[^>]*>(.*?)</td>',tr,re.S)]
        if cells:
            check(len(cells)==5, 'table ACIA')
            rows.append(cells)
    check(rows,'notifications absentes')
    return dict(latest=re.search('Current as of: ([-0-9]+)',body)[1],
                columns='year date location common_name scientific_name'.split(),
                rows=rows, disease='IHN', production=None)


def buoy(raw):
    data = csv.reader(raw.decode().splitlines())
    check(next(data)==['time','surface_temp_avg'] and next(data)==['UTC','degree_C'], 'unités bouée')
    rows = []
    for t,v in data:
        if v not in ('NaN',''):
            dt.datetime.fromisoformat(t)
            check(-3 <= float(v) <= 40, 'température hors limites')
            rows.append([t,float(v)])
    return table('utc surface_temperature_C',rows,1,station='SMA_saint_john',quality='raw')


def px(url, basin):
    """Conserver les dimensions natives, y compris les totaux identifiés par PxWeb."""
    meta=json.loads(fetch(url))
    query=[]
    species=False
    monthly=basin=='FO'
    for dim in meta['variables']:
        pairs=list(zip(dim['values'],dim['valueTexts'],strict=True))
        chosen=dim['values']
        field=dim['text'].lower()
        if re.search('species|fisktegund',field):
            chosen=[v for v,t in pairs if re.fullmatch(r'(00900\s*-\s*)?(salmon|lax)',t.strip(),re.I)]
            check(len(chosen)==1,'espèce PxWeb')
            species=True
        elif field in ('flow','trade flow'):
            chosen=[v for v,t in pairs if re.fullmatch('exports?',t,re.I)]
        elif dim.get('time') or field in ('year','month','ár'):
            chosen=sorted(chosen)[-1:]
        check(chosen,field)
        query.append(dict(code=dim['code'],selection=dict(filter='item',values=chosen)))
    check(species,'dimension espèce absente')
    reply=json.loads(fetch(url,dict(query=query,response={'format':'json'})))
    rows=[r for r in reply['data'] if any(v not in ('','..','.',None,'-') for v in r['values'])]
    check(rows,'aucune observation PxWeb')
    return dict(title=meta['title'],dimensions=meta['variables'],selection=query,
                columns=reply['columns'],rows=rows,frequency='month' if monthly else 'year',
                aggregation='native_including_subtotals_do_not_sum')


BCCH_ID = 'F068.B1.FLU.C13.0.C.N.Z.Z.Z.Z.6.0.D'
BCCH_API = 'https://si3.bcentral.cl/SieteRestWS/SieteRestWS.ashx'


def chile_series(reply):
    series = reply['Series']
    check(reply['Codigo']==0 and series['seriesId']==BCCH_ID, 'série BCCh inattendue')
    amounts = []
    for obs in series['Obs']:
        if obs['statusCode']!='OK' or obs['value'] in (None,''):
            continue
        day = dt.datetime.strptime(obs['indexDateString'],'%d-%m-%Y').date()
        amount = float(obs['value'])
        check(0 <= amount < float('inf'), 'montant FOB invalide')
        amounts.append([day.isoformat(),amount])
    return table('observation_date FOB_million_USD', amounts, 1, series=BCCH_ID,
                 origin='CL', species='salmon_unspecified', form=None, destination=None)


def chile(token, today):
    from urllib.parse import urlencode
    from urllib.request import build_opener, HTTPRedirectHandler
    class NoRedirect(HTTPRedirectHandler):
        def redirect_request(self, *args):
            return None
    args=urlencode(dict(token=token,function='GetSeries',timeseries=BCCH_ID,
                        firstdate='2025-01-01',lastdate=today.isoformat()))
    try:
        with build_opener(NoRedirect).open(BCCH_API+'?'+args,timeout=45) as stream:
            return chile_series(json.load(stream))
    except Exception:
        raise RuntimeError('réponse API BCCh à vérifier') from None
