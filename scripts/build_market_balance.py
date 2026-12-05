#!/usr/bin/env python3
"""
Equilibre du marche mondial du saumon atlantique : qui tire, qui pousse, et la tendance de prix a court terme.

    python3 scripts/build_market_balance.py      -> data/market_balance.json

Tout vient de fichiers deja dans data/ (Python standard, aucun appel) :
  - exportations par pays de destination des sept origines : Norvege (SSB), Chili, Feroe, Islande, Royaume-Uni, Canada,
    Australie (national_trade.json). C'est le « miroir » : ce que chaque marche recoit, vu par ceux qui l'expedient.
    Publie un a deux mois apres, bien avant les douanes des pays d'Asie (la Chine a un an de retard dans Comtrade).
  - Chili : frais entier, congele entier et filets frais sont de l'atlantique par leur code douanier ; les filets congeles
    melangent atlantique et coho : on n'en garde que la part d'atlantique du mois (douane chilienne, chile_customs.json).
  - prix : valeur / volume, en euros (taux mensuels de national_trade.json), donc sans l'effet de la couronne ou du dollar.
  - biomasse en mer en Norvege (registre) et prix export norvegien par semaine (SSB) pour la tendance en Europe ;
    douanes americaines (us_imports.json) pour la tendance aux Etats-Unis.

Volumes en equivalent poisson entier (filet / 0,62). Lecture d'un marche sur trois mois contre un an plus tot :
  volume en hausse + prix en hausse  = la demande tire        volume en hausse + prix en baisse = l'offre est poussee
  volume en baisse + prix en hausse  = manque                 volume en baisse + prix en baisse = demande faible
La tendance de prix est une lecture de signaux, avec ce que chacun a donne dans le passe : pas une prevision chiffree.
"""
import collections
import datetime as dt
import io
import json
import os
import statistics as S

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
OUT = os.path.join(ROOT, 'data', 'market_balance.json')
MON = ['Jan', 'Feb', 'Mar', 'Apr', 'May', 'Jun', 'Jul', 'Aug', 'Sep', 'Oct', 'Nov', 'Dec']
EU = set('AT BE BG CY CZ DE DK EE ES FI FR GR HR HU IE IT LT LU LV MT NL PL PT RO SE SI SK GB CH NO IS'.split())
ASIA = {'CN': 'China', 'HK': 'Hong Kong', 'JP': 'Japan', 'KR': 'South Korea', 'TH': 'Thailand', 'VN': 'Vietnam', 'TW': 'Taiwan', 'SG': 'Singapore',
        'MY': 'Malaysia', 'ID': 'Indonesia', 'PH': 'Philippines', 'IN': 'India'}
LATAM = set('BR MX AR CO PE UY PY EC CR PA DO GT'.split())
ORIG = {'NO': 'Norway', 'CL': 'Chile', 'FO': 'Faroes', 'GB': 'Scotland', 'IS': 'Iceland', 'CA': 'Canada', 'AU': 'Australia'}
ml = lambda k: f'{MON[k % 100 - 1]} {k // 100}'
pct = lambda a, b: round(100 * (a / b - 1), 1) if a is not None and b else None


def load(n):
    p = os.path.join(ROOT, 'data', n)
    return json.load(io.open(p, encoding='utf-8')) if os.path.exists(p) else {}


def sh(k, n):
    y, m = k // 100, k % 100 - 1 + n
    y += m // 12
    return y * 100 + m % 12 + 1


def block(iso):
    return 'Europe' if iso in EU else 'United States' if iso == 'US' else 'Asia' if iso in ASIA else 'Latin America' if iso in LATAM else 'Other markets'


def verdict(v, p):
    if v is None or p is None:
        return 'no reading'
    if v >= 3 and p >= 3: return 'demand pulls'
    if v >= 3 and p <= -3: return 'supply pushed'
    if v <= -3 and p >= 3: return 'shortage'
    if v <= -3 and p <= -3: return 'weak demand'
    return 'steady'


def netback(D, nok, usd):
    """Prix du saumon norvegien frais entier a la frontiere norvegienne (FOB, SSB), par marche, en euros : le fret et les
    droits de douane ne sont pas dedans, donc les marches se comparent. Et l'ecart avec le prix a l'arrivee des douanes
    chinoises (CIF) = fret et assurance payes en plus (estimation)."""
    P = collections.defaultdict(lambda: [0.0, 0.0])
    for k, hs, iso, kg, nk in D['ssb_exports']['rows']:
        b = 'china' if iso == 'CN' else 'usa' if iso == 'US' else 'europe' if iso in EU else None
        if hs == 0 and b and nok.get(k):
            P[(k, b)][0] += kg
            P[(k, b)][1] += nk / nok[k]
    cif = {m['k']: (m.get('origins') or {}).get('Norway') for m in (load('china_customs.json').get('months') or [])}
    ks = sorted({k for k, _ in P})
    if not ks:
        return {}
    pr = lambda k, b: round(P[(k, b)][1] / P[(k, b)][0], 2) if P[(k, b)][0] > 20000 else None
    rows = []
    for k in ks:
        r = {'k': k, 'label': ml(k), 'europe': pr(k, 'europe'), 'china': pr(k, 'china'), 'usa': pr(k, 'usa')}
        c = cif.get(k)
        if c and usd.get(k) and r['china']:
            r['china_cif'] = round(c['usd_kg'] / usd[k], 2)
            r['freight'] = round(r['china_cif'] - r['china'], 2)
        rows.append(r)
    years = []
    for y in sorted({k // 100 for k in ks}):
        R = [r for r in rows if r['k'] // 100 == y]
        av = lambda f: (lambda v: round(sum(v) / len(v), 2) if v else None)([r[f] for r in R if r.get(f) is not None])
        years.append({'year': y, 'months': len(R), 'europe': av('europe'), 'china': av('china'), 'usa': av('usa'), 'freight': av('freight'),
                      'eu_above_china': sum(1 for r in R if r['europe'] and r['china'] and r['europe'] >= r['china']),
                      'eu_above_usa': sum(1 for r in R if r['europe'] and r['usa'] and r['europe'] >= r['usa'])})
    # ---- a quoi tient la prime : part de 6 kg+ dans les abattages norvegiens (registre), 24 derniers mois
    st = {x['k']: x for x in (load('six_stock.json').get('stocks') or [])}
    pm = [(r['k'], r['label'], round(r['china'] - r['europe'], 2), st[r['k']]['share6']) for r in rows if r['europe'] and r['china'] and r['k'] in st and st[r['k']].get('share6') is not None][-24:]
    six = {}
    if len(pm) >= 12:
        n = len(pm)
        mx, my = sum(x[3] for x in pm) / n, sum(x[2] for x in pm) / n
        sx, sy = sum((x[3] - mx) ** 2 for x in pm) ** 0.5, sum((x[2] - my) ** 2 for x in pm) ** 0.5
        bands = []
        for lab, lo, hi in (('under 14 %', 0, 14), ('14 to 20 %', 14, 20), ('over 20 %', 20, 101)):
            v = [x[2] for x in pm if lo <= x[3] < hi]
            if v:
                bands.append({'label': lab, 'n': len(v), 'premium': round(sum(v) / len(v), 2)})
        six = {'corr': round(sum((x[3] - mx) * (x[2] - my) for x in pm) / (sx * sy), 2) if sx and sy else None, 'n': n, 'from': pm[0][1], 'to': pm[-1][1], 'bands': bands,
               'months': [{'label': x[1], 'premium': x[2], 'share6': x[3]} for x in pm[-12:]]}
    # ---- les autres bassins : meme lecture, statistiques d'export de chaque pays (frais entier), annee en cours
    N = load('national_trade.json')
    Q = collections.defaultdict(lambda: [0.0, 0.0])
    yr = ks[-1] // 100
    for k, o, d, f, t, _loc, eur in N.get('rows', []):
        b = 'china' if d == 'CN' else 'europe' if d in EU else None
        if f == 0 and b and eur and k // 100 == yr and o in ORIG:
            Q[(o, b)][0] += t
            Q[(o, b)][1] += eur
    origins = [{'origin': 'Norway', 'europe': years[-1]['europe'], 'china': years[-1]['china'], 'china_kt': round(sum(P[(k, 'china')][0] for k in ks if k // 100 == yr) / 1e6, 1)}]
    for o in ('FO', 'GB', 'IS', 'CL', 'AU'):
        e, c = Q[(o, 'europe')], Q[(o, 'china')]
        if c[0] > 500:
            origins.append({'origin': ORIG[o], 'europe': round(e[1] / e[0], 2) if e[0] > 2000 else None, 'china': round(c[1] / c[0], 2), 'china_kt': round(c[0] / 1000, 1)})
    # ---- fret mesure : les douanes americaines declarent a part le fret et l'assurance, et les droits (frais entier)
    U = load('us_imports.json')
    uy = (U.get('meta') or {}).get('last', 0) // 100
    X = collections.defaultdict(lambda: [0.0, 0.0, 0.0, 0.0])
    for r in U.get('rows', []):
        if r[2] == 0 and r[0] // 100 == uy:
            x = X[r[1]]
            x[0] += r[3]; x[1] += r[4]; x[2] += r[6]; x[3] += r[7]
    us_freight = [{'origin': ORIG[o], 'kt': round(X[o][0] / 1000, 1), 'value': round(X[o][1] / X[o][0], 2), 'freight': round(X[o][3] / X[o][0], 2), 'duty': round(X[o][2] / X[o][0], 2)}
                  for o in ('NO', 'FO', 'GB', 'CL', 'IS', 'CA') if X[o][0] > 1000]
    both = [r for r in rows if r['europe'] and r['china']]
    bus = [r for r in rows if r['europe'] and r['usa']]
    return {'months': rows[-13:], 'years': years, 'n': len(both), 'six': six, 'origins': origins, 'origins_year': yr, 'us_freight': us_freight, 'us_freight_year': uy,
            'eu_above_china': [r['label'] for r in both if r['europe'] >= r['china']],
            'eu_above_usa': [r['label'] for r in bus if r['europe'] >= r['usa']],
            'note': 'Fresh whole Norwegian salmon, value declared at the Norwegian border (SSB), euros per kg: no freight, no import duty. '
                    'China buys mostly fish of 6 kg and more, Europe mostly 3 to 6 kg: part of the gap is the size, not the market. '
                    'Freight = price on arrival declared to Chinese customs minus the price at the Norwegian border, an estimate (fish leaving one month can arrive the next).'}


def main():
    D, N, CC, U = load('data.json'), load('national_trade.json'), load('chile_customs.json'), load('us_imports.json')
    fx = (N.get('meta') or {}).get('fx') or {}
    nok = {int(k): v for k, v in (fx.get('NOK') or {}).items()}
    usd = {int(k): v for k, v in (fx.get('USD') or {}).items()}
    # ---- flux : (origine, destination, mois) -> [tonnes equivalent entier, milliers d'euros]
    F = collections.defaultdict(lambda: [0.0, 0.0])
    lastm = collections.defaultdict(int)
    WN = {0: 1.0, 1: 1 / 0.62, 2: 1 / 0.62, 3: 1.0}          # SSB : frais entier, filet frais, filet congele, congele entier
    for k, hs, iso, kg, nk in D['ssb_exports']['rows']:
        if not nok.get(k):
            continue
        x = F[('NO', iso, k)]
        x[0] += kg * WN[hs] / 1000
        x[1] += nk / nok[k] / 1000
        lastm['NO'] = max(lastm['NO'], k)
    atl = {}                                                  # part d'atlantique dans les filets congeles chiliens
    for ks, m in (CC.get('months') or {}).items():
        sf = m.get('species_form') or {}
        tot = sum(v[0] for s, v in sf.items() if s.endswith('|frozen fillets') and not s.startswith('trout'))
        atl[int(ks)] = (sf.get('atlantic|frozen fillets', [0])[0] / tot) if tot else 0.45
    WF = {0: 1.0, 1: 1.0, 2: 1 / 0.62, 3: 1 / 0.62}          # national_trade : frais entier, congele entier, filets frais, filets congeles
    for k, o, d, f, t, _loc, eur in N.get('rows', []):
        if f not in WF or o not in ORIG:
            continue
        a = atl.get(k, 0.45) if (o == 'CL' and f == 3) else 1.0
        x = F[(o, d, k)]
        x[0] += t * WF[f] * a
        x[1] += (eur or 0) * a
        lastm[o] = max(lastm[o], k)
    end = min(lastm['NO'], lastm['CL'])                        # dernier mois connu des deux grands
    l3, l12 = [sh(end, -i) for i in range(3)], [sh(end, -i) for i in range(12)]

    def agg(sel, ks, origins=None):
        """volume et valeur sur les mois ks ; un mois ne compte que si l'origine l'a publie cette annee ET l'an dernier"""
        t = e = t0 = e0 = 0.0
        for (o, d, k), v in F.items():
            if k in ks and sel(d) and (origins is None or o in origins) and k <= lastm[o]:
                t += v[0]; e += v[1]
                w = F.get((o, d, k - 100))
                if w: t0 += w[0]; e0 += w[1]
        return t, e, t0, e0

    def read(sel, ks, origins=None):
        t, e, t0, e0 = agg(sel, ks, origins)
        if t < 200 or t0 < 200:
            return None
        return {'kt': round(t / 1000, 1), 'vol': pct(t, t0), 'price': pct(e / t, e0 / t0), 'eur_kg': round(e / t, 2)}

    def market(name, sel):
        a, b = read(sel, l3), read(sel, l12)
        if not a:
            return None
        by = []
        for o in ORIG:
            r = read(sel, l3, {o})
            if r and r['kt'] >= 0.02 * a['kt']:
                by.append({'origin': ORIG[o], 'kt': r['kt'], 'vol': r['vol'], 'price': r['price']})
        return {'name': name, **a, 'vol_12m': b and b['vol'], 'price_12m': b and b['price'], 'reading': verdict(a['vol'], a['price']),
                'origins': sorted(by, key=lambda x: -x['kt'])}

    blocks = [m for m in (market(b, lambda d, b=b: block(d) == b) for b in ('Europe', 'United States', 'Asia', 'Latin America', 'Other markets')) if m]
    world = market('World', lambda d: True)
    asia = [m for m in (market(n, lambda d, i=i: d == i) for i, n in ASIA.items()) if m]
    asia.sort(key=lambda x: -x['kt'])
    tot3 = world['kt']
    for m in blocks:
        m['share'] = round(100 * m['kt'] / tot3)
    # 12 derniers mois par pays d'Asie, en barres
    asia_months = []
    for k in [sh(end, -i) for i in range(11, -1, -1)]:
        a = sum(v[0] for (o, d, kk), v in F.items() if kk == k and d in ASIA and kk <= lastm[o]) / 1000
        b = sum(v[0] for (o, d, kk), v in F.items() if kk == k - 100 and d in ASIA and k <= lastm[o]) / 1000
        asia_months.append({'label': ml(k), 'kt': round(a, 1), 'kt_ly': round(b, 1)})
    supply = []
    for o, n in ORIG.items():
        r, r12 = read(lambda d: True, l3, {o}), read(lambda d: True, l12, {o})
        if r:
            supply.append({'origin': n, 'kt': r['kt'], 'vol': r['vol'], 'price': r['price'], 'vol_12m': r12 and r12['vol'], 'to': ml(min(end, lastm[o]))})

    # ---- tendance Europe : biomasse norvegienne (signal avance), saison, absorption
    bio = collections.defaultdict(float)
    for c in D['cohort']:
        if c.get('stock') and c.get('weight_kg'):
            bio[c['year'] * 100 + c['month']] += c['stock'] * c['weight_kg']
    reg = max(bio)
    pw = collections.defaultdict(lambda: [0.0, 0.0])
    for yw, p, t, px in D['ssb_weekly']['rows']:
        if p == 0 and t and px:
            d_ = dt.date.fromisocalendar(yw // 100, yw % 100, 4)
            k = d_.year * 100 + d_.month
            pw[k][0] += t * px / (nok.get(k) or nok[max(nok)]); pw[k][1] += t
    PX = {k: v[0] / v[1] for k, v in pw.items()}              # prix export norvegien, frais, EUR/kg
    pk = max(PX)
    byoy = lambda k: pct(bio.get(k), bio.get(k - 100))
    pyoy = lambda k: pct(PX.get(k), PX.get(k - 100))
    bands = []
    for lo, hi, lab in ((-99, -3, 'below −3 %'), (-3, 0, '−3 to 0 %'), (0, 3, '0 to +3 %'), (3, 6, '+3 to +6 %'), (6, 99, 'above +6 %')):
        v = [pyoy(k) for k in PX if 201901 <= k <= pk and pyoy(k) is not None and byoy(sh(k, -2)) is not None and lo <= byoy(sh(k, -2)) < hi]
        if v:
            bands.append({'lo': lo, 'hi': hi, 'label': lab, 'n': len(v), 'price': round(S.mean(v)), 'up_pct': round(100 * sum(1 for x in v if x > 0) / len(v))})
    b_now = byoy(reg)
    band = next((b for b in bands if b_now is not None and b['lo'] <= b_now < b['hi']), None)
    seas = lambda P, k, n: [100 * (P[y * 100 + sh(k, n) % 100 + (100 if sh(k, n) % 100 < k % 100 else 0)] / P[y * 100 + k % 100] - 1)
                            for y in range(2018, k // 100) if y * 100 + k % 100 in P and (y * 100 + sh(k, n) % 100 + (100 if sh(k, n) % 100 < k % 100 else 0)) in P]
    se = seas(PX, pk, 2)
    eu_blk = next((m for m in blocks if m['name'] == 'Europe'), None)
    as_blk = next((m for m in blocks if m['name'] == 'Asia'), None)
    score = (1 if band and band['up_pct'] >= 60 else -1 if band and band['up_pct'] <= 40 else 0) + (1 if se and S.mean(se) >= 4 else -1 if se and S.mean(se) <= -4 else 0) \
        + (1 if eu_blk and eu_blk['reading'] in ('demand pulls', 'shortage') else -1 if eu_blk and eu_blk['reading'] in ('supply pushed', 'weak demand') else 0)
    europe = {'direction': 'up' if score >= 2 else 'down' if score <= -2 else 'slightly up' if score == 1 else 'slightly down' if score == -1 else 'flat',
              'price_eur_kg': round(PX[pk], 2), 'price_month': ml(pk), 'price_yoy': pyoy(pk),
              'signals': [
                  {'name': 'Norwegian biomass at sea', 'value': f"{b_now:+.1f} % on a year ({ml(reg)} register)" if b_now is not None else 'not available',
                   'means': (f"in the past, with biomass {band['label']}, the price two months later was {band['price']:+d} % on a year on average and up {band['up_pct']} times out of 100 ({band['n']} months)" if band else 'no history for this level')},
                  {'name': 'Season', 'value': f"{ml(pk)} to {MON[sh(pk, 2) % 100 - 1]}: {S.mean(se):+.0f} % on average since 2018" if se else 'not available',
                   'means': f"the price rose {sum(1 for x in se if x > 0)} years out of {len(se)} over these two months" if se else ''},
                  {'name': 'What Europe absorbs', 'value': f"volume {eu_blk['vol']:+.0f} %, price {eu_blk['price']:+.0f} % in euros over three months" if eu_blk else 'not available',
                   'means': eu_blk['reading'] if eu_blk else ''},
                  {'name': 'Asia', 'value': f"volume {as_blk['vol']:+.0f} %, price {as_blk['price']:+.0f} %" if as_blk else 'not available',
                   'means': 'when Asia takes more, less Norwegian fish stays in Europe' if as_blk and as_blk['vol'] and as_blk['vol'] > 3 else 'no extra pull from Asia'}],
              'bands': bands,
              'limit': 'Read as a lean, not a number. The biomass rule rests on 2019–2026, two big episodes (2022, 2024). Demand is read from what each market pays, it is not measured.'}

    # ---- tendance Etats-Unis : ce qui arrive (Chili, Canada), ce que le marche paie
    us = collections.defaultdict(lambda: [0.0, 0.0])
    for ym, o, f, t, kusd, *_ in U.get('rows', []):
        if f in (0, 2):
            us[(f, ym)][0] += kusd; us[(f, ym)][1] += t
            us[(f, o, ym)][0] += kusd; us[(f, o, ym)][1] += t
    ulast = (U.get('meta') or {}).get('last')
    usd_kg = lambda f, k: us[(f, k)][0] / us[(f, k)][1] if us.get((f, k)) and us[(f, k)][1] else None
    u3 = [sh(ulast, -i) for i in range(3)]
    def uread(f, o=None):
        key = lambda k: (f, o, k) if o else (f, k)
        t, v = sum(us[key(k)][1] for k in u3), sum(us[key(k)][0] for k in u3)
        t0, v0 = sum(us[key(k - 100)][1] for k in u3), sum(us[key(k - 100)][0] for k in u3)
        return {'kt': round(t / 1000, 1), 'vol': pct(t, t0), 'price': pct(v / t, v0 / t0) if t and t0 else None} if t and t0 else None
    whole, fillet = uread(0), uread(2)
    ca, clf = uread(0, 'CA'), uread(2, 'CL')
    PU = {k: usd_kg(0, k) for k in range(201801, ulast + 1) if usd_kg(0, k)}
    su = seas(PU, ulast, 2)
    anch = [a for a in (load('chile_market.json').get('anchors') or []) if a.get('metric') == 'biomass_yoy_pct' and a.get('use')]
    cl_to_us = read(lambda d: d == 'US', l3, {'CL'})
    tight = sum(1 for x in (ca, clf) if x and x['vol'] is not None and x['vol'] <= -3) + (1 if anch and anch[-1]['value'] <= -3 else 0)
    loose = sum(1 for x in (ca, clf) if x and x['vol'] is not None and x['vol'] >= 8)
    paying = sum(1 for x in (whole, fillet) if x and x['price'] is not None and x['price'] >= 5)
    sc = (1 if tight >= 2 else 0) + (1 if paying == 2 else 0) - (1 if loose >= 2 else 0) + (1 if su and S.mean(su) >= 4 else -1 if su and S.mean(su) <= -4 else 0)
    usa = {'direction': 'up' if sc >= 2 else 'slightly up' if sc == 1 else 'down' if sc <= -2 else 'slightly down' if sc == -1 else 'flat',
           'to': ml(ulast), 'whole_usd_kg': round(usd_kg(0, ulast), 2), 'fillet_usd_kg': round(usd_kg(2, ulast), 2),
           'signals': [
               {'name': 'Fresh whole fish arriving', 'value': f"volume {whole['vol']:+.0f} %, price {whole['price']:+.0f} % in dollars over three months" if whole else 'not available', 'means': verdict(whole['vol'], whole['price']) if whole else ''},
               {'name': 'Fresh fillets arriving', 'value': f"volume {fillet['vol']:+.0f} %, price {fillet['price']:+.0f} %" if fillet else 'not available', 'means': verdict(fillet['vol'], fillet['price']) if fillet else ''},
               {'name': 'Canada, whole fish', 'value': f"volume {ca['vol']:+.0f} % over three months" if ca else 'not available', 'means': 'each Canadian gap lifts the whole-fish price' if ca and ca['vol'] <= -3 else 'no gap'},
               {'name': 'Chile, Atlantic to the United States', 'value': (f"volume {cl_to_us['vol']:+.0f} %, price {cl_to_us['price']:+.0f} % in euros to {ml(min(end, lastm['CL']))}" if cl_to_us else 'not available'),
                'means': (f"Chilean biomass {anch[-1]['value']:+.1f} % on a year ({anch[-1]['source']}): less fish to come" if anch and anch[-1]['value'] < 0 else 'Chilean biomass not falling')},
               {'name': 'Season', 'value': f"{ml(ulast)} to {MON[sh(ulast, 2) % 100 - 1]}: {S.mean(su):+.0f} % on average since 2018 (whole fish)" if su else 'not available',
                'means': f"up {sum(1 for x in su if x > 0)} years out of {len(su)}" if su else ''}],
           'limit': 'No indicator has announced the American price ahead in our tests: this reads the pressure of the moment (what arrives, what is paid). US customs lag by two months.'}

    # ---- change : le meme poisson, vu par celui qui l'achete (euro, dollar) et par celui qui le vend (couronne)
    wk = sorted((yw, t, px) for yw, p, t, px in D['ssb_weekly']['rows'] if p == 0 and t and px)
    W = {yw: (t, px) for yw, t, px in wk}
    l4 = [yw for yw, _, _ in wk[-4:]]
    def wavg(yws, cur):
        num = den = 0.0
        for yw in yws:
            if yw not in W:
                return None
            d_ = dt.date.fromisocalendar(yw // 100, yw % 100, 4)
            k = d_.year * 100 + d_.month
            r = 1.0 if cur == 'NOK' else 1 / (nok.get(k) or nok[max(nok)]) if cur == 'EUR' else (usd.get(k) or usd[max(usd)]) / (nok.get(k) or nok[max(nok)])
            num += W[yw][0] * W[yw][1] * r; den += W[yw][0]
        return num / den if den else None
    fxm = max(k for k in nok if k in usd)
    cur_ = {c: (wavg(l4, c), wavg([yw - 100 for yw in l4], c)) for c in ('NOK', 'EUR', 'USD')}
    currency = {'weeks': f'{l4[0] % 100}–{l4[-1] % 100}', 'year': l4[-1] // 100, 'fx_month': ml(fxm),
                'price': {c: {'now': round(a, 2), 'ly': round(b, 2), 'chg': pct(a, b)} for c, (a, b) in cur_.items() if a and b},
                'nok_per_eur': [round(nok[fxm], 2), round(nok[fxm - 100], 2)], 'usd_per_eur': [round(usd[fxm], 3), round(usd[fxm - 100], 3)],
                'nok_vs_eur': pct(nok[fxm - 100], nok[fxm]), 'usd_vs_eur': pct(usd[fxm - 100], usd[fxm]),
                'nok_per_usd': [round(nok[fxm] / usd[fxm], 2), round(nok[fxm - 100] / usd[fxm - 100], 2)], 'nok_vs_usd': pct(nok[fxm - 100] / usd[fxm - 100], nok[fxm] / usd[fxm])}

    # ---- focus Asie : volumes reels en milliers de tonnes, par trimestre, et part du marche mondial
    def qtot(sel, yy, qq, origin=None):
        ks = [yy * 100 + m for m in range(3 * qq - 2, 3 * qq + 1)]
        v = [x[0] for (o, d, k), x in F.items() if k in ks and sel(d) and (origin is None or o == origin)]
        return sum(v) / 1000 if v else None
    ey, eq = end // 100, (end % 100) // 3 if end % 100 % 3 == 0 else (end % 100 - 1) // 3
    if eq == 0:
        ey, eq = ey - 1, 4
    focus = []
    for i in range(7, -1, -1):
        yy, qq = ey, eq - i
        while qq < 1:
            yy, qq = yy - 1, qq + 4
        a, c, w_ = qtot(lambda d: d in ASIA, yy, qq), qtot(lambda d: d == 'CN', yy, qq), qtot(lambda d: True, yy, qq)
        a0, c0, w0 = qtot(lambda d: d in ASIA, yy - 1, qq), qtot(lambda d: d == 'CN', yy - 1, qq), qtot(lambda d: True, yy - 1, qq)
        if not (a and c and w_):
            continue
        full = bool(a0 and c0 and w0 and qtot(lambda d: True, yy - 1, qq, 'CL'))          # un an plus tot connu pour toutes les origines
        focus.append({'q': f'Q{qq} {yy}', 'asia': round(a, 1), 'china': round(c, 1), 'rest_asia': round(a - c, 1), 'world': round(w_),
                      'asia_share': round(100 * a / w_, 1), 'china_share': round(100 * c / w_, 1),
                      'asia_add': round(a - a0, 1) if full else None, 'china_add': round(c - c0, 1) if full else None, 'world_add': round(w_ - w0) if full else None,
                      'china_share_ly': round(100 * c0 / w0, 1) if full else None})
    china_orig = []
    for o, n in ORIG.items():
        a, a0 = qtot(lambda d: d == 'CN', ey, eq, o), qtot(lambda d: d == 'CN', ey - 1, eq, o)
        if a and a >= 0.3:
            china_orig.append({'origin': n, 'kt': round(a, 1), 'kt_ly': round(a0 or 0, 1), 'add': round(a - (a0 or 0), 1)})
    china_orig.sort(key=lambda x: -x['kt'])
    asia_focus = {'quarters': focus, 'china_by_origin': china_orig, 'china_by_origin_q': f'Q{eq} {ey}',
                  'note': 'Thousand tonnes of Atlantic salmon, whole-fish equivalent, shipped by the seven producing countries. World = everything they export. Hong Kong is counted apart from China.'}

    # ---- gros poisson norvegien : ce que l'Asie prend, ce qui reste pour les autres marches
    SIX = load('six_stock.json')
    h6 = {s['k']: s['h6'] for s in SIX.get('stocks', [])}
    f6 = {m['k']: m.get('fcst_last_season') for f in (SIX.get('forecast') or []) + (SIX.get('forecast_ext') or []) for m in f.get('months', [])}
    fw = collections.defaultdict(float)                       # frais entier norvegien par destination et par mois, kt
    for k, hs, iso, kg, _nk in D['ssb_exports']['rows']:
        if hs == 0:
            fw[('CN' if iso == 'CN' else 'AS' if iso in ASIA else 'XX', k)] += kg / 1e6
    qm = lambda y, q: [y * 100 + m for m in range(3 * q - 2, 3 * q + 1)]
    qsum = lambda d, ks: sum(d[k] for k in ks) if all(d.get(k) is not None for k in ks) else None
    asia_k = lambda ks: sum(fw[('CN', k)] + fw[('AS', k)] for k in ks)
    cn_k = lambda ks: sum(fw[('CN', k)] for k in ks)
    big = []
    lastq = (lastm['NO'] // 100, (lastm['NO'] % 100) // 3) if lastm['NO'] % 100 % 3 == 0 else (lastm['NO'] // 100, (lastm['NO'] % 100 - 1) // 3)
    y_, q_ = lastq if lastq[1] else (lastq[0] - 1, 4)
    for i in range(5, -1, -1):
        yy, qq = y_, q_ - i
        while qq < 1:
            yy, qq = yy - 1, qq + 4
        ks, ks0 = qm(yy, qq), qm(yy - 1, qq)
        a, a0 = qsum(h6, ks), qsum(h6, ks0)
        if a is None or a0 is None:
            continue
        big.append({'q': f'Q{qq} {yy}', 'six': round(a, 1), 'six_ly': round(a0, 1), 'china': round(cn_k(ks), 1), 'china_ly': round(cn_k(ks0), 1),
                    'asia': round(asia_k(ks), 1), 'asia_ly': round(asia_k(ks0), 1), 'left': round(a - asia_k(ks), 1), 'left_ly': round(a0 - asia_k(ks0), 1)})
    nq = (y_, q_ + 1) if q_ < 4 else (y_ + 1, 1)             # premier trimestre entierement a venir, s'il est prevu
    scens = []
    for _ in range(3):
        ks = qm(*nq)
        fc = [f6.get(k) if h6.get(k) is None else h6[k] for k in ks]
        ks0 = qm(nq[0] - 1, nq[1])
        if all(v is not None for v in fc) and any(h6.get(k) is None for k in ks) and qsum(h6, ks0) is not None and all((('CN', k) in fw) for k in ks0):
            six, six0, c0, a0 = sum(fc), qsum(h6, ks0), cn_k(ks0), asia_k(ks0)
            pace = pct(cn_k(l3), cn_k([k - 100 for k in l3]))
            scens.append({'q': f'Q{nq[1]} {nq[0]}', 'six': round(six, 1), 'six_ly': round(six0, 1), 'extra': round(six - six0, 1), 'china_ly': round(c0, 1), 'asia_ly': round(a0, 1),
                    'china_pace': pace, 'left_ly': round(six0 - a0, 1),
                    'cases': [{'label': lab, 'china': round(c0 * (1 + g / 100), 1), 'absorbed': round(c0 * g / 100, 1), 'to_place': round(six - six0 - c0 * g / 100, 1),
                               'left': round(six - (a0 + c0 * g / 100), 1)}
                              for lab, g in ((f'China keeps its pace ({pace:+.0f} %)', pace or 0), ('China flat', 0), ('China −15 %', -15))]})
        nq = (nq[0], nq[1] + 1) if nq[1] < 4 else (nq[0] + 1, 1)
    cn3 = pct(cn_k([sh(lastm['NO'], -i) for i in range(3)]), cn_k([sh(lastm['NO'], -i) - 100 for i in range(3)]))
    bigfish = {'quarters': big, 'scenarios': scens[:2], 'china_3m': cn3, 'china_3m_to': ml(lastm['NO']),
               'note': 'Norway only. 6 kg+ harvested: estimated from the biomass register. Fresh whole salmon shipped to Asia is taken as big fish: a strong assumption (South Korea and Japan also buy 5–6 kg), so read the direction. No price by size is public.'}

    out = {'meta': {'generated': dt.date.today().isoformat(), 'to': end, 'to_label': ml(end), 'months': f'{ml(l3[-1])[:3]}–{ml(end)}',
                    'last_by_origin': {ORIG[o]: ml(k) for o, k in lastm.items()},
                    'unit': 'thousand tonnes, whole-fish equivalent (fillets / 0.62); prices in euros per kg of whole-fish equivalent; changes on the same months a year earlier',
                    'method': 'Exports of the seven producing countries by destination: what each market receives, as declared by those who ship it. Atlantic salmon only; Chilean frozen fillets keep the Atlantic share of the month.',
                    'limits': ['Exporter statistics: fish landed in one country and processed for another (Poland, Netherlands, Denmark, Vietnam) is counted where it lands.',
                               'Russia, domestic sales in each producing country and Chinese farmed salmon are not in the picture.',
                               'China publishes its own monthly customs with a long delay in open data; the mirror here is one to two months old.']},
           'world': world, 'markets': blocks, 'asia': asia, 'asia_months': asia_months, 'supply': supply, 'currency': currency, 'asia_focus': asia_focus, 'netback': netback(D, nok, usd), 'big_fish': bigfish, 'europe': europe, 'usa': usa}
    io.open(OUT, 'w', encoding='utf-8').write(json.dumps(out, ensure_ascii=False, separators=(',', ':')))
    print('to', ml(end), {ORIG[o]: k for o, k in lastm.items()})
    for m in blocks + [world]:
        print(f"  {m['name']:14} {m['kt']:6.1f} kt  vol {m['vol']:+5.1f} %  price {m['price']:+5.1f} %  -> {m['reading']:14} | 12m {m['vol_12m']:+.1f} / {m['price_12m']:+.1f}", [(o['origin'], o['vol']) for o in m['origins'][:4]])
    for m in asia[:9]:
        print(f"    {m['name']:12} {m['kt']:5.1f} kt vol {m['vol']:+6.1f} % price {m['price']:+5.1f} % {m['reading']:14} 12m {m['vol_12m']}", [(o['origin'], o['kt'], o['vol']) for o in m['origins'][:3]])
    print('supply', [(s['origin'], s['kt'], s['vol'], s['price']) for s in supply])
    print('asia focus', json.dumps(asia_focus))
    print('currency', currency)
    print('EUROPE', europe['direction'], [(s['name'], s['value'], s['means']) for s in europe['signals']])
    print('USA', usa['direction'], [(s['name'], s['value'], s['means']) for s in usa['signals']])


if __name__ == '__main__':
    main()
