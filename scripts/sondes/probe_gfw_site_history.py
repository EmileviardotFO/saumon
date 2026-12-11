"""Sonde : historique depuis 2023 des passages de navires a chaque ferme et chaque usine (Global Fishing Watch, jeu
« presence », AIS satellite et terrestre), pour definir l'usage de chaque wellboat (duree des arrets, enchainement
ferme -> usine) et caler les passages sur les recoltes publiees.

Repli de probe_gfw_tracks.py : la trace detaillee par bateau (sans agregation spatiale) est refusee par GFW
(« temporarily unavailable »). Ici, un petit carre autour de chaque site, agregation spatiale, group-by MMSI :
la forme de demande qui a marche dans probe_gfw_presence_sites.py.

Lit   les sites de probe_gfw_presence_sites.py (Terre-Neuve et N.-B., Ecosse, C.-B.) ; Feroe : data/faroe.json
      (fermes) et data/faroe_wellboats.json (stations d'abattage : position moyenne des escales).
Ecrit sonde_out/sites_<zone>_<part>.json.gz : par site, les lignes [MMSI, date ou heure, heures de presence],
      avec les noms des navires ; et un resume dans le journal.
Rien n'est publie. Cle GFW : secrets S_GGLOBALFISHING_KEY ou S_GFW_TOKEN.

Zone « ports » : ports des wellboats et usines du Canada (data/canada_facilities_manual.json), carre double,
pour voir aussi les bateaux qui restent a quai a cote de l'usine. Zone « grid » : quadrillage de la cote sud de
Terre-Neuve (mailles de 0,2 x 0,3 degre, pas journalier), pour trouver les mouillages qui ne sont ni un port ni
une usine : la ou un bateau passe ses heures sans que le lieu soit dans nos listes.

Pas de temps : horaire si GFW l'accepte (teste au debut, message complet dans le journal), sinon journalier.
Un rapport par site et par tranche de 366 jours au plus (2023, 2024, 2025, 2026). Une zone peut etre coupee en
parts (variables SITE_ZONE et SITE_PART « k/n ») pour tenir dans l'heure d'un job. Arret propre apres BUDGET.
"""
import collections
import datetime as dt
import gzip
import json
import os
import pathlib
import sys
import time

import requests

HERE = pathlib.Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))
import probe_gfw_presence_sites as P   # noqa: E402  (sites, noms, lecture des rapports)

ROOT = HERE.parent.parent
OUT = ROOT / 'sonde_out'
B = 'https://gateway.api.globalfishingwatch.org/v3/4wings/report'
START, END = dt.date(2023, 1, 1), dt.date.today() - dt.timedelta(days=5)
BUDGET = 52 * 60
T0 = time.time()
# Glyvrar : quai de l'usine Bakkafrost (l'ancien point, 62.092 / -6.74, etait le port de Toftir, 4 km au sud : livraisons manquees)
# Bakkafrost abat a Glyvrar et a Vagur (Suduroy) ; Kollafjordur et Klaksvik sont d'anciens abattoirs, gardes pour verifier.
# Suduroy elargi : tout le port de Vagur et Tvoroyri (Trongisvagsfjordur), ou peuvent decharger les fermes de Hov, Hvalba et Tvoroyri.
FO_PLANTS = (('Glyvrar (usine Bakkafrost)', 62.133, -6.722), ('Toftir / Runavik (port)', 62.092, -6.74),
             ('Vagur (usine)', 61.472, -6.807), ('Vagur (port, est)', 61.475, -6.79), ('Tvoroyri (port)', 61.556, -6.81),
             ('Kollafjordur (ancien abattoir)', 62.115, -6.905), ('Klaksvik (ancien abattoir)', 62.228, -6.585))


def sites_fo():
    S = []
    try:
        for s in json.load(open(ROOT / 'data' / 'faroe.json', encoding='utf-8'))['sites']:
            if s.get('lat'):
                S.append(('FO', 'farm', s['name'], s.get('op') or '', '', s['lat'], s['lon'], 0, P.D))
    except Exception as e:  # noqa: BLE001
        print('ATTENTION Feroe : fermes illisibles,', str(e)[:120])
    S = [('FO', 'station', n, '', 'approx.', la, lo, 0, 2 * P.D) for n, la, lo in FO_PLANTS] + S
    return S


def sites_ports():
    """Ports des wellboats et usines du Canada, du fichier tenu a la main ; un seul point par position."""
    S, seen = [], set()
    try:
        M = json.load(open(ROOT / 'data' / 'canada_facilities_manual.json', encoding='utf-8'))
        for kind, L in (('port', M.get('ports', [])), ('station', M.get('plants', []))):
            for x in L:
                key = (round(x['lat'], 2), round(x['lon'], 2))
                if key in seen:
                    continue
                seen.add(key)
                nm = x['name'] if kind == 'port' else f"{x['town']} (usine {x.get('ref', '')})"
                S.append((x.get('prov', ''), kind, nm, x.get('co', ''), 'approx.', x['lat'], x['lon'], 0, 2 * P.D))
    except Exception as e:  # noqa: BLE001
        print('ATTENTION ports : fichier illisible,', str(e)[:120])
    return S


def sites_gbplants():
    """Ecosse : usines et stations d'abattage absentes de la liste des agrements (fichier tenu a la main)."""
    S = []
    try:
        M = json.load(open(ROOT / 'data' / 'scotland_facilities_manual.json', encoding='utf-8'))
        for x in M.get('plants', []):
            S.append(('GB', 'station', x['name'], x.get('co', ''), 'approx.', x['lat'], x['lon'], 0, 2 * P.D))
    except Exception as e:  # noqa: BLE001
        print('ATTENTION Ecosse : fichier des usines illisible,', str(e)[:120])
    return S


def sites_grid():
    """Quadrillage de la cote sud de Terre-Neuve (baie d'Espoir, baie de Fortune, baie de Plaisance)."""
    S, d = [], 0.1
    for i in range(6):
        for j in range(14):
            la, lo = round(46.9 + 0.2 * i, 2), round(-57.65 + 0.3 * j, 2)
            S.append(('NL', 'grid', f'{la:.1f}N {-lo:.2f}W', '', '', la, lo, 0, d))
    return S


def site_list(zone):
    if zone == 'nl':
        S, _ = P.sites_nl()
    elif zone == 'gb':
        S, _ = P.sites_gb()
        S = [x for x in S if x[1] == 'station'] + [x for x in S if x[1] != 'station']        # usines d'abord
    elif zone == 'bc':
        S, _ = P.sites_bc()
        S = [x + (P.D,) for x in S]
    elif zone == 'fo':
        S = sites_fo()
    elif zone == 'ports':
        S = sites_ports()
    elif zone == 'grid':
        S = sites_grid()
    elif zone == 'gbplants':
        S = sites_gbplants()
    elif zone == 'foplants':
        S = [x for x in sites_fo() if x[1] == 'station']
    else:
        raise SystemExit(f'zone inconnue : {zone}')
    return [tuple(x) + (P.D,) if len(x) == 8 else tuple(x) for x in S]


def report(lat, lon, a, b, res, d):
    gj = {'type': 'FeatureCollection', 'features': [{'type': 'Feature', 'properties': {}, 'geometry': {'type': 'Polygon', 'coordinates': [[
        [lon - d * 1.5, lat - d], [lon + d * 1.5, lat - d], [lon + d * 1.5, lat + d], [lon - d * 1.5, lat + d], [lon - d * 1.5, lat - d]]]}}]}
    prm = {'format': 'JSON', 'group-by': 'MMSI', 'temporal-resolution': res, 'datasets[0]': 'public-global-presence:latest',
           'date-range': f'{a},{b}', 'spatial-aggregation': 'true'}
    for i in range(6):
        try:
            r = requests.post(B, headers=P.H, params=prm, json={'geojson': gj}, timeout=200)
        except requests.exceptions.RequestException as e:
            time.sleep(10); err = str(e)[:200]; continue
        if r.status_code == 429 or r.status_code >= 500:
            time.sleep(20 + 20 * i); err = f'HTTP {r.status_code}'; continue
        if not r.ok:
            return None, f'HTTP {r.status_code} {r.text[:600]}'
        try:
            return P.rows_of(r), ''
        except Exception as e:  # noqa: BLE001
            return None, f'reponse illisible : {str(e)[:120]}'
    return None, err


def years():
    out, y = [], START.year
    while dt.date(y, 1, 1) <= END:
        out.append((dt.date(y, 1, 1), min(dt.date(y, 12, 31), END))); y += 1
    return out


def main():
    if not P.tok:
        print('pas de cle GFW'); return
    zone = os.environ.get('SITE_ZONE', 'nl'); k, n = (int(x) for x in os.environ.get('SITE_PART', '1/1').split('/'))
    S = site_list(zone)
    S = [s for i, s in enumerate(S) if i % n == k - 1]
    OUT.mkdir(exist_ok=True)
    print(f'zone {zone} part {k}/{n} : {len(S)} sites, du {START} au {END}')
    # pas horaire accepte ? essai sur le premier site, une semaine
    res = 'DAILY' if zone == 'grid' else 'HOURLY'
    rows, err = report(S[0][5], S[0][6], END - dt.timedelta(days=7), END, res, S[0][8])
    if rows is None and res == 'HOURLY':
        print('pas horaire refuse :', err); res = 'DAILY'
        rows, err = report(S[0][5], S[0][6], END - dt.timedelta(days=7), END, 'DAILY', S[0][8])
        if rows is None:
            print('pas journalier refuse aussi :', err)
    print('pas de temps retenu :', res, '| exemple :', json.dumps(rows[0], ensure_ascii=False)[:300] if rows else '(aucune ligne)')
    out, done = [], 0
    for reg, kind, name, co, st, lat, lon, _, d in S:
        if time.time() - T0 > BUDGET:
            out.append({'reg': reg, 'kind': kind, 'name': name, 'co': co, 'err': 'non interroge (temps ecoule)'}); continue
        L, errs = [], []
        for a, b in years():
            rows, err = report(lat, lon, a, b, res, d)
            if rows is None:
                errs.append(f'{a.year}: {err[:300]}')
            else:
                for x in rows:
                    L.append([str(x.get('mmsi') or x.get('shipName') or '?'), str(x.get('date'))[:13], round(float(x.get('hours') or 0), 2)])
            time.sleep(1)
        done += 1
        nb = collections.Counter(r[0] for r in L)
        print(f"{kind:7} {name[:26]:26} {(co or '')[:16]:16} lignes {len(L):6} navires {len(nb):3}" + (f" | ERREURS {'; '.join(errs)[:400]}" if errs else ''))
        out.append({'reg': reg, 'kind': kind, 'name': name, 'co': co, 'st': st, 'lat': lat, 'lon': lon, 'box': d, 'rows': L, 'errs': errs})
    NM = P.names()
    tot = collections.Counter()
    for s in out:
        for r in s.get('rows', []):
            tot[r[0]] += 1
    todo = [m for m, c in tot.most_common() if m not in NM and m.isdigit() and c >= 20][:150]
    for m in todo:
        if time.time() - T0 > BUDGET + 360:
            break
        nm, _ = P.lookup(m)
        if nm:
            NM[m] = nm
        time.sleep(0.25)
    f = OUT / f'sites_{zone}_{k}of{n}.json.gz'
    with gzip.open(f, 'wt', encoding='utf-8') as fh:
        json.dump({'zone': zone, 'part': f'{k}/{n}', 'res': res, 'from': str(START), 'to': str(END), 'fields': ['mmsi', 'date', 'hours'],
                   'names': {m: NM[m] for m in tot if m in NM}, 'sites': out}, fh, separators=(',', ':'))
    print(f'{done} sites interroges sur {len(S)} ; ecrit {f.name} en {round((time.time() - T0) / 60)} min')


if __name__ == '__main__':
    main()
