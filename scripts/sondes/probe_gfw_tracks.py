"""Sonde : trace horaire de chaque wellboat depuis 2023 (Global Fishing Watch, jeu « presence », AIS satellite et
terrestre), bateau par bateau et zone par zone, pour definir l'usage de chaque bateau (abattage, traitement,
smolts) et dater ses rotations ferme -> usine.

Lit   la liste des bateaux ci-dessous (FLEET : nom et MMSI publics, releves dans les sondes precedentes).
Ecrit sonde_out/tracks_<zone>.json.gz : pour chaque bateau, ses identifiants GFW et ses heures de presence
      [AAAA-MM-JJTHH, lat, lon] (cellules de 0,01 degre, une position par heure au plus) ; et un resume dans le journal.
Rien n'est publie. Cle GFW : secrets S_GGLOBALFISHING_KEY ou S_GFW_TOKEN.

Methode : recherche des identifiants GFW du bateau (par MMSI, sinon par nom), puis un rapport 4Wings par bateau
et par semestre (366 jours au plus par rapport), group-by VESSEL_ID, sans agregation spatiale, pas horaire.
Si un semestre depasse le delai (524), il est redemande par trimestre ; si le pas horaire est refuse, pas journalier.
Arret propre apres BUDGET secondes : les bateaux non traites sont listes dans le journal.

Un lancement par zone (le workflow « Sonde ponctuelle » prend un nom de script) :
    probe_gfw_tracks_nl.py   Terre-Neuve et Nouveau-Brunswick
    probe_gfw_tracks_gb.py   Ecosse, wellboats d'abattage (1re moitie de la liste)
    probe_gfw_tracks_gb2.py  Ecosse, le reste de la liste
    probe_gfw_tracks_bc.py   Colombie-Britannique
    probe_gfw_tracks_fo.py   Feroe
    probe_gfw_tracks_cl.py   Chili, les 16 bateaux les plus actifs
"""
import datetime as dt
import gzip
import io
import json
import os
import pathlib
import time
import zipfile

import requests

ROOT = pathlib.Path(__file__).resolve().parent.parent.parent
OUT = ROOT / 'sonde_out'
B = 'https://gateway.api.globalfishingwatch.org/v3'
tok = next((os.environ[k].strip() for k in ('S_GGLOBALFISHING_KEY', 'GGLOBALFISHING_KEY', 'S_GFW_TOKEN', 'GFW_TOKEN') if os.environ.get(k)), None)
H = {'Authorization': f'Bearer {tok}', 'Content-Type': 'application/json'}
START = dt.date(2023, 1, 1)
END = dt.date.today() - dt.timedelta(days=5)          # le jeu s'arrete 96 heures avant aujourd'hui
BUDGET = 52 * 60

# zone -> (polygone lon/lat, bateaux (nom, MMSI ou None))
BOX = {'nl': (-68.5, 43.5, -52.0, 49.8), 'gb': (-8.5, 55.0, -0.5, 61.0), 'bc': (-130.5, 48.0, -122.5, 53.0),
       'fo': (-8.0, 61.2, -6.0, 62.6), 'cl': (-76.5, -55.5, -69.5, -40.5)}
FLEET = {
    'nl': [('INTER VIKING', '259385000'), ('RONJA', '316018751'), ('AQUA LEADER', '316005705'), ('OCEANPROVIDER1', '316002518'),
           ('RONJA CARRIER', '316001828'), ('NORCON TRITON', '316035264'), ('ROY KRISTIAN', '316008770'), ('COLBY PERCE', '316013660'),
           ('AQUA MENIGU', '316060272'), ('AQUA ENDEAVOUR 1', '316005264'), ('AQUA PLAMU', '316057266'), ('AQUA JEWEL', '316021294'),
           ('MULTI QUALITY', '316015840'), ('MULTI VISION', '316052045')],
    'gb': [('INTER BARENTS', '257055610'), ('RONJA CHRISTOPHER', '257125430'), ('INTER CALEDONIA', '258211000'), ('RONJA SUPPORTER', '258187000'),
           ('TERNESKJAER', '258015890'), ('RONJA COMMANDER', '258118000'), ('AQUA SOLUNDOY', '257624000'), ('AQUA STANG', '235098669'),
           ('RONJA CHALLENGER', '258085000'), ('RONJAFISK', '257508000'), ('AQUA VIKNES', '235082944'), ('MIGDALE', '259662000'),
           ('RONJA STAR', '259170000'), ('INTER SCOTIA', '257294000'), ('INTER ALBA', '259226000'), ('RONJA SKYE', '257648000')],
    'gb2': [('RONJA KVALOEY', '257069640'), ('AQUA HARVESTER', '235114546'), ('HORDAFOR III', '258044000'), ('RONJA SUPERIOR', '258571000'),
            ('BAKKANES', '231863000'), ('AQUA STAR', '235100108'), ('AQUA TRANSPORTER', '259605000'), ('AQUA VIKING', '257982700'),
            ('MARSALI', '257580000'), ('NJORD PIONER', '257930000'), ('KALLISTA HELEN', '232032780'), ('MOWI STORR', '232058095'),
            ('AQUA REFLEX', '232008557'), ('AQUA MIST', '257090850')],
    'bc': [('AQUA TROMOY', '316015660'), ('RONJA ISLANDER', '316015480'), ('AMARISSA JOYE', '316028366'), ('ORCA CHIEF', '316002500'),
           ('AQUA SERVICE', '316047053'), ('MOWI 16', '316042489')],
    'fo': [('HANS A BAKKA', None), ('BAKKANES', '231863000'), ('VESTHAV', None), ('STIGABRUGV', None), ('ROLAND', None)],
    'cl': [('ORCA YAGAN', '725001221'), ('GRIP ARCTIC', '725003401'), ('SEIFJORD', '725014700'), ('PATAGON XI', '725004379'),
           ('ORCA ONA', '725004350'), ('ORCA CHONO', '725000926'), ('GRIP EXPLORER', '725004293'), ('RIO DULCE III', '725001031'),
           ('PATAGON V', '725002730'), ('RONIA PIONEER', '725002634'), ('PATAGON 7', '725000949'), ('PATAGON VIII', '725001437'),
           ('LOKI', '725004340'), ('PATAGON VI', '725003970'), ('SEIFYR', '725000879'), ('GRIP POLAR', '725003754')],
}
T0 = time.time()


def ids_of(name, mmsi):
    """Identifiants GFW d'un bateau : toutes les identites dont le MMSI (ou, a defaut, le nom) correspond."""
    q = mmsi or name
    try:
        r = requests.get(B + '/vessels/search', headers=H, timeout=60,
                         params={'query': q, 'datasets[0]': 'public-global-vessel-identity:latest', 'limit': 10})
        if not r.ok:
            return [], f'HTTP {r.status_code} {r.text[:120]}'
        ids, seen = [], []
        for e in r.json().get('entries', []):
            for si in e.get('selfReportedInfo') or []:
                seen.append((si.get('ssvid'), si.get('shipname')))
                ok = str(si.get('ssvid')) == str(mmsi) if mmsi else str(si.get('shipname') or '').upper().strip() == name
                if ok and si.get('id') and si['id'] not in ids:
                    ids.append(si['id'])
        return ids, '' if ids else f'aucune identite (vu : {seen[:4]})'
    except Exception as e:  # noqa: BLE001
        return [], str(e)[:120]


def rows_of(content):
    if content[:2] == b'PK':
        z = zipfile.ZipFile(io.BytesIO(content))
        n = next((x for x in z.namelist() if x.lower().endswith('.json')), None)
        j = json.loads(z.read(n)) if n else {}
    else:
        j = json.loads(content)
    out = []

    def walk(o):
        if isinstance(o, dict):
            if 'hours' in o and 'lat' in o and 'lon' in o:
                out.append(o)
            else:
                for v in o.values():
                    walk(v)
        elif isinstance(o, list):
            for v in o:
                walk(v)
    walk(j)
    return out


def report(ids, a, b, zone, res='HOURLY'):
    """Un rapport de presence pour ces identifiants entre a et b ; (lignes, erreur, a redecouper)."""
    x0, y0, x1, y1 = BOX[zone]
    gj = {'type': 'FeatureCollection', 'features': [{'type': 'Feature', 'properties': {}, 'geometry': {'type': 'Polygon',
          'coordinates': [[[x0, y0], [x1, y0], [x1, y1], [x0, y1], [x0, y0]]]}}]}
    P = {'format': 'JSON', 'group-by': 'VESSEL_ID', 'temporal-resolution': res, 'spatial-resolution': 'HIGH',
         'datasets[0]': 'public-global-presence:latest', 'date-range': f'{a},{b}', 'spatial-aggregation': 'false',
         'filters[0]': 'vessel_id in (' + ','.join(f"'{i}'" for i in ids) + ')'}
    for i in range(5):
        try:
            r = requests.post(B + '/4wings/report', headers=H, params=P, json={'geojson': gj}, timeout=200)
        except requests.exceptions.Timeout:
            return None, 'delai client', True
        if r.status_code == 429:
            time.sleep(15 + 15 * i); continue
        if r.status_code in (502, 503, 504, 524):
            return None, f'HTTP {r.status_code}', True
        if not r.ok:
            return None, f'HTTP {r.status_code} {r.text[:220]}', False
        try:
            return rows_of(r.content), '', False
        except Exception as e:  # noqa: BLE001
            return None, f'reponse illisible {str(e)[:80]}', False
    return None, 'HTTP 429 persistant', False


def chunks(a, b, months):
    out, s = [], a
    while s <= b:
        m = s.month - 1 + months
        e = min(dt.date(s.year + m // 12, m % 12 + 1, 1) - dt.timedelta(days=1), b)
        out.append((s, e)); s = e + dt.timedelta(days=1)
    return out


def main(zone):
    if not tok:
        print('pas de cle GFW'); return
    OUT.mkdir(exist_ok=True)
    fleet = FLEET[zone]; base = zone.rstrip('2')
    print(f'zone {zone} : {len(fleet)} bateaux, du {START} au {END}')
    res, todo = {}, list(fleet)
    for name, mmsi in fleet:
        if time.time() - T0 > BUDGET:
            break
        todo.remove((name, mmsi))
        ids, err = ids_of(name, mmsi)
        if not ids:
            print(f'ATTENTION {name} {mmsi} : {err}'); res[name] = {'mmsi': mmsi, 'err': err}; continue
        pts, errs, mode = [], [], 'HOURLY'
        for a, b in chunks(START, END, 6):
            if time.time() - T0 > BUDGET:
                errs.append(f'{a}: non interroge (temps)'); continue
            rows, err, split = report(ids, a, b, base, mode)
            if rows is None and 'temporal' in err.lower() and mode == 'HOURLY':
                mode = 'DAILY'; rows, err, split = report(ids, a, b, base, mode)
            if rows is None and split:
                rows = []
                for a2, b2 in chunks(a, b, 3):
                    r2, e2, _ = report(ids, a2, b2, base, mode)
                    if r2 is None:
                        errs.append(f'{a2}: {e2}')
                    else:
                        rows += r2
                    time.sleep(1)
            elif rows is None:
                errs.append(f'{a}: {err}'); time.sleep(1); continue
            for x in rows:
                d = str(x.get('date') or '')
                pts.append([d[:13], round(float(x['lat']), 3), round(float(x['lon']), 3), round(float(x.get('hours') or 0), 2)])
            time.sleep(1)
        pts.sort()
        days = sorted({p[0][:10] for p in pts})
        res[name] = {'mmsi': mmsi, 'ids': ids, 'mode': mode, 'n': len(pts), 'pts': pts, 'errs': errs}
        print(f"{name:20} {str(mmsi):10} ids {len(ids)} | {mode} | {len(pts):6} positions sur {len(days):4} jours"
              f" ({days[0] if days else '-'} -> {days[-1] if days else '-'}){' | ERREURS ' + '; '.join(errs[:3]) if errs else ''}")
    if todo:
        print('ATTENTION non traites (temps ecoule) :', [n for n, _ in todo])
    with gzip.open(OUT / f'tracks_{zone}.json.gz', 'wt', encoding='utf-8') as f:
        json.dump({'zone': zone, 'from': str(START), 'to': str(END), 'box': BOX[base], 'fields': ['hour', 'lat', 'lon', 'hours'], 'boats': res},
                  f, separators=(',', ':'))
    print(f'ecrit sonde_out/tracks_{zone}.json.gz en {round((time.time() - T0) / 60)} min')


if __name__ == '__main__':
    main(os.environ.get('TRACK_ZONE', 'nl'))
