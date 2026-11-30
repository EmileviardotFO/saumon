"""Sonde 2 : donnees reelles. Pays-Bas CBS 85430NED (saumon, mensuel, UE / hors UE, franchissement de frontiere),
Suede SCB (CN8 x pays), Finlande Uljas, Espagne AEAT, Italie ISTAT SDMX, Belgique NBB SDMX."""
import json, re, requests

UA = {'User-Agent': 'Mozilla/5.0 (X11; Linux x86_64) saumon-dashboard'}


def show(t):
    print('\n=====', t)


def get(u, **kw):
    try:
        r = requests.get(u, headers=dict(UA, **kw.pop('headers', {})), timeout=kw.pop('timeout', 120), **kw)
        print('GET', u[:200], r.status_code, len(r.content))
        return r
    except Exception as e:
        print('GET', u[:200], repr(e)[:160])
        return None


# ------------------------------------------------ Pays-Bas
show('Pays-Bas CBS 85430NED')
B = 'https://opendata.cbs.nl/ODataApi/odata/85430NED/'
r = get(B + 'TableInfos?$format=json')
if r is not None and r.ok:
    ti = r.json()['value'][0]
    print('   ', ti.get('Title'), '|', ti.get('Period'), '|', ti.get('Modified'))
    print('    DESC', re.sub(r'\s+', ' ', ti.get('Description') or '')[:2500])
r = get(B + 'DataProperties?$format=json')
topics = {}
if r is not None and r.ok:
    for p in r.json()['value']:
        print('    PROP', p.get('Key'), '|', p.get('Type'), '|', p.get('Title'), '|', p.get('Unit'), '|', re.sub(r'\s+', ' ', p.get('Description') or '')[:160])
        if p.get('Type') == 'Topic':
            topics[p['Key']] = p.get('Title')
r = get(B + 'Landen?$format=json')
if r is not None and r.ok:
    print('    LANDEN', [(x['Key'], x['Title']) for x in r.json()['value']])
print('==CBS==')
for code in ('03021400', '03031300', '03044100', '03048100', '03054100', '16041100'):
    r = get(B + "TypedDataSet?$format=json&$filter=GN eq 'GN%s' and substringof('MM',Perioden) and Perioden ge '2023MM01'" % code, timeout=300)
    if r is None or not r.ok:
        if r is not None: print('   ', r.text[:300])
        continue
    for x in r.json().get('value', []):
        print('CBS;' + code + ';' + ';'.join(str(x.get(k)).strip() for k in ['Landen', 'Perioden'] + sorted(topics)))
print('==/CBS== colonnes : code;Landen;Perioden;' + ';'.join(sorted(topics)))

# ------------------------------------------------ Suede
show('Suede SCB')
for tab in ('ImpTotalKNMan', 'ImpExtraKNMan'):
    u = 'https://api.scb.se/OV0104/v1/doris/en/ssd/HA/HA0201/HA0201B/' + tab
    r = get(u)
    if r is None or not r.ok:
        continue
    j = r.json()
    q = []
    for v in j.get('variables', []):
        vals = v.get('values', []); txt = v.get('valueTexts', [])
        print('    VAR', v.get('code'), '|', v.get('text'), len(vals), vals[:5], vals[-3:])
        hit = [(a, b[:40]) for a, b in zip(vals, txt) if a in ('03021400', '03054100', 'NO', 'FO', 'PL')]
        if hit: print('        HIT', hit)
        if v.get('code') == 'Tid':
            q.append({'code': 'Tid', 'selection': {'filter': 'item', 'values': vals[-3:]}})
        elif any(a == '03021400' for a in vals):
            q.append({'code': v['code'], 'selection': {'filter': 'item', 'values': ['03021400', '03054100']}})
        elif v.get('code') == 'ContentsCode':
            q.append({'code': 'ContentsCode', 'selection': {'filter': 'item', 'values': vals}})
            print('        CONTENTS', list(zip(vals, txt)))
        else:
            q.append({'code': v['code'], 'selection': {'filter': 'all', 'values': ['*']}})
    try:
        rr = requests.post(u, json={'query': q, 'response': {'format': 'csv'}}, headers=UA, timeout=120)
        print('    POST', rr.status_code, len(rr.content))
        lines = rr.content.decode('latin-1').splitlines()
        print('   ', lines[0][:300])
        for l in lines[1:]:
            if re.search(r'[1-9]\d{2,}', l.split(',', 2)[-1] if ',' in l else l):
                print('   ', l[:200])
    except Exception as e:
        print('    POST', repr(e)[:200])

# ------------------------------------------------ Finlande
show('Finlande Uljas')
F = 'https://uljas.tulli.fi/uljas/graph/api.aspx?lang=en&konv=json&ifile=/DATABASE/01%20ULKOMAANKAUPPATILASTOT/01%20CN/ULJAS_CN'
r = get(F + '&atype=class')
if r is not None and r.ok:
    try:
        j = json.loads(r.content.decode('utf-8-sig'))
        print('    type', type(j).__name__, str(j)[:1500])
    except Exception as e:
        print('   ', repr(e)[:100], r.text[:800])
for extra in ('&atype=data&Classification+of+Products+CN2026=03021400&Country=AA&Flow=1&Indicators=V1&Time+Period=202609',
              '&atype=class&class=Time+Period', '&atype=class&class=Country', '&atype=class&class=Flow', '&atype=class&class=Indicators'):
    r = get(F + extra)
    if r is not None:
        print('   ', re.sub(r'\s+', ' ', r.content.decode('utf-8-sig', 'replace'))[:700])

# ------------------------------------------------ Espagne
show('Espagne AEAT')
r = get('https://sede.agenciatributaria.gob.es/Sede/estadisticas/estadisticas-comercio-exterior/2026-maxima-desagregacion.html')
if r is not None and r.ok:
    t = r.content.decode('utf-8', 'replace')
    for m in re.findall(r'href=["\']([^"\']+)["\'][^>]*>([^<]{0,80})', t):
        if re.search(r'\.zip|\.rar|\.txt|\.csv|\.7z|descarg|static_files', m[0], re.I):
            print('    LINK', m[0][:220], '|', m[1].strip()[:60])
    print('    TXT', re.sub(r'\s+', ' ', re.sub(r'<[^>]+>', ' ', t))[1500:3500])

# ------------------------------------------------ Italie
show('Italie ISTAT')
for df in ('DF_DCSE_NC8_A_M_CONJ_2_EXP1', 'DF_DCSE_NC8_A_M_CONJ_2_EXP2'):
    r = get('https://esploradati.istat.it/SDMXWS/rest/dataflow/IT1/%s/latest?references=children' % df, headers={'Accept': 'application/vnd.sdmx.structure+json;version=1.0'}, timeout=300)
    if r is None or not r.ok:
        continue
    try:
        j = r.json()['data']
        for d in j.get('dataStructures', []):
            dims = d['dataStructureComponents']['dimensionList']['dimensions']
            print('    DSD', d['id'], [(x['id'], (x.get('localRepresentation') or {}).get('enumeration', '')[-40:]) for x in dims])
        for f in j.get('dataflows', []):
            print('    FLOW', f['id'], json.dumps(f.get('names'), ensure_ascii=False)[:200], json.dumps(f.get('annotations'), ensure_ascii=False)[:600])
    except Exception as e:
        print('   ', repr(e)[:200], r.text[:300])
    for key in ('M..03021400...', 'M.03021400....', '.03021400.', 'M.IT.03021400..', 'all'):
        rr = get('https://esploradati.istat.it/SDMXWS/rest/data/%s/%s?lastNObservations=2&format=csv' % (df, key), headers={'Accept': 'application/vnd.sdmx.data+csv;version=1.0.0'}, timeout=300) if key != 'all' else None
        if rr is not None and rr.ok and len(rr.content) > 200:
            ls = rr.text.splitlines()
            print('    DATA', key, len(ls)); [print('      ', l[:260]) for l in ls[:8]]
            break

# ------------------------------------------------ Belgique
show('Belgique NBB')
r = get('https://nsidisseminate-stat.nbb.be/rest/dataflow/BE2?detail=allstubs', timeout=180)
if r is not None and r.ok:
    ids = re.findall(r'id="([^"]+)"[^>]*>\s*(?:<[^>]+>\s*)*<(?:common:)?Name[^>]*>([^<]+)', r.text)
    for a, b in ids:
        if re.search(r'TRADE|EXT', a):
            print('   ', a, '|', b)
for df in ('DF_EXTTRADEBECOM', 'DF_EXTTRADEBENAT'):
    r = get('https://nsidisseminate-stat.nbb.be/rest/dataflow/BE2/%s/latest?references=children' % df, timeout=180)
    if r is not None and r.ok:
        print('    DIMS', df, re.findall(r'<structure:Dimension id="([^"]+)"', r.text), re.findall(r'<structure:TimeDimension id="([^"]+)"', r.text))
        print('    CL', sorted(set(re.findall(r'<Ref id="(CL_[^"]+)"', r.text)))[:20])
