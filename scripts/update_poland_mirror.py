#!/usr/bin/env python3
"""
Echanges de saumon avec la Pologne vus par ses partenaires (donnees « miroir »), pour
avoir les derniers mois avant Eurostat et pour recouper les declarations polonaises.

  France    : douanes, fichiers open data nationaux mensuels (NC8 x pays), sans cle.
              https://lekiosque.finances.gouv.fr/site_fr/telechargement/telechargement_SGBD.asp
  Danemark  : Statistikbanken, table KN8MEST (CN8 x pays, mensuel), API ouverte sans cle.
  Allemagne : Destatis GENESIS (CN8 x pays, mensuel). Jeton API gratuit mais obligatoire :
              secret DESTATIS_TOKEN (compte cree sur genesis.destatis.de, encadre
              « Webservice-Schnittstelle (API) »). Sans jeton, l'Allemagne est sautee.

Pour chaque declarant : importations en provenance de Pologne (flux 1) = exportations
polonaises vues de l'autre cote, et exportations vers la Pologne (flux 2).

Sortie : data/poland_mirror.json
  rows = [annee*100+mois, declarant, flux (1 import depuis PL, 2 export vers PL), indice produit, tonnes]
  produits = meme ordre que data/eurostat.json (entier frais, entier congele, filets frais,
  filets congeles, autre chair, fume, prepare).

    python3 scripts/update_poland_mirror.py [--out chemin]
"""
import csv
import datetime as dt
import io
import json
import os
import re
import sys
import time
import zipfile

import requests

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
OUT = os.path.join(ROOT, 'data', 'poland_mirror.json')
UA = {'User-Agent': 'Mozilla/5.0 (X11; Linux x86_64) saumon-dashboard (github.com/emileviardotfo/saumon)'}
CN8 = ['03021400', '03031300', '03044100', '03048100', '03045200', '03054100', '16041100']
LABELS = ['Fresh whole', 'Frozen whole', 'Fresh fillets', 'Frozen fillets', 'Other fresh salmonid meat', 'Smoked', 'Prepared / preserved']
START_YEAR = 2023


def get(url, **kw):
    for a in range(3):
        try:
            r = requests.get(url, headers=UA, timeout=kw.pop('timeout', 300), **kw)
            if r.status_code < 500:
                return r
        except Exception as e:
            print('   ', repr(e)[:150])
        time.sleep(10 * (a + 1))
    return None


# ---------------------------------------------------------------- France
def france():
    """Fichiers nationaux : un zip de l'annee en cours (stat-national-ce-*) et un par annee close."""
    page = get('https://lekiosque.finances.gouv.fr/site_fr/telechargement/telechargement_SGBD.asp')
    if page is None or not page.ok:
        print('France : page de telechargement inaccessible')
        return []
    links = sorted(set(re.findall(r'https://www\.douane\.gouv\.fr/[^"\']+?\.zip', page.text)))
    want = []
    for u in links:
        f = u.rsplit('/', 1)[1]
        m = re.match(r'(\d{6})-stat-national-ce-(import|export)\.zip$', f, re.I)
        if m:
            want.append((u, m.group(2).lower()))
            continue
        m = re.match(r'(\d{6})-National-(\d{4})-(import|export)\.zip$', f, re.I)
        if m and int(m.group(2)) >= START_YEAR:
            want.append((u, m.group(3).lower()))
    rows = {}
    for u, kind in want:
        r = get(u, timeout=600)
        if r is None or not r.ok:
            print('France :', u, 'echec', r.status_code if r is not None else '')
            continue
        z = zipfile.ZipFile(io.BytesIO(r.content))
        flow = 1 if kind == 'import' else 2
        n_hit = 0
        for name in z.namelist():
            if name.endswith('/'):
                continue
            with z.open(name) as fh:
                raw = fh.read()
            txt = raw.decode('utf-8-sig', 'replace') if raw[:3] == b'\xef\xbb\xbf' else raw.decode('latin-1')
            lines = txt.splitlines()
            if not lines:
                continue
            sep = ';' if lines[0].count(';') >= lines[0].count(',') else ','
            head = [h.strip().strip('"').lower() for h in lines[0].split(sep)]
            print('France :', u.rsplit('/', 1)[1], name, len(lines), 'lignes ; entete', head[:14])
            print('   exemple', lines[1][:200] if len(lines) > 1 else '')
            # colonnes : on les reconnait par leur nom, sinon par leur contenu
            def col(*keys):
                for i, h in enumerate(head):
                    if any(k in h for k in keys):
                        return i
                return None
            i_nc8 = col('nc8', 'produit', 'nomenc', 'code_nc')
            i_pays = col('pays', 'country')
            i_masse = col('masse', 'mass', 'poids', 'kg')
            i_an = col('annee', 'année', 'an', 'year')
            i_mois = col('mois', 'month')
            for line in lines[1:]:
                if not any(c[:6] in line for c in CN8):
                    continue
                c = [x.strip().strip('"') for x in line.split(sep)]
                try:
                    nc = c[i_nc8] if i_nc8 is not None else next(x for x in c if x in CN8)
                    nc = nc.replace(' ', '')[:8]
                    if nc not in CN8:
                        continue
                    pays = c[i_pays] if i_pays is not None else ''
                    if pays.upper() not in ('PL', 'POLOGNE'):
                        continue
                    an = int(c[i_an]); mois = int(c[i_mois])
                    kg = float(c[i_masse].replace(',', '.') or 0)
                except Exception:
                    continue
                k = (an * 100 + mois, 'FR', flow, CN8.index(nc))
                rows[k] = rows.get(k, 0) + kg / 1000
                n_hit += 1
        print('France :', kind, n_hit, 'lignes Pologne retenues')
    return [[*k, round(v, 2)] for k, v in rows.items()]


# ---------------------------------------------------------------- Danemark
def denmark():
    body = {'table': 'KN8MEST', 'format': 'BULK', 'lang': 'en',
            'variables': [{'code': 'INDUD', 'values': ['1', '2']},
                          {'code': 'VARE', 'values': [c for c in CN8 if c != '03045200'] + ['03045200']},
                          {'code': 'LAND', 'values': ['PL']},
                          {'code': 'ENHED', 'values': ['98']},
                          {'code': 'DATAKILDE', 'values': ['TOT']},
                          {'code': 'Tid', 'values': ['>=%dM01' % START_YEAR]}]}
    try:
        r = requests.post('https://api.statbank.dk/v1/data', json=body, headers=UA, timeout=300)
    except Exception as e:
        print('Danemark :', repr(e)[:200]); return []
    if not r.ok:
        print('Danemark :', r.status_code, r.text[:300]); return []
    rd = csv.DictReader(io.StringIO(r.content.decode('utf-8-sig')), delimiter=';')
    rows = []
    for d in rd:
        try:
            vare = d['VARE'][:8]; t = d['TID']
            v = float((d.get('INDHOLD') or '0').replace(',', '.').replace('..', '0') or 0)
        except Exception:
            continue
        if vare not in CN8 or not v:
            continue
        flow = 1 if d['INDUD'].startswith(('1', 'Imp')) else 2
        rows.append([int(t[:4]) * 100 + int(t[5:7]), 'DK', flow, CN8.index(vare), round(v / 1000, 2)])
    print('Danemark :', len(rows), 'lignes ; dernier mois', max((x[0] for x in rows), default=None))
    return rows


# ---------------------------------------------------------------- Allemagne
GENESIS = 'https://genesis.destatis.de/genesisWS/rest/2020/'


def germany():
    tok = os.environ.get('DESTATIS_TOKEN', '').strip()
    if not tok:
        print('Allemagne : pas de jeton DESTATIS_TOKEN, sautee')
        return []
    h = dict(UA, username=tok, password='')

    def post(path, **data):
        data.setdefault('language', 'en')
        return requests.post(GENESIS + path, headers=h, data=data, timeout=600)

    # table mensuelle CN8 x pays : on la cherche dans le catalogue plutot que de supposer son code
    name = None
    r = post('catalogue/tables', selection='51000-*', pagelength='200')
    try:
        for t in r.json().get('List', []):
            txt = (t.get('Content') or '').lower()
            if ('month' in txt or 'monat' in txt) and ('8-digit' in txt or '8-steller' in txt or 'eight' in txt) and ('countr' in txt or 'land' in txt):
                name = t['Code']; print('Allemagne : table', name, '-', t.get('Content')); break
    except Exception:
        print('Allemagne : catalogue illisible', r.status_code, r.text[:300])
    if not name:
        name = '51000-0016'
        print('Allemagne : table non trouvee dans le catalogue, essai', name)
    # variables de la table (code marchandise CN8 et pays)
    var_goods = var_country = None
    r = post('metadata/table', name=name)
    try:
        meta = r.json().get('Object', {})
        for s in meta.get('Structure', {}).get('Columns', []) + meta.get('Structure', {}).get('Rows', []) + [meta.get('Structure', {}).get('Head', {})]:
            pass
        txt = json.dumps(meta)
        m = re.findall(r'"Code":\s*"([A-Z0-9]{3,10})"[^}]*?"Content":\s*"([^"]+)"', txt)
        for code, content in m:
            cl = content.lower()
            if var_goods is None and ('8-digit' in cl or '8-steller' in cl or 'goods' in cl or 'waren' in cl):
                var_goods = code
            if var_country is None and ('countr' in cl or 'land' in cl or 'länder' in cl):
                var_country = code
        print('Allemagne : variables', var_goods, var_country)
    except Exception:
        print('Allemagne : metadonnees illisibles', r.status_code, r.text[:300])
    var_goods = var_goods or 'WAM8'
    var_country = var_country or 'STLAH'
    # code de la Pologne dans la variable pays
    pl_key = 'PL'
    r = post('catalogue/values2variable', name=var_country, selection='*Pol*', pagelength='20')
    try:
        for v in r.json().get('List', []):
            if 'pol' in (v.get('Content') or '').lower():
                pl_key = v['Code']; break
    except Exception:
        pass
    print('Allemagne : Pologne =', pl_key)
    year = dt.date.today().year
    r = post('data/tablefile', name=name, area='all', format='ffcsv', compress='false',
             startyear=str(START_YEAR), endyear=str(year),
             classifyingvariable1=var_goods, classifyingkey1=','.join(CN8),
             classifyingvariable2=var_country, classifyingkey2=pl_key)
    if not r.ok or r.headers.get('content-type', '').startswith('application/json'):
        print('Allemagne : echec', r.status_code, r.text[:500]); return []
    raw = r.content
    if raw[:2] == b'PK':
        z = zipfile.ZipFile(io.BytesIO(raw)); raw = z.read(z.namelist()[0])
    txt = raw.decode('utf-8-sig', 'replace')
    lines = txt.splitlines()
    print('Allemagne :', len(lines), 'lignes ; entete', lines[0][:300] if lines else '')
    rows = {}
    rd = csv.DictReader(io.StringIO(txt), delimiter=';')
    for d in rd:
        vals = list(d.values())
        nc = next((x for x in vals if x and x.replace(' ', '')[:8] in CN8 and len(x.replace(' ', '')) >= 8), None)
        if not nc:
            continue
        nc = nc.replace(' ', '')[:8]
        an = next((x for x in vals if x and re.fullmatch(r'20\d\d', x)), None)
        mo = next((x for x in vals if x and re.fullmatch(r'MONAT(\d\d)', x)), None)
        if not an or not mo:
            continue
        unit = ' '.join(k + '=' + (v or '') for k, v in d.items()).lower()
        flow = 1 if ('import' in unit or 'einfuhr' in unit) else 2 if ('export' in unit or 'ausfuhr' in unit) else None
        val = d.get('value') or d.get('Wert') or ''
        if flow is None or not re.search(r'(weight|gewicht|tonne|\bt\b)', unit):
            continue
        try:
            t = float(val.replace(',', '.'))
        except Exception:
            continue
        k = (int(an) * 100 + int(mo[5:]), 'DE', flow, CN8.index(nc))
        rows[k] = rows.get(k, 0) + t
    print('Allemagne :', len(rows), 'lignes')
    return [[*k, round(v, 2)] for k, v in rows.items()]


def main():
    out = OUT
    if '--out' in sys.argv:
        out = sys.argv[sys.argv.index('--out') + 1]
    old = {}
    if os.path.exists(out):
        try:
            for r in json.load(open(out))['rows']:
                old[(r[0], r[1], r[2], r[3])] = r[4]
        except Exception:
            pass
    status = {}
    new = {}
    for rep, fn in (('FR', france), ('DK', denmark), ('DE', germany)):
        try:
            rows = fn()
        except Exception as e:
            print(rep, ': erreur', repr(e)[:300]); rows = []
        status[rep] = {'rows': len(rows), 'last': max((r[0] for r in rows), default=None)}
        if rows:
            # un declarant relu remplace entierement ses anciennes lignes
            old = {k: v for k, v in old.items() if k[1] != rep}
            for r in rows:
                new[(r[0], r[1], r[2], r[3])] = r[4]
    old.update(new)
    rows = sorted([[*k, v] for k, v in old.items()])
    res = {'meta': {'source': 'Mirror trade with Poland: France (douane open data), Denmark (Statistikbanken KN8MEST), Germany (Destatis GENESIS, token)',
                    'fetched': dt.date.today().isoformat(), 'cols': ['ym', 'reporter', 'flow (1 = reporter imports from PL, 2 = reporter exports to PL)', 'product', 'tonnes'],
                    'products': LABELS, 'cn8': CN8, 'status': status},
           'rows': rows}
    os.makedirs(os.path.dirname(out) or '.', exist_ok=True)
    json.dump(res, open(out, 'w'), separators=(',', ':'))
    print('Ecrit', out, len(rows), 'lignes ;', status)


if __name__ == '__main__':
    main()
