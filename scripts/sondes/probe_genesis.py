"""Sonde GENESIS : quelle selection passe sous la limite « dialogue » pour la table 51000-0017."""
import os, requests, json, zipfile, io
tok = os.environ.get('DESTATIS_TOKEN', '').strip()
G = 'https://genesis.destatis.de/genesisWS/rest/2020/'
H = {'username': tok, 'password': '', 'User-Agent': 'saumon-dashboard'}
def post(path, **d):
    d.setdefault('language', 'en')
    try:
        r = requests.post(G + path, headers=H, data=d, timeout=290)
    except Exception as e:
        print(path, d, repr(e)[:150]); return None
    return r
r = post('catalogue/values2variable', name='STLAH', selection='*', pagelength='400')
keys = {}
try:
    for v in r.json().get('List', []):
        keys[v['Content']] = v['Code']
    print('pays', len(keys), {k: v for k, v in keys.items() if k in ('Norway', 'Poland', 'Faroe Islands', 'Netherlands', 'Denmark', 'United Kingdom', 'Iceland', 'Chile', 'Sweden')})
    print(list(keys.items())[:8])
except Exception as e:
    print('values', repr(e)[:100], r.text[:300] if r is not None else '')
r = post('metadata/table', name='51000-0017')
try:
    print(json.dumps(r.json().get('Object', {}))[:1800])
except Exception:
    print(r.text[:400] if r is not None else '')
no = keys.get('Norway', 'NO')
tests = [
    dict(startyear='2026', endyear='2026', classifyingvariable1='WAM8', classifyingkey1='WA03021400'),
    dict(startyear='2026', endyear='2026', classifyingvariable1='WAM8', classifyingkey1='WA03021400', classifyingvariable2='STLAH', classifyingkey2=no),
    dict(startyear='2026', endyear='2026', classifyingvariable1='WAM8', classifyingkey1='03021400', classifyingvariable2='STLAH', classifyingkey2=no),
    dict(timeslices='3', classifyingvariable1='WAM8', classifyingkey1='WA03021400'),
    dict(timeslices='2', classifyingvariable1='WAM8', classifyingkey1='WA03021400', contents='GEWE'),
    dict(startyear='2026', endyear='2026', classifyingvariable1='STLAH', classifyingkey1=no, classifyingvariable2='WAM8', classifyingkey2='WA0302*'),
]
for t in tests:
    r = post('data/tablefile', name='51000-0017', area='all', format='ffcsv', compress='false', **t)
    if r is None: continue
    raw = r.content
    if raw[:2] == b'PK':
        z = zipfile.ZipFile(io.BytesIO(raw)); raw = z.read(z.namelist()[0])
    txt = raw.decode('utf-8-sig', 'replace')
    print('\nTEST', t, r.status_code, len(txt))
    for l in txt.splitlines()[:6]:
        print('   ', l[:700])
    print('    nb lignes', len(txt.splitlines()))
