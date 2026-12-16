#!/usr/bin/env python3
"""
Avant le registre : dernieres previsions Norvege (5 kg+, 6 kg+) en face des exportations hebdomadaires SSB,
et ce que le prochain registre de biomasse doit montrer.

Lit    data/data.json (registre, SSB 03024, Akvafakta hebdo), data/gen_outlook.json, data/six_stock.json,
       data/five_stock.json, data/big_fish.json, data/generations.json, data/growth_watch.json
Ecrit  data/register_preview.json, et une copie figee data/manual/register_preview/<mois attendu>_<date>.json
       (a relire quand le registre sort : prevu contre realise)

    python3 scripts/build_register_preview.py
    python3 scripts/build_register_preview.py --ssb 202650,28389,84.34,884,79.71
        (semaine SSB deja publiee mais pas encore dans data.json : semaine, t frais, NOK/kg, t congele, NOK/kg ;
         ignoree si data.json l'a deja)

Aucun nouveau modele : on reprend les trois methodes existantes sans les modifier.
  A  simulation  build_gen_outlook.py : zone x generation, TGC x avance propre x temperature (scenarios fade / central)
  B  stock       build_six_stock.py   : poissons deja assez gros pour passer 5 ou 6 kg dans l'horizon
  C  part        build_big_fish.py    : part de 5-6 et 6 kg+ du dernier mois + variation saisonniere de l'an dernier
Unites : kt eviscere (= vif x 0,888) pour la recolte, tonnes produit pour SSB (entier frais + congele, hors filets).
Perimetre : recolte = tout le registre ; calibres = zones 1-13 suivies par generation (environ 95 % de la recolte).
"""
import argparse
import collections
import datetime as dt
import json
import os
import sys

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import build_gen_outlook as G  # noqa: E402

ROOT = G.ROOT
P = lambda *a: os.path.join(ROOT, 'data', *a)
L = lambda f: json.load(open(P(f), encoding='utf-8'))
R1 = lambda v: None if v is None else round(v, 1)
pct = lambda a, b: None if not b or a is None else round(100 * (a / b - 1), 1)

# Previsions publiees a partir du registre de septembre, relues dans l'historique Git (commit) : le seul controle
# possible avant novembre, le depot n'ayant pas de prevision archivee en direct plus ancienne.
OCT = {'month': 202610, 'made_from': 202609, 'methods': [
    {'id': 'A', 'name': 'simulation, central', 'commit': 'c649eac', 'made': '2026-11-06', 'tot': 164.5, 'kt5': 56.1, 'kt6': 25.2},
    {'id': 'B', 'name': 'stock', 'commit': 'fb84134', 'made': '2026-11-09', 'tot': None, 'kt5': None, 'kt6': 30.6},
    {'id': 'C', 'name': 'part', 'commit': 'e74913c', 'made': '2026-11-05', 'share6': 12.9, 'share5': 31.0}]}


def implied_tgc(gen, origin):
    """TGC du mois suivant que le modele A suppose, par scenario (poids : poissons en mer). Sert de seuil de lecture :
    un seuil pris en % de l'an dernier n'a pas de sens quand l'an dernier etait deja haut."""
    tgc, _l, _r = G.tables(origin)
    o = {}
    for nm, own in (('fade', 0.0), ('central', 0.7), ('fast', 1.0)):
        S = N = 0
        for (po, g), ser in G.C.items():
            c = ser.get(origin)
            if g != gen or not c or not (c['stock'] or 0) > 2e5 or not c['weight_kg']:
                continue
            q = [m['tgc'] / tgc(m['w0'], G.sh(origin, -j) % 100) for j in range(3) for m in [G.month_growth(po, g, G.sh(origin, -j))]
                 if m and m['tgc'] is not None and -1 < m['tgc'] < 6 and m['w0'] >= 0.3]
            rho = max(0.75, min(1.3, (sum(q) / len(q)) ** own)) if q else 1.0
            S += c['stock'] * tgc(c['weight_kg'], G.sh(origin, 1) % 100) * rho
            N += c['stock']
        o[nm] = round(S / N, 2)
    return o


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument('--ssb')
    a = ap.parse_args()
    D = G.D
    rows = D['ssb_weekly']['rows']
    added = None
    if a.ssb:
        yw, f, pf, z, pz = a.ssb.split(',')
        if not any(r[0] == int(yw) for r in rows):
            rows += [[int(yw), 0, float(f), float(pf)], [int(yw), 1, float(z), float(pz)]]
            added = int(yw)
    W = collections.defaultdict(dict)
    for yw, p, t, nok in rows:
        W[yw][p] = (t, nok)
    tot = lambda yw: sum(v[0] for v in W.get(yw, {}).values())
    last_w = max(W)
    spot = {(x['report_year'], x['dist_week']): x for x in D['weekly'] if x.get('dist_week') and x.get('sh_6plus') is not None}
    y, w1 = last_w // 100, last_w % 100
    weeks = []
    for w in range(w1 - 10, w1 + 1):
        k, l = y * 100 + w, (y - 1) * 100 + w
        s, sl = spot.get((y, w)), spot.get((y - 1, w))
        weeks.append({'week': k, 'fresh': W[k][0][0], 'fresh_ly': W[l][0][0], 'fresh_chg': pct(W[k][0][0], W[l][0][0]),
                      'total': tot(k), 'total_ly': tot(l), 'total_chg': pct(tot(k), tot(l)), 'nok': W[k][0][1], 'nok_ly': W[l][0][1], 'nok_chg': pct(W[k][0][1], W[l][0][1]),
                      'spot6': s and s['sh_6plus'], 'spot6_ly': sl and sl['sh_6plus']})
    # semaines -> mois, au prorata des jours
    ex, dd = collections.defaultdict(float), collections.Counter()
    for yw in W:
        mon = dt.date.fromisocalendar(yw // 100, yw % 100, 1)
        for i in range(7):
            x = mon + dt.timedelta(days=i)
            ex[x.year * 100 + x.month] += tot(yw) / 7
            dd[x.year * 100 + x.month] += 1
    H = collections.defaultdict(float)
    for r in D['records']:
        H[r['year'] * 100 + r['month']] += (r.get('uttak_kg') or 0) / 1e6 * G.GUT
    last = G.LAST
    n1, n2 = G.sh(last, 1), G.sh(last, 2)
    ks = [k for k in sorted(H) if dd[k] >= G.days(k)]

    def ratio(hist):
        q = [H[k] / ex[k] for k in hist][-25:]
        ws = [0.7 ** (len(q) - 1 - i) for i in range(len(q))]
        return sum(u * v for u, v in zip(ws, q)) / sum(ws)
    err = [100 * (ex[k] * ratio(ks[:i]) / H[k] - 1) for i, k in enumerate(ks) if i >= 12][-12:]
    rt = ratio(ks)
    now = {'month': n1, 'harvest': R1(ex[n1] * rt), 'harvest_ly': R1(H[n1 - 100]), 'chg': pct(ex[n1] * rt, H[n1 - 100]), 'exports': round(ex[n1]), 'exports_ly': round(ex[n1 - 100]),
           'exports_chg': pct(ex[n1], ex[n1 - 100]), 'test_12m_mean_abs_error': R1(sum(map(abs, err)) / len(err)), 'test_12m_worst': R1(max(err, key=abs))}
    GE, GO, S6, S5, BF, GW = L('generations.json'), L('gen_outlook.json'), L('six_stock.json'), L('five_stock.json'), L('big_fish.json')['ranking'], L('growth_watch.json')
    C = {r['k']: r for r in GE['volume']['scenarios']['central']}
    F = {r['k']: r for r in GE['volume']['scenarios']['fade']}
    # mois en cours : ce qu'il faudrait en fin de mois pour retomber sur la prevision
    n = dd[n2]
    ly_day = {}
    for yw in W:
        mon = dt.date.fromisocalendar(yw // 100, yw % 100, 1)
        for i in range(7):
            ly_day[mon + dt.timedelta(days=i)] = tot(yw) / 7
    first = sum(ly_day[dt.date(n2 // 100 - 1, n2 % 100, d)] for d in range(1, n + 1))
    rest = ex[n2 - 100] - first
    wk = [q for q in weeks if dt.date.fromisocalendar(q['week'] // 100, q['week'] % 100, 4).month == n2 % 100]
    yoy = pct(sum(q['total'] for q in wk), sum(q['total_ly'] for q in wk))
    need = C[n2]['tot'] / rt - ex[n2]
    cur = {'month': n2, 'days': n, 'weeks': [q['week'] for q in wk], 'exports_same_weeks_chg': yoy, 'model': R1(C[n2]['tot']), 'model_fade': R1(F[n2]['tot']), 'ly': R1(H[n2 - 100]), 'model_chg': pct(C[n2]['tot'], H[n2 - 100]),
           'rest_needed_chg': pct(need, rest), 'if_rest_flat': R1((ex[n2] + rest) * rt), 'if_rest_flat_chg': pct((ex[n2] + rest) * rt, H[n2 - 100]),
           'if_pace_holds': R1((ex[n2] + rest * (1 + yoy / 100)) * rt), 'if_pace_holds_chg': pct((ex[n2] + rest * (1 + yoy / 100)) * rt, H[n2 - 100])}
    # semaines de Noel : creux reel des semaines 51, 52 et 53 (ou 1) par rapport aux semaines 49-50, annee par annee
    if n2 % 100 == 12 and all(tot(y * 100 + w) for w in (49, 50)) and not tot(y * 100 + 51):
        base, prof = (tot(y * 100 + 49) + tot(y * 100 + 50)) / 2, []
        jan1 = sum(1 for i in range(7) if (dt.date.fromisocalendar(y, 52, 7) + dt.timedelta(days=i + 1)).month == 12)
        for yy in range(2018, y):
            b = (tot(yy * 100 + 49) + tot(yy * 100 + 50)) / 2
            q = [tot(yy * 100 + 51) / b, tot(yy * 100 + 52) / b, (tot(yy * 100 + 53) or tot((yy + 1) * 100 + 1)) / b]
            h = (ex[n2] + base * (q[0] + q[1] + q[2] * jan1 / 7)) * rt
            prof.append({'year': yy, 'christmas': dt.date(yy, 12, 25).strftime('%a'), 'w51_w52_w53': [round(v, 2) for v in q], 'harvest': R1(h), 'chg': pct(h, H[n2 - 100])})
        v = sorted(x['harvest'] for x in prof)
        cur['holiday'] = {'christmas': dt.date(y, 12, 25).strftime('%a'), 'profiles': prof, 'low': v[0], 'median': R1((v[(len(v) - 1) // 2] + v[len(v) // 2]) / 2), 'high': v[-1]}
    # previsions par mois et par methode
    g = {r['k']: r for r in GO['scenarios']['central']['months']}
    gf = {r['k']: r for r in GO['scenarios']['fade']['months']}
    st = lambda S: {m['k']: m['fcst'] for f in S['forecast'] + S.get('forecast_ext', []) for m in f['months']}
    b6, b5 = st(S6), st(S5)
    cs = {r['month']: r for r in BF['norway']}
    months = []
    for k in sorted(g)[:9]:
        c = cs.get(k)
        months.append({'k': k, 'tot': R1(C[k]['tot']) if k in C else R1(g[k]['tot']), 'tot_scope': 'all' if k in C else 'zones', 'ly5': R1(g[k]['ly5']), 'ly6': R1(g[k]['ly6']),
                       'A5': R1(g[k]['kt5']), 'A6': R1(g[k]['kt6']), 'fade5': R1(gf[k]['kt5']), 'fade6': R1(gf[k]['kt6']), 'B5': b5.get(k), 'B6': b6.get(k),
                       'C5': R1((c['share56'] + c['share6']) / 100 * g[k]['tot']) if c else None, 'C6': R1(c['share6'] / 100 * g[k]['tot']) if c else None})

    def per(ids):
        o = {}
        for f in ('ly5', 'ly6', 'A5', 'A6', 'fade5', 'fade6', 'B5', 'B6'):
            o[f] = R1(sum(m[f] for m in months if m['k'] in ids))
        for f in ('A', 'fade', 'B'):
            for s in '56':
                o[f + s + '_chg'] = pct(o[f + s], o['ly' + s])
        return o
    yq = n2 // 100 + 1
    periods = {'two_months': per([n1, n2]), 'q1': per([yq * 100 + i for i in (1, 2, 3)]), 'apr_jul': per([yq * 100 + i for i in (4, 5, 6, 7)])}
    # controle du mois deja connu
    act = {'tot': R1(G.HA[OCT['month']]['tot'] / 1e6), 'kt5': R1(G.HA[OCT['month']][5] / 1e6), 'kt6': R1(G.HA[OCT['month']][6] / 1e6)}
    lyv = {'tot': R1(G.HA[OCT['month'] - 100]['tot'] / 1e6), 'kt5': R1(G.HA[OCT['month'] - 100][5] / 1e6), 'kt6': R1(G.HA[OCT['month'] - 100][6] / 1e6)}
    act['share5'], act['share6'] = R1(100 * act['kt5'] / act['tot']), R1(100 * act['kt6'] / act['tot'])
    check = dict(OCT, actual=act, last_year=lyv)
    for m in check['methods']:
        m['error'] = {f: pct(m[f], act[f]) for f in ('tot', 'kt5', 'kt6') if m.get(f)}
    # ce que le registre doit montrer : generation en recolte et suivante
    old, new = GO['state']['old'], GO['state']['new']
    exp = {}
    for own, nm in ((0, 'fade'), (0.7, 'central')):
        s0, s1 = G.simulate(G.sh(last, -12), own=own), G.simulate(last, own=own)
        for gen in (old, new):
            ly = G.gen_state(gen - 1, n1 - 100)
            fr = s1[n1]['n%d' % gen] / s0[n1 - 100]['n%d' % (gen - 1)]
            wr = (s1[n1]['b%d' % gen] / s1[n1]['n%d' % gen]) / (s0[n1 - 100]['b%d' % (gen - 1)] / s0[n1 - 100]['n%d' % (gen - 1)])
            exp.setdefault(str(gen), {'fish_ly': R1(ly['fish'] / 1e6), 'w_ly': round(ly['w'], 2)})[nm] = {'fish': R1(ly['fish'] * fr / 1e6), 'w': round(ly['w'] * wr, 2)}
    for gen in (old, new):
        a1, a0, b0 = G.agg(gen, last), G.agg(gen - 1, last - 100), G.agg(gen - 1, n1 - 100)
        exp[str(gen)].update(tgc_last=round(a1['tgc'], 2), tgc_last_ly=round(a0['tgc'], 2), tgc_ly=round(b0['tgc'], 2), tgc_model=implied_tgc(gen, last), tgc_same_month=[round(q['tgc'], 2) for q in (G.agg(yy - (n1 // 100 - gen), yy * 100 + n1 % 100) for yy in range(2018, n1 // 100)) if q], mort_last=round(a1['mort'], 2), mort_ly=round(b0['mort'], 2))
    # biomasse des deux generations, vif : le chiffre que la presse reprendra
    bio = {nm: pct(sum(exp[str(x)][nm]['fish'] * exp[str(x)][nm]['w'] for x in (old, new)), sum(exp[str(x)]['fish_ly'] * exp[str(x)]['w_ly'] for x in (old, new))) for nm in ('fade', 'central')}
    out = {'meta': {'generated': dt.date.today().isoformat(), 'register_last': last, 'register_expected': n1, 'ssb_last': last_w, 'ssb_added_by_hand': added,
                    'units': 'harvest kt gutted (live x 0.888); SSB tonnes product weight, whole fish fresh + frozen; sizes for zones 1-13 by generation', 'script': 'scripts/build_register_preview.py'},
           'weeks': weeks, 'nowcast': now, 'current_month': cur, 'check': check, 'months': months, 'periods': periods, 'expected': exp, 'expected_biomass_chg': bio,
           'growth': [{f: m[f] for f in ('k', 'tgc', 'tgc_2019_2025', 'vs_normal')} for m in GW['growth']],
           'feb_apr_volume': {f: R1(GE['volume']['periods']['p2'][f]) for f in ('model', 'budget', 'implied', 'ly')}, 'state': GO['state'], 'temps': GO['temps_since'], 'factors': GE['factors']}
    os.makedirs(P('manual', 'register_preview'), exist_ok=True)
    for f in (P('register_preview.json'), P('manual', 'register_preview', f"{n1}_{out['meta']['generated']}.json")):
        json.dump(out, open(f, 'w', encoding='utf-8'), ensure_ascii=False, indent=1)
    print(json.dumps({k: out[k] for k in ('meta', 'nowcast', 'current_month', 'check', 'months', 'periods', 'expected', 'expected_biomass_chg', 'feb_apr_volume')}, ensure_ascii=False, indent=None))
    for q in weeks:
        print(q)
    return 0


if __name__ == '__main__':
    sys.exit(main())
