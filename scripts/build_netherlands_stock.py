#!/usr/bin/env python3
"""
Bilan mensuel du saumon aux Pays-Bas, « cote fournisseurs ».

Les importations declarees par les Pays-Bas sous-comptent les arrivees (2025 : 100 kt d'entier
frais declares, alors que la Norvege seule declare en avoir expedie 101 kt, et que les exportations
neerlandaises de filets depassent ce que l'entier declare permet de produire). Le CBS (table
85430NED) donne les memes chiffres qu'Eurostat, quatre mois plus tard. On reconstruit donc les
entrees a partir de ce que les fournisseurs declarent expedier vers les Pays-Bas :

  Norvege (SSB, data/data.json), Feroe / Islande / Royaume-Uni (data/national_trade.json),
  Danemark, France, Allemagne, Suede hors reexpedition (data/national_imports.json, statistiques
  nationales : sans le transit que compte Eurostat), Pologne et Irlande (Eurostat),
  et, pour les autres origines, les importations declarees par les Pays-Bas (Eurostat).
  La Suede n'est pas comptee comme fournisseur : le saumon norvegien qui y est dedouane est deja
  dans les exportations norvegiennes vers les Pays-Bas.

  Sorties : exportations declarees par les Pays-Bas (Eurostat). Mois recents incomplets : estimes
  avec les importations depuis les Pays-Bas declarees par leurs clients (France, Danemark,
  Royaume-Uni, Suede, Allemagne ; Etats-Unis via data/us_imports.json), rapportees a leur part
  des 12 derniers mois complets.

  reste = entrees - sorties (equivalent poisson entier) = consommation neerlandaise + variation de stock.
Le niveau absolu est incertain (environ +/- 15 kt par an) : on lit l'ecart a la meme periode des
annees precedentes, pas le niveau.

Sortie : data/netherlands_stock.json

    python3 scripts/build_netherlands_stock.py
"""
import collections
import datetime as dt
import json
import os

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
D = lambda f: os.path.join(ROOT, 'data', f)
EU_F = {0: 1.0, 1: 1.0, 2: 1.65, 3: 1.65, 4: 1.65, 5: 1.85, 6: 1.85}
SSB_F = {0: 1.0, 1: 1.65, 2: 1.65, 3: 1.0}
US_F = {0: 1.0, 1: 1.0, 2: 1.65, 3: 1.65, 5: 1.85}
FROZEN = (1, 3)
COMPLETE = 0.6
NAT_SUPPLIERS = ('DK', 'FR', 'DE')            # statistiques nationales : exportations vers NL
EU_SUPPLIERS = ('PL', 'IE')                    # Eurostat : exportations vers NL
PRODUCERS = ('NO', 'FO', 'IS', 'GB')
SKIP_IN_NL_DECL = set(PRODUCERS) | set(NAT_SUPPLIERS) | set(EU_SUPPLIERS) | {'SE'}
MIRROR = ('FR', 'DK', 'GB', 'SE', 'DE')


def ym_add(ym, n):
    y, m = divmod(ym, 100)
    t = y * 12 + m - 1 + n
    return (t // 12) * 100 + t % 12 + 1


def load(name, default):
    try:
        return json.load(open(D(name)))
    except Exception:
        return default


def main():
    eu = load('eurostat.json', {'rows': [], 'meta': {}})
    ssb = load('data.json', {})['ssb_exports']
    nt = load('national_trade.json', {'rows': []})
    ni = load('national_imports.json', {'rows': [], 'meta': {}})
    us = load('us_imports.json', {'rows': []})

    src = collections.defaultdict(lambda: collections.defaultdict(float))   # fournisseur -> mois -> t WFE
    for k, hs, iso, kg, nok in ssb['rows']:
        if iso == 'NL':
            src['NO'][int(k)] += kg / 1000 * SSB_F[hs]
    for r in nt['rows']:
        if r[2] == 'NL' and r[1] in ('FO', 'IS', 'GB'):
            src[r[1]][r[0]] += r[4] * EU_F[r[3]]
    mirror = collections.defaultdict(lambda: collections.defaultdict(float))  # client -> mois -> t WFE recus des Pays-Bas
    for ym, rep, partner, pr, fl, t, val in ni['rows']:
        if partner != 'NL':
            continue
        if fl == 2 and rep in NAT_SUPPLIERS:
            src[rep][ym] += t * EU_F[pr]
        if fl == 1 and rep in MIRROR:
            mirror[rep][ym] += t * EU_F[pr]
    for r in us['rows']:
        if r[1] == 'NL' and r[2] in US_F:
            mirror['US'][r[0]] += r[3] * US_F[r[2]]
    exp = collections.defaultdict(float); frozen_exp = collections.defaultdict(float); frozen_imp = collections.defaultdict(float)
    nl_imp = collections.defaultdict(float)
    for ym, rep, p, pr, fl, t, k in eu['rows']:
        if rep in EU_SUPPLIERS and p == 'NL' and fl == 2:
            src[rep][ym] += t * EU_F[pr]
        if rep == 'NL':
            if fl == 2:
                exp[ym] += t * EU_F[pr]
                if pr in FROZEN: frozen_exp[ym] += t * EU_F[pr]
            else:
                nl_imp[ym] += t * EU_F[pr]
                if pr in FROZEN: frozen_imp[ym] += t * EU_F[pr]
                if p not in SKIP_IN_NL_DECL:
                    src['other (NL customs)'][ym] += t * EU_F[pr]

    first = 202301
    last_eu = max(exp) if exp else first
    last = max(max(src['NO']), last_eu)
    months = []
    m = first
    while m <= last:
        months.append(m); m = ym_add(m, 1)

    def trailing(fn, upto, n=12):
        vals = []; x = ym_add(upto, -1)
        while x >= first and len(vals) < n:
            v = fn(x)
            if v is not None:
                vals.append(v)
            x = ym_add(x, -1)
        return sum(vals) / len(vals) if vals else None

    rows = []; exp_ok = {}
    for m in months:
        # entrees : chaque fournisseur ; s'il n'a pas encore publie le mois, sa moyenne des 3 derniers mois connus
        inflow = 0.0; parts = {}; est = []
        for s, d in src.items():
            if d.get(m):
                parts[s] = d[m]
            elif m > max(d):
                v = trailing(lambda x: d.get(x), m, 3)
                if v:
                    parts[s] = v; est.append(s)
            inflow += parts.get(s, 0)
        mir_now = {r: d[m] for r, d in mirror.items() if d.get(m)}
        share = trailing(lambda x: (sum(mirror[r].get(x, 0) for r in mir_now) / exp[x]) if exp_ok.get(x) and exp.get(x) and all(mirror[r].get(x) for r in mir_now) else None, m) if mir_now else None
        expected = sum(mir_now.values()) / share if (mir_now and share) else None
        recent = m > ym_add(last_eu, -3)
        exp_ok[m] = exp.get(m, 0) > 0 and (not recent or expected is None or exp[m] >= COMPLETE * expected)
        if exp_ok[m]:
            e_val, e_src = exp[m], 'NL customs (Eurostat)'
        elif expected is not None:
            e_val, e_src = expected, 'estimate: mirror %s = %.0f%% of NL exports' % ('+'.join(sorted(mir_now)), share * 100)
        else:
            e_val, e_src = None, None
        rows.append({'ym': m, 'inflow': round(inflow / 1000, 2), 'norway': round(parts.get('NO', 0) / 1000, 2),
                     'inflow_estimated': est, 'exp': None if e_val is None else round(e_val / 1000, 2),
                     'net': None if e_val is None else round((inflow - e_val) / 1000, 2), 'exp_src': e_src,
                     'nl_declared_imports': round(nl_imp[m] / 1000, 2) if exp_ok[m] else None,
                     'frozen_exp': round(frozen_exp[m] / 1000, 2) if exp_ok[m] else None,
                     'frozen_imp': round(frozen_imp[m] / 1000, 2) if exp_ok[m] else None})
    by = {r['ym']: r for r in rows}
    for r in rows:
        y, mo = divmod(r['ym'], 100)
        ref = [by.get((y - k) * 100 + mo, {}).get('net') for k in (1, 2)]
        ref = [x for x in ref if x is not None]
        r['excess_vs_prev_years'] = round(r['net'] - sum(ref) / len(ref), 2) if (r['net'] is not None and ref) else None
    cum = {}
    for y in sorted({r['ym'] // 100 for r in rows}):
        c = 0; s = []
        for mo in range(1, 13):
            r = by.get(y * 100 + mo)
            if not r or r['net'] is None:
                break
            c += r['net']; s.append(round(c, 2))
        cum[str(y)] = s
    res = {'meta': {'built': dt.date.today().isoformat(), 'unit': 'thousand tonnes, whole-fish equivalent',
                    'definition': 'net = supplier-declared shipments to the Netherlands - Dutch exports = Dutch consumption + change in stocks',
                    'suppliers': sorted(src), 'mirror_reporters': sorted(mirror),
                    'warning': 'Dutch-declared imports undercount arrivals; the level of net is uncertain (about +/- 15 kt a year). Read the change against the same months of earlier years.',
                    'wfe_factors': {'whole': 1.0, 'fillets/meat': 1.65, 'smoked/prepared': 1.85}},
           'rows': rows, 'cumulative_net': cum}
    json.dump(res, open(D('netherlands_stock.json'), 'w'), separators=(',', ':'))
    for r in rows[-14:]:
        print(r['ym'], r['inflow'], r['norway'], r['exp'], r['net'], r['excess_vs_prev_years'], r['inflow_estimated'], '|', r['exp_src'])
    for y, s in cum.items():
        print(y, s)


if __name__ == '__main__':
    main()
