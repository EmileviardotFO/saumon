"""Sonde : statistiques nationales du commerce exterieur au niveau produit (saumon), pays par pays.
Pays-Bas (CBS OData), Suede (SCB), Finlande (Tulli Uljas), Espagne (AEAT / DataComex), Italie (ISTAT),
Belgique (NBB), Irlande (CSO). On cherche : acces sans cle, detail CN8 x pays, dernier mois publie."""
import json, re, requests

UA = {'User-Agent': 'Mozilla/5.0 (X11; Linux x86_64) saumon-dashboard'}


def show(t):
    print('\n=====', t)


def get(u, **kw):
    try:
        r = requests.get(u, headers=dict(UA, **kw.pop('headers', {})), timeout=kw.pop('timeout', 90), **kw)
        print('GET', u[:170], r.status_code, len(r.content))
        return r
    except Exception as e:
        print('GET', u[:170], repr(e)[:160])
        return None


# ------------------------------------------------ Pays-Bas : CBS
show('Pays-Bas CBS catalogue')
for word in ('goederensoorten', 'internationale handel', 'international trade', 'GN', 'in- en uitvoer'):
    r = get("https://opendata.cbs.nl/ODataCatalog/Tables?$format=json&$select=Identifier,Title,Period,Modified,Frequency,OutputStatus&$filter=substringof('%s',Title)" % word)
    if r is not None and r.ok:
        try:
            for t in r.json().get('value', []):
                print('   ', t.get('Identifier'), '|', t.get('Title'), '|', t.get('Period'), '|', t.get('Frequency'), '|', (t.get('Modified') or '')[:10], '|', t.get('OutputStatus'))
        except Exception as e:
            print('   ', repr(e)[:150], r.text[:200])
# tables candidates : dimensions et recherche de "zalm"
cands = set()
r = get("https://opendata.cbs.nl/ODataCatalog/Tables?$format=json&$select=Identifier,Title&$filter=substringof('oederensoorten naar land',Title) or substringof('oods by country',Title) or substringof('GN',Title)")
if r is not None and r.ok:
    for t in r.json().get('value', []):
        cands.add(t['Identifier'])
for ident in sorted(cands)[:25]:
    r = get('https://opendata.cbs.nl/ODataApi/odata/%s?$format=json' % ident)
    if r is None or not r.ok:
        continue
    try:
        ents = [x['name'] for x in r.json().get('value', [])]
    except Exception:
        continue
    print('   ', ident, ents)
    for ent in ents:
        if ent in ('TableInfos', 'UntypedDataSet', 'TypedDataSet', 'DataProperties', 'CategoryGroups'):
            continue
        rr = get("https://opendata.cbs.nl/ODataApi/odata/%s/%s?$format=json&$filter=substringof('alm',Title)" % (ident, ent))
        if rr is not None and rr.ok:
            try:
                v = rr.json().get('value', [])
                for x in v[:25]:
                    print('       ', ent, x.get('Key'), '|', (x.get('Title') or '')[:110])
            except Exception:
                pass
        if ent.lower().startswith('period'):
            rr = get('https://opendata.cbs.nl/ODataApi/odata/%s/%s?$format=json' % (ident, ent))
            if rr is not None and rr.ok:
                v = rr.json().get('value', [])
                print('        periodes', len(v), [x.get('Key') for x in v[-6:]])

# ------------------------------------------------ Suede : SCB
show('Suede SCB')
def scb(path, depth=0):
    r = get('https://api.scb.se/OV0104/v1/doris/en/ssd/' + path)
    if r is None or not r.ok:
        return
    try:
        j = r.json()
    except Exception:
        return
    if isinstance(j, list):
        for n in j:
            print('   ' + '  ' * depth, n.get('id'), n.get('type'), '|', n.get('text'), '|', n.get('updated', ''))
            if n.get('type') == 'l' and depth < 2:
                scb(path + '/' + n['id'], depth + 1)
    else:
        for v in j.get('variables', []):
            vals = v.get('values', [])
            hit = [a + '=' + b[:50] for a, b in zip(vals, v.get('valueTexts', [])) if a.startswith(('03021400', '03054100')) or a in ('PL', 'NO', 'FO')]
            print('       VAR', v.get('code'), v.get('text'), len(vals), vals[:4], '...', vals[-4:], 'HIT', hit[:6])
scb('HA/HA0201')
for t in ('HA/HA0201/HA0201B/ImpExpKN8Man', 'HA/HA0201/HA0201B/ImpExpKNTotMan', 'HA/HA0201/HA0201D/OImpExpKN8Man'):
    scb(t)

# ------------------------------------------------ Finlande : Tulli Uljas
show('Finlande Tulli Uljas')
for u in ('https://uljas.tulli.fi/uljas/graph/api.aspx?lang=en&atype=stats&konv=json&ifile=/DATABASE/01%20ULKOMAANKAUPPATILASTOT/02%20CN/ULJAS_CN',
          'https://uljas.tulli.fi/uljas/graph/api.aspx?lang=en&atype=class&konv=json&ifile=/DATABASE/01%20ULKOMAANKAUPPATILASTOT/02%20CN/ULJAS_CN',
          'https://uljas.tulli.fi/uljas/graph/api.aspx?lang=en&atype=stats&konv=json',
          'https://uljas.tulli.fi/v/'):
    r = get(u)
    if r is not None:
        print('   ', re.sub(r'\s+', ' ', r.text)[:900])

# ------------------------------------------------ Espagne
show('Espagne')
for u in ('https://sede.agenciatributaria.gob.es/Sede/estadisticas/estadisticas-comercio-exterior.html',
          'https://sede.agenciatributaria.gob.es/Sede/datosabiertos/catalogo/hacienda/Estadisticas_de_Comercio_Exterior_de_Espana.shtml',
          'https://www.agenciatributaria.es/AEAT.internet/Inicio/La_Agencia_Tributaria/Memorias_y_estadisticas_tributarias/Estadisticas/_Comercio_exterior_/Datos_estadisticos/Descarga_de_Datos_Estadisticos/Descarga_de_Datos_Estadisticos.shtml',
          'https://datacomex.comercio.es/',
          'https://comercio.serviciosmin.gob.es/Datacomex/'):
    r = get(u)
    if r is not None and r.ok:
        t = r.text
        for m in sorted(set(re.findall(r'href=["\']([^"\']*(?:\.zip|\.rar|descarga|mensual|microdato|Datos_mensuales|maxima)[^"\']*)', t, re.I)))[:40]:
            print('    LINK', m[:200])
        print('    TXT', re.sub(r'\s+', ' ', re.sub(r'<[^>]+>', ' ', t))[:400])

# ------------------------------------------------ Italie
show('Italie ISTAT')
r = get('https://esploradati.istat.it/SDMXWS/rest/dataflow/IT1', headers={'Accept': 'application/vnd.sdmx.structure+json;version=1.0'}, timeout=180)
if r is not None and r.ok:
    try:
        fl = r.json()['data']['dataflows']
        print('    dataflows', len(fl))
        for f in fl:
            name = json.dumps(f.get('names') or f.get('name'), ensure_ascii=False)
            if re.search(r'estero|foreign trade|import|export|coeweb|NC8|CN8', name, re.I):
                print('   ', f.get('id'), '|', name[:200])
    except Exception as e:
        print('   ', repr(e)[:200], r.text[:300])
for u in ('https://www.coeweb.istat.it/', 'https://www.coeweb.istat.it/default.htm', 'https://coeweb.istat.it/'):
    r = get(u)
    if r is not None and r.ok:
        print('    TXT', re.sub(r'\s+', ' ', re.sub(r'<[^>]+>', ' ', r.text))[:500])

# ------------------------------------------------ Belgique
show('Belgique NBB')
for u in ('https://nsidisseminate-stat.nbb.be/rest/dataflow/BE2?detail=allstubs', 'https://stat.nbb.be/restsdmx/sdmx.ashx/GetDataStructure/ALL', 'https://stat.nbb.be/'):
    r = get(u, timeout=120)
    if r is not None and r.ok:
        ids = re.findall(r'id="([^"]+)"[^>]*>\s*(?:<[^>]+>\s*)*<(?:common:)?Name[^>]*>([^<]+)', r.text)
        hit = [(a, b) for a, b in ids if re.search(r'trade|commerce|handel|EXT|CN8|NC8', a + ' ' + b, re.I)]
        print('    ids', len(ids), hit[:40])
        if not ids:
            print('    TXT', re.sub(r'\s+', ' ', r.text)[:400])

# ------------------------------------------------ Irlande
show('Irlande CSO')
r = get('https://ws.cso.ie/public/api.restful/PxStat.Data.Cube_API.ReadCollection', timeout=180)
if r is not None and r.ok:
    try:
        items = r.json()['link']['item']
        print('    cubes', len(items))
        for it in items:
            lab = it.get('label', '')
            if re.search(r'trade|import|export', lab, re.I) and re.search(r'commodit|CN|SITC|product|goods', lab, re.I):
                print('   ', it.get('extension', {}).get('matrix'), '|', lab[:150], '|', it.get('updated', '')[:10], '|', (it.get('dimension') or {}).keys().__repr__()[:150])
    except Exception as e:
        print('   ', repr(e)[:200])
