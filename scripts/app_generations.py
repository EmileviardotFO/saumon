#!/usr/bin/env python3
"""
Page « Generations » de la Norvege dans l'app iPhone (ecran no_gen) : tout le suivi des generations et des gros calibres
sur une page, dans un bloc 'gen' que l'app dessine avec ses propres graphiques.

Appele par build_app_views.py. Lit seulement data/ :
  data.json         registre de la biomasse (cohort : zone x generation x mois ; records : zone x mois), BarentsWatch
  generations.json  etat des generations, trajectoires, facteurs
  six_stock.json    6 kg+ recoltes (estimes) et prevision 9 mois ; five_stock.json, la meme chose pour le 5 kg+
  no_extra.json     qualites a l'abattage (Mattilsynet, trimestriel)
  no_zones_map.json contours simplifies des 13 zones

Contenu du bloc 'gen' :
  insight   le point de la situation, reecrit a chaque registre (regles ; l'API pourra le reecrire plus tard)
  six, five 6 kg+ et 5 kg+ par trimestre, 4 annees, prevision comprise, erreurs moyennes des tests
  grades    qualite production en volume et en %, Q1-Q3 (ou la periode publiee) de chaque annee
  smolt     smolts mis a l'eau (jan.-mois du registre et annee complete) et poids apres 1-3 mois en mer
  tgc       TGC de toutes les generations, 12 derniers mois contre un an plus tot
  growth    poids moyen par mois de la generation en recolte et de la suivante, contre les deux precedentes
  zones     carte et fiche par zone (et toute la Norvege), periode des 3 derniers mois ou depuis janvier
  factors   ce qui peut faire basculer la prevision ; misses : pourquoi le modele s'est trompe recemment
"""
import calendar
import collections
import datetime as dt
import json
import math
import os
import statistics as S
from statistics import NormalDist

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
DATA = os.path.join(ROOT, 'data')
PHI = NormalDist().cdf
GUT, CV = 0.888, 0.27
MON = ['Jan', 'Feb', 'Mar', 'Apr', 'May', 'Jun', 'Jul', 'Aug', 'Sep', 'Oct', 'Nov', 'Dec']


def load(name):
    p = os.path.join(DATA, name)
    if not os.path.exists(p):
        return {}
    with open(p, encoding='utf-8') as f:
        return json.load(f)


def above(w, lo_gutted):
    """part de la biomasse au-dessus de lo_gutted kg vide, pour un poids moyen vif w"""
    s2 = math.log(1 + CV * CV)
    return 1 - PHI((math.log(lo_gutted / GUT) - (math.log(w) - s2 / 2) - s2) / math.sqrt(s2))


def sh(k, n):
    y, m = k // 100, k % 100 - 1 + n
    y += m // 12
    return y * 100 + m % 12 + 1


days = lambda k: calendar.monthrange(k // 100, k % 100)[1]
r1 = lambda v: None if v is None else round(v, 1)
r2 = lambda v: None if v is None else round(v, 2)
pct = lambda a, b: None if a is None or not b else round((a / b - 1) * 100, 1)


def quarters(stock_file, last):
    """Recolte au-dessus du seuil par trimestre : 4 annees pour Q1-Q4 de l'annee du registre et Q1-Q2 de la suivante."""
    X = load(stock_file)
    if not X:
        return None
    H = {s['k']: s['h6'] for s in X.get('stocks', []) if s.get('h6') is not None}
    # Prevision centrale : le stock de gros poissons d'aujourd'hui x ce que le meme stock a donne la saison derniere
    # (la Norvege ne suit plus le rythme 2019-2024 : generations en avance, pas de creux de printemps depuis deux saisons).
    # F_old garde l'ancienne regle (moyenne de toutes les annees passees), citee comme le cas « retour a l'ancien rythme ».
    F, F_old, F_norm = {}, {}, {}
    for f in (X.get('forecast') or []) + (X.get('forecast_ext') or []):
        for m in f.get('months', []):
            if m.get('fcst') is not None:
                F_old[m['k']] = m['fcst']
                if m.get('fcst_normal_tgc') is not None:      # croissance retombee au TGC moyen 2019-2025
                    F_norm[m['k']] = m['fcst_normal_tgc']
                F[m['k']] = m.get('fcst_last_season') if m.get('fcst_last_season') is not None else m['fcst']

    def q(y, n, src=None):
        src = F if src is None else src
        ks = [y * 100 + m for m in range(3 * n - 2, 3 * n + 1)]
        v = [H.get(k) if k <= last else src.get(k) for k in ks]
        if any(x is None for x in v):
            return None, False
        return round(sum(v), 1), any(k > last for k in ks)

    y0 = last // 100
    groups = []
    for (y, n) in [(y0, 1), (y0, 2), (y0, 3), (y0, 4), (y0 + 1, 1), (y0 + 1, 2)]:
        vals = [q(y - i, n)[0] for i in (3, 2, 1)]
        cur, fc = q(y, n)
        if cur is None:
            continue
        g = {'label': f'Q{n} {str(y)[2:]}', 'vals': vals + [cur], 'years': [y - 3, y - 2, y - 1, y], 'forecast': fc}
        if fc:
            g['old_pattern'] = q(y, n, F_old)[0]
            g['normal_tgc'] = q(y, n, F_norm)[0]
        groups.append(g)
    errs, recent = [], []
    for lab, t in (X.get('tests') or {}).items():
        nm = 'at 3 months' if lab == 'next 3 months' else lab.replace('months', 'at months')
        if t.get('mape_last_season') is not None:
            errs.append(f"{t['mape_last_season']:.0f} % {nm}")
        r = t.get('recent12') or {}
        if r.get('bias_last_season') is not None:
            recent.append(f"{nm}: {r['bias_last_season']:+.0f} % (old rule {r['bias']:+.0f} %)")
    return {'groups': groups, 'errors': errs, 'recent': recent, 'tests': X.get('tests') or {}}


def main_blocks():
    D = load('data.json')
    G = load('generations.json')
    if not D or not G:
        return None
    last = G['meta']['register']
    old, new = G['meta']['old'], G['meta']['new']
    L3 = [sh(last, -2), sh(last, -1), last]
    YTD = [k for k in range(last // 100 * 100 + 1, last + 1)]
    ly = lambda ks: [sh(k, -12) for k in ks]

    # --- registre par zone x generation x mois
    C = collections.defaultdict(dict)
    for c in D['cohort']:
        if c['po'] and c['weight_kg']:
            C[(c['po'], c['cohort'])][c['year'] * 100 + c['month']] = c
    tt = collections.defaultdict(lambda: [0.0, 0])
    for x in (D.get('bw_weekly') or {}).get('rows', []):
        if x.get('t') is None or not x.get('nt'):
            continue
        th = dt.date.fromisocalendar(x['y'], x['w'], 4)
        tt[(x['po'], th.year * 100 + th.month)][0] += x['t'] * x['nt']
        tt[(x['po'], th.year * 100 + th.month)][1] += x['nt']
    T = {k: v[0] / v[1] for k, v in tt.items() if v[1]}
    R = collections.defaultdict(lambda: [0.0, 0.0])
    for r in D['records']:
        k = r['year'] * 100 + r['month']
        R[(r['po'], k)][0] += r['dodfisk_stk'] or 0
        R[(r['po'], k)][1] += r['behfisk_stk'] or 0

    def tgc(gen, ks, zone=None):
        # meme calcul que build_generations.py : croissance corrigee des recoltes, des morts et des transferts
        num = den = 0.0
        for k in ks:
            for (po, gg), ser in C.items():
                if gg != gen or (zone and po != zone):
                    continue
                a, b = ser.get(sh(k, -1)), ser.get(k)
                t = T.get((po, k))
                if not a or not b or not a['stock'] or not b['stock'] or a['stock'] < 2e5 or not t or t < 1 or a['weight_kg'] < 0.3:
                    continue
                dead = (b.get('dead_stk') or 0) + (b.get('loss_stk') or 0)
                prod = b['stock'] * b['weight_kg'] - a['stock'] * a['weight_kg'] + (b.get('harv_kg') or 0) + dead * (a['weight_kg'] + b['weight_kg']) / 4
                gap = b['stock'] - a['stock'] + (b.get('harv_stk') or 0) + dead
                prod += -gap * 0.15 if gap > 0 else -gap * (a['weight_kg'] + b['weight_kg']) / 2
                gf = prod / ((a['stock'] + b['stock']) / 2)
                w0 = a['weight_kg']
                if w0 + gf <= 0:
                    continue
                v = ((w0 + gf) ** (1 / 3) - w0 ** (1 / 3)) * 10000 / (t * days(k))
                if -1 < v < 6:
                    num += v * t * days(k) * a['stock']
                    den += t * days(k) * a['stock']
        return r2(num / den) if den else None

    def temp(ks, zone=None):
        zs = [zone] if zone else range(1, 14)
        v = [T[(z, k)] for z in zs for k in ks if (z, k) in T]
        if not v:
            return None
        if zone:
            return r1(S.mean(v))
        # Norvege : moyenne des zones ponderee par le nombre de poissons de la generation
        w = {z: sum((C.get((z, old), {}).get(k) or {}).get('stock') or 0 for k in ks) for z in zs}
        tot = sum(w[z] for z in zs if any((z, k) in T for k in ks))
        return r1(sum(w[z] * S.mean([T[(z, k)] for k in ks if (z, k) in T]) for z in zs if any((z, k) in T for k in ks)) / tot) if tot else None

    def mort(ks, zone=None):
        zs = [zone] if zone else list(range(0, 14))
        stock = sum(R[(z, k)][1] for z in zs for k in ks) / len(ks)
        if zone and stock < 2e6:      # trop peu de poissons pour un taux qui ait du sens
            return None
        return r1(100 * sum(R[(z, k)][0] for z in zs for k in ks) / stock) if stock else None

    def hage(ks, zone=None):
        n = s = 0.0
        for k in ks:
            for (po, gg), ser in C.items():
                if zone and po != zone:
                    continue
                c = ser.get(k)
                if c and c['harv_stk'] and c['age_months'] is not None:
                    n += c['harv_stk']
                    s += c['harv_stk'] * c['age_months']
        return r1(s / n) if n > 1e5 else None

    def state(gen, k, zone=None):
        n = b = b5 = b6 = 0.0
        for (po, gg), ser in C.items():
            if gg != gen or (zone and po != zone):
                continue
            c = ser.get(k)
            if c and c['stock']:
                bio = c['stock'] * c['weight_kg'] * GUT / 1e6
                n += c['stock']
                b += bio
                b5 += bio * above(c['weight_kg'], 5)
                b6 += bio * above(c['weight_kg'], 6)
        if not n:
            return {}
        return {'fish': round(n / 1e6, 1), 'w': r2(b / GUT * 1e6 / n), 's5': round(100 * b5 / b) if b else None, 's6kt': r1(b6)}

    names = load('no_zones_map.json').get('names', {})
    zones = []
    for z in [0] + list(range(1, 14)):
        zz = z or None
        a, b = state(old, last, zz), state(old - 1, sh(last, -12), zz)
        if not a:
            continue
        per = {}
        for key, ks in (('recent', L3), ('ytd', YTD)):
            per[key] = {'tgc': [tgc(old, ks, zz), tgc(old - 1, ly(ks), zz)], 'temp': [temp(ks, zz), temp(ly(ks), zz)],
                        'mort': [mort(ks, zz), mort(ly(ks), zz)], 'hage': [hage(ks, zz), hage(ly(ks), zz)]}
        zones.append({'po': z, 'name': 'All Norway' if not z else f"Zone {z} · {names.get(str(z), '')}",
                      'fish': [a.get('fish'), b.get('fish')], 'w': [a.get('w'), b.get('w')], 's5': [a.get('s5'), b.get('s5')],
                      's6kt': [a.get('s6kt'), b.get('s6kt')], **per})
    span3 = f'{MON[L3[0] % 100 - 1]}–{MON[last % 100 - 1]}'

    # --- 6 et 5 kg+ par trimestre
    six, five = quarters('six_stock.json', last), quarters('five_stock.json', last)

    # --- qualites (Mattilsynet)
    Q = (load('no_extra.json').get('quality') or {})
    grades = None
    if Q.get('ytd'):
        rows = [{'year': y['y'], 'vol': y['vol'], 'prod_kt': y.get('prod_kt'), 'prod_pct': y.get('prod')} for y in Q['ytd'] if y.get('prod_kt') is not None]
        if rows:
            cur = rows[-1]
            worst = max(rows[-4:-1], key=lambda x: x['prod_pct']) if len(rows) > 3 else None
            note = ''
            if worst and worst['prod_pct'] > cur['prod_pct']:
                extra = cur['vol'] * worst['prod_pct'] / 100 - cur['prod_kt']
                note = (f"At the {worst['year']} rate ({worst['prod_pct']:.1f} %), {extra:.0f} kt more would have been downgraded "
                        f"this year.")
            grades = {'span': Q.get('ytd_span', ''), 'rows': rows, 'note': note, 'source': 'Mattilsynet, salmon and trout together'}

    # --- smolts
    N = collections.defaultdict(lambda: [0.0, 0.0])
    for r in D['records']:
        N[r['year']][1] += r['smolt_stk'] or 0
        if r['month'] <= last % 100:
            N[r['year']][0] += r['smolt_stk'] or 0
    E = collections.defaultdict(list)
    for c in D['cohort']:
        if c['stock'] and c['stock'] > 2e5 and c['age_months'] is not None and 1 <= c['age_months'] <= 3 and c['weight_kg']:
            E[c['cohort']].append((c['weight_kg'], c['stock']))
    smolt = []
    for y in range(last // 100 - 7, last // 100 + 1):
        if y not in N:
            continue
        e = E.get(y) or []
        tot = sum(b for _, b in e)
        smolt.append({'year': y, 'to_month': round(N[y][0] / 1e6), 'full_year': round(N[y][1] / 1e6) if y < last // 100 else None,
                      'w': r2(sum(a * b for a, b in e) / tot) if tot else None, 'share1kg': round(100 * sum(b for a, b in e if a >= 1) / tot) if tot else None})

    # --- TGC toutes generations, 12 mois
    SX = {s['k']: s for s in load('six_stock.json').get('stocks', [])}
    tgcm = [{'label': MON[sh(last, -i) % 100 - 1][0], 'cur': SX.get(sh(last, -i), {}).get('tgc'), 'ly': SX.get(sh(last, -i - 12), {}).get('tgc')} for i in range(11, -1, -1)]

    # --- croissance par mois
    tr = G.get('traj', {})
    nm = last % 100

    def gw(g, off):
        t = tr.get(str(g)) or []
        return [x[1] for x in t[off:off + nm]]
    growth = {'labels': [MON[i][0] for i in range(nm)],
              'harvest': {'title': f'G{old}', 'series': [{'name': f'G{old - 2}', 'vals': gw(old - 2, 12)}, {'name': f'G{old - 1}', 'vals': gw(old - 1, 12)}, {'name': f'G{old}', 'vals': gw(old, 12)}]},
              'growing': {'title': f'G{new}', 'series': [{'name': f'G{new - 2}', 'vals': gw(new - 2, 0)}, {'name': f'G{new - 1}', 'vals': gw(new - 1, 0)}, {'name': f'G{new}', 'vals': gw(new, 0)}]}}

    # --- pourquoi le modele s'est trompe : plus grand ecart des 18 derniers mois, de chaque signe
    misses = []
    rows6 = ((load('six_stock.json').get('tests') or {}).get('next 3 months') or {}).get('rows', [])
    rows6 = [{**x, 'fcst': x.get('last_season', x['fcst'])} for x in rows6 if x.get('actual') and x['k'] >= sh(last, -20)]   # methode affichee : derniere saison
    hw = {k: v.get('harvest_w_gutted') for k, v in SX.items()}
    natm = lambda k: mort([k])
    for sign in (-1, 1):
        cand = sorted([x for x in rows6 if sign * (x['fcst'] / x['actual'] - 1) > 0.08], key=lambda x: x['k'])
        if not cand:
            continue
        run = [cand[-1]]          # le dernier episode : mois consecutifs seulement
        for x in reversed(cand[:-1]):
            if sh(x['k'], 1) == run[0]['k']:
                run.insert(0, x)
            else:
                break
        cand = run
        lo = min(sign * (x['fcst'] / x['actual'] - 1) for x in cand) * 100
        hi = max(sign * (x['fcst'] / x['actual'] - 1) for x in cand) * 100
        ks = sorted({sh(x['k'], j) for x in cand for j in (1, 2, 3)})
        k0, k1 = ks[0], ks[-1]
        hwr = [hw[k] / hw[sh(k, -12)] - 1 for k in ks if hw.get(k) and hw.get(sh(k, -12))]
        mo = [natm(k) for k in ks]
        mo_ly = [natm(sh(k, -12)) for k in ks]
        mo, mo_ly = [m for m in mo if m], [m for m in mo_ly if m]
        tg = [SX[k]['tgc'] / SX[sh(k, -12)]['tgc'] - 1 for k in ks if SX.get(k, {}).get('tgc') and SX.get(sh(k, -12), {}).get('tgc')]
        span = f'{MON[k0 % 100 - 1]} {k0 // 100}–{MON[k1 % 100 - 1]} {k1 // 100}'
        why = []
        if hwr:
            why.append(f'harvest weights {100 * S.mean(hwr):+.0f} % on a year')
        if tg:
            why.append(f'growth per degree-day {100 * S.mean(tg):+.0f} %')
        if mo and mo_ly:
            why.append(f'mortality {S.mean(mo):.1f} % a month against {S.mean(mo_ly):.1f} %')
        rng = f'{lo:.0f} %' if round(lo) == round(hi) else f'{lo:.0f}–{hi:.0f} %'
        misses.append({'end': k1, 'title': f"{span}: {rng} too {'low' if sign < 0 else 'high'}",
                       'text': 'Over these months: ' + ', '.join(why) + '.' if why else ''})

    misses.sort(key=lambda m: -m['end'])

    # --- facteurs
    factors = [{'dir': f['dir'], 'label': f['label'], 'value': f"{f['now']} vs {f['ly']}", 'why': f['why']} for f in G.get('factors', []) if f.get('id') != 'base']
    if grades and len(grades['rows']) > 1:
        a, b = grades['rows'][-1], grades['rows'][-2]
        factors.insert(2, {'dir': 'up' if a['prod_pct'] < b['prod_pct'] else 'down', 'label': f"Grades, {grades['span']}",
                           'value': f"{a['prod_pct']:.1f} % production grade vs {b['prod_pct']:.1f} %",
                           'why': 'More fish sold as superior or ordinary' if a['prod_pct'] < b['prod_pct'] else 'More fish downgraded'})

    # --- le point de la situation (regles)
    pts = []
    st, oly = G['state']['old'], G['state']['old_ly']
    if six and six['groups']:
        fc = [g for g in six['groups'] if g['forecast']]
        if fc:
            a = fc[0]
            best = all(a['vals'][3] > v for v in a['vals'][:3] if v)
            pts.append(f"Big fish: 6 kg+ expected at {a['vals'][3]:.0f} kt in {a['label']} ({a['vals'][2]:.0f} kt a year earlier, "
                       f"{a['vals'][1]:.0f} kt two years earlier)" + (', the highest in four years.' if best else '.'))
            if five:
                f5 = [g for g in five['groups'] if g['label'] == a['label']]
                if f5:
                    pts[-1] += f" 5 kg+ at {f5[0]['vals'][3]:.0f} kt ({f5[0]['vals'][2]:.0f} kt)."
            if len(fc) > 2:
                z = fc[-1]
                ch = pct(z['vals'][3], z['vals'][2])
                pts.append(f"Then: {fc[1]['label']} {fc[1]['vals'][3]:.0f} kt ({fc[1]['vals'][2]:.0f} kt a year earlier) and {z['label']} "
                           f"{z['vals'][3]:.0f} kt ({z['vals'][2]:.0f} kt): " + ('no spring gap in sight.' if ch >= 0 else 'a dip in spring.'))
            pts.append("Method: today's stock of big fish times what the same stock gave last season. Norway no longer follows its "
                       "2019–2024 pattern (generations ahead, no spring gap for two seasons), so the forecast is not tied to those years.")
            if all(g.get('old_pattern') for g in fc):
                pts.append('If the old pattern came back: ' + ', '.join(f"{g['label']} {g['old_pattern']:.0f} kt" for g in fc)
                           + ' of 6 kg+, with a dip in spring. Each new register says which path we are on.')
            if all(g.get('normal_tgc') for g in fc):
                pts.append('If growth fell back to its 2019–2025 average (TGC, growth per degree-day): '
                           + ', '.join(f"{g['label']} {g['normal_tgc']:.0f} kt ({pct(g['normal_tgc'], g['vals'][2]):+.0f} % on a year)" for g in fc)
                           + ' of 6 kg+. Fewer than the forecast, still more big fish than last year.')
    W = load('growth_watch.json')
    if W.get('growth') and W.get('months'):
        gw_, mw_, yw_ = W['growth'][-1], W['months'][-1], W.get('year') or {}
        l3 = [x for x in W['growth'][-3:] if x.get('big_mort') is not None and x.get('big_mort_2019_2025') is not None]
        pts.append(f"First thing to watch, growth: TGC {gw_['tgc']:.2f} in {gw_['label']} against {gw_['tgc_2019_2025']:.2f} on average in 2019–2025 ({gw_['vs_normal']:+.0f} %)"
                   + (f"; over three months fish of 3 kg and more lose {sum(x['big_mort'] for x in l3) / len(l3):.1f} % a month against {sum(x['big_mort_2019_2025'] for x in l3) / len(l3):.1f} % usually." if l3 else '.'))
        pts.append(f"Tonnes against fish: {mw_['label']} harvest {mw_['kt_chg']:+.0f} % in tonnes but {mw_['fish_chg']:+.0f} % in number of fish, at {mw_['w']:.2f} kg gutted against {mw_['w_ly']:.2f} kg."
                   + (f" {yw_['label']}: {yw_['kt_chg']:+.1f} % in tonnes, {yw_['fish_chg']:+.1f} % in fish: the extra volume is weight, not fish." if yw_.get('kt_chg') is not None else ''))
    t3 = G.get('tgc', {})
    nat = zones[0] if zones and zones[0]['po'] == 0 else None
    why = f"Why: G{old} weighs {st['w']:.2f} kg against {oly['w']:.2f} kg"
    if t3.get('old_3m') and t3.get('old_ly_3m'):
        why += f", and grows {pct(t3['old_3m'], t3['old_ly_3m']):.0f} % faster per degree-day"
    if nat and nat['recent']['hage'][0] and nat['recent']['hage'][1]:
        why += f"; fish reach harvest after {nat['recent']['hage'][0]:.1f} months at sea against {nat['recent']['hage'][1]:.1f}"
    pts.append(why + '.')
    if grades:
        a = grades['rows'][-1]
        pts.append(f"Grades: {a['prod_pct']:.1f} % production grade in {grades['span']} ({a['prod_kt']:.0f} kt). " + grades['note'])
    if len(smolt) > 1:
        a, b = smolt[-1], smolt[-2]
        low = all(a['to_month'] <= s['to_month'] for s in smolt)
        pts.append(f"Smolts: {a['to_month']} M put to sea Jan–{MON[nm - 1]} ({pct(a['to_month'], b['to_month']):+.0f} %)"
                   + (', the fewest in these years' if low else '') + f", but heavier: {a['w']:.2f} kg after 1–3 months at sea against "
                   f"{smolt[0]['w']:.2f} kg in {smolt[0]['year']}.")
    oh = load('six_stock.json').get('out_of_history') or {}
    if misses and oh.get('tgc_vs_normal'):
        m0 = misses[0]['title'].split(': ')
        pts.append(f"Risk: the last miss of the 6 kg+ forecast was {m0[1]} ({m0[0]}). Growth is near the top of past years: the forecast needs it to stay there.")

    # --- fermiers : recolte attendue des deux prochains mois et part de gros poissons (big_fish.json)
    BF = load('big_fish.json')
    farmers = None
    if BF.get('ranking'):
        R = BF['ranking']
        cyc = {(c['po'], c['co']): c for c in (BF.get('cycles') or {}).get('farmers', [])}
        cap = {(z['po'], c['co']): c.get('cap') for z in BF.get('zones', []) for c in z.get('companies', [])}

        def row(co, x, po):
            t5 = (x.get('t56') or 0) + (x.get('t6') or 0)
            c = cyc.get((po, co)) or {}
            mtb = cap.get((po, co))
            if co.isupper():
                co = ' '.join(w.capitalize() for w in co.replace(' AS', '').replace(' ASA', '').split())
            return {'co': co, 'harvest_t': x.get('harvest_t'), 't5': t5, 't6': x.get('t6'),
                    's5': round(100 * t5 / x['harvest_t']) if x.get('harvest_t') else None,
                    'sites': x.get('sites'), 'age': c.get('active_age'), 'cycle': c.get('median'), 'due': c.get('due_2m'),
                    'mtb': mtb, 'pd': x.get('pd_sites') or 0, 'ila': x.get('ila_sites') or 0}
        by = {'0': [row(f['co'], f, 0) for f in R.get('farmers', [])]}
        for f in R.get('farmers', []):
            for z in f.get('zones', []):
                by.setdefault(str(z['po']), []).append(row(f['co'], z, z['po']))
        for k in by:
            by[k] = sorted([x for x in by[k] if x['harvest_t']], key=lambda x: -x['t5'])[:15]
        ms = R.get('months') or []
        span = f"{MON[ms[0] % 100 - 1]}–{MON[ms[-1] % 100 - 1]} {ms[-1] // 100}" if ms else ''
        nor = R.get('norway') or []
        tot = {k: sum(m.get(k) or 0 for m in nor) for k in ('harvest_t', 't56', 't6', 'ly_harvest_t', 'ly_t56', 'ly_t6')}
        farmers = {'span': span, 'by_zone': by,
                   'norway': {'harvest_t': tot['harvest_t'], 't5': tot['t56'] + tot['t6'], 't6': tot['t6'],
                              'ly_t5': tot['ly_t56'] + tot['ly_t6'], 'ly_t6': tot['ly_t6']},
                   'note': ('Expected harvest of the next two months and its size mix, site by site: age of each site from its '
                            'fallow history (BarentsWatch), zone growth curve, measured harvest chance by age, size spread. '
                            'Stock per site is not public: tonnes are model estimates. Time at sea: average age of the active '
                            'sites, in months. Cycle: median length of completed cycles since 2023. This site model and the '
                            'register estimate above do not give the same totals: read it for who harvests big fish, '
                            'not for how much in all.')}

    rel = []
    if six:
        rel.append('6 kg+: average error ' + ', '.join(six['errors']) + '.')
    if five:
        rel.append('5 kg+: ' + ', '.join(five['errors']) + '.')
    if six and six.get('recent'):
        rel.append('Over the last 12 forecasts this method ran ' + ', '.join(six['recent'])
                   + ': closer than the old rule built on the 2019–2024 average, still a little low.')
    return {
        'register': G['meta'].get('register_label'), 'old': old, 'new': new, 'span_recent': span3,
        'insight': {'title': f"Where things stand · {G['meta'].get('register_label')} register", 'points': pts},
        'six': six and {'title': '6 kg+ harvested by quarter', 'note': 'kt gutted, estimated from the register', 'groups': six['groups']},
        'five': five and {'title': '5 kg+ harvested by quarter', 'note': 'kt gutted, estimated from the register', 'groups': five['groups']},
        'reliability': ' '.join(rel), 'misses': misses,
        'what_is_6kg': ("Not weighed: each month's harvest by zone and generation, at its average weight, spread over sizes "
                        "with a usual spread (lognormal, CV 0.27). The share of 6 kg+ in spot sales is the check."),
        'grades': grades, 'smolt': smolt, 'tgc': tgcm, 'growth': growth,
        # Le decoupage par eleveur n'est plus affiche : la taille des poissons n'est publiee que par zone, et la repartition du
        # modele entre eleveurs ne fait guere mieux qu'un partage a la capacite (12,4 contre 13,4 points d'erreur).
        'map': load('no_zones_map.json'), 'zones': zones, 'factors': factors, 'farmers': None,
    }


if __name__ == '__main__':
    b = main_blocks()
    print(json.dumps(b, ensure_ascii=False, indent=1)[:6000])
