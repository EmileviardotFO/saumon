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
                links=[['Mortality by farm', 'scotland-mortality.html'], ['Scotland outlook', 'scotland-outlook.html']],
                method=f"{M['meta'].get('note', '')} Source: {M['meta'].get('source', '')}.",
                intro='Each month, every Scottish farm reports the share of its fish that died. Above about 2 % in a '
                      'month is a bad month; above 5 % a farm is in serious trouble. Fewer fish surviving means less '
                      'salmon to sell a few months later.')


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
    v['links'] = [['Canada outlook', 'outlook.html?b=ca']]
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
                'value': r(avg), 'change': None, 'cur': r(navg), 'cur_label': 'usual for the time of year'},
               tiles=[[x[0][:28], f'{fmt(x[1])} °C', (f'{x[1] - x[2]:+.1f} °C vs usual' if x[2] is not None else '')]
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
    return v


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


def situation(code, country, us_origin=None, us_form=0, us_form_name='fresh whole', extra=None):
    tiles, story, charts = [], [], []
    last_data = TODAY
    head = None
    try:
        if code == 'CL':
            head, tsents, tch, ttiles, last_data = chile_card()
            story += tsents
            tiles += ttiles
        else:
            head, tsent, tch, last_data = trade_card(code, country)
            if tsent:
                story.append(tsent)
        charts += tch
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
                'after each data release', head, tiles=tiles[:6], summary=story, charts=charts,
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
        tiles.insert(0, ['Spot price, ' + sp['headline']['label'].split(', ')[1], f"{fmt(sp['headline']['value'], 2)} NOK/kg",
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
    v['news'] = n.get('news', [])[:6]
    return v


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


# ---------------------------------------------------------------- manifeste

# Ecrans generes ici : id -> fonction
BUILDERS = {
    'gb_mortality': gb_mortality, 'gb_stocking': gb_stocking, 'gb_wellboats': gb_wellboats,
    'fo_wellboats': fo_wellboats, 'ca_wellboats': ca_wellboats, 'us_prices': us_prices,
    'no_spot': no_spot, 'no_health': no_health,
    'temp_no': lambda: temp_view('NO', 'temp_no', 'Norway · Sea temperature'),
    'temp_cl': lambda: temp_view('CL', 'temp_cl', 'Chile · Sea temperature'),
    'temp_gb': lambda: temp_view('GB', 'temp_gb', 'Scotland · Sea temperature'),
    'temp_fo': lambda: temp_view('FO', 'temp_fo', 'Faroe Islands · Sea temperature'),
    'temp_ca': lambda: temp_view('CA', 'temp_ca', 'Canada · Sea temperature'),
    'news_all': news_view,
    'news_no': lambda: news_view('NO'), 'news_cl': lambda: news_view('CL'), 'news_gb': lambda: news_view('GB'),
    'news_fo': lambda: news_view('FO'), 'news_ca': lambda: news_view('CA'),
    'alert_gb_mortality': alert_gb_mortality,
    **SITUATIONS,
}
BUILDERS['home'] = home

OUTLOOK_INTRO = ('How much salmon this country should harvest in the coming months and next year, compared with '
                 'last year, and what could change it. Volumes are in thousand tonnes of gutted fish (kt).')

# Categories du menu de gauche (dans l'ordre d'importance) et leurs sections pour la barre du bas (5 au plus).
# Chaque section : (id, titre court, icone SF Symbols, fichier). Fichier None = ecran genere ici.
OUTLOOK = 'chart.bar.fill'
TEMP = 'thermometer.medium'
NEWS = 'newspaper.fill'
BOAT = 'ferry.fill'
NOW = 'waveform.path.ecg'
CATEGORIES = [
    ('home', 'This week', 'sparkles', [('home', 'This week', 'sparkles', None)]),
    ('news', 'News', 'newspaper.fill', [('news_all', 'This week', NEWS, None),
                                        ('global', 'Supply 2027', 'globe.europe.africa.fill', 'outlook_global.json')]),
    ('norway', 'Norway', 'n.circle.fill', [('now_no', 'Now', NOW, None),
                                           ('no', 'Outlook', OUTLOOK, 'outlook_no.json'),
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
                                               ('gb_wellboats', 'Wellboats', BOAT, None)]),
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
    ('markets', 'Markets', 'chart.line.uptrend.xyaxis', [('no_spot', 'Norway price', 'chart.line.uptrend.xyaxis', None),
                                                         ('us_prices', 'US imports', 'shippingbox.fill', None)]),
]


# Drapeau et couleurs (debut et fin du degrade de l'en-tete) de chaque categorie.
LOOK = {'home': ('✨', '#1f9a6d', '#0a4a37'), 'news': ('📰', '#1f9a6d', '#0a4a37'), 'norway': ('🇳🇴', '#BA0C2F', '#00205B'),
        'chile': ('🇨🇱', '#D52B1E', '#0039A6'), 'scotland': ('🏴󠁧󠁢󠁳󠁣󠁴󠁿', '#1a6fc4', '#002f6c'),
        'faroe': ('🇫🇴', '#1a73c9', '#c8102e'), 'canada': ('🇨🇦', '#e0242b', '#8a0f14'),
        'markets': ('💹', '#c9821a', '#6b3f06')}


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
    """Ajoute a chaque ecran les graphiques a ouvrir en touchant la grande carte ou une bulle."""
    for sid, v in views.items():
        if not isinstance(v, dict) or not v.get('headline'):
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
                         'screens': items[:5]})
    alerts = [{'id': 'alert_gb_mortality', 'title': 'Scotland mortality report', 'icon': 'bell.badge.fill',
               'file': 'app/alert_gb_mortality.json'}] if 'alert_gb_mortality' in built else []
    manifest = {'version': 3, 'built': TODAY, 'categories': cats, 'alerts': alerts, 'failed': failed}
    with open(os.path.join(OUT, 'manifest.json'), 'w', encoding='utf-8') as f:
        json.dump(manifest, f, ensure_ascii=False, indent=1)
    print(f"manifest: {len(cats)} categories, {sum(len(t['screens']) for t in cats)} screens, failed: {failed or 'none'}")


if __name__ == '__main__':
    main()
