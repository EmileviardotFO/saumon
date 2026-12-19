#!/usr/bin/env python3
"""Vues pour l'app iPhone Salmon Outlook (depot EmileviardotFO/saumonios).

Ecrit data/app/manifest.json et un fichier par ecran secondaire, tous au meme format que
data/outlook_<bassin>.json (headline, tiles, summary, charts, sections, links, method), pour que
l'app n'ait qu'un seul ecran generique a maintenir. Ajouter un ecran = ajouter une fonction ici
et une ligne dans le manifeste : l'app l'affiche sans mise a jour.

Lit seulement des fichiers publics deja dans data/. Python standard, sans dependance.
Chaque ecran est construit a part : si une source manque ou change, cet ecran est saute et
les autres sont quand meme ecrits.
"""
import datetime as dt
import json
import os
import sys
import traceback
from collections import defaultdict

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
DATA = os.path.join(ROOT, 'data')
OUT = os.path.join(DATA, 'app')
TODAY = dt.date.today().isoformat()

LAST, CUR, ALT = '#c9d6cd', '#0d5a44', '#e8a13a'
MONTHS = ['Jan', 'Feb', 'Mar', 'Apr', 'May', 'Jun', 'Jul', 'Aug', 'Sep', 'Oct', 'Nov', 'Dec']
COUNTRY = {'CL': 'Chile', 'NO': 'Norway', 'CA': 'Canada', 'FO': 'Faroe Islands', 'IS': 'Iceland',
           'GB': 'United Kingdom', 'AU': 'Australia', 'NZ': 'New Zealand', 'DK': 'Denmark', 'NL': 'Netherlands',
           'PL': 'Poland', 'DE': 'Germany', 'CN': 'China', 'VN': 'Vietnam', 'TH': 'Thailand', 'IE': 'Ireland',
           'SE': 'Sweden', 'FR': 'France', 'JP': 'Japan', 'LT': 'Lithuania', 'UA': 'Ukraine', 'RU': 'Russia'}


def load(name):
    with open(os.path.join(DATA, name), encoding='utf-8') as f:
        return json.load(f)


def ym_label(ym):
    s = str(ym).replace('-', '')
    return f'{MONTHS[int(s[4:6]) - 1]} {s[:4]}'


def ym_shift(ym, months):
    s = str(ym).replace('-', '')
    y, m = int(s[:4]), int(s[4:6]) - 1 + months
    y += m // 12
    return f'{y}{m % 12 + 1:02d}'


def pct(a, b):
    return round((a / b - 1) * 100, 1) if b else None


def r(x, d=1):
    return None if x is None else round(x, d)


def fmt(x, d=1):
    return '–' if x is None else f'{x:,.{d}f}'.replace(',', ' ')


def view(basin, name, page, updated, data_to, nxt, headline, **kw):
    # 'intro' = two or three plain sentences: what is measured and why it matters, for any reader.
    out = {'basin': basin, 'name': name, 'page': page, 'intro': '',
           'meta': {'updated': updated, 'data_to': data_to, 'next': nxt},
           'headline': headline, 'tiles': [], 'summary': [], 'charts': [], 'last_year': [],
           'drivers': [], 'sections': [], 'links': [], 'method': ''}
    out.update(kw)
    return out


# ---------------------------------------------------------------- Ecosse : mortalite

def gb_mortality():
    M = load('scotland_mortality.json')
    L = M['latest']
    mo = M['months'][L]
    prev = ym_shift(L, -12)
    ind = M['industry']
    cur, last = ind.get(L, mo.get('industry')), ind.get(prev)
    months = [ym_shift(L, -i) for i in range(11, -1, -1)]
    comps = sorted(mo.get('companies', []), key=lambda c: -c['n'])
    causes = sorted(mo.get('causes', []), key=lambda c: -c[1])
    worst = sorted([f for f in mo.get('farms', []) if f.get('m') is not None], key=lambda f: -f['m'])[:15]

    summary = [f'In {ym_label(L)}, farms lost {fmt(cur, 2)} % of their fish in the month on average across the '
               f'industry' + (f', against {fmt(last, 2)} % in {ym_label(prev)}.' if last is not None else '.'),
               f"{mo.get('over5', 0)} farms lost more than 5 % of their fish in the month, "
               f"{mo.get('over10', 0)} more than 10 % ({mo.get('active', 0)} farms with fish reported)."]
    if causes:
        summary.append(f'Most reported cause: {causes[0][0].lower()} ({causes[0][1]} farms).')
    if comps:
        hi = max(comps, key=lambda c: c['mean'])
        summary.append(f"Highest company average: {hi['co']}, {fmt(hi['mean'], 2)} % (simple average of its "
                       f"{hi['n']} farms, median {fmt(hi['median'], 1)} %).")

    charts = [{'title': 'Industry monthly mortality, last 12 months vs a year earlier, % of fish on farm',
               'series': [['a year earlier', LAST], ['this year', CUR]],
               'groups': [{'label': ym_label(m), 'vals': [r(ind.get(ym_shift(m, -12)), 2), r(ind.get(m), 2)]}
                          for m in months], 'dec': 2}]
    if comps:
        charts.append({'title': f'Monthly mortality by company, {ym_label(L)}, % of fish on farm',
                       'series': [['median farm', LAST], ['average of farms', CUR]],
                       'groups': [{'label': c['co'], 'vals': [r(c['median'], 2), r(c['mean'], 2)]} for c in comps],
                       'dec': 1, 'note': 'Simple averages of farms, not weighted by fish numbers.'})
    if causes:
        charts.append({'title': f'Causes reported, {ym_label(L)}, number of farms',
                       'series': [['farms', ALT]],
                       'groups': [{'label': c[0], 'vals': [c[1]]} for c in causes], 'dec': 0})
    sections = [{'title': f'Highest monthly mortality, {ym_label(L)}',
                 'cols': ['Farm', 'Company', '% of fish', 'Cause'],
                 'rows': [[f['farm'], f['co'], fmt(f['m'], 1), f.get('cause') or ''] for f in worst]}]
    return view('gb_mortality', 'Scotland · Mortality', 'scotland-mortality.html', TODAY, ym_label(L),
                'next monthly report, about a month in arrears',
                {'label': f'Industry monthly mortality, {ym_label(L)}, % of fish on farm',
                 'value': cur, 'change': None, 'cur': last, 'cur_label': ym_label(prev)},
                tiles=[['Farms over 5 %', str(mo.get('over5', 0)), f"{mo.get('over10', 0)} over 10 %"],
                       ['Farms with fish', str(mo.get('active', 0)), f"of {mo.get('n', 0)} reporting"],
                       ['A year earlier', f'{fmt(last, 2)} %', ym_label(prev)],
                       ['Emptied / stocked', f"{mo.get('emptied', 0)} / {mo.get('stocked', 0)}", 'farms this month']],
                summary=summary, charts=charts, sections=sections,
                links=[['Mortality by farm', 'scotland-mortality.html'], ['Map: farms, hatcheries, plants', 'scotland-map.html'], ['Scotland outlook', 'scotland-outlook.html']],
                method=f"{M['meta'].get('note', '')} Source: {M['meta'].get('source', '')}.",
                intro='Each month, every Scottish farm reports the share of its fish that died. Above about 2 % in a '
                      'month is a bad month; above 5 % a farm is in serious trouble. Fewer fish surviving means less '
                      'salmon to sell a few months later.')


# ---------------------------------------------------------------- Ecosse : smolts

def gb_smolts():
    """Smolts en Ecosse : mesure (enquete annuelle), annonce (producteurs), a ce jour (fermes remises en eau), puis
    la recolte que ces smolts laissent attendre. Donnees : scripts/build_scotland_smolts.py."""
    S = load('scotland_smolts.json')
    M, A, F, B = S['measured'], S['announced'], S['so_far'], S['forecast']
    ys = M['years']; y, yp = ys[-1], ys[-2]
    tot, totp = M['total'][-1], M['total'][-2]
    s1, sh = M['by_type']['S1'], M['by_type']['S½']
    zones = sorted(M['by_zone'], key=lambda z: -(M['by_zone'][z][-1] or 0))
    surv = [(yy, v) for yy, v in zip(ys, M['survival_national']) if v is not None]
    fy = sorted(B['years'])
    sg = lambda a, b: '–' if pct(a, b) is None else f'{pct(a, b):+.1f}'
    err = B['backtest']['error_pct']
    lw = (F or {}).get('to_week') or ''
    try:
        d = dt.date.fromisoformat(lw); lw = f'{d.day} {MONTHS[d.month - 1]} {d.year}'
    except ValueError:
        pass
    tiles = [[f'Survival, {surv[-1][0]} smolts', f'{fmt(surv[-1][1])} %', f'{fmt(surv[-2][1])} % for {surv[-2][0]}'],
             [f'S1 smolts, {y}', f'{fmt(s1[-1])} m', f'{fmt(s1[-2])} m in {yp}']]
    if A.get('to_sea'):
        k = sorted(A['to_sea'])[0]
        tiles.append([f'Announced for {k}', f"{fmt(A['to_sea'][k])} m", 'producers, not measured'])
    if F:
        tiles.append([f"{F['year']} so far, farms stocked", str(F['farms'][1]), f"{F['farms'][0]} same weeks of {F['year'] - 1}"])
    summary = [f'{fmt(tot)} million smolts were put to sea in {y}, {sg(tot, totp)} % on {yp} ({fmt(totp)} million). '
               f'S1 smolts, stocked in spring, went from {fmt(s1[-2])} to {fmt(s1[-1])} million; S½ smolts, stocked in autumn, '
               + (f'stayed at {fmt(sh[-1])} million.' if r(sh[-2]) == r(sh[-1]) else f'from {fmt(sh[-2])} to {fmt(sh[-1])} million.'),
               f'{fmt(surv[-1][1])} % of the smolts put to sea in {surv[-1][0]} were harvested. It was {fmt(surv[0][1])} % for the '
               f'{surv[0][0]} smolts: more smolts do not mean more harvest when fewer survive.']
    if F:
        summary.append(f"{F['year']} so far: {F['farms'][1]} farms stocked up to the week of {lw}, with a licence capacity of "
                       f"{fmt(F['capacity_kt'][1])} kt, against {F['farms'][0]} farms and {fmt(F['capacity_kt'][0])} kt over the same weeks of "
                       f"{F['year'] - 1} ({sg(F['capacity_kt'][1], F['capacity_kt'][0])} %). Observed; no number of smolts is derived from it.")
    charts = [{'title': 'Smolts put to sea by type, million (measured, yearly survey)', 'series': [['S½ (autumn)', LAST], ['S1 (spring)', CUR]],
               'groups': [{'label': str(yy), 'vals': [sh[i], s1[i]]} for i, yy in enumerate(ys)]},
              {'title': f'Smolts put to sea by zone, million (measured)', 'series': [[str(yp), LAST], [str(y), CUR]],
               'groups': [{'label': z, 'vals': [M['by_zone'][z][-2], M['by_zone'][z][-1]]} for z in zones]},
              {'title': 'Share of each year class harvested, % of the smolts put to sea (measured)', 'series': [['Survival', CUR]],
               'groups': [{'label': str(yy), 'vals': [v]} for yy, v in surv], 'note': 'Known two years after stocking. It also carries culls and escapes.'}]
    if F:
        charts.append({'title': f"{F['year']} so far: licence capacity of the farms stocked, thousand tonnes (observed)",
                       'series': [[f"{F['year'] - 1}, same weeks", LAST], [f"{F['year']} so far", CUR]],
                       'groups': [{'label': x['co'], 'vals': x['capacity_kt']} for x in F['by_farmer'] if max(x['capacity_kt']) > 0]})
    sections = [{'title': 'Survival by zone, % of the smolts harvested', 'cols': ['Zone'] + [str(yy) for yy, _ in surv[-5:]],
                 'rows': [[z] + [fmt(M['survival'][z][ys.index(yy)]) for yy, _ in surv[-5:]] for z in zones],
                 'note': 'Measured by the yearly survey, by year the smolts were put to sea.'}]
    ann = []
    for k, v in sorted((A.get('to_sea') or {}).items()):
        ann.append([k, 'Smolts to be put to sea, Scotland', f'{fmt(v)} m', 'Producers, yearly survey'])
    for k, v in sorted((A.get('production') or {}).items()):
        ann.append([k, 'Smolts to be produced, Scotland', f'{fmt(v)} m', 'Producers, yearly survey'])
    for k, v in sorted((A.get('bakkafrost_scotland') or {}).items()):
        ann.append([k, 'Bakkafrost Scotland smolts', f"{fmt(v.get('million'))} m at {fmt(v.get('avg_g'), 0)} g", 'Company reports'])
    if ann:
        sections.append({'title': 'Announced, not measured', 'cols': ['Year', 'What', 'Figure', 'Who says so'], 'rows': ann, 'note': A.get('note', '')})
    if fy:
        act = B.get('actual', {})
        rows = [[k, fmt(B['years'][k]['central'] / 1000), f"{fmt(B['years'][k]['low'] / 1000)} to {fmt(B['years'][k]['high'] / 1000)}",
                 'measured' if B['years'][k]['smolts_basis'] == 'measured' else 'announced'] for k in fy]
        off = B.get('official_estimate') or {}
        note = (f"Thousand tonnes live weight. Last harvest measured: {fmt(act[max(act)] / 1000)} kt in {max(act)}. " if act else '') + \
               (f"Producers' own estimate for {sorted(off)[0]}: {fmt(off[sorted(off)[0]] / 1000)} kt. " if off else '') + \
               f"Blind test over {len(B['backtest']['rows'])} years: average error {fmt(err.get('same_year'))} % for the current year and " \
               f"{fmt(err.get('year_ahead'))} % a year ahead, against {fmt(err.get('naive'))} % for simply repeating the last known harvest. " \
               'Counting smolts alone does not beat that: survival moves too much from one year class to the next.'
        sections.append({'title': 'What these smolts would give at recent survival', 'cols': ['Harvest year', 'Central, kt', 'Range, kt', 'Smolts'],
                         'rows': rows, 'note': note})
        bt = B['backtest']['rows']
        charts.append({'title': 'Blind test: harvest computed from the smolts against the real harvest, thousand tonnes live weight',
                       'series': [['From smolts, same year', LAST], ['Real harvest', CUR]],
                       'groups': [{'label': str(x['year']), 'vals': [r(x['same_year'] / 1000), r(x['actual'] / 1000)]} for x in bt],
                       'note': 'Each year recomputed with only what was published at the time.'})
    return view('gb_smolts', 'Scotland · Smolts', 'scotland-cycles.html', S['meta'].get('built', TODAY),
                f"survey {S['meta']['survey_year']}" + (f', lice reports to {lw}' if lw else ''), S['meta'].get('next', ''),
                {'label': f'Smolts put to sea in {y}, million (measured)', 'value': tot, 'change': pct(tot, totp), 'cur': totp, 'cur_label': str(yp)},
                tiles=tiles, summary=summary, charts=charts, sections=sections,
                drivers=[['watch', 'Survival decides', f'The {surv[-1][0]} smolts survived at {fmt(surv[-1][1])} %, the {surv[-2][0]} ones at {fmt(surv[-2][1])} %. '
                          'A warm autumn takes a large part of a year class, whatever the number stocked.'],
                         ['watch', 'Where the smolts went', 'Zones do not survive alike: see the table by zone. More smolts in a weak zone add less harvest.']],
                links=[['Stocking and cycles', 'scotland-cycles.html'], ['Scotland outlook', 'scotland-outlook.html'], ['Map: farms, hatcheries, plants', 'scotland-map.html']],
                method=B.get('method', '') + ' ' + B.get('limits', '') + ' ' + (F or {}).get('note', ''),
                intro='Smolts are the young salmon put into sea farms. They are counted once a year by the official survey, by type and by zone. '
                      'S1 smolts are about a year old and go to sea in spring; S½ smolts are about six months old and go to sea in autumn. '
                      'This page keeps three things apart: what is measured, what the producers announce, and what is observed so far this year.')


# ---------------------------------------------------------------- Ecosse : mises a l'eau

def gb_stocking():
    S = load('scotland_stocking.json')
    ytd = S['ytd']
    year = max(int(y) for co in ytd.values() for y in co)
    y0, y1 = str(year - 1), str(year)
    cos = sorted([c for c in ytd if y1 in ytd[c] or y0 in ytd[c]],
                 key=lambda c: -(ytd[c].get(y1, {}).get('cap', 0)))
    tot = lambda y, k: sum(ytd[c].get(y, {}).get(k, 0) for c in cos)
    cap1, cap0 = tot(y1, 'cap') / 1000, tot(y0, 'cap') / 1000
    n1, n0 = tot(y1, 'n'), tot(y0, 'n')
    t1, t0 = tot(y1, 't'), tot(y0, 't')
    lw = S['meta'].get('lice_last_week', '')
    try:
        d = dt.date.fromisoformat(lw)
        lw = f'{d.day} {MONTHS[d.month - 1]} {d.year}'
    except ValueError:
        pass
    ev = sorted(S.get('events', []), key=lambda e: e['week'], reverse=True)[:15]
    return view('gb_stocking', 'Scotland · Stocking', 'scotland-cycles.html', S['meta'].get('built', TODAY),
                f'lice reports to {lw}', 'weekly lice reports',
                {'label': f'Licence capacity of farms stocked, January to week of {lw}, thousand tonnes',
                 'value': r(cap1), 'change': pct(cap1, cap0), 'cur': r(cap0), 'cur_label': f'same weeks of {y0}'},
                tiles=[['Farms stocked', str(n1), f'{n0} a year earlier'],
                       ['Smolts put to sea', f'{fmt(t1 / 1000)} kt', f'{fmt(t0 / 1000)} kt a year earlier (estimated)']],
                summary=[f'From January to the week of {lw}, the farmers stocked {n1} farms with a licence capacity of '
                         f'{fmt(cap1)} kt, against {n0} farms and {fmt(cap0)} kt over the same weeks of {y0} '
                         f'({fmt(pct(cap1, cap0))} %).',
                         'Fish stocked now reach harvest size about 18 to 24 months later: this is the volume of late '
                         f'{year + 1} and {year + 2}, not of the coming months.'],
                charts=[{'title': f'Licence capacity stocked by farmer, January to latest week, thousand tonnes',
                         'series': [[y0, LAST], [y1, CUR]],
                         'groups': [{'label': c, 'vals': [r(ytd[c].get(y0, {}).get('cap', 0) / 1000),
                                                          r(ytd[c].get(y1, {}).get('cap', 0) / 1000)]} for c in cos]},
                        {'title': 'Farms stocked by farmer, January to latest week, number of farms',
                         'series': [[y0, LAST], [y1, CUR]],
                         'groups': [{'label': c, 'vals': [ytd[c].get(y0, {}).get('n', 0), ytd[c].get(y1, {}).get('n', 0)]}
                                    for c in cos], 'dec': 0}],
                sections=[{'title': 'Latest farms stocked',
                           'cols': ['Week', 'Farm', 'Company', 'Licence t', 'Smolts t'],
                           'rows': [[e['week'], e['name'], e['co'], fmt(e.get('cap'), 0),
                                     fmt(e['sepa_t'], 0) if e.get('sepa_t') else f"~{fmt(e.get('est_t'), 0)}"]
                                    for e in ev],
                           'note': 'Smolts: SEPA tonnes where published, otherwise estimated (~) from licence capacity.'}],
                links=[['Stocking and cycles', 'scotland-cycles.html'], ['Scotland outlook', 'scotland-outlook.html']],
                method=S['meta'].get('note', ''),
                intro='Young salmon (smolts) are put into sea farms, then grow for about 18 to 24 months before '
                      'harvest. Counting the farms stocked today tells how much salmon Scotland can sell in one to two '
                      "years. 'Licence capacity' is the maximum weight of fish the farm is allowed to hold.")


# ---------------------------------------------------------------- wellboats (utilitaires)

def iso_week(d):
    y, w, _ = d.isocalendar()
    return f'{y}-W{w:02d}'


def complete_weeks(weekly, last_iso):
    """Semaines completes, la plus recente en dernier (la semaine en cours est retiree)."""
    last = dt.datetime.fromisoformat(last_iso).date()
    cur = iso_week(last)
    weeks = sorted(weekly)
    if weeks and weeks[-1] == cur and last.isoweekday() < 7:
        weeks = weeks[:-1]
    return weeks


def year_before(week):
    y, w = week.split('-W')
    return f'{int(y) - 1}-W{w}'


def week_label(week):
    y, w = week.split('-W')
    return f'W{int(w)} {y}'


def wellboat_view(basin, name, page, W, group_of, unit_word, group_title):
    weekly = W['weekly']
    weeks = complete_weeks(weekly, W['meta']['last'])
    last4 = weeks[-4:]
    prev4 = [year_before(w) for w in last4]
    s = lambda ws: sum(sum(weekly.get(w, {}).values()) for w in ws)
    cur, prev = s(last4), s(prev4)
    has_prev = any(w in weekly for w in prev4)
    by = lambda ws: _group(weekly, ws, group_of)
    gc, gp = by(last4), by(prev4)
    groups = sorted(set(gc) | set(gp), key=lambda g: -gc.get(g, 0))
    span = f'{week_label(last4[0])} to {week_label(last4[-1])}'
    summary = [f'{cur} {unit_word} in the last four complete weeks ({span})' +
               (f', against {prev} in the same weeks a year earlier.' if has_prev else '.')]
    if groups:
        summary.append('By ' + group_title.lower() + ': ' +
                       ', '.join(f'{g} {gc.get(g, 0)}' for g in groups[:5]) + '.')
    summary.append(f'The weekly count starts in {week_label(sorted(weekly)[0])}; a year-earlier figure is shown '
                   'only where the count already existed.')
    last12 = weeks[-12:]
    charts = [{'title': f'{unit_word.capitalize()} by week, last 12 weeks vs a year earlier, number',
               'series': [['a year earlier', LAST], ['this year', CUR]],
               'groups': [{'label': week_label(w), 'vals': [sum(weekly.get(year_before(w), {}).values()) or None
                                                           if year_before(w) in weekly else None,
                                                           sum(weekly.get(w, {}).values())]} for w in last12],
               'dec': 0},
              {'title': f'{unit_word.capitalize()} by {group_title.lower()}, last four weeks vs a year earlier, number',
               'series': [['a year earlier', LAST], ['last four weeks', CUR]],
               'groups': [{'label': g, 'vals': [gp.get(g, 0) if has_prev else None, gc.get(g, 0)]} for g in groups],
               'dec': 0}]
    return view(basin, name, page, W['meta'].get('built', TODAY), f"positions to {W['meta']['last'][:10]}",
                'positions arrive a few days late',
                {'label': f'{unit_word.capitalize()}, last four complete weeks ({span}), number',
                 'value': cur, 'change': pct(cur, prev) if has_prev else None,
                 'cur': prev if has_prev else None, 'cur_label': 'same weeks a year earlier'},
                tiles=[[week_label(w), str(sum(weekly.get(w, {}).values())), unit_word] for w in last4[-2:]],
                summary=summary, charts=charts, method=f"{W['meta'].get('note', '')} Source: {W['meta'].get('source', '')}.",
                intro=WELLBOAT_INTRO)


WELLBOAT_INTRO = ('A wellboat is a ship with seawater tanks that carries live salmon from the farm to the slaughter '
                  'plant. Every trip it makes is picked up by its position signal (AIS). More trips usually means '
                  'more fish being harvested, weeks before the official figures. It counts trips, not tonnes: '
                  'boats and loads differ in size.')


def _group(weekly, weeks, group_of):
    out = defaultdict(int)
    for w in weeks:
        for k, v in weekly.get(w, {}).items():
            out[group_of(k)] += v
    return out


def fo_wellboats():
    W = load('faroe_wellboats.json')
    v = wellboat_view('fo_wellboats', 'Faroe Islands · Wellboats', 'production.html#faroe', W,
                      lambda k: k, 'wellboat trips to the slaughter plants', 'Slaughter plant')
    v['links'] = [['Faroe Islands outlook', 'outlook.html?b=fo']]
    return v


def ca_wellboats():
    W = load('canada_wellboats.json')
    prov = {'BC': 'British Columbia', 'NB': 'New Brunswick', 'NL': 'Newfoundland', 'NS': 'Nova Scotia'}
    v = wellboat_view('ca_wellboats', 'Canada · Wellboats', 'outlook.html?b=ca', W,
                      lambda k: prov.get(k.split('|')[0], k.split('|')[0]), 'wellboat trips', 'Province')
    v['links'] = [['Canada outlook', 'outlook.html?b=ca'], ['Map: farms, hatcheries, plants, ports', 'canada-map.html']]
    return v


def gb_wellboats():
    G = load('scotland_gfw.json')
    monthly = G['monthly']
    last = dt.datetime.fromisoformat(G['meta']['last']).date()
    full = f'{(last.replace(day=1) - dt.timedelta(days=1)):%Y-%m}'          # dernier mois complet
    months = []
    y, m = map(int, full.split('-'))
    for i in range(11, -1, -1):
        mm = (m - 1 - i) % 12 + 1
        yy = y + (m - 1 - i) // 12
        months.append(f'{yy}-{mm:02d}')
    ago = lambda k: f'{int(k[:4]) - 1}{k[4:]}'
    tot = lambda k: sum(c.get(k, 0) for c in monthly.values())
    cur, prev = tot(full), tot(ago(full))
    cos = sorted(monthly, key=lambda c: -monthly[c].get(full, 0))
    cos = [c for c in cos if monthly[c].get(full, 0) or monthly[c].get(ago(full), 0)]
    return view('gb_wellboats', 'Scotland · Wellboats', 'scotland.html', G['meta'].get('built', TODAY),
                f"positions to {G['meta']['last'][:10]}", 'daily AIS update',
                {'label': f'Wellboat visits to salmon farms, {ym_label(full)}, number of visits',
                 'value': cur, 'change': pct(cur, prev), 'cur': prev, 'cur_label': ym_label(ago(full))},
                tiles=[[f'{ym_label(last.strftime("%Y-%m"))} so far', str(tot(last.strftime('%Y-%m'))),
                        f'to {last.day} {MONTHS[last.month - 1]}']],
                summary=[f'{cur} wellboat visits to salmon farms in {ym_label(full)}, against {prev} a year earlier.',
                         'A visit means the boat stopped next to a farm (less than 1.5 km away). It can be to collect '
                         'fish for slaughter, to bring young fish, or to treat fish: it shows how busy the farms are, '
                         'not how many tonnes left.'],
                intro=WELLBOAT_INTRO,
                charts=[{'title': 'Wellboat visits to farms by month, last 12 months vs a year earlier, number of visits',
                         'series': [['a year earlier', LAST], ['this year', CUR]],
                         'groups': [{'label': ym_label(k), 'vals': [tot(ago(k)), tot(k)]} for k in months], 'dec': 0},
                        {'title': f'Wellboat visits by farming company, {ym_label(full)} vs a year earlier, number of visits',
                         'series': [['a year earlier', LAST], [ym_label(full), CUR]],
                         'groups': [{'label': c, 'vals': [monthly[c].get(ago(full), 0), monthly[c].get(full, 0)]}
                                    for c in cos], 'dec': 0}],
                links=[['Scotland outlook', 'scotland-outlook.html'], ['Stocking and cycles', 'scotland-cycles.html']],
                method=f"{G['meta'].get('note', '')} Source: {G['meta'].get('source', '')}.")


# ---------------------------------------------------------------- prix americains (douanes US)

def us_prices():
    U = load('us_imports.json')
    rows = U['rows']
    last = U['meta']['last']
    prev = int(ym_shift(last, -12))
    agg = defaultdict(lambda: [0.0, 0.0])            # (ym, origin, form) -> [tonnes, k_usd]
    for ym, o, f, t, usd, *_ in rows:
        a = agg[(ym, o, f)]
        a[0] += t or 0
        a[1] += usd or 0
    def price(ym, form, origin=None):
        t = u = 0.0
        for (y, o, f), (tt, uu) in agg.items():
            if y == ym and f == form and (origin is None or o == origin):
                t += tt
                u += uu
        return (u / t if t > 5 else None), t
    p1, t1 = price(last, 2)
    p0, _ = price(prev, 2)
    tops = lambda form: [o for o, _ in sorted(((o, agg[(last, o, form)][0]) for (y, o, f) in agg
                                                if y == last and f == form), key=lambda x: -x[1])[:6]]
    fil, whole = tops(2), tops(0)
    months = [int(ym_shift(last, -i)) for i in range(11, -1, -1)]
    main = [o for o in ('CL', 'NO', 'FO', 'IS', 'CA') if any(agg[(m, o, 2)][0] for m in months)]
    tbl = []
    for m in reversed(months):
        row = [ym_label(m)]
        for o in main:
            p, _ = price(m, 2, o)
            row.append(fmt(p, 2))
        row.append(fmt(price(m, 2)[0], 2))
        tbl.append(row)
    pw1, tw1 = price(last, 0)
    return view('us_prices', 'US import prices', 'production.html', U['meta'].get('fetched', TODAY),
                f'US customs to {ym_label(last)}', 'monthly, about six weeks after the month',
                {'label': f'Fresh Atlantic salmon fillets imported into the US, {ym_label(last)}, $/kg (customs value)',
                 'value': r(p1, 2), 'change': pct(p1, p0) if p0 else None, 'cur': r(p0, 2), 'cur_label': ym_label(prev)},
                tiles=[['Fresh whole', f'{fmt(pw1, 2)} $/kg', f'{fmt(tw1 / 1000)} kt imported'],
                       ['Fresh fillets volume', f'{fmt(t1 / 1000)} kt', ym_label(last)]],
                summary=[f'In {ym_label(last)} the US imported {fmt(t1 / 1000)} kt of fresh Atlantic salmon fillets at '
                         f'{fmt(p1, 2)} $/kg on average' + (f', against {fmt(p0, 2)} $/kg a year earlier.' if p0 else '.'),
                         f'Fresh whole salmon: {fmt(tw1 / 1000)} kt at {fmt(pw1, 2)} $/kg.',
                         'Customs value is the declared value at the port of export, without freight, duty or '
                         'insurance: a comparison between origins, not a market price in the US.'],
                charts=[{'title': f'Fresh fillets: US import price by origin, {ym_label(last)} vs a year earlier, $/kg',
                         'series': [[ym_label(prev), LAST], [ym_label(last), CUR]],
                         'groups': [{'label': COUNTRY.get(o, o), 'vals': [r(price(prev, 2, o)[0], 2), r(price(last, 2, o)[0], 2)]}
                                    for o in fil], 'dec': 2},
                        {'title': f'Fresh whole: US import price by origin, {ym_label(last)} vs a year earlier, $/kg',
                         'series': [[ym_label(prev), LAST], [ym_label(last), CUR]],
                         'groups': [{'label': COUNTRY.get(o, o), 'vals': [r(price(prev, 0, o)[0], 2), r(price(last, 0, o)[0], 2)]}
                                    for o in whole], 'dec': 2},
                        {'title': f'Fresh fillets: volume by origin, {ym_label(last)} vs a year earlier, tonnes',
                         'series': [[ym_label(prev), LAST], [ym_label(last), CUR]],
                         'groups': [{'label': COUNTRY.get(o, o), 'vals': [r(agg[(prev, o, 2)][0], 0), r(agg[(last, o, 2)][0], 0)]}
                                    for o in fil], 'dec': 0}],
                sections=[{'title': 'Fresh fillets, US import price by month, $/kg',
                           'cols': ['Month'] + [COUNTRY.get(o, o) for o in main] + ['All origins'], 'rows': tbl,
                           'note': 'Customs value divided by tonnes. A month with under 5 t from an origin is left blank.'}],
                links=[['Markets and prices', 'production.html']],
                intro='What the United States paid, per kilo, for the salmon it imported, by country of origin, from '
                      'official US customs records. It is the declared price at departure, before transport and duty: '
                      'good to compare countries and months, not the price in a US shop.',
                method=f"{U['meta'].get('source', '')}. Forms: HTS10 codes for fresh whole and fresh fillets of "
                       'Atlantic salmon. Prices are customs values per kg (FAS), in US dollars.')


# ---------------------------------------------------------------- temperature de la mer

TEMP_INTRO = ('Sea surface temperature where the salmon farms are, from satellites (NOAA). Salmon grow best '
              'between about 12 and 16 °C. Colder water slows growth, so fish reach harvest size later; '
              'above about 17 to 18 °C the fish get stressed and more of them can die.')


def temp_view(code, sid, name):
    T = load('sea_temp.json')
    pts = [p for p in T['points'] if p['basin'] == code and p.get('recent')]
    if not pts:
        raise ValueError(f'no points for {code}')
    def last7(p):
        days = sorted(p['recent'])[-7:]
        return sum(p['recent'][d] for d in days) / len(days), days[-1]
    def normal7(p, last_day):
        d = dt.date.fromisoformat(last_day)
        doy = [str(min(365, (d - dt.timedelta(days=i)).timetuple().tm_yday)) for i in range(7)]
        vals = [p['clim'][k] for k in doy if k in p['clim']]
        return sum(vals) / len(vals) if vals else None
    rows = []
    for p in pts:
        v, day = last7(p)
        n = normal7(p, day)
        rows.append((p['label'].split(' · ', 1)[-1], v, n, day, p))
    avg = sum(x[1] for x in rows) / len(rows)
    navg = sum(x[2] for x in rows if x[2] is not None) / max(1, len([x for x in rows if x[2] is not None]))
    diff = avg - navg
    day = max(x[3] for x in rows)
    dd = dt.date.fromisoformat(day)
    word = 'warmer' if diff > 0.3 else 'colder' if diff < -0.3 else 'about as warm'
    first = (f'The sea at the farms is {fmt(avg)} °C on average over the last 7 days, '
             + (f'{fmt(abs(diff))} °C {word} than usual for the time of year ({fmt(navg)} °C).' if word != 'about as warm'
                else f'about normal for the time of year ({fmt(navg)} °C).'))
    summary = [first]
    hot = [x for x in rows if x[1] >= 16.5]
    if hot:
        summary.append('Above 16.5 °C, a level where salmon start to suffer: ' + ', '.join(x[0] for x in hot) + '.')
    if diff > 0.3:
        summary.append('Warmer water in winter usually means faster growth; in summer it raises the risk of disease and deaths.')
    elif diff < -0.3:
        summary.append('Colder water slows growth: fish take longer to reach harvest size.')
    alerts = [a for a in T['meta'].get('alerts', []) if a.get('basin') == code and a.get('level')]
    for a in alerts:
        summary.append(f"Alert: {a['label'].split(' · ', 1)[-1]} is {a['level']} ({a['anom7']:+.1f} °C against normal).")
    # 12 derniers mois, moyenne des points, contre la normale
    months = sorted({m for p in pts for m in p.get('monthly', {})})[-12:]
    def mavg(m):
        v = [p['monthly'][m] for p in pts if m in p.get('monthly', {})]
        return sum(v) / len(v) if v else None
    def mnorm(m):
        k = str(int(m[5:7]))
        v = [p['normal'][k] for p in pts if k in p.get('normal', {})]
        return sum(v) / len(v) if v else None
    out = view(sid, name, 'sea-temperature.html', T['meta'].get('generated', TODAY)[:10],
               f'satellite data to {dd.day} {MONTHS[dd.month - 1]}', 'daily',
               {'label': f'Sea temperature at the farms, last 7 days to {dd.day} {MONTHS[dd.month - 1]}, °C',
                'value': r(avg), 'change': None, 'cur': r(navg), 'cur_label': f"normal for these days ({T['meta'].get('normal', '2016-2025').replace('-', '–')} average)"},
               tiles=[[x[0][:28], f'{fmt(x[1])} °C', (f'{x[1] - x[2]:+.1f} °C vs normal' if x[2] is not None else '')]
                      for x in rows[:6]],
               summary=summary,
               charts=[{'title': 'Sea temperature by farming area, last 7 days vs usual, °C',
                        'series': [['usual for the time of year', LAST], ['last 7 days', CUR]],
                        'groups': [{'label': x[0], 'vals': [r(x[2]), r(x[1])]} for x in rows], 'dec': 1},
                       {'title': 'Sea temperature by month, last 12 months vs usual, °C',
                        'series': [['usual (2016–2025 average)', LAST], ['this year', CUR]],
                        'groups': [{'label': ym_label(m), 'vals': [r(mnorm(m)), r(mavg(m))]} for m in months], 'dec': 1}],
               links=[['Sea temperature and algae', 'sea-temperature.html']],
               method=f"{T['meta'].get('source', '')}. Usual = average of {T['meta'].get('normal', '2016-2025')} "
                      f"for the same days. {T['meta'].get('note', '')}",
               intro=TEMP_INTRO)
    # Carte (un point par zone, couleur selon l'ecart) et evolution de l'ecart a la normale sur 12 mois
    def anom_series(pp):
        out_ = []
        for m in months:
            v = pp.get('monthly', {}).get(m)
            n = pp.get('normal', {}).get(str(int(m[5:7])))
            out_.append(r(v - n, 2) if v is not None and n is not None else None)
        return out_
    norm_lbl = T['meta'].get('normal', '2016-2025').replace('-', '–')
    out['map'] = {'points': [{'name': x[0], 'lat': x[4]['lat'], 'lon': x[4]['lon'],
                              'anom': r(x[1] - x[2], 1) if x[2] is not None else None} for x in rows],
                  'series': [r(a_ - b_, 2) if a_ is not None and b_ is not None else None
                             for a_, b_ in ((mavg(m), mnorm(m)) for m in months)],
                  'series_label': f'Gap with normal, last 12 months ({ym_label(months[0])} – {ym_label(months[-1])})',
                  'normal': f'Normal = average of the same days, {norm_lbl}'}
    out['tile_meta'] = [{'lat': x[4]['lat'], 'lon': x[4]['lon'], 'series': anom_series(x[4]),
                         'normal': f'Normal {fmt(x[2])} °C · {norm_lbl}' if x[2] is not None else None}
                        for x in rows[:6]]
    if code == 'CL':
        e = T.get('enso', {})
        if e.get('status'):
            out['summary'].append(f"El Niño: {e['status']} (US weather agency, {e.get('issued', '')}). "
                                  'El Niño warms the Chilean sea and raises the risk of toxic algae and mass deaths '
                                  'in the southern summer (January to March).')
    return out


# ---------------------------------------------------------------- prix spot norvegien

# ---------------------------------------------------------------- change NOK -> EUR / DKK (semaine du prix)

EUR_DKK = 7.46   # couronne danoise arrimee a l'euro (cours pivot 7,46038)


def _iso_week_avg(series_csv):
    import re
    import statistics
    acc = defaultdict(list)
    for line in series_csv.splitlines()[1:]:
        cells = line.replace('"', '').split(';')
        dates = [c for c in cells if re.match(r'^\d{4}-\d{2}-\d{2}$', c)]
        vals = [c for c in cells if re.match(r'^\d+[.,]\d+$', c)]
        if not dates or not vals:
            continue
        d = dt.date.fromisoformat(dates[-1]).isocalendar()
        acc[d[0] * 100 + d[1]].append(float(vals[-1].replace(',', '.')))
    return {k: statistics.mean(v) for k, v in acc.items()}


def nok_rates(year, week):
    """NOK pour 1 EUR, 1 DKK et 1 USD, moyenne de la semaine (Norges Bank), avec la source utilisee."""
    f = _fx_at(year * 100 + week)
    if not f:
        raise ValueError(f'no exchange rate for {year}-W{week}')
    return {'EUR': f[0], 'DKK': f[1], 'USD': f[2]}, f[3]


SIZE_GROUPS = [('1–3 kg', ['1-2', '2-3']), ('3–5 kg', ['3-4', '4-5']),
               ('5–7 kg', ['5-6', '6-7']), ('7 kg +', ['7-8', '8-9', '9+'])]


def _group_price(w, sizes):
    """Prix moyen du groupe de calibres, pondere par les volumes vendus (moyenne simple si parts absentes)."""
    pts = [(w.get('p_' + z), w.get('sh_' + z) or 0) for z in sizes if w.get('p_' + z)]
    if not pts:
        return None
    tot = sum(x for _, x in pts)
    return sum(p * x for p, x in pts) / tot if tot else sum(p for p, _ in pts) / len(pts)


CURRENCIES = ['NOK', 'EUR', 'DKK', 'USD']


def spot_price_table(cur, prev, wk, y):
    """Prix par groupe de calibres, en NOK, EUR, DKK et USD, avec l'evolution sur un an dans chaque devise :
    l'ecart entre les colonnes, c'est l'effet de change."""
    fx, src = nok_rates(y, wk)
    fx0, _ = nok_rates(y - 1, wk)
    fx['NOK'] = fx0['NOK'] = 1
    rows = []
    for label, sizes in SIZE_GROUPS + [('All sizes', ['avg'])]:
        p = cur.get('p_avg') if sizes == ['avg'] else _group_price(cur, sizes)
        p0 = (prev.get('p_avg') if sizes == ['avg'] else _group_price(prev, sizes)) if prev else None
        if not p:
            continue
        share = sum(cur.get('sh_' + z) or 0 for z in sizes) if sizes != ['avg'] else None
        vals = []
        for c in CURRENCIES:
            k, k0 = fx.get(c), fx0.get(c)
            v = p / k if k else None
            v0 = p0 / k0 if p0 and k0 else None
            vals.append({'cur': c, 'price': r(v, 2), 'change': r(pct(v, v0), 1) if v and v0 else None})
        rows.append({'label': label, 'sub': f'{share:.0f} % of sales' if share is not None else 'week average',
                     'vals': vals})
    krone = {c: pct(1 / fx[c], 1 / fx0[c]) for c in ('EUR', 'USD') if fx.get(c) and fx0.get(c)}  # valeur de la NOK
    av = {v['cur']: v['change'] for v in rows[-1]['vals']}
    def strength(c):
        x = krone.get(c)
        if x is None:
            return ''
        if abs(x) < 0.5:
            return f'about unchanged against the {"euro" if c == "EUR" else "dollar"}'
        return f'{abs(x):.1f} % {"stronger" if x > 0 else "weaker"} against the {"euro" if c == "EUR" else "dollar"}'
    parts = [p for p in (strength('EUR'), strength('USD')) if p]
    effect = ''
    if parts and av.get('NOK') is not None:
        effect = (f"The Norwegian krone is {' and '.join(parts)} than a year ago. The Norwegian farmer gets "
                  f"{av['NOK']:+.0f} % in kroner; a buyer pays {av['EUR']:+.0f} % in euros (and Danish kroner, tied to the euro)"
                  + (f" and {av['USD']:+.0f} % in dollars." if av.get('USD') is not None else '.'))
    return {'title': f'Spot price by size, week {wk} {y}, per kg, head on gutted',
            'currencies': CURRENCIES,
            'rows': rows,
            'fx': [{'pair': c, 'now': r(fx[c], 4), 'before': r(fx0[c], 4), 'change': r(krone.get(c), 1)}
                   for c in ('EUR', 'DKK', 'USD') if fx.get(c) and fx0.get(c)],
            'effect': effect,
            'note': f'Size groups: average of the sizes weighted by the volume sold. Change on the same week a year earlier, '
                    f'in each currency. This week 1 EUR = {fmt(fx["EUR"], 2)} NOK and 1 USD = {fmt(fx["USD"], 2)} NOK; '
                    f'a year ago {fmt(fx0["EUR"], 2)} and {fmt(fx0["USD"], 2)} ({src}).'}


def fx_chart(table):
    return {'title': f"Spot price change on a year earlier, by size and currency, %",
            'series': [[c, col] for c, col in zip(table['currencies'], [CUR, ALT, '#5b8fd1', '#b4471f'])],
            'groups': [{'label': row['label'], 'vals': [v['change'] for v in row['vals']]} for row in table['rows']],
            'dec': 1, 'note': f'Same price, four currencies: the gap between the bars is the exchange-rate effect. Source: {SPOT_SRC}.'}


# ---------------------------------------------------------------- graphiques de detail (ouverts en touchant une bulle)

_FXW = None


def fx_weekly():
    """{annee*100+semaine: (NOK/EUR, NOK/DKK, NOK/USD, source)}. Norges Bank (moyenne de la semaine) ;
    a defaut : l'euro hebdomadaire de summary.json, le dollar mensuel de national_trade.json, la DKK par l'arrimage."""
    global _FXW
    if _FXW is not None:
        return _FXW
    nb = {}
    try:
        import urllib.request
        start = (dt.date.today() - dt.timedelta(days=800)).isoformat()
        def get(cur):
            u = f'https://data.norges-bank.no/api/data/EXR/B.{cur}.NOK.SP?format=csv&startPeriod={start}'
            return urllib.request.urlopen(urllib.request.Request(u, headers={'User-Agent': 'salmon-outlook'}),
                                          timeout=30).read().decode('utf-8', 'replace')
        nb['EUR'] = _iso_week_avg(get('EUR'))
        nb['USD'] = _iso_week_avg(get('USD'))
        nb['DKK'] = {k: v / 100 for k, v in _iso_week_avg(get('DKK')).items()}   # cote pour 100 DKK
    except Exception as ex:  # noqa: BLE001
        print('fx weekly:', str(ex)[:100], file=sys.stderr)
    eur = nb.get('EUR') or {}
    src = 'Norges Bank, average of the week'
    if not eur:
        try:
            eur = {int(k): v for k, v in load('summary.json')['week']['fx'].items() if k.isdigit()}
        except Exception:  # noqa: BLE001
            eur = {}
    monthly_usd = load('national_trade.json')['meta']['fx'].get('USD') or {}   # USD pour 1 EUR, par mois
    out = {}
    for k, e in eur.items():
        notes = []
        d = (nb.get('DKK') or {}).get(k)
        if d is None:
            d = e / EUR_DKK
            notes.append('DKK through its euro peg, 7.46 per euro')
        u = (nb.get('USD') or {}).get(k)
        if u is None:
            mon = dt.date.fromisocalendar(k // 100, k % 100, 4)
            ym = max([m for m in monthly_usd if int(m) <= mon.year * 100 + mon.month], default=None)
            u = e / monthly_usd[ym] if ym else None
            notes.append('USD from the monthly euro–dollar rate')
        out[k] = (e, d, u, src + ('; ' + '; '.join(notes) if notes else ''))
    _FXW = out
    return _FXW


def _fx_at(yw):
    F = fx_weekly()
    k = max([x for x in F if x <= yw], default=None)
    return F[k] if k else None


def spot_details(S, keys, n=26):
    """Pour le prix spot : evolution sur un an, semaine par semaine, en NOK, EUR et DKK, et prix en EUR/kg.
    S = {(annee, semaine): ligne Akvafakta}. Retourne {'hero': [...], 'prices': [[...] par groupe de calibres]}."""
    last = keys[-n:]
    def price(w, sizes):
        return w.get('p_avg') if sizes == ['avg'] else _group_price(w, sizes)
    def charts_for(label, sizes):
        g_ch, g_eur = [], []
        for (y, wk) in last:
            w, w0 = S.get((y, wk)), S.get((y - 1, wk))
            f, f0 = _fx_at(y * 100 + wk), _fx_at((y - 1) * 100 + wk)
            p = price(w, sizes) if w else None
            p0 = price(w0, sizes) if w0 else None
            lab = f'W{wk}'
            if p and p0 and f and f0:
                g_ch.append({'label': lab, 'vals': [r(pct(p, p0), 1), r(pct(p / f[0], p0 / f0[0]), 1),
                                                     r(pct(p / f[2], p0 / f0[2]), 1) if f[2] and f0[2] else None]})
            if p and f:
                g_eur.append({'label': lab, 'vals': [r(p0 / f0[0], 2) if p0 and f0 else None, r(p / f[0], 2)]})
        what = 'all sizes' if sizes == ['avg'] else label
        return [{'title': f'Spot price, {what}: change on a year earlier, by week, in NOK, EUR and USD, %',
                 'series': [['NOK', CUR], ['EUR (and DKK)', ALT], ['USD', '#b4471f']], 'groups': g_ch, 'dec': 1,
                 'note': 'When the bars differ, the exchange rate made the difference. The Danish krone is tied to '
                         'the euro, so DKK moves like EUR.'},
                {'title': f'Spot price, {what}, by week, EUR/kg (head on, gutted), vs a year earlier',
                 'series': [['a year earlier', LAST], ['this year', CUR]], 'groups': g_eur, 'dec': 2,
                 'note': 'NOK price converted at the Norges Bank rate of each week.'},
                {'title': 'Euro exchange rate by week, NOK for 1 EUR, vs a year earlier',
                 'series': [['a year earlier', LAST], ['this year', CUR]],
                 'groups': [{'label': f'W{wk}', 'vals': [r((_fx_at((y - 1) * 100 + wk) or [None])[0], 2),
                                                          r((_fx_at(y * 100 + wk) or [None])[0], 2)]} for (y, wk) in last],
                 'dec': 2, 'note': 'Higher = weaker krone: Norwegian salmon gets cheaper for euro buyers.'},
                {'title': 'Dollar exchange rate by week, NOK for 1 USD, vs a year earlier',
                 'series': [['a year earlier', LAST], ['this year', CUR]],
                 'groups': [{'label': f'W{wk}', 'vals': [r((_fx_at((y - 1) * 100 + wk) or [None] * 3)[2], 2),
                                                          r((_fx_at(y * 100 + wk) or [None] * 3)[2], 2)]} for (y, wk) in last],
                 'dec': 2, 'note': 'Higher = weaker krone: Norwegian salmon gets cheaper for dollar buyers.'}]
    return {'hero': charts_for('all sizes', ['avg']),
            'prices': [charts_for(l, z) for l, z in SIZE_GROUPS] + [charts_for('all sizes', ['avg'])]}


SSB_SRC = 'Statistics Norway (SSB), table 03024: weekly exports of fresh farmed salmon'
SPOT_SRC = 'Sitagri salmon index (spot sales reported by exporters), in Akvafakta, Sjømat Norge'


def ssb_weekly_fresh():
    """{annee*100+semaine: (tonnes, NOK/kg)} pour le saumon frais (produit 0) du SSB."""
    S = load('data.json').get('ssb_weekly') or {}
    return {row[0]: (row[2], row[3]) for row in S.get('rows', []) if row[1] == 0 and row[3]}


def ssb_price_block(n=26):
    """Carte principale et graphiques : prix moyen a l'export (SSB), en NOK, EUR, DKK et USD."""
    P = ssb_weekly_fresh()
    last = max(P)
    y, wk = last // 100, last % 100
    t, p = P[last]
    t0, p0 = P.get(last - 100, (None, None))
    fx, src = nok_rates(y, wk)
    fx0, _ = nok_rates(y - 1, wk)
    def ch(c):
        if not p0:
            return None
        return pct(p / fx[c], p0 / fx0[c]) if c != 'NOK' else pct(p, p0)
    sg = lambda v: ('0 %' if round(v) == 0 else f'{v:+.0f} %') if v is not None else '–'
    extras = [['In EUR and DKK, on a year', sg(ch('EUR')), f"{fmt(p / fx['EUR'], 2)} EUR · {fmt(p / fx['DKK'], 2)} DKK/kg"],
              ['In USD, on a year', sg(ch('USD')), f"{fmt(p / fx['USD'], 2)} $/kg"],
              ['Volume exported, on a year', sg(pct(t, t0)), f'{fmt(t / 1000, 1)} kt fresh']]
    head = {'label': f'Norwegian salmon export price, week {wk} {y}, fresh, all sizes, NOK/kg (source: SSB)',
            'value': r(p, 2), 'change': ch('NOK'), 'cur': r(p0, 2) if p0 else None,
            'cur_label': f'week {wk} {y - 1}', 'extras': extras}
    weeks = sorted(P)[-n:]
    g_ch, g_eur, g_vol, g_fx_e, g_fx_u = [], [], [], [], []
    for k in weeks:
        f, f0 = _fx_at(k), _fx_at(k - 100)
        tt, pp = P[k]
        tt0, pp0 = P.get(k - 100, (None, None))
        lab = f'W{k % 100}'
        if pp0 and f and f0:
            g_ch.append({'label': lab, 'vals': [r(pct(pp, pp0), 1), r(pct(pp / f[0], pp0 / f0[0]), 1),
                                                 r(pct(pp / f[2], pp0 / f0[2]), 1) if f[2] and f0[2] else None]})
        if f:
            g_eur.append({'label': lab, 'vals': [r(pp0 / f0[0], 2) if pp0 and f0 else None, r(pp / f[0], 2)]})
            g_fx_e.append({'label': lab, 'vals': [r(f0[0], 2) if f0 else None, r(f[0], 2)]})
            g_fx_u.append({'label': lab, 'vals': [r(f0[2], 2) if f0 and f0[2] else None, r(f[2], 2) if f[2] else None]})
        g_vol.append({'label': lab, 'vals': [r(tt0 / 1000, 1) if tt0 else None, r(tt / 1000, 1)]})
    yy = [['a year earlier', LAST], ['this year', CUR]]
    charts = [{'title': 'Export price: change on a year earlier, by week, in NOK, EUR and USD, %',
               'series': [['NOK', CUR], ['EUR (and DKK)', ALT], ['USD', '#b4471f']], 'groups': g_ch, 'dec': 1,
               'note': f'When the bars differ, the exchange rate made the difference. The Danish krone is tied to the euro, '
                       f'so DKK moves like EUR. Source: {SSB_SRC}; exchange rates: {src}.'},
              {'title': 'Export price by week, EUR/kg, vs a year earlier', 'series': yy, 'groups': g_eur, 'dec': 2,
               'note': f'Source: {SSB_SRC}, converted at the rate of each week.'},
              {'title': 'Fresh salmon exported by week, thousand tonnes, vs a year earlier', 'series': yy,
               'groups': g_vol, 'dec': 1, 'note': f'Source: {SSB_SRC}. Product weight.'},
              {'title': 'Euro exchange rate by week, NOK for 1 EUR, vs a year earlier', 'series': yy, 'groups': g_fx_e,
               'dec': 2, 'note': 'Higher = weaker krone: Norwegian salmon gets cheaper for euro buyers.'},
              {'title': 'Dollar exchange rate by week, NOK for 1 USD, vs a year earlier', 'series': yy, 'groups': g_fx_u,
               'dec': 2, 'note': 'Higher = weaker krone: Norwegian salmon gets cheaper for dollar buyers.'}]
    sent = (f"In week {wk} {y}, Norway exported {fmt(t / 1000, 1)} thousand tonnes of fresh salmon at {fmt(p, 2)} NOK per kilo "
            f"on average ({sg(ch('NOK'))} on a year in kroner, {sg(ch('EUR'))} in euros, {sg(ch('USD'))} in dollars).")
    return head, charts, sent, (y, wk)


def no_spot():
    D = load('data.json')
    W = [w for w in D.get('weekly', []) if w.get('p_avg') and w.get('price_week')]
    def year_of(w):
        pw, rw, ry = w['price_week'], w['report_week'], w['report_year']
        return ry - 1 if pw > rw + 10 else ry + 1 if rw > pw + 40 else ry
    S = {}
    for w in W:
        S[(year_of(w), w['price_week'])] = w
    keys = sorted(S)
    y, wk = keys[-1]
    cur = S[(y, wk)]
    prev = S.get((y - 1, wk))
    sizes = ['1-2', '2-3', '3-4', '4-5', '5-6', '6-7', '7-8', '8-9', '9+']
    last12 = keys[-12:]
    table = spot_price_table(cur, prev, wk, y)
    try:
        det = spot_details(S, keys)
    except Exception:  # noqa: BLE001
        traceback.print_exc()
        det = {}
    head, ssb_charts, ssb_sent, (sy, swk) = ssb_price_block()
    det['hero'] = ssb_charts
    table['note'] = f'Source: {SPOT_SRC}. ' + table['note']
    if (sy, swk) != (y, wk):
        table['note'] += (f' The spot index is published later than the export statistics: week {wk} here, '
                          f'week {swk} in the main card.')
    return view('no_spot', 'Norway · Salmon price', 'production.html', TODAY,
                f'export price week {swk} {sy}, spot by size week {wk} {y}',
                'every week (SSB on Wednesday, spot index with the Akvafakta report)',
                head, price_table=table, details=det,
                tiles=[['Price, 3–4 kg fish', f"{fmt(cur.get('p_3-4'), 2)} NOK/kg", ''],
                       ['Price, 6–7 kg fish', f"{fmt(cur.get('p_6-7'), 2)} NOK/kg", ''],
                       ['Fish of 5 kg and more', f"{fmt(cur.get('sh_5plus'), 0)} %", 'of the fish sold']],
                summary=[ssb_sent,
                         f"On the spot market (week {wk}), fresh whole Norwegian salmon sold at {fmt(cur['p_avg'], 2)} NOK per kilo "
                         'on average' + (f", against {fmt(prev['p_avg'], 2)} NOK a year earlier." if prev else '.'),
                         'Bigger fish usually fetch a higher price per kilo; when many big fish arrive at once, '
                         'the premium shrinks.'],
                charts=[ssb_charts[0], fx_chart(table),
                        {'title': 'Spot price by week, last 12 weeks vs a year earlier, NOK/kg',
                         'series': [['a year earlier', LAST], ['this year', CUR]],
                         'groups': [{'label': f'W{k[1]}', 'vals': [r(S[(k[0] - 1, k[1])]['p_avg'], 2) if (k[0] - 1, k[1]) in S else None,
                                                                   r(S[k]['p_avg'], 2)]} for k in last12], 'dec': 1},
                        {'title': f'Spot price by fish size, week {wk} {y} vs a year earlier, NOK/kg',
                         'series': [['a year earlier', LAST], ['this week', CUR]],
                         'groups': [{'label': f'{z} kg', 'vals': [r(prev.get('p_' + z), 2) if prev else None, r(cur.get('p_' + z), 2)]}
                                    for z in sizes], 'dec': 1}],
                links=[['Prices on the website', 'production.html']],
                method=f"Main card: {SSB_SRC}. All customs declarations of fresh salmon, contracts included, average "
                       'export price per kg, published every Wednesday for the week before. Table by size: '
                       f"{cur.get('src') or SPOT_SRC}, spot sales only (not every exporter reports), fresh head-on gutted "
                       'salmon, by size class; it comes about a week later. Exchange rates: Norges Bank, average of the week.',
                intro='The price Norway got for one kilo of fresh salmon exported during the week (official statistics), '
                      'then the spot price by fish size, in four currencies. Norway sells over half of the world\'s farmed salmon, so its weekly price '
                      'sets the tone for the whole market.')


# ---------------------------------------------------------------- Norvege : sante des poissons

def no_health():
    D = load('data.json')
    rec = [x for x in D['records'] if 1 <= x['po'] <= 13]
    agg = defaultdict(lambda: [0.0, 0.0])
    for x in rec:
        a = agg[(x['year'], x['month'])]
        a[0] += x.get('dodfisk_stk') or 0
        a[1] += x.get('behfisk_stk') or 0
    mort = {k: (v[0] / v[1] * 100 if v[1] else None) for k, v in agg.items()}
    ly, lm = max(mort)
    months = []
    for i in range(11, -1, -1):
        m = lm - i
        yy = ly + (m - 1) // 12
        months.append((yy, (m - 1) % 12 + 1))
    cur, prev = mort[(ly, lm)], mort.get((ly - 1, lm))

    # semaines BarentsWatch : poux, traitements non medicamenteux, maladies declarees
    B = D['bw_weekly']['rows']
    by = defaultdict(list)
    for x in B:
        by[(x['y'], x['w'])].append(x)
    weeks = sorted(k for k in by if any(r.get('lice') is not None for r in by[k]))
    wy, ww = weeks[-1]
    last4 = weeks[-4:]
    prev4 = [(y - 1, w) for y, w in last4]
    def lice(k):
        v = [r['lice'] for r in by.get(k, []) if r.get('lice') is not None]
        return sum(v) / len(v) if v else None
    def trt(ks):        # traitements non medicamenteux (mecaniques, thermiques, eau douce) declares
        return sum((r.get('trt') or {}).get('IKKE_MEDIKAMENTELL', 0) for k in ks for r in by.get(k, []))
    def dis(k, code):
        return sum((r.get('dis') or {}).get(code, 0) for r in by.get(k, []))
    lnow, lprev = lice((wy, ww)), lice((wy - 1, ww))
    t1, t0 = trt(last4), trt(prev4)
    pd1, pd0 = dis((wy, ww), 'PANKREASSYKDOM'), dis((wy - 1, ww), 'PANKREASSYKDOM')
    ila1, ila0 = dis((wy, ww), 'INFEKSIOES_LAKSEANEMI'), dis((wy - 1, ww), 'INFEKSIOES_LAKSEANEMI')
    zones_now = {r['po']: r for r in by[(wy, ww)] if r.get('lice') is not None}
    zones_prev = {r['po']: r for r in by.get((wy - 1, ww), []) if r.get('lice') is not None}
    span = f'weeks {last4[0][1]}–{last4[-1][1]}'

    # wellboats : visites pour abattage ou transfert (registre AIS BarentsWatch)
    hv = None
    try:
        K = load('wellboats.json')['kinds']['NO']
        full = sorted(K)[-2]                         # dernier mois complet
        prevm = f'{int(full[:4]) - 1}{full[4:]}'
        hv = (full, K[full][0], K.get(prevm, [None])[0])
    except Exception:
        pass

    extras = [['Sea lice per fish', fmt(lnow, 2), f'{fmt(lprev, 2)} a year ago · limit 0.5'],
              [f'Lice treatments, {span}', str(int(t1)), f'{int(t0)} a year ago']]
    if hv:
        extras.append([f'Wellboat harvest trips, {ym_label(hv[0])}', str(hv[1]), f'{hv[2]} a year ago' if hv[2] else ''])
    tiles = [['Farms with pancreas disease (PD)', str(pd1), f'{pd0} a year ago'],
             ['Farms with salmon anaemia (ILA)', str(ila1), f'{ila0} a year ago'],
             [f'Lice treatments, {span}', str(int(t1)), _pctxt(pct(t1, t0))]]
    if hv:
        tiles.append([f'Wellboat trips to harvest, {ym_label(hv[0])}', str(hv[1]), _pctxt(pct(hv[1], hv[2])) if hv[2] else ''])
    story = [f'In {MONTHS[lm - 1]} {ly}, {fmt(cur, 2)} % of the salmon in Norwegian sea farms died, against '
             f'{fmt(prev, 2)} % a year earlier.',
             f'Sea lice: {fmt(lnow, 2)} adult female lice per fish in week {ww}, against {fmt(lprev, 2)} a year earlier. '
             'Farms must stay under 0.5 (0.2 in spring), or treat the fish or harvest early.',
             f'Lice treatments without medicine (warm water, brushing, fresh water) in {span}: {int(t1)}, against '
             f'{int(t0)} a year earlier. Each treatment stresses the fish and can kill some of them.',
             f'Farms reporting pancreas disease (PD) in week {ww}: {pd1} ({pd0} a year earlier); salmon anaemia (ILA): '
             f'{ila1} ({ila0}). Both force farms to harvest early, with smaller fish.']
    if hv:
        story.append(f'Wellboats made {hv[1]} trips to collect fish for harvest in {ym_label(hv[0])}'
                     + (f', against {hv[2]} a year earlier.' if hv[2] else '.'))
    return view('no_health', 'Norway · Fish health', 'production.html', TODAY,
                f'mortality to {MONTHS[lm - 1]} {ly}, lice to week {ww}', 'monthly register, weekly lice counts',
                {'label': f'Fish that died in the month, Norway, {MONTHS[lm - 1]} {ly}, % of fish',
                 'value': r(cur, 2), 'change': None, 'cur': r(prev, 2), 'cur_label': f'{MONTHS[lm - 1]} {ly - 1}',
                 'extras': extras},
                tiles=tiles, summary=story,
                charts=[{'title': 'Fish that died each month, Norway, last 12 months vs a year earlier, % of fish',
                         'series': [['a year earlier', LAST], ['this year', CUR]],
                         'groups': [{'label': f'{MONTHS[m - 1]} {y}', 'vals': [r(mort.get((y - 1, m)), 2), r(mort.get((y, m)), 2)]}
                                    for y, m in months], 'dec': 2},
                        {'title': 'Lice treatments without medicine, by week, last 12 weeks vs a year earlier, number',
                         'series': [['a year earlier', LAST], ['this year', CUR]],
                         'groups': [{'label': f'W{w}', 'vals': [trt([(y - 1, w)]), trt([(y, w)])]} for y, w in weeks[-12:]],
                         'dec': 0},
                        {'title': f'Sea lice by production zone, week {ww}, adult female lice per fish',
                         'series': [['a year earlier', LAST], ['this year', CUR]],
                         'groups': [{'label': f'Zone {po}', 'vals': [r(zones_prev[po]['lice'], 2) if po in zones_prev else None,
                                                                     r(zones_now[po]['lice'], 2)]} for po in sorted(zones_now)],
                         'dec': 2, 'note': 'Zones from 1 (south, near Sweden) to 13 (far north, Finnmark).'}],
                links=[['Fish health on the website', 'production.html']],
                method='Mortality: dead fish reported in the month divided by fish at sea, all 13 production zones '
                       '(Fiskeridirektoratet biomass register). Lice, treatments and diseases: weekly reports of the farms '
                       f"({D['bw_weekly']['meta'].get('source', 'BarentsWatch')}); only treatments without medicine are "
                       'counted. Wellboat trips: AIS visits at farms classified as harvest or transfer.',
                intro='How healthy Norwegian salmon are, in four signs. Deaths: the share of fish that died in the month. '
                      'Sea lice: small parasites on the fish; too many and the farm must treat. Treatments: each one '
                      'stresses the fish. Diseases (PD, ILA) and wellboat harvest trips: they show farms emptied early.')


# ---------------------------------------------------------------- actualite

BASIN_NAMES = {'NO': 'Norway', 'CL': 'Chile', 'GB': 'Scotland', 'FO': 'Faroe Islands', 'IS': 'Iceland',
               'CA': 'Canada', 'AU': 'Australia', 'IE': 'Ireland', 'NZ': 'New Zealand', 'US': 'United States',
               'global': 'World', 'FEED': 'Feed'}


THEMES = {'market': 'Markets', 'companies': 'Companies', 'biology': 'Fish health', 'regulation': 'Rules & politics',
          'feed': 'Feed', 'other': 'Other'}
FLAGS = {'NO': '🇳🇴', 'CL': '🇨🇱', 'GB': '🏴󠁧󠁢󠁳󠁣󠁴󠁿', 'FO': '🇫🇴', 'IS': '🇮🇸', 'CA': '🇨🇦', 'AU': '🇦🇺', 'IE': '🇮🇪',
         'NZ': '🇳🇿', 'US': '🇺🇸', 'global': '🌍', 'FEED': '🌾'}


def news_view(basin=None):
    """Fil d'actualite : un sujet = un titre, sa source et son lien, avec bassin, themes et langue
    (l'app traduit sur le telephone les titres qui ne sont pas en anglais)."""
    D = load('stories.json')
    st = D.get('stories', [])
    top = [t['i'] for t in D.get('top', []) if isinstance(t.get('i'), int) and t['i'] < len(st)]
    order = top + [j for j in range(len(st)) if j not in top]
    items = []
    for j in order:
        x = st[j]
        if basin and x.get('basin') != basin:
            continue
        arts = x.get('arts', [])
        main = next((a for a in arts if a.get('title') == x.get('title')), arts[0] if arts else {})
        url = main.get('link') or main.get('url') or ''
        if not url:
            continue
        b = x.get('basin', 'global')
        items.append({'title': x['title'], 'source': main.get('source', ''), 'url': url,
                      'date': x.get('last') or main.get('date', ''), 'lang': main.get('lang', 'en') if main.get('title') == x.get('title') else 'en',
                      'basin': BASIN_NAMES.get(b, b), 'flag': FLAGS.get(b, '🌍'),
                      'themes': [THEMES.get(t, t.capitalize()) for t in x.get('themes', []) if t != 'other'],
                      'more': len(arts) - 1, 'top': j in top})
        if len(items) >= (30 if basin else 60):
            break
    m = D['meta']
    f, t = m.get('from', ''), m.get('to', '')
    name = f"{BASIN_NAMES.get(basin, basin)} · News" if basin else 'This week'
    who = BASIN_NAMES.get(basin, '') if basin else 'the salmon world'
    v = view(f'news_{(basin or "all").lower()}', name, 'production.html', (m.get('generated') or TODAY)[:10],
             f'{f} to {t}', 'updated several times a day', None,
             summary=[] if items else [f'No major {who} salmon news this week.'],
             method=f"Headlines from {m.get('headlines', 'many')} articles in the specialist and general press, "
                    'grouped by subject. Titles in other languages are translated on your phone.',
             intro=f'What happened this week in {who}: one line per subject, with its source. Tap to read the '
                   'original article. Filter by country or by theme.')
    v['news'] = items
    if basin:
        try:
            pts = basin_news_brief(basin)
            # point ecrit par Claude cette semaine (workflow maj-briefs), s'il existe et date de moins de 9 jours
            try:
                bb = (load('basin_briefs.json').get('basins') or {}).get(basin)
                if bb and (dt.date.today() - dt.date.fromisoformat(bb['date'])).days <= 9:
                    d_ = dt.date.fromisoformat(bb['date'])
                    pts = list(bb['points']) + [f'Analysis: written by Claude on {d_.day} {MONTHS[d_.month - 1]} from the figures '
                                                'and news in this app; check the details below.']
            except Exception:  # noqa: BLE001
                pass
            if pts:
                v['intro'] = '\n'.join(pts)
                v['intro_title'] = f"{BASIN_NAMES.get(basin, basin)}, where things stand"
                v['keep_intro'] = True
        except Exception:  # noqa: BLE001
            traceback.print_exc()
    return v


OUTLOOK_NAME = {'NO': 'Norway', 'CL': 'Chile (Atlantic)', 'GB': 'Scotland', 'FO': 'Faroe Islands', 'CA': 'Canada',
                'AU': 'Tasmania', 'IS': 'Iceland'}


def basin_news_brief(basin):
    """Le point sur un bassin, en tete de son onglet News : la prevision d'offre, les episodes de mortalite recents,
    les grands sujets de la semaine, et ce qui est arrive apres la derniere prevision (pas encore pris en compte)."""
    out = []
    G = load('outlook_global.json')
    upd = (G.get('meta') or {}).get('updated', '')
    row = next((b for b in G.get('basins', []) if b['name'] == OUTLOOK_NAME.get(basin)), None)
    if row and row.get('cur') and row.get('next'):
        y = dt.date.today().year
        out.append(f"Outlook: harvest {fmt(row['cur'], 1)} kt in {y}, {fmt(row['next'], 1)} kt expected in {y + 1} "
                   f"({spc(pct(row['next'], row['cur']))}).")
    E = load('events.json')
    cut = (dt.date.today() - dt.timedelta(days=75)).strftime('%Y-%m')
    evs = [e for e in (E.get('auto') or []) + (E.get('manual') or []) if e.get('basin') == basin and (e.get('date') or '') >= cut]
    evs.sort(key=lambda e: e.get('date', ''), reverse=True)
    seen = set()
    for e in evs[:4]:
        n = _en_note(e.get('note') or '')
        if n in seen or any(c in n for c in 'øæåþðÞØÆÅñ'):
            continue
        seen.add(n)
        when = ym_label(e['date'].replace('-', '')[:6]) if len(e.get('date', '')) >= 7 else ''
        out.append(f"Mortality, {when}: {n.rstrip('.')}.")
    D = load('stories.json')
    st = D.get('stories', [])
    plain = lambda t: t and all(ord(c) < 128 or c in '–—’‘“”€°' for c in t)
    mine = [x for x in st if x.get('basin') == basin]
    mine.sort(key=lambda x: -len(x.get('arts', [])))
    k = 0
    for x in mine:
        t = next((a['title'] for a in x.get('arts', []) if a.get('lang') == 'en' and plain(a.get('title'))), None)
        if not t:
            continue
        t = t[7:] if t.startswith('News - ') else t
        if any(t[:40] in o for o in out):
            continue
        na = len(x.get('arts', []))
        out.append(f"News: {t.rstrip('.')} ({na} article{'s' if na > 1 else ''}).")
        k += 1
        if k >= 4:
            break
    return out


# ---------------------------------------------------------------- situation : les 4 derniers mois par bassin

SITUATION_INTRO = ('Where things stand now: the last four months compared with the same months a year earlier, '
                   'for what can be measured (exports, prices, harvest, fish health, the sea). '
                   'Updated after every new data release.')


def _us_monthly(origin, form):
    U = load('us_imports.json')
    a = defaultdict(lambda: [0.0, 0.0])
    for ym, o, f, t, usd, *_ in U['rows']:
        if o == origin and f == form:
            a[ym][0] += t or 0
            a[ym][1] += usd or 0
    return a, U['meta']['last']


def _four(series, last, how='sum'):
    """(valeur des 4 derniers mois, meme periode un an plus tot, liste des mois)."""
    months = [int(ym_shift(last, -i)) for i in range(3, -1, -1)]
    prev = [int(ym_shift(m, -12)) for m in months]
    def agg(ms):
        v = [series.get(m) for m in ms if series.get(m) is not None]
        if not v:
            return None
        return sum(v) if how == 'sum' else sum(v) / len(v)
    return agg(months), agg(prev), months


def _span(months):
    a, b = str(months[0]), str(months[-1])
    return f"{MONTHS[int(a[4:]) - 1]}–{MONTHS[int(b[4:]) - 1]} {b[:4]}"


def _arrow(p):
    return '' if p is None else ('up' if p > 1 else 'down' if p < -1 else 'flat')


def _pctxt(p):
    return '' if p is None else f'{p:+.0f} % on a year earlier'


DEMONYM = {'Canada': 'Canadian', 'Chile': 'Chilean', 'Faroe Islands': 'Faroese', 'Norway': 'Norwegian', 'Scotland': 'Scottish'}


def us_block(origin, form, form_name, country):
    """Tuiles, phrase et graphique sur les importations americaines d'une origine."""
    a, last = _us_monthly(origin, form)
    vol = {m: v[0] for m, v in a.items()}
    price = {m: (v[1] / v[0] if v[0] > 5 else None) for m, v in a.items()}
    v1, v0, months = _four(vol, last)
    pr = {m: (sum(a[x][1] for x in [m]) / a[m][0]) if a[m][0] > 5 else None for m in a}
    p1 = sum(a[m][1] for m in months) / max(1, sum(a[m][0] for m in months)) if v1 else None
    prev = [int(ym_shift(m, -12)) for m in months]
    p0 = sum(a[m][1] for m in prev) / max(1, sum(a[m][0] for m in prev)) if v0 else None
    dv, dp = pct(v1, v0) if v0 else None, pct(p1, p0) if p0 else None
    span = _span(months)
    tiles = [[f'US imports from {country}, {form_name}, {span}', f'{fmt((v1 or 0) / 1000)} kt', _pctxt(dv)],
             [f'US import price, {form_name}, {span}', f'{fmt(p1, 2)} $/kg', _pctxt(dp)]]
    sentence = None
    if dv is not None and dp is not None:
        if dp > 8 and dv < -5:
            sentence = (f'The US bought {abs(dv):.0f} % less {form_name} salmon from {country} over {span} and paid '
                        f'{dp:.0f} % more per kilo: a sign that less {DEMONYM.get(country, country)} fish was available.')
        elif dp > 8:
            sentence = f'The US paid {dp:.0f} % more per kilo for {form_name} salmon from {country} over {span}, with volumes {dv:+.0f} %.'
        elif dp < -8:
            sentence = f'The US paid {abs(dp):.0f} % less per kilo for {form_name} salmon from {country} over {span}, with volumes {dv:+.0f} %.'
        else:
            sentence = f'US imports of {form_name} salmon from {country} over {span}: volumes {dv:+.0f} %, price {dp:+.0f} %.'
    chart_months = [int(ym_shift(last, -i)) for i in range(5, -1, -1)]
    chart = {'title': f'US import price, {form_name} salmon from {country}, by month vs a year earlier, $/kg',
             'series': [['a year earlier', LAST], ['this year', CUR]],
             'groups': [{'label': ym_label(m), 'vals': [r(pr.get(int(ym_shift(m, -12))), 2), r(pr.get(m), 2)]}
                        for m in chart_months], 'dec': 2}
    chart_v = {'title': f'US imports, {form_name} salmon from {country}, by month vs a year earlier, tonnes',
               'series': [['a year earlier', LAST], ['this year', CUR]],
               'groups': [{'label': ym_label(m), 'vals': [r(vol.get(int(ym_shift(m, -12))), 0), r(vol.get(m), 0)]}
                          for m in chart_months], 'dec': 0}
    return tiles, sentence, [chart, chart_v], last


def temp_line(code):
    try:
        v = temp_view(code, 'x', 'x')
    except Exception:
        return None, None
    h = v['headline']
    d = (h['value'] or 0) - (h['cur'] or 0)
    tile = ['Sea at the farms, last 7 days', f"{fmt(h['value'])} °C", f'{d:+.1f} °C on usual']
    return tile, v['summary'][0]


# Rendement en equivalent poisson entier (vide) par forme : entier 1, filets 1/0,58, fume 1/0,5.
WFE = {0: 1.0, 1: 1.0, 2: 1 / 0.58, 3: 1 / 0.58, 5: 1 / 0.5}
PRICE_FORM = {'CL': (2, 'fresh fillets'), 'GB': (0, 'fresh whole'), 'FO': (0, 'fresh whole'), 'CA': (0, 'fresh whole'),
              'IS': (0, 'fresh whole'), 'AU': (0, 'fresh whole')}


def _trade_series(origin):
    """Volumes (t equivalent poisson entier) et prix (EUR/kg de la forme de reference) par mois."""
    if origin == 'NO':
        S = load('data.json')['ssb_exports']
        vol, pv = defaultdict(float), defaultdict(lambda: [0.0, 0.0])
        wfe = {0: 1.0, 1: 1 / 0.58, 2: 1 / 0.58, 3: 1.0}
        for ym, hs, iso, kg, nok in S['rows']:
            vol[ym] += (kg or 0) / 1000 * wfe.get(hs, 1.0)
            if hs == 0:
                pv[ym][0] += (kg or 0) / 1000
                pv[ym][1] += (nok or 0) / 1000
        price = {m: (v[1] / v[0] if v[0] else None) for m, v in pv.items()}
        return vol, price, 'NOK/kg', 'fresh whole', 'Norwegian exports (SSB)'
    N = load('national_trade.json')
    fform, fname = PRICE_FORM.get(origin, (0, 'fresh whole'))
    vol, pv = defaultdict(float), defaultdict(lambda: [0.0, 0.0])
    for ym, o, dest, form, t, kl, keur in N['rows']:
        if o != origin:
            continue
        f = int(form)
        if f in WFE:
            vol[ym] += (t or 0) * WFE[f]
        if f == fform:
            pv[ym][0] += t or 0
            pv[ym][1] += keur or 0
    price = {m: (v[1] / v[0] if v[0] > 5 else None) for m, v in pv.items()}
    src = {'GB': 'UK exports (HMRC), mostly Scottish salmon', 'CL': 'Chilean exports (customs)',
           'FO': 'Faroese exports (Hagstova)', 'CA': 'Canadian exports (Statistics Canada)'}.get(origin, 'exports')
    return vol, price, 'EUR/kg', fname, src


CL_WFE = {'fresh whole': 1.0, 'frozen whole': 1.0, 'fresh fillets': 1 / 0.58, 'frozen fillets': 1 / 0.58,
          'smoked/salted': 1 / 0.5}


def chile_card():
    """Chili : atlantique et coho separes (douanes chiliennes, declarations d'export)."""
    C = load('chile_customs.json')
    M = C['months']
    def series(sp):
        vol, pr = {}, {}
        for k, m in M.items():
            sf = m.get('species_form', {})
            vol[int(k)] = sum(v[0] * CL_WFE.get(key.split('|')[1], 0) for key, v in sf.items() if key.startswith(sp + '|'))
            ref = {'atlantic': 'fresh fillets', 'coho': 'frozen whole'}[sp]
            t, u = sf.get(f'{sp}|{ref}', [0, 0])
            pr[int(k)] = u / t if t > 5 else None
        return vol, pr
    last = int(C['meta']['last'])
    y = last // 100
    two = [int(ym_shift(last, -1)), last]
    ytd = [y * 100 + m for m in range(1, last % 100 + 1)]
    ly = lambda ms: [m - 100 for m in ms]
    out = {}
    for sp in ('atlantic', 'coho'):
        vol, pr = series(sp)
        sv = lambda ms: sum(vol.get(m, 0) for m in ms)
        def pavg(ms):
            v = [pr.get(m) for m in ms if pr.get(m)]
            return sum(v) / len(v) if v else None
        out[sp] = dict(vol=vol, pr=pr, v2=sv(two), v2l=sv(ly(two)), vy=sv(ytd), vyl=sv(ly(ytd)),
                       p2=pavg(two), p2l=pavg(ly(two)), py=pavg(ytd), pyl=pavg(ly(ytd)))
    a, c = out['atlantic'], out['coho']
    s2 = f"{MONTHS[two[0] % 100 - 1]}–{MONTHS[two[1] % 100 - 1]} {y}"
    sy = f"Jan–{MONTHS[last % 100 - 1]} {y}"
    da2, day, dap2 = pct(a['v2'], a['v2l']), pct(a['vy'], a['vyl']), pct(a['p2'], a['p2l'])
    dc2, dcy, dcp2 = pct(c['v2'], c['v2l']), pct(c['vy'], c['vyl']), pct(c['p2'], c['p2l'])
    sg = lambda d: f'{d:+.0f} %' if d is not None else '–'
    head = {'label': f'Chile, Atlantic salmon exports, {s2}, change in volume on a year earlier, %',
            'value': da2, 'signed': True, 'change': None, 'cur': None, 'cur_label': None,
            'extras': [[f'Atlantic volume, {sy}', sg(day), f"{fmt(a['vy'] / 1000)} kt vs {fmt(a['vyl'] / 1000)} kt"],
                       [f'Atlantic price, {s2}', sg(dap2), f"{fmt(a['p2'], 2)} $/kg, fresh fillets"],
                       [f'Coho volume, {s2}', sg(dc2), f"{fmt(c['v2'] / 1000)} kt"]]}
    tiles = [[f'Coho exports, {sy}', f"{fmt(c['vy'] / 1000)} kt", f'{sg(dcy)} on a year earlier'],
             [f'Coho price, {s2}, frozen whole', f"{fmt(c['p2'], 2)} $/kg", f'{sg(dcp2)} on a year earlier'],
             [f'Atlantic price, {sy}, fresh fillets', f"{fmt(a['py'], 2)} $/kg", f"{sg(pct(a['py'], a['pyl']))} on a year earlier"]]
    def word(d):
        return f'{abs(d):.0f} % ' + ('more' if d > 0 else 'less')
    sents = [f"Atlantic salmon: Chile exported {word(da2)} in {s2} than a year earlier ({word(day)} since January); "
             f"fresh fillets sold at {fmt(a['p2'], 2)} $/kg ({sg(dap2)}).",
             f"Coho: {word(dc2)} in {s2} ({word(dcy)} since January); frozen whole coho at {fmt(c['p2'], 2)} $/kg ({sg(dcp2)}). "
             'Coho is harvested mostly from October to March and sold frozen, mainly to Japan.']
    months = [int(ym_shift(last, -i)) for i in range(11, -1, -1)]
    charts = [{'title': 'Chile exports by month: Atlantic vs coho, thousand tonnes (whole-fish equivalent)',
               'series': [['Atlantic, a year earlier', LAST], ['Atlantic, this year', CUR], ['Coho, this year', ALT]],
               'groups': [{'label': ym_label(m), 'vals': [r(a['vol'].get(m - 100, 0) / 1000), r(a['vol'].get(m, 0) / 1000),
                                                          r(c['vol'].get(m, 0) / 1000)]} for m in months], 'dec': 1,
               'note': 'Chilean customs export declarations; fillets ÷ 0.58, smoked ÷ 0.5. Lines declared only as '
                       '"salmon" (species not given) are left out.'},
              {'title': 'Atlantic fresh fillets: export price by month vs a year earlier, $/kg FOB',
               'series': [['a year earlier', LAST], ['this year', CUR]],
               'groups': [{'label': ym_label(m), 'vals': [r(a['pr'].get(m - 100), 2), r(a['pr'].get(m), 2)]} for m in months],
               'dec': 2}]
    return head, sents, charts, tiles, f'Chilean customs to {ym_label(last)}'


def trade_card(origin, country):
    """Carte principale : evolution du volume exporte sur les 2 derniers mois et depuis janvier, et des prix."""
    vol, price, punit, pform, src = _trade_series(origin)
    last = max(m for m, v in vol.items() if v > 0)
    two = [int(ym_shift(last, -1)), last]
    y = last // 100
    ytd = [y * 100 + m for m in range(1, last % 100 + 1)]
    ly = lambda ms: [m - 100 for m in ms]
    sv = lambda ms: sum(vol.get(m, 0) for m in ms)
    def pavg(ms):
        v = [price.get(m) for m in ms if price.get(m)]
        return sum(v) / len(v) if v else None
    v2, v2l, vy, vyl = sv(two), sv(ly(two)), sv(ytd), sv(ly(ytd))
    p2, p2l, py, pyl = pavg(two), pavg(ly(two)), pavg(ytd), pavg(ly(ytd))
    d2, dy, dp2, dpy = pct(v2, v2l), pct(vy, vyl), pct(p2, p2l), pct(py, pyl)
    s2 = f"{MONTHS[two[0] % 100 - 1]}–{MONTHS[two[1] % 100 - 1]} {y}"
    sy = f"Jan–{MONTHS[last % 100 - 1]} {y}"
    head = {'label': f'{country} exports, {s2}, change in volume on a year earlier, %',
            'value': d2, 'signed': True, 'change': None,
            'cur': None, 'cur_label': None,
            'extras': [[f'Volume, {sy}', f'{dy:+.0f} %' if dy is not None else '–', f'{fmt(vy / 1000)} kt vs {fmt(vyl / 1000)} kt'],
                       [f'Price, {s2}', f'{dp2:+.0f} %' if dp2 is not None else '–', f'{fmt(p2, 2)} {punit}, {pform}'],
                       [f'Price, {sy}', f'{dpy:+.0f} %' if dpy is not None else '–', f'{fmt(py, 2)} {punit}']]}
    word = lambda d: 'more' if d > 0 else 'less'
    sent = (f'{country} exported {abs(d2):.0f} % {word(d2)} salmon in {s2} than a year earlier, and {abs(dy):.0f} % '
            f'{word(dy)} since January' if d2 is not None and dy is not None else '')
    if sent and dp2 is not None:
        sent += (f'; the price of {pform} was {abs(dp2):.0f} % ' + ('higher' if dp2 > 0 else 'lower')
                 + ' than a year earlier.' if abs(dp2) >= 1 else f'; the price of {pform} was about the same as a year earlier.')
    months = [int(ym_shift(last, -i)) for i in range(11, -1, -1)]
    chart = {'title': f'{country} exports by month vs a year earlier, thousand tonnes (whole-fish equivalent)',
             'series': [['a year earlier', LAST], ['this year', CUR]],
             'groups': [{'label': ym_label(m), 'vals': [r(vol.get(m - 100, 0) / 1000), r(vol.get(m, 0) / 1000)]} for m in months],
             'dec': 1, 'note': f'{src}. All forms converted to whole fish (fillets ÷ 0.58, smoked ÷ 0.5).'}
    chart_p = {'title': f'{country} export price, {pform}, by month vs a year earlier, {punit}',
               'series': [['a year earlier', LAST], ['this year', CUR]],
               'groups': [{'label': ym_label(m), 'vals': [r(price.get(m - 100), 2), r(price.get(m), 2)]} for m in months],
               'dec': 2}
    return head, sent, [chart, chart_p], f'exports to {ym_label(last)}'


def form_tiles(code):
    """Bulles a deux informations par produit (volume et prix, avec leur evolution) sur les deux derniers mois connus."""
    if code == 'CL':
        C = load('chile_customs.json')
        last = int(C['meta']['last'])
        two = [int(ym_shift(last, -1)), last]
        def get(ms, key):
            t = sum(C['months'].get(str(m), {}).get('species_form', {}).get(key, [0, 0])[0] for m in ms)
            v = sum(C['months'].get(str(m), {}).get('species_form', {}).get(key, [0, 0])[1] for m in ms)
            return t, v
        items = [('Atlantic, fresh whole', 'atlantic|fresh whole'), ('Atlantic, fresh fillets', 'atlantic|fresh fillets'),
                 ('Atlantic, frozen fillets', 'atlantic|frozen fillets'), ('Coho, frozen whole', 'coho|frozen whole')]
        unit = '$/kg'
        rows = []
        for lab, key in items:
            t, v = get(two, key)
            t0, v0 = get([m - 100 for m in two], key)
            rows.append((lab, t, t0, v / t if t > 5 else None, v0 / t0 if t0 > 5 else None))
    else:
        if code == 'NO':
            S = load('data.json')['ssb_exports']
            last = max(r_[0] for r_ in S['rows'])
            two = [int(ym_shift(last, -1)), last]
            agg = defaultdict(lambda: [0.0, 0.0])
            for ym, hs, iso, kg, nok in S['rows']:
                agg[(ym, NO_FORM.get(hs, 0))][0] += (kg or 0) / 1000
                agg[(ym, NO_FORM.get(hs, 0))][1] += (nok or 0) / 1000
            unit = 'NOK/kg'
        else:
            N = load('national_trade.json')
            agg = defaultdict(lambda: [0.0, 0.0])
            for ym, o, d, f, t, kl, ke in N['rows']:
                if o == code:
                    agg[(ym, int(f))][0] += t or 0
                    agg[(ym, int(f))][1] += ke or 0
            last = max(m for (m, f) in agg)
            two = [int(ym_shift(last, -1)), last]
            unit = '€/kg'
        rows = []
        for f in (0, 2, 3):
            t = sum(agg.get((m, f), [0, 0])[0] for m in two)
            v = sum(agg.get((m, f), [0, 0])[1] for m in two)
            t0 = sum(agg.get((m - 100, f), [0, 0])[0] for m in two)
            v0 = sum(agg.get((m - 100, f), [0, 0])[1] for m in two)
            if t < 50:
                continue
            rows.append((FORM_NAME[f].capitalize(), t, t0, v / t if t > 5 else None, v0 / t0 if t0 > 5 else None))
    span = f"{MONTHS[two[0] % 100 - 1]}–{MONTHS[two[1] % 100 - 1]} {two[1] // 100}"
    tiles = []
    for lab, t, t0, p, p0 in rows:
        if t < 500:            # moins de 500 t sur deux mois : trop petit, les variations ne veulent rien dire
            continue
        tiles.append([f'{lab}, {span}', f'{fmt(t / 1000, 1)} kt', f'{spc(pct(t, t0))} volume' if t0 else 'volume',
                      f'{fmt(p, 2)} {unit}' if p else '–', f'{spc(pct(p, p0))} price' if p and p0 else 'price'])
    return tiles


def situation(code, country, us_origin=None, us_form=0, us_form_name='fresh whole', extra=None):
    tiles, story, charts = [], [], []
    last_data = TODAY
    head = None
    try:
        if code == 'CL':
            head, tsents, tch, ttiles, last_data = chile_card()
            story += tsents
            tiles += [t for t in ttiles if 'export' not in t[0].lower() and 'price' not in t[0].lower()]
        else:
            head, tsent, tch, last_data = trade_card(code, country)
            if tsent:
                story.append(tsent)
        charts += tch
        try:
            tiles = form_tiles(code) + tiles
        except Exception:  # noqa: BLE001
            traceback.print_exc()
    except Exception:
        traceback.print_exc()
    if us_origin:
        t, sent, ch, last = us_block(us_origin, us_form, us_form_name, country)
        tiles += t
        if sent:
            story.append(sent)
        charts += ch
    if extra:
        t, sents, ch = extra()
        tiles += t
        story += sents
        charts += ch
    tt, tsent = temp_line(code)
    if tt:
        tiles.append(tt)
        story.append(tsent)
    return view(f'now_{code.lower()}', f'{country} · Now', 'production.html', TODAY, last_data,
                'after each data release', head, tiles=tiles[:8], summary=story, charts=charts,
                links=[[f'{country} on the website', 'production.html']],
                method='Last four months with data against the same months a year earlier. US imports: US Census '
                       'Bureau (customs value per kg). Sea temperature: NOAA OISST, last 7 days against the 2016–2025 average.',
                intro=SITUATION_INTRO)


def _no_extra():
    D = load('data.json')
    agg = defaultdict(lambda: [0.0, 0.0, 0.0])
    for x in D['records']:
        if 1 <= x['po'] <= 13:
            a = agg[x['year'] * 100 + x['month']]
            a[0] += x.get('uttak_kg') or 0
            a[1] += x.get('dodfisk_stk') or 0
            a[2] += x.get('behfisk_stk') or 0
    last = max(agg)
    harv = {m: v[0] / 1e6 for m, v in agg.items()}
    mort = {m: (v[1] / v[2] * 100 if v[2] else None) for m, v in agg.items()}
    h1, h0, months = _four(harv, last)
    m1, m0, _ = _four(mort, last, 'avg')
    span = _span(months)
    dh = pct(h1, h0)
    tiles = [[f'Fish that died a month, {span}', f'{fmt(m1, 2)} %', f'{fmt(m0, 2)} % a year earlier']]
    sents = [f'Norwegian farms lost {fmt(m1, 2)} % of their fish a month over {span}, against {fmt(m0, 2)} % a year '
             'earlier: ' + ('fewer losses, so more fish to sell.' if m1 < m0 - 0.05 else
                            'more losses, so fewer fish to sell.' if m1 > m0 + 0.05 else 'about the same.')]
    chart_months = [int(ym_shift(last, -i)) for i in range(5, -1, -1)]
    ch = [{'title': 'Fish that died each month vs a year earlier, % of fish',
           'series': [['a year earlier', LAST], ['this year', CUR]],
           'groups': [{'label': ym_label(m), 'vals': [r(mort.get(int(ym_shift(m, -12))), 2), r(mort.get(m), 2)]}
                      for m in chart_months], 'dec': 2}]
    try:
        sp = no_spot()
        sents.insert(0, sp['summary'][0])
        tiles.insert(0, ['Export price (SSB), ' + sp['headline']['label'].split(', ')[1], f"{fmt(sp['headline']['value'], 2)} NOK/kg",
                         _pctxt(sp['headline']['change'])])
    except Exception:
        pass
    return tiles, sents, ch


def _gb_extra():
    M = load('scotland_mortality.json')
    ind = {int(k): v for k, v in M['industry'].items()}
    last = int(M['latest'])
    m1, m0, months = _four(ind, last, 'avg')
    span = _span(months)
    tiles = [[f'Fish that died a month, {span}', f'{fmt(m1, 2)} %', f'{fmt(m0, 2)} % a year earlier']]
    sents = [f'Scottish farms lost {fmt(m1, 2)} % of their fish a month over {span}, against {fmt(m0, 2)} % a year earlier.']
    try:
        st = gb_stocking()['headline']
        tiles.append(['Licence capacity stocked since January', f"{fmt(st['value'])} kt", _pctxt(st['change'])])
        sents.append(f"Farmers have stocked {fmt(st['value'])} kt of licence capacity since January ({st['change']:+.0f} %): "
                     'more salmon to come in late 2027 and 2028.')
    except Exception:
        pass
    try:
        G = load('scotland_gfw.json')
        tot = defaultdict(int)
        for c in G['monthly'].values():
            for k, v in c.items():
                tot[int(k.replace('-', ''))] += v
        last_full = int(ym_shift(dt.datetime.fromisoformat(G['meta']['last']).strftime('%Y%m'), -1))
        w1, w0, wm = _four(tot, last_full)
        tiles.append([f'Wellboat visits to farms, {_span(wm)}', str(w1), _pctxt(pct(w1, w0))])
    except Exception:
        pass
    return tiles, sents, []


def _wellboats_extra(file, label):
    def f():
        W = load(file)
        weekly = W['weekly']
        allw = complete_weeks(weekly, W['meta']['last'])
        weeks, before = allw[-8:], allw[-16:-8]
        c1 = sum(sum(weekly.get(w, {}).values()) for w in weeks)
        c0 = sum(sum(weekly.get(w, {}).values()) for w in before)
        d = pct(c1, c0) if c0 else None
        tiles = [[f'Wellboat trips ({label}), last 8 weeks', str(c1),
                  (f'{d:+.0f} % on the 8 weeks before' if d is not None else '')]]
        sents = []
        if d is not None and abs(d) > 15:
            sents.append(f"Wellboats made {c1} trips {label} in the last 8 weeks, {d:+.0f} % on the 8 weeks before: "
                         + ('harvesting is speeding up.' if d > 0 else 'harvesting is slowing down.'))
        return tiles, sents, []
    return f


def _cl_extra():
    o = load('outlook_cl.json')
    tiles = [t for t in o.get('tiles', []) if 'Wellboat' in t[0]][:2]
    sents = []
    if len(tiles) == 2:
        sents.append(f"Wellboat trips this month: Atlantic salmon {tiles[0][2]}, coho {tiles[1][2]} on the same days a year "
                     'earlier. Wellboats carry live fish to the slaughter plants, so this is the first sign of the harvest.')
    return tiles, sents, []


SITUATIONS = {
    'now_no': lambda: situation('NO', 'Norway', extra=_no_extra),
    'now_cl': lambda: situation('CL', 'Chile', extra=_cl_extra),
    'now_gb': lambda: situation('GB', 'Scotland', extra=_gb_extra),
    'now_fo': lambda: situation('FO', 'Faroe Islands', 'FO', 0, 'fresh whole',
                                extra=_wellboats_extra('faroe_wellboats.json', 'to the slaughter plants')),
    'now_ca': lambda: situation('CA', 'Canada', 'CA', 0, 'fresh whole',
                                extra=_wellboats_extra('canada_wellboats.json', 'all provinces')),
    'now_is': lambda: situation('IS', 'Iceland'),
    'now_au': lambda: situation('AU', 'Tasmania'),
}


# ---------------------------------------------------------------- accueil : cette semaine

def home():
    """Page d'accueil : ce qui a bouge, en 30 secondes. Un chiffre par bassin, une phrase par bassin,
    les alertes et les grands titres de la semaine."""
    picks = [('now_no', '🇳🇴 Norway', 'Fish that died'), ('now_cl', '🇨🇱 Chile', 'Wellboat trips, Atlantic'),
             ('now_gb', '🏴󠁧󠁢󠁳󠁣󠁴󠁿 Scotland', 'Fish that died'), ('now_fo', '🇫🇴 Faroe Islands', 'US import price'),
             ('now_ca', '🇨🇦 Canada', 'US import price')]
    tiles, story = [], []
    for sid, who, key in picks:
        try:
            v = SITUATIONS[sid]()
        except Exception:
            continue
        t = next((t for t in v['tiles'] if t[0].startswith(key)), v['tiles'][0] if v['tiles'] else None)
        if t:
            tiles.append([f'{who} · {t[0]}', t[1], t[2]])
        sents = [x for x in v['summary'] if not x.startswith('The sea at the farms') and not x.startswith('In week')]
        if sents:
            story.append(f'{who}: {sents[0]}')
    T = load('sea_temp.json')
    for a in T['meta'].get('alerts', []):
        if a.get('level'):
            story.append(f"🌡️ Sea alert: {a['label']} is {a['level']} ({a['anom7']:+.1f} °C against normal).")
    sp = no_spot()
    n = news_view()
    v = view('home', 'This week', 'production.html', TODAY, 'latest of each source', 'every 3 hours',
             sp['headline'], tiles=tiles, summary=story, price_table=sp.get('price_table'), details=dict(sp.get('details') or {}),
             charts=sp['charts'][:1],  # effet de change par calibre
             links=[['All the news', 'production.html']],
             method='One figure per basin, taken from its “Now” page (last four months against a year earlier), '
                    'the Norwegian export price of the week (SSB) and the spot price by size (Sitagri), sea temperature alerts and the main headlines.',
             intro='What moved in the salmon world, in thirty seconds: the price of the week, one sign per country, '
                   'and the news that matters. Open a country from the menu for the details.')
    v['news'] = n.get('news', [])
    try:
        v['brief'] = brief_block(sp)
        v['intro'] = ''
        v['keep_intro'] = True
    except Exception:  # noqa: BLE001
        traceback.print_exc()
        v['intro'] = ' '.join(week_brief(sp))
        v['intro_title'] = 'The week in brief'
        v['keep_intro'] = True
    return v


def week_brief(sp):
    """Le resume de la semaine : prix, offre, signaux principaux (biologie, mer, recolte), grands sujets de l'actualite.
    Une phrase par point, chacune commence par son theme. Recalcule a chaque nouvelle donnee."""
    out = []
    h = sp['headline']
    ex = {e[0]: e for e in h.get('extras') or []}
    wk = h['label'].split(', ')[1] if ', ' in h['label'] else ''
    eur = ex.get('In EUR and DKK, on a year')
    vol = ex.get('Volume exported, on a year')
    out.append(f"Price: Norwegian salmon sold at {fmt(h['value'], 2)} NOK/kg in {wk}, {spc(h['change'])} on a year in kroner"
               + (f", {eur[1]} in euros" if eur else '') + (f"; {vol[2]} exported ({vol[1]})." if vol else '.'))
    try:
        S = load('summary.json')
        lead = (S.get('lead') or '').split('. ')
        if lead and lead[0]:
            l0 = lead[0].rstrip('.')
            l0 = l0[len('Supply '):] if l0.startswith('Supply ') else l0
            out.append('Supply: ' + l0 + '.')
        for g in (S.get('signals') or [])[:4]:
            t = g.get('title', '').rstrip('.')
            val = f" ({g['value']})" if g.get('value') else ''
            out.append(f"{g.get('basin', '').split(' · ')[0]}: {t}{val}.")
    except Exception:  # noqa: BLE001
        traceback.print_exc()
    try:
        _, synth = bio_by_basin()
        out += ['Biology: ' + x[0].lower() + x[1:] if not x.startswith('To watch') else x for x in synth[:2]]
    except Exception:  # noqa: BLE001
        traceback.print_exc()
    T = load('sea_temp.json')
    al = [a for a in T['meta'].get('alerts', []) if a.get('level')]
    if al:
        out.append('Sea alerts: ' + '; '.join(f"{a['label']} {a['anom7']:+.1f} °C" for a in al[:4]) + '.')
    try:
        D = load('stories.json')
        st = D.get('stories', [])
        top = [t['i'] for t in D.get('top', []) if isinstance(t.get('i'), int) and t['i'] < len(st)][:12]
        seen = []
        plain = lambda t: t and all(ord(c) < 128 or c in '–—’‘“”€°' for c in t)
        for i in top:
            x = st[i]
            # an English headline only (the brief is not translated on the phone)
            title = next((a['title'] for a in x.get('arts', []) if a.get('lang') == 'en' and plain(a.get('title'))), None) or ''
            title = title.strip().rstrip('.')
            if title.startswith('News - '):
                title = title[7:]
            if sum(1 for o in out if o.startswith('News')) >= 5:
                break
            words = {w.lower() for w in title.split() if len(w) > 4}
            if not title or any(len(words & s_) >= 3 for s_ in seen):
                continue
            seen.append(words)
            who = BASIN_NAMES.get(x.get('basin'), '') if x.get('basin') not in ('global', 'FEED') else ''
            out.append(f"News{' · ' + who if who else ''}: {title} ({len(x.get('arts', []))} articles).")
    except Exception:  # noqa: BLE001
        traceback.print_exc()
    return out


# ---------------------------------------------------------------- alertes (page ouverte depuis une notification)

def alert_gb_mortality():
    v = gb_mortality()
    M = load('scotland_mortality.json')
    L = M['latest']
    mo = M['months'][L]
    v['basin'] = 'alert_gb_mortality'
    v['name'] = f'Scotland · Mortality report, {ym_label(L)}'
    v['notification'] = {
        'title': f'Scotland · {ym_label(L)} mortality',
        'body': f"{fmt(mo.get('industry'), 2)} % of the fish died in the month ({fmt(M['industry'].get(ym_shift(L, -12)), 2)} % a year ago). "
                f"{mo.get('over5', 0)} farms above 5 %. Tap for the details."}
    return v


# ---------------------------------------------------------------- Marches : exportations des pays producteurs et importations par marche
# Statistiques miroir : les importations d'un marche = ce que les pays producteurs declarent y avoir exporte
# (Norvege SSB, Chili, Royaume-Uni, Feroe, Islande, Canada, Australie). Pas les douanes du pays importateur.

def spc(v):
    return '–' if v is None else '0 %' if round(v) == 0 else f'{v:+.0f} %'


EXTRA_VIEWS = {}
COUNTRY_COLORS = {'US': ['#3c3b6e', '#1d1c40'], 'JP': ['#bc002d', '#6e0019'], 'CN': ['#de2910', '#7a1508'],
                  'BR': ['#009c3b', '#00512a'], 'GB': ['#012169', '#c8102e'], 'EU': ['#003399', '#001a66'],
                  'FR': ['#0055a4', '#002a5c'], 'DE': ['#3a3a3a', '#111111'], 'PL': ['#dc143c', '#7a0b21'],
                  'ES': ['#c60b1e', '#7a0712'], 'IT': ['#008c45', '#004d26'], 'NL': ['#ae1c28', '#21468b'],
                  'DK': ['#c8102e', '#6e0919'], 'KR': ['#0047a0', '#002657'], 'IL': ['#0038b8', '#001f66'],
                  'SE': ['#006aa7', '#003a5c'], 'BE': ['#2d2d2d', '#111111'], 'LT': ['#006a44', '#003a25'],
                  'CA': ['#d80621', '#7a0412'], 'MX': ['#006847', '#003a27'], 'TH': ['#2d2a4a', '#a51931']}           # ecrans supplementaires (un par marche), ecrits avec les autres
EU27 = {'AT', 'BE', 'BG', 'HR', 'CY', 'CZ', 'DK', 'EE', 'FI', 'FR', 'DE', 'GR', 'HU', 'IE', 'IT', 'LV', 'LT', 'LU',
        'MT', 'NL', 'PL', 'PT', 'RO', 'SK', 'SI', 'ES', 'SE'}
PRODUCERS = ['NO', 'CL', 'GB', 'FO', 'IS', 'CA', 'AU']
PRODUCER_LABEL = {'GB': 'Scotland (UK)'}
PRODUCER_SCREEN = {'NO': ('now_no', 'Norway · Now'), 'CL': ('now_cl', 'Chile · Now'), 'GB': ('now_gb', 'Scotland · Now'),
                   'FO': ('now_fo', 'Faroe Islands · Now'), 'CA': ('now_ca', 'Canada · Now')}
FORM_NAME = {0: 'fresh whole', 1: 'frozen whole', 2: 'fresh fillets', 3: 'frozen fillets', 5: 'smoked', 6: 'prepared',
             7: 'coho / Pacific, frozen whole', 8: 'Pacific salmon, fresh whole'}
NO_FORM = {0: 0, 1: 2, 2: 3, 3: 1}      # index produit SSB -> forme commune
MAIN_MARKETS = [('EU', 'European Union'), ('US', 'United States'), ('CN', 'China and Hong Kong'),
                ('BR', 'Brazil'), ('JP', 'Japan'), ('GB', 'United Kingdom'), ('KR', 'South Korea'), ('IL', 'Israel')]


def flag_of(iso):
    if iso == 'EU':
        return '🇪🇺'
    if iso == 'GB_SCOT':
        return '🏴󠁧󠁢󠁳󠁣󠁴󠁿'
    if len(iso) != 2 or not iso.isalpha():
        return '🌐'
    return ''.join(chr(0x1F1E6 + ord(c) - 65) for c in iso.upper())


def trade_records():
    """[(ym, origine, destination, forme, tonnes, k_eur)] pour tous les pays producteurs suivis."""
    N = load('national_trade.json')
    out = [(ym, o, d, int(f), t or 0, ke or 0) for ym, o, d, f, t, kl, ke in N['rows'] if o != 'NO']
    fx = N['meta']['fx'].get('NOK') or {}
    S = load('data.json')['ssb_exports']
    for ym, hs, iso, kg, nok in S['rows']:
        rate = fx.get(str(ym)) or fx.get(max(fx)) if fx else None
        out.append((ym, 'NO', iso, NO_FORM.get(hs, 0), (kg or 0) / 1000, (nok or 0) / 1000 / rate if rate else 0))
    names = {k: v['name'] for k, v in S['meta']['countries'].items()}
    names.update(COUNTRY)
    names.update({'US': 'United States', 'KR': 'South Korea', 'HK': 'Hong Kong', 'TW': 'Taiwan', 'BR': 'Brazil',
                  'IL': 'Israel', 'MX': 'Mexico', 'AE': 'United Arab Emirates', 'SG': 'Singapore', 'CO': 'Colombia',
                  'PE': 'Peru', 'AR': 'Argentina', 'EC': 'Ecuador', 'CA': 'Canada', 'OTHER': 'Other origins'})
    last = {}
    for ym, o, *_ in out:
        last[o] = max(last.get(o, 0), ym)
    return out, names, last


ISO3 = {'JPN': 'JP', 'BRA': 'BR', 'GBR': 'GB', 'CHE': 'CH', 'CZE': 'CZ', 'AUS': 'AU', 'IDN': 'ID', 'EST': 'EE',
        'KOR': 'KR', 'ISR': 'IL', 'THA': 'TH', 'CAN': 'CA', 'MEX': 'MX', 'PHL': 'PH', 'SGP': 'SG', 'TUR': 'TR'}
ISO3_TO_2 = {'NOR': 'NO', 'FRO': 'FO', 'GBR': 'GB', 'ISL': 'IS', 'USA': 'US', 'RUS': 'RU', 'CHL': 'CL', 'CAN': 'CA',
             'AUS': 'AU', 'CHN': 'CN', 'DNK': 'DK', 'SWE': 'SE', 'NLD': 'NL', 'POL': 'PL', 'DEU': 'DE', 'FRA': 'FR',
             'VNM': 'VN', 'THA': 'TH', 'NZL': 'NZ', 'JPN': 'JP', 'KOR': 'KR', 'TWN': 'TW', 'ESP': 'ES', 'ITA': 'IT'}
HS_FORM = {'030214': 0, '030313': 1, '030441': 2, '030481': 3, '030541': 5, '030312': 7, '030213': 8}
NAT_FORM = {0: 0, 1: 1, 2: 2, 3: 3, 5: 5, 6: 6}
COHO_FORMS = (7, 8)          # Pacific salmon (mostly coho): shown on their own lines, kept out of the totals


def _fx_month(cur, ym):
    """Unites de la devise pour 1 EUR, au mois donne (national_trade.json) ; DKK par l'arrimage."""
    if cur == 'EUR':
        return 1.0
    if cur == 'DKK':
        return EUR_DKK
    fx = load('national_trade.json')['meta']['fx'].get(cur) or {}
    if not fx:
        return None
    return fx.get(str(ym)) or fx[max(k for k in fx if int(k) <= ym)] if any(int(k) <= ym for k in fx) else None


def importer_records(key):
    """Donnees d'importation declarees par le pays importateur, toutes origines, si elles existent.
    Retourne (records [(ym, origine, cle, forme, tonnes, valeur)], dernier mois, unite de prix, source) ou None."""
    if key == 'US':
        U = load('us_imports.json')
        return ([(r_[0], r_[1], 'US', int(r_[2]), r_[3] or 0, r_[4] or 0) for r_ in U['rows']], U['meta']['last'], '$/kg',
                'US customs (Census Bureau), all origins; customs value before duty and freight')
    N = load('national_imports.json')
    cur = (N['meta'].get('currency') or {}).get(key)
    if key in ('FR', 'DK', 'GB', 'DE', 'BE', 'ES') and cur:
        recs = []
        for ym, rep, partner, prod, flow, t, kl in N['rows']:
            if rep != key or flow != 1 or prod not in NAT_FORM:
                continue
            rate = _fx_month(cur, ym)
            recs.append((ym, partner, key, NAT_FORM[prod], t or 0, (kl or 0) / rate if rate else 0))
        if recs:
            name = {'FR': 'French customs', 'DK': 'Statistics Denmark', 'GB': 'UK customs (HMRC)', 'DE': 'Destatis',
                    'BE': 'Belgian statistics', 'ES': 'Spanish customs'}[key]
            return recs, max(x[0] for x in recs), '€/kg', f'{name}, imports by country of origin, all origins; value converted to euros'
    W = load('world_imports.json')
    rep3 = next((k for k, v in ISO3.items() if v == key), None)
    if rep3:
        rows = [x for x in W['rows'] if x[1] == rep3 and x[2] in HS_FORM]
        if rows:
            recs = []
            byw = defaultdict(lambda: [0.0, 0.0])
            known = defaultdict(lambda: [0.0, 0.0])
            for ym, rep, hs, partner, kg, usd in rows:
                f = HS_FORM[hs]
                if partner == 'W':
                    byw[(ym, f)][0] += (kg or 0) / 1000
                    byw[(ym, f)][1] += (usd or 0) / 1000
                else:
                    recs.append((ym, ISO3_TO_2.get(partner, partner), key, f, (kg or 0) / 1000, (usd or 0) / 1000))
                    known[(ym, f)][0] += (kg or 0) / 1000
                    known[(ym, f)][1] += (usd or 0) / 1000
            for (ym, f), (t, v) in byw.items():          # le reste du monde = total - origines detaillees
                rt, rv = t - known[(ym, f)][0], v - known[(ym, f)][1]
                if rt > 0.5:
                    recs.append((ym, 'OTHER', key, f, rt, max(rv, 0)))
            return (recs, max(x[0] for x in rows), '$/kg',
                    'customs of the importing country (via UN Comtrade), all origins; value CIF (freight and insurance included)')
    return None


def us_census_records(value='eur'):
    """Importations americaines (douanes US, Census), toutes origines : [(ym, origine, 'US', forme, tonnes, valeur)].
    value='eur' : k EUR ; 'usd' : k USD (valeur en douane)."""
    U = load('us_imports.json')
    i = 5 if value == 'eur' else 4
    return [(row[0], row[1], 'US', int(row[2]), row[3] or 0, row[i] or 0) for row in U['rows']], U['meta']['last']


def chile_species_monthly():
    """Douanes chiliennes : {ym: {'atlantic': [t eq. poisson entier, t filets frais, k USD filets frais], 'coho': [...]}}."""
    C = load('chile_customs.json')
    out = {}
    for k, m in C['months'].items():
        sf = m.get('species_form', {})
        d = {}
        for sp, ref in (('atlantic', 'fresh fillets'), ('coho', 'frozen whole')):
            v = sum(x[0] * CL_WFE.get(key.split('|')[1], 0) for key, x in sf.items() if key.startswith(sp + '|'))
            t, u = sf.get(f'{sp}|{ref}', [0, 0])
            d[sp] = [v, t, u]
        out[int(k)] = d
    return out


def market_key(dest):
    if dest in EU27:
        return 'EU'
    if dest in ('CN', 'HK'):
        return 'CN'
    return dest


def _agg(recs, keyf, months):
    """{cle: [tonnes eq. poisson entier, tonnes produit fresh whole, k_eur fresh whole]} sur les mois donnes."""
    a = defaultdict(lambda: [0.0, 0.0, 0.0])
    ms = set(months)
    for ym, o, d, f, t, ke in recs:
        if ym in ms and f not in COHO_FORMS:
            x = a[keyf(ym, o, d, f)]
            x[0] += t * WFE.get(f, 1.0)
            if f == 0:
                x[1] += t
                x[2] += ke
    return a


def markets_view():
    recs, names, last = trade_records()
    core = ['NO', 'CL', 'GB', 'FO']
    M = min(last[o] for o in core)                         # dernier mois complet pour les grands producteurs
    counted = [o for o in PRODUCERS if last.get(o, 0) >= M]
    late = [o for o in PRODUCERS if o in last and last[o] < M]
    recs_m = [x for x in recs if x[1] in counted]
    y, mo = M // 100, M % 100
    L = M - 100
    ytd = [y * 100 + m for m in range(1, mo + 1)]
    ytd0 = [m - 100 for m in ytd]
    mon = ym_label(M)
    sy = f'Jan–{MONTHS[mo - 1]} {y}'
    pname = lambda o: PRODUCER_LABEL.get(o, names.get(o, o))

    # --- exportations par pays producteur
    by_o = _agg(recs, lambda ym, o, d, f: (ym, o), [M, L] + ytd + ytd0 + [late_m for o in late for late_m in (last[o], last[o] - 100)])
    cs = chile_species_monthly()        # Chili : douanes chiliennes, atlantique seul (le coho a sa propre ligne)
    for m_, d_ in cs.items():
        rate = _fx_month('USD', m_)
        at = d_['atlantic']
        by_o[(m_, 'CL')] = [at[0], at[1], at[2] / rate if rate else 0]
    def o_stats(o, m):
        cur, prev = by_o.get((m, o)), by_o.get((m - 100, o))
        v, v0 = (cur or [0])[0], (prev or [0])[0]
        p = cur[2] / cur[1] if cur and cur[1] > 5 else None
        p0 = prev[2] / prev[1] if prev and prev[1] > 5 else None
        return v, v0, p, p0
    tot = tot0 = 0
    exp_rows = []
    for o in PRODUCERS:
        if o not in last:
            continue
        m = M if o in counted else last[o]
        v, v0, p, p0 = o_stats(o, m)
        if o in counted:
            tot += v
            tot0 += v0
        scr = PRODUCER_SCREEN.get(o)
        sub = 'Atlantic only · price of fresh fillets' if o == 'CL' else 'Price of fresh whole'
        if o not in counted:
            sub += f' · {ym_label(m)} (latest published), not in the total'
        exp_rows.append({'label': pname(o), 'flag': flag_of('GB_SCOT' if o == 'GB' else o), 'code': 'SCO' if o == 'GB' else o,
                         'value': f'{fmt(v / 1000, 1)} kt', 'price': f'{fmt(p, 2)} €/kg' if p else None,
                         'price_change': pct(p, p0) if p and p0 else None,
                         'sub': sub, 'change': pct(v, v0), 'kt': v / 1000,
                         'screen': {'id': scr[0], 'title': scr[1], 'file': f'app/{scr[0]}.json'} if scr else None})
    exp_rows.sort(key=lambda x: -x['kt'])
    if M in cs and M - 100 in cs:
        c1, c0 = cs[M]['coho'], cs[M - 100]['coho']
        r1, r0 = _fx_month('USD', M), _fx_month('USD', M - 100)
        pc = c1[2] / c1[1] / r1 if c1[1] > 5 and r1 else None
        pc0 = c0[2] / c0[1] / r0 if c0[1] > 5 and r0 else None
        exp_rows.append({'label': 'Chile · coho', 'flag': flag_of('CL'), 'code': 'CL', 'value': f'{fmt(c1[0] / 1000, 1)} kt',
                         'price': f'{fmt(pc, 2)} €/kg' if pc else None, 'price_change': pct(pc, pc0) if pc and pc0 else None,
                         'sub': 'Pacific salmon, kept out of the total · price of frozen whole',
                         'change': pct(c1[0], c0[0]), 'kt': 0, 'screen': {'id': 'now_cl', 'title': 'Chile · Now', 'file': 'app/now_cl.json'}})
    ytd_v = sum(by_o.get((m, o), [0])[0] for m in ytd for o in counted)
    ytd_v0 = sum(by_o.get((m, o), [0])[0] for m in ytd0 for o in counted)

    # --- importations par marche (miroir)
    by_mk = _agg(recs_m, lambda ym, o, d, f: (ym, market_key(d)), [M, L] + ytd + ytd0)
    for d_, v_ in _agg(recs_m, lambda ym, o, d, f: (ym, d), [M, L] + ytd + ytd0).items():
        if d_[1] in EU27:                     # chaque pays de l'UE a aussi sa propre ligne
            by_mk[d_] = v_
    imp_src, suspect = {}, {}
    for key in ('US', 'JP', 'BR', 'GB', 'FR', 'DE', 'DK', 'ES', 'BE'):
        try:
            got = importer_records(key)
        except Exception:  # noqa: BLE001
            traceback.print_exc()
            got = None
        if not got or got[1] < M:
            continue
        recs_i, _, unit, src = got
        if unit == '$/kg':
            recs_e = [(ym, o, d, f, t, v / (_fx_month('USD', ym) or 1)) for ym, o, d, f, t, v in recs_i]
        else:
            recs_e = recs_i
        imp = _agg(recs_e, lambda ym, o, d, f, key=key: (ym, key), [M, L] + ytd + ytd0)
        # pic ou trou dans la serie de l'importateur (le mois, ou le meme mois un an plus tot, tres loin de ses voisins) :
        # on garde alors les chiffres des exportateurs
        around = [int(ym_shift(c, k)) for c in (M, L) for k in (-2, -1, 1, 2)]
        ser = _agg(recs_e, lambda ym, o, d, f: ym, [M, L, L - 100] + around)
        ok = lambda a, b: b <= 0 or 0.55 < a / b < 1.8
        bad = None
        for c in (M, L):
            nb = sorted(ser.get(int(ym_shift(c, k)), [0])[0] for k in (-2, -1, 1, 2) if int(ym_shift(c, k)) <= M)
            med = nb[len(nb) // 2] if nb else 0
            if not ok(ser.get(c, [0])[0], med):
                bad = c
        # le meme mois, trois annees de suite : celui d'il y a un an tres au-dessus ou au-dessous des deux autres
        lv, mv, pv = ser.get(L, [0])[0], ser.get(M, [0])[0], ser.get(L - 100, [0])[0]
        if mv and pv and not ok(lv, mv) and not ok(lv, pv):
            bad = L
        if bad or not imp.get((M, key)):
            suspect[key] = bad
            continue
        for k in [k for k in by_mk if k[1] == key]:
            del by_mk[k]
        by_mk.update(imp)
        imp_src[key] = got
    def mk_row(key, label, m=M):
        cur, prev = by_mk.get((m, key), [0, 0, 0]), by_mk.get((m - 100, key), [0, 0, 0])
        p = cur[2] / cur[1] if cur[1] > 5 else None
        p0 = prev[2] / prev[1] if prev[1] > 5 else None
        return cur[0], prev[0], p, p0
    def screen_for(key, label):
        return {'id': f'market_{key.lower()}', 'title': label, 'file': f'app/market_{key.lower()}.json'}
    imp_rows = []
    for key, label in MAIN_MARKETS:
        v, v0, p, p0 = mk_row(key, label)
        sub = ("Importer's customs" if key in imp_src else 'Declared by exporters') + ' · price of fresh whole'
        imp_rows.append({'label': label, 'flag': flag_of(key), 'code': key, 'value': f'{fmt(v / 1000, 1)} kt', 'sub': sub,
                         'price': f'{fmt(p, 2)} €/kg' if p else None, 'price_change': pct(p, p0) if p and p0 else None,
                         'change': pct(v, v0), 'kt': v / 1000, 'screen': screen_for(key, label)})
    imp_rows.sort(key=lambda x: -x['kt'])
    # tous les marches (pour choisir un pays)
    all_keys = sorted({k for (m, k) in by_mk if m == M}, key=lambda k: -by_mk[(M, k)][0])
    all_rows = []
    for key in all_keys:
        v, v0, p, p0 = mk_row(key, '')
        if v < 50:
            continue
        label = dict(MAIN_MARKETS).get(key) or names.get(key, key)
        all_rows.append({'label': label, 'flag': flag_of(key), 'code': key, 'value': f'{fmt(v / 1000, 1)} kt',
                         'price': f'{fmt(p, 2)} €/kg' if p else None, 'price_change': pct(p, p0) if p and p0 else None,
                         'sub': ("Importer's customs" if key in imp_src else 'Declared by exporters') + ' · price of fresh whole', 'change': pct(v, v0), 'kt': v / 1000, 'screen': screen_for(key, label)})

    # --- ecran de chaque marche
    for row in all_rows:
        key = row['screen']['id'].split('_', 1)[1].upper()
        try:
            if key in imp_src:
                recs_i, _, unit, src = imp_src[key]
                EXTRA_VIEWS[row['screen']['id']] = market_view(key, row['label'], recs_i, names, M, [], [], last,
                                                               unit=unit, src=src)
                continue
            EXTRA_VIEWS[row['screen']['id']] = market_view(key, row['label'], recs_m, names, M, counted, late, last)
        except Exception:  # noqa: BLE001
            traceback.print_exc()

    up = [x for x in exp_rows if (x['change'] or 0) > 1 and x['label'] and 'not in the total' not in (x['sub'] or '')]
    down = [x for x in exp_rows if (x['change'] or 0) < -1 and 'not in the total' not in (x['sub'] or '')]
    mup = [x for x in imp_rows if (x['change'] or 0) > 1]
    mdown = [x for x in imp_rows if (x['change'] or 0) < -1]
    lst = lambda xs: ', '.join(f"{x['label']} ({x['change']:+.0f} %)" for x in xs)
    story = [f"In {mon}, the main producing countries exported {fmt(tot / 1000, 0)} thousand tonnes of salmon "
             f"(whole-fish equivalent), {pct(tot, tot0):+.0f} % on a year earlier; {pct(ytd_v, ytd_v0):+.0f} % since January."]
    if up:
        story.append('Up: ' + lst(up) + '.')
    if down:
        story.append('Down: ' + lst(down) + '.')
    if mup or mdown:
        story.append('Markets: ' + '; '.join(p for p in ('more to ' + lst(mup) if mup else '', 'less to ' + lst(mdown) if mdown else '') if p) + '.')
    if late:
        story.append(', '.join(pname(o) for o in late) + ' not yet published for ' + mon + ': shown with its latest month, left out of the totals.')

    yy = [['a year earlier', LAST], ['this year', CUR]]
    head = {'label': f'Salmon exports of the main producing countries, {mon}, change in volume on a year earlier, %',
            'value': pct(tot, tot0), 'signed': True, 'change': None, 'cur': None, 'cur_label': None,
            'extras': [[f'Volume, {mon}', f'{fmt(tot / 1000, 0)} kt', f'vs {fmt(tot0 / 1000, 0)} kt, whole fish'],
                       [f'Volume, {sy}', spc(pct(ytd_v, ytd_v0)), f'{fmt(ytd_v / 1000, 0)} kt vs {fmt(ytd_v0 / 1000, 0)} kt'],
                       ['Countries counted', str(len(counted)), ', '.join(counted)]]}
    rankings = [{'title': f'Exports by producing country, {mon}', 'icon': 'arrow.up.forward.circle',
                 'note': 'Thousand tonnes, whole-fish equivalent (fillets ÷ 0.58, smoked ÷ 0.5). Change on the same month a year earlier. '
                         'Price: fresh whole salmon, € per kg, as declared at export. Chile: Atlantic salmon whole fish, but fillets '
                         'of all salmon species (coho included) in the market pages, because the international customs codes '
                         'do not separate them. Here, Chile comes from the Chilean customs: Atlantic salmon only, coho on its own line.',
                 'rows': exp_rows},
                {'title': f'Imports by market, {mon}', 'icon': 'arrow.down.forward.circle',
                 'note': "Where the importing country publishes its own customs figures for the month (" +
                         ', '.join(names.get(k, k) if k != 'US' else 'United States' for k in imp_src) +
                         "), they are used: all origins, as received. Elsewhere, what the producing countries above declare they "
                         "shipped there. The European Union as a whole stays on the exporters' figures: adding up its members' "
                         "imports would count twice the salmon resold from one EU country to another. Coho and other Pacific "
                         "salmon are left out of the volumes. "
                         + (''.join(f"{names.get(k, k)}: its own figures show an odd jump in {ym_label(b) if b else 'this month'} "
                                    "(most likely a gap or a correction in the statistics), so the exporters' figures are used. "
                                    for k, b in suspect.items()))
                         + "Tap a market for the detail.",
                 'rows': imp_rows},
                {'title': 'Choose a market', 'icon': 'magnifyingglass', 'collapsed': True, 'searchable': True,
                 'note': f'All markets above 50 tonnes in {mon}.', 'rows': all_rows}]
    for rk in rankings:
        for x in rk['rows']:
            x.pop('kt', None)
    months = [int(ym_shift(M, -i)) for i in range(11, -1, -1)]
    by_month = _agg(recs_m, lambda ym, o, d, f: ym, months + [m - 100 for m in months])
    sumo = lambda o, ms: sum(by_o.get((m_, o), [0])[0] for m_ in ms) / 1000
    summ = lambda k, ms: sum(by_mk.get((m_, k), [0])[0] for m_ in ms) / 1000
    exp_g = lambda ms: [{'label': pname(o), 'vals': [r(sumo(o, [x - 100 for x in ms]), 1), r(sumo(o, ms), 1)]} for o in counted]
    imp_g = lambda ms: [{'label': lab, 'vals': [r(summ(k, [x - 100 for x in ms]), 1), r(summ(k, ms), 1)]} for k, lab in MAIN_MARKETS]
    charts = [{'title': 'Exports by producing country vs a year earlier, thousand tonnes (whole fish)',
               'series': yy, 'groups': exp_g([M]), 'dec': 1,
               'periods': [{'label': mon, 'groups': exp_g([M])}, {'label': sy, 'groups': exp_g(ytd)}]},
              {'title': 'Imports by market vs a year earlier, thousand tonnes (whole fish)',
               'series': yy, 'groups': imp_g([M]), 'dec': 1,
               'periods': [{'label': mon, 'groups': imp_g([M])}, {'label': sy, 'groups': imp_g(ytd)}]},
              {'title': 'Exports of the main producing countries by month, thousand tonnes (whole fish), vs a year earlier',
               'series': yy, 'groups': [{'label': ym_label(m), 'vals': [r(by_month.get(m - 100, [0])[0] / 1000, 0), r(by_month.get(m, [0])[0] / 1000, 0)]}
                                        for m in months], 'dec': 0}]
    v = view('markets', 'Markets · World trade', 'production.html', TODAY, f'exports to {mon}', 'every month, with each customs release',
             head, summary=story, charts=charts, rankings=rankings,
             method='Exports declared by the producing countries: Norway (SSB), Chile (customs via UN Comtrade), United Kingdom (HMRC; '
                    'farmed salmon is Scottish), Faroe Islands (Hagstova), Iceland (Statistics Iceland), Canada and Australia '
                    '(UN Comtrade). Imports by market are the same figures read by destination, not the customs of the importing '
                    'country. Volumes in whole-fish equivalent; prices in euros per kg of fresh whole salmon (Norwegian kroner '
                    'converted at the monthly rate). Coho and trout are not included.',
             intro='Where the world\'s farmed salmon went last month: how much each producing country exported, and which markets '
                   'bought more or less than a year earlier. Tap a country or a market for the detail.')
    v['details'] = {'hero': charts[2:3] + charts[:1]}
    return v


FORM_ICON = {0: 'p:fresh_whole', 1: 'p:frozen_whole', 2: 'p:fresh_fillet', 3: 'p:frozen_fillet', 5: 'p:smoked',
             6: 'p:prepared', 7: 'p:coho_frozen', 8: 'p:coho'}


def _light(hex_):
    """Version tres claire d'une couleur (pour "un an plus tot")."""
    h = hex_.lstrip('#')
    rr, gg, bb = (int(h[i:i + 2], 16) for i in (0, 2, 4))
    mix = lambda c: int(c + (255 - c) * 0.72)
    return f'#{mix(rr):02x}{mix(gg):02x}{mix(bb):02x}'


def market_view(key, label, recs, names, M, counted, late, last, unit='€/kg', src=None):
    census = src is not None
    """Detail d'un marche : par pays d'origine et par produit, volume et prix, sur le mois et depuis janvier."""
    inmk = (lambda d: d in EU27) if key == 'EU' else (lambda d: d in ('CN', 'HK')) if key == 'CN' else (lambda d: d == key)
    R = [x for x in recs if inmk(x[2])]
    y, mo = M // 100, M % 100
    mon = ym_label(M)
    ytd = [y * 100 + m for m in range(1, mo + 1)]
    pname = lambda o: PRODUCER_LABEL.get(o, names.get(o, o))
    a = defaultdict(lambda: [0.0, 0.0])           # (ym, origine, forme) -> [tonnes produit, k_eur]
    w = defaultdict(float)                        # (ym, origine) -> tonnes eq. poisson entier
    wd = defaultdict(float)                       # (ym, destination) -> idem (UE)
    for ym, o, d, f, t, ke in R:
        a[(ym, o, f)][0] += t
        a[(ym, o, f)][1] += ke
        if f in COHO_FORMS:
            continue
        w[(ym, o)] += t * WFE.get(f, 1.0)
        wd[(ym, d)] += t * WFE.get(f, 1.0)
    tot = sum(v for (m, o), v in w.items() if m == M)
    tot0 = sum(v for (m, o), v in w.items() if m == M - 100)
    ty = sum(v for (m, o), v in w.items() if m in ytd)
    ty0 = sum(v for (m, o), v in w.items() if m - 100 in ytd and m < M - 100 + 1 and m // 100 == y - 1)
    def fw_price(ms):
        t = sum(v[0] for (m, o, f), v in a.items() if m in ms and f == 0)
        e = sum(v[1] for (m, o, f), v in a.items() if m in ms and f == 0)
        return e / t if t > 5 else None
    p, p0 = fw_price({M}), fw_price({M - 100})
    origins = sorted({o for (m, o) in w if m in (M, M - 100)}, key=lambda o: -w.get((M, o), 0))
    tiles = []
    months12 = [int(ym_shift(M, -i)) for i in range(11, -1, -1)]
    yy_ = [['a year earlier', LAST], ['this year', CUR]]
    orig_rows = []
    for o in [o for o in origins if w.get((M, o), 0) >= 50]:
        v, v0 = w.get((M, o), 0), w.get((M - 100, o), 0)
        forms = {f: tv for (m, oo, f), tv in a.items() if m == M and oo == o and f not in COHO_FORMS}
        mf = max(forms, key=lambda f: forms[f][0]) if forms else 0
        pr = lambda m, f=mf: (a[(m, o, f)][1] / a[(m, o, f)][0]) if (m, o, f) in a and a[(m, o, f)][0] > 0.5 else None
        pp, pp0 = pr(M), pr(M - 100)
        nm = pname(o)
        tot_o = sum(tv[0] for tv in forms.values())
        parts = []
        for f in sorted(forms, key=lambda f: -forms[f][0]):
            t, ke = forms[f]
            if t < 20:
                continue
            t0_, ke0_ = a.get((M - 100, o, f), [0, 0])
            q, q0 = ke / t if t > 0.5 else None, ke0_ / t0_ if t0_ > 0.5 else None
            parts.append({'label': FORM_NAME.get(f, '?').capitalize(), 'icon': FORM_ICON.get(f),
                          'value': f'{fmt(t / 1000, 1)} kt', 'change': pct(t, t0_) if t0_ > 0.5 else None,
                          'price': f'{fmt(q, 2)} {unit}' if q else None, 'price_change': pct(q, q0) if q and q0 else None})
        orig_rows.append({'label': nm, 'code': 'SCO' if o == 'GB' else o, 'value': f'{fmt(v / 1000, 1)} kt',
                          'change': pct(v, v0) if v0 else None,
                          'price': None if parts else (f'{fmt(pp, 2)} {unit}' if pp else None),
                          'price_change': None if parts else (pct(pp, pp0) if pp and pp0 else None),
                          'parts': parts,
                          'sub': ('Whole fish equivalent, all products' if parts else f'Price of {FORM_NAME.get(mf, "")}')
                                 + ('' if v0 else ' · new on a year earlier'),
                          'charts': [{'title': f'{label}: imports from {nm} by month, thousand tonnes (whole fish), vs a year earlier',
                                      'series': yy_, 'dec': 1,
                                      'groups': [{'label': ym_label(m), 'vals': [r(w.get((m - 100, o), 0) / 1000, 1), r(w.get((m, o), 0) / 1000, 1)]}
                                                 for m in months12]},
                                     {'title': f'{label}: price of {FORM_NAME.get(mf, "")} from {nm} by month, {unit}, vs a year earlier',
                                      'series': yy_, 'dec': 2,
                                      'groups': [{'label': ym_label(m), 'vals': [r(pr(m - 100), 2), r(pr(m), 2)]} for m in months12]}]})
    rows = []
    for (m, o, f), (t, ke) in sorted(a.items(), key=lambda kv: -kv[1][0]):
        if m != M or t < 1:
            continue
        t0, ke0 = a.get((M - 100, o, f), [0, 0])
        pp = ke / t if t > 0.5 else None
        pp0 = ke0 / t0 if t0 > 0.5 else None
        rows.append([f'{pname(o)}', FORM_NAME.get(f, '?'), fmt(t, 0), (spc(pct(t, t0)) if t0 > 0.5 else 'new'),
                     fmt(pp, 2), (spc(pct(pp, pp0)) if pp and pp0 else '–')])
    sections = [{'title': f'By origin and product, {mon}',
                 'cols': ['Origin', 'Product', 'Tonnes', 'vs a year', unit, 'vs a year'],
                 'rows': rows[:30],
                 'note': (f'Tonnes of product (not whole-fish equivalent). Price: declared value divided by the tonnes, in {unit}. '
                          + ('Atlantic salmon only, except smoked (all species). ' if key == 'US' else
                             'Fillets and smoked can include Pacific salmon: the customs codes do not separate the species. ')
                          + f'Source: {src}.' if census else
                          'Tonnes of product (not whole-fish equivalent). Price: value declared at export divided by the tonnes, '
                          'in euros per kg. A price change can also come from a different mix of sizes and buyers. Chilean fillets '
                          'include coho: the international customs codes do not separate the species.')}]
    if key == 'EU':
        ds = sorted({d for (m, d) in wd if m == M}, key=lambda d: -wd.get((M, d), 0))
        sections.append({'title': f'By EU country, {mon}', 'cols': ['Country', 'kt (whole fish)', 'vs a year'],
                         'rows': [[f'{flag_of(d)} {names.get(d, d)}', fmt(wd[(M, d)] / 1000, 1),
                                   spc(pct(wd[(M, d)], wd.get((M - 100, d), 0))) if wd.get((M - 100, d)) else 'new']
                                  for d in ds if wd[(M, d)] >= 50][:20], 'note': None})
    months = [int(ym_shift(M, -i)) for i in range(11, -1, -1)]
    yy = [['a year earlier', LAST], ['this year', CUR]]
    charts = [{'title': f'{label}: imports by origin, {mon} vs a year earlier, thousand tonnes (whole fish)', 'series': yy,
               'groups': [{'label': pname(o), 'vals': [r(w.get((M - 100, o), 0) / 1000, 1), r(w.get((M, o), 0) / 1000, 1)]} for o in origins[:8]],
               'dec': 1},
              {'title': f'{label}: imports by month, thousand tonnes (whole fish), vs a year earlier', 'series': yy,
               'groups': [{'label': ym_label(m), 'vals': [r(sum(v for (mm, o), v in w.items() if mm == m - 100) / 1000, 1),
                                                          r(sum(v for (mm, o), v in w.items() if mm == m) / 1000, 1)]} for m in months],
               'dec': 1}]
    fx_m = defaultdict(lambda: [0.0, 0.0])
    for (m, o, f), (t, ke) in a.items():
        if f == 0:
            fx_m[m][0] += t
            fx_m[m][1] += ke
    charts.append({'title': f'{label}: price of fresh whole salmon by month, {unit}, vs a year earlier', 'series': yy,
                   'groups': [{'label': ym_label(m), 'vals': [r(fx_m[m - 100][1] / fx_m[m - 100][0], 2) if fx_m[m - 100][0] > 5 else None,
                                                              r(fx_m[m][1] / fx_m[m][0], 2) if fx_m[m][0] > 5 else None]} for m in months],
                   'dec': 2})
    sents = [f'In {mon}, {label} ' + ('imported' if census else 'received') + f' {fmt(tot / 1000, 1)} thousand tonnes of salmon (whole-fish equivalent) '
             + ("from all origins, by its own customs figures" if census else 'from the main producing countries')
             + (f', {spc(pct(tot, tot0))} on a year earlier.' if tot0 else '.')]
    coho = sum(t for (m, o, f), (t, ke) in a.items() if m == M and f in COHO_FORMS)
    coho0 = sum(t for (m, o, f), (t, ke) in a.items() if m == M - 100 and f in COHO_FORMS)
    if coho >= 1:
        sents.append(f'Coho and other Pacific salmon, counted apart: {fmt(coho, 0)} tonnes'
                     + (f' ({spc(pct(coho, coho0))} on a year earlier).' if coho0 > 0.5 else '.'))
        ck = sum(ke for (m, o, f), (t, ke) in a.items() if m == M and f in COHO_FORMS)
        ck0 = sum(ke for (m, o, f), (t, ke) in a.items() if m == M - 100 and f in COHO_FORMS)
        cp, cp0 = ck / coho if coho > 0.5 else None, ck0 / coho0 if coho0 > 0.5 else None
        orig_rows.append({'label': 'Coho and other Pacific salmon', 'code': None, 'value': f'{fmt(coho / 1000, 1)} kt',
                          'change': pct(coho, coho0) if coho0 > 0.5 else None, 'price': f'{fmt(cp, 2)} {unit}' if cp else None,
                          'price_change': pct(cp, cp0) if cp and cp0 else None,
                          'sub': 'All origins, kept out of the total (product weight)'})
    if origins:
        sents.append('Main origins: ' + ', '.join(f'{pname(o)} {fmt(w.get((M, o), 0) / 1000, 1)} kt' for o in origins[:3]) + '.')
    if late:
        sents.append(', '.join(pname(o) for o in late) + f' has not yet published {mon}: not included.')
    ty0 = sum(v for (m, o), v in w.items() if m in [x - 100 for x in ytd])
    head = {'label': (f'{label}: salmon imports, all origins (its own customs), {mon}, change in volume on a year earlier, %' if census
                      else f'{label}: salmon imports from the main producers, {mon}, change in volume on a year earlier, %'),
            'value': pct(tot, tot0), 'signed': True, 'change': None, 'cur': None, 'cur_label': None,
            'extras': [[f'Volume, {mon}', f'{fmt(tot / 1000, 1)} kt', 'whole fish'],
                       [f'Jan–{MONTHS[mo - 1]} {y}', spc(pct(ty, ty0)) if ty0 else '–', f'{fmt(ty / 1000, 0)} kt vs {fmt(ty0 / 1000, 0)} kt'],
                       ['Fresh whole price', spc(pct(p, p0)) if p and p0 else '–', f'{fmt(p, 2)} {unit}' if p else '']]}
    by_o_g = lambda ms: [{'label': pname(o), 'vals': [r(sum(w.get((m_ - 100, o), 0) for m_ in ms) / 1000, 1),
                                                       r(sum(w.get((m_, o), 0) for m_ in ms) / 1000, 1)]} for o in origins[:8]]
    charts[0]['title'] = f'{label}: imports by origin vs a year earlier, thousand tonnes (whole fish)'
    charts[0]['periods'] = [{'label': mon, 'groups': by_o_g([M])}, {'label': f'Jan–{MONTHS[mo - 1]} {y}', 'groups': by_o_g(ytd)}]
    rankings = [{'title': f'By origin, {mon}', 'icon': 'arrow.down.forward.circle', 'rows': orig_rows,
                 'note': 'Volume in thousand tonnes, whole-fish equivalent, and change on the same month a year earlier. '
                         f'Price of the main product from each origin, in {unit}, and its change. Tap a line for its monthly charts.'}]
    base = f'market_{key.lower()}'
    method = (f'Imports declared by {label} itself: {src}. Volumes in whole-fish equivalent (fillets ÷ 0.58, '
              'smoked ÷ 0.5); coho and other Pacific salmon counted apart, not in the totals. '
              'Figures can differ from what the producing countries declare (timing, transit through another country, '
              'value with or without freight).' if census else
              'Mirror statistics: what Norway, Chile, the United Kingdom, the Faroe Islands, Iceland, Canada and Australia '
              'declare they exported to this market. Not the customs of the importing country; re-exports and other '
              'origins are not counted.')
    look = {'colors': COUNTRY_COLORS.get(key, ['#1f9a6d', '#0a4a37']), 'mark': key}
    subpages = [{'id': base, 'title': 'Overview', 'icon': 'chart.pie.fill', 'file': f'app/{base}.json'},
                {'id': base + '_origins', 'title': 'By origin', 'icon': 'globe.europe.africa.fill', 'file': f'app/{base}_origins.json'},
                {'id': base + '_products', 'title': 'By product', 'icon': 'shippingbox.fill', 'file': f'app/{base}_products.json'}]
    data_to = f'imports to {mon}' if census else f'exports to {mon}'
    common = dict(look=look, method=method, subpages=subpages)

    # --- par produit
    prods = defaultdict(lambda: [0.0, 0.0])
    for (m, o, f), (t, ke) in a.items():
        prods[(m, f)][0] += t
        prods[(m, f)][1] += ke
    pforms = sorted({f for (m, f) in prods if m == M and prods[(m, f)][0] >= 1}, key=lambda f: -prods[(M, f)][0])
    def pprice(m, f):
        t, ke = prods.get((m, f), [0, 0])
        return ke / t if t > 0.5 else None
    prod_rows = []
    for f in pforms:
        t, t0 = prods[(M, f)][0], prods.get((M - 100, f), [0, 0])[0]
        pp, pp0 = pprice(M, f), pprice(M - 100, f)
        oo = sorted({o for (m, o, ff) in a if m == M and ff == f}, key=lambda o: -a[(M, o, f)][0])
        parts = []
        for o in oo[:5]:
            ot, ok_ = a[(M, o, f)]
            if ot < 20:
                continue
            ot0, ok0 = a.get((M - 100, o, f), [0, 0])
            q, q0 = ok_ / ot if ot > 0.5 else None, ok0 / ot0 if ot0 > 0.5 else None
            parts.append({'label': pname(o), 'code': 'SCO' if o == 'GB' else (o if o != 'OTHER' else None),
                          'value': f'{fmt(ot / 1000, 1)} kt', 'change': pct(ot, ot0) if ot0 > 0.5 else None,
                          'price': f'{fmt(q, 2)} {unit}' if q else None, 'price_change': pct(q, q0) if q and q0 else None})
        by_po = lambda ms, f=f, oo=oo: [{'label': pname(o), 'vals': [r(sum(a.get((m_ - 100, o, f), [0, 0])[0] for m_ in ms), 0),
                                                                     r(sum(a.get((m_, o, f), [0, 0])[0] for m_ in ms), 0)]} for o in oo[:6]]
        prod_rows.append({'label': FORM_NAME.get(f, '?').capitalize(), 'code': None, 'icon': FORM_ICON.get(f),
                          'value': f'{fmt(t / 1000, 1)} kt', 'change': pct(t, t0) if t0 > 0.5 else None,
                          'price': f'{fmt(pp, 2)} {unit}' if pp else None, 'price_change': pct(pp, pp0) if pp and pp0 else None,
                          'sub': ('Kept out of the total · ' if f in COHO_FORMS else '') + 'Tonnes of product, by origin:',
                          'parts': parts,
                          'charts': [{'title': f'{label}: {FORM_NAME.get(f, "")} by origin vs a year earlier, tonnes of product',
                                      'series': yy_, 'dec': 0, 'groups': by_po([M]),
                                      'periods': [{'label': mon, 'groups': by_po([M])},
                                                  {'label': f'Jan–{MONTHS[mo - 1]} {y}', 'groups': by_po(ytd)}]},{'title': f'{label}: {FORM_NAME.get(f, "")} imported by month, tonnes of product, vs a year earlier',
                                      'series': yy_, 'dec': 0,
                                      'groups': [{'label': ym_label(m), 'vals': [r(prods.get((m - 100, f), [0, 0])[0], 0), r(prods.get((m, f), [0, 0])[0], 0)]}
                                                 for m in months12]},
                                     {'title': f'{label}: price of {FORM_NAME.get(f, "")} by month, {unit}, vs a year earlier',
                                      'series': yy_, 'dec': 2,
                                      'groups': [{'label': ym_label(m), 'vals': [r(pprice(m - 100, f), 2), r(pprice(m, f), 2)]} for m in months12]}]})
    by_p_g = lambda ms: [{'label': FORM_NAME.get(f, '?'), 'vals': [r(sum(prods.get((m_ - 100, f), [0, 0])[0] for m_ in ms) / 1000, 1),
                                                                  r(sum(prods.get((m_, f), [0, 0])[0] for m_ in ms) / 1000, 1)]} for f in pforms]
    prod_chart = {'title': f'{label}: imports by product vs a year earlier, thousand tonnes of product', 'series': yy, 'dec': 1,
                  'groups': by_p_g([M]),
                  'periods': [{'label': mon, 'groups': by_p_g([M])}, {'label': f'Jan–{MONTHS[mo - 1]} {y}', 'groups': by_p_g(ytd)}]}
    big = prod_rows[0] if prod_rows else None
    prod_sents = []
    if big:
        prod_sents.append(f"{big['label']} is the main product: {big['value']} in {mon}"
                          + (f" ({spc(big['change'])} on a year earlier)" if big['change'] is not None else '')
                          + (f", at {big['price']} ({spc(big['price_change'])})." if big['price'] and big['price_change'] is not None else '.'))
        movers = sorted([x for x in prod_rows[1:] if x['change'] is not None], key=lambda x: -abs(x['change']))[:2]
        if movers:
            prod_sents.append('Biggest moves: ' + ', '.join(f"{x['label'].lower()} {spc(x['change'])} in volume"
                                                             + (f", {spc(x['price_change'])} in price" if x['price_change'] is not None else '')
                                                             for x in movers) + '.')

    # --- par origine
    orig_sents = []
    up = [x for x in orig_rows if x.get('code') and (x['change'] or 0) > 5]
    dn = [x for x in orig_rows if x.get('code') and (x['change'] or 0) < -5]
    if orig_rows:
        orig_sents.append('Main origins: ' + ', '.join(f"{x['label']} {x['value']}" for x in orig_rows[:3]) + f' in {mon}.')
    if up or dn:
        orig_sents.append(' '.join(p_ for p_ in (
            ('More from ' + ', '.join(f"{x['label']} ({spc(x['change'])})" for x in up[:3]) + '.') if up else '',
            ('Less from ' + ', '.join(f"{x['label']} ({spc(x['change'])})" for x in dn[:3]) + '.') if dn else '') if p_))

    rankings_o = [{'title': f'By origin, {mon}', 'icon': 'globe.europe.africa.fill', 'rows': orig_rows,
                   'note': 'Volume in thousand tonnes, whole-fish equivalent, and change on the same month a year earlier. '
                           f'Price of the main product from each origin, in {unit}, and its change. Tap a line for its monthly charts.'}]
    rankings_p = [{'title': f'By product, {mon}', 'icon': 'shippingbox.fill', 'rows': prod_rows,
                   'note': f'Tonnes of product (not whole-fish equivalent) and price in {unit}, with their change on the same '
                           'month a year earlier. Under each product, its main origins. Tap a line for its monthly charts.'}]
    v = view(base, f'Markets · {label}', 'production.html', TODAY, data_to, 'every month',
             head, summary=[sents[0]] + [x for x in sents if x.startswith('Main origins')] + prod_sents[:1]
             + [x for x in sents[1:] if not x.startswith('Main origins')], charts=charts[1:3], **common)
    v['details'] = {'hero': charts[1:3]}
    vo = view(base + '_origins', f'Markets · {label} · By origin', 'production.html', TODAY, data_to, 'every month',
              head, summary=orig_sents or sents[:1], rankings=rankings_o, charts=charts[:1], **common)
    vo['details'] = {'hero': charts[:1]}
    vp = view(base + '_products', f'Markets · {label} · By product', 'production.html', TODAY, data_to, 'every month',
              head, summary=prod_sents or sents[:1], rankings=rankings_p, charts=[prod_chart], **common)
    vp['details'] = {'hero': [prod_chart]}
    c1 = look['colors'][0]
    for vv in (v, vo, vp):
        for ch in vv.get('charts', []) + [c for rk in vv.get('rankings', []) for row in rk['rows'] for c in row.get('charts') or []]:
            if len(ch.get('series', [])) == 2:
                ch['series'] = [[ch['series'][0][0], _light(c1)], [ch['series'][1][0], c1]]
            for g in ch.get('groups', []):
                g['label'] = g['label'][:1].upper() + g['label'][1:]
            for pr in ch.get('periods', []):
                for g in pr['groups']:
                    g['label'] = g['label'][:1].upper() + g['label'][1:]
    EXTRA_VIEWS[base + '_origins'] = vo
    EXTRA_VIEWS[base + '_products'] = vp
    return v


# ---------------------------------------------------------------- Biologie : tous les bassins cote a cote
# Mortalite, poux, maladies et algues, temperature de la mer. Chaque chiffre garde son unite et sa periode ;
# les bassins ne mesurent pas tous la meme chose (en nombre de poissons, en tonnes...), c'est dit ligne par ligne.

BIO_SCREEN = {'NO': ('no_health', 'Norway · Fish health'), 'GB': ('gb_mortality', 'Scotland · Mortality')}


def _row(label, code, value, change, sub, parts=None, charts=None, screen=None, bad=True):
    return {'label': label, 'code': code, 'value': value, 'change': change, 'sub': sub, 'parts': parts or [],
            'charts': charts, 'screen': screen}


def _yy_chart(title, labels, prev, cur, dec=2):
    return {'title': title, 'series': [['a year earlier', LAST], ['this year', CUR]], 'dec': dec,
            'groups': [{'label': l, 'vals': [r(a, dec), r(b, dec)]} for l, a, b in zip(labels, prev, cur)]}


def bio_mortality_rows():
    rows, sents = [], []
    # Norvege : morts / poissons en mer, par mois (registre de la biomasse)
    D = load('data.json')
    agg = defaultdict(lambda: [0.0, 0.0])
    for x in D['records']:
        if 1 <= x['po'] <= 13:
            agg[x['year'] * 100 + x['month']][0] += x.get('dodfisk_stk') or 0
            agg[x['year'] * 100 + x['month']][1] += x.get('behfisk_stk') or 0
    no = {m: v[0] / v[1] * 100 for m, v in agg.items() if v[1]}
    def add(label, code, series, unit_sub, screen=None, dec=2):
        last = max(series)
        v, v0 = series[last], series.get(last - 100)
        months = [int(ym_shift(last, -i)) for i in range(11, -1, -1)]
        ch = _yy_chart(f'{label}: fish that died each month, last 12 months vs a year earlier, %',
                       [ym_label(m) for m in months], [series.get(m - 100) for m in months], [series.get(m) for m in months], dec)
        rows.append(_row(label, code, f'{fmt(v, 2)} %', pct(v, v0) if v0 else None,
                         f'{ym_label(last)} · {unit_sub}' + (f' · {fmt(v0, 2)} % a year earlier' if v0 else ''),
                         charts=[ch], screen=screen))
        return v, v0, last
    v, v0, last = add('Norway', 'NO', no, 'share of the fish in the sea that died in the month',
                      {'id': 'no_health', 'title': 'Norway · Fish health', 'file': 'app/no_health.json'})
    try:
        S = load('scotland_mortality.json')
        gb = {int(k): x for k, x in S['industry'].items() if x is not None}
        add('Scotland', 'SCO', gb, 'share of the fish on farm that died in the month',
            {'id': 'gb_mortality', 'title': 'Scotland · Mortality', 'file': 'app/gb_mortality.json'})
    except Exception:  # noqa: BLE001
        traceback.print_exc()
    try:
        B = load('canada_bc.json')
        bc = {x['k']: x['mort'] for x in B['months'] if x.get('mort') is not None}
        add('Canada · British Columbia', 'CA', bc, 'share of the fish on farm that died in the month (DFO)')
    except Exception:  # noqa: BLE001
        traceback.print_exc()
    try:
        I = load('iceland_mast.json')
        isl = {int(x['m'].replace('-', '')): x['mortality_t'] / x['biomass_t'] * 100 for x in I['national']
               if x.get('biomass_t') and x.get('mortality_t') is not None}
        add('Iceland', 'IS', isl, 'dead fish in tonnes, as a share of the biomass in the sea (MAST)')
    except Exception:  # noqa: BLE001
        traceback.print_exc()
    try:
        A = load('australia.json')
        au = {x['m']: x['total'] for x in A['mortality'] if x.get('total') is not None}
        last = max(au)
        v_, v0_ = au[last], au.get(last - 100)
        months = [int(ym_shift(last, -i)) for i in range(11, -1, -1)]
        rows.append(_row('Tasmania', 'AU', f'{fmt(v_, 0)} t', pct(v_, v0_) if v0_ else None,
                         f'{ym_label(last)} · tonnes of dead fish disposed of (EPA), no share published'
                         + (f' · {fmt(v0_, 0)} t a year earlier' if v0_ else ''),
                         charts=[_yy_chart('Tasmania: dead fish disposed of each month, tonnes, vs a year earlier',
                                           [ym_label(m) for m in months], [au.get(m - 100) for m in months],
                                           [au.get(m) for m in months], 0)]))
    except Exception:  # noqa: BLE001
        traceback.print_exc()
    worse = [x['label'] for x in rows if (x['change'] or 0) > 10]
    better = [x['label'] for x in rows if (x['change'] or 0) < -10]
    if worse:
        sents.append('Higher mortality than a year earlier: ' + ', '.join(worse) + '.')
    if better:
        sents.append('Lower mortality than a year earlier: ' + ', '.join(better) + '.')
    return rows, sents


def bio_lice_rows():
    rows, sents = [], []
    D = load('data.json')
    W = D['bw_weekly']['rows']
    by = defaultdict(lambda: [0.0, 0, 0, defaultdict(int), defaultdict(int)])
    for x in W:
        k = x['y'] * 100 + x['w']
        a = by[k]
        if x.get('lice') is not None and x.get('nl'):
            a[0] += x['lice'] * x['nl']
            a[1] += x['nl']
        a[2] += x.get('ov') or 0
        for t, n in (x.get('trt') or {}).items():
            a[3][t] += n
        for d, n in (x.get('dis') or {}).items():
            a[4][d] += n
    last = max(k for k, a in by.items() if a[1])
    lice = lambda k: by[k][0] / by[k][1] if by.get(k) and by[k][1] else None
    v, v0 = lice(last), lice(last - 100)
    wk = last % 100
    weeks = [k for k in sorted(by) if by[k][1]][-12:]
    trt4 = lambda ks, t: sum(by[k][3].get(t, 0) for k in ks if k in by)
    l4 = weeks[-4:]
    p4 = [k - 100 for k in l4]
    parts = []
    for t, lab in (('MEDIKAMENTELL', 'Treatments with medicine'), ('IKKE_MEDIKAMENTELL', 'Treatments without medicine'),
                   ('RENSEFISK', 'Cleaner fish put out')):
        a_, b_ = trt4(l4, t), trt4(p4, t)
        parts.append({'label': f'{lab}, last 4 weeks', 'icon': None, 'value': str(a_), 'change': pct(a_, b_) if b_ else None})
    rows.append(_row('Norway', 'NO', f'{fmt(v, 2)} lice/fish', pct(v, v0) if v0 else None,
                     f'Week {wk}: adult female lice per fish, average of the farms (BarentsWatch)'
                     + (f' · {fmt(v0, 2)} a year earlier' if v0 else '') + f' · {by[last][2]} farms over the limit',
                     parts=parts,
                     charts=[_yy_chart('Norway: adult female lice per fish, by week, vs a year earlier',
                                       [f'W{k % 100}' for k in weeks], [lice(k - 100) for k in weeks], [lice(k) for k in weeks])],
                     screen={'id': 'no_health', 'title': 'Norway · Fish health', 'file': 'app/no_health.json'}))
    try:
        F = load('faroe_hfs.json')
        LW, LY = F['meta']['LW'], F['meta']['LY']
        rowsw = {x['w']: x for x in F['lice']}
        cur, prev = rowsw.get(LW, {}).get(str(LY), {}), rowsw.get(LW, {}).get(str(LY - 1), {})
        ws = [w for w in sorted(rowsw) if w <= LW][-12:]
        rows.append(_row('Faroe Islands', 'FO', f"{fmt(cur.get('m'), 2)} lice/fish", pct(cur.get('m'), prev.get('m')) if prev.get('m') else None,
                         f"Week {LW}: adult female lice per fish, average of the farms (Food and veterinary agency)"
                         + (f" · {fmt(prev.get('m'), 2)} a year earlier" if prev.get('m') else '')
                         + (f" · {cur.get('hi')} % of the farms above the limit" if cur.get('hi') is not None else ''),
                         charts=[_yy_chart('Faroe Islands: adult female lice per fish, by week, vs a year earlier',
                                           [f'W{w}' for w in ws], [rowsw[w].get(str(LY - 1), {}).get('m') for w in ws],
                                           [rowsw[w].get(str(LY), {}).get('m') for w in ws])]))
    except Exception:  # noqa: BLE001
        traceback.print_exc()
    try:
        I = load('iceland_mast.json')
        L_ = (I.get('lice') or {}).get('LiceCount_InPeriod.FemaleLiceCountPerFish') or {}
        N_ = (I.get('lice') or {}).get('LiceCount_InPeriod.FemaleLiceCountPerFish · sites') or {}
        if L_:
            lm = max(L_)
            ly = f'{int(lm[:4]) - 1}{lm[4:]}'
            months = [ym_shift(lm.replace('-', ''), -i) for i in range(11, -1, -1)]
            key = lambda k: f'{k[:4]}-{k[4:]}'
            v_, v0_ = L_.get(lm), L_.get(ly)
            # far fewer farms counted than a year earlier: the change would mislead, so none is given
            comparable = N_.get(lm, 0) >= 0.5 * N_.get(ly, 0)
            rows.append(_row('Iceland', 'IS', f'{fmt(v_, 2)} lice/fish', pct(v_, v0_) if v0_ and comparable else None,
                             f"{ym_label(lm.replace('-', ''))}: adult female lice per fish, average of the {N_.get(lm, '?')} farms "
                             f"that reported (MAST)" + (f' · {fmt(v0_, 2)} a year earlier, {N_.get(ly, "?")} farms' if v0_ is not None else '')
                             + ('' if comparable else ' · too few farms reported to compare'),
                             charts=[_yy_chart('Iceland: adult female lice per fish, by month, vs a year earlier',
                                               [ym_label(m) for m in months],
                                               [L_.get(key(ym_shift(m, -12))) for m in months], [L_.get(key(m)) for m in months])]))
    except Exception:  # noqa: BLE001
        traceback.print_exc()
    try:
        C = load('chile_caligus.json')
        vers = C['versions']
        n = vers[-1]['rows']
        nprev = vers[-2]['rows'] if len(vers) > 1 else None
        dv = vers[-1]['version']
        rows.append(_row('Chile', 'CL', f'{n} farms', pct(n, nprev) if nprev else None,
                         f'List of {dv[6:8]}/{dv[4:6]}: farms classed as high spreaders of caligus lice (Sernapesca, 3 or more '
                         'gravid females per fish)' + (f' · {nprev} on the previous list' if nprev else '')))
    except Exception:  # noqa: BLE001
        traceback.print_exc()
    if v and v0:
        sents.append(f'Norway: {fmt(v, 2)} adult female lice per fish in week {wk}, against {fmt(v0, 2)} a year earlier.')
    return rows, sents, by, last


def bio_disease_rows(by, last):
    rows, sents = [], []
    pd_ = lambda k: by[k][4].get('PANKREASSYKDOM', 0) if k in by else 0
    ila = lambda k: by[k][4].get('INFEKSIOES_LAKSEANEMI', 0) if k in by else 0
    wk = last % 100
    rows.append(_row('Norway · pancreas disease (PD)', 'NO', f'{pd_(last)} farms', pct(pd_(last), pd_(last - 100)) if pd_(last - 100) else None,
                     f'Week {wk}: farms with PD (BarentsWatch) · {pd_(last - 100)} a year earlier'))
    rows.append(_row('Norway · salmon anaemia (ILA)', 'NO', f'{ila(last)} farms', pct(ila(last), ila(last - 100)) if ila(last - 100) else None,
                     f'Week {wk}: farms with ILA · {ila(last - 100)} a year earlier'))
    try:
        CA = load('canada_atl.json')
        y = max(x['year'] for x in CA['isa'])
        n, n0 = sum(1 for x in CA['isa'] if x['year'] == y), sum(1 for x in CA['isa'] if x['year'] == y - 1)
        rows.append(_row('Canada · New Brunswick, ISA', 'CA', f'{n} cases', pct(n, n0) if n0 else None,
                         f'{y} so far: infectious salmon anaemia confirmed (CFIA) · {n0} in {y - 1}'))
    except Exception:  # noqa: BLE001
        traceback.print_exc()
    try:
        AL = load('algae_watch.json')
        h = AL['norway_hi']['weekly']
        rows.append(_row('Norway · harmful algae', 'NO', (h.get('level_en') or '–').capitalize(), None,
                         f"Week {h.get('week')}: {h.get('summary_en', '')} (Institute of Marine Research)"))
    except Exception:  # noqa: BLE001
        traceback.print_exc()
    try:
        CH = load('chlorophyll.json')
        hot = [p for p in CH['points'] if p.get('reliable') and (p.get('anom_pct') or 0) >= 50]
        parts = [{'label': p['label'].split(' · ', 1)[-1], 'code': p['basin'] if p['basin'] != 'GB' else 'SCO',
                  'value': f"{fmt(p['now'], 1)} mg/m³", 'change': p.get('anom_pct')} for p in hot[:6]]
        rows.append(_row('Algae from space (chlorophyll)', None, f'{len(hot)} areas', None,
                         'Areas where chlorophyll is 50 % or more above the same weeks of past years (NOAA satellite). '
                         'A sign to watch, not proof of a harmful bloom.', parts=parts))
    except Exception:  # noqa: BLE001
        traceback.print_exc()
    if pd_(last) or ila(last):
        sents.append(f'Norway: {pd_(last)} farms with PD and {ila(last)} with ILA in week {wk}.')
    return rows, sents


def bio_temp_rows():
    T = load('sea_temp.json')
    rows = []
    by = defaultdict(list)
    for p in T['points']:
        if not p.get('recent'):
            continue
        days = sorted(p['recent'])[-7:]
        v = sum(p['recent'][d] for d in days) / len(days)
        d = dt.date.fromisoformat(days[-1])
        doy = [str(min(365, (d - dt.timedelta(days=i)).timetuple().tm_yday)) for i in range(7)]
        nv = [p['clim'][k] for k in doy if k in p.get('clim', {})]
        n = sum(nv) / len(nv) if nv else None
        by[p['basin']].append((p['label'].split(' · ', 1)[-1], v, n, p))
    names = T['meta'].get('basins', {})
    for b, pts in sorted(by.items(), key=lambda kv: -len(kv[1])):
        an = [x[1] - x[2] for x in pts if x[2] is not None]
        avg_an = sum(an) / len(an) if an else None
        avg = sum(x[1] for x in pts) / len(pts)
        parts = [{'label': x[0][:30], 'code': None, 'value': f'{fmt(x[1])} °C',
                  'change': None, 'price': f'{x[1] - x[2]:+.1f} °C' if x[2] is not None else None} for x in pts]
        sid = {'NO': 'temp_no', 'CL': 'temp_cl', 'GB': 'temp_gb', 'FO': 'temp_fo', 'CA': 'temp_ca'}.get(b)
        rows.append(_row(names.get(b, b), 'SCO' if b == 'GB' else b, f'{fmt(avg)} °C', None,
                         (f'{avg_an:+.1f} °C against normal (2016–2025), last 7 days' if avg_an is not None else 'last 7 days'),
                         parts=parts, screen={'id': sid, 'title': f'{names.get(b, b)} · Sea temp.', 'file': f'app/{sid}.json'} if sid else None))
        rows[-1]['anom'] = avg_an
    warm = [x['label'] for x in rows if (x.get('anom') or 0) >= 0.5]
    cold = [x['label'] for x in rows if (x.get('anom') or 0) <= -0.5]
    sents = []
    if warm:
        sents.append('Warmer than normal: ' + ', '.join(warm) + '.')
    if cold:
        sents.append('Colder than normal: ' + ', '.join(cold) + '.')
    global TEMP_ANOM
    TEMP_ANOM = {x['code'] if x['code'] != 'SCO' else 'GB': x.get('anom') for x in rows}
    for x in rows:
        x.pop('anom', None)
    return rows, sents


TEMP_ANOM = {}

def _status(change, bad_when_up=True, threshold=5):
    if change is None or abs(change) < threshold:
        return 's:flat'
    return 's:bad' if (change > 0) == bad_when_up else 's:good'


def bio_by_basin():
    """Une ligne par bassin : ses propres indicateurs (mortalite, poux, maladies, croissance, mer), chacun avec un
    signe positif, negatif ou neutre. Chaque bassin contre lui-meme un an plus tot, pas les uns contre les autres."""
    m_rows, _ = bio_mortality_rows()
    l_rows, _, by, last = bio_lice_rows()
    d_rows, _ = bio_disease_rows(by, last)
    bio_temp_rows()
    M = {x['code']: x for x in m_rows}
    L = {x['code']: x for x in l_rows}
    south = {'CL', 'AU'}
    summer_south = dt.date.today().month in (11, 12, 1, 2, 3)

    def temp_part(code):
        a = TEMP_ANOM.get(code)
        if a is None:
            return None
        if a >= 0.5:
            st = 's:bad' if code in south and summer_south else 's:flat'
            why = 'warm water in summer: risk of algae and deaths' if st == 's:bad' else 'warmer than normal: faster growth'
        elif a <= -0.5:
            st, why = 's:flat', 'colder than normal: slower growth'
        else:
            st, why = 's:flat', 'normal for the season'
        return {'label': f'Sea at the farms: {why}', 'icon': st, 'value': f'{a:+.1f} °C', 'change': None}

    def mpart(code, label='Mortality'):
        x = M.get(code)
        if not x:
            return None
        return {'label': f"{label}, {x['sub'].split(' · ')[0]}", 'icon': _status(x['change']), 'value': x['value'], 'change': x['change']}

    def lpart(code):
        x = L.get(code)
        if not x:
            return None
        lab = 'Sea lice per fish' if code != 'CL' else 'Farms with high lice loads'
        when = x['sub'].split(':')[0]
        return {'label': f'{lab}, {when}', 'icon': _status(x['change']), 'value': x['value'].replace(' lice/fish', ''), 'change': x['change']}

    def dpart(label_start):
        x = next((d for d in d_rows if d['label'].startswith(label_start)), None)
        if not x:
            return None
        return {'label': x['label'].split(' · ', 1)[-1], 'icon': _status(x['change']), 'value': x['value'], 'change': x['change']}

    basins = []

    def add(name, code, parts, screen):
        parts = [p_ for p_ in parts if p_]
        bad = sum(1 for p_ in parts if p_['icon'] == 's:bad')
        good = sum(1 for p_ in parts if p_['icon'] == 's:good')
        verdict = 'Better' if good > bad else 'Worse' if bad > good else 'Mixed'
        basins.append({'label': name, 'code': code, 'value': verdict, 'change': None,
                       'sub': f'{good} better, {bad} worse than a year earlier', 'parts': parts,
                       'screen': screen, 'verdict': verdict})

    scr = lambda i, t: {'id': i, 'title': t, 'file': f'app/{i}.json'}
    add('Norway', 'NO', [mpart('NO'), lpart('NO'), dpart('Norway · pancreas'), dpart('Norway · salmon anaemia'), temp_part('NO')],
        scr('no_health', 'Norway · Fish health'))
    add('Chile', 'CL', [lpart('CL'), temp_part('CL')], scr('temp_cl', 'Chile · Sea temp.'))
    add('Scotland', 'SCO', [mpart('SCO'), temp_part('GB')], scr('gb_mortality', 'Scotland · Mortality'))
    fo = None
    try:
        F = load('faroe_hfs.json')
        LW, LY = F['meta']['LW'], F['meta']['LY']
        wk = {x['w']: x for x in F['weekly']}

        def avgw(y):
            vals = [wk[w].get(str(y), {}).get('w') for w in range(max(1, LW - 7), LW + 1) if w in wk]
            vals = [v for v in vals if v]
            return sum(vals) / len(vals) if vals else None
        a_, b_ = avgw(LY), avgw(LY - 1)
        fo = {'label': 'Growth: average harvest weight, last 8 weeks', 'icon': _status(pct(a_, b_), bad_when_up=False, threshold=3),
              'value': f'{fmt(a_, 2)} kg', 'change': pct(a_, b_)}
    except Exception:  # noqa: BLE001
        traceback.print_exc()
    add('Faroe Islands', 'FO', [lpart('FO'), fo, temp_part('FO')], scr('temp_fo', 'Faroe Islands · Sea temp.'))
    add('Canada', 'CA', [mpart('CA', 'Mortality, British Columbia'), dpart('Canada · New Brunswick'), temp_part('CA')],
        scr('temp_ca', 'Canada · Sea temp.'))
    add('Iceland', 'IS', [mpart('IS'), lpart('IS'), temp_part('IS')], scr('is_bio', 'Iceland · Biology'))
    add('Tasmania', 'AU', [mpart('AU', 'Dead fish disposed of'), temp_part('AU')], scr('au_bio', 'Tasmania · Biology'))
    better = [b['label'] for b in basins if b['verdict'] == 'Better']
    worse = [b['label'] for b in basins if b['verdict'] == 'Worse']
    synth = []
    if better:
        synth.append('Better than a year ago: ' + ', '.join(better) + '.')
    if worse:
        synth.append('Worse than a year ago: ' + ', '.join(worse) + '.')
    flags = []
    for b in basins:
        for p_ in b['parts']:
            if p_['icon'] == 's:bad':
                flags.append(f"{b['label']}, {p_['label'].split(',')[0].split(':')[0].lower()} "
                             + (spc(p_['change']) if p_.get('change') is not None else p_['value']))
    if flags:
        synth.append('To watch: ' + '; '.join(flags[:6]) + '.')
    for b in basins:
        b.pop('verdict', None)
    return basins, synth


def basin_bio(code, name):
    """Page biologie d'un bassin : sa mortalite (ligne et graphique) et sa temperature de mer."""
    m_rows, _ = bio_mortality_rows()
    row = next(x for x in m_rows if x['code'] == code)
    t_rows, _ = bio_temp_rows()
    trow = next((x for x in t_rows if x['code'] == code), None)
    l_rows, *_ = bio_lice_rows()
    lrow = next((x for x in l_rows if x['code'] == code), None)
    head = {'label': f"{name}: {'dead fish disposed of' if code == 'AU' else 'fish that died'}, {row['sub'].split(' · ')[0]}"
                     + (', tonnes' if code == 'AU' else ', % of the biomass'),
            'value': float(row['value'].split(' ')[0].replace('\u202f', '').replace(' ', '')), 'change': row['change'],
            'cur': None, 'cur_label': None}
    sents = [f"{name}: {row['value']} in {row['sub'].split(' · ')[0]}" + (f", {spc(row['change'])} on a year." if row['change'] is not None else '.')]
    if trow:
        sents.append(f"Sea at the farms: {trow['value']}, {trow['sub'].split(' against')[0]} against normal.")
    return view(f'{code.lower()}_bio', f'{name} · Biology', 'production.html', TODAY, row['sub'].split(' · ')[0], 'every month',
                head, summary=sents, charts=row.get('charts') or [],
                rankings=[{'title': 'Mortality, lice and sea', 'icon': 'heart.text.square.fill',
                           'rows': [dict(row, charts=None)] + ([lrow] if lrow else []) + ([trow] if trow else [])}],
                method=row['sub'])


def biology_views():
    m_rows, m_sents = bio_mortality_rows()
    l_rows, l_sents, by, last = bio_lice_rows()
    d_rows, d_sents = bio_disease_rows(by, last)
    t_rows, t_sents = bio_temp_rows()
    no_m = m_rows[0]
    head = {'label': f"Norway: fish that died in the month, {no_m['sub'].split(' · ')[0]}, % of the fish in the sea",
            'value': float(no_m['value'].split(' ')[0]), 'change': no_m['change'], 'cur': None, 'cur_label': None,
            'extras': [[x['label'], x['value'], spc(x['change']) + ' on a year' if x['change'] is not None else ''] for x in m_rows[1:4]]}
    common = dict()
    method = ('Each basin publishes different measures: Norway and Scotland count dead fish against the fish in the sea, '
              'Iceland weighs them against the biomass, Tasmania only gives the tonnes disposed of. Figures are shown as '
              'published, with their period; compare the changes rather than the levels across basins.')
    V = {}
    basins, synth = bio_by_basin()
    V['bio'] = view('bio', 'Biology · By basin', 'production.html', TODAY, 'latest of each source', 'every day',
                    None, summary=synth,
                    rankings=[{'title': 'By basin', 'icon': 'heart.text.square.fill', 'rows': basins,
                               'note': 'Each basin against itself a year earlier, with the measures it publishes: green when it '
                                       'is better, red when it is worse, grey when it barely moved or depends on the season. '
                                       'Tap a basin for its details. ' + method}],
                    method=method)
    V['bio']['intro_title'] = 'Biology, where we stand'
    V['bio_mortality'] = view('bio_mortality', 'Biology · Mortality', 'production.html', TODAY, 'latest month of each basin',
                              'every month', head, summary=m_sents or ['Mortality by basin, latest month published.'],
                              rankings=[{'title': 'Fish that died, latest month', 'icon': 'cross.case.fill', 'rows': m_rows,
                                         'note': method + ' Tap a basin for its monthly chart.'}], method=method)
    lh = l_rows[0]
    V['bio_lice'] = view('bio_lice', 'Biology · Sea lice', 'production.html', TODAY, 'latest week of each basin', 'every week',
                         {'label': f"Norway: adult female lice per fish, {lh['sub'].split(':')[0]}", 'value': float(lh['value'].split(' ')[0]),
                          'change': lh['change'], 'cur': None, 'cur_label': None},
                         summary=l_sents or ['Sea lice by basin, latest week.'],
                         rankings=[{'title': 'Sea lice and treatments', 'icon': 'ladybug.fill', 'rows': l_rows,
                                    'note': 'Norway: BarentsWatch weekly counts and treatments (medicinal and not). Faroe Islands: '
                                            'Food and veterinary agency. Chile: Sernapesca list of high-spreading farms. '
                                            'Faroese treatments are not shown.'}], method=method)
    V['bio_disease'] = view('bio_disease', 'Biology · Disease and algae', 'production.html', TODAY, 'latest of each source',
                            'every week', None, summary=d_sents or ['Disease and algae signals.'],
                            rankings=[{'title': 'Disease and algae', 'icon': 'microbe.fill', 'rows': d_rows,
                                       'note': 'Norway: BarentsWatch. Canada: Canadian Food Inspection Agency. Algae: Institute of '
                                               'Marine Research (Norway) and NOAA chlorophyll from satellites.'}], method=method)
    V['bio_temp'] = view('bio_temp', 'Biology · Sea temperature', 'sea-temperature.html', TODAY, 'last 7 days', 'every day',
                         None, summary=t_sents or ['Sea temperature by basin, last 7 days.'],
                         rankings=[{'title': 'Sea temperature at the farms', 'icon': 'thermometer.medium', 'rows': t_rows,
                                    'note': 'NOAA OISST satellite data, average of the last 7 days; normal = same days, 2016–2025. '
                                            'Under each basin, its farming areas with their gap to normal.'}],
                         method='NOAA OISST v2.1, daily, 0.25° grid.')
    return V


# ---------------------------------------------------------------- Cette semaine : le resume en cartes (sujets, ce qui a change, prix, a venir)
# Chaque ligne de « What changed » ouvre une page qui montre l'evolution derriere le chiffre.

def _scr(i, t):
    return {'id': i, 'title': t, 'file': f'app/{i}.json'}


def chg_lice_no():
    D = load('data.json')
    by = defaultdict(lambda: [0.0, 0, 0, defaultdict(int)])
    for x in D['bw_weekly']['rows']:
        a = by[(x['y'], x['w'])]
        if x.get('lice') is not None and x.get('nl'):
            a[0] += x['lice'] * x['nl']
            a[1] += x['nl']
        a[2] += x.get('ov') or 0
        for t, n in (x.get('trt') or {}).items():
            a[3][t] += n
    Y, Wk = max(k for k, a in by.items() if a[1])
    lice = lambda y, w: by[(y, w)][0] / by[(y, w)][1] if (y, w) in by and by[(y, w)][1] else None
    weeks = list(range(1, Wk + 1))
    yy = [[str(Y - 1), LAST], [str(Y), CUR]]
    t4 = lambda y, t: sum(by[(y, w)][3].get(t, 0) for w in range(Wk - 3, Wk + 1) if (y, w) in by)
    med, med0 = t4(Y, 'MEDIKAMENTELL'), t4(Y - 1, 'MEDIKAMENTELL')
    non, non0 = t4(Y, 'IKKE_MEDIKAMENTELL'), t4(Y - 1, 'IKKE_MEDIKAMENTELL')
    v, v0 = lice(Y, Wk), lice(Y - 1, Wk)
    head = {'label': f'Norway: adult female lice per fish, week {Wk} {Y}', 'value': r(v, 2), 'change': pct(v, v0),
            'cur': r(v0, 2), 'cur_label': f'week {Wk} {Y - 1}',
            'extras': [['Treatments with medicine, last 4 weeks', str(med), f'{med0} a year earlier'],
                       ['Treatments without medicine, last 4 weeks', str(non), f'{non0} a year earlier'],
                       ['Farms over the limit, this week', str(by[(Y, Wk)][2]), f'{by[(Y - 1, Wk)][2]} a year earlier']]}
    charts = [{'title': f'Adult female lice per fish, by week, {Y} vs {Y - 1}', 'series': yy, 'dec': 2,
               'groups': [{'label': f'W{w}', 'vals': [r(lice(Y - 1, w), 2), r(lice(Y, w), 2)]} for w in weeks[-20:]]},
              {'title': f'Lice treatments with medicine (baths, feed), by week, {Y} vs {Y - 1}', 'series': yy, 'dec': 0,
               'groups': [{'label': f'W{w}', 'vals': [by[(Y - 1, w)][3].get('MEDIKAMENTELL', 0), by[(Y, w)][3].get('MEDIKAMENTELL', 0)]} for w in weeks[-20:]]},
              {'title': f'Lice treatments without medicine (warm water, flushing, brushing), by week, {Y} vs {Y - 1}', 'series': yy, 'dec': 0,
               'groups': [{'label': f'W{w}', 'vals': [by[(Y - 1, w)][3].get('IKKE_MEDIKAMENTELL', 0), by[(Y, w)][3].get('IKKE_MEDIKAMENTELL', 0)]} for w in weeks[-20:]]},
              {'title': f'Farms over the lice limit, by week, {Y} vs {Y - 1}', 'series': yy, 'dec': 0,
               'groups': [{'label': f'W{w}', 'vals': [by[(Y - 1, w)][2], by[(Y, w)][2]]} for w in weeks[-20:]]}]
    summ = [f'Norwegian farms counted {fmt(v, 2)} adult female lice per fish in week {Wk}, against {fmt(v0, 2)} a year earlier.',
            f'Over the last 4 weeks: {med} treatments with medicine ({med0} a year earlier) and {non} without medicine ({non0}).',
            'Treatments without medicine (warm or fresh water, flushing) stress the fish and stop feeding for days: '
            'more of them usually means slower growth and more deaths.']
    return view('chg_lice_no', 'Norway · Sea lice', 'production.html', TODAY, f'week {Wk} {Y}', 'every week',
                head, summary=summ, charts=charts,
                method='BarentsWatch, weekly lice counts and treatments reported by every Norwegian farm. Lice per fish = average '
                       'of the farms that counted, weighted by the number of counts. Limit: 0.5 adult female lice (0.2 in spring).')


def chg_lice_fo():
    F = load('faroe_hfs.json')
    LW, LY = F['meta']['LW'], F['meta']['LY']
    L = {x['w']: x for x in F['lice']}
    g = lambda w, y, k: (L.get(w, {}).get(str(y)) or {}).get(k)
    v, v0 = g(LW, LY, 'm'), g(LW, LY - 1, 'm')
    weeks = [w for w in range(max(1, LW - 19), LW + 1)]
    yy3 = [[str(LY - 2), '#e3e9e5'], [str(LY - 1), LAST], [str(LY), CUR]]
    head = {'label': f'Faroe Islands: adult female lice per fish, week {LW} {LY}', 'value': v, 'change': pct(v, v0),
            'cur': v0, 'cur_label': f'week {LW} {LY - 1}',
            'extras': [['Farms above 0.5 lice', f"{g(LW, LY, 'hi')} %", f"{g(LW, LY - 1, 'hi')} % a year earlier"],
                       ['Farms counted', str(g(LW, LY, 'n')), 'this week']]}
    charts = [{'title': f'Adult female lice per fish, by week, {LY - 2} to {LY}', 'series': yy3, 'dec': 2,
               'groups': [{'label': f'W{w}', 'vals': [g(w, LY - 2, 'm'), g(w, LY - 1, 'm'), g(w, LY, 'm')]} for w in weeks]},
              {'title': f'Share of the farms above 0.5 lice per fish, by week, %, {LY - 1} vs {LY}', 'series': [[str(LY - 1), LAST], [str(LY), CUR]],
               'dec': 0, 'groups': [{'label': f'W{w}', 'vals': [g(w, LY - 1, 'hi'), g(w, LY, 'hi')]} for w in weeks]}]
    med = {x['k']: x for x in F.get('med', [])}
    if med:
        lm = max(med)
        months = [int(ym_shift(lm, -i)) for i in range(11, -1, -1)]
        tm = lambda k: (med.get(k, {}).get('bath', 0) + med.get(k, {}).get('feed', 0)) if k in med else None
        tn = lambda k: med.get(k, {}).get('kd') if k in med else None
        yy_ = [['a year earlier', LAST], ['this year', CUR]]
        charts += [{'title': 'Lice treatments with medicine (baths and in-feed), by month, vs a year earlier', 'series': yy_, 'dec': 0,
                    'groups': [{'label': ym_label(k), 'vals': [tm(k - 100), tm(k)]} for k in months]},
                   {'title': 'Lice treatments without medicine (warm water, flushing), by month, vs a year earlier', 'series': yy_, 'dec': 0,
                    'groups': [{'label': ym_label(k), 'vals': [tn(k - 100), tn(k)]} for k in months]}]
        s3 = lambda f_, ks: sum((f_(k) or 0) for k in ks)
        l3 = months[-3:]
        p3 = [k - 100 for k in l3]
        head['extras'].append([f'Treatments, {ym_label(l3[0])[:3]}–{ym_label(l3[-1])}',
                               f'{s3(tm, l3)} + {s3(tn, l3)}', f'with + without medicine ({s3(tm, p3)} + {s3(tn, p3)} a year earlier)'])
    summ = [f'Faroese farms counted {fmt(v, 2)} adult female lice per fish in week {LW}, against {fmt(v0, 2)} a year earlier.',
            f"{g(LW, LY, 'hi')} % of the farms counted were above 0.5 lice per fish ({g(LW, LY - 1, 'hi')} % a year earlier).",
            'More lice means more treatments; each one stops feeding for days and can push farms to harvest early, at smaller sizes.']
    return view('chg_lice_fo', 'Faroe Islands · Sea lice', 'production.html', TODAY, f'week {LW} {LY}', 'every week',
                head, summary=summ, charts=charts,
                method='Food and veterinary agency of the Faroe Islands (HFS), lice counts per farm and treatments declared. '
                       'Lice: average of the farms that counted that week. Treatments: totals for the whole country, by month.')


def chg_growth_fo():
    F = load('faroe_hfs.json')
    LW, LY = F['meta']['LW'], F['meta']['LY']
    W = {x['w']: x for x in F['weekly']}
    g = lambda w, y, k: (W.get(w, {}).get(str(y)) or {}).get(k)
    weeks = [w for w in range(max(1, LW - 19), LW + 1)]
    yy = [[str(LY - 1), LAST], [str(LY), CUR]]
    v, v0 = g(LW, LY, 'w'), g(LW, LY - 1, 'w')
    head = {'label': f'Faroe Islands: average weight of the fish harvested, week {LW} {LY}, kg gutted', 'value': v,
            'change': pct(v, v0), 'cur': v0, 'cur_label': f'week {LW} {LY - 1}',
            'extras': [['Fish of 6 kg and more', f"{g(LW, LY, 's6')} %", f"{g(LW, LY - 1, 's6')} % a year earlier"]]}
    charts = [{'title': f'Average harvest weight by week, kg, {LY - 1} vs {LY}', 'series': yy, 'dec': 2,
               'groups': [{'label': f'W{w}', 'vals': [g(w, LY - 1, 'w'), g(w, LY, 'w')]} for w in weeks]},
              {'title': f'Share of fish of 6 kg and more by week, %, {LY - 1} vs {LY}', 'series': yy, 'dec': 0,
               'groups': [{'label': f'W{w}', 'vals': [g(w, LY - 1, 's6'), g(w, LY, 's6')]} for w in weeks]}]
    return view('chg_growth_fo', 'Faroe Islands · Harvest weights', 'production.html', TODAY, f'week {LW} {LY}', 'every week',
                head, summary=[f'The fish harvested in week {LW} weighed {fmt(v, 2)} kg on average, against {fmt(v0, 2)} kg a year earlier.',
                               'Lighter fish at harvest usually means slower growth (lice, treatments, cold water) or farms emptied early.'],
                charts=charts, method='Food and veterinary agency of the Faroe Islands (HFS), weekly harvest by size class.')


def chg_disease_no():
    D = load('data.json')
    by = defaultdict(lambda: defaultdict(int))
    for x in D['bw_weekly']['rows']:
        for d, n in (x.get('dis') or {}).items():
            by[(x['y'], x['w'])][d] += n
    Y, Wk = max(by)
    weeks = list(range(max(1, Wk - 19), Wk + 1))
    yy = [[str(Y - 1), LAST], [str(Y), CUR]]
    pd_ = lambda y, w: by[(y, w)].get('PANKREASSYKDOM', 0)
    ila = lambda y, w: by[(y, w)].get('INFEKSIOES_LAKSEANEMI', 0)
    head = {'label': f'Norway: farms with pancreas disease (PD), week {Wk} {Y}', 'value': pd_(Y, Wk), 'change': pct(pd_(Y, Wk), pd_(Y - 1, Wk)),
            'cur': pd_(Y - 1, Wk), 'cur_label': f'week {Wk} {Y - 1}',
            'extras': [['Farms with salmon anaemia (ILA)', str(ila(Y, Wk)), f'{ila(Y - 1, Wk)} a year earlier']]}
    charts = [{'title': f'Farms with PD by week, {Y} vs {Y - 1}', 'series': yy, 'dec': 0,
               'groups': [{'label': f'W{w}', 'vals': [pd_(Y - 1, w), pd_(Y, w)]} for w in weeks]},
              {'title': f'Farms with ILA by week, {Y} vs {Y - 1}', 'series': yy, 'dec': 0,
               'groups': [{'label': f'W{w}', 'vals': [ila(Y - 1, w), ila(Y, w)]} for w in weeks]}]
    return view('chg_disease_no', 'Norway · Fish diseases', 'production.html', TODAY, f'week {Wk} {Y}', 'every week', head,
                summary=[f'{pd_(Y, Wk)} Norwegian farms had pancreas disease in week {Wk}, against {pd_(Y - 1, Wk)} a year earlier; '
                         f'{ila(Y, Wk)} had salmon anaemia (ILA), against {ila(Y - 1, Wk)}.',
                         'PD slows growth and raises deaths; ILA forces the farm to be emptied.'],
                charts=charts, method='BarentsWatch, disease status of every Norwegian farm, weekly.')


def chg_mort_ca():
    B = load('canada_bc.json')
    mo = {x['k']: x for x in B['months']}
    last = max(mo)
    months = [int(ym_shift(last, -i)) for i in range(11, -1, -1)]
    yy = [['a year earlier', LAST], ['this year', CUR]]
    m = lambda k: (mo.get(k) or {}).get('mort')
    head = {'label': f'British Columbia: fish that died in the month, {ym_label(last)}, % of the fish on farm', 'value': m(last),
            'change': pct(m(last), m(last - 100)), 'cur': m(last - 100), 'cur_label': ym_label(last - 100)}
    co = mo[last].get('co') or {}
    charts = [{'title': 'British Columbia: monthly mortality vs a year earlier, %', 'series': yy, 'dec': 2,
               'groups': [{'label': ym_label(k), 'vals': [m(k - 100), m(k)]} for k in months]},
              {'title': f'By company, {ym_label(last)}, % of the fish on farm', 'series': [['this month', CUR]], 'dec': 2,
               'groups': [{'label': c, 'vals': [v]} for c, v in sorted(co.items(), key=lambda kv: -(kv[1] or 0))]}]
    return view('chg_mort_ca', 'Canada · British Columbia mortality', 'production.html', TODAY, ym_label(last), 'every quarter',
                head, summary=[f'In {ym_label(last)}, {fmt(m(last), 2)} % of the fish on British Columbia farms died, against '
                               f'{fmt(m(last - 100), 2)} % a year earlier.',
                               'Data published by Fisheries and Oceans Canada with a delay of several months.'],
                charts=charts, method='Fisheries and Oceans Canada, carcass reports by facility.')


def _en_note(note):
    """Le morceau de la note ecrit en anglais (les notes de presse alignent plusieurs titres separes par ' · ')."""
    import re
    body = re.sub(r'^\d+ articles?: ', '', note)
    parts = [x.strip() for x in body.split(' · ') if x.strip()]
    plain = [x for x in parts if all(ord(c) < 128 or c in '–—’‘“”€°' for c in x)] or parts or [note]
    en = {'the', 'for', 'of', 'to', 'in', 'after', 'over', 'by', 'as', 'with', 'at', 'on', 'and', 'from', 'its'}
    other = {'av', 'og', 'på', 'til', 'med', 'som', 'er', 'fra', 'de', 'la', 'el', 'en', 'los', 'las', 'del', 'por', 'og', 'í', 'á'}
    return max(plain, key=lambda x: sum((w.lower() in en) - (w.lower() in other) for w in x.split()))


def bio_events():
    """Episodes de mortalite reperes (registres officiels et presse), du plus recent au plus ancien, sur 18 mois."""
    E = load('events.json')
    cut = ym_shift(int(dt.date.today().strftime('%Y%m')), -18)
    rows = []
    allev = (E.get('manual') or []) + (E.get('auto') or [])
    allev = [e for e in allev if (e.get('date') or '').replace('-', '')[:6] >= cut]
    allev.sort(key=lambda e: e.get('date', ''), reverse=True)
    for e in allev[:40]:
        b = e.get('basin')
        press = e.get('auto') == 'press'
        size = 'Press' if press else (f"{fmt(e['fish_m'], 2)} M fish" if e.get('fish_m') else f"{fmt(e['tonnes'], 0)} t" if e.get('tonnes') else '')
        who = ' · '.join(x for x in (e.get('company'), (e.get('cause') if e.get('cause') not in (None, 'unspecified') else None)) if x)
        d = e.get('date', '')
        when = ym_label(d.replace('-', '')[:6]) if len(d) >= 7 else d
        rows.append({'label': f"{BASIN_NAMES.get(b, b)} · {when}", 'code': 'SCO' if b == 'GB' else b, 'value': size or None,
                     'change': None, 'sub': ((who + ': ') if who and not press else '') + (_en_note(e.get('note') or '') if press else (e.get('note') or ''))[:220],
                     'parts': [], 'charts': None, 'screen': None, 'url': e.get('url')})
    return view('bio_events', 'Biology · Mortality events', 'production.html', TODAY, 'latest event reported', 'every day',
                None, summary=[f"{len(rows)} mortality events reported since {ym_label(cut)}, from official registers and the press."]
                + ([f"Latest: {rows[0]['label']} – {rows[0]['sub'][:140]}."] if rows else []),
                rankings=[{'title': 'Mortality events', 'icon': 'exclamationmark.triangle.fill', 'rows': rows,
                           'note': 'Official registers (Norway, Scotland, Iceland, Tasmania) flag months far above the usual level; '
                                   'press reports are picked up automatically. Tap an event with a link to read the source.'}],
                method='events.json: registers and press, automatic and hand-checked.')


CHG_SCREENS = {('NO', 'Mortality'): _scr('no_health', 'Norway · Fish health'),
               ('NO', 'Sea lice'): _scr('chg_lice_no', 'Norway · Sea lice'),
               ('NO', 'pancreas'): _scr('chg_disease_no', 'Norway · Fish diseases'),
               ('NO', 'salmon anaemia'): _scr('chg_disease_no', 'Norway · Fish diseases'),
               ('FO', 'Sea lice'): _scr('chg_lice_fo', 'Faroe Islands · Sea lice'),
               ('FO', 'Growth'): _scr('chg_growth_fo', 'Faroe Islands · Harvest weights'),
               ('CA', 'Mortality'): _scr('chg_mort_ca', 'Canada · British Columbia mortality'),
               ('IS', 'Mortality'): _scr('is_bio', 'Iceland · Biology'),
               ('AU', 'Dead fish'): _scr('au_bio', 'Tasmania · Biology'),
               ('SCO', 'Mortality'): _scr('gb_mortality', 'Scotland · Mortality')}
TEMP_SCREEN = {'NO': 'temp_no', 'CL': 'temp_cl', 'GB': 'temp_gb', 'SCO': 'temp_gb', 'FO': 'temp_fo', 'CA': 'temp_ca',
               'IS': 'temp_is', 'AU': 'temp_au'}


def brief_block(sp):
    """Les quatre cartes du resume de la semaine."""
    today = dt.date.today()
    wk = today.isocalendar()[1]
    # 1. sujets
    stories = []
    D = load('stories.json')
    st = D.get('stories', [])
    top = [t['i'] for t in D.get('top', []) if isinstance(t.get('i'), int) and t['i'] < len(st)]
    plain = lambda t: t and all(ord(c) < 128 or c in '–—’‘“”€°' for c in t)
    seen = []
    for i in top:
        x = st[i]
        arts = sorted(x.get('arts', []), key=lambda a: a.get('date', ''), reverse=True)
        en = next((a for a in arts if a.get('lang') == 'en' and plain(a.get('title'))), None)
        title = (en['title'] if en else x.get('title') or '').strip().rstrip('.')
        if title.startswith('News - '):
            title = title[7:]
        words = {w.lower() for w in title.split() if len(w) > 4}
        if not title or any(len(words & s_) >= 3 for s_ in seen):
            continue
        seen.append(words)
        link = en or (arts[0] if arts else {})
        srcs = []
        for a in arts:
            s_ = a.get('source', '').replace('www.', '')
            if s_ and s_ not in srcs:
                srcs.append(s_)
        theme = ((x.get('themes') or ['news'])[0] or 'news').capitalize()
        b = x.get('basin')
        tags = [theme] + ([BASIN_NAMES.get(b, b)] if b not in (None, 'global', 'FEED') else [])
        if any('niño' in (a.get('title') or '').lower() or 'nino' in (a.get('title') or '').lower() for a in arts):
            tags = ['Climate', 'Chile · Peru']
        stories.append({'title': title, 'tags': tags, 'why': (x.get('summary') or None), 'n': len(arts),
                        'sources': ', '.join(srcs[:2]), 'url': link.get('url'), 'lang': link.get('lang', 'en'),
                        'translated': link.get('lang', 'en') != 'en'})
        if len(stories) >= 5:
            break
    # 2. ce qui a change : seulement ce qui bouge nettement, chaque ligne ouvre sa page
    changes = []
    try:
        basins, _ = bio_by_basin()
        for bsn in basins:
            for p_ in bsn['parts']:
                ch = p_.get('change')
                if p_['icon'] in ('s:bad', 's:good') and ch is not None and abs(ch) >= 15:
                    key = next((k for k in CHG_SCREENS if k[0] == bsn['code'] and p_['label'].startswith(k[1])), None)
                    what = p_['label'].split(',')[0]
                    changes.append({'basin': bsn['label'], 'code': bsn['code'], 'status': p_['icon'][2:],
                                    'text': f"{what} {p_['value']} ({spc(ch)} on a year)", 'size': abs(ch),
                                    'screen': CHG_SCREENS.get(key)})
    except Exception:  # noqa: BLE001
        traceback.print_exc()
    T = load('sea_temp.json')
    for a in T['meta'].get('alerts', []):
        if a.get('level'):
            code = a.get('basin')
            sid = TEMP_SCREEN.get(code)
            changes.append({'basin': a['label'].split(' · ')[0], 'code': code if code != 'GB' else 'SCO', 'status': 'bad',
                            'text': f"Sea {a['label'].split(' · ', 1)[-1]} {a['anom7']:+.1f} °C, {a['level']}",
                            'size': 30 + abs(a['anom7']) * 10,
                            'screen': _scr(sid, 'Sea temp.') if sid else None})
    try:
        E = load('events.json')
        recent = {today.strftime('%Y-%m'), (today.replace(day=1) - dt.timedelta(days=1)).strftime('%Y-%m')}
        evs = [e for e in (E.get('auto') or []) + (E.get('manual') or []) if e.get('date') in recent and e.get('note')]
        for e in evs[:2]:
            note = _en_note(e['note'])
            b = e.get('basin')
            changes.append({'basin': BASIN_NAMES.get(b, b or ''), 'code': 'SCO' if b == 'GB' else b,
                            'status': 'bad', 'text': ('Mortality: ' + note)[:120], 'size': 1000,
                            'url': None, 'screen': _scr('bio_events', 'Biology · Mortality events')})
    except Exception:  # noqa: BLE001
        traceback.print_exc()
    changes.sort(key=lambda c: -c['size'])
    for c in changes:
        c.pop('size', None)
    # 3. prix en une ligne
    h = sp['headline']
    ex = {e[0]: e for e in h.get('extras') or []}
    eur = ex.get('In EUR and DKK, on a year')
    price = {'text': f"{fmt(h['value'], 2)} NOK/kg · {spc(h['change'])} in NOK" + (f" · {eur[1]} in EUR" if eur else ''),
             'label': h['label'].split(', ')[1] if ', ' in h['label'] else ''}
    # 4. a venir
    coming = []
    nxt = lambda wd: today + dt.timedelta(days=(wd - today.weekday()) % 7 or 7)
    coming.append({'when': nxt(2).strftime('%a %d %b'), 'what': f'Norwegian exports and price, week {wk} (SSB)'})
    coming.append({'when': nxt(3).strftime('%a %d %b'), 'what': 'Spot price by size (Akvafakta)'})
    try:
        for a in load('summary.json').get('agenda', []):
            if a.get('d', '') >= today.isoformat():
                d = dt.date.fromisoformat(a['d'])
                coming.append({'when': d.strftime('%d %b'), 'what': a['t'], 'url': a.get('u')})
    except Exception:  # noqa: BLE001
        traceback.print_exc()
    return {'week': f'Week {wk}', 'stories': stories, 'changes': changes[:6], 'price': price, 'coming': coming[:5]}


# ---------------------------------------------------------------- manifeste

# Ecrans generes ici : id -> fonction
BUILDERS = {
    'gb_mortality': gb_mortality, 'gb_stocking': gb_stocking, 'gb_smolts': gb_smolts, 'gb_wellboats': gb_wellboats,
    'fo_wellboats': fo_wellboats, 'ca_wellboats': ca_wellboats, 'us_prices': us_prices,
    'no_spot': no_spot, 'no_health': no_health,
    'temp_no': lambda: temp_view('NO', 'temp_no', 'Norway · Sea temperature'),
    'temp_cl': lambda: temp_view('CL', 'temp_cl', 'Chile · Sea temperature'),
    'temp_gb': lambda: temp_view('GB', 'temp_gb', 'Scotland · Sea temperature'),
    'temp_fo': lambda: temp_view('FO', 'temp_fo', 'Faroe Islands · Sea temperature'),
    'temp_ca': lambda: temp_view('CA', 'temp_ca', 'Canada · Sea temperature'),
    'temp_is': lambda: temp_view('IS', 'temp_is', 'Iceland · Sea temperature'),
    'temp_au': lambda: temp_view('AU', 'temp_au', 'Tasmania · Sea temperature'),
    'is_bio': lambda: basin_bio('IS', 'Iceland'), 'au_bio': lambda: basin_bio('AU', 'Tasmania'),
    'news_is': lambda: news_view('IS'), 'news_au': lambda: news_view('AU'),
    'news_all': news_view,
    'news_no': lambda: news_view('NO'), 'news_cl': lambda: news_view('CL'), 'news_gb': lambda: news_view('GB'),
    'news_fo': lambda: news_view('FO'), 'news_ca': lambda: news_view('CA'),
    'alert_gb_mortality': alert_gb_mortality,
    **SITUATIONS,
}
BUILDERS['home'] = home
BUILDERS['markets'] = markets_view


def _bio():
    V = biology_views()
    for k, v in V.items():
        if k != 'bio':
            EXTRA_VIEWS[k] = v
    return V['bio']


BUILDERS['bio'] = _bio
for _k, _f in (('chg_lice_no', lambda: chg_lice_no()), ('chg_lice_fo', lambda: chg_lice_fo()),
               ('chg_growth_fo', lambda: chg_growth_fo()), ('chg_disease_no', lambda: chg_disease_no()),
               ('chg_mort_ca', lambda: chg_mort_ca()), ('bio_events', lambda: bio_events())):
    BUILDERS[_k] = _f

OUTLOOK_INTRO = ('How much salmon this country should harvest in the coming months and next year, compared with '
                 'last year, and what could change it. Volumes are in thousand tonnes of gutted fish (kt).')

# Categories du menu de gauche (dans l'ordre d'importance) et leurs sections pour la barre du bas (5 au plus).
# Chaque section : (id, titre court, icone SF Symbols, fichier). Fichier None = ecran genere ici.
OUTLOOK = 'chart.bar.fill'
TEMP = 'thermometer.medium'
NEWS = 'newspaper.fill'
BOAT = 'ferry.fill'
NOW = 'waveform.path.ecg'
def size_bands(G):
    months = G.get('volume', {}).get('scenarios', {}).get('central', [])
    groups = defaultdict(list)
    for row in months:
        if not row.get('known'):
            year, month = divmod(row['k'], 100)
            groups[year, (month - 1) // 3 + 1].append(row)
    sections = []
    for (year, quarter), rows in sorted(groups.items()):
        if len(rows) != 3 or len({r['k'] for r in rows}) != 3:
            continue
        if any(any(r.get(k) is None for k in ('tot', 'kt5', 'kt6')) or
               not 0 <= r['kt6'] <= r['kt5'] <= r['tot'] or not r['tot'] for r in rows):
            continue
        total, five, six = [sum(round(r[k]*10) for r in rows) for k in ('tot', 'kt5', 'kt6')]
        bands = [('Below 5 kg', total-five), ('5 to under 6 kg', five-six), ('6 kg and above', six), ('All sizes', total)]
        sections.append(dict(title=f'Q{quarter} {year} · central forecast by gutted weight',
                             cols=['Exclusive bands', 'kt', 'Share'],
                             rows=[[label, f'{v/10:.1f}', f'{v/total:.1%}'] for label, v in bands],
                             note=f'Estimated from average weights. The {five/10:.1f} kt at 5 kg and above already include all fish of 6 kg and above. Shares refer to tonnes.'))
    return sections


def no_generations():
    """Norvege, page Generations : bloc 'gen' dessine par l'app (scripts/app_generations.py)."""
    import app_generations
    g = app_generations.main_blocks()
    six = (g.get('six') or {}).get('groups') or []
    nxt = next((x for x in six if x['forecast']), None)
    head = {'label': f"6 kg+ expected in {nxt['label']}, kt gutted (estimated from the register)", 'value': nxt['vals'][3],
            'change': pct(nxt['vals'][3], nxt['vals'][2]), 'cur': nxt['vals'][2], 'cur_label': 'same quarter a year earlier'} if nxt else None
    G = load('generations.json')
    # tonnes contre nombre de poissons, croissance contre la normale, seuils de temperature (scripts/build_growth_watch.py)
    W = load('growth_watch.json') or {}
    charts, sections = [], size_bands(G)
    if W.get('months'):
        M = W['months'][-12:]
        ser = [['a year earlier', '#c9cdd6'], ['this year', '#185FA5']]
        charts.append({'title': 'Fish harvested by month, million fish', 'series': ser,
                       'groups': [{'label': m['label'], 'vals': [m['fish_m_ly'], m['fish_m']]} for m in M],
                       'note': 'Number of fish taken out for harvest, biomass register. Compare with the tonnes below: when tonnes rise faster than fish, the extra volume is weight.'})
        charts.append({'title': 'Harvest by month, thousand tonnes gutted', 'series': ser,
                       'groups': [{'label': m['label'], 'vals': [m['kt_ly'], m['kt']]} for m in M], 'note': 'Same register, same months.'})
        charts.append({'title': 'Average weight of harvested fish, kg gutted', 'series': ser,
                       'groups': [{'label': m['label'], 'vals': [m['w_ly'], m['w']]} for m in M], 'note': 'Tonnes divided by fish.'})
        sg = lambda v: '–' if v is None else f'{v:+.1f} %'
        sections.append({'title': 'Tonnes against fish, change on a year earlier', 'cols': ['Month', 'Tonnes', 'Fish', 'Weight'],
                         'rows': [[m['label'], sg(m['kt_chg']), sg(m['fish_chg']), sg(m['w_chg'])] for m in reversed(M)],
                         'note': 'Weight = average gutted weight of harvested fish.'
                                 + (f" Fresh exports, weeks {W['exports']['weeks']}: {W['exports']['chg']:+.1f} % in tonnes on a year earlier (SSB); customs count tonnes, not fish." if W.get('exports') else '')})
    ZN = {z['po']: z['name'] for z in g.get('zones', []) if z.get('po')}
    for zc in ((load('big_fish.json').get('ranking') or {}).get('zone_checks') or [])[::-1]:
        lab = lambda k: f"{MONTHS[k % 100 - 1][:3]} {k // 100}"
        sections.append({'title': f"Did the zone forecast hold? 6 kg+ in {lab(zc['month'])}", 'cols': ['Zone', 'kt', 'Forecast', 'Actual', 'Gap'],
                         'rows': [[ZN.get(r['po']) or f"Zone {r['po']}", f"{r['harvest_t'] / 1000:.1f}", f"{r['forecast_share6']:.0f} %", f"{r['actual_share6']:.0f} %",
                                   f"{round(r['forecast_share6']) - round(r['actual_share6']):+d} pt"] for r in zc['zones']]
                                 + [['Norway', '', f"{zc['norway']['forecast_share6']:.0f} %", f"{zc['norway']['actual_share6']:.0f} %", f"{zc['norway']['forecast_share6'] - zc['norway']['actual_share6']:+.0f} pt"]],
                         'note': f"Share of the zone's harvest at 6 kg+ gutted, forecast with the {lab(zc['made_from'])} register, against the register. Average gap {zc['mean_gap_pts']:.1f} points "
                                 f"({zc['mean_gap_last_year_rule_pts']:.1f} if we had simply copied last year). The register gives sizes by zone only: nothing is published by farmer, so farmers are no longer shown."})
    if W.get('growth'):
        Gm = W['growth'][-12:]
        charts.append({'title': 'Growth per degree-day (TGC) by month', 'series': [['2019–2025 average', '#c9cdd6'], ['this year', '#185FA5']],
                       'groups': [{'label': x['label'], 'vals': [x['tgc_2019_2025'], x['tgc']]} for x in Gm],
                       'note': 'The first thing to watch at each register. The forecast assumes this winter grows like the last one; the summary gives the figures if growth falls back to the grey bars.'})
    if W.get('bands'):
        wk = W.get('week') or {}
        sections.append({'title': 'Sea temperature and growth of fish of 3 kg and more', 'cols': ['Sea', 'g a day', 'Against best', 'Deaths a month'],
                         'rows': [[f"{b['lo']}–{b['hi']} °C", f"{b['g_day']:.1f}", 'best' if b['vs_best'] == 0 else f"{b['vs_best']:+d} %", f"{b['mort']:.1f} %"] for b in W['bands']],
                         'note': f"Every zone and month since 2018. Two thresholds: above {W['meta']['hot_c']:g} °C and below {W['meta']['cold_c']:g} °C big fish grow clearly less. "
                                 + (f"Week {wk['week']}: zones run from {wk['zone_min']} to {wk['zone_max']} °C; {wk['cold_pct']:.0f} % of the 3 kg+ stock is below {W['meta']['cold_c']:g} °C and {wk['hot_pct']:.0f} % above {W['meta']['hot_c']:g} °C. " if wk.get('cold_pct') is not None else '')
                                 + 'Averages by zone with surface temperature: an association, not a proven cause.'})
    return view('NO', 'Norway', 'production.html', G['meta'].get('generated'), f"register to {g['register']}",
                'after each monthly register', None, gen=g, intro='', key_figure=head, charts=charts, sections=sections,
                method=('Biomass register (Fiskeridirektoratet), zone x generation x month; BarentsWatch sea temperature; '
                        'Mattilsynet grades; SSB and spot prices for the checks. Sizes are estimated from average weights.'))


BUILDERS['no_gen'] = no_generations


def big_fish_view():
    """Monde, page Big fish : 5 et 6 kg+ par pays et par trimestre (data/big_fish_global.json), bloc 'big' dessine par l'app."""
    B = load('big_fish_global.json')
    cs = []
    for c in B['countries']:
        cs.append({k: c.get(k) for k in ('id', 'name', 'color', 'quality', 'method', 'years6', 'years5', 'groups6', 'groups5',
                                         'brief', 'brief_by', 'brief_date', 'whole')})
    big = {'year': B['meta']['year'], 'note': B['meta']['note'], 'insight': B['insight'], 'years': B['years'],
           'forecast_years': B['forecast_years'], 'estimate_years': B['estimate_years'], 'total': B['total'], 'countries': cs}
    return view('global', 'World', 'production.html', B['meta']['built'], 'latest of each source', 'with each new register or customs month',
                None, big=big, intro='',
                method=('Thousand tonnes gutted. Faroe Islands: measured (weekly harvest by size, HFS). Norway: biomass register. '
                        'Chile: Subpesca harvest and customs calibres. Iceland: MAST farm reports. Scotland: official yearly survey, rough. '
                        'Canada: theoretical, no size statistics exist (DFO farm cycles and a growth curve). '
                        'Forecasts run to the second quarter of next year; the second half is carried at the same rate.'))


BUILDERS['big6'] = big_fish_view


def route_view():
    import route_matrix
    return route_matrix.build(load, trade_records, ym_shift, ym_label, view)


BUILDERS['routes'] = route_view


def intelligence_view():
    trade = load('market_balance.json')
    guide = load('market_access_manual.json')
    meta = trade['meta']
    regions = trade['markets']
    markets = trade['asia'] + [m for m in regions if m['name'] == 'United States']
    if not markets:
        raise ValueError('No destination data')

    def rising(m):
        return m.get('vol') is not None and m.get('price') is not None and m['vol'] >= 3 and m['price'] >= 3

    def persistent(m):
        return rising(m) and (m.get('vol_12m') or 0) > 0 and (m.get('price_12m') or 0) > 0

    def rate(v):
        return '—' if v is None else f'{v:+.1f}%'

    def supply(m):
        if not m['kt']:
            return 'Volume unavailable'
        return ' · '.join(f"{o['origin']} {o['kt']:.1f} kt ({o['kt']/m['kt']:.0%})"
                          for o in m['origins']) or 'Origin unavailable'

    ordered = sorted(markets, key=lambda m: (persistent(m), rising(m), m['kt']), reverse=True)
    leads = [m for m in ordered if rising(m)]
    confirmed = [m['name'] for m in leads if persistent(m)]
    lead = ('Both volume and unit value rose on both horizons in ' + ', '.join(confirmed) + '.'
            if confirmed else 'No destination clears the short-term screen with growth on both annual measures.')
    story = [lead, 'The screen requires at least 3% growth in both volume and unit value over three months against last year. Check the twelve-month trend before prioritising a destination.',
             'Compare product mix and re-exports before inferring consumer demand. Check access for the actual origin, plant and product before quoting.']
    tiles = [[m['name'], f"{m['kt']:.1f} kt", f"Volume {rate(m['vol'])} · €/kg {rate(m['price'])}"] for m in leads[:3]]
    sections = []
    for title, items in [('Destinations', ordered), ('Regions and US benchmark', regions)]:
        sections.append(dict(title=title+' · '+meta['months'], cols=['Market', 'kt', 'Vol.', '€/kg Δ', '12m vol.', '12m €/kg Δ'],
                             rows=[[m['name'], f"{m['kt']:.1f}", *[rate(m.get(k)) for k in ('vol','price','vol_12m','price_12m')]] for m in items],
                             note='Year-on-year changes. The twelve-month window includes the latest three months. Regions overlap with destinations. Do not sum the tables.'))
    areas = [m for m in regions if m['name'] != 'United States']
    routes, checks, links = [], [], []
    for m in ordered + areas:
        name = m['name']
        routes.append(dict(label=name, value=f"{m['kt']:.1f} kt", sub=supply(m)))
        if name in guide['checks']:
            agency, check, url = guide['checks'][name]
            checks.append(dict(label=name, value=agency, sub=check))
            links.append([name+' · '+agency, url])
        else:
            checks.append(dict(label=name, value='Open', sub='Check the specific destination. No access review for this aggregate or route.'))
    rankings = [dict(title='Supplying basins · '+meta['months'], icon='shippingbox.fill', rows=routes,
                     note='Selected origins only. Shares use the destination total. Rounding and smaller suppliers can leave a gap.'),
                dict(title='Entry checks · reviewed '+guide['reviewed'], icon='doc.text', rows=checks,
                     note='Selected checks only. Verify tariff code, origin preference, duties, sanitary restrictions and current certificates with the authorities linked below.')]
    return view('markets', 'Market Intelligence', 'production.html', meta['generated'], meta['months'],
                'with market balance updates, access checks reviewed separately',
                dict(label=f"Markets passing the three-month screen out of {len(markets)} destinations", value=len(leads),
                     unit='', change=None, cur=None, cur_label=''),
                tiles=tiles, summary=story, keep_intro=True, intro=lead, sections=sections, rankings=rankings, links=links,
                method=meta['method']+' '+meta['unit']+'. '+ ' '.join(meta['limits'])+
                ' Countries are ordered by the two-horizon screen, then the three-month screen, then volume. Only reported origins with at least 2% share and comparable records are listed. Rounded flows. No margin or access guarantee.')


BUILDERS['intelligence'] = intelligence_view


def market_balance_view():
    """Marches, page Market balance : qui tire, qui pousse, et la tendance de prix en Europe et aux Etats-Unis
    (data/market_balance.json, scripts/build_market_balance.py). Tout en blocs generiques : aucune mise a jour de l'app."""
    M = load('market_balance.json')
    if not M:
        return None
    sg = lambda v, u=' %': '–' if v is None else f'{v:+.0f}{u}'
    eu, us, w = M['europe'], M['usa'], M['world']
    arrow = {'up': 'up', 'slightly up': 'up', 'down': 'down', 'slightly down': 'down', 'flat': 'timing'}
    head = {'label': f"World market, {M['meta']['months']}: Atlantic salmon shipped, change on a year earlier", 'value': w['vol'], 'unit': '%',
            'change': None, 'cur': None, 'cur_label': f"prices {sg(w['price'])} in euros"}
    tiles = [['Europe, next 2 months', eu['direction'].capitalize(), f"{eu['price_eur_kg']:.2f} €/kg in {eu['price_month']}"],
             ['United States, next 2 months', us['direction'].capitalize(), f"whole {us['whole_usd_kg']:.2f} $/kg in {us['to']}"]]
    mk = {m['name']: m for m in M['markets']}
    story = [f"World: {w['kt']:.0f} kt shipped in {M['meta']['months']}, {sg(w['vol'])} on a year, at prices {sg(w['price'])} in euros: {w['reading']}."]
    for n in ('Europe', 'United States', 'Asia', 'Latin America'):
        m = mk.get(n)
        if m:
            o = ', '.join(f"{x['origin']} {sg(x['vol'])}" for x in m['origins'][:3])
            story.append(f"{n} ({m['share']} % of the volume): volume {sg(m['vol'])}, price {sg(m['price'])}: {m['reading']}. By origin: {o}.")
    cn = next((a for a in M['asia'] if a['name'] == 'China'), None)
    if cn:
        story.append(f"China takes {cn['kt']:.0f} kt of the {mk['Asia']['kt']:.0f} kt going to Asia: volume {sg(cn['vol'])} over three months ({sg(cn['vol_12m'])} over twelve), price {sg(cn['price'])}. "
                     + ', '.join(f"{x['origin']} {sg(x['vol'])}" for x in cn['origins'][:3]) + '.')
    af = M.get('asia_focus') or {}
    fq = af.get('quarters') or []
    if fq and fq[-1].get('china_add') is not None:
        x = fq[-1]
        past = [y['china_add'] for y in fq[:-1] if y.get('china_add') is not None][-4:]
        ref = sum(past) / len(past) if past else None
        # la phrase change a chaque mise a jour : la Chine tire-t-elle encore ?
        if x['china_add'] < 0:
            verdict = f"China is buying less: {x['china_add']:+.1f} kt in {x['q']} against a year earlier."
        elif ref and x['china_add'] < 0.35 * ref:
            verdict = f"China is no longer pulling: {x['china_add']:+.1f} kt in {x['q']}, against {ref:+.0f} kt a quarter on average over the year before."
        elif ref and x['china_add'] < 0.8 * ref:
            verdict = f"China is slowing: {x['china_add']:+.1f} kt in {x['q']}, against {ref:+.0f} kt a quarter on average over the year before."
        else:
            verdict = f"China is still pulling: {x['china_add']:+.1f} kt in {x['q']}" + (f", against {ref:+.0f} kt a quarter on average over the year before." if ref else '.')
        story.insert(0, 'Is China still pulling? ' + verdict + f" It bought {x['china']:.0f} kt, {x['china_share']:.1f} % of world shipments.")
        story.append(f"Asia in real volume, {x['q']}: {x['asia']:.0f} kt, of which China {x['china']:.0f} kt. On a year China took {x['china_add']:+.1f} kt and Asia {x['asia_add']:+.1f} kt, when the world shipped {x['world_add']:+.0f} kt more. "
                     f"China is {x['china_share']:.1f} % of world shipments ({x['china_share_ly']:.1f} % a year earlier), Asia {x['asia_share']:.1f} %.")
    bf = M.get('big_fish') or {}
    for sc in bf.get('scenarios') or []:
        c = sc['cases']
        story.append(f"Big fish, {sc['q']}: Norway should harvest {sc['six']:.0f} kt of 6 kg+, {sc['extra']:+.0f} kt on a year. If China only stays flat, {c[1]['to_place']:.0f} kt more big fish must find a buyer in Europe and the United States; "
                     f"at its present pace ({sg(sc['china_pace'])}) still {c[0]['to_place']:.0f} kt; at −15 %, {c[2]['to_place']:.0f} kt.")
    cu = M.get('currency') or {}
    cp = cu.get('price') or {}
    if all(c in cp for c in ('NOK', 'EUR', 'USD')):
        story.append(f"Currency: over weeks {cu['weeks']} the Norwegian export price is {sg(cp['EUR']['chg'])} in euros and {sg(cp['USD']['chg'])} in dollars on a year, but {sg(cp['NOK']['chg'])} in kroner. "
                     f"The krone is {sg(cu['nok_vs_eur'])} against the euro and {sg(cu['nok_vs_usd'])} against the dollar: what buyers pay and what a farmer paid in kroner receives are not the same story.")
    grey, blue = '#c9cdd6', '#185FA5'
    charts = [{'title': f"Volume received by market, {M['meta']['months']}, change on a year earlier, %", 'series': [['12 months', grey], ['3 months', blue]],
               'groups': [{'label': m['name'], 'vals': [m['vol_12m'], m['vol']]} for m in M['markets']], 'dec': 0,
               'note': 'Whole-fish equivalent, exports of the seven producing countries by destination.'},
              {'title': 'Price paid by market, change on a year earlier, % (euros)', 'series': [['12 months', grey], ['3 months', blue]],
               'groups': [{'label': m['name'], 'vals': [m['price_12m'], m['price']]} for m in M['markets']], 'dec': 0,
               'note': 'Value divided by volume, in euros: the krone and dollar effects are taken out. A rising volume with a rising price means demand pulls.'},
              *([{'title': 'Extra volume bought on a year, thousand tonnes', 'series': [['China', '#D85A30'], ['Rest of Asia', blue]],
                  'groups': [{'label': x['q'], 'vals': [x['china_add'], round(x['asia_add'] - x['china_add'], 1)]} for x in fq if x.get('china_add') is not None], 'dec': 1,
                  'note': 'Thousand tonnes more than the same quarter a year earlier. A shrinking bar is a market that absorbs less new fish; below zero, it buys less.'}] if fq else []),
              *([{'title': 'Focus Asia: volume by quarter, thousand tonnes', 'series': [['China', '#D85A30'], ['Rest of Asia', blue]],
                  'groups': [{'label': x['q'], 'vals': [x['china'], x['rest_asia']]} for x in fq], 'dec': 0,
                  'note': 'Real volumes, all producing countries together. China and the rest of Asia side by side; their sum is Asia.'},
                 {'title': 'Share of world shipments, %', 'series': [['China', '#D85A30'], ['Asia', blue]],
                  'groups': [{'label': x['q'], 'vals': [x['china_share'], x['asia_share']]} for x in fq], 'dec': 1,
                  'note': 'What China and Asia weigh in everything the seven producing countries export.'},
                 {'title': f"China by origin, {af['china_by_origin_q']}, thousand tonnes", 'series': [['a year earlier', grey], ['this year', '#D85A30']],
                  'groups': [{'label': o['origin'], 'vals': [o['kt_ly'], o['kt']]} for o in af['china_by_origin']], 'dec': 1,
                  'note': 'The one market every basin can ship to: who gains and who gives up room.'}] if fq else []),
              {'title': 'Atlantic salmon shipped to Asia by month, thousand tonnes', 'series': [['a year earlier', grey], ['this year', blue]],
               'groups': [{'label': a['label'], 'vals': [a['kt_ly'], a['kt']]} for a in M['asia_months']], 'dec': 1,
               'note': 'China, Hong Kong, Japan, South Korea, Thailand, Vietnam, Taiwan, Singapore and others, from the exporters\' statistics.'},
              {'title': f"Supply by origin, {M['meta']['months']}, change on a year earlier, %", 'series': [['12 months', grey], ['3 months', blue]],
               'groups': [{'label': s['origin'], 'vals': [s['vol_12m'], s['vol']]} for s in M['supply']], 'dec': 0, 'note': 'Exports of each producing country, Atlantic salmon.'}]
    nb = M.get('netback') or {}
    cc = (load('china_customs.json') or {}).get('months') or []
    if nb.get('months'):
        last = nb['months'][-1]
        charts.insert(1, {'title': 'Norwegian salmon: price at the Norwegian border by market, € per kg', 'series': [['Europe', blue], ['China', '#D85A30'], ['United States', '#1D9E75']],
                          'groups': [{'label': x['label'][:3] + ' ' + x['label'][-2:], 'vals': [x['europe'], x['china'], x['usa']]} for x in nb['months'][-6:]], 'dec': 2,
                          'note': f"Fresh whole fish, freight and duties not included, so the three markets compare. Since {nb['years'][0]['year']}, Europe paid as much as China or more in {len(nb['eu_above_china'])} months out of {nb['n']}"
                                  + (f" ({', '.join(nb['eu_above_china'])})" if nb['eu_above_china'] else '') + '. ' + nb['note']})
    sx = nb.get('six') or {}
    if sx.get('bands'):
        charts.insert(2, {'title': 'What the China premium hangs on: premium over Europe by share of 6 kg+ in the Norwegian harvest, € per kg', 'series': [['premium', '#D85A30']],
                          'groups': [{'label': b['label'], 'vals': [b['premium']]} for b in sx['bands']], 'dec': 2,
                          'note': f"{sx['from']} to {sx['to']} ({sx['n']} months; correlation {sx['corr']:+.2f}). The more big fish Norway harvests, the less China pays above Europe: the premium is a big-fish scarcity premium, "
                                  'not a Chinese one. A reading of two years, not a law.'})
    if cc:
        charts.insert(2, {'title': 'China, own customs: fresh Atlantic salmon imported by month, thousand tonnes', 'series': [['a year earlier', grey], ['this year', '#D85A30']],
                          'groups': [{'label': x['label'][:3], 'vals': [round((x['fresh_t_ly'] or 0) / 1000, 1), round(x['fresh_t'] / 1000, 1)]} for x in cc[-6:]], 'dec': 1,
                          'note': f"Chinese customs, all origins, to {cc[-1]['label']}: about three weeks after the month, faster than the exporters' statistics. Exported by hand from stats.customs.gov.cn."})
    sections = [{'title': f"Markets, {M['meta']['months']} against a year earlier", 'cols': ['Market', 'kt', 'Volume', 'Price', 'Reading'],
                 'rows': [[m['name'], f"{m['kt']:.0f}", sg(m['vol']), sg(m['price']), m['reading']] for m in M['markets'] + [w]],
                 'note': 'Reading: demand pulls = more volume at a higher price; supply pushed = more volume at a lower price; shortage = less volume at a higher price; weak demand = less of both.'},
                *([{'title': 'Focus Asia: real volumes by quarter', 'cols': ['Quarter', 'Asia kt', 'China kt', 'China added', 'China share'],
                    'rows': [[x['q'], f"{x['asia']:.0f}", f"{x['china']:.0f}", '–' if x['china_add'] is None else f"{x['china_add']:+.1f} kt", f"{x['china_share']:.1f} %"] for x in reversed(fq)],
                    'note': 'China added = thousand tonnes more than the same quarter a year earlier. China share = part of world shipments. ' + af['note']}] if fq else []),
                *([{'title': 'Norwegian salmon at the Norwegian border, € per kg, by year', 'cols': ['Year', 'Europe', 'China', 'USA', 'Freight to China'],
                    'rows': [[str(y['year']) + ('' if y['months'] == 12 else f" ({y['months']} m)"), f"{y['europe']:.2f}", f"{y['china']:.2f}", f"{y['usa']:.2f}", '–' if y['freight'] is None else f"{y['freight']:.2f}"] for y in reversed(nb['years'])],
                    'note': nb['note']}] if nb.get('years') else []),
                *([{'title': 'China premium and big fish, month by month', 'cols': ['Month', '6 kg+ share', 'Premium'],
                    'rows': [[m['label'], f"{m['share6']:.0f} %", f"{m['premium']:+.2f} €"] for m in reversed(sx['months'])],
                    'note': 'Share of fish of 6 kg and more in the Norwegian harvest (register); premium = Norwegian border price to China minus to Europe.'}] if sx.get('months') else []),
                *([{'title': f"Other basins, {nb['origins_year']}: price leaving the country, € per kg", 'cols': ['Origin', 'To Europe', 'To China', 'Premium', 'China kt'],
                    'rows': [[o['origin'], '–' if o['europe'] is None else f"{o['europe']:.2f}", f"{o['china']:.2f}", '–' if o['europe'] is None else f"{o['china'] - o['europe']:+.2f}", f"{o['china_kt']:.1f}"] for o in nb['origins']],
                    'note': "Fresh whole fish, each country's own export statistics, year to date. Chile and Australia send almost no fresh fish to Europe."}] if nb.get('origins') else []),
                *([{'title': f"Freight to the United States as declared to US customs, {nb['us_freight_year']}, $ per kg", 'cols': ['Origin', 'kt', 'Value', 'Freight', 'Duty'],
                    'rows': [[o['origin'], f"{o['kt']:.1f}", f"{o['value']:.2f}", f"{o['freight']:.2f}", f"{o['duty']:.2f}"] for o in nb['us_freight']],
                    'note': 'Fresh whole Atlantic salmon, US Census Bureau, year to date. Value = customs value before freight and duty; freight = freight and insurance charges declared; duty = duties calculated. A measurement, not an estimate.'}] if nb.get('us_freight') else []),
                *([{'title': f"China, own customs: who sold in {cc[-1]['label']}", 'cols': ['Origin', 'Tonnes', 'Share', '$ per kg on arrival'],
                    'rows': [[o, f"{v['t']:,}".replace(',', ' '), f"{v['share']:.0f} %", f"{v['usd_kg']:.2f}"] for o, v in list(cc[-1]['origins'].items())[:7]],
                    'note': f"Fresh Atlantic salmon, {cc[-1]['fresh_t'] / 1000:.1f} kt in all at {cc[-1]['usd_kg']:.2f} $ per kg on arrival (freight included); frozen whole fish on top: {cc[-1]['frozen_t'] / 1000:.1f} kt."}] if cc else []),
                {'title': 'Asia, country by country', 'cols': ['Country', 'kt', 'Volume', '12 months', 'Price'],
                 'rows': [[a['name'], f"{a['kt']:.1f}", sg(a['vol']), sg(a['vol_12m']), sg(a['price'])] for a in M['asia'][:10]],
                 'note': 'Three months, then twelve. Main suppliers: ' + '; '.join(f"{a['name']}: " + ', '.join(f"{x['origin']} {x['kt']:.1f} kt ({sg(x['vol'])})" for x in a['origins'][:3]) for a in M['asia'][:4]) + '.'},
                *([{'title': 'Norwegian big fish: what Asia takes, what is left', 'cols': ['Quarter', '6 kg+', 'To China', 'To Asia', 'Left'],
                    'rows': [[b['q'], f"{b['six']:.0f} ({b['six_ly']:.0f})", f"{b['china']:.0f} ({b['china_ly']:.0f})", f"{b['asia']:.0f} ({b['asia_ly']:.0f})", f"{b['left']:.0f} ({b['left_ly']:.0f})"] for b in bf['quarters']],
                    'note': 'Thousand tonnes; in brackets, the same quarter a year earlier. Left = 6 kg+ harvested minus fresh whole fish shipped to Asia. ' + bf['note']}] if bf.get('quarters') else []),
                *[{'title': f"{sc['q']}: where the extra big fish goes", 'cols': ['If', 'China buys', 'Absorbs', 'Extra to place', 'Left'],
                   'rows': [[x['label'], f"{x['china']:.0f} kt", f"{x['absorbed']:+.0f} kt", f"{x['to_place']:.0f} kt", f"{x['left']:.0f} kt"] for x in sc['cases']],
                   'note': f"Forecast: {sc['six']:.0f} kt of 6 kg+ against {sc['six_ly']:.0f} kt a year earlier ({sc['extra']:+.0f} kt). China bought {sc['china_ly']:.0f} kt of Norwegian fresh whole salmon in the same quarter a year earlier; "
                           f"left for the other markets then: {sc['left_ly']:.0f} kt. Chinese purchases from Norway run {sg(bf['china_3m'])} over the three months to {bf['china_3m_to']}."} for sc in (bf.get('scenarios') or [])],
                *([{'title': f"Currency: the same fish, three prices (weeks {cu['weeks']})", 'cols': ['Currency', 'Now', 'A year earlier', 'Change'],
                    'rows': [['Kroner per kg (what the farmer gets)', f"{cp['NOK']['now']:.2f}", f"{cp['NOK']['ly']:.2f}", sg(cp['NOK']['chg'])],
                             ['Euros per kg (what Europe pays)', f"{cp['EUR']['now']:.2f}", f"{cp['EUR']['ly']:.2f}", sg(cp['EUR']['chg'])],
                             ['Dollars per kg', f"{cp['USD']['now']:.2f}", f"{cp['USD']['ly']:.2f}", sg(cp['USD']['chg'])],
                             ['Kroner for 1 euro', f"{cu['nok_per_eur'][0]:.2f}", f"{cu['nok_per_eur'][1]:.2f}", f"krone {sg(cu['nok_vs_eur'])}"],
                             ['Kroner for 1 dollar', f"{cu['nok_per_usd'][0]:.2f}", f"{cu['nok_per_usd'][1]:.2f}", f"krone {sg(cu['nok_vs_usd'])}"],
                             ['Dollars for 1 euro', f"{cu['usd_per_eur'][0]:.3f}", f"{cu['usd_per_eur'][1]:.3f}", f"dollar {sg(cu['usd_vs_eur'])}"]],
                    'note': f"Norwegian export price of fresh salmon (SSB, weekly), converted at the monthly average rate; rates of {cu['fx_month']} against a year earlier. "
                            'All prices on this page are in euros so that markets compare. A farmer selling in kroner, or in dollars from Chile or the Faroes, earns what his own currency says, not what the buyer pays. '
                            'Faroese and Danish kroner are pegged to the euro: for them the euro line is the right one.'}] if all(c in cp for c in ('NOK', 'EUR', 'USD')) else []),
                {'title': 'Europe: why this price lean', 'cols': ['Signal', 'Now', 'What it has meant'], 'rows': [[s['name'], s['value'], s['means']] for s in eu['signals']], 'note': eu['limit']},
                {'title': 'Norwegian biomass and the price two months later (2019–2026)', 'cols': ['Biomass on a year', 'Price on a year', 'Price up', 'Months'],
                 'rows': [[b['label'], f"{b['price']:+d} %", f"{b['up_pct']} %", str(b['n'])] for b in eu['bands']],
                 'note': 'Norwegian export price of fresh salmon in euros. The only signal that runs ahead of the price in our tests.'},
                {'title': 'United States: why this price lean', 'cols': ['Signal', 'Now', 'What it means'], 'rows': [[s['name'], s['value'], s['means']] for s in us['signals']], 'note': us['limit']}]
    drivers = [[arrow[eu['direction']], f"Europe: price lean {eu['direction']} over the next two months",
                '; '.join(f"{s['name'].lower()}: {s['value']}" for s in eu['signals'][:3]) + '.'],
               [arrow[us['direction']], f"United States: price lean {us['direction']} over the next two months",
                '; '.join(f"{s['name'].lower()}: {s['value']}" for s in us['signals'][:4]) + '.']]
    return view('markets', 'Markets · Balance', 'production.html', M['meta']['generated'], f"exports to {M['meta']['to_label']}", 'every month, with each customs release',
                head, tiles=tiles, summary=story, charts=charts, sections=sections, drivers=drivers,
                intro='Who is pulling and who is pushing on the world salmon market, read from what each market receives and what it pays, '
                      'and where prices lean over the next two months in Europe and the United States.',
                method=M['meta']['method'] + ' ' + M['meta']['unit'].capitalize() + '. Limits: ' + ' '.join(M['meta']['limits'])
                       + ' Latest month by origin: ' + ', '.join(f'{k} {v}' for k, v in M['meta']['last_by_origin'].items()) + '.')


BUILDERS['balance'] = market_balance_view


CATEGORIES = [
    ('home', 'This week', 'sparkles', [('home', 'This week', 'sparkles', None)]),
    ('news', 'News', 'newspaper.fill', [('news_all', 'This week', NEWS, None),
                                        ('global', 'Supply 2027', 'globe.europe.africa.fill', 'outlook_global.json'),
                                        ('big6', 'Big fish', 'fish.fill', None)]),
    ('norway', 'Norway', 'n.circle.fill', [('now_no', 'Now', NOW, None),
                                           ('no', 'Outlook', OUTLOOK, 'outlook_no.json'),
                                           ('no_gen', 'Generations', 'fish.fill', None),
                                           ('no_health', 'Fish health', 'cross.case.fill', None),
                                           ('temp_no', 'Sea temp.', TEMP, None),
                                           ('news_no', 'News', NEWS, None)]),
    ('chile', 'Chile', 'c.circle.fill', [('now_cl', 'Now', NOW, None),
                                         ('cl', 'Outlook', OUTLOOK, 'outlook_cl.json'),
                                         ('temp_cl', 'Sea temp.', TEMP, None),
                                         ('news_cl', 'News', NEWS, None)]),
    ('scotland', 'Scotland', 's.circle.fill', [('now_gb', 'Now', NOW, None),
                                               ('gb', 'Outlook', OUTLOOK, 'outlook_gb.json'),
                                               ('gb_mortality', 'Mortality', 'cross.case.fill', None),
                                               ('gb_stocking', 'Stocking', 'arrow.down.to.line', None),
                                               ('gb_smolts', 'Smolts', 'drop.fill', None),
                                               ('gb_wellboats', 'Wellboats', BOAT, None),
                                               ('temp_gb', 'Sea temp.', TEMP, None),
                                               ('news_gb', 'News', NEWS, None)]),
    ('faroe', 'Faroe Islands', 'f.circle.fill', [('now_fo', 'Now', NOW, None),
                                                 ('fo', 'Outlook', OUTLOOK, 'outlook_fo.json'),
                                                 ('fo_wellboats', 'Wellboats', BOAT, None),
                                                 ('temp_fo', 'Sea temp.', TEMP, None),
                                                 ('news_fo', 'News', NEWS, None)]),
    ('canada', 'Canada', 'leaf.fill', [('now_ca', 'Now', NOW, None),
                                       ('ca', 'Outlook', OUTLOOK, 'outlook_ca.json'),
                                       ('ca_wellboats', 'Wellboats', BOAT, None),
                                       ('temp_ca', 'Sea temp.', TEMP, None),
                                       ('news_ca', 'News', NEWS, None)]),
    ('iceland', 'Iceland', 'i.circle.fill', [('now_is', 'Now', NOW, None),
                                             ('is_bio', 'Biology', 'heart.text.square.fill', None),
                                             ('temp_is', 'Sea temp.', TEMP, None),
                                             ('news_is', 'News', NEWS, None)]),
    ('tasmania', 'Tasmania', 't.circle.fill', [('now_au', 'Now', NOW, None),
                                               ('au_bio', 'Biology', 'heart.text.square.fill', None),
                                               ('temp_au', 'Sea temp.', TEMP, None),
                                               ('news_au', 'News', NEWS, None)]),
    ('biology', 'Biology', 'leaf.fill', [('bio', 'By basin', 'heart.text.square.fill', None),
                                         ('bio_events', 'Events', 'exclamationmark.triangle.fill', None),
                                         ('bio_disease', 'Disease', 'microbe.fill', None),
                                         ('bio_temp', 'Sea temp.', TEMP, None)]),
    ('markets', 'Markets', 'chart.line.uptrend.xyaxis', [('balance', 'Balance', 'scalemass.fill', None),
                                                         ('intelligence', 'Market Intelligence', 'globe', None),
                                                         ('routes', 'Trade routes', 'shippingbox.fill', None),
                                                         ('markets', 'World trade', 'globe.americas.fill', None),
                                                         ('no_spot', 'Norway price', 'chart.line.uptrend.xyaxis', None),
                                                         ('us_prices', 'US imports', 'shippingbox.fill', None)]),
]


# Drapeau et couleurs (debut et fin du degrade de l'en-tete) de chaque categorie.
LOOK = {'home': ('✨', '#1f9a6d', '#0a4a37'), 'news': ('📰', '#1f9a6d', '#0a4a37'), 'norway': ('🇳🇴', '#BA0C2F', '#00205B'),
        'chile': ('🇨🇱', '#D52B1E', '#0039A6'), 'scotland': ('🏴󠁧󠁢󠁳󠁣󠁴󠁿', '#1a6fc4', '#002f6c'),
        'faroe': ('🇫🇴', '#1a73c9', '#c8102e'), 'canada': ('🇨🇦', '#e0242b', '#8a0f14'),
        'markets': ('💹', '#c9821a', '#6b3f06'), 'biology': ('🧬', '#2f8f6a', '#0d4a37'),
        'iceland': ('🇮🇸', '#02529C', '#0b2d5c'), 'tasmania': ('🇦🇺', '#1f4e8c', '#0b2a55')}


TILE_RULES = [  # (mots du libelle de la bulle, ecran source, mots du titre du graphique)
    (('spot price',), 'no_spot', ('change on a year',)),
    (('died', 'mortality'), '{b}_mortality', ('last 12 months',)),
    (('died', 'mortality'), 'no_health', ('fish that died',)),
    (('died', 'mortality'), 'now_{b}', ('died',)),
    (('lice treatments',), 'no_health', ('lice treatments',)),
    (('licence capacity stocked',), 'gb_stocking', ('licence capacity',)),
    (('smolts', 'farms stocked'), 'gb_stocking', ('farms stocked',)),
    (('wellboat',), '{b}_wellboats', ('by week', 'by month')),
    (('sea at the farms',), 'temp_{b}', ('by month',)),
    (('us import price',), 'now_{b}', ('us import price',)),
    (('us imports from',), 'now_{b}', ('us imports',)),
    (('coho',), 'now_cl', ('atlantic vs coho',)),
    (('atlantic price',), 'now_cl', ('export price',)),
    (('price, 3', 'price, 6', 'fish of 5'), 'no_spot', ('by fish size',)),
]
FLAG_BASIN = {'🇳🇴': 'no', '🇨🇱': 'cl', '🏴': 'gb', '🇫🇴': 'fo', '🇨🇦': 'ca'}


def _basin_of(sid, label):
    for f, b in FLAG_BASIN.items():
        if label.startswith(f):
            return b
    tail = sid.rsplit('_', 1)[-1]
    if tail in ('no', 'cl', 'gb', 'fo', 'ca'):
        return tail
    return {'gb': 'gb', 'alert': 'gb'}.get(sid.split('_')[0], 'no' if sid.startswith('no_') else '')


def add_details(views):
    """Ajoute a chaque ecran les graphiques a ouvrir en touchant la grande carte ou une bulle.
    « In short » devient l'analyse de la situation (les deux premieres phrases du recit) ; la description de la page
    passe dans « Sources and method »."""
    for sid, v in views.items():
        if not isinstance(v, dict):
            continue
        summ = [x for x in v.get('summary') or [] if x]
        if summ and not sid.startswith('news') and not v.get('keep_intro'):
            about = v.get('intro') or ''
            v['intro'] = ' '.join(summ[:2])
            v['summary'] = summ[2:]
            if about:
                v['method'] = about + ' ' + (v.get('method') or '')
        if not v.get('headline'):
            continue
        det = v.setdefault('details', {})
        if not det.get('hero') and v.get('charts'):
            det['hero'] = v['charts'][:2]
        tiles = []
        for t in v.get('tiles', []):
            label = str(t[0]).lower()
            b = _basin_of(sid, str(t[0]))
            found = []
            for words, src, cwords in TILE_RULES:
                if not any(w in label for w in words):
                    continue
                sv = views.get(src.format(b=b))
                if not sv or sv is v and src.startswith('now_') and False:
                    continue
                for c in sv.get('charts', []):
                    if any(w in c['title'].lower() for w in cwords) and c not in found:
                        found.append(c)
                        break
                if found:
                    break
            tiles.append(found or None)
        det['tiles'] = tiles


def main():
    os.makedirs(OUT, exist_ok=True)
    built, failed, views = set(), [], {}
    for sid, fn in BUILDERS.items():
        path = os.path.join(OUT, sid + '.json')
        try:
            views[sid] = fn()
            built.add(sid)
            print(f'ok  {sid}')
        except Exception:
            failed.append(sid)
            print(f'ERR {sid}', file=sys.stderr)
            traceback.print_exc()
            if os.path.exists(path):                 # garder la derniere version
                built.add(sid)
    views.update(EXTRA_VIEWS)
    built.update(EXTRA_VIEWS)
    try:
        add_details(views)
    except Exception:  # noqa: BLE001
        traceback.print_exc()
    for sid, v in views.items():
        with open(os.path.join(OUT, sid + '.json'), 'w', encoding='utf-8') as f:
            json.dump(v, f, ensure_ascii=False, separators=(',', ':'))
    cats = []
    for tid, title, icon, screens in CATEGORIES:
        items = []
        for sid, stitle, sicon, file in screens:
            if file is None and sid not in built:
                continue
            if file and not os.path.exists(os.path.join(DATA, file)):
                continue
            item = {'id': sid, 'title': stitle, 'icon': sicon, 'file': file or f'app/{sid}.json'}
            if file and file.startswith('outlook_') and sid != 'global':
                item['intro'] = OUTLOOK_INTRO
            items.append(item)
        if items:
            flag, c1, c2 = LOOK.get(tid, ('', '#1f9a6d', '#0a4a37'))
            cats.append({'id': tid, 'title': title, 'icon': icon, 'flag': flag, 'colors': [c1, c2],
                         'screens': items[:7]})
    alerts = [{'id': 'alert_gb_mortality', 'title': 'Scotland mortality report', 'icon': 'bell.badge.fill',
               'file': 'app/alert_gb_mortality.json'}] if 'alert_gb_mortality' in built else []
    manifest = {'version': 3, 'built': TODAY, 'categories': cats, 'alerts': alerts, 'failed': failed}
    with open(os.path.join(OUT, 'manifest.json'), 'w', encoding='utf-8') as f:
        json.dump(manifest, f, ensure_ascii=False, indent=1)
    print(f"manifest: {len(cats)} categories, {sum(len(t['screens']) for t in cats)} screens, failed: {failed or 'none'}")
    # index de recherche du nouveau site (docs/site/), reconstruit a partir des ecrans qu'on vient d'ecrire
    try:
        import build_search_index
        build_search_index.main()
    except Exception as e:
        print(f'ATTENTION index de recherche non reconstruit ({type(e).__name__}: {e})')


if __name__ == '__main__':
    main()
