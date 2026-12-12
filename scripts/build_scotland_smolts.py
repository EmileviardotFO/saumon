#!/usr/bin/env python3
"""
data/scotland_smolts.json : les smolts en Ecosse, en trois etages qui ne se melangent pas, puis une prevision de
recolte fondee sur les smolts.

  1. mesure      enquete annuelle de production (Marine Directorate) : smolts mis a l'eau par type et par zone,
                 survie de chaque classe d'age. Lit data/scotland_survey.json (series nationales) et
                 farming/donnees_gb/survey_T29.csv (types) et survey_T30.csv (zones).
  2. annonce     ce que les producteurs annoncent : smolts de l'annee suivante (meme enquete) et chiffres de
                 Bakkafrost Scotland (data/scotland_companies.json). Des annonces, pas des mesures.
  3. a ce jour   fermes remises en eau depuis janvier et leur capacite autorisee, d'apres les releves de poux
                 (data/scotland_stocking.json), contre les memes semaines de l'annee precedente. Observe seulement :
                 aucun nombre de smolts n'est deduit, et les tonnes estimees du fichier source ne sont pas reprises.

Prevision : recolte de l'annee N = smolts de N-1 x part recoltee la 1re annee x poids + smolts de N-2 x part recoltee
la 2e annee x poids, zone par zone. Parts = moyenne des trois dernieres classes connues de la zone ; fourchette = plus
basse et plus haute des cinq dernieres. Unite de l'enquete : tonnes de poids vif. Controle a l'aveugle : chaque annee
passee est recalculee avec ce qui etait publie a l'epoque, et comparee a la recolte reelle.

Rien n'est telecharge.

    python3 scripts/build_scotland_smolts.py
"""
import csv
import datetime as dt
import json
import os
import statistics as st

ROOT = os.path.join(os.path.dirname(os.path.abspath(__file__)), '..')
D = lambda f: os.path.join(ROOT, 'data', f)
G = lambda f: os.path.join(ROOT, 'farming', 'donnees_gb', f)
ZONES = ['North West', 'South West', 'Western Isles', 'Orkney', 'Shetland']


def num(x):
    try:
        return float(x)
    except (TypeError, ValueError):
        return None


def load(name, default=None):
    try:
        return json.load(open(D(name), encoding='utf-8'))
    except Exception as e:  # noqa: BLE001
        print('ATTENTION', name, 'illisible :', repr(e)[:100])
        return default


def mean_last(vals, n=3):
    v = [x for x in vals if x is not None][-n:]
    return sum(v) / len(v) if v else None


def main():
    S = load('scotland_survey.json', {})
    H = S.get('history', {})
    yc = {int(y): v for y, v in H.get('year_class', {}).items()}
    prod = {int(y): v for y, v in H.get('production', {}).items()}
    sm = {int(y): v for y, v in H.get('smolts', {}).items()}
    # zones : smolts et parts recoltees par classe d'age
    Z = {z: {} for z in ZONES}
    for r in csv.DictReader(open(G('survey_T30.csv'), encoding='utf-8-sig')):
        z = r['Region'].strip()
        if z in Z:
            Z[z][int(r['Year'])] = {'smolts': num(r['No. of Smolts put to sea']), 'y1': num(r['Year 1 Harvest %']),
                                    'y2': num(r['Year 2 Harvest %']), 'tot': num(r['Total Harvest %'])}
    types = {}
    for r in csv.reader(open(G('survey_T29.csv'), encoding='utf-8-sig')):
        if r and r[0].isdigit():
            types[int(r[0])] = {'s_half': num(r[1]) or 0, 's1': num(r[2]) or 0, 'total': num(r[5])}
    last = max(y for y in yc if yc[y].get('smolts'))               # derniere annee de l'enquete
    years = list(range(last - 9, last + 1))

    # ---- 1. mesure
    measured = {
        'years': years,
        'by_type': {'S½': [round(types[y]['s_half'] / 1e6, 1) for y in years], 'S1': [round(types[y]['s1'] / 1e6, 1) for y in years]},
        'total': [round(yc[y]['smolts'] / 1e6, 1) for y in years],
        'by_zone': {z: [round(Z[z][y]['smolts'] / 1e6, 1) if y in Z[z] and Z[z][y]['smolts'] else None for y in years] for z in ZONES},
        'survival': {z: [Z[z].get(y, {}).get('tot') for y in years] for z in ZONES},
        'survival_national': [round(sum(yc[y].get(k) or 0 for k in ('y0_pct', 'y1_pct', 'y2_pct')), 1) if yc[y].get('y2_pct') is not None else None for y in years],
        'harvested_year1': [yc[y].get('y1_pct') for y in years],
    }
    # ---- 2. annonce
    C = load('scotland_companies.json', {})
    bk = (C.get('companies', {}).get('Bakkafrost Scotland', {}) or {}).get('smolts') or {}
    announced = {
        'to_sea': {str(last + 1): round(sm[last]['est_next'] / 1e6, 1)} if sm.get(last, {}).get('est_next') else {},
        'production': {y: round(v / 1000, 1) for y, v in (S.get('smolt_production_estimate') or {}).items() if int(y) > last},
        'bakkafrost_scotland': bk,
        'note': 'Announced by the producers in the survey and by Bakkafrost in its reports. Announcements, not measurements.',
    }
    # ---- 3. a ce jour : fermes remises en eau et capacite autorisee (observe)
    K = load('scotland_stocking.json', {})
    ytd = K.get('ytd', {})
    so_far = None
    if ytd:
        y1 = max(int(y) for co in ytd.values() for y in co)
        y0 = y1 - 1
        cos = sorted([c for c in ytd if str(y1) in ytd[c] or str(y0) in ytd[c]], key=lambda c: -(ytd[c].get(str(y1), {}).get('cap', 0)))
        g = lambda c, y, k: ytd[c].get(str(y), {}).get(k, 0)
        so_far = {'year': y1, 'to_week': K.get('meta', {}).get('lice_last_week'),
                  'farms': [sum(g(c, y0, 'n') for c in cos), sum(g(c, y1, 'n') for c in cos)],
                  'capacity_kt': [round(sum(g(c, y0, 'cap') for c in cos) / 1000, 1), round(sum(g(c, y1, 'cap') for c in cos) / 1000, 1)],
                  'by_farmer': [{'co': c, 'farms': [g(c, y0, 'n'), g(c, y1, 'n')], 'capacity_kt': [round(g(c, y0, 'cap') / 1000, 1), round(g(c, y1, 'cap') / 1000, 1)]} for c in cos],
                  'note': 'Observed from the weekly sea-lice reports: a farm that reports fish again after standing empty has been stocked. '
                          'Licence capacity = maximum biomass the farm may hold. No number of smolts is derived from it.'}

    # ---- prevision par les smolts
    def shares(z, k, known_to, n=3, spread=5):
        """part recoltee (k = y1 ou y2) : moyenne des n dernieres classes connues jusqu'a known_to, et min / max des 'spread' dernieres"""
        v = [Z[z][y][k] for y in sorted(Z[z]) if y <= known_to and Z[z][y].get(k) is not None]
        return (sum(v[-n:]) / len(v[-n:]), min(v[-spread:]), max(v[-spread:])) if v else (None, None, None)

    def weights(known_to):
        w1 = mean_last([yc[y].get('y1_w') for y in sorted(yc) if y <= known_to])
        w2 = mean_last([yc[y].get('y2_w') for y in sorted(yc) if y <= known_to - 1])
        return w1, w2

    def forecast(N, survey):
        """recolte de l'annee N avec l'enquete de l'annee 'survey' (publiee en septembre de survey + 1)"""
        w1, w2 = weights(survey - 1)
        out = {'central': 0.0, 'low': 0.0, 'high': 0.0, 'year1': 0.0, 'year2': 0.0, 'zones': {}}
        for z in ZONES:
            s1 = Z[z].get(N - 1, {}).get('smolts') if N - 1 <= survey else None
            if s1 is None:                                     # classe pas encore mesuree : annonce des producteurs, repartie comme la derniere annee
                tot = sm.get(survey, {}).get('est_next') if N - 1 == survey + 1 else None
                share = Z[z][survey]['smolts'] / sum(Z[x][survey]['smolts'] for x in ZONES)
                s1 = tot * share if tot else None
            s2 = Z[z].get(N - 2, {}).get('smolts')
            if s1 is None or s2 is None:
                return None
            a = shares(z, 'y1', survey - 1)                   # derniere part de 1re annee connue : classe survey - 1
            y1_known = Z[z].get(N - 1, {}).get('y1') if N - 1 <= survey - 1 else None
            b = shares(z, 'y2', survey - 2)
            p1 = (y1_known, y1_known, y1_known) if y1_known is not None else a
            t1 = [s1 * p / 100 * w1 / 1000 for p in p1]
            t2 = [s2 * p / 100 * w2 / 1000 for p in b]
            out['central'] += t1[0] + t2[0]; out['low'] += t1[1] + t2[1]; out['high'] += t1[2] + t2[2]
            out['year1'] += t1[0]; out['year2'] += t2[0]
            out['zones'][z] = round(t1[0] + t2[0])
        return {k: (round(v) if not isinstance(v, dict) else v) for k, v in out.items()}

    fc = {}
    for N in (last + 1, last + 2):
        f = forecast(N, last)
        if f:
            f['smolts_basis'] = 'measured' if N - 1 <= last else 'announced by producers, split by zone as in %d' % last
            fc[str(N)] = f
    # controle a l'aveugle : prevision de N faite avec l'enquete de N - 1 (annee en cours) et de N - 2 (un an a l'avance)
    bt = []
    for N in range(last - 9, last + 1):
        a, b = forecast(N, N - 1), forecast(N, N - 2)
        if a and prod.get(N):
            bt.append({'year': N, 'actual': round(prod[N]), 'same_year': a['central'], 'year_ahead': b['central'] if b else None,
                       'naive': round(prod[N - 2]) if prod.get(N - 2) else None})
    mape = lambda k: round(100 * st.mean(abs(x[k] - x['actual']) / x['actual'] for x in bt if x.get(k)), 1) if any(x.get(k) for x in bt) else None
    out = {
        'meta': {'built': dt.date.today().isoformat(), 'survey_year': last, 'published': S.get('meta', {}).get('published'),
                 'source': 'Scottish Fish Farm Production Survey (Marine Directorate, Official Statistics); weekly sea-lice reports (Scottish Government); '
                           'Bakkafrost quarterly reports.',
                 'url': S.get('meta', {}).get('url'), 'next': 'next survey about September %d' % (last + 2), 'unit': 'tonnes live weight (survey)'},
        'measured': measured, 'announced': announced, 'so_far': so_far,
        'forecast': {'years': fc, 'official_estimate': S.get('production_estimate'), 'actual': {str(y): round(prod[y]) for y in (last - 1, last) if prod.get(y)},
                     'backtest': {'rows': bt, 'error_pct': {'same_year': mape('same_year'), 'year_ahead': mape('year_ahead'), 'naive': mape('naive')},
                                  'note': 'Each past year recomputed with only what was published at the time. same_year = with the survey of the year before '
                                          '(published in September of the year forecast); year_ahead = one survey earlier, the smolts of the missing year being '
                                          'those announced by the producers; naive = harvest of two years earlier, the last one known a year ahead.'},
                     'method': 'Harvest of a year = smolts put to sea the year before x share harvested in their first year at sea x mean weight, plus smolts '
                               'of two years before x share harvested in their second year x mean weight, zone by zone. Shares = average of the last three '
                               'year classes known in the zone; range = lowest and highest of the last five. Weights = national mean of the last three classes.',
                     'limits': 'The survey is yearly and arrives nine months after the year. Survival means the share harvested, so it also carries culls and '
                               'escapes. One bad autumn moves a whole year class: the range is wide for that reason.'},
    }
    json.dump(out, open(D('scotland_smolts.json'), 'w', encoding='utf-8'), ensure_ascii=False, separators=(',', ':'))
    print('scotland_smolts.json : enquete', last, '| previsions', {k: (v['central'], v['low'], v['high']) for k, v in fc.items()},
          '| erreur a l aveugle %', out['forecast']['backtest']['error_pct'])


if __name__ == '__main__':
    main()
