"""Sonde : temperature de surface MUR-NASA (1 km, ERDDAP NOAA CoastWatch) sur les zones d'elevage chiliennes,
pour comparer avec le bulletin Innovex (+1,2 a +2,7 C, semaine du 23 au 29 novembre 2026) et notre point OISST."""
import io, csv, time, statistics as st, requests
E1 = 'https://coastwatch.pfeg.noaa.gov/erddap/griddap/'
PTS = [('Seno Reloncavi', -41.65, -72.75), ('Calbuco', -41.80, -73.05), ('Hualaihue', -42.10, -72.75), ('Chiloe int. Dalcahue', -42.30, -73.45),
       ('Castro-Chonchi', -42.55, -73.65), ('Quellon', -43.15, -73.55), ('Melinka-Corcovado', -43.90, -73.75), ('Puyuhuapi', -44.40, -72.95),
       ('Chonos-Cisnes', -44.70, -73.60), ('Moraleda', -45.30, -73.40), ('Fiordo Aysen', -45.35, -73.00), ('Canal Jeronimo', -53.45, -72.35),
       ('Ultima Esperanza', -51.65, -72.65), ('OISST pt Los Lagos', -42.3, -73.3), ('OISST pt Aysen', -45.4, -73.8), ('OISST pt Magallanes', -52.8, -72.8)]

def get(url):
    for i in range(4):
        try:
            r = requests.get(url, timeout=300)
            if r.ok: return r.text
            print('  HTTP', r.status_code, r.text[:200])
        except requests.RequestException as e:
            print('  err', e)
        time.sleep(10 * (i + 1))

t = get(E1 + 'jplMURSST41.csv?analysed_sst[(last)][(-42.3)][(-73.3)]'); print('last MUR', t and t.splitlines()[-1])
for name, la, lo in PTS:
    m = {}
    for y in range(2016, 2027):
        t = get(E1 + f'jplMURSST41.csv?analysed_sst[({y}-11-23T09:00:00Z):1:({y}-11-29T09:00:00Z)][({la})][({lo})]')
        v = [float(r[3]) for r in list(csv.reader(io.StringIO(t or '')))[2:] if len(r) > 3 and r[3] not in ('', 'NaN')]
        if len(v) >= 5: m[y] = st.mean(v)
    if 2026 not in m: print(name, 'pas 2026'); continue
    n1625 = st.mean(m[y] for y in range(2016, 2026) if y in m)
    print(f'{name:22s} {la},{lo} | 23-29 nov 2026 {m[2026]:.2f} C | vs 2025 {m[2026]-m.get(2025, float("nan")):+.2f} | vs 2016-25 {m[2026]-n1625:+.2f}')
    a = get(E1 + f'jplMURSST41anom1day.csv?sstAnom[(2026-11-23T09:00:00Z):1:(2026-11-29T09:00:00Z)][({la})][({lo})]')
    if a:
        v = [float(r[3]) for r in list(csv.reader(io.StringIO(a)))[2:] if r[3] not in ('', 'NaN')]
        print('   anomalie MUR officielle (moyenne 7 j):', round(st.mean(v), 2) if v else None)
