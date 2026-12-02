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
    out = {'basin': basin, 'name': name, 'page': page,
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
                method=f"{M['meta'].get('note', '')} Source: {M['meta'].get('source', '')}.")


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
                method=S['meta'].get('note', ''))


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
    summary.append('Wellboat calls are an early signal, seen before trade data, not a measure of tonnes: '
                   f'boat size and loads differ. The weekly series starts in {week_label(sorted(weekly)[0])}; '
                   'a year-earlier figure is shown only where the series already existed.')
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
                summary=summary, charts=charts, method=f"{W['meta'].get('note', '')} Source: {W['meta'].get('source', '')}.")


def _group(weekly, weeks, group_of):
    out = defaultdict(int)
    for w in weeks:
        for k, v in weekly.get(w, {}).items():
            out[group_of(k)] += v
    return out


def fo_wellboats():
    W = load('faroe_wellboats.json')
    v = wellboat_view('fo_wellboats', 'Faroe Islands · Wellboats', 'production.html#faroe', W,
                      lambda k: k, 'deliveries to harvest plants', 'Harvest plant')
    v['links'] = [['Faroe Islands outlook', 'outlook.html?b=fo']]
    return v


def ca_wellboats():
    W = load('canada_wellboats.json')
    prov = {'BC': 'British Columbia', 'NB': 'New Brunswick', 'NL': 'Newfoundland', 'NS': 'Nova Scotia'}
    v = wellboat_view('ca_wellboats', 'Canada · Wellboats', 'outlook.html?b=ca', W,
                      lambda k: prov.get(k.split('|')[0], k.split('|')[0]), 'wellboat calls', 'Province')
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
                {'label': f'Wellboat stops at sea farms, {ym_label(full)}, number',
                 'value': cur, 'change': pct(cur, prev), 'cur': prev, 'cur_label': ym_label(ago(full))},
                tiles=[[f'{ym_label(last.strftime("%Y-%m"))} so far', str(tot(last.strftime('%Y-%m'))),
                        f'to {last.day} {MONTHS[last.month - 1]}']],
                summary=[f'{cur} wellboat stops at sea farms in {ym_label(full)}, against {prev} a year earlier.',
                         'A stop is a boat visit within 1.5 km of a farm (AIS). It shows activity at the farms '
                         '(harvest, stocking, treatment), not tonnes.'],
                charts=[{'title': 'Wellboat stops at farms by month, last 12 months vs a year earlier, number',
                         'series': [['a year earlier', LAST], ['this year', CUR]],
                         'groups': [{'label': ym_label(k), 'vals': [tot(ago(k)), tot(k)]} for k in months], 'dec': 0},
                        {'title': f'Wellboat stops by farmer, {ym_label(full)} vs a year earlier, number',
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
                method=f"{U['meta'].get('source', '')}. Forms: HTS10 codes for fresh whole and fresh fillets of "
                       'Atlantic salmon. Prices are customs values per kg (FAS), in US dollars.')


# ---------------------------------------------------------------- manifeste

SCREENS = [
    ('Scotland', 'gb_mortality', 'Mortality', 'cross.case', gb_mortality),
    ('Scotland', 'gb_stocking', 'Stocking', 'arrow.down.to.line', gb_stocking),
    ('Scotland', 'gb_wellboats', 'Wellboats', 'ferry', gb_wellboats),
    ('Faroe Islands', 'fo_wellboats', 'Wellboats', 'ferry', fo_wellboats),
    ('Canada', 'ca_wellboats', 'Wellboats', 'ferry', ca_wellboats),
    ('United States', 'us_prices', 'Import prices', 'dollarsign.circle', us_prices),
]

BASINS = [('no', 'Norway'), ('cl', 'Chile'), ('gb', 'Scotland'), ('fo', 'Faroe Islands'), ('ca', 'Canada')]


def main():
    os.makedirs(OUT, exist_ok=True)
    more, failed = [], []
    for section, sid, title, icon, fn in SCREENS:
        try:
            v = fn()
            with open(os.path.join(OUT, sid + '.json'), 'w', encoding='utf-8') as f:
                json.dump(v, f, ensure_ascii=False, separators=(',', ':'))
            more.append({'id': sid, 'section': section, 'title': title, 'icon': icon, 'file': f'app/{sid}.json'})
            print(f'ok  {sid}')
        except Exception:
            failed.append(sid)
            print(f'ERR {sid}', file=sys.stderr)
            traceback.print_exc()
            if os.path.exists(os.path.join(OUT, sid + '.json')):        # garder la derniere version
                more.append({'id': sid, 'section': section, 'title': title, 'icon': icon, 'file': f'app/{sid}.json'})
    manifest = {'version': 1, 'built': TODAY,
                'home': {'id': 'global', 'title': 'World', 'file': 'outlook_global.json'},
                'basins': [{'id': b, 'title': t, 'file': f'outlook_{b}.json'}
                           for b, t in BASINS if os.path.exists(os.path.join(DATA, f'outlook_{b}.json'))],
                'more': more, 'failed': failed}
    with open(os.path.join(OUT, 'manifest.json'), 'w', encoding='utf-8') as f:
        json.dump(manifest, f, ensure_ascii=False, indent=1)
    print(f"manifest: {len(manifest['basins'])} basins, {len(more)} screens, failed: {failed or 'none'}")


if __name__ == '__main__':
    main()
