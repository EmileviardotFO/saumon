#!/usr/bin/env python3
"""
Commerce exterieur de saumon declare par chaque pays lui-meme (statistiques nationales),
par pays partenaire et par mois : plus rapide qu'Eurostat, et sans les mois incomplets.

  France      : douanes, fichiers open data nationaux mensuels (NC8 x pays), sans cle.
                https://lekiosque.finances.gouv.fr/site_fr/telechargement/telechargement_SGBD.asp
  Danemark    : Statistikbanken, table KN8MEST (CN8 x pays, mensuel), API ouverte sans cle.
  Royaume-Uni : HMRC, API OData uktradeinfo (OTS), CN8 x pays, sans cle.
  Suede       : SCB, API ouverte sans cle, CN8 x pays ; le hors UE (Norvege) sort un mois plus tot.
  Allemagne   : Destatis GENESIS (CN8 x pays, mensuel). Jeton API gratuit mais obligatoire :
                secret DESTATIS_TOKEN (compte cree sur genesis.destatis.de, encadre
                « Webservice-Schnittstelle (API) »). Sans jeton, l'Allemagne est sautee.

Sert a : suivre les importations par origine (Feroe, Norvege, Ecosse...) et leur prix moyen dans
chaque marche ; recouper les declarations des exportateurs ; fermer le bilan des pays de
transformation (Pologne, Pays-Bas) avec les declarations de leurs partenaires.

Sortie : data/national_imports.json
  rows = [annee*100+mois, declarant, partenaire (ISO2), indice produit, flux (1 import, 2 export),
          tonnes, milliers de monnaie locale]
  produits = meme ordre que data/eurostat.json (entier frais, entier congele, filets frais,
  filets congeles, autre chair, fume, prepare). Monnaie par declarant dans meta.currency.

    python3 scripts/update_national_imports.py [--out chemin]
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
OUT = os.path.join(ROOT, 'data', 'national_imports.json')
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
        # fichier de donnees sans entete : flux;mois;annee;CPF6;A129;NC8;pays;valeur (EUR);masse (kg);unite suppl.
        for name in z.namelist():
            base = name.rsplit('/', 1)[-1].lower()
            if not base.endswith('.txt') or not (base.startswith('national_') and ('nc8pays' in base or re.match(r'national_\d{4}_(import|export)', base))):
                continue
            with z.open(name) as fh:
                txt = io.TextIOWrapper(fh, encoding='latin-1')
                for line in txt:
                    if ';0302' not in line and ';0303' not in line and ';0304' not in line and ';0305' not in line and ';1604' not in line:
                        continue
                    c = line.rstrip('\n').split(';')
                    if len(c) < 9 or c[5] not in CN8 or len(c[6]) != 2:
                        continue
                    try:
                        an = int(c[2]); mois = int(c[1]); kg = float(c[8] or 0); val = float(c[7] or 0)
                    except Exception:
                        continue
                    k = (an * 100 + mois, 'FR', c[6], CN8.index(c[5]), flow)
                    x = rows.setdefault(k, [0.0, 0.0])
                    x[0] += kg / 1000; x[1] += val / 1000
                    n_hit += 1
        print('France :', u.rsplit('/', 1)[1], n_hit, 'lignes saumon')
    return [[*k, round(v[0], 3), round(v[1], 2)] for k, v in rows.items()]


# ---------------------------------------------------------------- Danemark
def denmark():
    body = {'table': 'KN8MEST', 'format': 'BULK', 'lang': 'en', 'valuePresentation': 'Code',
            'variables': [{'code': 'INDUD', 'values': ['1', '2']},
                          {'code': 'VARE', 'values': CN8},
                          {'code': 'LAND', 'values': ['*']},
                          {'code': 'ENHED', 'values': ['98', '99']},
                          {'code': 'DATAKILDE', 'values': ['TOT']},
                          {'code': 'Tid', 'values': ['>=%dM01' % START_YEAR]}]}
    try:
        r = requests.post('https://api.statbank.dk/v1/data', json=body, headers=UA, timeout=600)
    except Exception as e:
        print('Danemark :', repr(e)[:200]); return []
    if not r.ok:
        print('Danemark :', r.status_code, r.text[:300]); return []
    rd = csv.DictReader(io.StringIO(r.content.decode('utf-8-sig')), delimiter=';')
    agg = {}
    for d in rd:
        try:
            vare = d['VARE'][:8]; t = d['TID']; land = d['LAND']
            v = float((d.get('INDHOLD') or '0').replace(',', '.').replace('..', '0') or 0)
        except Exception:
            continue
        if vare not in CN8 or not v or len(land) != 2 or not land.isalpha():
            continue
        k = (int(t[:4]) * 100 + int(t[5:7]), 'DK', land, CN8.index(vare), int(d['INDUD'][:1]))
        x = agg.setdefault(k, [0.0, 0.0])
        if d['ENHED'].startswith('98'):
            x[0] += v / 1000
        else:
            x[1] += v / 1000
    rows = [[*k, round(v[0], 3), round(v[1], 2)] for k, v in agg.items()]
    print('Danemark :', len(rows), 'lignes ; dernier mois', max((x[0] for x in rows), default=None))
    return rows


# ---------------------------------------------------------------- Royaume-Uni
def uk():
    base = 'https://api.uktradeinfo.com'

    def pages(url):
        out = []
        while url:
            r = get(url)
            if r is None or not r.ok:
                raise RuntimeError('%s -> %s' % (url[:120], r.status_code if r is not None else None))
            j = r.json()
            out += j.get('value', [])
            url = j.get('@odata.nextLink')
        return out
    flows = pages(base + '/FlowType')
    fmap = {}
    for f in flows:
        txt = ' '.join(str(v) for v in f.values())
        fmap[f['FlowTypeId']] = 1 if re.search(r'mport', txt) else 2 if re.search(r'xport', txt) else None
    cmap = {}
    for c in pages(base + '/Country'):
        a = (c.get('CountryCodeAlpha') or c.get('CountryCodeAlpha2') or '').strip()
        if len(a) == 2:
            cmap[c['CountryId']] = a
    agg = {}
    for i, code in enumerate(CN8):
        flt = 'CommodityId eq %d and MonthId ge %d01' % (int(code), START_YEAR)
        rows = pages(base + '/OTS?$filter=' + requests.utils.quote(flt) + '&$select=MonthId,FlowTypeId,CountryId,NetMass,Value')
        print('Royaume-Uni :', code, len(rows), 'lignes')
        for r in rows:
            iso = cmap.get(r.get('CountryId')); fl = fmap.get(r.get('FlowTypeId'))
            if not iso or not fl:
                continue
            k = (int(r['MonthId']), 'GB', iso, i, fl)
            x = agg.setdefault(k, [0.0, 0.0])
            x[0] += float(r.get('NetMass') or 0) / 1000
            x[1] += float(r.get('Value') or 0) / 1000
    rows = [[*k, round(v[0], 3), round(v[1], 2)] for k, v in agg.items() if v[0] or v[1]]
    print('Royaume-Uni :', len(rows), 'lignes ; dernier mois', max((x[0] for x in rows), default=None))
    return rows


# ---------------------------------------------------------------- Suede
def sweden():
    """SCB : CN8 x pays, mensuel. Tables « Total » (tous pays, pays de provenance) et « Extra » (hors UE,
    pays d'origine), cette derniere publiee un mois plus tot : elle donne le saumon norvegien entre dans
    l'UE par la Suede avant toute autre source."""
    base = 'https://api.scb.se/OV0104/v1/doris/en/ssd/HA/HA0201/HA0201B/'
    agg = {}
    last_total = {1: 0, 2: 0}
    for tab, flow, extra in (('ImpTotalKNMan', 1, False), ('ExpTotalKNMan', 2, False), ('ImpExtraKNMan', 1, True), ('ExpExtraKNMan', 2, True)):
        r = get(base + tab)
        if r is None or not r.ok:
            print('Suede :', tab, 'inaccessible'); continue
        meta = r.json()
        var = {v['code']: v for v in meta['variables']}
        cont = var['ContentsCode']
        pick = {}
        for code, txt in zip(cont['values'], cont['valueTexts']):
            t = txt.lower()
            if extra and flow == 1 and 'origin' not in t:
                continue
            if 'sek' not in t and 'supplementary' not in t and re.search(r'ton|weight|kg', t) and 'ton' not in pick:
                pick['ton'] = code
            elif 'sek' in t and 'sek' not in pick:
                pick['sek'] = code
        print('Suede :', tab, 'contenus', list(zip(cont['values'], [x[:70] for x in cont['valueTexts']])), '->', pick)
        months = [m for m in var['Tid']['values'] if int(m[:4]) >= START_YEAR]
        goods = next(c for c, v in var.items() if '03021400' in v['values'])
        partner = next(c for c in var if c not in (goods, 'ContentsCode', 'Tid'))
        for what, cc in pick.items():
            q = {'query': [{'code': goods, 'selection': {'filter': 'item', 'values': CN8}},
                           {'code': partner, 'selection': {'filter': 'all', 'values': ['*']}},
                           {'code': 'ContentsCode', 'selection': {'filter': 'item', 'values': [cc]}},
                           {'code': 'Tid', 'selection': {'filter': 'item', 'values': months}}],
                 'response': {'format': 'json'}}
            rr = None
            for a_ in range(3):
                try:
                    rr = requests.post(base + tab, json=q, headers=UA, timeout=300)
                    if rr.ok:
                        break
                except Exception as e:
                    print('   ', repr(e)[:120])
                time.sleep(15)
            if rr is None or not rr.ok:
                print('Suede :', tab, what, 'echec', rr.status_code if rr is not None else ''); continue
            j = json.loads(rr.content.decode('utf-8-sig'))
            cols = [c['code'] for c in j['columns'] if c.get('type') != 'c']
            ig, ip, it = cols.index(goods), cols.index(partner), cols.index('Tid')
            n = 0
            for d in j['data']:
                k_ = d['key']; iso = k_[ip]
                try:
                    v = float(d['values'][0])
                except Exception:
                    continue
                if not v or len(iso) != 2 or not iso.isalpha():
                    continue
                ym = int(k_[it][:4]) * 100 + int(k_[it][5:7])
                if extra:
                    if ym <= last_total[flow]:
                        continue          # la table « Total » couvre deja ce mois
                else:
                    last_total[flow] = max(last_total[flow], ym)
                x = agg.setdefault((ym, 'SE', iso, CN8.index(k_[ig]), flow), [0.0, 0.0])
                x[0 if what == 'ton' else 1] += v
                n += 1
            print('Suede :', tab, what, n, 'valeurs')
    rows = [[*k, round(v[0], 3), round(v[1], 2)] for k, v in agg.items()]
    print('Suede :', len(rows), 'lignes ; dernier mois', max((x[0] for x in rows), default=None), '(tables Total jusqu\'a', last_total, ')')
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
    # une requete par produit et par annee : la table entiere depasse le delai du serveur (5 minutes)
    year = dt.date.today().year
    chunks = []; head = None
    for code in CN8:
        for y in range(START_YEAR, year + 1):
            r = None
            for a_ in range(2):
                try:
                    r = post('data/tablefile', name=name, area='all', format='ffcsv', compress='false',
                             startyear=str(y), endyear=str(y),
                             classifyingvariable1=var_goods, classifyingkey1=code)
                    if r.ok:
                        break
                except Exception as e:
                    print('Allemagne :', code, y, repr(e)[:120])
                time.sleep(20)
            if r is None or not r.ok or r.headers.get('content-type', '').startswith('application/json'):
                print('Allemagne :', code, y, 'echec', r.status_code if r is not None else '', (r.text[:200] if r is not None else ''))
                continue
            raw = r.content
            if raw[:2] == b'PK':
                z = zipfile.ZipFile(io.BytesIO(raw)); raw = z.read(z.namelist()[0])
            t = raw.decode('utf-8-sig', 'replace').splitlines()
            if not t:
                continue
            if head is None:
                head = t[0]; print('Allemagne : entete', head[:400])
            chunks += t[1:]
            print('Allemagne :', code, y, len(t) - 1, 'lignes')
    if head is None:
        return []
    txt = head + '\n' + '\n'.join(chunks)
    # format « plat » : une ligne par valeur ; on reconnait les colonnes par leur contenu
    rows = {}
    rd = csv.DictReader(io.StringIO(txt), delimiter=';')
    n = 0
    for d in rd:
        if n < 3:
            print('   ', dict(list(d.items())[:30])); n += 1
        vals = [v or '' for v in d.values()]
        nc = next((x.replace(' ', '')[:8] for x in vals if x.replace(' ', '')[:8] in CN8 and len(x.replace(' ', '')) >= 8), None)
        an = next((x for x in vals if re.fullmatch(r'20\d\d', x)), None)
        mo = next((x for x in vals if re.fullmatch(r'MONAT\d\d', x)), None)
        iso = next((v for k, v in d.items() if v and re.fullmatch(r'[A-Z]{2}', v) and re.search(r'attribute|auspraegung|code', k, re.I)), None)
        if not (nc and an and mo and iso):
            continue
        line = ' '.join(k + '=' + (v or '') for k, v in d.items()).lower()
        flow = 1 if ('import' in line or 'einfuhr' in line) else 2 if ('export' in line or 'ausfuhr' in line) else None
        is_w = bool(re.search(r'weight|gewicht', line)); is_v = bool(re.search(r'value|wert', line)) and not is_w
        try:
            v = float((d.get('value') or d.get('Wert') or d.get('wert') or '').replace(',', '.'))
        except Exception:
            continue
        if flow is None or not (is_w or is_v):
            continue
        k = (int(an) * 100 + int(mo[5:]), 'DE', iso, CN8.index(nc), flow)
        x = rows.setdefault(k, [0.0, 0.0])
        x[0 if is_w else 1] += v          # tonnes ; milliers d'euros (unites de la table, a verifier au premier passage)
    print('Allemagne :', len(rows), 'lignes')
    return [[*k, round(v[0], 3), round(v[1], 2)] for k, v in rows.items()]


def main():
    out = OUT
    if '--out' in sys.argv:
        out = sys.argv[sys.argv.index('--out') + 1]
    old = {}
    if os.path.exists(out):
        try:
            for r in json.load(open(out))['rows']:
                old[tuple(r[:5])] = r[5:]
        except Exception:
            pass
    status = {}
    for rep, fn in (('FR', france), ('DK', denmark), ('GB', uk), ('SE', sweden), ('DE', germany)):
        try:
            rows = fn()
        except Exception as e:
            print(rep, ': erreur', repr(e)[:300]); rows = []
        if rows:
            # un declarant relu remplace entierement ses anciennes lignes
            old = {k: v for k, v in old.items() if k[1] != rep}
            for r in rows:
                old[tuple(r[:5])] = r[5:]
        mine = [k[0] for k in old if k[1] == rep]
        status[rep] = {'rows': len(mine), 'last': max(mine, default=None), 'refreshed': bool(rows)}
    rows = sorted([[*k, *v] for k, v in old.items()])
    res = {'meta': {'source': 'National trade statistics: France (douane open data), Denmark (Statistikbanken KN8MEST), United Kingdom (HMRC uktradeinfo), Sweden (SCB), Germany (Destatis GENESIS, token)',
                    'fetched': dt.date.today().isoformat(),
                    'cols': ['ym', 'reporter', 'partner', 'product', 'flow (1 import, 2 export)', 'tonnes', 'k_local_currency'],
                    'currency': {'FR': 'EUR', 'DK': 'DKK', 'GB': 'GBP', 'SE': 'SEK', 'DE': 'EUR'},
                    'note': 'Sweden: months after the last month of the all-countries tables hold non-EU partners only (extra-EU tables, one month ahead).',
                    'products': LABELS, 'cn8': CN8, 'status': status},
           'rows': rows}
    os.makedirs(os.path.dirname(out) or '.', exist_ok=True)
    json.dump(res, open(out, 'w'), separators=(',', ':'))
    print('Ecrit', out, len(rows), 'lignes ;', status)


if __name__ == '__main__':
    main()
