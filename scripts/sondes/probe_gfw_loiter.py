"""Sonde : evenements « loitering » de Global Fishing Watch pour les bateaux-viviers chiliens (arrets en mer hors des
ports, donc pres des fermes), pour classer les voyages par espece de la ferme visitee."""
import sys, json, math, collections, datetime as dt
sys.path.insert(0, 'scripts')
import build_chile_wellboats as b
S = [s for s in json.load(open('data/chile_sites.json'))['sites'] if s['lat'] < -40.5]
grid = collections.defaultdict(list)
for s in S: grid[(round(s['lat'], 1), round(s['lon'], 1))].append(s)
def nd(la, lo):
    best = (99, None)
    for dy in (-0.1, 0, 0.1):
        for dx in (-0.1, 0, 0.1):
            for s in grid.get((round(la + dy, 1), round(lo + dx, 1)), []):
                d = math.hypot((s['lon'] - lo) * 111 * math.cos(math.radians(la)), (s['lat'] - la) * 111)
                if d < best[0]: best = (d, s)
    return best
raw = json.load(open('data/chile_wellboats_raw.json')); V = raw['vessels']
wb = {k for k, v in V.items() if v.get('flag') == 'CHL' and (v.get('type') == 'carrier' or b.WBRE.match(v.get('name') or ''))}
print('bateaux-viviers connus', len(wb))
for ds in ('public-global-loitering-events:latest', 'public-global-loitering-events-carriers:latest', 'public-global-encounters-events:latest', 'public-global-gaps-events:latest'):
    for vt in ('CARRIER', None):
        body = {'datasets': [ds], 'startDate': '2026-10-01', 'endDate': '2026-10-15', 'geometry': b.POLY}
        if vt: body['vesselTypes'] = [vt]
        out, off = [], 0
        while True:
            r = b.req('POST', '/events', params={'limit': 500, 'offset': off}, json=body)
            if r is None or not r.ok:
                print(ds, vt, 'HTTP', None if r is None else r.status_code, (r.text[:300] if r is not None else '')); break
            j = r.json(); out += j.get('entries', [])
            if not j.get('entries') or not j.get('nextOffset') or len(out) > 6000: break
            off = j['nextOffset']
        if not out: continue
        mine = [e for e in out if (e.get('vessel') or {}).get('id') in wb]
        print('\n', ds, vt, 'evenements', len(out), 'dont bateaux-viviers', len(mine), 'navires', len({(e.get('vessel') or {}).get('id') for e in mine}))
        if out: print('  cles', sorted(out[0].keys()), json.dumps(out[0])[:900])
        ds_ = []; hrs = []
        for e in mine:
            p = e.get('position') or {}
            d, s = nd(p.get('lat', 0), p.get('lon', 0)); ds_.append(d)
            try: hrs.append((dt.datetime.fromisoformat(e['end'][:19]) - dt.datetime.fromisoformat(e['start'][:19])).total_seconds() / 3600)
            except Exception: pass
        if ds_:
            ds_.sort(); hrs.sort()
            print('  distance a la ferme la plus proche : mediane %.2f km, p75 %.2f, p90 %.2f ; a moins de 1 km : %d %%' % (ds_[len(ds_) // 2], ds_[int(len(ds_) * .75)], ds_[int(len(ds_) * .9)], 100 * sum(1 for x in ds_ if x < 1) / len(ds_)))
            if hrs: print('  duree : mediane %.1f h, p90 %.1f h' % (hrs[len(hrs) // 2], hrs[int(len(hrs) * .9)]))
            for e in mine[:6]:
                p = e.get('position') or {}; d, s = nd(p.get('lat', 0), p.get('lon', 0))
                print('   ', (e.get('vessel') or {}).get('name'), e.get('start', '')[:16], e.get('end', '')[:16], round(p.get('lat', 0), 3), round(p.get('lon', 0), 3), '-> %.2f km' % d, (s or {}).get('h'), (s or {}).get('code'))
        break
