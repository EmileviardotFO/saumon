#!/usr/bin/env python3
"""
data/chile_barrios.json : le Chili barrio par barrio (ACS, agrupaciones de concesiones de salmonidos).

Quatre sources publiques :
  1. Geoportail Subpesca (ArcGIS) : contours des ACS et concessions de salmonidés (code de centre, titulaire, ACS).
  2. Sernapesca, calendrier des repos sanitaires coordonnes par ACS (PDF) : chaque barrio est vide 3 mois, en general
     tous les 24 mois. Le poisson en mer doit etre recolte avant le debut du repos.
  3. Sernapesca, transparence (loi 21.532), Excel par centre et par cycle ferme : tonnes recoltees, espece, mortalite
     (nombre de poissons), debut et fin de cycle. Publie par semestre, environ 8 mois de retard.
  4. Rattachement centre -> ACS par le geoportail.

Ce qu'on en tire :
  - par barrio : prochain repos, societes, derniere « vague » de cycles fermes de saumon atlantique (tonnes, mois de fin) ;
  - les barrios a vider dans les 12 mois, avec les tonnes de leur dernier cycle comme ordre de grandeur ;
  - par region et par mois : tonnes des cycles fermes (reel), et projection = ce qui a ferme 24 mois plus tot ;
  - controle : la meme projection appliquee au passe (2023 -> 2025), comparee au reel.

    python3 scripts/build_chile_barrios.py
"""
import collections
import datetime as dt
import io
import json
import os
import re
import statistics as st

import requests

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
OUT = os.path.join(ROOT, 'data', 'chile_barrios.json')
UA = {'User-Agent': 'Mozilla/5.0 (salmon-outlook)'}
G = 'https://geoportal.subpesca.cl/server/rest/services/GEOP_SUB/SRMPUB_STATS/MapServer'
P_REST = 'https://www.sernapesca.cl/informacion-utilidad/descansos-sanitarios/'
P_TRANS = 'https://www.sernapesca.cl/manuales_y_publicaciones/informacion-para-la-transparencia-en-la-acuicultura/'
MES = {m: i + 1 for i, m in enumerate(['enero', 'febrero', 'marzo', 'abril', 'mayo', 'junio', 'julio', 'agosto', 'septiembre', 'octubre', 'noviembre', 'diciembre'])}
MES['dicie'] = 12


def get(u, **k):
    r = requests.get(u, headers=UA, timeout=240, **k)
    r.raise_for_status()
    return r


def norm(a):
    """identifiant d'ACS normalise : '28-B1', '28b-1', '54 A' -> '28B1', '54A'"""
    return re.sub(r'[\s\-]', '', str(a or '')).upper()


def region(a):
    n = int(re.match(r'\d+', a).group(0)) if re.match(r'\d+', a) else 0
    return 'Los Lagos' if n <= 17 else 'Aysén' if n <= 41 else 'Magallanes'


def ym(d):
    return f'{d.year}-{d.month:02d}'


def add(k, n):
    y, m = divmod(int(k[:4]) * 12 + int(k[5:]) - 1 + n, 12)
    return f'{y}-{m + 1:02d}'


def rests():
    """{ACS: [[debut 'YYYY-MM', fin 'YYYY-MM'], ...]} depuis le PDF du calendrier, et l'URL du PDF"""
    import pdfplumber
    html = get(P_REST).text
    urls = [u for u in re.findall(r'href="([^"]+\.pdf)"', html) if 'ACS-desde' in u or 'ACS_desde' in u]
    if not urls:
        raise RuntimeError('calendrier des repos introuvable')
    with pdfplumber.open(io.BytesIO(get(urls[0]).content)) as pdf:
        txt = '\n'.join((pg.extract_text() or '') for pg in pdf.pages)
    out = {}
    for line in txt.splitlines():
        line = re.sub(r'^(Región de|Los Lagos|Aysén|Magallanes)\s+', '', line.strip())
        m = re.match(r'^(\d{1,2}(?:\s?-?[A-Ea-e])?(?:-?\d)?)\s+(.+)$', line)
        if not m:
            continue
        ws = []
        for m1, y1, m2, y2 in re.findall(r'([A-Za-zé]+)\s*(\d{4})?\s*-\s*(?:\d+\s+(?:de\s+)?)?([A-Za-zé]+)\s*(\d{4})', m.group(2)):
            a, b = MES.get(m1.lower()), MES.get(m2.lower())
            if not a or not b:
                continue
            ya = int(y1) if y1 else (int(y2) - 1 if a > b else int(y2))
            ws.append([f'{ya}-{a:02d}', f'{int(y2)}-{b:02d}'])
        if ws:
            out[norm(m.group(1))] = ws
    return out, urls[0]


def xlsx(url, need):
    """lignes d'un Excel Sernapesca : liste de dicts, a partir de la ligne d'en-tete contenant `need`"""
    import openpyxl
    wb = openpyxl.load_workbook(io.BytesIO(get(url).content), read_only=True, data_only=True)
    rows, head = [], None
    for r in wb.worksheets[0].iter_rows(values_only=True):
        c = [x for x in r]
        if head is None:
            if any(isinstance(x, str) and need.lower() in x.lower() for x in c):
                head = [str(x).strip() if x is not None else '' for x in c]
            continue
        d = {h: v for h, v in zip(head, c) if h}
        if isinstance(d.get(next(h for h in head if 'Fin' in h or 'fin' in h)), dt.datetime):
            rows.append(d)
    return rows


def rings_of(g):
    return g['coordinates'] if g['type'] == 'Polygon' else [r for p in g['coordinates'] for r in p]


def inside(lon, lat, rings):
    """point dans un polygone (regle pair-impair sur tous les anneaux)"""
    c = False
    for r in rings:
        j = len(r) - 1
        for i in range(len(r)):
            xi, yi, xj, yj = r[i][0], r[i][1], r[j][0], r[j][1]
            if (yi > lat) != (yj > lat) and lon < (xj - xi) * (lat - yi) / (yj - yi) + xi:
                c = not c
            j = i
    return c


def stocking(A, now):
    """poissons autorises a la mise a l'eau par barrio pour le cycle en cours (resolutions de densite Subpesca, par centre).
    Cycle en cours = resolutions datees depuis 5 mois avant la fin du dernier repos du barrio ; derniere resolution de chaque centre."""
    p = os.path.join(ROOT, 'data', 'chile_subpesca.json')
    if not os.path.exists(p):
        return
    rows = []
    for r in json.load(open(p)).get('resolutions', []):
        if r.get('date') and r.get('rows'):
            rows += [(r['date'], str(x.get('centre')), norm(x.get('acs')), x.get('sp'), x.get('fish') or 0) for x in r['rows']]
    for a, z in A.items():
        lr = z.get('last_rest')
        since = add(lr[1], -5) if lr else add(now, -24)
        last = {}
        for d, c, k, sp, n in sorted(rows):
            if k == a and d[:7] >= since:
                last[c] = (sp, n, d)
        sal = [v for v in last.values() if v[0] == 'salar' and v[1]]
        oth = [v for v in last.values() if v[0] != 'salar' and v[1]]
        if sal or oth:
            z['stock'] = {'fish': sum(v[1] for v in sal), 'farms': len(sal), 'other_fish': sum(v[1] for v in oth), 'since': since,
                          'last_res': max(v[2] for v in last.values())}


def boats(A, polys, today):
    """escales de wellboats (AIS, Global Fishing Watch) dans chaque barrio : 30 derniers jours et memes jours un an plus tot"""
    p = os.path.join(ROOT, 'data', 'chile_wellboats_raw.json')
    if not os.path.exists(p):
        return None
    W = json.load(open(p)); last = max(e[1] for m in W['months'].values() for e in m)[:10]
    d1 = dt.date.fromisoformat(last); d0 = d1 - dt.timedelta(days=29)
    box = {a: (min(q[0] for r in rg for q in r), max(q[0] for r in rg for q in r), min(q[1] for r in rg for q in r), max(q[1] for r in rg for q in r)) for a, rg in polys.items()}
    cnt = collections.defaultdict(lambda: [0, 0])
    for k, ev in W['months'].items():
        for e in ev:
            d = dt.date.fromisoformat(e[1][:10])
            i = 0 if d0 <= d <= d1 else 1 if d0 - dt.timedelta(days=364) <= d <= d1 - dt.timedelta(days=364) else None
            if i is None or (W['vessels'].get(e[0]) or {}).get('type') not in (None, 'carrier'):
                continue
            la, lo = e[3], e[4]
            for a, (x0, x1, y0, y1) in box.items():
                if x0 <= lo <= x1 and y0 <= la <= y1 and inside(lo, la, polys[a]):
                    cnt[a][i] += 1; break
    for a, z in A.items():
        if a in polys:
            z['boats'] = {'d30': cnt[a][0], 'ly': cnt[a][1]}
    return {'from': d0.isoformat(), 'to': d1.isoformat(), 'in_barrios': sum(v[0] for v in cnt.values())}


def main():
    today = dt.date.today(); now = ym(today)
    # 1. geoportail : ACS et concessions
    acs_geo = get(G + '/7/query', params={'where': '1=1', 'outFields': '*', 'outSR': 4326, 'geometryPrecision': 3, 'f': 'geojson'}).json()['features']
    cen, polys = {}, {}
    for f in acs_geo:
        polys[norm(f['properties']['AGRUPCONCESIONESID'])] = rings_of(f['geometry'])
        g = f['geometry']; rings = g['coordinates'] if g['type'] == 'Polygon' else [r for p in g['coordinates'] for r in p]
        pts = [p for r in rings for p in r]
        cen[norm(f['properties']['AGRUPCONCESIONESID'])] = [round(st.mean(p[1] for p in pts), 3), round(st.mean(p[0] for p in pts), 3)]
    con = get(G + '/0/query', params={'where': 'GP_SALMONES=1', 'outFields': 'N_CODIGOCENTRO,TITULAR,AGRUPCONCESIONESID,SUPERFICIE', 'returnGeometry': 'false', 'f': 'json'}).json()['features']
    c2a, by_acs = {}, collections.defaultdict(list)
    for f in con:
        a = f['attributes']; k = norm(a.get('AGRUPCONCESIONESID'))
        if k:
            by_acs[k].append(a)
            if a.get('N_CODIGOCENTRO'):
                c2a[str(a['N_CODIGOCENTRO'])] = k
    # 2. repos
    R, rest_url = rests()
    # 3. transparence
    html = get(P_TRANS).text
    xl = sorted(set(re.findall(r'href="([^"]+\.xlsx)"', html)))
    u_cos = next(u for u in xl if 'osecha' in u); u_mor = next(u for u in xl if 'ortalidad' in u)
    cos, mor = xlsx(u_cos, 'Código Centro'), xlsx(u_mor, 'Código Centro')
    mort = collections.defaultdict(int)
    for r in mor:
        mort[(str(r['Código Centro']), ym(r['Mes Año Fin Ciclo']))] += int(r.get('Mort. Total unidades') or 0)
    cyc, miss = [], collections.Counter()
    for r in cos:
        code = str(r['Código Centro']); a = c2a.get(code)
        t = float(r.get('Toneladas Cosechadas') or 0); sp = (r.get('Especie') or '').upper()
        e, s = r['Mes Año Fin Ciclo'], r.get('Mes Año Inicio Ciclo')
        if not a:
            miss[r.get('Empresa')] += 1
        cyc.append({'code': code, 'acs': a, 'co': (r.get('Empresa') or '').title().replace(' S.A.', '').replace(' Ltda.', '').replace(' Spa', '').strip(), 'atl': 'ATLANTICO' in sp,
                    'sp': 'Atlantic' if 'ATLANTICO' in sp else 'Coho' if 'PLATEADO' in sp or 'COHO' in sp else 'Trout' if 'TRUCHA' in sp else 'Other',
                    't': t, 'end': ym(e), 'months': round((e - s).days / 30.44, 1) if isinstance(s, dt.datetime) else None, 'mort': mort.get((code, ym(e)), 0)})
    last_end = max(c['end'] for c in cyc)
    # par mois et par region : tonnes de saumon atlantique des cycles fermes (reel)
    monthly = collections.defaultdict(lambda: collections.defaultdict(float))
    for c in cyc:
        if c['atl']:
            monthly[c['end']][region(c['acs']) if c['acs'] else '?'] += c['t']
    # par barrio : vagues de cycles atlantiques (fins dans les 9 mois suivant la premiere)
    A = {}
    for a in sorted(set(cen) | set(R) | set(by_acs), key=lambda x: (int(re.match(r'\d+', x).group(0)) if re.match(r'\d+', x) else 99, x)):
        cs = sorted([c for c in cyc if c['acs'] == a and c['atl']], key=lambda c: c['end'])
        waves = []
        for c in cs:
            if waves and (int(c['end'][:4]) * 12 + int(c['end'][5:])) - (int(waves[-1]['first'][:4]) * 12 + int(waves[-1]['first'][5:])) <= 9:
                w = waves[-1]
            else:
                w = {'t': 0, 'n': 0, 'mort': 0, 'co': collections.Counter(), 'first': c['end'], 'months': []}; waves.append(w)
            w['end'] = c['end']; w.setdefault('cyc', []).append([c['end'], round(c['t'])]); w['t'] += c['t']; w['n'] += 1; w['mort'] += c['mort']; w['co'][c['co']] += c['t']
            if c['months']:
                w['months'].append(c['months'])
        for w in waves:
            w['t'] = round(w['t']); w['co'] = [k for k, _ in w['co'].most_common(3)]; w['months'] = round(st.mean(w['months']), 1) if w['months'] else None
        other = round(sum(c['t'] for c in cyc if c['acs'] == a and not c['atl']))
        rs = R.get(a, [])
        nxt = next((w for w in rs if w[1] >= now), None)
        prev = [w for w in rs if w[1] < now]
        hold = collections.Counter((x.get('TITULAR') or '').title().replace(' S.A.', '').replace(' Ltda.', '').strip() for x in by_acs.get(a, []))
        A[a] = {'id': a, 'region': region(a), 'pos': cen.get(a), 'n_conc': len(by_acs.get(a, [])), 'holders': [k for k, _ in hold.most_common(4)],
                'rests': rs, 'next_rest': nxt, 'in_rest': bool(nxt and nxt[0] <= now), 'last_rest': prev[-1] if prev else None,
                'waves': waves, 't_other': other}
    stocking(A, now)
    bmeta = boats(A, polys, today)
    json.dump({'type': 'FeatureCollection', 'features': [{'type': 'Feature', 'properties': {'id': norm(f['properties']['AGRUPCONCESIONESID'])}, 'geometry': f['geometry']} for f in acs_geo]},
              open(os.path.join(ROOT, 'data', 'chile_acs.geojson'), 'w'), separators=(',', ':'))
    # barrios a vider dans les 12 mois : repos qui commence dans (maintenant, +12 mois]
    due = []
    for a, z in A.items():
        n = z['next_rest']
        if not n or z['in_rest'] or n[0] > add(now, 12):
            continue
        w = z['waves'][-1] if z['waves'] else None
        due.append({'id': a, 'region': z['region'], 'rest': n, 'by': add(n[0], -1), 'n_conc': z['n_conc'], 'holders': z['holders'][:3],
                    'stock': z.get('stock'), 'boats': z.get('boats'), 'pos': z.get('pos'),
                    'last_t': w['t'] if w else None, 'last_end': w['end'] if w else None, 'last_n': w['n'] if w else None,
                    'months_to_rest': (int(n[0][:4]) * 12 + int(n[0][5:])) - (int(now[:4]) * 12 + int(now[5:]))})
    # Un barrio a vider n'est pas forcement plein : une partie des centres ferme des mois avant le repos.
    # Au rythme du cycle precedent (decale de 24 mois), combien reste a fermer ? Et la liste caligus dit ou il y a surement du poisson.
    mi = lambda k: int(k[:4]) * 12 + int(k[5:])
    lice = {}
    pc = os.path.join(ROOT, 'data', 'chile_caligus.json')
    if os.path.exists(pc):
        for e in json.load(open(pc)).get('entries', []):
            k = norm(e.get('acs'))
            if e.get('week') and e['week'] > lice.get(k, ''):
                lice[k] = e['week']
    for d in due:
        w = A[d['id']]['waves'][-1] if A[d['id']]['waves'] else None
        d['lice_week'] = lice.get(d['id'])
        if not w:
            continue
        lead = mi(d['rest'][0]) - 24 - mi(w['end'])          # la vague precedente a fini combien de mois avant son repos
        if 0 <= lead <= 14:
            d['left_t'] = sum(t for e, t in w['cyc'] if add(e, 24) >= now)
            d['out_t'] = sum(t for e, t in w['cyc'] if add(e, 24) < now)
            d['lead'] = lead; d['first_end'] = add(w['first'], 24); d['exp_end'] = add(w['end'], 24)
    due.sort(key=lambda d: (d['rest'][0], d['id']))
    # projection par region : cycles qui ferment dans les 6 prochains mois = ce qui a ferme 24 mois plus tot
    REG = ['Los Lagos', 'Aysén', 'Magallanes']
    def win(k0, n):
        return {r: round(sum(monthly.get(add(k0, i), {}).get(r, 0) for i in range(n))) for r in REG}
    proj = {'months': [add(now, 1), add(now, 6)], 'next6': win(add(now, 1 - 24), 6), 'year_before': win(add(now, 1 - 36), 6),
            'basis': [add(now, 1 - 24), add(now, 6 - 24)], 'basis_year_before': [add(now, 1 - 36), add(now, 6 - 36)]}
    # controle : meme methode sur le passe (semestres dont le reel est connu)
    back = []
    first = min(monthly)
    for y in range(int(first[:4]) + 2, int(last_end[:4]) + 1):
        for h, k0 in (('H1', f'{y}-01'), ('H2', f'{y}-07')):
            if add(k0, 5) > last_end or add(k0, -24) < first:
                continue
            real, pred = win(k0, 6), win(add(k0, -24), 6)
            back.append({'period': f'{y} {h}', 'real': real, 'pred': pred})
    # duree des cycles et mortalite par region et par annee de fin (saumon atlantique)
    stats = {}
    for y in sorted({c['end'][:4] for c in cyc}):
        for r in REG:
            v = [c for c in cyc if c['atl'] and c['acs'] and region(c['acs']) == r and c['end'][:4] == y]
            if v:
                stats.setdefault(y, {})[r] = {'n': len(v), 't': round(sum(c['t'] for c in v)), 'months': round(st.median(c['months'] for c in v if c['months']), 1),
                                              't_per_centre': round(st.median(c['t'] for c in v)), 'dead_per_t': round(sum(c['mort'] for c in v) / max(1, sum(c['t'] for c in v)), 1)}
    out = {'meta': {'built': today.isoformat(), 'boats': bmeta, 'cycles_to': last_end, 'n_cycles': len(cyc), 'n_atlantic': sum(1 for c in cyc if c['atl']),
                    'matched': sum(1 for c in cyc if c['acs']), 'unmatched_by_company': dict(miss.most_common(8)), 'rest_pdf': rest_url, 'harvest_xlsx': u_cos,
                    'sources': ['Subpesca geoportal (ACS polygons, salmonid concessions)', 'Sernapesca coordinated fallowing calendar by ACS',
                                'Sernapesca transparency files, Law 21.532 (harvest and mortality per farm and closed cycle)'],
                    'note': ('A barrio (ACS) is fallowed for three months, usually every 24 months: its fish must be harvested before the rest starts. '
                             'Tonnes are those of closed cycles, booked in the month the cycle ended; the harvest itself is spread over the months before. '
                             'Projection = what closed in the same months two years earlier.')},
           'acs': list(A.values()), 'due': due, 'monthly': {k: {r: round(v) for r, v in d.items()} for k, d in sorted(monthly.items())},
           'projection': proj, 'backtest': back, 'stats': stats}
    json.dump(out, open(OUT, 'w'), separators=(',', ':'), ensure_ascii=False)
    print('Ecrit', OUT, '|', len(A), 'ACS |', len(R), 'avec calendrier |', len(cyc), 'cycles dont', out['meta']['n_atlantic'], 'atlantique, rattaches', out['meta']['matched'], '| fin', last_end)
    print('non rattaches', dict(miss.most_common(6)))
    print('a vider', [(d['id'], d['rest'][0], d['last_t'], d.get('left_t'), d.get('exp_end'), d.get('lice_week')) for d in due])
    print('bateaux', bmeta, '| barrios avec mise a l eau', sum(1 for z in A.values() if z.get('stock')))
    print('projection', proj); print('controle', back); print('stats', stats)


if __name__ == '__main__':
    main()
