#!/usr/bin/env python3
"""
Gros poissons (5 kg+ et 6 kg+) par pays et par trimestre, avec une prevision jusqu'au 2e trimestre de l'annee suivante.

    python3 scripts/build_big_fish_global.py      -> data/big_fish_global.json   (onglet « Big fish » de l'app)

Tout vient de fichiers deja dans le depot (data/, et farming/donnees_ca/dfo/ pour le Canada ; aucun appel exterieur,
Python standard). Tonnes : milliers de tonnes videes.
Chaque pays a sa methode, et son niveau de confiance est ecrit dans le fichier (measured / estimated / rough / theoretical) :

  Norvege   estimated  registre de la biomasse, zone x generation x mois, au poids moyen de recolte reparti par calibre
                       (six_stock.json, five_stock.json) ; prevision = regle du stock de gros poissons, testee depuis 2021.
  Feroe     measured   recolte par semaine et par calibre publiee par HFS (faroe_hfs.json, size_quarters) ; prevision =
                       volumes de l'an dernier (plan de recolte stable) x part du meme trimestre sur trois ans, ramenee
                       a mi-chemin de l'ecart observe sur le trimestre en cours.
  Chili     estimated  recolte mensuelle d'atlantique (Subpesca) x part de 6 kg+ du poisson entier exporte (douanes,
                       calibre ecrit sur chaque declaration), ramenee au niveau des poids de recolte publies par
                       Camanchaca et Multi X ; prevision = recolte au rythme recent x part de l'an dernier x evolution
                       de la part sur six mois.
  Islande   estimated  rapports mensuels des fermes (MAST) : poissons sortis de chaque site x poids moyen du site, reparti
                       par calibre ; prevision = 6 kg+ de l'an dernier x stock actuel de la classe de poids qui les
                       fournira (5 kg+ pour les trois prochains mois, 4 kg+ ensuite, 3 kg+ pour le trimestre d'apres).
  Ecosse    rough      aucune statistique de calibre par mois. Part annuelle tiree de l'enquete officielle (tonnes et
                       poids moyen par stade de recolte), appliquee a la recolte ; trimestres au profil des exportations.
  Canada    theoretical aucune statistique de taille, de poids moyen ni de nombre de poissons. Colombie-Britannique :
                       stade declare par chaque ferme chaque mois (DFO) x courbe de croissance par degres-jours, calee sur
                       un poids de recolte type publie ; cote atlantique : part fixe. Hypotheses dans big_six_manual.json.

Le fichier garde aussi, par pays, les faits qui expliquent la tendance (biologie, temps en mer, traitements, stock en mer) :
ils servent au texte par pays, ecrit par regles ici puis reecrit par Claude (build_big_fish_brief.py).
"""
import collections
import datetime as dt
import json
import math
import os
import statistics as S
from statistics import NormalDist

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
DATA = os.path.join(ROOT, 'data')
OUT = os.path.join(DATA, 'big_fish_global.json')
PHI = NormalDist().cdf
GUT, CV = 0.888, 0.27
MON = ['Jan', 'Feb', 'Mar', 'Apr', 'May', 'Jun', 'Jul', 'Aug', 'Sep', 'Oct', 'Nov', 'Dec']


def load(name):
    p = os.path.join(DATA, name)
    if not os.path.exists(p):
        return {}
    with open(p, encoding='utf-8') as f:
        return json.load(f)


def above(w_live, lo_gutted):
    """part de la biomasse au-dessus de lo_gutted kg vide, pour un poids moyen vif w_live (loi log-normale, CV 0,27)"""
    if not w_live or w_live <= 0:
        return 0.0
    s2 = math.log(1 + CV * CV)
    return 1 - PHI((math.log(lo_gutted / GUT) - (math.log(w_live) - s2 / 2) - s2) / math.sqrt(s2))


def qk(k):
    """202611 -> '2026Q4'"""
    return f'{k // 100}Q{(k % 100 - 1) // 3 + 1}'


def qshift(q, n):
    y, i = int(q[:4]), int(q[5]) - 1 + n
    return f'{y + i // 4}Q{i % 4 + 1}'


def months_of(q):
    y, n = int(q[:4]), int(q[5])
    return [y * 100 + m for m in range(3 * n - 2, 3 * n + 1)]


r1 = lambda v: None if v is None else round(v, 1)
pct = lambda a, b: None if a is None or not b else round((a / b - 1) * 100, 1)


# ------------------------------------------------------------------ Norvege

def norway():
    res = {}
    last = None
    tot = {}
    for key, name in (('q6', 'six_stock.json'), ('q5', 'five_stock.json')):
        X = load(name)
        if not X:
            return None
        last = X['meta']['register']
        act = {s['k']: s['h6'] for s in X['stocks'] if s.get('h6') is not None}
        if key == 'q6':
            for s in X['stocks']:
                if s.get('h6') and s.get('share6'):
                    tot[s['k']] = s['h6'] / s['share6'] * 100
        # prevision centrale = stock d'aujourd'hui x rapports de la derniere saison ; l'ancienne regle (moyenne 2019-2024) reste citee
        FM = [m for f in (X.get('forecast') or []) + (X.get('forecast_ext') or []) for m in f.get('months', []) if m.get('fcst') is not None]
        fc = {m['k']: (m.get('fcst_last_season') if m.get('fcst_last_season') is not None else m['fcst']) for m in FM}
        res[key + '_old'] = {m['k']: m['fcst'] for m in FM}
        Q = {}
        for q in sorted({qk(k) for k in list(act) + list(fc)}):
            v = [act.get(k) if k <= last else fc.get(k) for k in months_of(q)]
            if all(x is not None for x in v):
                Q[q] = round(sum(v), 1)
        res[key] = Q
    fcq = sorted(q for q in res['q6'] if max(months_of(q)) > last)
    act6 = {s_['k']: s_['h6'] for s_ in load('six_stock.json').get('stocks', []) if s_.get('h6') is not None}
    G = load('generations.json')
    st, oly = (G.get('state') or {}).get('old') or {}, (G.get('state') or {}).get('old_ly') or {}
    tg = G.get('tgc') or {}
    Qg = (load('no_extra.json').get('quality') or {}).get('ytd') or []
    X6 = load('six_stock.json')
    facts = {
        'register_month': f'{MON[last % 100 - 1]} {last // 100}',
        'generation_in_harvest': {'fish_left_m': st.get('n'), 'a_year_earlier': oly.get('n'), 'avg_weight_kg': st.get('w'), 'weight_a_year_earlier': oly.get('w'),
                                  'stock_above_5kg_kt': st.get('b5'), 'stock_above_5kg_a_year_earlier': oly.get('b5')},
        'tgc_last_3_months': [tg.get('old_3m'), tg.get('old_ly_3m')],
        'mortality_pct_month': G.get('mort'),
        'production_grade_pct_q1_q3': [{'year': x['y'], 'pct': x['prod'], 'kt': x.get('prod_kt')} for x in Qg[-3:]],
        'smolts': G.get('smolt'),
        'forecast_errors_pct': {k: v.get('mape') for k, v in (X6.get('tests') or {}).items()},
        'spot_share_6kg': (X6.get('spot') or [])[-1:],
        'forecast_method': "today's stock of big fish times what the same stock gave last season; not tied to the 2019-2024 average, because Norway has had no spring gap in big fish for two seasons",
        'if_old_2019_2024_pattern_came_back_6kg_kt': {qk(k): None for k in []} or {q_: round(sum(res['q6_old'].get(k, 0) if k > last else act6.get(k, 0) for k in months_of(q_)), 1) for q_ in fcq},
        'recent_bias_pct_last_12_forecasts': {k: v.get('recent12') for k, v in (X6.get('tests') or {}).items()},
        'factors': [{k: f[k] for k in ('label', 'now', 'ly', 'dir', 'why')} for f in G.get('factors', [])],
    }
    harvest = {}
    for k, v in tot.items():
        harvest.setdefault(qk(k), []).append(v)
    old6 = facts['if_old_2019_2024_pattern_came_back_6kg_kt']
    return {'id': 'NO', 'name': 'Norway', 'quality': 'estimated', 'q6': res['q6'], 'q5': res['q5'], 'forecast': fcq, 'old_pattern6': old6,
            'harvest': {q: round(sum(v), 1) for q, v in harvest.items() if len(v) == 3},
            'method': ('Biomass register, every zone and generation each month: the harvest at its average weight, spread over sizes. '
                       "Forecast: today's stock of big fish times what the same stock gave last season, because Norway no longer "
                       'follows its 2019–2024 pattern. Checked against each new register.'),
            'facts': facts}


# ------------------------------------------------------------------ Feroe

def faroe():
    H = load('faroe_hfs.json')
    SQ = H.get('size_quarters') or []
    if not SQ:
        return None
    q6 = {x['q']: x['t6'] for x in SQ}
    q5 = {x['q']: x['t5'] for x in SQ}
    kt = {x['q']: x['kt'] for x in SQ}
    cur = SQ[-1]
    fcq = []
    W = {}
    for r in H.get('weekly', []):
        for y in r:
            if y != 'w' and r[y]:
                W[(int(y), r['w'])] = r[y]
    LY, LW = H['meta']['LY'], H['meta']['LW']
    sh = lambda q, d: d.get(q, 0) / kt[q] if kt.get(q) else None
    if cur['weeks'] < 13:
        # trimestre en cours : semaines connues + semaines restantes au volume de l'an dernier et a la part observee
        q = cur['q']
        rest = sum((W.get((LY - 1, w)) or {}).get('kt', 0) for w in range(LW + 1, 53) if (w - 1) // 13 + 1 == int(q[5]) or (w > 52 and q[5] == '4'))
        q6[q] = round(cur['t6'] + rest * cur['t6'] / cur['kt'], 2)
        q5[q] = round(cur['t5'] + rest * cur['t5'] / cur['kt'], 2)
        kt[q] = round(cur['kt'] + rest, 2)
        fcq.append(q)
    base = cur['q']
    gap = {}
    for d, key in ((q6, 6), (q5, 5)):
        prev = [sh(qshift(base, -4 * i), d) for i in (1, 2, 3)]
        prev = [p for p in prev if p]
        gap[key] = (sh(base, d) / S.mean(prev)) ** 0.5 if prev and sh(base, d) else 1.0
    for n in (1, 2):
        q = qshift(base, n)
        ly = qshift(q, -4)
        if ly not in kt:
            continue
        kt[q] = kt[ly]
        for d, key in ((q6, 6), (q5, 5)):
            prev = [sh(qshift(q, -4 * i), d) for i in (1, 2, 3)]
            prev = [p for p in prev if p]
            d[q] = round(kt[q] * S.mean(prev) * gap[key], 2)
        fcq.append(q)
    # faits : poids, poux, traitements (totaux nationaux seulement), temps en mer, sites
    L = {}
    for r in H.get('lice', []):
        for y in r:
            if y != 'w' and r[y]:
                L[(int(y), r['w'])] = r[y]['m']
    lq = lambda y, q: r1(S.mean([L[(y, w)] for w in range(13 * q - 12, 13 * q + 1) if (y, w) in L]) * 100) if any((y, w) in L for w in range(13 * q - 12, 13 * q + 1)) else None
    T = {m['k']: m['kd'] + m['bath'] + m['feed'] for m in H.get('med', [])}
    tq = collections.defaultdict(int)
    for k, v in T.items():
        tq[qk(k)] += v
    # lien traitements -> poids : anomalie du poids moyen mensuel contre les traitements des trois mois precedents
    M = collections.defaultdict(lambda: [0.0, 0.0])
    for (y, w), v in W.items():
        d = dt.date.fromisocalendar(y, min(w, 52), 4)
        M[d.year * 100 + d.month][0] += v['kt'] * 1e6
        M[d.year * 100 + d.month][1] += v['n'] * 1e3
    mw = {k: v[0] / v[1] for k, v in M.items() if v[1]}
    ks = sorted(T)
    xs, ys = [], []
    for i, k in enumerate(ks):
        same = [mw[kk] for kk in (k - 200, k - 100, k, k + 100, k + 200) if kk in mw]
        if i >= 2 and k in mw and len(same) >= 3:
            xs.append(T[ks[i]] + T[ks[i - 1]] + T[ks[i - 2]])
            ys.append(mw[k] - S.mean(same))
    corr = round(S.correlation(xs, ys), 2) if len(xs) > 8 else None
    sites = [s for s in H.get('sites', []) if s.get('fish')]
    by_start = collections.defaultdict(float)
    for s in sites:
        if s.get('hstart'):
            by_start[qk(int(s['hstart'][:4]) * 100 + int(s['hstart'][5:7]))] += s['fish'] / 1e6
    bkq = (H.get('bk') or {}).get('quarters') or []
    yq = int(base[:4])
    facts = {
        'last_week': H['meta'].get('last_week'),
        'avg_harvest_weight_kg_gutted_by_quarter': {x['q']: x['w'] for x in SQ[-8:]},
        'share_6kg_plus_pct_by_quarter': {x['q']: round(100 * x['t6'] / x['kt']) for x in SQ[-8:] if x['kt']},
        'lice_adult_females_per_100_fish_by_quarter': {f'{y}Q{q}': lq(y, q) for y in (yq - 1, yq) for q in (1, 2, 3, 4) if lq(y, q) is not None},
        'delousing_treatments_national_by_quarter': dict(sorted(tq.items())[-8:]),
        'treatments_vs_weight': {'correlation': corr, 'months': len(xs),
                                 'reading': 'correlation between treatments of the three previous months and the anomaly of the average harvest weight; '
                                            'positive means months with more treatments had HEAVIER fish (big, older fish carry more lice and are treated more), '
                                            'so national data do not show treatments shrinking the fish'},
        'months_at_sea_last_cycles_by_farmer': [{'farmer': c['co'], 'last_cycles': c.get('tas'), 'cycles_before': c.get('tas_prev')} for c in H.get('comp', [])],
        'tgc_last_cycles_by_farmer': [{'farmer': c['co'], 'tgc': (c.get('tgc') or {}).get('tgc'), 'before': (c.get('tgc_prev') or {}).get('tgc')} for c in H.get('comp', [])],
        'fish_at_sea_m': r1(sum(s['fish'] for s in sites) / 1e6),
        'fish_at_sea_by_expected_harvest_start_m': {k: r1(v) for k, v in sorted(by_start.items())},
        'bakkafrost_smolt_weight_g': [{'q': x['q'], 'g': x['sg']} for x in bkq[-8:] if x.get('sg')],
        'harvest_plan': 'Bakkafrost, most of Faroese salmon, plans the same Faroese harvest in 2027 as in 2026, spread more evenly over the year.',
    }
    return {'id': 'FO', 'name': 'Faroe Islands', 'quality': 'measured', 'q6': q6, 'q5': q5, 'forecast': fcq, 'harvest': kt,
            'method': ('Measured: weekly harvest by size class published by the Faroese farmers (HFS), gutted weight. Forecast: last '
                       "year's volumes (flat harvest plan) with the usual size mix of the quarter, pulled halfway towards the "
                       'current shortfall. Rough beyond one quarter.'),
            'facts': facts}


# ------------------------------------------------------------------ Islande

def iceland():
    D = load('iceland_mast.json')
    O = load('iceland_outlook.json')
    if not D.get('sites'):
        return None
    nat = {int(x['m'][:4]) * 100 + int(x['m'][5:7]): x for x in D['national']}
    by = collections.defaultdict(list)
    for s in D['sites']:
        by[s['site']].append(s)
    est = collections.defaultdict(lambda: [0.0, 0.0, 0.0])    # mois -> [t, t x part 5+, t x part 6+] avant correction
    rows = collections.defaultdict(list)
    for L in by.values():
        L.sort(key=lambda x: x['m'])
        for a, b in zip(L, L[1:]):
            if b.get('out') and a.get('fish') and a.get('bio_t'):
                w = a['bio_t'] * 1000 / a['fish']
                rows[int(b['m'][:4]) * 100 + int(b['m'][5:7])].append((b['out'] * w / 1000, w))
    sh6, sh5 = {}, {}
    for k, R in rows.items():
        t = sum(x[0] for x in R)
        if not t or k not in nat or not nat[k]['harvest_t']:
            continue
        # les poissons recoltes sont plus lourds que la moyenne du site : ecart mesure entre la recolte nationale et la notre
        hf = min(1.25, max(1.0, nat[k]['harvest_t'] / t))
        sh6[k] = sum(x[0] * above(x[1] * hf, 6) for x in R) / t
        sh5[k] = sum(x[0] * above(x[1] * hf, 5) for x in R) / t
    last = max(nat)
    q6, q5, kt = {}, {}, {}
    for q in sorted({qk(k) for k in nat if k >= 202301}):
        ms = months_of(q)
        if not all(m in nat for m in ms):
            continue
        # MAST publie la recolte en poids vif (les exportations, videes, en font 0,85 a 0,88) : x 0,888
        kt[q] = round(sum(nat[m]['harvest_t'] for m in ms) * GUT / 1000, 2)
        if all(m in sh6 for m in ms):
            q6[q] = round(sum(nat[m]['harvest_t'] * sh6[m] for m in ms) * GUT / 1000, 2)
            q5[q] = round(sum(nat[m]['harvest_t'] * sh5[m] for m in ms) * GUT / 1000, 2)
    filled = []
    for q in list(kt):          # trimestres sans rapport de site : part moyenne du meme trimestre des autres annees
        if q not in q6:
            same = [x for x in q6 if x[5] == q[5]]
            if same:
                q6[q] = round(kt[q] * S.mean(q6[x] / kt[x] for x in same), 2)
                q5[q] = round(kt[q] * S.mean(q5[x] / kt[x] for x in same), 2)
                filled.append(q)
    st, sly = (O.get('structure') or {}).get('now') or {}, (O.get('structure') or {}).get('year_before') or {}
    cls = ['5 kg+', '4–5 kg', '3–4 kg', '2–3 kg']
    cum = lambda d, n: sum((d.get(c) or {}).get('t', 0) for c in cls[:n])
    ratio = {n: (cum(st, n) / cum(sly, n) if cum(sly, n) else 1.0) for n in (1, 2, 3, 4)}
    sc = ((O.get('year') or {}).get('scenarios') or {}).get('central') or {}
    fcq = []
    cq = qk(last)
    if last % 3 != 0:          # trimestre en cours : mois connus + mois restants = ceux de l'an dernier x stock de la classe
        done = [m for m in months_of(cq) if m <= last]
        rest = [m - 100 for m in months_of(cq) if m > last]
        for d, shm, n in ((q6, sh6, 1), (q5, sh5, 2)):
            d[cq] = round((sum(nat[m]['harvest_t'] * shm.get(m, 0) for m in done) + sum(nat[m]['harvest_t'] * shm.get(m, 0) for m in rest if m in nat) * ratio[n]) * GUT / 1000, 2)
        kt[cq] = round((sum(nat[m]['harvest_t'] for m in done) + (sc.get(f'{cq[:4]}-Q{cq[5]}') or 0)) * GUT / 1000, 2)
        fcq.append(cq)
    for i, (n6, n5) in enumerate(((2, 3), (3, 4)), start=1):
        q = qshift(cq, i)
        ly = qshift(q, -4)
        if ly in q6:
            q6[q] = round(q6[ly] * ratio[n6], 2)
            q5[q] = round(q5[ly] * ratio[n5], 2)
            v = sc.get(f'{q[:4]}-Q{q[5]}')
            if v:
                kt[q] = round(v * GUT / 1000, 2)
            fcq.append(q)
    mt = lambda ks: sum(nat[k]['mortality_t'] for k in ks if k in nat)
    l6 = [k for k in sorted(nat)][-6:]
    cyc = (D.get('cycles') or {}).get('done') or []
    recent = [c['months'] for c in cyc if c.get('end', '') >= f'{last // 100 - 1}-01']
    older = [c['months'] for c in cyc if c.get('end', '') < f'{last // 100 - 1}-01']
    lice = (D.get('lice') or {})
    lice = next(iter(lice.values()), {}) if lice else {}
    ym = lambda k: f'{k // 100}-{k % 100:02d}'
    win, win_ly = {ym(k) for k in l6}, {ym(k - 100) for k in l6}
    co = collections.defaultdict(lambda: [0, 0, 0, 0])
    for s_ in D['sites']:
        if s_['m'] in win:
            co[s_['co']][0] += s_.get('dead') or 0; co[s_['co']][2] += s_.get('in') or 0
        elif s_['m'] in win_ly:
            co[s_['co']][1] += s_.get('dead') or 0; co[s_['co']][3] += s_.get('in') or 0
    facts = {
        'last_month': f'{MON[last % 100 - 1]} {last // 100}',
        'fish_at_sea_by_size_kt': {c: [round((st.get(c) or {}).get('t', 0) / 1000, 1), round((sly.get(c) or {}).get('t', 0) / 1000, 1)] for c in ['5 kg+', '4–5 kg', '3–4 kg', '2–3 kg', '1–2 kg', '<1 kg']},
        'fish_at_sea_note': 'pairs are [now, a year earlier]',
        'mortality_t_last_6_months': [mt(l6), mt([k - 100 for k in l6])],
        'worst_recent_month': max(({'month': f'{MON[k % 100 - 1]} {k // 100}', 'dead_t': nat[k]['mortality_t'], 'same_month_year_earlier': (nat.get(k - 100) or {}).get('mortality_t')} for k in l6), key=lambda x: x['dead_t']),
        'months_at_sea_closed_cycles': {'since_last_year': r1(S.mean(recent)) if recent else None, 'before': r1(S.mean(older)) if older else None, 'n': len(recent)},
        'harvest_kt_gutted': {'last_4_quarters': r1(sum(kt[q] for q in [x for x in sorted(kt) if x not in fcq][-4:])),
                       'forecast_central': {q: kt.get(q) for q in fcq}},
        'sea_winter': 'Icelandic winter sea is 1-5 C: fish grow little from November to April, so the big fish of the next two quarters are already big today.',
        'lice_females_per_fish_recent': dict(list(lice.items())[-4:]) if isinstance(lice, dict) else None,
        'by_farmer_last_6_months_thousand_fish': {k: {'dead': round(v[0] / 1e3), 'dead_a_year_earlier': round(v[1] / 1e3), 'smolts_put_to_sea': round(v[2] / 1e3), 'smolts_a_year_earlier': round(v[3] / 1e3)} for k, v in co.items()},
        'news': 'Kaldvik cut its 2028 harvest guidance by 5,000 t after smolt deaths (Dec 2026); jellyfish losses at Kaldvik sites in September 2026. '
                'These smolts weigh under 2 kg today: they are harvested after the quarters forecast here, so the cut does not change the forecast to mid-2027; '
                'the dead fish are already out of the stock counted by size.',
        'filled_quarters': filled,
    }
    return {'id': 'IS', 'name': 'Iceland', 'quality': 'estimated', 'q6': q6, 'q5': q5, 'forecast': fcq, 'harvest': kt,
            'method': ("Estimated from the monthly farm reports (MAST): fish taken out of each site at the site's average weight, spread over "
                       'sizes. Forecast: last year\'s big fish scaled by today\'s stock of the size class that will supply them '
                       '(above 5 kg for the next three months, above 4 kg after, above 3 kg for the quarter after that).'),
            'facts': facts}


# ------------------------------------------------------------------ Chili

def chile():
    CU = load('chile_customs.json').get('months') or {}
    P = [r for r in (load('chile_subpesca.json').get('reports') or []) if r.get('k') and (r.get('species') or {}).get('salar')]
    own = (load('own_supply.json').get('basins') or {}).get('CL') or {}
    if not CU or not P:
        return None
    cum, cumly = {}, {}
    for r in P:
        s = r['species']['salar']
        cum[r['k']] = s['cum_kt']
        if s.get('var_pct') is not None:
            cumly[r['k'] - 100] = s['cum_kt'] / (1 + s['var_pct'] / 100)
    for k, v in cumly.items():
        cum.setdefault(k, v)
    mh = {}
    for k in sorted(cum):
        if k % 100 == 1:
            mh[k] = cum[k]
        elif k - 1 in cum:
            mh[k] = max(0.0, cum[k] - cum[k - 1])
    cq = collections.defaultdict(lambda: {'t': 0.0, 's': 0.0, 's5': 0.0, 's6': 0.0, 'fresh6': 0.0, 'frozen6': 0.0, 'fresh5': 0.0, 'frozen5': 0.0, 'atl': 0.0, 'n': 0})
    for k, m in CU.items():
        z = cq[qk(int(k))]
        z['n'] += 1
        for sf, v in (m.get('species_form') or {}).items():
            if sf.startswith('atlantic|'):
                z['atl'] += v[0]
        for f in ('fresh', 'frozen'):
            x = (m.get('sizes') or {}).get(f'atlantic|{f} whole')
            if x and x.get('t_sized'):
                h = x['hist_t']
                k_ = x['t'] / x['t_sized']         # tonnage sans calibre reparti comme le reste
                z['t'] += x['t']
                z['s'] += sum(h)
                z['s5'] += sum(h[4:])
                z['s6'] += sum(h[5:])
                z[f + '5'] += sum(h[4:]) * k_
                z[f + '6'] += sum(h[5:]) * k_
    # recolte par trimestre (kt vides) : Subpesca quand les trois mois sont connus, sinon total annuel au profil des exportations
    kt = {}
    for q in sorted(cq):
        ms = months_of(q)
        if all(m in mh for m in ms):
            kt[q] = round(sum(mh[m] for m in ms) * GUT, 1)
    for y in sorted({q[:4] for q in cq}):
        qs = [f'{y}Q{i}' for i in (1, 2, 3, 4)]
        if all(q in kt for q in qs) or int(y) * 100 + 12 not in cum:
            continue
        if all(cq[q]['n'] == 3 for q in qs):
            tot = sum(cq[q]['atl'] for q in qs)
            for q in qs:
                kt.setdefault(q, round(cum[int(y) * 100 + 12] * GUT * cq[q]['atl'] / tot, 1))
    # niveau : part de 6 kg+ tiree des poids de recolte de deux fermiers, sur les trimestres ou les deux mesures existent
    HW = load('chile_harvest_weights.json').get('companies') or {}
    Wq = collections.defaultdict(lambda: [0.0, 0.0])
    for L in HW.values():
        for x in L:
            if isinstance(x, dict) and x.get('q') and x.get('kg') and x.get('harvest_t'):
                Wq[x['q']][0] += x['kg'] * x['harvest_t']
                Wq[x['q']][1] += x['harvest_t']
    m6, c6, m5, c5 = [], [], [], []
    for q, (a, b) in Wq.items():
        if q in cq and cq[q]['s'] and cq[q]['n'] == 3:
            w = a / b
            m6.append(above(w, 6)); c6.append(cq[q]['s6'] / cq[q]['s'])
            m5.append(above(w, 5)); c5.append(cq[q]['s5'] / cq[q]['s'])
    k6 = S.mean(m6) / S.mean(c6) if c6 else 0.5
    k5 = S.mean(m5) / S.mean(c5) if c5 else 0.55
    q6, q5 = {}, {}
    full = [q for q in sorted(cq) if cq[q]['n'] == 3 and cq[q]['s']]
    for q in full:
        if q in kt:
            q6[q] = round(kt[q] * cq[q]['s6'] / cq[q]['s'] * k6, 1)
            q5[q] = round(kt[q] * cq[q]['s5'] / cq[q]['s'] * k5, 1)
    lastq = full[-1]
    lm = sorted(CU)[-6:]
    def cshare(keys, i):
        t = h = 0.0
        for k in keys:
            for f in ('fresh', 'frozen'):
                x = ((CU.get(k) or {}).get('sizes') or {}).get(f'atlantic|{f} whole')
                if x and x.get('hist_t'):
                    t += sum(x['hist_t']); h += sum(x['hist_t'][i:])
        return h / t if t else None
    f6 = (cshare(lm, 5) or 1) / (cshare([str(int(k) - 100) for k in lm], 5) or 1)
    f5 = (cshare(lm, 4) or 1) / (cshare([str(int(k) - 100) for k in lm], 4) or 1)
    pace = 1 + (own.get('last3') if own.get('last3') is not None else own.get('chg2027', 0)) / 100
    fcq = []
    for i in (1, 2, 3):
        q = qshift(lastq, i)
        ly = qshift(q, -4)
        if ly not in q6:
            continue
        fade = 1.0 if i < 3 else 0.5
        kt[q] = round(kt[ly] * pace, 1)
        q6[q] = round(q6[ly] * pace * f6 ** fade, 1)
        q5[q] = round(q5[ly] * pace * f5 ** fade, 1)
        fcq.append(q)
    whole = {q: {'fresh_6': r1(cq[q]['fresh6'] / 1000), 'frozen_6': r1(cq[q]['frozen6'] / 1000), 'fresh_5': r1(cq[q]['fresh5'] / 1000), 'frozen_5': r1(cq[q]['frozen5'] / 1000)} for q in full[-9:]}
    B6 = next((b for b in load('big_six.json').get('basins', []) if b.get('id') == 'CL'), {})
    facts = {
        'customs_last_month': sorted(CU)[-1],
        'whole_atlantic_exported_kt_by_size_measured': whole,
        'whole_exported_note': 'fresh and frozen whole fish, kt product weight; _6 = 6 kg and more, _5 = 5 kg and more (calibre written on export declarations)',
        'share_6kg_in_whole_exports_last_6_months_pct': [round(100 * (cshare(lm, 5) or 0)), round(100 * (cshare([str(int(k) - 100) for k in lm], 5) or 0))],
        'harvest_pace_last_3_months_pct': own.get('last3'), 'harvest_2027_pct': own.get('chg2027'),
        'calibration': {'k6': round(k6, 2), 'k5': round(k5, 2), 'quarters': len(c6),
                        'note': 'whole fish exported are bigger than the average harvest; the customs share is scaled to the share implied by the harvest weights of Camanchaca and Multi X'},
        'company_harvest_weight_kg_live': {q: round(a / b, 2) for q, (a, b) in sorted(Wq.items())[-6:]},
        'known': [x for x in B6.get('known', []) if x],
        'could_raise': B6.get('up'), 'could_lower': B6.get('down'),
    }
    return {'id': 'CL', 'name': 'Chile', 'quality': 'estimated', 'q6': q6, 'q5': q5, 'forecast': fcq, 'harvest': kt, 'whole': whole,
            'method': ('Estimated: monthly Atlantic harvest (Subpesca) times the size mix of whole fish exported (calibre on each customs '
                       'declaration), scaled down because exported whole fish are bigger than the average harvest. Forecast: harvest at '
                       'its recent pace, last year\'s size mix adjusted by the change seen over six months.'),
            'facts': facts}


# ------------------------------------------------------------------ Ecosse

def scotland():
    MAN = load('big_six_manual.json').get('scotland_survey') or {}
    own = (load('own_supply.json').get('basins') or {}).get('GB') or {}
    Y = MAN.get('years') or {}
    if not Y or not own:
        return None
    sh = {}
    for y, R in Y.items():
        t = sum(r[1] for r in R)
        sh[int(y)] = (sum(r[1] * above(r[2], 6) for r in R) / t, sum(r[1] * above(r[2], 5) for r in R) / t)
    ys = sorted(sh)
    lo = (min(sh[y][0] for y in ys), min(sh[y][1] for y in ys))
    mid = (S.mean(sh[y][0] for y in ys), S.mean(sh[y][1] for y in ys))
    y0 = dt.date.today().year
    live = {int(k): v for k, v in (MAN.get('total_live_t') or {}).items()}
    harvest = {y: v * GUT / 1000 for y, v in live.items()}
    harvest[2025] = own.get('v2025', harvest.get(2025))
    harvest[2026] = own.get('e2026')
    harvest[2027] = own.get('c2027')
    # part par annee : enquete quand elle existe ; annee en cours = la plus basse des deux (recoltes anticipees) ; ensuite la moyenne
    share = {y: sh.get(y, mid) for y in harvest}
    share[min(harvest)] = sh.get(min(harvest), sh[ys[0]])
    if 2026 not in sh:
        share[2026] = lo
    # profil trimestriel : exportations de saumon entier frais (HMRC)
    prof = collections.defaultdict(float)
    for r in load('national_trade.json').get('rows', []):
        if r[1] == 'GB' and r[3] == 0:
            prof[qk(r[0])] += r[4]
    avg = {}
    for i in '1234':
        v = [prof[f'{y}Q{i}'] / sum(prof[f'{y}Q{j}'] for j in '1234') for y in (2023, 2024, 2025) if all(prof.get(f'{y}Q{j}') for j in '1234')]
        avg[i] = S.mean(v) if v else 0.25
    q6, q5, kt = {}, {}, {}
    for y in sorted(harvest):
        if not harvest.get(y):
            continue
        full = all(prof.get(f'{y}Q{j}') for j in '1234') and y < 2026
        tot = sum(prof[f'{y}Q{j}'] for j in '1234') if full else None
        for i in '1234':
            q = f'{y}Q{i}'
            p = prof[q] / tot if full else avg[i]
            kt[q] = round(harvest[y] * p, 1)
            q6[q] = round(harvest[y] * p * share[y][0], 1)
            q5[q] = round(harvest[y] * p * share[y][1], 1)
    fcq = [q for q in sorted(q6) if q >= '2026Q4' and q <= '2027Q2']
    for q in [q for q in q6 if q > '2027Q2']:
        q6.pop(q); q5.pop(q); kt.pop(q)
    SC = load('scotland_companies.json').get('companies') or {}
    SO = load('scotland_outlook.json')
    facts = {
        'official_survey': {y: {'share_6kg_pct': round(100 * sh[y][0]), 'share_5kg_pct': round(100 * sh[y][1]),
                                'stages_t_and_mean_kg_live': Y[str(y)]} for y in ys},
        'survey_note': 'published each September for the year before; no figure by month or quarter, and none yet for 2026',
        'assumption_2026': 'share of the lower of the two survey years, because farmers harvested early in 2026',
        'harvest_kt_gutted': {y: r1(v) for y, v in harvest.items() if v},
        'companies': {k: {'notes': v.get('notes'), 'guidance': v.get('guidance')} for k, v in SC.items()},
        'outlook_summary': (SO.get('summary') or [])[:2],
        'drivers': [d[1] + ': ' + d[2] for d in (SO.get('drivers') or [])[:4]],
        'bakkafrost_scotland_weights': (load('big_six_manual.json').get('scotland') or {}).get('text'),
    }
    return {'id': 'GB', 'name': 'Scotland', 'quality': 'rough', 'q6': q6, 'q5': q5, 'forecast': fcq, 'harvest': kt,
            'method': ('Rough: Scotland publishes no size statistics by month. The yearly share comes from the official production survey '
                       '(tonnes and mean weight by harvest stage, 2024 and 2025), applied to the harvest; quarters follow the usual '
                       'export pattern. 2026 and 2027 carry survey shares, so read the level, not the quarter.'),
            'facts': facts}


# ------------------------------------------------------------------ Canada

# zone de temperature de mer (canada_extra.json) la plus proche de chaque secteur d'elevage de Colombie-Britannique
BC_ZONE = {'Broughton Archipelago': 'bc_broughton', 'Discovery Islands': 'bc_broughton', 'Sunshine Coast': 'bc_broughton',
           'Port Hardy': 'bc_north_island', 'Quatsino Sound': 'bc_north_island', 'Central Coast': 'bc_north_island',
           'Nootka Sound': 'bc_nootka', 'Esperanza Inlet': 'bc_nootka', 'Clayoquot Sound': 'bc_clayoquot', 'Barkley Sound': 'bc_clayoquot'}


def canada(_over=None):
    """Tres theorique : le Canada ne publie aucune statistique de taille, ni poids moyen, ni nombre de poissons.

    Colombie-Britannique : chaque ferme declare chaque mois son stade (mise a l'eau, grossissement, recolte) au ministere
    (DFO). Pour chaque mois de recolte d'un cycle, poids = courbe de croissance par degres-jours depuis la mise a l'eau
    (temperature de mer de la zone), calee une fois pour que les cycles de reference pesent en moyenne le poids de recolte
    type publie (big_six_manual.json). Le poids est reparti par calibre comme ailleurs, puis applique a la recolte du mois
    (exportations de la province en equivalent poisson entier, ramenees a la production officielle).
    Cote atlantique : aucun cycle par ferme. Part fixe tiree du seul poids moyen publie ; seul le volume bouge.
    Prevision : Colombie-Britannique = modele de recolte du site (fermes en cycle x delais historiques) pour le volume, et
    meme courbe de croissance pour la taille ; cote atlantique = meme trimestre un an plus tot x rythme des six derniers mois.
    """
    import csv
    import io
    import sys
    sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
    try:
        import build_canada_extra as BCE
    except Exception:  # noqa: BLE001
        return None
    MAN = dict(load('big_six_manual.json').get('canada') or {})
    MAN.update(_over or {})         # _over : memes calculs avec d'autres poids de reference (fourchette du niveau)
    T, X, A = load('canada_trade.json'), load('canada_extra.json'), load('canada_atl.json')
    src = os.path.join(ROOT, 'farming', 'donnees_ca', 'dfo')
    if not (MAN and T and X.get('sst') and X.get('outlook') and A and os.path.exists(os.path.join(src, 'carcass.csv'))):
        return None
    W0, ANCHOR, EAST_W, CAP = MAN['smolt_g'], MAN['bc_harvest_live_kg'], MAN['east_harvest_gutted_kg'], MAN.get('cap_live_kg', 8.0)
    R0, R1 = MAN.get('bc_reference_entry_years', [2019, 2022])
    DAMP = MAN.get('bc_time_at_sea_signal', 0.5)
    mdiff, mback = BCE.mdiff, BCE.mback

    # ---- recolte par mois et par cote : exportations en equivalent poisson entier, ramenees a la production officielle
    FAC = [1, 1 / 0.62, 1, 1 / 0.62, 2]
    exp = {'BC': collections.defaultdict(float), 'ATL': collections.defaultdict(float)}
    for r in T['rows']:
        reg = 'BC' if r[1] == 'BC' else 'ATL' if r[1] in ('NB', 'NS', 'NL', 'PE') else None
        if reg:
            exp[reg][r[0]] += r[5] * FAC[r[2]]
    last_x = max(max(exp['BC']), max(exp['ATL']))
    yx = lambda reg, y: sum(exp[reg].get(y * 100 + m, 0) for m in range(1, 13))
    P = A['production']
    prod = lambda prov, y: ((P.get(prov) or {}).get('Salmon') or {}).get(str(y), [0])[0] or 0
    nl = {int(y): v for y, v in ((A.get('nl_facts') or {}).get('production') or {}).items()}
    kBC = {y: prod('British Columbia', y) * GUT / yx('BC', y) for y in range(2018, last_x // 100 + 1)
           if prod('British Columbia', y) and yx('BC', y) and y * 100 + 12 <= last_x}
    kATL = {y: (prod('New Brunswick', y) + prod('Nova Scotia', y) + nl[y]) * GUT / yx('ATL', y) for y in nl if yx('ATL', y)}
    if not kBC or not kATL:
        return None
    k_of = lambda K, y: K[max([k for k in K if k <= y] or [min(K)])]
    H = {reg: {k: v * k_of(K, k // 100) / 1000 for k, v in exp[reg].items()} for reg, K in (('BC', kBC), ('ATL', kATL))}

    # ---- cycles des fermes de Colombie-Britannique
    with open(os.path.join(src, 'carcass.csv'), encoding='utf-8-sig', errors='replace') as f:
        text = f.read()
    car = BCE.build_carcass(text)
    cycles, last, seen = car['cycles'], car['last'], car['site_months']
    harv, smolt, amu = collections.defaultdict(set), collections.defaultdict(set), {}
    for r in csv.DictReader(io.StringIO(text)):
        if 'atlantic' not in (r.get('Species') or '').lower():
            continue
        try:
            k = int(r['Year']) * 100 + BCE.MOIS[r['Month'].strip().lower()]
        except (KeyError, ValueError):
            continue
        sid = r['Facility Reference Number'].strip()
        amu[sid] = r['Aquaculture Management Unit'].strip()
        stt = (r.get('Production Information & Report Status') or '').strip().lower()
        if stt.startswith('harv'):
            harv[sid].add(k)
        elif stt.startswith('smolt'):
            smolt[sid].add(k)
    mtb = {}
    lp = os.path.join(src, 'licences.csv')
    if os.path.exists(lp):
        with open(lp, encoding='utf-8-sig', errors='replace') as f:
            for r in csv.DictReader(f):
                try:
                    mtb[r['Facility Reference Number'].strip()] = float(r['Maximum Allowable Peak Biomass'])
                except (KeyError, ValueError):
                    pass
    mtb_med = S.median(mtb.values()) if mtb else 1.0
    size = lambda c: mtb.get(c['id'], mtb_med)
    Z = {s['id']: s for s in X['sst']}

    def temp(sid, k):
        z = Z.get(BC_ZONE.get(amu.get(sid), 'bc_broughton')) or Z['bc_broughton']
        v = z['m'].get(str(k))
        return v if v is not None else z['clim'][str(k % 100)]

    dd_cache = {}

    def dd(sid, e, k):
        """degres-jours du mois de mise a l'eau e au mois k (demi-mois aux deux bouts)"""
        key = (sid, e, k)
        if key not in dd_cache:
            d, j = 0.0, e
            while j <= k:
                d += temp(sid, j) * 30.4 * (0.5 if j in (e, k) else 1.0)
                j = mback(j, -1)
            dd_cache[key] = d
        return dd_cache[key]

    def stocked(c, i, n):
        """Une ferme est remplie sur plusieurs mois puis videe sur plusieurs mois, cage par cage : les poissons du i-eme mois
        de recolte (sur n) sont pris a la meme position dans la fenetre de mise a l'eau. Sans cela les derniers mois de
        recolte porteraient des poissons de 8 kg."""
        E = [k for k in smolt[c['id']] if c['entry'] <= k < (c['harv0'] or 999999) and mdiff(k, c['entry']) <= 8]
        span = mdiff(max(E), c['entry']) if E else 0
        return mback(c['entry'], -round((i / (n - 1) if n > 1 else 0.5) * span))

    def weight(g, c, k, i, n):
        """Poids vif a la recolte. Plus de temps en mer peut vouloir dire un poisson plus gros ou une croissance plus lente
        (algues, oxygene, traitements) : faute de poids publie pour trancher, on ne garde qu'une part DAMP de l'ecart au
        poids de reference (0,5 = moitie plus gros, moitie plus lent)."""
        raw = (W0 ** (1 / 3) + g * dd(c['id'], stocked(c, i, n), k) / 1000) ** 3 / 1000
        return min(CAP, ANCHOR * (raw / ANCHOR) ** DAMP)
    # cycle « normal » : au moins 12 mois avant la premiere recolte (les cycles plus courts, frequents avant 2019, sont des
    # poissons deja gros deplaces d'une ferme a l'autre : leur poids de depart est inconnu)
    normal = lambda c: c['harv0'] and mdiff(c['harv0'], c['entry']) >= 12
    hm = lambda c: sorted(k for k in harv[c['id']] if c['harv0'] <= k <= c['harv1'])
    ref = [(c, k, i, len(hm(c))) for c in cycles if normal(c) and c['end'] and R0 <= c['entry'] // 100 <= R1 for i, k in enumerate(hm(c))]
    if len(ref) < 30:
        return None
    lo_, hi_ = 0.5, 5.0
    for _ in range(40):          # croissance par degre-jour telle que les cycles de reference pesent ANCHOR en moyenne
        g = (lo_ + hi_) / 2
        if sum(size(c) * weight(g, c, k, i, n) for c, k, i, n in ref) / sum(size(c) for c, k, i, n in ref) > ANCHOR:
            hi_ = g
        else:
            lo_ = g
    acc = lambda: [0.0, 0.0, 0.0, 0.0]                  # poids des fermes, poids moyen, part 5 kg+, part 6 kg+
    obs, fut = collections.defaultdict(acc), collections.defaultdict(acc)

    def add(d, c, k, i, n, w=1.0):
        wl = weight(g, c, k, i, n)
        s = size(c) * w
        d[k][0] += s; d[k][1] += s * wl; d[k][2] += s * above(wl, 5); d[k][3] += s * above(wl, 6)

    for c in cycles:
        if normal(c):
            ks = hm(c)
            for i, k in enumerate(ks):
                add(obs, c, k, i, len(ks))
    # apres le dernier mois declare : fermes en cycle x delais historiques (meme logique que le modele de recolte du site)
    done = [c for c in cycles if normal(c) and c['end'] and c['end'] <= last and c['entry'] >= mback(last, 120)]
    th = [mdiff(c['harv0'], c['entry']) for c in done]
    hl = [mdiff(c['harv1'], c['harv0']) + 1 for c in done]
    pairs = [(a, b) for a in sorted(set(th)) for b in sorted(set(hl))]
    pw = {(a, b): th.count(a) * hl.count(b) for a, b in pairs}
    live = []
    for c in cycles:
        if c['end'] is not None and c['end'] <= last:
            continue
        sm = [k for k in seen.get(c['id'], ()) if k <= last]
        if not sm or mdiff(last, max(sm)) > 3:
            continue
        started = c['harv0'] is not None
        if started and max(sm) < last:
            continue
        live.append(c)
        age = mdiff(last, c['entry'])
        if started:
            dh = mdiff(last, c['harv0']) + 1
            cand = [b for b in hl if b > dh] or [dh + 1]
            for b in cand:
                for i in range(1, b - dh + 1):
                    add(fut, c, mback(last, -i), dh + i - 1, b, 1 / len(cand))
        else:
            cand = [(a, b) for a, b in pairs if a > age] or [(age + 1, int(S.median(hl)))]
            tw = sum(pw.get(p, 1) for p in cand)
            for a, b in cand:
                for i in range(int(b)):
                    add(fut, c, mback(c['entry'], -(a + i)), i, int(b), pw.get((a, b), 1) / tw)

    def mix(ks):
        """poids moyen et parts 5 kg+ / 6 kg+ des fermes en recolte sur les mois ks (declarees, puis projetees)"""
        t = acc()
        for k in ks:
            d = obs.get(k) if k <= last else fut.get(k)
            if d:
                t = [a + b for a, b in zip(t, d)]
        return (t[1] / t[0], t[2] / t[0], t[3] / t[0]) if t[0] else None

    # ---- trimestres
    e6, e5 = above(EAST_W / GUT, 6), above(EAST_W / GUT, 5)
    O = X['outlook']
    model = {q['q']: q['t'] for q in (O.get('current') or {}).get('quarters', [])}
    pac = O.get('observed') or {}
    qa = qk(last_x) if last_x % 100 % 3 == 0 else qshift(qk(last_x), -1)          # dernier trimestre complet des exportations
    hq = {'BC': {}, 'ATL': {}}
    q = '2021Q1'
    while q <= qa:
        for reg in hq:
            hq[reg][q] = sum(H[reg].get(k, 0) for k in months_of(q))
        q = qshift(q, 1)
    pace = None
    a2, b2 = [qa, qshift(qa, -1)], [qshift(qa, -4), qshift(qa, -5)]
    if all(hq['ATL'].get(x) for x in a2 + b2):
        pace = sum(hq['ATL'][x] for x in a2) / sum(hq['ATL'][x] for x in b2)
    fc = []
    q = qshift(qa, 1)
    while q[:4] <= str(int(qa[:4]) + 1) and len(fc) < 6:
        base = pac.get(qshift(q, -4), model.get(qshift(q, -4)))
        if q not in model or not base or qshift(q, -4) not in hq['BC']:
            break
        hq['BC'][q] = hq['BC'][qshift(q, -4)] * model[q] / base
        hq['ATL'][q] = hq['ATL'][qshift(q, -4)] * (pace or 1.0)
        fc.append(q)
        q = qshift(q, 1)
    q6, q5, kt, wq, s6q, mq = {}, {}, {}, {}, {}, {}
    prev = None
    far = mback(last, -12)        # au-dela de 12 mois apres le dernier mois declare, les fermes pas encore remplies manquent
    for q in sorted(hq['BC']):
        if months_of(q)[-1] > far:
            past = [mq[x] for x in (qshift(q, -4), qshift(q, -8), qshift(q, -12)) if x in mq]
            m = tuple(S.mean(v[i] for v in past) for i in range(3)) if past else prev   # meme trimestre, trois annees precedentes
        else:
            m = mix(months_of(q)) or prev              # trimestre sans ferme en recolte declaree : parts du trimestre precedent
        if m is None:
            continue
        prev = mq[q] = m
        bc, at = hq['BC'][q], hq['ATL'].get(q, 0)
        kt[q] = round(bc + at, 1)
        q6[q] = round(bc * m[2] + at * e6, 1)
        q5[q] = round(bc * m[1] + at * e5, 1)
        wq[q] = round(m[0], 2); s6q[q] = round(100 * m[2])
    if not q6 or not fc:
        return None

    # ---- faits pour le texte
    BCJ = load('canada_bc.json')
    ports = {r['m']: r for r in (X.get('ports') or {}).get('rows', [])}
    pm = sorted(ports)[-3:]
    chg = lambda key, ks: pct(sum(ports[k].get(key) or 0 for k in ks), sum((ports.get(k - 100) or {}).get(key) or 0 for k in ks))
    ytd = [k for k in ports if k // 100 == pm[-1] // 100] if pm else []
    isa = collections.Counter(i['year'] for i in A.get('isa', []) if i.get('prov') == 'New Brunswick')
    er = (O.get('errors') or {})
    lastq = [x for x in sorted(wq) if x <= qa][-9:]
    facts = {
        'no_size_statistics': 'Canada publishes no harvest by size, no average weight and no fish numbers. Every size figure here is modelled.',
        'assumptions': {'smolt_weight_g': W0, 'british_columbia_reference_harvest_weight_kg_live': ANCHOR,
                        'reference_cycles': f'farms stocked {R0}–{R1}',
                        'share_of_extra_time_at_sea_read_as_extra_weight': DAMP,
                        'atlantic_coast_mean_harvest_weight_kg_gutted': EAST_W,
                        'atlantic_coast_share_6kg_pct_fixed': round(100 * e6), 'atlantic_coast_share_5kg_pct_fixed': round(100 * e5),
                        'sources': MAN.get('sources')},
        'british_columbia': {
            'harvest_kt_gutted_by_quarter': {x: r1(hq['BC'][x]) for x in lastq + fc},
            'modelled_harvest_weight_kg_live_by_quarter': {x: wq[x] for x in lastq + fc if x in wq},
            'modelled_share_6kg_pct_by_quarter': {x: s6q[x] for x in lastq + fc if x in s6q},
            'last_quarter_with_farm_reports': qk(last) if last % 100 % 3 == 0 else qshift(qk(last), -1),
            'cycles_ended_by_year': {c['y']: {'farms': c['n'], 'months_at_sea': c['mo'], 'fish_lost_pct': c['loss']} for c in (BCJ.get('cycles_year') or [])[-4:]},
            'farm_reports_to': f'{MON[last % 100 - 1]} {last // 100}', 'farms_in_a_cycle_at_that_date': len(live),
            'size_after_that_date': 'projected from the stocking date of each farm, not reported; more than 12 months ahead, the average of the same quarter over three years',
            'harvest_model': {'tonnes_fresh_whole_through_pacific_ports_by_quarter': {x: model[x] for x in sorted(model)},
                              'same_quarters_observed_a_year_earlier': {x: pac.get(qshift(x, -4)) for x in sorted(model) if pac.get(qshift(x, -4))},
                              'past_error_one_quarter_ahead_pct': (er.get('1') or {}).get('mape'),
                              'past_error_on_the_next_four_quarters_together_pct': (er.get('year') or {}).get('mape'),
                              'past_bias_pct': (er.get('year') or {}).get('bias')},
        },
        'atlantic_coast': {
            'harvest_kt_gutted_by_quarter': {x: r1(hq['ATL'][x]) for x in lastq + fc},
            'pace_last_two_quarters_pct': None if pace is None else round(100 * (pace - 1), 1),
            'new_brunswick_isa_cases_by_year': {y: isa[y] for y in sorted(isa)[-3:]},
            'newfoundland_production_last_published': {'year': max(nl), 'tonnes_live': nl[max(nl)]} if nl else None,
        },
        'us_customs_check_fresh_whole_from_canada': None if not pm else {
            'months': f'{MON[pm[0] % 100 - 1]}–{MON[pm[-1] % 100 - 1]} {pm[-1] // 100}',
            'change_on_a_year_pct_last_three_months': {'all': chg('t', pm), 'pacific_ports': chg('pac_t', pm), 'atlantic_ports': chg('atl_t', pm)},
            'change_on_a_year_pct_year_to_date': {'all': chg('t', ytd), 'pacific_ports': chg('pac_t', ytd), 'atlantic_ports': chg('atl_t', ytd)},
            'usd_per_kg_last_month_and_a_year_earlier': [ports[pm[-1]].get('usd_kg'), (ports.get(pm[-1] - 100) or {}).get('usd_kg')],
            'note': 'volumes and prices only: US customs do not record the size of Canadian fish'},
        'company_guidance': MAN.get('company_guidance'),
        'limits': ['the growth curve does not see growth lost to algae, low oxygen or treatments, so it tends to overstate big fish at farms with heavy losses',
                   'sea temperature is the surface temperature of the area, not the temperature in the pens',
                   'Atlantic Canada has no farm-by-farm cycle data: its share of big fish is one fixed assumption',
                   'the level rests on one typical harvest weight from a 2019 study; only the direction from quarter to quarter comes from the data'],
    }
    if _over is None:           # fourchette du niveau : memes calculs avec des poids de reference 0,5 kg plus bas et plus haut
        yr = qa[:4]
        tot = lambda d: round(sum(d.get(f'{yr}Q{i}', 0) for i in '1234'), 1)
        alt = [canada({'bc_harvest_live_kg': ANCHOR + x, 'east_harvest_gutted_kg': EAST_W + x}) for x in (-0.5, 0.5)]
        if all(alt):
            facts['level_range'] = {'year': int(yr), 'kt_6kg_plus': [tot(alt[0]['q6']), tot(q6), tot(alt[1]['q6'])],
                                    'kt_5kg_plus': [tot(alt[0]['q5']), tot(q5), tot(alt[1]['q5'])],
                                    'how': 'low, central and high: reference harvest weights 0.5 kg lower and 0.5 kg higher on both coasts'}
    return {'id': 'CA', 'name': 'Canada', 'quality': 'theoretical', 'q6': q6, 'q5': q5, 'forecast': fc, 'harvest': kt,
            'method': ('Very theoretical: Canada publishes no size statistics, no average weight and no fish numbers. British Columbia: each farm '
                       'reports its stage every month (DFO); the weight at harvest comes from a growth curve on sea temperature since stocking, '
                       f'set so that a usual cycle gives the {ANCHOR:g} kg live of a 2019 government study, then split by size. '
                       f'Atlantic Canada: one fixed share from the only published average weight ({EAST_W:g} kg). Volumes follow exports by province, '
                       'scaled to official production. Forecast, to the end of next year: the farm-cycle harvest model for British Columbia, '
                       'last year at the recent pace for the Atlantic coast. Read the direction, not the level.'),
            'facts': facts}


# ------------------------------------------------------------------ assemblage

COLORS = {'NO': '#185FA5', 'CL': '#D85A30', 'FO': '#5DCAA5', 'IS': '#7F77DD', 'GB': '#EF9F27', 'CA': '#D4537E'}


def groups(countries, key, cur_year):
    """meme forme que la page Norvege : 6 trimestres (4 de l'annee en cours, 2 de la suivante), 4 annees par trimestre"""
    out = []
    for q in [f'{cur_year}Q{i}' for i in (1, 2, 3, 4)] + [f'{cur_year + 1}Q1', f'{cur_year + 1}Q2']:
        vals = []
        for back in (3, 2, 1, 0):
            qq = qshift(q, -4 * back)
            v = [c[key].get(qq) for c in countries]
            vals.append(round(sum(v), 1) if all(x is not None for x in v) else None)
        if vals[3] is None:
            continue
        out.append({'label': f'Q{q[5]} {q[2:4]}', 'vals': vals, 'years': [int(q[:4]) - b for b in (3, 2, 1, 0)],
                    'forecast': any(q in c['forecast'] for c in countries)})
    return out


def yearly(c, key, cur_year):
    d = c[key]
    out = {}
    for y in (cur_year - 2, cur_year - 1, cur_year):
        v = [d.get(f'{y}Q{i}') for i in (1, 2, 3, 4)]
        out[str(y)] = round(sum(v), 1) if all(x is not None for x in v) else None
    qn = [d.get(f'{cur_year + 1}Q{i}') for i in (1, 2, 3, 4)]
    if all(x is not None for x in qn):          # pays dont la prevision couvre toute l'annee suivante (Canada)
        out[str(cur_year + 1)] = round(sum(qn), 1)
        return out
    h1n = [d.get(f'{cur_year + 1}Q{i}') for i in (1, 2)]
    h1 = [d.get(f'{cur_year}Q{i}') for i in (1, 2)]
    h2 = [d.get(f'{cur_year}Q{i}') for i in (3, 4)]
    if all(x is not None for x in h1n + h1 + h2) and sum(h1):
        out[str(cur_year + 1)] = round(sum(h1n) + sum(h2) * sum(h1n) / sum(h1), 1)
    else:
        out[str(cur_year + 1)] = None
    return out


def rule_brief(c, cur_year):
    """Texte par regles (remplace par celui de Claude quand il existe) : niveau, tendance, raison principale, limite."""
    y6 = c['years6']
    f = c['facts']
    a, b, n = y6.get(str(cur_year - 1)), y6.get(str(cur_year)), y6.get(str(cur_year + 1))
    pts = []
    if a and b:
        pts.append(f"Level: about {b:.0f} kt of 6 kg+ in {cur_year} ({pct(b, a):+.0f} % on {cur_year - 1})" + (f", {n:.0f} kt projected for {cur_year + 1} ({pct(n, b):+.0f} %)." if n else '.'))
    fq = [q for q in c['forecast'] if q in c['q6']][:3]
    if fq:
        kt_ = lambda v: f'{v:.1f}' if v < 20 else f'{v:.0f}'
        pts.append('Next quarters: ' + ', '.join(f"Q{q[5]} {q[:4]} {kt_(c['q6'][q])} kt ({pct(c['q6'][q], c['q6'].get(qshift(q, -4))):+.0f} %)" for q in fq if c['q6'].get(qshift(q, -4))) + ' of 6 kg+ against a year earlier.')
    if c['id'] == 'NO':
        g = f['generation_in_harvest']
        t = f['tgc_last_3_months']
        pts.append(f"Why: the generation in harvest weighs {g['avg_weight_kg']:.2f} kg against {g['weight_a_year_earlier']:.2f} kg and grows {pct(t[0], t[1]):.0f} % faster per degree-day; "
                   f"{g['stock_above_5kg_kt']:.0f} kt of fish above 5 kg at sea against {g['stock_above_5kg_a_year_earlier']:.0f} kt.")
        pg = f['production_grade_pct_q1_q3']
        if len(pg) > 1:
            pts.append(f"Quality: {pg[-1]['pct']:.1f} % production grade in Q1–Q3 against {pg[-2]['pct']:.1f} % a year earlier: more of the big fish are sold as superior.")
        op = c.get('old_pattern6') or {}
        pts.append("Method: today's stock of big fish times what the same stock gave last season. Norway has had no spring gap in big fish for two seasons, so the 2019–2024 average is left aside.")
        if op:
            pts.append('If the old pattern came back: ' + ', '.join(f"Q{q[5]} {q[:4]} {v:.0f} kt" for q, v in sorted(op.items())) + f" of 6 kg+. Fewer fish are left in this generation ({g['fish_left_m']:.0f} M against {g['a_year_earlier']:.0f} M); each register says which path we are on.")
    elif c['id'] == 'FO':
        w = f['avg_harvest_weight_kg_gutted_by_quarter']
        ks = sorted(w)
        pts.append(f"Why: the average harvest weight fell to {w[ks[-1]]:.2f} kg from {max(w[k] for k in ks[-4:]):.2f} kg at the peak; the last cycles closed after "
                   + ', '.join(f"{x['last_cycles']:.0f} months at {x['farmer']} ({x['cycles_before']:.0f} before)" for x in f['months_at_sea_last_cycles_by_farmer'] if x['last_cycles'] and x['cycles_before']) + '.')
        tv = f['treatments_vs_weight']
        if tv.get('correlation') is not None:
            pts.append(f"Treatments: over {tv['months']} months, months after more delousing had heavier fish, not lighter (r = {tv['correlation']:+.2f}): big, older fish carry more lice and are treated more. "
                       'The data do not show treatments shrinking the fish; they show earlier harvests.')
        lq = f['lice_adult_females_per_100_fish_by_quarter']
        lk = sorted(lq)
        if lk and lk[-1][:4] != lk[0][:4] and lq.get(f'{int(lk[-1][:4]) - 1}{lk[-1][4:]}'):
            pts.append(f"Lice: {lq[lk[-1]] / 100:.2f} adult females per fish this quarter against {lq[str(int(lk[-1][:4]) - 1) + lk[-1][4:]] / 100:.2f} a year earlier: pressure to harvest before fish reach full size.")
        pts.append('Plan: Bakkafrost keeps the same Faroese harvest in 2027, spread more evenly, so fewer very big fish than in the first half of 2026.')
    elif c['id'] == 'IS':
        s = f['fish_at_sea_by_size_kt']
        pts.append(f"Why: {s['5 kg+'][0]} kt of fish above 5 kg at sea against {s['5 kg+'][1]} kt a year earlier, and {s['4–5 kg'][0]} kt of 4–5 kg against {s['4–5 kg'][1]} kt. "
                   'The winter sea is too cold for much growth, so these fish are the big fish of the next two quarters.')
        m = f['mortality_t_last_6_months']
        wm = f['worst_recent_month']
        pts.append(f"Losses: {m[0]:,.0f} t of dead fish over six months against {m[1]:,.0f} t a year earlier; {wm['month']} alone {wm['dead_t']:,.0f} t.")
        kv = f['by_farmer_last_6_months_thousand_fish'].get('Kaldvík')
        if kv:
            pts.append(f"Kaldvík: {kv['dead'] / 1000:.1f} M fish dead in six months against {kv['dead_a_year_earlier'] / 1000:.1f} M a year earlier, and {kv['smolts_put_to_sea'] / 1000:.1f} M smolts put to sea against {kv['smolts_a_year_earlier'] / 1000:.1f} M. "
                       'Mostly small fish: this is behind its cut of 5,000 t for 2028, after the quarters forecast here.')
        pts.append('Limit: sizes are estimated from site averages, and site reports start in late 2023.')
    elif c['id'] == 'CL':
        sh = f['share_6kg_in_whole_exports_last_6_months_pct']
        pts.append(f"Why: 6 kg+ were {sh[0]} % of the whole fish exported over six months against {sh[1]} % a year earlier, and the harvest runs {f['harvest_pace_last_3_months_pct']:+.1f} % on a year.")
        for x in (f.get('known') or [])[:3]:
            pts.append(x)
    elif c['id'] == 'GB':
        o = f['official_survey']
        ys = sorted(o)
        pts.append(f"What is known: the official survey gives about {o[ys[-1]]['share_6kg_pct']} % of the {ys[-1]} harvest above 6 kg ({o[ys[0]]['share_6kg_pct']} % in {ys[0]}), from mean weights by harvest stage.")
        pts.append('2026: farmers harvested early (gill disease, mortality), so we carry the lower of the two shares. No figure by month exists.')
    elif c['id'] == 'CA':
        a_ = f['assumptions']
        bc, at, us = f['british_columbia'], f['atlantic_coast'], f.get('us_customs_check_fresh_whole_from_canada')
        pts.insert(0, 'Very theoretical: Canada publishes no harvest by size, no average weight and no fish numbers. The level rests on one typical harvest weight '
                      f"({a_['british_columbia_reference_harvest_weight_kg_live']:g} kg live in British Columbia, {a_['atlantic_coast_mean_harvest_weight_kg_gutted']:g} kg gutted on the Atlantic coast); only the direction comes from data.")
        lr = f.get('level_range')
        if lr:
            pts.insert(1, f"How wide: with reference weights 0.5 kg lower or higher, {lr['year']} would be {lr['kt_6kg_plus'][0]:.0f} to {lr['kt_6kg_plus'][2]:.0f} kt of 6 kg+ instead of {lr['kt_6kg_plus'][1]:.0f} kt, "
                          f"and {lr['kt_5kg_plus'][0]:.0f} to {lr['kt_5kg_plus'][2]:.0f} kt of 5 kg+ instead of {lr['kt_5kg_plus'][1]:.0f} kt.")
        w = bc['modelled_harvest_weight_kg_live_by_quarter']
        lq = bc['last_quarter_with_farm_reports']
        if lq in w and qshift(lq, -4) in w:
            cy = bc['cycles_ended_by_year']
            ck = sorted(cy)
            pts.append(f"British Columbia: modelled harvest weight {w[lq]:.1f} kg live in Q{lq[5]} {lq[:4]} against {w[qshift(lq, -4)]:.1f} kg a year earlier, the last quarter with farm reports. "
                       + (f"The {cy[ck[-1]]['farms']} farms emptied so far in {ck[-1]} spent {cy[ck[-1]]['months_at_sea']:.0f} months at sea ({cy[ck[-2]]['months_at_sea']:.0f} in {ck[-2]}) and lost {cy[ck[-1]]['fish_lost_pct']:.0f} % of their fish ({cy[ck[-2]]['fish_lost_pct']:.0f} %)." if len(ck) > 1 else ''))
        hb = bc['harvest_kt_gutted_by_quarter']
        vq = [q for q in c['forecast'][:3] if q in hb and qshift(q, -4) in hb]
        if vq:
            hm_ = bc['harvest_model']
            pts.append('Volume, British Columbia: ' + ', '.join(f"Q{q[5]} {q[:4]} {hb[q]:.0f} kt ({pct(hb[q], hb[qshift(q, -4)]):+.0f} %)" for q in vq)
                       + f" from the farm-cycle model, which has missed a single quarter by {hm_['past_error_one_quarter_ahead_pct']:.0f} % on average. "
                       + (f"Atlantic coast: {at['pace_last_two_quarters_pct']:+.0f} % on a year over two quarters" if at.get('pace_last_two_quarters_pct') is not None else '')
                       + (lambda i: f", with {list(i.values())[-1]} ISA cases in New Brunswick in {list(i)[-1]} ({list(i.values())[-2]} in {list(i)[-2]})." if len(i) > 1 else '.')(at.get('new_brunswick_isa_cases_by_year') or {}))
        if us:
            l3, yt = us['change_on_a_year_pct_last_three_months'], us['change_on_a_year_pct_year_to_date']
            pts.append(f"US customs check: fresh whole fish from Canada {l3['all']:+.0f} % on a year over {us['months']} ({l3['pacific_ports']:+.0f} % through Pacific ports, {l3['atlantic_ports']:+.0f} % through Atlantic ports), "
                       f"after {yt['all']:+.0f} % since January. Customs give volumes and prices, not sizes.")
        pts.append('Limit: longer at sea can mean bigger fish or slower growth; the model keeps half of each. It does not see growth lost to algae, low oxygen or treatments.')
    return pts


def main():
    cs = [f() for f in (norway, chile, faroe, scotland, iceland)]
    try:                          # le Canada est un ajout theorique : s'il casse, la page reste celle des cinq autres pays
        cs.append(canada())
    except Exception as e:  # noqa: BLE001
        print('canada: skipped,', repr(e)[:200])
    cs = [c for c in cs if c]
    cur_year = max(int(q[:4]) for c in cs for q in c['q6'] if q not in c['forecast'])
    BR = load('big_fish_briefs.json')
    for c in cs:
        c['color'] = COLORS[c['id']]
        c['years6'] = yearly(c, 'q6', cur_year)
        c['years5'] = yearly(c, 'q5', cur_year)
        c['groups6'] = groups([c], 'q6', cur_year)
        c['groups5'] = groups([c], 'q5', cur_year)
        c['brief'] = rule_brief(c, cur_year)
        c['brief_by'] = 'rules'
        b = (BR.get('countries') or {}).get(c['id'])
        if b and b.get('points') and (dt.date.today() - dt.date.fromisoformat(b['date'])).days <= 40:
            c['brief'], c['brief_by'], c['brief_date'] = b['points'], 'claude', b['date']
    ys = [str(cur_year - 2), str(cur_year - 1), str(cur_year), str(cur_year + 1)]
    tot = lambda key, y: round(sum(c[key][y] for c in cs if c[key].get(y)), 1)
    g6, g5 = groups(cs, 'q6', cur_year), groups(cs, 'q5', cur_year)
    pts = []
    a, b, n = tot('years6', ys[1]), tot('years6', ys[2]), tot('years6', ys[3])
    nb = {2: 'two', 3: 'three', 4: 'four', 5: 'five', 6: 'six', 7: 'seven'}.get(len(cs), str(len(cs)))
    pts.append(f"World: about {b:.0f} kt of 6 kg+ from the {nb} countries in {cur_year} ({pct(b, a):+.0f} % on {cur_year - 1}); {n:.0f} kt projected for {cur_year + 1} ({pct(n, b):+.0f} %).")
    fq = [g for g in g6 if g['forecast']]
    if fq:
        pts.append('Next quarters, 6 kg+: ' + ', '.join(f"{g['label']} {g['vals'][3]:.0f} kt ({pct(g['vals'][3], g['vals'][2]):+.0f} %)" for g in fq) + '.')
    f5 = [g for g in g5 if g['forecast']]
    if f5:
        pts.append('5 kg+: ' + ', '.join(f"{g['label']} {g['vals'][3]:.0f} kt ({pct(g['vals'][3], g['vals'][2]):+.0f} %)" for g in f5) + '.')
    no = next((c for c in cs if c['id'] == 'NO'), None)
    if no and no.get('old_pattern6') and fq:
        alt = []
        for g in fq:
            q_ = f"20{g['label'][3:]}Q{g['label'][1]}"
            if q_ in no['old_pattern6'] and q_ in no['q6']:
                alt.append(f"{g['label']} {g['vals'][3] - no['q6'][q_] + no['old_pattern6'][q_]:.0f} kt")
        if alt:
            pts.append("Norway is forecast on last season's behaviour, not on its 2019–2024 average, which no longer fits. If that old pattern came back, the world total would be "
                       + ', '.join(alt) + ' of 6 kg+, with a dip in spring.')
    mv = sorted(cs, key=lambda c: -abs((c['years6'].get(ys[3]) or 0) - (c['years6'].get(ys[2]) or 0)))
    pts.append('By country, ' + str(cur_year + 1) + ' against ' + str(cur_year) + ': ' + ', '.join(f"{c['name']} {pct(c['years6'][ys[3]], c['years6'][ys[2]]):+.0f} %" for c in mv if c['quality'] not in ('rough', 'theoretical') and c['years6'].get(ys[3]) and c['years6'].get(ys[2]))
               + '. Scotland is assumed to return to its usual size mix after the early harvests of ' + str(cur_year) + '.')
    ca = next((c for c in cs if c['id'] == 'CA'), None)
    pts.append('How sure: the Faroes are measured; Norway, Chile and Iceland are estimated from registers and customs; Scotland is a rough figure from a yearly survey'
               + ('; Canada is theoretical' + (f" (about {ca['years6'][ys[2]]:.0f} kt of the {cur_year} total)" if ca['years6'].get(ys[2]) else '')
                  + ': it publishes no size statistics, so its figure is a growth curve on farm cycles' if ca else '')
               + '. Read the trend, not the last tonne.')
    out = {'meta': {'built': dt.date.today().isoformat(), 'unit': 'thousand tonnes gutted', 'year': cur_year,
                    'note': f'{cur_year + 1}: first half forecast quarter by quarter; second half carried at the same rate as the first.'},
           'countries_n': len(cs), 'insight': pts, 'years': ys, 'forecast_years': [ys[3]], 'estimate_years': [ys[2]],
           'total': {'six': g6, 'five': g5},
           'countries': cs}
    with open(OUT, 'w', encoding='utf-8') as f:
        json.dump(out, f, ensure_ascii=False, separators=(',', ':'))
    for c in cs:
        print(c['id'], c['quality'], '6+', c['years6'], '5+', c['years5'], 'fc', c['forecast'])
    print('total 6+', [(g['label'], g['vals'], g['forecast']) for g in g6])
    print('total 5+', [(g['label'], g['vals']) for g in g5])


if __name__ == '__main__':
    main()
