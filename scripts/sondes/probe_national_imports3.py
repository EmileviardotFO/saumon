"""Sonde 3 : formats exacts pour Finlande (Uljas), Italie (ISTAT SDMX), Espagne (AEAT), Belgique (NBB)."""
import io, json, re, zipfile, requests

UA = {'User-Agent': 'Mozilla/5.0 (X11; Linux x86_64) saumon-dashboard'}


def show(t):
    print('\n=====', t)


def get(u, **kw):
    try:
        r = requests.get(u, headers=dict(UA, **kw.pop('headers', {})), timeout=kw.pop('timeout', 180), **kw)
        print('GET', u[:230], r.status_code, len(r.content))
        return r
    except Exception as e:
        print('GET', u[:230], repr(e)[:160])
        return None


# ------------------------------------------------ Finlande
show('Finlande')
F = 'https://uljas.tulli.fi/uljas/graph/api.aspx?lang=en&konv=json&ifile=/DATABASE/01%20ULKOMAANKAUPPATILASTOT/01%20CN/ULJAS_CN'
r = get(F + '&atype=class')
dims = []
if r is not None and r.ok:
    j = json.loads(r.content.decode('utf-8-sig'))
    for c in j['classification']:
        cl = c.get('class', [])
        print('    DIM', c.get('id'), '|', c.get('label'), len(cl), [x['code'] for x in cl[:4]], [x['code'] for x in cl[-3:]])
        dims.append(c.get('label'))
for lab in dims:
    if 'Product' in lab or 'CN' in lab:
        rr = get(F + '&atype=class&class=' + requests.utils.quote(lab))
        if rr is not None and rr.ok:
            t = rr.content.decode('utf-8-sig', 'replace')
            print('    ', lab, len(t), re.findall(r'\{"code":"(0302140?0?[^"]*)","text":"([^"]{0,60})', t)[:6], re.findall(r'\{"code":"(030541[^"]*)"', t)[:3])
tries = [
    '&atype=data&Classification+of+Products+CN8=03021400&Time+Period=202609&Country=AA&Flow=1&Indicators=V1',
    '&atype=data&konv=json&Classification+of+Products+CN8=03021400&Time+Period==FIRST*;3&Country==ALL&Flow=1&Indicators=V1',
    '&atype=data&Classification+of+Products+CN2=03&Time+Period=202609&Country=AA&Flow=1&Indicators=V1',
    '&atype=data&Classification+of+Products+CN8==03021400&Time+Period==202609&Country==AA&Flow==1&Indicators==V1',
]
for lab in dims:
    if 'Product' in lab:
        q = requests.utils.quote(lab).replace('%20', '+')
        tries.append('&atype=data&%s=03021400&Time+Period=202609&Country==ALL&Flow=1&Indicators=V1;V2' % q)
        tries.append('&atype=data&%s=03021400&Time+period=202609&Country=NO&Flow=1&Indicators=V1' % q)
for t in tries:
    rr = get(F + t)
    if rr is not None:
        print('    ->', re.sub(r'\s+', ' ', rr.content.decode('utf-8-sig', 'replace'))[:500])

# ------------------------------------------------ Italie
show('Italie')
SD = 'https://esploradati.istat.it/SDMXWS/rest/'
H = {'Accept': 'application/vnd.sdmx.structure+json;version=1.0'}
for cl in ('CL_FREQ_NC8', 'CL_COEWEB_TIPO_DATO12_NC8VQ', 'CL_COEWEB_CORREZ_NC8', 'CL_COEWEB_ITTER107_NC8'):
    r = get(SD + 'codelist/IT1/' + cl, headers=H)
    if r is not None and r.ok:
        try:
            codes = r.json()['data']['codelists'][0]['codes']
            print('    ', cl, len(codes), [(c['id'], (c.get('names') or {}).get('en', c.get('name', ''))[:40]) for c in codes[:14]])
        except Exception as e:
            print('    ', repr(e)[:150])
for cl in ('CL_COEWEB_NC8', 'CL_COEWEB_GEONOM'):
    r = get(SD + 'codelist/IT1/' + cl, headers=H, timeout=400)
    if r is not None and r.ok:
        try:
            codes = r.json()['data']['codelists'][0]['codes']
            hit = [(c['id'], (c.get('names') or {}).get('en', '')[:40]) for c in codes if '030214' in c['id'] or '030541' in c['id'] or c['id'] in ('NO', 'FO', 'PL', 'WORLD', '028', '041', '060')]
            print('    ', cl, len(codes), 'ex', [c['id'] for c in codes[:8]], 'HIT', hit[:14])
        except Exception as e:
            print('    ', repr(e)[:150])
for df in ('DF_DCSE_NC8_A_M_CONJ_2_EXP1', 'DF_DCSE_NC8_A_M_CONJ_2_EXP2'):
    r = get(SD + 'availableconstraint/%s/?mode=available' % df, headers=H, timeout=400)
    if r is not None and r.ok:
        try:
            for cc in r.json()['data']['contentConstraints']:
                for kv in cc['cubeRegions'][0]['keyValues']:
                    v = kv['values']
                    print('    AVAIL', df, kv['id'], len(v), v[:6], v[-3:] if len(v) > 6 else '')
                for a in cc.get('annotations', []):
                    print('    ANN', a.get('id'), a.get('title'))
        except Exception as e:
            print('    ', repr(e)[:200], r.text[:300])
    for key in ('M.03021400..........'[:len('M.03021400....')], 'M.03021400.....', 'M.03021400.NO...', 'M.03021400.WORLD...'):
        rr = get(SD + 'data/%s/%s?startPeriod=2026-06' % (df, key), headers={'Accept': 'application/vnd.sdmx.data+csv;version=1.0.0'}, timeout=300)
        if rr is not None and rr.ok and len(rr.content) > 100:
            ls = rr.text.splitlines(); print('    DATA', key, len(ls)); [print('       ', l[:230]) for l in ls[:10]]
            break
        elif rr is not None:
            print('      ', rr.text[:120])

# ------------------------------------------------ Espagne
show('Espagne')
base = 'https://sede.agenciatributaria.gob.es'
r = get(base + '/Sede/estadisticas/estadisticas-comercio-exterior/2026-maxima-desagregacion.html')
zips = []
if r is not None and r.ok:
    t = r.content.decode('utf-8', 'replace')
    zips = re.findall(r'href=["\']([^"\']+\.zip)["\'][^>]*>([^<]{0,60})', t)
    print('    zips', len(zips), [z[1].strip() for z in zips][:40])
    print('    autres liens', sorted(set(re.findall(r'href=["\'](/Sede/estadisticas/estadisticas-comercio-exterior/[^"\']+)', t)))[:40])
for sub in ('2025-maxima-desagregacion.html',):
    r2 = get(base + '/Sede/estadisticas/estadisticas-comercio-exterior/' + sub)
    if r2 is not None and r2.ok:
        z2 = re.findall(r'href=["\']([^"\']+\.zip)["\'][^>]*>([^<]{0,60})', r2.content.decode('utf-8', 'replace'))
        print('    2025 zips', len(z2), [z[1].strip() for z in z2][:6], [z[1].strip() for z in z2][-4:])
first = [z for z in zips if re.search(r'01 al 22|en22', z[0] + z[1])][:1] or zips[:1]
for href, lab in first:
    rr = get(base + href if href.startswith('/') else href, timeout=400)
    if rr is not None and rr.ok:
        z = zipfile.ZipFile(io.BytesIO(rr.content))
        for n in z.namelist():
            print('    ZIP', n, z.getinfo(n).file_size)
            with z.open(n) as fh:
                txt = io.TextIOWrapper(fh, encoding='latin-1')
                k = 0; hits = 0
                for line in txt:
                    if k < 4: print('       L', line.rstrip()[:260])
                    k += 1
                    if '03021400' in line or '0302140' in line[:60]:
                        hits += 1
                        if hits <= 6: print('       HIT', line.rstrip()[:260])
                print('       lignes', k, 'saumon', hits)

# ------------------------------------------------ Belgique
show('Belgique')
NB = 'https://nsidisseminate-stat.nbb.be/rest/'
r = get(NB + 'codelist/BE2/CL_EXTTRADE_PRODUCT_HS', timeout=400)
if r is not None and r.ok:
    ids = re.findall(r'<structure:Code id="([^"]+)"', r.text)
    print('    produits', len(ids), ids[:8], [i for i in ids if '030214' in i or '030541' in i][:10], 'longueurs', sorted(set(len(i) for i in ids)))
for cl in ('CL_FLOW', 'CL_CONCEPT', 'CL_DATATYPE', 'CL_FREQ', 'CL_BE_AREA'):
    r = get(NB + 'codelist/BE2/' + cl)
    if r is not None and r.ok:
        print('    ', cl, re.findall(r'<structure:Code id="([^"]+)"[^>]*>\s*<common:Name[^>]*>([^<]{0,40})', r.text)[:12])
for df in ('DF_EXTTRADEBENAT_Part_I_to_IV', 'DF_EXTTRADEBECOM_Part_I_to_IV'):
    for key in ('all',):
        rr = get(NB + 'data/BE2,%s/%s?startPeriod=2026-07&dimensionAtObservation=AllDimensions&format=csvfile' % (df, key), headers={'Accept': 'application/vnd.sdmx.data+csv'}, timeout=120, stream=False) if False else None
    r = get(NB + 'dataflow/BE2/%s/latest?references=children' % df)
    if r is not None and r.ok:
        dims = re.findall(r'<structure:Dimension id="([^"]+)"', r.text)
        print('    DIMS', df, dims, sorted(set(re.findall(r'<Ref id="(CL_[^"]+)"', r.text))))
        pcl = [c for c in set(re.findall(r'<Ref id="(CL_[^"]+)"', r.text)) if 'PRODUCT' in c or 'CN' in c or 'HS' in c]
        for c in pcl:
            rc = get(NB + 'codelist/BE2/' + c, timeout=400)
            if rc is not None and rc.ok:
                ids = re.findall(r'<structure:Code id="([^"]+)"', rc.text)
                print('      ', c, len(ids), ids[:6], [i for i in ids if '030214' in i or '030541' in i][:10], 'longueurs', sorted(set(len(i) for i in ids)))
        # essai de donnees : toutes dimensions libres sauf produit
        if dims:
            for prod in ('03021400', '030214', '0302'):
                key = '.'.join(prod if d == 'PRODUCT' else '' for d in dims)
                rd = get(NB + 'data/BE2,%s/%s?startPeriod=2026-06' % (df, key), headers={'Accept': 'application/vnd.sdmx.data+csv'}, timeout=300)
                if rd is not None and rd.ok and len(rd.content) > 150:
                    ls = rd.text.splitlines(); print('      DATA', prod, len(ls)); [print('         ', l[:230]) for l in ls[:8]]
                    print('          periodes', sorted(set(re.findall(r'20\d\d-\d\d', rd.text)))[-4:])
                    break
