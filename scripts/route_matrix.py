"""Public salmon trade by origin, importing market and product, in product weight."""
from collections import defaultdict

EU27 = set('AT BE BG CY CZ DE DK EE ES FI FR GR HR HU IE IT LT LU LV MT NL PL PT RO SE SI SK'.split())


def us_cost(rows):
    # Thousands of dollars divided by tonnes gives dollars per kg.
    if not rows or any(len(r) < 8 or any(r[i] is None or r[i] < 0 for i in (3, 4, 6, 7)) for r in rows):
        return None
    t, v, duty, freight = (sum(r[i] for r in rows) for i in (3, 4, 6, 7))
    if t <= 0 or v <= 0:
        return None
    return dict(rate=round(100*duty/v, 4), duty=round(duty/t, 5), freight=round(freight/t, 5),
                customs=round(v/t, 5), arrival=round((v+duty+freight)/t, 5))


def build(load, trade_records, shift, label, view):
    book = load('route_rates_manual.json')
    checks = load('market_access_manual.json')['checks']
    census = load('us_imports.json')
    exports, _, last = trade_records()
    end = min(last[o] for o in book['origins'])
    us_end = census['meta']['last']
    periods = [[int(shift(k, i)) for i in (-2, -1, 0)] for k in (end, us_end)]
    windows = [' – '.join([label(a[0]), label(a[-1])]) for a in periods]
    flows, charges = defaultdict(float), defaultdict(list)
    for k, o, d, f, t, _ in exports:
        if k in periods[0] and d != 'US' and t > 0:
            flows['EU' if d in EU27 else d, str(f), o] += t
    for row in census['rows']:
        k, o, f, t = row[:4]
        if k in periods[1]:
            key = ('US', str(f), o)
            charges[key].append(row)
            flows[key] += t or 0
    cells, health, summary, us = {}, {}, [], []
    for d, market in book['markets'].items():
        health[d] = checks.get('Europe' if d == 'EU' else market)
        cells[d] = {}
        for f, (name, hs) in book['products'].items():
            idx = book['columns'].index(hs)
            group = cells[d][f] = {}
            for o, origin in book['origins'].items():
                key = d, f, o
                if d == o:
                    continue
                t = flows.get(key)
                row = group[o] = dict(t=round(t, 3) if t else None)
                if d == 'US':
                    row.update(us_cost(charges.get(key)) or {})
                    if row.get('arrival') and o in ('FO', 'NO', 'CL', 'GB', 'CA', 'IS', 'AU'):
                        us.append([name, o, *[f"{row[x]:.2f}" for x in ('customs','duty','freight','arrival')]])
                else:
                    rates = book['rates'].get(d, {}).get(o)
                    row['rate'] = rates[idx] if rates else None
            fo, no = group['FO'], group['NO']
            if d != 'US' and fo.get('rate') is not None and no.get('rate') is not None:
                summary.append([market, name, f"{fo['rate']:g}%", f"{no['rate']:g}%", f"{no['rate']-fo['rate']:+g}"])
    data = dict(book=book, health=health, cells=cells, windows=windows)
    sections = [
        dict(title='United States · USD/kg · '+windows[1], cols=['Product','From','Customs','Duty','Charges','Sum'], rows=us,
             note='Census calculated duty and import charges including freight and insurance. These are period averages. No delivery beyond the port.'),
        dict(title='Reference rates · '+book['edition'], cols=['Market','Product','FO','NO','FO edge (pp)'], rows=summary,
             note='Positive means a lower Faroese rate before quotas. Check product code, origin, effective date and quota balance.'),
        dict(title='Access checks · '+book['checked'], cols=['Market','Authority','Verify'],
             rows=[[book['markets'][d], h[0], h[1]] for d,h in health.items() if h],
             note='Norway-only conditions cannot establish Faroese access. Check facility eligibility and the certificate for the exact product.')]
    links = [['Tariff schedule', book['source']], ['US Census definitions', book['census']], ['Faroes and EU', book['euFO']],
             ['EU ready-to-eat controls', book['rte']], ['EU parasite controls', book['raw']]]
    links += [[book['markets'][d]+' · '+h[0], h[2]] for d,h in health.items() if h]
    return view('markets', 'Trade routes', 'production.html', census['meta']['fetched'],
                'Exports '+windows[0]+' · US '+windows[1], 'with customs updates, manual tariff review', None,
                routes=data, intro='Compare the Faroes with other suppliers for one product at a time.',
                sections=sections, links=links, method='Exports in tonnes of product from national statistics. US imports use Census. Missing observations are not zeros. Export destinations can include processing hubs. UK is a proxy for Scotland. Fillets and smoked salmon can include other salmon species. Whole Norwegian exports cover farmed head-on fish. Reference rates require confirmation before shipment.')
