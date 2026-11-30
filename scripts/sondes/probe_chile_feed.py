"""Sonde : importations chiliennes de matieres premieres de l'aliment pour saumon (registre d'importation DIN
des douanes chiliennes, donnees ouvertes datos.gob.cl). On cherche le format du fichier et les lignes utiles."""
import collections, io, os, re, subprocess, sys, tempfile, time, json
import requests
H = {'User-Agent': 'Mozilla/5.0 (salmon-dashboard; github.com/EmileviardotFO/saumon)'}
subprocess.run('sudo apt-get install -y -qq p7zip-full p7zip-rar >/dev/null 2>&1', shell=True)
API = 'https://datos.gob.cl/api/3/action/'
found = {}
r = requests.get(API + 'package_search', params={'q': 'importacion aduanas', 'rows': 60}, headers=H, timeout=90)
try:
    for p in r.json()['result']['results']:
        if 'import' in p['name']:
            print('PKG', p['name'], '|', p.get('title'), '|', len(p.get('resources', [])), '|', p.get('metadata_modified', '')[:10])
except Exception as e:
    print('search', repr(e)[:200], r.text[:300])
for y in (2026, 2025):
    for slug in (f'registro-de-importacion-{y}', f'registro-de-importaciones-{y}', f'registros-de-importacion-{y}'):
        try:
            r = requests.get(API + 'package_show', params={'id': slug}, headers=H, timeout=60)
            if not r.ok or not r.json().get('success'): continue
        except Exception:
            continue
        for x in r.json()['result']['resources']:
            print('RES', slug, '|', x['name'], '|', x.get('format'), '|', x.get('size'), '|', (x.get('last_modified') or x.get('created') or '')[:10], '|', x['url'][-80:])
            found.setdefault(y, []).append(x)
        break
res = found.get(2026) or found.get(2025) or []
# dernier mois : la ressource modifiee le plus recemment parmi celles qui ressemblent a un mois
cands = [x for x in res if re.search(r'(?i)import', x['name']) and not re.search(r'(?i)descrip|diccion|estruct|glosa|tabla', x['name'])]
cands.sort(key=lambda x: x.get('last_modified') or x.get('created') or '')
docs = [x for x in res if re.search(r'(?i)descrip|diccion|estruct|tabla|campo', x['name'])]
for x in docs[:3]:
    try:
        c = requests.get(x['url'], headers=H, timeout=120).content
        print('DOC', x['name'], len(c), c[:1500].decode('latin-1', 'replace'))
    except Exception as e:
        print('DOC', repr(e)[:100])
if not cands:
    sys.exit('aucune ressource mensuelle')
x = cands[-1]
print('FICHIER', x['name'], x['url'])
d = tempfile.mkdtemp(); fn = os.path.join(d, 'f' + os.path.splitext(x['url'])[1])
with requests.get(x['url'], headers=H, timeout=1800, stream=True) as rr:
    with open(fn, 'wb') as fh:
        for ch in rr.iter_content(1 << 20): fh.write(ch)
print('taille', os.path.getsize(fn))
subprocess.run(['7z', 'x', '-y', '-o' + d + '/x', fn], capture_output=True, check=False)
files = [os.path.join(a, f) for a, _, fs in os.walk(d + '/x') for f in fs]
print('contenu', [(os.path.basename(f), os.path.getsize(f)) for f in files])
# codes d'interet : huiles (colza 1514, soja 1507, tournesol 1512, poisson 1504), tourteaux et concentres (2304, 2306),
# glutens (1109, 2303), farines animales et de poisson (2301, 0511), feves (0713), preparations (2309), pigments (3204, 2936, 3203)
PREF = ('1514', '1507', '1512', '1504', '2304', '2306', '1109', '2303', '2301', '0511', '071350', '2309', '320419', '3203', '2106', '3504', '1208', '1001', '1101')
KEY = re.compile(r'SALM|PECES|PEZ|ACUI|ASTAX|PIGMENT|CAROPH|RAPS|CANOLA|COLZA|CONCENTRADO DE SOYA|SPC|GLUTEN|HARINA DE (PLUMA|AVE|SANGRE|PESCADO)|ACEITE DE PESCADO', re.I)
for p in files:
    if not p.lower().endswith(('.txt', '.csv')): continue
    colcount = collections.Counter(); hs_col = collections.Counter(); n = 0; samples = collections.defaultdict(list)
    with open(p, encoding='latin-1') as fh:
        for line in fh:
            c = line.rstrip('\n').split(';')
            n += 1
            if n <= 2: print('LIGNE', n, len(c), [f'{i}:{v.strip()[:28]}' for i, v in enumerate(c)])
            colcount[len(c)] += 1
            if n <= 3000:
                for i, v in enumerate(c):
                    v = v.strip()
                    if re.fullmatch(r'\d{8}', v) and v[:2] in ('15', '23', '03', '84', '85', '87', '39', '27', '10', '02'): hs_col[i] += 1
    print('fichier', os.path.basename(p), 'lignes', n, 'colonnes', colcount.most_common(3), 'colonne HS probable', hs_col.most_common(4))
    if not hs_col: continue
    ih = hs_col.most_common(1)[0][0]
    agg = collections.Counter(); cnt = collections.Counter()
    with open(p, encoding='latin-1') as fh:
        for line in fh:
            c = line.rstrip('\n').split(';')
            if len(c) <= ih: continue
            hs = c[ih].strip()
            if hs.startswith(PREF):
                cnt[hs] += 1
                if len(samples[hs[:4]]) < 3 or (KEY.search(line) and len(samples[hs[:4]]) < 6):
                    samples[hs[:4]].append([f'{i}:{v.strip()[:40]}' for i, v in enumerate(c) if v.strip()])
    print('lignes par code', sorted(cnt.items(), key=lambda z: -z[1])[:60])
    for k, v in samples.items():
        for s in v: print('EX', k, s)
