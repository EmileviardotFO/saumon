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


from pathlib import Path
import datetime as dt
import math
from refresh_route_imports import months, HS
from gacc_monthly import observations

ROOT=Path(__file__).resolve().parents[1]
SOURCES={'US':'US Census','GB':'HMRC','CN':'China Customs · GACC','EU':'Eurostat Comext · EU27'}
URL={'US':'https://www.census.gov/foreign-trade/data/index.html','GB':'https://www.uktradeinfo.com/trade-data/',
     'CN':'http://stats.customs.gov.cn/','EU':'https://ec.europa.eu/eurostat/databrowser/view/ds-045409/default/table?lang=en'}
UN='https://comtradeplus.un.org/TradeFlow?Flows=M&Frequency=M'
ISO={'NOR':'NO','FRO':'FO','GBR':'GB','CHL':'CL','CAN':'CA','ISL':'IS','AUS':'AU'}


def build(load, trade_records, shift, label, view):
    today=dt.datetime.now(dt.timezone.utc).date()
    periods=months(today)
    book=load('route_rates_manual.json')
    for field in ('rates','edition','notes','source'):
        book.pop(field,None)
    access=load('market_access_manual.json')
    census=load('us_imports.json')
    incomplete={tuple(k) for k in census['meta'].get('incomplete_costs',[])}
    cells,health,coverage,us={},{},[],[]
    volumes, costs, mirror = {}, {}, defaultdict(float)
    def add(d,k,f,o,t,src):
        if k not in periods or d not in book['markets'] or o not in book['origins'] or o==d:return
        if not t or not math.isfinite(t) or t<=0 or str(f) not in book['products']:return
        key=d,str(f),k,src
        g=volumes.setdefault(key,{})
        if o in g:raise ValueError('Duplicate origin '+str(key))
        g[o]=t
    for r in census['rows']:
        k,o,f,t=r[:4]
        add('US',k,f,o,t,'US')
        if (k,o,f) not in incomplete and k in periods:
            costs[k,str(f),o]=us_cost([r])
    for k,d,o,f,flow,t,_ in load('national_imports.json')['rows']:
        if d=='GB' and flow==1:add(d,k,f,o,t,'GB')
    for k,f,o,t in observations(ROOT/'data/manual/china_customs',periods):
        add('CN',k,f,o,t,'CN')
    feeds=load('route_imports.json')['feeds']
    for key,feed in feeds.items():
        d,k=key.split('-')
        for f,o,t in feed['rows']:add(d,int(k),f,o,t,'EU' if d=='EU' else 'UN')
    # Use the authenticated feed only when its extractor explicitly retained reported weights.
    observed=set(volumes)
    saved=load('world_imports.json')
    for k,rep,hs,o,kg in saved['meta'].get('reported_routes',[]):
        d={'ISR':'IL','JPN':'JP','IDN':'ID','SGP':'SG','VNM':'VN','THA':'TH','KOR':'KR','HKG':'HK','CHN':'CN'}.get(rep)
        if d and hs in HS and (d, HS[hs], k, 'UN') not in observed:
            add(d,k,HS[hs],ISO.get(o,o),kg/1000,'UN')
    records,_,_=trade_records()
    failed=set(load('national_trade.json')['meta'].get('failed',[]))
    for k,o,d,f,t,_ in records:
        if k in periods and o not in failed and t and t>0:
            mirror['EU' if d in EU27 else d,str(f),o,k]+=t
    status={}
    for d,market in book['markets'].items():
        health[d]=access['checks'].get('Europe' if d=='EU' else market)
        cells[d],status[d]={},{}
        for f,(name,hs) in book['products'].items():
            selected=next(((k,src) for k in periods for src in (d,'UN') if (d,f,k,src) in volumes),None)
            k,src=selected or (None,None)
            info=status[d][f]=dict(month=label(k) if k else '',source=SOURCES.get(src,'UN Comtrade') if k else '',
                                    url=URL.get(src,UN) if k else '',code=({'0':'03021410','1':'03031310'}[f] if src=='CN' else hs))
            group=cells[d][f]={}
            for o in book['origins']:
                if o==d:continue
                t=volumes.get((d,f,k,src),{}).get(o)
                row=group[o]=dict(t=t,rate=0 if d in ('SG','HK') else None)
                for period in periods:
                    if (d,f,o,period) in mirror:
                        row.update(export_t=round(mirror[d,f,o,period],3),export_month=label(period))
                        break
                if d=='US' and t and costs.get((k,f,o)):
                    row.update(costs[k,f,o])
                    us.append([name,info['month'],o,*[f"{row[x]:.2f}" for x in ('customs','duty','freight','arrival')]])
            coverage.append([market,name,info['month'],info['source'],'' if group['FO']['t'] is None else f"{group['FO']['t']:.3f}"])
    data=dict(book=book,health=health,cells=cells,status=status,checked=str(today),
              period=label(periods[-1])+' – '+label(periods[0]),freePortCheck='2026-12-19')
    sections=[dict(title='Latest import observations',cols=['Market','Product','Month','Source','FO t'],rows=coverage,
                   note='Blank means no verified import for this product and month. Export reports are separate.'),
              dict(title='US import costs · USD/kg',cols=['Product','Month','From','Customs','Duty','Charges','Sum'],rows=us,
                   note='Calculated duties and charges include no onward delivery.'),
              dict(title='Access checks · '+access['reviewed'],cols=['Market','Authority','Verify'],
                   rows=[[book['markets'][d],h[0],h[1]] for d,h in health.items() if h],
                   note='Check current requirements for each origin and product.')]
    links=[['Comtrade',UN],['Eurostat',URL['EU']],['US Census',book['census']],['HMRC',URL['GB']]]
    links+=[[book['markets'][d]+' · '+h[0],h[2]] for d,h in health.items() if h]
    return view('markets','Trade routes','production.html',str(today),data['period'],'on source refresh',None,
                routes=data,intro='Latest reported imports by market and product. Missing data are left blank.',
                sections=sections,links=links,method='Only the last two complete calendar months are eligible. For each market and product, compare all origins in the same latest available month. Exports do not fill import gaps. Values are tonnes of product. Fillets and smoked salmon can include other salmon species. UK includes Scotland. Calculated US duty is not a statutory tariff. Source dates differ from the build date.')
