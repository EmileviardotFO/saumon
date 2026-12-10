"""Sonde : toutes les escales depuis 2023 de chaque wellboat du Canada (Terre-Neuve, Nouveau-Brunswick,
Colombie-Britannique), d'apres Global Fishing Watch (escales « port visits », demandees bateau par bateau), pour
trouver les ports que la liste de sites ne contient pas : points de chargement des smolts (ecloseries), usines
d'abattage (ex. Bay de Verde pour Cermaq), ports d'attache.

Lit   la liste BOATS ci-dessous (noms et MMSI publics).
Ecrit sonde_out/carrier_ports.json : par bateau, la liste des escales [debut, fin, lat, lon, mouillage, heures] ;
      et, dans le journal, les mouillages par bateau et par annee.
Rien n'est publie. Cle GFW : secrets S_GGLOBALFISHING_KEY ou S_GFW_TOKEN.

    workflow « Sonde ponctuelle », script : probe_gfw_carrier_ports.py
"""
import collections
import json
import os
import pathlib
import time

import requests

OUT = pathlib.Path(__file__).resolve().parent.parent.parent / 'sonde_out'
B = 'https://gateway.api.globalfishingwatch.org/v3'
tok = next((os.environ[k].strip() for k in ('S_GGLOBALFISHING_KEY', 'GGLOBALFISHING_KEY', 'S_GFW_TOKEN', 'GFW_TOKEN') if os.environ.get(k)), None)
H = {'Authorization': f'Bearer {tok}'}
BOATS = [  # Terre-Neuve et Nouveau-Brunswick
    ('INTER VIKING', '259385000'), ('RONJA', '316018751'), ('RONJA CARRIER', '316001828'), ('OCEANPROVIDER1', '316002518'),
    ('COLBY PERCE', '316013660'), ('ROY KRISTIAN', '316008770'), ('NORCON TRITON', '316035264'), ('RONJA CHALLENGER', '258085000'),
    ('AJAX VIKING', '235108967'), ('ACORN', '235108966'), ('ISAAC MCKINNON', '257715000'), ('AQUA LEADER', '316005705'),
    ('AQUA MENIGU', '316060272'), ('NORTHERN HARVESTER', '316024671'), ('GRAND RETRIEVER', '316001962'), ('AQUA JEWEL', '316021294'),
    # Colombie-Britannique
    ('AQUA TROMOY', '316015660'), ('RONJA ISLANDER', '316015480'), ('AMARISSA JOYE', '316028366'), ('ORCA CHIEF', '316002500'),
    ('AQUA SERVICE', '316047053'), ('MOWI 16', '316042489')]
A, Z = '2023-01-01', time.strftime('%Y-%m-%d')


def ids_of(mmsi):
    r = requests.get(B + '/vessels/search', headers=H, timeout=60, params={'query': mmsi, 'datasets[0]': 'public-global-vessel-identity:latest', 'limit': 10})
    if not r.ok:
        return [], f'HTTP {r.status_code} {r.text[:150]}'
    ids = []
    for e in r.json().get('entries', []):
        for s in e.get('selfReportedInfo') or []:
            if str(s.get('ssvid')) == mmsi and s.get('id') and s['id'] not in ids:
                ids.append(s['id'])
    return ids, ''


def events(ids):
    """Escales de ces identifiants ; essaie le corps POST puis les parametres GET."""
    rows, off, mode, err = [], 0, 'post', ''
    while True:
        if mode == 'post':
            r = requests.post(B + '/events', headers=H, params={'limit': 500, 'offset': off}, timeout=180,
                              json={'datasets': ['public-global-port-visits-events:latest'], 'startDate': A, 'endDate': Z, 'vessels': ids})
        else:
            p = {'datasets[0]': 'public-global-port-visits-events:latest', 'start-date': A, 'end-date': Z, 'limit': 500, 'offset': off}
            p.update({f'vessels[{i}]': v for i, v in enumerate(ids)})
            r = requests.get(B + '/events', headers=H, params=p, timeout=180)
        if not r.ok:
            err = f'{mode} HTTP {r.status_code} {r.text[:200]}'
            if mode == 'post' and off == 0:
                mode = 'get'; continue
            return rows, err
        j = r.json()
        for e in j.get('entries', []):
            pv = e.get('port_visit') or {}; p = e.get('position') or {}
            an = pv.get('intermediateAnchorage') or pv.get('startAnchorage') or {}
            rows.append([e.get('start', '')[:16], e.get('end', '')[:16], round(p.get('lat', 0), 4), round(p.get('lon', 0), 4),
                         str(an.get('name') or ''), str(an.get('flag') or ''), round(pv.get('durationHrs') or 0, 1)])
        if not j.get('entries') or not j.get('nextOffset'):
            return rows, ''
        off = j['nextOffset']; time.sleep(0.3)


def main():
    if not tok:
        print('pas de cle GFW'); return
    OUT.mkdir(exist_ok=True)
    res = {}
    for name, mmsi in BOATS:
        ids, err = ids_of(mmsi)
        if not ids:
            print(f'ATTENTION {name} : pas d\'identifiant ({err})'); continue
        rows, err = events(ids)
        rows.sort(); res[name] = {'mmsi': mmsi, 'ids': ids, 'stops': rows, 'err': err}
        by = collections.defaultdict(lambda: collections.Counter())
        pos = {}
        for s, e, la, lo, an, fl, h in rows:
            k = an or f'{la:.2f},{lo:.2f}'
            by[k][s[:4]] += 1; pos.setdefault(k, (la, lo, fl))
        print(f"\n{name} ({mmsi}) : {len(rows)} escales{' | ERREUR ' + err if err else ''}")
        for k, c in sorted(by.items(), key=lambda x: -sum(x[1].values()))[:28]:
            print(f"   {k[:30]:30} {pos[k][2]:3} {pos[k][0]:8.3f} {pos[k][1]:9.3f}  " + '  '.join(f'{y}:{c[y]:3}' for y in ('2023', '2024', '2025', '2026')))
        time.sleep(0.5)
    json.dump(res, open(OUT / 'carrier_ports.json', 'w', encoding='utf-8'), ensure_ascii=False, separators=(',', ':'))


if __name__ == '__main__':
    main()
