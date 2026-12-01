#!/usr/bin/env python3
"""
data/scotland_wellboats.json : passages de bateaux aux fermes ecossaises, d'apres les positions AIS collectees
par scripts/collect_ais.py (data/ais/pos/*.csv.gz, ecoute de 20 min toutes les 2 h depuis novembre 2026).

Un passage = un bateau a l'arret (moins de 1,5 noeud) a moins de 600 m d'une ferme ; les positions d'un meme bateau
a la meme ferme a moins de 12 h d'intervalle forment un seul passage. Coordonnees des fermes : releves de poux
(OSGB36, converties en WGS84). Type de bateau : bateau vivier (wellboat) si inscrit au registre norvegien des
transports de poisson vivant ou flotte connue et 40 m ou plus ; bateau a dechets (« silage ») pour les Hordafor ;
sinon bateau de service. Motif probable du passage d'un bateau vivier, d'apres les releves de poux de la ferme :
  abattage   la ferme declare un retrait avant abattage dans les 3 semaines autour du passage, ou se vide dans les 4 semaines ;
  smolts     la ferme a ete mise a l'eau dans les 8 semaines avant le passage ;
  autre      traitement, transfert, ou inconnu.

    python3 scripts/build_scotland_wellboats.py
"""
import collections
import csv
import datetime as dt
import glob
import gzip
import json
import math
import os
import re

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
GB = os.path.join(ROOT, 'farming', 'donnees_gb')
OUT = os.path.join(ROOT, 'data', 'scotland_wellboats.json')
WELL = re.compile(r'^(RONJA |MIGDALE|INTER (ALBA|CALEDONIA|SCOTIA|FJORD|NORDIC)|TERNESKJAER|GAS[OØ] |AQUA (FJELL|FJORD|JUNIOR|LADY|SPA|TAS))')
SILAGE = re.compile(r'HORDAFOR')
BOX = (55.3, -8.0, 60.9, -0.6)
# quais et mouillages reperes dans les positions AIS, hors registres (lat, lon, nom, fermier, type, rayon km)
PLACES = [(57.272, -5.746, 'Kyleakin pier (Mowi feed mill)', 'Mowi', 'pier', 1.5)]
def osgb_to_wgs84(E, N):
    a, b = 6377563.396, 6356256.909; F0 = 0.9996012717; lat0 = math.radians(49); lon0 = math.radians(-2); N0, E0 = -100000, 400000
    e2 = 1 - b*b/(a*a); n = (a-b)/(a+b); lat = lat0; M = 0
    while True:
        lat = (N-N0-M)/(a*F0) + lat
        Ma = (1+n+5/4*n**2+5/4*n**3)*(lat-lat0); Mb = (3*n+3*n**2+21/8*n**3)*math.sin(lat-lat0)*math.cos(lat+lat0)
        Mc = (15/8*n**2+15/8*n**3)*math.sin(2*(lat-lat0))*math.cos(2*(lat+lat0)); Md = 35/24*n**3*math.sin(3*(lat-lat0))*math.cos(3*(lat+lat0))
        M = b*F0*(Ma-Mb+Mc-Md)
        if abs(N-N0-M) < 1e-5: break
    s = math.sin(lat); nu = a*F0/math.sqrt(1-e2*s*s); rho = a*F0*(1-e2)/(1-e2*s*s)**1.5; eta2 = nu/rho-1
    t = math.tan(lat); sec = 1/math.cos(lat)
    VII = t/(2*rho*nu); VIII = t/(24*rho*nu**3)*(5+3*t*t+eta2-9*t*t*eta2); IX = t/(720*rho*nu**5)*(61+90*t*t+45*t**4)
    X = sec/nu; XI = sec/(6*nu**3)*(nu/rho+2*t*t); XII = sec/(120*nu**5)*(5+28*t*t+24*t**4); XIIA = sec/(5040*nu**7)*(61+662*t*t+1320*t**4+720*t**6)
    dE = E-E0
    la = lat - VII*dE**2 + VIII*dE**4 - IX*dE**6; lo = lon0 + X*dE - XI*dE**3 + XII*dE**5 - XIIA*dE**7
    # Helmert OSGB36 -> WGS84
    H = 0; x1 = (nu/F0+H)*math.cos(la)*math.cos(lo); y1 = (nu/F0+H)*math.cos(la)*math.sin(lo); z1 = ((1-e2)*nu/F0+H)*math.sin(la)
    tx, ty, tz = 446.448, -125.157, 542.060; sc = -20.4894e-6; rx, ry, rz = [math.radians(v/3600) for v in (0.1502, 0.2470, 0.8421)]
    x2 = tx+(1+sc)*x1-rz*y1+ry*z1; y2 = ty+rz*x1+(1+sc)*y1-rx*z1; z2 = tz-ry*x1+rx*y1+(1+sc)*z1
    a2, b2 = 6378137.0, 6356752.3142; e22 = 1-b2*b2/(a2*a2); p = math.hypot(x2, y2); phi = math.atan2(z2, p*(1-e22))
    for _ in range(10): nu2 = a2/math.sqrt(1-e22*math.sin(phi)**2); phi = math.atan2(z2+e22*nu2*math.sin(phi), p)
    return math.degrees(phi), math.degrees(math.atan2(y2, x2))


def main():
    reg = json.load(open(os.path.join(ROOT, 'data', 'ais', 'vessels.json')))['vessels']
    gbreg = os.path.join(ROOT, 'data', 'ais_gb', 'vessels.json')
    if os.path.exists(gbreg):
        for m, x in json.load(open(gbreg)).get('vessels', {}).items():
            reg.setdefault(m, x)
    no = {}
    try:
        no = {x.get('cs') for x in json.load(open(os.path.join(ROOT, 'data', 'wellboats_no.json'))).get('boats', []) if isinstance(x, dict)}
    except Exception:
        pass

    def kind(m):
        x = reg.get(m, {}); n = (x.get('name') or '').upper()
        if SILAGE.search(n):
            return 'silage'
        if WELL.search(n) or (x.get('why') == 'mattilsynet' and (x.get('len') or 0) >= 40):
            return 'wellboat'
        return 'service'
    # fermes et leurs semaines declarees
    sites, wk = {}, collections.defaultdict(dict)
    af, note = collections.defaultdict(dict), collections.defaultdict(dict)      # poux femelles adultes, mention de traitement
    for f in ('ms_sea_lice_archive.csv', 'ms_sea_lice_current.csv'):
        p = os.path.join(GB, f)
        if not os.path.exists(p):
            continue
        for r in csv.DictReader(open(p, encoding='utf-8-sig')):
            if r['Week Beginning'] < '2025-01-01':
                continue
            try:
                la, lo = osgb_to_wgs84(float(r['Easting']), float(r['Northing']))
            except (TypeError, ValueError):
                continue
            sites[r['Site No']] = (r['Site Name'], r['Business Name'], la, lo)
            wk[r['Site No']][r['Week Beginning']] = (r['Reason For No Count'] or '').lower()
            try:
                af[r['Site No']][r['Week Beginning']] = float(r['Weekly Average AF'])
            except (TypeError, ValueError):
                pass
            t = ' '.join(r.get(k) or '' for k in ('Mitigation', 'Additional Mitigation', 'Additional Information')).strip()
            if t:
                note[r['Site No']][r['Week Beginning']] = t[:80]
    cyc = json.load(open(os.path.join(ROOT, 'data', 'scotland_cycles.json')))
    co_of = {k: v['co'] for k, v in cyc['sites'].items()}
    starts = collections.defaultdict(list); ends = collections.defaultdict(list)
    for s, a, b, left, opn, wd, mo in cyc['cycles']:
        if not left: starts[s].append(a)
        if not opn: ends[s].append(b)
    # positions a l'arret pres d'une ferme
    hits = collections.defaultdict(list)
    for f in sorted((glob.glob(os.path.join(ROOT, 'data', 'ais', 'pos', '*.csv.gz')) + glob.glob(os.path.join(ROOT, 'data', 'ais_gb', 'pos', '*.csv.gz')))):
        for r in csv.DictReader(gzip.open(f, 'rt')):
            try:
                la, lo, sog = float(r['lat']), float(r['lon']), float(r['sog'] or 0)
            except ValueError:
                continue
            if not (BOX[0] <= la <= BOX[2] and BOX[1] <= lo <= BOX[3]) or sog > 1.5:
                continue
            best = None
            for s, (nm, bz, a, b) in sites.items():
                d = math.hypot((la - a) * 111.2, (lo - b) * 111.2 * math.cos(math.radians(a)))
                if d < 0.6 and (best is None or d < best[0]):
                    best = (d, s)
            if best:
                hits[(r['mmsi'], best[1])].append(r['time_utc'][:16])
    # installations a terre : abattage / transformation (FSS) et eau douce (registre), plus quelques quais reperes
    fac = []
    try:
        F = json.load(open(os.path.join(ROOT, 'data', 'scotland_facilities.json')))
        fac += [(p['lat'], p['lon'], p['name'], p['co'], 'plant', 2.5) for p in F['plants'] if p.get('lat') and p.get('co')]
        fac += [(p['lat'], p['lon'], p['name'], p['co'], 'freshwater', 1.5) for p in F['freshwater'] if p.get('active') != 'No']
    except Exception:
        pass
    fac += [(la, lo, nm, c, k, r) for la, lo, nm, c, k, r in PLACES]
    stops = collections.defaultdict(list)
    for f in sorted((glob.glob(os.path.join(ROOT, 'data', 'ais', 'pos', '*.csv.gz')) + glob.glob(os.path.join(ROOT, 'data', 'ais_gb', 'pos', '*.csv.gz')))):
        for r in csv.DictReader(gzip.open(f, 'rt')):
            try:
                la, lo, sog = float(r['lat']), float(r['lon']), float(r['sog'] or 0)
            except ValueError:
                continue
            if sog > 1.5 or not (54.5 <= la <= 61 and -8 <= lo <= 0) or kind(r['mmsi']) != 'wellboat':
                continue
            for fa, fo, nm, c, k, rad in fac:
                if math.hypot((la - fa) * 111.2, (lo - fo) * 111.2 * math.cos(math.radians(fa))) < rad:
                    stops[r['mmsi']].append((r['time_utc'][:16], nm, c, k)); break
    visits = []
    for (m, s), ts in hits.items():
        ts.sort(); run = [ts[0]]
        for a, b in zip(ts, ts[1:]):
            if (dt.datetime.fromisoformat(b) - dt.datetime.fromisoformat(a)).total_seconds() > 12 * 3600:
                visits.append((m, s, run[0], run[-1], len(run))); run = [b]
            else:
                run.append(b)
        visits.append((m, s, run[0], run[-1], len(run)))
    out_v = []
    for m, s, a, b, n in sorted(visits, key=lambda v: v[2]):
        k = kind(m); d0 = dt.date.fromisoformat(a[:10]); why = None
        if k == 'wellboat':
            near = [w for w, rs in wk[s].items() if 'withdrawal' in rs and abs((dt.date.fromisoformat(w) - d0).days) <= 21]
            if near or any(0 <= (dt.date.fromisoformat(e) - d0).days <= 28 for e in ends[s]):
                why = 'harvest'
            elif any(0 <= (d0 - dt.date.fromisoformat(x)).days <= 56 for x in starts[s]):
                why = 'smolts'
            else:
                why = 'other'
        if k == 'wellboat':
            t1 = dt.datetime.fromisoformat(b)
            nxt = [x for x in stops.get(m, []) if 0 <= (dt.datetime.fromisoformat(x[0]) - t1).total_seconds() <= 36 * 3600]
            prv = [x for x in stops.get(m, []) if 0 <= (dt.datetime.fromisoformat(a) - dt.datetime.fromisoformat(x[0])).total_seconds() <= 72 * 3600]
            if any(x[3] == 'plant' for x in nxt):
                why = 'harvest'; dest = next(x[1] for x in nxt if x[3] == 'plant')
            elif any(x[3] == 'freshwater' for x in prv) and why != 'harvest':
                why = 'smolts'; dest = next(x[1] for x in prv if x[3] == 'freshwater')
            else:
                dest = None
            # traitement contre les poux probable : poux au-dessus du seuil ou traitement annonce dans les 3 semaines avant,
            # ou un long arret (6 h et plus) sans passage a l'usine. Annonce avant que les registres ne le confirment.
            if why == 'other':
                rec = [v for w, v in af[s].items() if 0 <= (d0 - dt.date.fromisoformat(w)).days <= 21]
                trig = 0.5 if 2 <= d0.month <= 6 else 1.0
                ann = [t for w, t in note[s].items() if 0 <= (d0 - dt.date.fromisoformat(w)).days <= 21 and re.search(r'(?i)deli|treat|fw|fls|thermo|hydro|bath|physical', t)]
                hrs = (dt.datetime.fromisoformat(b) - dt.datetime.fromisoformat(a)).total_seconds() / 3600
                if (rec and max(rec) >= trig) or ann:
                    why = 'treatment'
                    dest = f'lice {max(rec):.2f} before' if rec and max(rec) >= trig else ann[0][:60]
                elif hrs >= 6:
                    why = 'treatment?'
        else:
            dest = None
        out_v.append({'boat': reg.get(m, {}).get('name') or m, 'mmsi': m, 'kind': k, 'why': why, 'site': s, 'name': sites[s][0],
                      'co': co_of.get(s) or sites[s][1], 'from': a, 'to': b, 'pts': n, 'link': dest})
    W = collections.defaultdict(lambda: collections.defaultdict(lambda: collections.Counter()))
    for v in out_v:
        d = dt.date.fromisoformat(v['from'][:10]); wk0 = (d - dt.timedelta(days=d.weekday())).isoformat()
        W[v['co']][wk0][v['why'] or v['kind']] += 1
    files = sorted((glob.glob(os.path.join(ROOT, 'data', 'ais', 'pos', '*.csv.gz')) + glob.glob(os.path.join(ROOT, 'data', 'ais_gb', 'pos', '*.csv.gz'))))
    out = {'meta': {'built': dt.date.today().isoformat(), 'first': os.path.basename(files[0])[:13] if files else None, 'last': os.path.basename(files[-1])[:13] if files else None,
                    'files': len(files), 'source': 'AIS positions (aisstream.io), sampled 20 minutes every 2 hours; farm locations from the Scottish sea lice reports',
                    'note': 'A visit = a boat stopped within 600 m of a farm. Coverage is thin around Shetland and in some sea lochs, and short calls between two listening windows are missed.'},
           'visits': out_v, 'stops': {reg.get(m, {}).get('name') or m: [list(x) for x in v[-60:]] for m, v in stops.items()}, 'weekly': {c: {w: dict(x) for w, x in sorted(d.items())} for c, d in W.items()}}
    json.dump(out, open(OUT, 'w'), separators=(',', ':'), ensure_ascii=False)
    print('Ecrit', OUT, len(out_v), 'passages ;', collections.Counter(v['kind'] for v in out_v), collections.Counter(v['why'] for v in out_v if v['why']))


if __name__ == '__main__':
    main()
