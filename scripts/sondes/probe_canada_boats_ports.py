"""Sonde Canada : (1) escales GFW cote Est (Terre-Neuve sud, baie de Fundy) et Colombie-Britannique, 90 jours ;
(2) importations US de saumon entier frais du Canada par district d'entree (US Census)."""
import os, json, time, requests, collections, datetime as dt
B = 'https://gateway.api.globalfishingwatch.org/v3'
tok = next((os.environ[k].strip() for k in ('S_GGLOBALFISHING_KEY', 'GGLOBALFISHING_KEY') if os.environ.get(k)), None)
H = {'Authorization': f'Bearer {tok}'}
BOX = {'NL south coast': [-57.5, 47.2, -54.5, 48.1], 'Bay of Fundy': [-67.3, 44.3, -65.5, 45.4], 'BC Vancouver Island': [-128.6, 48.9, -124.5, 51.2]}
a = (dt.date.today() - dt.timedelta(days=90)).isoformat(); b = dt.date.today().isoformat()
WB = ('RONJA', 'AQUA ', 'INTER ', 'GRIP', 'COLBY', 'MISS ', 'KRISTIAN', 'ORCA ', 'SEIHAV', 'STEINAR', 'OCEAN ', 'SALMON', 'VIKING', 'HARVEST', 'AMAR', 'TAUPO', 'WELL', 'NORSEMAN', 'DEEP', 'BELLA')
for name, (x0, y0, x1, y1) in BOX.items():
    poly = {'type': 'Polygon', 'coordinates': [[[x0, y0], [x1, y0], [x1, y1], [x0, y1], [x0, y0]]]}
    for vt in ('CARRIER', 'OTHER', 'SUPPORT', 'CARGO', 'FISHING'):
        rows, off = [], 0
        while True:
            r = requests.post(B + '/events', headers=H, params={'limit': 500, 'offset': off}, timeout=180,
                              json={'datasets': ['public-global-port-visits-events:latest'], 'startDate': a, 'endDate': b, 'geometry': poly, 'vesselTypes': [vt]})
            if not r.ok:
                print(name, vt, 'HTTP', r.status_code, r.text[:150]); break
            j = r.json(); rows += j.get('entries', [])
            if not j.get('entries') or not j.get('nextOffset') or off > 6000:
                break
            off = j['nextOffset']; time.sleep(0.3)
        c = collections.Counter(((e.get('vessel') or {}).get('name'), (e.get('vessel') or {}).get('flag')) for e in rows)
        an = collections.defaultdict(collections.Counter)
        for e in rows:
            an[(e.get('vessel') or {}).get('name')][((e.get('port_visit') or {}).get('intermediateAnchorage') or {}).get('name')] += 1
        top = c.most_common(18 if vt != 'FISHING' else 0)
        print(f'== {name} | {vt}: {len(rows)} escales ;', [(n, f, k, dict(an[n].most_common(3))) for (n, f), k in top])
        if vt == 'FISHING':
            print('   noms de type wellboat :', [(n, f, k, dict(an[n].most_common(3))) for (n, f), k in c.most_common() if n and n.upper().startswith(WB)][:15])
# (2) US Census par district
key = os.environ.get('CENSUS_API_KEY', '')
for ep, extra in (('hs', 'DISTRICT,DIST_NAME,GEN_QY1_MO,GEN_VAL_MO'), ('porths', 'PORT,PORT_NAME,GEN_VAL_MO,AIR_WGT_MO,VES_WGT_MO')):
    for t in ('2026-09', '2026-03'):
        com = '0302140000' if ep == 'hs' else '030214'
        u = f'https://api.census.gov/data/timeseries/intltrade/imports/{ep}?get={extra}&CTY_CODE=1220&I_COMMODITY={com}&time={t}&key={key}'
        r = requests.get(u, timeout=120)
        print('== Census', ep, t, r.status_code)
        try:
            rows = r.json(); hd = rows[0]
            for x in sorted(rows[1:], key=lambda x: -float(x[hd.index('GEN_VAL_MO')] or 0))[:14]:
                print('  ', dict(zip(hd, x)))
        except Exception as e:
            print('  ', r.text[:300])
