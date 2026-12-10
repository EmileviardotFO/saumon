"""Sonde Terre-Neuve, Ecosse et Colombie-Britannique : les positions horaires de Global Fishing Watch (jeu « presence », AIS
satellite et terrestre, une position par heure et par navire) voient-elles les wellboats AUX FERMES et aux
stations d'abattage, la ou les escales (port visits) ne voient presque rien ?
(probe_gfw_presence.py, plus ancien, interrogeait toute la zone ecossaise d'un coup, par navire.)

Lit   data/canada_extra.json et data/canada_wellboats.json (fermes, stations et bateaux de C.-B.) ;
      data/scotland_weekly.json, les releves de poux de farming/donnees_gb (coordonnees des fermes),
      data/scotland_facilities.json (usines) et data/scotland_gfw.json (wellboats deja vus en Ecosse).
Ecrit sonde_out/gfw_presence.json (heures de presence par site, par navire et par jour) et un resume dans le journal.
Rien n'est publie. La cle GFW vient des secrets (S_GGLOBALFISHING_KEY ou S_GFW_TOKEN).

Methode : un rapport 4Wings par site (carre de +-0,015 degre, environ 1,5 km), group-by MMSI, pas journalier.
150 jours en general ; 365 jours (le maximum accepte) pour Scottish Sea Farms et les usines ecossaises, pour
comparer aux recoltes trimestrielles publiees. Les fermes ecossaises videes depuis juin sont interrogees aussi.
Le rapport ne rend que des MMSI : les noms viennent des escales deja collectees, des registres AIS du depot,
puis de la recherche de navires GFW pour les MMSI les plus presents. Le jeu s'arrete 4 jours avant aujourd'hui. Un seul rapport a la fois est permis.
Terre-Neuve : sites marins de saumon atlantique du registre provincial (data/canada_atl.json), stations vues par
les escales et les trois usines de la cote sud (coordonnees approximatives du port, carre deux fois plus large),
plus les stations du Nouveau-Brunswick ou passe une partie du poisson de Terre-Neuve ; 365 jours, pour couvrir
une saison d'abattage entiere (decembre a mai).
Ordre : Terre-Neuve, Scottish Sea Farms, usines et fermes videes d'Ecosse, C.-B., puis les autres fermes
ecossaises ; arret propre apres
BUDGET secondes (les sites restants sont notes « non interroge »).

    workflow « Sonde ponctuelle », script : probe_gfw_presence_sites.py
"""
import collections
import csv
import datetime as dt
import io
import json
import os
import pathlib
import sys
import time
import zipfile

import requests

ROOT = pathlib.Path(__file__).resolve().parent.parent.parent
OUT = ROOT / 'sonde_out'
B = 'https://gateway.api.globalfishingwatch.org/v3/4wings/report'
tok = next((os.environ[k].strip() for k in ('S_GGLOBALFISHING_KEY', 'GGLOBALFISHING_KEY', 'S_GFW_TOKEN', 'GFW_TOKEN') if os.environ.get(k)), None)
H = {'Authorization': f'Bearer {tok}', 'Content-Type': 'application/json'}
D = 0.015
b = dt.date.today() - dt.timedelta(days=5)
BUDGET = 50 * 60       # le workflow s'arrete a 60 minutes
T0 = time.time()


def sites_bc():
    S = []
    ex = json.load(open(ROOT / 'data' / 'canada_extra.json', encoding='utf-8'))
    L = ex['carcass']['sites']
    last = max(s['last'] for s in L)
    for s in L:
        if s['last'] == last and s.get('lat') and s['st'] in ('grow', 'harvest'):
            S.append(('BC', 'farm', s['n'], s['co'], s['st'], s['lat'], s['lon'], 150))
    wb = json.load(open(ROOT / 'data' / 'canada_wellboats.json', encoding='utf-8'))
    for k, v in sorted(wb['stations'].items(), key=lambda x: -x[1]['calls']):
        if k.startswith('BC|') and v['calls'] >= 10:
            S.append(('BC', 'station', k[3:], '', '', v['pos'][0], v['pos'][1], 150))
    return S, {str(s[1]).upper() for s in wb['stops'] if s[0] == 'BC'}


NL_PLANTS = (('Harbour Breton (usine)', 47.477, -55.798), ('Hermitage (usine)', 47.558, -55.930), ("St. Alban's (usine)", 47.875, -55.841))


def sites_nl():
    """Terre-Neuve : sites marins de saumon atlantique, stations des escales, usines de la cote sud ; stations du N.-B."""
    S, known = [], set()
    try:
        at = json.load(open(ROOT / 'data' / 'canada_atl.json', encoding='utf-8'))
        for s in at['sites']:
            if s['prov'] == 'NL' and s.get('type') == 'marine' and 'Atlantic Salmon' in (s.get('species') or '') and s.get('lat'):
                S.append(('NL', 'farm', s['name'], s.get('group') or '', 'recent' if s.get('recent') else '', s['lat'], s['lon'], 365, D))
        wb = json.load(open(ROOT / 'data' / 'canada_wellboats.json', encoding='utf-8'))
        for k, v in sorted(wb['stations'].items(), key=lambda x: -x[1]['calls']):
            if k[:2] in ('NL', 'NB') and v['calls'] >= 20:
                S.append(('NL', 'station', k.replace('|', ' '), '', '', v['pos'][0], v['pos'][1], 365, D))
        for n, la, lo in NL_PLANTS:
            S.append(('NL', 'station', n, '', 'approx.', la, lo, 365, 2 * D))
        known = {str(s[1]).upper() for s in wb['stops'] if s[0] in ('NL', 'NB')}
    except Exception as e:  # noqa: BLE001
        print('ATTENTION Terre-Neuve : sites illisibles,', str(e)[:160])
    S.sort(key=lambda x: (x[1] != 'station', x[4] != 'recent'))     # stations, puis sites recents, puis le reste
    return S, known


def sites_gb():
    """Fermes ecossaises avec du poisson (releves de poux), Scottish Sea Farms d'abord, et usines d'abattage."""
    S = []
    try:
        sys.path.insert(0, str(ROOT / 'scripts'))
        from build_scotland_facilities import osgb_to_wgs84
        now = json.load(open(ROOT / 'data' / 'scotland_weekly.json', encoding='utf-8'))['now']
        xy = {}
        for f in ('ms_sea_lice_current.csv', 'ms_sea_lice_archive.csv'):
            p = ROOT / 'farming' / 'donnees_gb' / f
            if p.exists():
                for r in csv.DictReader(open(p, encoding='utf-8-sig')):
                    if r['Site No'] not in xy and r['Easting'] and r['Northing']:
                        try:
                            xy[r['Site No']] = osgb_to_wgs84(float(r['Easting']), float(r['Northing']))
                        except ValueError:
                            pass
        farms = [('GB', 'farm', s['name'], s['co'], f"{round(100 * s['bio'] / s['cap'])} % plein" if s.get('bio') and s.get('cap') else '',
                  round(xy[s['site']][0], 5), round(xy[s['site']][1], 5), 365 if s['co'] == 'Scottish Sea Farms' else 150)
                 for s in now if s['site'] in xy]
        fac = json.load(open(ROOT / 'data' / 'scotland_facilities.json', encoding='utf-8'))
        plants = [('GB', 'station', p['name'][:22], p['co'], '', p['lat'], p['lon'], 365) for p in fac.get('plants', [])
                  if p.get('lat') and p.get('co') and p['kind'].startswith('harvest')]
        S = [x for x in farms if x[3] == 'Scottish Sea Farms'] + plants + [x for x in farms if x[3] != 'Scottish Sea Farms']
        g = json.load(open(ROOT / 'data' / 'scotland_gfw.json', encoding='utf-8'))
        cyc = json.load(open(ROOT / 'data' / 'scotland_cycles.json', encoding='utf-8')).get('sites', {})
        have = {s['site'] for s in now}
        for site, d, *_ in g.get('cross', {}).get('end', []):          # fermes videes depuis juin : la fin de cycle est datee
            if d >= '2026-06-01' and site in xy and site not in have:
                have.add(site); c = cyc.get(site) if isinstance(cyc.get(site), dict) else {}
                S.append(('GB', 'farm', str(c.get('name') or site), str(c.get('co') or ''), f'fin {d}', round(xy[site][0], 5), round(xy[site][1], 5), 365))
        known = {str(x[0]).upper() for x in g['stops'] if x[1] >= '2025-01'}
        return S, known
    except Exception as e:  # noqa: BLE001  une source ecossaise manque : on garde la C.-B.
        print('ATTENTION Ecosse : sites illisibles,', str(e)[:160]); return S, set()


def names():
    """MMSI -> nom, d'apres ce que le depot a deja : escales GFW d'Ecosse et registres AIS."""
    M = {}
    try:
        for rows in json.load(open(ROOT / 'data' / 'scotland_gfw_raw.json', encoding='utf-8'))['months'].values():
            for r in rows:
                if r[0] and r[1]:
                    M[str(r[1])] = str(r[0]).upper().strip()
    except Exception as e:  # noqa: BLE001
        print('ATTENTION noms Ecosse :', str(e)[:100])
    for f in ('ais/vessels.json', 'ais_gb/vessels.json'):
        try:
            for k, v in json.load(open(ROOT / 'data' / f, encoding='utf-8'))['vessels'].items():
                if v.get('name'):
                    M.setdefault(str(k), str(v['name']).upper().strip())
        except Exception as e:  # noqa: BLE001
            print('ATTENTION noms', f, ':', str(e)[:100])
    return M


def lookup(mmsi):
    """Nom et type d'un MMSI par la recherche de navires GFW ; ('', '') si rien."""
    try:
        r = requests.get('https://gateway.api.globalfishingwatch.org/v3/vessels/search', headers=H, timeout=60,
                         params={'query': mmsi, 'datasets[0]': 'public-global-vessel-identity:latest', 'limit': 5})
        if not r.ok:
            return '', f'HTTP {r.status_code}'
        best = ('', '', '')
        for e in r.json().get('entries', []):
            typ = ','.join(sorted({str(t.get('name')) for t in ((e.get('combinedSourcesInfo') or [{}])[0].get('shiptypes') or []) if t.get('name')}))
            for si in e.get('selfReportedInfo') or []:
                if str(si.get('ssvid')) == str(mmsi) and si.get('shipname'):
                    t = str(si.get('transmissionDateTo') or '')
                    if t >= best[2]:
                        best = (str(si['shipname']).upper().strip(), typ, t)
        return best[0], best[1]
    except Exception as e:  # noqa: BLE001
        return '', str(e)[:60]


def rows_of(r):
    """Le rapport arrive en JSON direct ou dans un zip : on rend la liste des lignes."""
    ct = r.headers.get('content-type', '')
    if 'zip' in ct or r.content[:2] == b'PK':
        z = zipfile.ZipFile(io.BytesIO(r.content))
        n = next((x for x in z.namelist() if x.lower().endswith('.json')), None)
        j = json.loads(z.read(n)) if n else {}
    else:
        j = r.json()
    out = []

    def walk(o):
        if isinstance(o, dict):
            if 'hours' in o and ('mmsi' in o or 'shipName' in o or 'vesselId' in o or 'vessel_id' in o):
                out.append(o)
            else:
                for v in o.values():
                    walk(v)
        elif isinstance(o, list):
            for v in o:
                walk(v)
    walk(j)
    return out


def report(lat, lon, days, D=D):
    a = b - dt.timedelta(days=days)
    gj = {'type': 'FeatureCollection', 'features': [{'type': 'Feature', 'properties': {}, 'geometry': {'type': 'Polygon', 'coordinates': [[
        [lon - D * 1.5, lat - D], [lon + D * 1.5, lat - D], [lon + D * 1.5, lat + D], [lon - D * 1.5, lat + D], [lon - D * 1.5, lat - D]]]}}]}
    P = {'format': 'JSON', 'group-by': 'MMSI', 'temporal-resolution': 'DAILY', 'datasets[0]': 'public-global-presence:latest',
         'date-range': f'{a},{b}', 'spatial-aggregation': 'true'}
    for i in range(6):
        r = requests.post(B, headers=H, params=P, json={'geojson': gj}, timeout=300)
        if r.status_code == 429 or r.status_code >= 500:      # un rapport a la fois, ou delai depasse : on attend
            time.sleep(20 + 20 * i); continue
        if not r.ok:
            return None, f'HTTP {r.status_code} {r.text[:200]}'
        try:
            return rows_of(r), ''
        except Exception as e:  # noqa: BLE001
            return None, f'reponse illisible : {str(e)[:120]} | {r.content[:200]!r}'
    return None, f'HTTP {r.status_code} apres 6 essais {r.text[:150]}'


def main():
    if not tok:
        print('pas de cle GFW'); return
    OUT.mkdir(exist_ok=True)
    Sb, kb_ = sites_bc(); Sg, kg_ = sites_gb(); Sn, kn_ = sites_nl()
    known = {'BC': kb_, 'GB': kg_, 'NL': kn_}
    NM = names()
    g1 = [x for x in Sg if x[7] == 365]; g2 = [x for x in Sg if x[7] != 365]
    S = Sn + g1 + Sb + g2
    print(f'{len(Sn)} sites a Terre-Neuve et au N.-B., {len(Sg)} en Ecosse, {len(Sb)} en C.-B., jusqu\'au {b}')
    print('wellboats connus : Terre-Neuve', sorted(kn_), '| C.-B.', sorted(kb_), '| Ecosse', sorted(kg_))
    res, first = [], True
    for reg, kind, name, co, st, lat, lon, days, *bx in S:
        if time.time() - T0 > BUDGET:
            res.append({'reg': reg, 'kind': kind, 'name': name, 'co': co, 'err': 'non interroge (temps ecoule)'}); continue
        rows, err = report(lat, lon, days, *bx)
        if rows is None:
            print(f'ATTENTION {reg} {kind} {name} : {err}'); res.append({'reg': reg, 'kind': kind, 'name': name, 'co': co, 'err': err}); time.sleep(3); continue
        if first and rows:
            print('exemple de ligne :', json.dumps(rows[0], ensure_ascii=False)[:400]); first = False
        V = collections.defaultdict(lambda: {'hours': 0.0, 'days': set(), 'type': '', 'flag': ''})
        for x in rows:
            n = str(x.get('mmsi') or x.get('shipName') or '?').strip()          # le rapport rend le MMSI, pas le nom
            v = V[n]; v['hours'] += float(x.get('hours') or 0); v['days'].add(str(x.get('date'))[:10])
            v['type'] = x.get('vessel_type') or x.get('vesselType') or v['type']; v['flag'] = x.get('flag') or v['flag']
        boats = sorted(([n, round(v['hours'], 1), len(v['days']), v['type'], v['flag'], NM.get(n, '') in known[reg], sorted(v['days'])] for n, v in V.items()), key=lambda x: -x[1])
        kb = [x for x in boats if x[5]]
        print(f"{reg} {kind:7} {name[:22]:22} {(co or '')[:14]:14} {st:10} {days:3} j | navires {len(boats):3} | wellboats connus {len(kb)} : "
              + ', '.join(f'{NM.get(x[0], x[0])} {x[1]} h sur {x[2]} j' for x in kb) + ' | autres : ' + ', '.join(f'{NM.get(x[0], x[0])} {x[1]} h/{x[2]} j' for x in boats if not x[5])[:220])
        res.append({'reg': reg, 'kind': kind, 'name': name, 'co': co, 'st': st, 'lat': lat, 'lon': lon, 'days': days, 'boats': boats})
        time.sleep(2)
    # noms des MMSI inconnus les plus presents (recherche GFW), tant qu'il reste du temps
    tot = collections.Counter()
    for r in res:
        for x in r.get('boats', []):
            tot[(r['reg'], x[0])] += x[2]
    todo = [(reg, m) for (reg, m), n in tot.most_common() if m not in NM and m.isdigit() and n >= (25 if reg == 'GB' else 10)]
    todo = [x for x in todo if x[0] == 'NL'][:200] + [x for x in todo if x[0] == 'BC'][:150] + [x for x in todo if x[0] == 'GB'][:100]
    typ, done = {}, 0
    for reg, m in todo:
        if time.time() - T0 > BUDGET + 300:
            break
        nm, t = lookup(m); done += 1
        if nm:
            NM[m] = nm; typ[m] = t
        time.sleep(0.25)
    print(f'\nnoms cherches pour {done} MMSI sur {len(todo)}, trouves : {len(typ)}')
    for r in res:                       # les wellboats connus sont re-marques avec les noms trouves
        for x in r.get('boats', []):
            x[5] = NM.get(x[0], '') in known[r['reg']]
    # candidats : navires vus a la fois aux fermes et aux stations
    for reg in ('NL', 'BC', 'GB'):
        fa, hv, sn, nf = collections.Counter(), collections.Counter(), collections.Counter(), collections.Counter()
        for r in res:
            if r['reg'] == reg and 'boats' in r:
                for x in r['boats']:
                    if r['kind'] == 'farm':
                        fa[x[0]] += x[2]; nf[x[0]] += 1
                        if r['st'] == 'harvest' or str(r['st']).startswith('fin'):
                            hv[x[0]] += x[2]
                    else:
                        sn[x[0]] += x[2]
        print(f'\n{reg} : navires les plus presents (jours aux fermes / dont fermes en recolte ou videes / jours aux stations / nb de fermes)')
        for m, n in sorted(fa.items(), key=lambda x: -(x[1] + sn[x[0]]))[:45]:
            print(f"  {m} {NM.get(m, '?')[:24]:24} {typ.get(m, '')[:18]:18} fermes {n:4} recolte {hv[m]:4} stations {sn[m]:4} sur {nf[m]:3} fermes{' *connu' if NM.get(m, '') in known[reg] else ''}")
    for reg in ('NL', 'BC', 'GB'):
        ok = [r for r in res if r['reg'] == reg and 'boats' in r]
        farms = [r for r in ok if r['kind'] == 'farm']
        miss = sum(1 for r in res if r['reg'] == reg and 'boats' not in r)
        print(f"\nRESUME {reg} : {len(farms)} fermes interrogees ({miss} sites sans reponse) ; un navire quelconque vu a {sum(1 for r in farms if r['boats'])} ; "
              f"un wellboat connu vu a {sum(1 for r in farms if any(x[5] for x in r['boats']))}.")
        # jours-bateau de wellboats connus, par mois et par fermier : a comparer aux exportations et aux recoltes publiees
        for kind in ('farm', 'station'):
            mo = collections.defaultdict(collections.Counter)
            for r in ok:
                if r['kind'] == kind:
                    for x in r['boats']:
                        if x[5]:
                            for d in x[6]:
                                mo[r['co'] or '?'][d[:7]] += 1
            for co, c in sorted(mo.items()):
                print(f"  {reg} {kind} {co} : jours-bateau par mois", dict(sorted(c.items())))
    json.dump({'to': str(b), 'box_deg': D, 'names': NM, 'types': typ, 'known': {k: sorted(v) for k, v in known.items()}, 'sites': res}, open(OUT / 'gfw_presence.json', 'w', encoding='utf-8'), ensure_ascii=False)


if __name__ == '__main__':
    main()
