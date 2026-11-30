#!/usr/bin/env python3
"""
data/chile_feed_inputs.json : importations chiliennes des matieres premieres de l'aliment pour saumon, chaque mois,
d'apres les declarations d'importation (DIN) publiees en donnees ouvertes par le Servicio Nacional de Aduanas
(datos.gob.cl, un fichier par mois, publie a la fin du mois suivant).

Le Chili fabrique son aliment sur place (Skretting, BioMar, Cargill, Salmofood) : il n'y a pas d'importation
d'aliment fini a suivre, mais les usines importent une grande partie de leurs matieres premieres (huiles vegetales
et de poisson, tourteaux et concentres de soja, glutens, farines animales, pigments). Chaque ligne de declaration
porte le code produit, le poids net, la valeur CIF, la commune de l'importateur et une description libre qui dit
souvent l'usage (« PARA ELABORACION DE ALIMENTO PARA SALMONES »).

Chaque ligne est classee :
  salmon    la description cite le saumon, les poissons ou l'aquaculture ;
  loslagos  sinon, importateur domicilie dans la region de Los Lagos (ou sont les usines d'aliment) ;
  other     le reste (volaille, porc, alimentation humaine...).
Sortie par mois, par groupe de matiere premiere et par classe : tonnes nettes et milliers de dollars CIF.
Les mois deja lus ne sont pas retelecharges tant que le fichier des douanes n'a pas change.

    python3 scripts/build_chile_feed_inputs.py [--depuis 2023] [--out chemin]
"""
import collections, json, os, re, subprocess, sys, tempfile, time
import requests

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
OUT = sys.argv[sys.argv.index('--out') + 1] if '--out' in sys.argv else os.path.join(ROOT, 'data', 'chile_feed_inputs.json')
H = {'User-Agent': 'Mozilla/5.0 (salmon-dashboard; github.com/EmileviardotFO/saumon)'}
API = 'https://datos.gob.cl/api/3/action/package_show'
MOIS = ['enero', 'febrero', 'marzo', 'abril', 'mayo', 'junio', 'julio', 'agosto', 'septiembre', 'octubre', 'noviembre', 'diciembre']
DEPUIS = int(sys.argv[sys.argv.index('--depuis') + 1]) if '--depuis' in sys.argv else 2023
C_DATE, C_COMUNA, C_ORIG, C_D0, C_D1, C_KG, C_HS, C_CIF = 4, 5, 25, 133, 141, 142, 157, 158
# groupe -> prefixes de code douanier
GROUPS = [
    ('rapeseed_oil', ('1514',)), ('soy_oil', ('1507',)), ('sunflower_oil', ('1512',)), ('fish_oil', ('1504',)),
    ('soy_meal_spc', ('2304',)), ('other_oilcake', ('2306',)), ('protein_concentrates', ('210610', '3504')),
    ('wheat_gluten', ('1109',)), ('maize_gluten', ('2303',)), ('animal_meals', ('230110', '0511')), ('fish_meal', ('230120',)),
    ('faba_beans', ('071350',)), ('wheat', ('1001',)), ('wheat_flour', ('1101',)),
    ('feed_premix_additives', ('2309',)), ('pigments', ('3203', '320419')),
]
PREF = tuple(p for _, ps in GROUPS for p in ps)
SALMON = re.compile(r'SALM|PECES|\bPEZ\b|ACUI|ACUA|PISCI|TRUCHA|ASTAXANT|CAROPHYLL')
HUMAN = re.compile(r'CONSUMO\s*HUMANO|ALIMENTACION\s*HUMANA|USO\s*HUMANO|VENTA AL POR|COSMETIC|PASTELER|PANADER')


def group(hs):
    for g, ps in GROUPS:
        if hs.startswith(ps):
            return g
    return None


def num(x):
    try:
        return float(x.replace(',', '.') or 0)
    except ValueError:
        return 0.0


def resources():
    out = {}
    for y in range(DEPUIS, int(time.strftime('%Y')) + 1):
        for slug in (f'registro-de-importacion-{y}', f'registro-de-importaciones-{y}', f'registros-de-importacion-{y}'):
            try:
                r = requests.get(API, params={'id': slug}, headers=H, timeout=60)
                if not r.ok or not r.json().get('success'):
                    continue
            except Exception:  # noqa: BLE001
                continue
            n = 0
            for x in r.json()['result']['resources']:
                m = re.fullmatch(r'(?i)importaciones\s*-?\s*(\w+)\s+(\d{4})', x['name'].strip())
                if m and m.group(1).lower() in MOIS:
                    out[int(m.group(2)) * 100 + MOIS.index(m.group(1).lower()) + 1] = {'url': x['url'], 'mod': x.get('last_modified') or x.get('created')}
                    n += 1
            if n:
                break
    return out


def read_month(url):
    d = tempfile.mkdtemp()
    fn = os.path.join(d, 'f' + os.path.splitext(url)[1])
    with requests.get(url, headers=H, timeout=1800, stream=True) as rr:
        with open(fn, 'wb') as fh:
            for ch in rr.iter_content(1 << 20):
                fh.write(ch)
    subprocess.run(['7z', 'x', '-y', '-o' + d + '/x', fn], capture_output=True, check=False)
    files = [os.path.join(a, f) for a, _, fs in os.walk(d + '/x') for f in fs if f.lower().endswith(('.txt', '.csv'))]
    agg = collections.defaultdict(lambda: [0.0, 0.0, 0])       # (groupe, classe) -> [kg, usd, lignes]
    hs8 = collections.defaultdict(lambda: [0.0, 0.0])           # (code, classe) -> [kg, usd]
    orig = collections.defaultdict(float)                       # (groupe, pays) -> kg, classes salmon + loslagos
    ex = collections.defaultdict(list)
    n = 0
    for p in files:
        with open(p, encoding='latin-1') as fh:
            for line in fh:
                x = line.rstrip('\n').split(';')
                if len(x) <= C_CIF:
                    continue
                hs = x[C_HS].strip()
                if not hs.startswith(PREF):
                    continue
                g = group(hs)
                desc = ' '.join(v.strip() for v in x[C_D0:C_D1] if v.strip()).upper()
                flat = desc.replace(' ', '')
                comuna = x[C_COMUNA].strip()
                if SALMON.search(desc) or 'PARASALMON' in flat or 'ALIMENTOPARAPECES' in flat or 'ALIMENTACIONDEPECES' in flat:
                    cls = 'salmon'
                elif len(comuna) == 5 and comuna.startswith('10') and not HUMAN.search(desc):
                    cls = 'loslagos'
                else:
                    cls = 'other'
                kg, usd = num(x[C_KG]), num(x[C_CIF])
                a = agg[(g, cls)]; a[0] += kg; a[1] += usd; a[2] += 1
                h = hs8[(hs, cls)]; h[0] += kg; h[1] += usd
                if cls != 'other':
                    orig[(g, x[C_ORIG].strip())] += kg
                    if len(ex[g]) < 4 and kg > 20000:
                        ex[g].append(desc[:150])
                n += 1
    subprocess.run(['rm', '-rf', d])
    return {'groups': {f'{g}|{c}': [round(v[0] / 1000, 1), round(v[1] / 1000, 1), v[2]] for (g, c), v in agg.items()},
            'hs8': {f'{h}|{c}': [round(v[0] / 1000, 1), round(v[1] / 1000, 1)] for (h, c), v in hs8.items() if v[0] >= 20000 and c != 'other'},
            'origins': {f'{g}|{o}': round(v / 1000, 1) for (g, o), v in orig.items() if v >= 50000},
            'examples': dict(ex), 'lines': n}


def main():
    subprocess.run('which 7z >/dev/null 2>&1 || sudo apt-get install -y -qq p7zip-full p7zip-rar >/dev/null 2>&1', shell=True)
    old = {}
    if os.path.exists(OUT):
        try:
            old = json.load(open(OUT)).get('months', {})
        except Exception:  # noqa: BLE001
            old = {}
    res = resources()
    print(len(res), 'fichiers mensuels ; dernier', max(res) if res else None)
    months = {}
    for ym in sorted(res):
        k = str(ym)
        if k in old and old[k].get('mod') == res[ym]['mod']:
            months[k] = old[k]; continue
        try:
            m = read_month(res[ym]['url'])
        except Exception as e:  # noqa: BLE001
            print(ym, 'echec', repr(e)[:200])
            if k in old: months[k] = old[k]
            continue
        m['mod'] = res[ym]['mod']
        months[k] = m
        tot = collections.defaultdict(float)
        for key, v in m['groups'].items():
            g, c = key.split('|')
            if c != 'other': tot[g] += v[0]
        print(ym, m['lines'], 'lignes ;', {g: round(t) for g, t in sorted(tot.items(), key=lambda z: -z[1])[:8]})
    out = {'meta': {'generated': time.strftime('%Y-%m-%d'),
                    'source': 'Servicio Nacional de Aduanas, import declarations (DIN), open data on datos.gob.cl — anonymised: no importer name',
                    'url': 'https://datos.gob.cl/organization/servicio_nacional_de_aduanas',
                    'unit': 'tonnes net weight, thousand USD CIF, number of declaration lines',
                    'classes': {'salmon': 'description names salmon, fish or aquaculture', 'loslagos': 'importer based in Los Lagos region, use not stated', 'other': 'everything else'},
                    'groups': {g: list(ps) for g, ps in GROUPS},
                    'note': 'Raw-material imports of the feed mills, not feed fed: domestic raw materials (Chilean fishmeal and fish oil, wheat, rapeseed, poultry meal) are not in it, and imports arrive in shiploads ahead of use. Read 3- or 12-month sums.'},
           'months': months}
    os.makedirs(os.path.dirname(OUT) or '.', exist_ok=True)
    json.dump(out, open(OUT, 'w'), separators=(',', ':'), ensure_ascii=False)
    print('Ecrit', OUT, len(months), 'mois')


if __name__ == '__main__':
    main()
