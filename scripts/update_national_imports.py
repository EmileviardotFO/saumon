#!/usr/bin/env python3
"""
Commerce exterieur de saumon declare par chaque pays lui-meme (statistiques nationales),
par pays partenaire et par mois : plus rapide qu'Eurostat, et sans les mois incomplets.

  France      : douanes, fichiers open data nationaux mensuels (NC8 x pays), sans cle.
                https://lekiosque.finances.gouv.fr/site_fr/telechargement/telechargement_SGBD.asp
  Danemark    : Statistikbanken, table KN8MEST (CN8 x pays, mensuel), API ouverte sans cle.
  Royaume-Uni : HMRC, API OData uktradeinfo (OTS), CN8 x pays, sans cle.
  Suede       : SCB, API ouverte sans cle, CN8 x pays ; le hors UE (Norvege) sort un mois plus tot.
  Finlande    : douanes (Uljas), API ouverte. Belgique : Banque nationale (SDMX). Espagne : agence fiscale
                (fichiers mensuels a largeur fixe).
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


# ---------------------------------------------------------------- Finlande
def finland():
    """Douanes finlandaises, base Uljas (API ouverte) : CN8 x pays, mensuel, depuis janvier de l'annee precedente."""
    base = ('https://uljas.tulli.fi/uljas/graph/api.aspx?lang=en&konv=json&atype=data'
            '&ifile=/DATABASE/01%20ULKOMAANKAUPPATILASTOT/01%20CN/ULJAS_CN')
    agg = {}
    for i, code in enumerate(CN8):
        for flow in (1, 2):
            for ind, pos in (('V1', 1), ('V3', 0)):          # V1 valeur en euros, V3 quantite (kg)
                r = get(base + '&Classification+of+Products+CN8=%s&Time+Period==ALL&Country==ALL&Flow=%d&Indicators=%s' % (code, flow, ind))
                if r is None or not r.ok:
                    continue
                try:
                    data = json.loads(r.content.decode('utf-8-sig'))
                except Exception:
                    continue
                for d in data:
                    k_ = d.get('keys') or []; v = (d.get('vals') or [None])[0]
                    if len(k_) < 3 or v in (None, 0):
                        continue
                    iso = k_[2][:2]
                    if iso == 'AA' or not re.fullmatch(r'\d{6}', k_[1]):
                        continue
                    x = agg.setdefault((int(k_[1]), 'FI', iso, i, flow), [0.0, 0.0])
                    x[pos] += float(v) / 1000
    # produits sans importations par pays d'origine (chiffres masques) : repli sur le pays de provenance (flux 3)
    for i, code in enumerate(CN8):
        if any(k[4] == 1 and k[3] == i for k in agg):
            continue
        for ind, pos in (('V1', 1), ('V3', 0)):
            r = get(base + '&Classification+of+Products+CN8=%s&Time+Period==ALL&Country==ALL&Flow=3&Indicators=%s' % (code, ind))
            if r is None or not r.ok:
                print('Finlande : flux 3', code, ind, 'echec'); continue
            try:
                data = json.loads(r.content.decode('utf-8-sig'))
            except Exception:
                print('Finlande : flux 3 illisible', r.text[:150]); continue
            nn = 0
            for d in data:
                k_ = d.get('keys') or []; v = (d.get('vals') or [None])[0]
                if len(k_) < 3 or v in (None, 0) or k_[2][:2] == 'AA' or not re.fullmatch(r'\d{6}', k_[1]):
                    continue
                x = agg.setdefault((int(k_[1]), 'FI', k_[2][:2], i, 1), [0.0, 0.0])
                x[pos] += float(v) / 1000; nn += 1
            print('Finlande : flux 3 (provenance)', code, ind, nn, 'valeurs')
    print('Finlande : lignes par flux', {f: sum(1 for k in agg if k[4] == f) for f in (1, 2)})
    rows = [[*k, round(v[0], 3), round(v[1], 2)] for k, v in agg.items()]
    print('Finlande :', len(rows), 'lignes ; dernier mois', max((x[0] for x in rows), default=None))
    return rows


# ---------------------------------------------------------------- Belgique
def belgium():
    """Banque nationale de Belgique (SDMX), concept national : CN8 x pays, mensuel. QTY en kg, VAL en euros."""
    base = 'https://nsidisseminate-stat.nbb.be/rest/data/BE2,DF_EXTTRADEBENAT_Part_I_to_IV/'
    agg = {}; units = set()
    for i, code in enumerate(CN8):
        r = get(base + '..%s....?startPeriod=%d-01' % (code, START_YEAR), headers={'Accept': 'application/vnd.sdmx.data+csv'}) if False else None
        try:
            r = requests.get(base + '..%s....?startPeriod=%d-01' % (code, START_YEAR), headers=dict(UA, Accept='application/vnd.sdmx.data+csv'), timeout=300)
        except Exception as e:
            print('Belgique :', code, repr(e)[:120]); continue
        if not r.ok:
            print('Belgique :', code, r.status_code); continue
        for d in csv.DictReader(io.StringIO(r.text)):
            if d.get('FREQ') != 'M' or d.get('REPORTING') != 'BE':
                continue
            iso = d.get('COUNTRY', '')
            if len(iso) != 2 or not iso.isalpha():
                continue
            fl = {'I': 1, 'X': 2, 'M': 1, 'E': 2}.get(d.get('FLOW'))
            try:
                v = float(d['OBS_VALUE'])
            except Exception:
                continue
            if not fl or not v:
                continue
            t = d['TIME_PERIOD']
            x = agg.setdefault((int(t[:4]) * 100 + int(t[5:7]), 'BE', iso, i, fl), [0.0, 0.0])
            if d.get('DATATYPE') == 'QTY':
                x[0] += v / 1000; units.add(d.get('UNIT_MEASURE'))
            elif d.get('DATATYPE') == 'VAL':
                x[1] += v / 1000
    rows = [[*k, round(v[0], 3), round(v[1], 2)] for k, v in agg.items()]
    print('Belgique :', len(rows), 'lignes ; dernier mois', max((x[0] for x in rows), default=None), 'unites', units)
    return rows


# ---------------------------------------------------------------- Espagne
ES_MOIS = ['enero', 'febrero', 'marzo', 'abril', 'mayo', 'junio', 'julio', 'agosto', 'septiembre', 'octubre', 'noviembre', 'diciembre']
ES_LINE = re.compile(r'^([EI])(\d{2})(\d{2})\d{2}\s+\d{6}(\d{8})\s+([A-Z])\s+\d([A-Z]{2}) ([A-Z]{2})\s+\d+\s+([A-Z]+)\s.*?(\d{15})(\d{15})(\d{12})')


def spain(known=()):
    """Agence fiscale espagnole : fichiers mensuels « maxima desagregacion » (une ligne par operation agregee,
    largeur fixe). Poids en kg (3 decimales), valeur statistique en euros (2 decimales) : verifie sur les importations portugaises depuis l'Espagne (Eurostat). Premiere lettre de la ligne : E = sortie, I = entree. Chapitres 01 a 22."""
    root = 'https://sede.agenciatributaria.gob.es'
    agg = {}; flows = {}
    year = dt.date.today().year
    done = set(known)
    for y in range(START_YEAR, year + 1):
        ypage = '%s/Sede/estadisticas/estadisticas-comercio-exterior/%d-maxima-desagregacion.html' % (root, y)
        r = get(ypage)
        if r is None or not r.ok:
            print('Espagne :', y, 'page annuelle inaccessible'); continue
        t = r.content.decode('utf-8', 'replace')
        pages = {0: t}
        for mi, mn in enumerate(ES_MOIS):
            if re.search(r'%d-maxima-desagregacion/%s\.html' % (y, mn), t):
                pages[mi] = None
        for mi in sorted(pages):
            ym = y * 100 + mi + 1
            if ym in done and ym < (year * 100 + dt.date.today().month - 4):
                continue
            html = pages[mi]
            if html is None:
                rr = get('%s/Sede/estadisticas/estadisticas-comercio-exterior/%d-maxima-desagregacion/%s.html' % (root, y, ES_MOIS[mi]))
                if rr is None or not rr.ok:
                    continue
                html = rr.content.decode('utf-8', 'replace')
            m = re.search(r'href=["\']([^"\']+\.zip)["\'][^>]*>[^<]*01 al 22', html)
            if not m:
                continue
            u = m.group(1) if m.group(1).startswith('http') else root + m.group(1)
            if ES_MOIS[mi][:2] not in u.lower() and ('/' + ES_MOIS[mi] + '/') not in u.lower():
                continue                       # la page annuelle montre janvier par defaut
            rz = get(u, timeout=900)
            if rz is None or not rz.ok:
                continue
            z = zipfile.ZipFile(io.BytesIO(rz.content)); n = 0
            for name in z.namelist():
                with z.open(name) as fh:
                    for line in io.TextIOWrapper(fh, encoding='latin-1'):
                        if '0302' not in line[:40] and '0303' not in line[:40] and '0304' not in line[:40] and '0305' not in line[:40] and '1604' not in line[:40]:
                            continue
                        mm = ES_LINE.match(line)
                        if not mm or mm.group(4) not in CN8:
                            continue
                        sens, yy, mo, code, fl, c1, c2, reg, w, _u, val = mm.groups()
                        flows[(sens, fl, reg)] = flows.get((sens, fl, reg), 0) + 1
                        flow = 1 if sens == 'I' else 2      # premiere lettre de la ligne : I = entree, E = sortie
                        x = agg.setdefault(((2000 + int(yy)) * 100 + int(mo), 'ES', c1, CN8.index(code), flow), [0.0, 0.0])
                        x[0] += int(w) / 1e6; x[1] += int(val) / 1e5      # poids en kg (3 decimales), valeur en euros (2 decimales)
                        n += 1
            print('Espagne :', ym, u.rsplit('/', 1)[1], n, 'lignes saumon')
    print('Espagne : types de flux rencontres', sorted(flows.items(), key=lambda z: -z[1])[:12])
    rows = [[*k, round(v[0], 3), round(v[1], 2)] for k, v in agg.items()]
    print('Espagne :', len(rows), 'lignes ; dernier mois', max((x[0] for x in rows), default=None))
    return rows


# ---------------------------------------------------------------- Allemagne
GENESIS = 'https://genesis.destatis.de/genesisWS/rest/2020/'


GENESIS_ISO = {'Norway': 'NO', 'Faroe Islands': 'FO', 'Iceland': 'IS', 'United Kingdom': 'GB', 'Poland': 'PL', 'Netherlands': 'NL',
               'Denmark': 'DK', 'Sweden': 'SE', 'France': 'FR', 'Italy': 'IT', 'Spain': 'ES', 'Belgium': 'BE', 'Austria': 'AT',
               'Switzerland': 'CH', 'Chile': 'CL', 'Ireland': 'IE', 'Finland': 'FI', 'Lithuania': 'LT', 'Latvia': 'LV', 'Estonia': 'EE',
               'Czechia': 'CZ', 'Czech Republic': 'CZ', 'Portugal': 'PT', 'Greece': 'GR', 'Luxembourg': 'LU', 'Hungary': 'HU',
               'Romania': 'RO', 'Bulgaria': 'BG', 'Slovakia': 'SK', 'Slovenia': 'SI', 'Croatia': 'HR', 'United States': 'US',
               'United States of America': 'US', 'Canada': 'CA', 'China': 'CN', "China, People's Republic of": 'CN', 'Japan': 'JP',
               'Russian Federation': 'RU', 'Turkey': 'TR', 'Türkiye': 'TR', 'Viet Nam': 'VN', 'Vietnam': 'VN', 'Thailand': 'TH',
               'Australia': 'AU', 'New Zealand': 'NZ', 'Ukraine': 'UA', 'Israel': 'IL', 'Korea, Republic of': 'KR', 'Greenland': 'GL',
               'Malta': 'MT', 'Cyprus': 'CY', 'Serbia': 'RS', 'Belarus': 'BY', 'Kazakhstan': 'KZ', 'United Arab Emirates': 'AE',
               'Singapore': 'SG', 'Hong Kong': 'HK', 'Taiwan': 'TW', 'South Africa': 'ZA', 'Argentina': 'AR', 'Peru': 'PE', 'Ecuador': 'EC'}


def genesis_iso(name):
    base = re.sub(r'\s*\(.*?\)', '', name or '').strip()
    if base in GENESIS_ISO:
        return GENESIS_ISO[base]
    try:
        import pycountry
        return pycountry.countries.lookup(base).alpha_2
    except Exception:
        return None


def germany():
    """Table 51000-0017 (mois x pays x code a 8 chiffres). Cles : marchandise 'WA' + code, pays 'STLAH' + numero.
    Une requete par produit et par annee, sinon le serveur refuse (« too big for dialogue-processing »)."""
    tok = os.environ.get('DESTATIS_TOKEN', '').strip()
    if not tok:
        print('Allemagne : pas de jeton DESTATIS_TOKEN, sautee')
        return []
    h = dict(UA, username=tok, password='')

    def post(path, **data):
        data.setdefault('language', 'en')
        return requests.post(GENESIS + path, headers=h, data=data, timeout=290)

    # cles des pays partenaires utiles (la cle '*' depasse le delai du serveur)
    keys = []
    try:
        r = post('catalogue/values2variable', name='STLAH', selection='*', pagelength='400')
        for v in r.json().get('List', []):
            if re.sub(r'\s*\(.*?\)', '', v['Content']).strip() in GENESIS_ISO and 'until' not in v['Content']:
                keys.append(v['Code'])
    except Exception as e:
        print('Allemagne : liste des pays illisible', repr(e)[:150])
    if not keys:
        keys = ['STLAH028', 'STLAH041', 'STLAH024', 'STLAH006', 'STLAH060', 'STLAH003', 'STLAH008', 'STLAH013', 'STLAH512']
    print('Allemagne :', len(keys), 'pays demandes')
    year = dt.date.today().year
    rows = {}; unknown = set(); shown = False
    for code in CN8:
        for y in range(START_YEAR, year + 1):
            r = None
            for a_ in range(2):
                try:
                    r = post('data/tablefile', name='51000-0017', area='all', format='ffcsv', compress='false',
                             startyear=str(y), endyear=str(y), classifyingvariable1='WAM8', classifyingkey1='WA' + code,
                             classifyingvariable2='STLAH', classifyingkey2=','.join(keys))
                    if r.ok:
                        break
                except Exception as e:
                    print('Allemagne :', code, y, repr(e)[:120])
                time.sleep(20)
            if r is None or not r.ok:
                print('Allemagne :', code, y, 'echec', r.status_code if r is not None else ''); continue
            raw = r.content
            if raw[:2] == b'PK':
                z = zipfile.ZipFile(io.BytesIO(raw)); raw = z.read(z.namelist()[0])
            txt = raw.decode('utf-8-sig', 'replace')
            if txt.lstrip().startswith('{'):
                print('Allemagne :', code, y, 'refus', txt[:260]); continue
            n = 0
            for d in csv.DictReader(io.StringIO(txt), delimiter=';'):
                if not shown:
                    print('Allemagne : exemple', {k: v for k, v in d.items() if 'label' not in k or 'attribute' in k}); shown = True
                vals = list(d.values())
                mo = next((v for v in vals if v and re.fullmatch(r'MONAT\d\d', v)), None)
                ck = next((k for k, v in d.items() if v and re.fullmatch(r'STLAH\d+', v)), None)
                what = d.get('value_variable_code')
                if not mo or not ck or what not in ('GEWE', 'GEWA', 'WERTE', 'WERTA'):
                    continue
                try:
                    v = float(d['value'].replace(',', '.'))
                except Exception:
                    continue          # '-' = rien, '...' = pas encore publie
                name = d.get(ck.replace('_code', '_label'), '')
                iso = genesis_iso(name)
                if not iso:
                    unknown.add(name); continue
                k = (int(d['time']) * 100 + int(mo[5:]), 'DE', iso, CN8.index(code), 1 if what in ('GEWE', 'WERTE') else 2)
                x = rows.setdefault(k, [0.0, 0.0])
                x[0 if what.startswith('GEW') else 1] += v      # tonnes ; milliers d'euros
                n += 1
            print('Allemagne :', code, y, n, 'valeurs')
    if unknown:
        print('Allemagne : pays non reconnus', sorted(unknown)[:30])
    out = [[*k, round(v[0], 3), round(v[1], 2)] for k, v in rows.items() if v[0] or v[1]]
    print('Allemagne :', len(out), 'lignes ; dernier mois', max((r[0] for r in out), default=None))
    return out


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
    only = sys.argv[sys.argv.index('--only') + 1].split(',') if '--only' in sys.argv else None
    for rep, fn in (('FR', france), ('DK', denmark), ('GB', uk), ('SE', sweden), ('FI', finland), ('BE', belgium), ('ES', spain), ('DE', germany)):
        if only and rep not in only:
            continue
        try:
            rows = fn({k[0] for k in old if k[1] == 'ES'}) if rep == 'ES' else fn()
        except Exception as e:
            print(rep, ': erreur', repr(e)[:300]); rows = []
        if rows:
            # un declarant relu remplace ses anciennes lignes (Espagne et Finlande : seulement les mois relus)
            months = {r[0] for r in rows}
            old = {k: v for k, v in old.items() if k[1] != rep or (rep in ('ES', 'FI') and k[0] not in months)}
            for r in rows:
                old[tuple(r[:5])] = r[5:]
        mine = [k[0] for k in old if k[1] == rep]
        status[rep] = {'rows': len(mine), 'last': max(mine, default=None), 'refreshed': bool(rows)}
    rows = sorted([[*k, *v] for k, v in old.items()])
    res = {'meta': {'source': 'National trade statistics: France (douane open data), Denmark (Statistikbanken KN8MEST), United Kingdom (HMRC uktradeinfo), Sweden (SCB), Finland (Tulli Uljas), Belgium (NBB), Spain (AEAT), Germany (Destatis GENESIS, token)',
                    'fetched': dt.date.today().isoformat(),
                    'cols': ['ym', 'reporter', 'partner', 'product', 'flow (1 import, 2 export)', 'tonnes', 'k_local_currency'],
                    'currency': {'FR': 'EUR', 'DK': 'DKK', 'GB': 'GBP', 'SE': 'SEK', 'FI': 'EUR', 'BE': 'EUR', 'ES': 'EUR', 'DE': 'EUR'},
                    'note': 'Sweden: months after the last month of the all-countries tables hold non-EU partners only (extra-EU tables, one month ahead).',
                    'products': LABELS, 'cn8': CN8, 'status': status},
           'rows': rows}
    os.makedirs(os.path.dirname(out) or '.', exist_ok=True)
    json.dump(res, open(out, 'w'), separators=(',', ':'))
    print('Ecrit', out, len(rows), 'lignes ;', status)


if __name__ == '__main__':
    main()
