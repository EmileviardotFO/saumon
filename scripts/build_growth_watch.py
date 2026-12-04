#!/usr/bin/env python3
"""
Norvege : ce qui fait (ou defait) les gros poissons, a suivre a chaque registre et chaque semaine.

    python3 scripts/build_growth_watch.py      -> data/growth_watch.json

Lit data/data.json (registre de la biomasse par zone x generation x mois ; BarentsWatch : temperature par zone et par
semaine ; SSB : exportations par semaine) et data/six_stock.json (TGC national par mois). Python standard, aucun appel.

1. months   : par mois du registre, tonnes recoltees et NOMBRE de poissons recoltes, chacun contre un an plus tot. Quand les
              tonnes montent plus vite que les poissons, le volume en plus est du poids, pas des poissons.
2. growth   : TGC du mois contre la moyenne 2019-2025 du meme mois (premier facteur a suivre), et mortalite des 3 kg+.
3. bands    : croissance des poissons de 3 kg et plus par tranche de temperature de leur zone, depuis 2018. Deux seuils en
              sortent : au-dessus de 14 degres et en dessous de 6 degres, le gros poisson grossit nettement moins.
4. week     : part du stock de 3 kg+ dans des zones sous 6 degres ou au-dessus de 14 degres cette semaine, et un an plus tot.
5. exports  : tonnes de saumon frais exportees, quatre dernieres semaines contre un an plus tot.

Les seuils sont des moyennes par zone avec la temperature de surface des sites : une association, pas une cause prouvee.
"""
import calendar
import collections
import datetime as dt
import io
import json
import math
import os
import statistics as S

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
OUT = os.path.join(ROOT, 'data', 'growth_watch.json')
GUT = 0.888
BIG = 3.0                # « gros poisson » : 3 kg vif et plus en debut de mois
COLD, HOT = 6.0, 14.0    # seuils de temperature tires des tranches ci-dessous
BANDS = [(1, 4), (4, 6), (6, 8), (8, 10), (10, 12), (12, 14), (14, 15), (15, 16)]
MON = ['Jan', 'Feb', 'Mar', 'Apr', 'May', 'Jun', 'Jul', 'Aug', 'Sep', 'Oct', 'Nov', 'Dec']
days = lambda k: calendar.monthrange(k // 100, k % 100)[1]
ml = lambda k: f'{MON[k % 100 - 1]} {k // 100}'
pct = lambda a, b: round(100 * (a / b - 1), 1) if a is not None and b else None


def sh(k, n):
    y, m = k // 100, k % 100 - 1 + n
    y += m // 12
    return y * 100 + m % 12 + 1


def main():
    D = json.load(io.open(os.path.join(ROOT, 'data', 'data.json'), encoding='utf-8'))
    SIX = json.load(io.open(os.path.join(ROOT, 'data', 'six_stock.json'), encoding='utf-8'))
    # ---- temperature par zone : mois et semaine
    tm = collections.defaultdict(lambda: [0.0, 0])
    tw = {}
    for r in D['bw_weekly']['rows']:
        if r.get('t') is None or not r.get('nt'):
            continue
        th = dt.date.fromisocalendar(r['y'], r['w'], 4)
        x = tm[(r['po'], th.year * 100 + th.month)]
        x[0] += r['t'] * r['nt']
        x[1] += r['nt']
        tw[(r['po'], r['y'], r['w'])] = r['t']
    T = {k: v[0] / v[1] for k, v in tm.items() if v[1]}
    C = collections.defaultdict(dict)
    for c in D['cohort']:
        if c['po'] and c['weight_kg']:
            C[(c['po'], c['cohort'])][c['year'] * 100 + c['month']] = c
    K = sorted({k for ser in C.values() for k in ser})
    last = K[-1]

    # ---- 1. tonnes et nombre de poissons recoltes par mois
    hk, hn = collections.defaultdict(float), collections.defaultdict(float)
    for ser in C.values():
        for k, c in ser.items():
            if c.get('harv_stk') and c.get('harv_kg'):
                hk[k] += c['harv_kg'] * GUT / 1e6
                hn[k] += c['harv_stk'] / 1e6
    months = []
    for k in [sh(last, -i) for i in range(12, -1, -1)]:
        if not hn.get(k) or not hn.get(k - 100):
            continue
        w, wl = hk[k] / hn[k], hk[k - 100] / hn[k - 100]
        months.append({'k': k, 'label': ml(k), 'kt': round(hk[k], 1), 'kt_ly': round(hk[k - 100], 1), 'fish_m': round(hn[k], 1), 'fish_m_ly': round(hn[k - 100], 1),
                       'w': round(w, 2), 'w_ly': round(wl, 2), 'kt_chg': pct(hk[k], hk[k - 100]), 'fish_chg': pct(hn[k], hn[k - 100]), 'w_chg': pct(w, wl)})
    ytd = [k for k in K if k // 100 == last // 100]
    year = {'label': f'Jan–{MON[last % 100 - 1]} {last // 100}', 'kt_chg': pct(sum(hk[k] for k in ytd), sum(hk[k - 100] for k in ytd)),
            'fish_chg': pct(sum(hn[k] for k in ytd), sum(hn[k - 100] for k in ytd)),
            'fish_m': round(sum(hn[k] for k in ytd), 1), 'fish_m_ly': round(sum(hn[k - 100] for k in ytd), 1)}

    # ---- 2 et 3. croissance par lot et par mois
    rows = []
    for (po, _), ser in C.items():
        for k, b in ser.items():
            a, t = ser.get(sh(k, -1)), T.get((po, k))
            if not a or not t or t < 1 or not a['stock'] or not b['stock'] or a['stock'] < 2e5 or a['weight_kg'] < 1:
                continue
            dead = (b.get('dead_stk') or 0) + (b.get('loss_stk') or 0)
            prod = b['stock'] * b['weight_kg'] - a['stock'] * a['weight_kg'] + (b.get('harv_kg') or 0) + dead * (a['weight_kg'] + b['weight_kg']) / 4
            gap = b['stock'] - a['stock'] + (b.get('harv_stk') or 0) + dead
            prod += -gap * 0.15 if gap > 0 else -gap * (a['weight_kg'] + b['weight_kg']) / 2
            gf = prod / ((a['stock'] + b['stock']) / 2)
            if a['weight_kg'] + gf <= 0 or not -30 < gf * 1000 / days(k) < 60:
                continue
            rows.append({'k': k, 'w0': a['weight_kg'], 't': t, 'g': gf * 1000 / days(k), 'n': a['stock'], 'mort': 100 * dead / a['stock']})
    wm = lambda rs, key: sum(r[key] * r['n'] for r in rs) / sum(r['n'] for r in rs)
    big = [r for r in rows if r['w0'] >= BIG]
    bands = []
    for lo, hi in BANDS:
        rs = [r for r in big if lo <= r['t'] < hi]
        if len(rs) >= 15:
            a = [r for r in rs if r['k'] > sh(last, -12)]
            b = [r for r in rs if 201901 <= r['k'] <= sh(last, -12)]
            bands.append({'lo': lo, 'hi': hi, 'n': len(rs), 'g_day': round(wm(rs, 'g'), 1), 'mort': round(wm(rs, 'mort'), 2),
                          'g_day_last12': round(wm(a, 'g'), 1) if len(a) >= 4 else None, 'g_day_before': round(wm(b, 'g'), 1) if len(b) >= 8 else None})
    best = max(b['g_day'] for b in bands)
    for b in bands:
        b['vs_best'] = round(100 * (b['g_day'] / best - 1))
    TG = {s['k']: s.get('tgc') for s in SIX.get('stocks', [])}
    growth = []
    for k in [sh(last, -i) for i in range(12, -1, -1)]:
        nv = [TG[y * 100 + k % 100] for y in range(2019, 2026) if TG.get(y * 100 + k % 100)]
        rs = [r for r in big if r['k'] == k]
        mn = [r for r in big if r['k'] % 100 == k % 100 and 2019 <= r['k'] // 100 <= 2025]
        if TG.get(k) and nv:
            growth.append({'big_mort_2019_2025': round(wm(mn, 'mort'), 2) if mn else None, 'k': k, 'label': ml(k), 'tgc': TG[k], 'tgc_2019_2025': round(S.mean(nv), 2), 'vs_normal': pct(TG[k], S.mean(nv)),
                           'big_g_day': round(wm(rs, 'g'), 1) if rs else None, 'big_mort': round(wm(rs, 'mort'), 2) if rs else None})

    # ---- 4. cette semaine : ou sont les gros poissons, a quelle temperature
    def exposure(y, w, kreg):
        tot = cold = hot = 0.0
        for (po, _), ser in C.items():
            c = ser.get(kreg)
            t = tw.get((po, y, w))
            if not c or t is None or not c['stock'] or c['weight_kg'] < BIG:
                continue
            b = c['stock'] * c['weight_kg']
            tot += b
            cold += b if t < COLD else 0
            hot += b if t > HOT else 0
        return (round(100 * cold / tot, 1), round(100 * hot / tot, 1)) if tot else (None, None)
    yw = max((y, w) for (_, y, w) in tw)
    cur = exposure(yw[0], yw[1], last)
    ly = exposure(yw[0] - 1, yw[1], sh(last, -12))
    zt = {po: t for (po, y, w), t in tw.items() if (y, w) == yw}
    week = {'year': yw[0], 'week': yw[1], 'cold_pct': cur[0], 'hot_pct': cur[1], 'cold_pct_ly': ly[0], 'hot_pct_ly': ly[1],
            'zone_min': round(min(zt.values()), 1), 'zone_max': round(max(zt.values()), 1), 'stock_from_register': ml(last)}

    # ---- 5. exportations de frais, quatre dernieres semaines
    X = {r[0]: r[2] for r in (D.get('ssb_weekly') or {}).get('rows', []) if r[1] == 0 and r[2]}
    exports = None
    if X:
        lw = sorted(X)[-4:]
        if all(X.get(k - 100) for k in lw):
            exports = {'weeks': f'{lw[0] % 100}–{lw[-1] % 100}', 'year': lw[-1] // 100, 't': round(sum(X[k] for k in lw)), 't_ly': round(sum(X[k - 100] for k in lw)),
                       'chg': pct(sum(X[k] for k in lw), sum(X[k - 100] for k in lw))}

    out = {'meta': {'generated': dt.date.today().isoformat(), 'register': last, 'register_label': ml(last), 'big_fish_kg_live': BIG, 'cold_c': COLD, 'hot_c': HOT,
                    'note': 'Thresholds are averages by production zone with the surface temperature reported by farms: an association, not a proven cause.'},
           'months': months, 'year': year, 'growth': growth, 'bands': bands, 'week': week, 'exports': exports}
    io.open(OUT, 'w', encoding='utf-8').write(json.dumps(out, ensure_ascii=False, separators=(',', ':')))
    m, g = months[-1], growth[-1]
    print(f"{m['label']}: {m['kt']} kt ({m['kt_chg']:+.1f} %), {m['fish_m']} M fish ({m['fish_chg']:+.1f} %), {m['w']} kg ({m['w_chg']:+.1f} %)")
    print('year', year)
    print(f"TGC {g['tgc']} vs {g['tgc_2019_2025']} ({g['vs_normal']:+.1f} %), big fish mortality {g['big_mort']} %/month")
    print('week', week, '\nexports', exports)


if __name__ == '__main__':
    main()
