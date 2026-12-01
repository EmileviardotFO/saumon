#!/usr/bin/env python3
"""
data/scotland_facilities.json : installations a terre de la filiere saumon en Ecosse.

  - eclosion, smolts, pre-grossissement : registre des sites aquacoles du gouvernement ecossais
    (farming/donnees_gb/ms_site_details.csv, sites d'eau douce des eleveurs de saumon, coordonnees OSGB) ;
  - abattage et transformation : registre des etablissements agrees de Food Standards Scotland (CSV mensuel,
    section VIII « produits de la peche »), localises par leur code postal (postcodes.io).

    python3 scripts/build_scotland_facilities.py [--out chemin]
"""
import csv
import io
import json
import math
import os
import re
import sys
import time

import requests

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
GB = os.path.join(ROOT, 'farming', 'donnees_gb')
OUT = sys.argv[sys.argv.index('--out') + 1] if '--out' in sys.argv else os.path.join(ROOT, 'data', 'scotland_facilities.json')
FSS_PAGE = 'https://www.foodstandards.gov.scot/open-data-portal/approved-establishments-in-scotland'
H = {'User-Agent': 'Mozilla/5.0 (salmon-dashboard; github.com/EmileviardotFO/saumon)'}
CO = [('mowi', 'Mowi'), ('marine harvest', 'Mowi'), ('scottish sea farms', 'Scottish Sea Farms'), ('bakkafrost', 'Bakkafrost Scotland'),
      ('scottish salmon company', 'Bakkafrost Scotland'), ('cooke', 'Cooke'), ('loch duart', 'Loch Duart'), ('organic sea harvest', 'Organic Sea Harvest'),
      ('kames', 'Kames'), ('grieg', 'Scottish Sea Farms'), ('wester ross', 'Mowi')]
FISH = re.compile(r'(?i)salmon|seafarm|sea farm|mowi|bakkafrost|cooke|loch duart|kames|aquaculture|fish farm|harvest')


def co(x):
    x = (x or '').lower()
    for k, v in CO:
        if k in x:
            return v
    return None


def osgb_to_wgs84(E, N):
    a, b = 6377563.396, 6356256.909; F0 = 0.9996012717; lat0 = math.radians(49); lon0 = math.radians(-2); N0, E0 = -100000, 400000
    e2 = 1 - b * b / (a * a); n = (a - b) / (a + b); lat = lat0; M = 0
    while True:
        lat = (N - N0 - M) / (a * F0) + lat
        Ma = (1 + n + 5 / 4 * n ** 2 + 5 / 4 * n ** 3) * (lat - lat0); Mb = (3 * n + 3 * n ** 2 + 21 / 8 * n ** 3) * math.sin(lat - lat0) * math.cos(lat + lat0)
        Mc = (15 / 8 * n ** 2 + 15 / 8 * n ** 3) * math.sin(2 * (lat - lat0)) * math.cos(2 * (lat + lat0)); Md = 35 / 24 * n ** 3 * math.sin(3 * (lat - lat0)) * math.cos(3 * (lat + lat0))
        M = b * F0 * (Ma - Mb + Mc - Md)
        if abs(N - N0 - M) < 1e-5:
            break
    s = math.sin(lat); nu = a * F0 / math.sqrt(1 - e2 * s * s); rho = a * F0 * (1 - e2) / (1 - e2 * s * s) ** 1.5; eta2 = nu / rho - 1
    t = math.tan(lat); sec = 1 / math.cos(lat)
    VII = t / (2 * rho * nu); VIII = t / (24 * rho * nu ** 3) * (5 + 3 * t * t + eta2 - 9 * t * t * eta2); IX = t / (720 * rho * nu ** 5) * (61 + 90 * t * t + 45 * t ** 4)
    X = sec / nu; XI = sec / (6 * nu ** 3) * (nu / rho + 2 * t * t); XII = sec / (120 * nu ** 5) * (5 + 28 * t * t + 24 * t ** 4); XIIA = sec / (5040 * nu ** 7) * (61 + 662 * t * t + 1320 * t ** 4 + 720 * t ** 6)
    dE = E - E0
    la = lat - VII * dE ** 2 + VIII * dE ** 4 - IX * dE ** 6; lo = lon0 + X * dE - XI * dE ** 3 + XII * dE ** 5 - XIIA * dE ** 7
    x1 = nu / F0 * math.cos(la) * math.cos(lo); y1 = nu / F0 * math.cos(la) * math.sin(lo); z1 = (1 - e2) * nu / F0 * math.sin(la)
    tx, ty, tz = 446.448, -125.157, 542.060; sc = -20.4894e-6; rx, ry, rz = [math.radians(v / 3600) for v in (0.1502, 0.2470, 0.8421)]
    x2 = tx + (1 + sc) * x1 - rz * y1 + ry * z1; y2 = ty + rz * x1 + (1 + sc) * y1 - rx * z1; z2 = tz - ry * x1 + rx * y1 + (1 + sc) * z1
    a2, b2 = 6378137.0, 6356752.3142; e22 = 1 - b2 * b2 / (a2 * a2); p = math.hypot(x2, y2); phi = math.atan2(z2, p * (1 - e22))
    for _ in range(10):
        nu2 = a2 / math.sqrt(1 - e22 * math.sin(phi) ** 2); phi = math.atan2(z2 + e22 * nu2 * math.sin(phi), p)
    return round(math.degrees(phi), 5), round(math.degrees(math.atan2(y2, x2)), 5)


def freshwater():
    out = []
    for r in csv.DictReader(open(os.path.join(GB, 'ms_site_details.csv'), encoding='utf-8-sig')):
        if 'fresh' not in (r['Water Type'] or '').lower() or 'salmon' not in (r['Species'] or '').lower():
            continue
        c = co(r['Operator'])
        if not c:
            continue
        try:
            la, lo = osgb_to_wgs84(float(r['Easting']), float(r['Northing']))
        except (TypeError, ValueError):
            continue
        nm = r['Site Name']
        kind = 'hatchery' if re.search(r'(?i)hatch|incubat|egg|first feed|broodstock', nm) else 'smolt unit' if re.search(r'(?i)smolt|ongrow|on-grow|fry|parr|tank|recirc|RAS', nm) else 'freshwater loch'
        out.append({'name': nm, 'co': c, 'kind': kind, 'active': r['Producing in Last 3 Years'], 'lat': la, 'lon': lo, 'src': 'site register'})
    return out


def plants():
    r = requests.get(FSS_PAGE, headers=H, timeout=60)
    links = re.findall(r'href="([^"]+Approved%20Establishments%20in%20Scotland\.csv)"', r.text) or re.findall(r'href="([^"]+\.csv)"', r.text)
    if not links:
        raise RuntimeError('pas de lien CSV sur la page FSS')
    u = links[0] if links[0].startswith('http') else 'https://www.foodstandards.gov.scot' + links[0]
    txt = requests.get(u, headers=H, timeout=120).content.decode('utf-8-sig', 'replace')
    lines = txt.splitlines()
    k = next(i for i, l in enumerate(lines) if 'Approval Number' in l)
    rows = list(csv.DictReader(io.StringIO('\n'.join(lines[k:]))))
    keep = []
    for x in rows:
        sec8 = ' '.join(v for kk, v in x.items() if kk and 'Fishery' in kk and v)
        allact = x.get('All Activities Approved') or ''
        if not sec8 and 'Fishery' not in allact:
            continue
        txtall = ' '.join(str(v) for v in x.values() if v)
        c = co(txtall)
        if not c and not re.search(r'(?i)salmon', txtall):
            continue
        keep.append({'approval': x.get('Approval Number'), 'name': x.get('Trading Name'), 'co': c,
                     'address': ', '.join(v for v in (x.get('Address 1'), x.get('Address 2'), x.get('Address 3'), x.get('Address 4')) if v),
                     'postcode': (x.get('Post Code') or '').strip().upper(), 'activities': (sec8 or allact)[:300], 'species': x.get('Species'), 'authority': x.get('Geographic Local Authority')})
    pcs = sorted({p['postcode'] for p in keep if p['postcode']})
    geo = {}
    for i in range(0, len(pcs), 90):
        rr = requests.post('https://api.postcodes.io/postcodes', json={'postcodes': pcs[i:i + 90]}, headers=H, timeout=60)
        for res in rr.json().get('result', []):
            if res.get('result'):
                geo[res['query'].upper()] = (res['result']['latitude'], res['result']['longitude'])
        time.sleep(0.5)
    for p in keep:
        g = geo.get(p['postcode'])
        p['lat'], p['lon'] = (g if g else (None, None))
        a = p['activities'].lower()
        p['kind'] = 'harvest / primary processing' if 'ffpp' in a or 'fresh fishery' in a else 'processing' if 'pp' in a or 'processing' in a else 'fishery products'
        p['src'] = 'FSS approved establishments, ' + u.split('/files/')[1][:7]
    return keep


def main():
    fw = freshwater()
    try:
        pl = plants()
    except Exception as e:  # noqa: BLE001
        print('FSS indisponible :', repr(e)[:200])
        pl = []
        if os.path.exists(OUT):
            pl = json.load(open(OUT)).get('plants', [])
    out = {'meta': {'built': time.strftime('%Y-%m-%d'), 'sources': ['Scottish Government aquaculture site register (freshwater sites)', 'Food Standards Scotland approved establishments (fishery products), located by postcode']},
           'freshwater': fw, 'plants': pl}
    json.dump(out, open(OUT, 'w'), indent=0, ensure_ascii=False)
    print('Ecrit', OUT, len(fw), 'sites d eau douce,', len(pl), 'etablissements')
    for p in pl:
        print('  ', p['co'], '|', p['name'], '|', p['address'][:60], p['postcode'], '|', p['kind'], '|', p['lat'], p['lon'], '|', p['activities'][:90])


if __name__ == '__main__':
    main()
