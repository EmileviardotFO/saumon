#!/usr/bin/env python3
"""
Bilan mensuel du saumon en Pologne (proxy des mouvements de stock, congele compris).

  reste en Pologne = importations - exportations, en equivalent poisson entier (WFE)
                   = consommation polonaise + variation de stock

Sources, par ordre de preference pour chaque mois :
  Importations : declarations polonaises (Eurostat, data/eurostat.json) ; si le mois manque ou
                 est incomplet, exportations norvegiennes vers la Pologne (SSB, data/data.json)
                 multipliees par le rapport importations polonaises / exportations norvegiennes
                 des 3 derniers mois complets (ce rapport derive : 1,15 a 1,65 selon les mois) (la Norvege fournit l'essentiel, souvent via la Suede).
  Exportations : declarations polonaises (Eurostat) ; si le mois manque ou est incomplet, donnees
                 miroir (data/national_imports.json : France, Danemark, Royaume-Uni, Allemagne si jeton) divisees
                 par la part de ces pays dans les exportations polonaises des 12 derniers mois complets.

Coefficients WFE (poids du produit -> poisson entier vide) : entier 1,0 ; filets et chair 1,65 ;
fume et prepare 1,85. Le niveau absolu depend de ces coefficients ; l'ecart d'une annee sur
l'autre beaucoup moins (teste de 1,6 a 2,1 pour le fume).

Ecart a la normale : reste du mois moins la moyenne du meme mois sur les 3 annees precedentes
(simple, sans correction de la croissance de la consommation, qui est indiquee a part).

Sortie : data/poland_stock.json

    python3 scripts/build_poland_stock.py
"""
import collections
import datetime as dt
import json
import os

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
D = lambda f: os.path.join(ROOT, 'data', f)
EU_F = {0: 1.0, 1: 1.0, 2: 1.65, 3: 1.65, 4: 1.65, 5: 1.85, 6: 1.85}
SSB_F = {0: 1.0, 1: 1.65, 2: 1.65, 3: 1.0}
COMPLETE = 0.6   # un mois declare a moins de 60 % de l'attendu est juge incomplet


def ym_add(ym, n):
    y, m = divmod(ym, 100)
    t = y * 12 + m - 1 + n
    return (t // 12) * 100 + t % 12 + 1


def main():
    eu = json.load(open(D('eurostat.json')))
    ssb = json.load(open(D('data.json')))['ssb_exports']
    try:
        mir = json.load(open(D('national_imports.json')))
    except Exception:
        mir = {'rows': [], 'meta': {}}

    imp = collections.defaultdict(float); exp = collections.defaultdict(float)
    for ym, rep, p, pr, fl, t, k in eu['rows']:
        if rep != 'PL':
            continue
        (imp if fl == 1 else exp)[ym] += t * EU_F[pr]
    no = collections.defaultdict(float)
    for k, hs, iso, kg, nok in ssb['rows']:
        if iso == 'PL':
            no[int(k)] += kg / 1000 * SSB_F[hs]
    # miroir : importations des partenaires depuis la Pologne, par declarant
    mrep = collections.defaultdict(lambda: collections.defaultdict(float))
    for ym, rep, partner, pr, fl, t, val in mir['rows']:
        if fl == 1 and partner == 'PL':
            mrep[rep][ym] += t * EU_F[pr]
    mirror_reporters = sorted(mrep)

    last = max(max(no), max(imp) if imp else 0)
    first = min(m for m in imp)
    last_eu = max(imp)
    months = []
    m = first
    while m <= last:
        months.append(m); m = ym_add(m, 1)

    # rapport importations PL / Norvege -> PL, et part des pays miroirs dans les exportations PL
    def trailing(fn, upto, n=12):
        vals = []
        m = ym_add(upto, -1)
        while m >= first and len(vals) < n:
            v = fn(m)
            if v is not None:
                vals.append(v)
            m = ym_add(m, -1)
        return sum(vals) / len(vals) if vals else None

    rows = []
    imp_ok = {}; exp_ok = {}
    for m in months:
        r_imp = trailing(lambda x: imp[x] / no[x] if imp_ok.get(x) and no.get(x) else None, m, 3)
        exp_imp = no.get(m, 0) * r_imp if (r_imp and no.get(m)) else None
        recent = m > ym_add(last_eu, -3)   # seuls les derniers mois publies peuvent etre incomplets
        imp_ok[m] = imp.get(m, 0) > 0 and (not recent or exp_imp is None or imp[m] >= COMPLETE * exp_imp)
        mir_now = {r: mrep[r][m] for r in mirror_reporters if mrep[r].get(m)}
        share = None
        if mir_now:
            share = trailing(lambda x: (sum(mrep[r].get(x, 0) for r in mir_now) / exp[x]) if exp_ok.get(x) and exp.get(x) and all(mrep[r].get(x) for r in mir_now) else None, m)
        prev3 = [exp[x] for x in (ym_add(m, -1), ym_add(m, -2), ym_add(m, -3)) if exp_ok.get(x)]
        exp_expected = (sum(mir_now.values()) / share) if (mir_now and share) else (sum(prev3) / len(prev3) if prev3 else None)
        exp_ok[m] = exp.get(m, 0) > 0 and (not recent or exp_expected is None or exp[m] >= COMPLETE * exp_expected)

        if imp_ok[m]:
            i_val, i_src = imp[m], 'PL customs (Eurostat)'
        elif exp_imp is not None:
            i_val, i_src = exp_imp, 'estimate: Norway exports to PL (SSB) x %.2f' % r_imp
        else:
            i_val, i_src = None, None
        if exp_ok[m]:
            e_val, e_src = exp[m], 'PL customs (Eurostat)'
        elif mir_now and share:
            e_val, e_src = sum(mir_now.values()) / share, 'estimate: mirror %s = %.0f%% of PL exports' % ('+'.join(sorted(mir_now)), share * 100)
        else:
            e_val, e_src = None, None
        rows.append({'ym': m, 'imp': None if i_val is None else round(i_val / 1000, 2),
                     'exp': None if e_val is None else round(e_val / 1000, 2),
                     'net': None if (i_val is None or e_val is None) else round((i_val - e_val) / 1000, 2),
                     'imp_src': i_src, 'exp_src': e_src,
                     'no_to_pl': round(no.get(m, 0) / 1000, 2) if no.get(m) else None})

    by = {r['ym']: r for r in rows}
    for r in rows:
        y, mo = divmod(r['ym'], 100)
        ref = [by.get((y - k) * 100 + mo, {}).get('net') for k in (1, 2, 3)]
        ref = [x for x in ref if x is not None]
        r['excess_vs_3y'] = round(r['net'] - sum(ref) / len(ref), 2) if (r['net'] is not None and len(ref) == 3) else None
    years = sorted({r['ym'] // 100 for r in rows})
    cum = {}
    for y in years:
        c = 0; s = []
        for mo in range(1, 13):
            r = by.get(y * 100 + mo)
            if not r or r['net'] is None:
                break
            c += r['net']; s.append(round(c, 2))
        cum[str(y)] = s

    res = {'meta': {'built': dt.date.today().isoformat(),
                    'unit': 'thousand tonnes, whole-fish equivalent',
                    'definition': 'net = imports - exports = Polish consumption + change in stocks (fresh in process and frozen)',
                    'wfe_factors': {'whole': 1.0, 'fillets/meat': 1.65, 'smoked/prepared': 1.85},
                    'mirror_reporters': mirror_reporters,
                    'eurostat_update': eu['meta'].get('source_update'),
                    'note': 'Months flagged as estimates use Norwegian exports (imports side) or partner-country mirror data (exports side) until Polish declarations are complete.'},
           'rows': rows, 'cumulative_net': cum}
    json.dump(res, open(D('poland_stock.json'), 'w'), separators=(',', ':'))
    for r in rows[-14:]:
        print(r['ym'], r['imp'], r['exp'], r['net'], r['excess_vs_3y'], '|', r['imp_src'], '|', r['exp_src'])
    for y in years[-4:]:
        print(y, cum[str(y)])


if __name__ == '__main__':
    main()
