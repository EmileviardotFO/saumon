"""Lecteurs des sources commerciales. Lancement via python3 scripts/bassins/collect.py."""
import csv
import datetime as dt
import io
import math
import re
import zipfile
from pathlib import Path

CA = {
    '03021411': ('atlantic', 'farmed', 'whole', 'fresh_chilled'),
    '03021419': ('atlantic', 'other_than_farmed', 'whole', 'fresh_chilled'),
    '03021420': ('danube', None, 'whole', 'fresh_chilled'),
    '03044110': ('atlantic', None, 'fillet', 'fresh_chilled'),
    '03044190': ('other_salmon', None, 'fillet', 'fresh_chilled'),
    '03031300': ('atlantic_or_danube', None, 'whole', 'frozen'),
    '03048100': ('mixed_salmon', None, 'fillet', 'frozen'),
    '03054100': ('mixed_salmon', None, None, 'smoked'),
}
GB = {
    'Fresh whole': ('03021400', 'atlantic_or_danube'),
    'Frozen whole': ('03031300', 'atlantic_or_danube'),
    'Fresh fillets': ('03044100', 'mixed_salmon'),
    'Frozen fillets': ('03048100', 'mixed_salmon'),
    'Smoked': ('03054100', 'mixed_salmon'),
    'Prepared / preserved': ('16041100', 'salmon_unspecified'),
}
NO = {
    'fersk laks (03021411)': 'fresh_whole',
    'fryst laks (03032201, 03031311)': 'frozen_whole',
    'fersk laksefilet (03041911, 03044100)': 'fresh_fillet',
    'fryst laksefilet (03042910, 03048100)': 'frozen_fillet',
}


def check(ok, reason):
    if not ok:
        raise ValueError(reason)


def table(columns, rows, key, **meta):
    check(rows, 'aucune observation')
    check(len({tuple(r[:key]) for r in rows}) == len(rows), 'clé dupliquée')
    return dict(columns=columns.split(), rows=sorted(rows), latest=max(r[0] for r in rows), **meta)


def cimt(raw, year):
    rows = []
    prefixes = {c[:6] for c in CA}
    with zipfile.ZipFile(io.BytesIO(raw)) as z:
        name, = [n for n in z.namelist() if Path(n).name.startswith('ODPFN016_')]
        last = re.search(r'ODPFN016_(\d{6})', name)[1]
        check(last.startswith(str(year)), 'millésime CIMT')
        with z.open(name) as stream:
            reader = csv.reader(io.TextIOWrapper(stream, encoding='utf-8-sig'))
            header = next(reader)
            check([h.split('/')[0] for h in header] == [
                'YearMonth','HS8','Country','Province','State','Value','Quantity','Unit of Measure'
            ], 'colonnes CIMT')
            for m, h, country, prov, state, value, kg, unit in reader:
                if h[:6] not in prefixes:
                    continue
                check(h in CA and unit == 'KGM', 'SH8 ou unité à qualifier')
                check(m.startswith(str(year)) and m <= last and country and prov, 'période ou route')
                check(kg.isdigit() and value.isdigit(), 'volume ou valeur absent')
                rows.append([m, h, prov, country, state if country == 'US' else '', int(kg), int(value)])
    expected = {f'{year}{i:02}' for i in range(1, int(last[4:])+1)}
    check({r[0] for r in rows if r[1] == '03021411'} == expected, 'mois incomplets')
    return table('month hs8 province country us_state kg CAD', rows, 5,
                 origin='CA', products=CA, product_fields=['species','production','form','preservation'])


def retail(raw):
    rows = []
    with zipfile.ZipFile(io.BytesIO(raw)) as z, z.open('18100245.csv') as stream:
        for d in csv.DictReader(io.TextIOWrapper(stream, encoding='utf-8-sig'), delimiter=';'):
            if d['Produits'] != 'Saumon, par kilogramme' or not d['VALEUR']:
                continue
            check(d['UNITÉ DE MESURE'] == 'Dollars' and d['FACTEUR SCALAIRE'] == 'unités', 'unité détail')
            price = float(d['VALEUR'])
            check(math.isfinite(price) and price > 0, 'prix de détail')
            rows.append([d['PÉRIODE DE RÉFÉRENCE'], d['GÉO'], d['VECTEUR'], price])
    result = table('month market vector CAD_per_kg', rows, 2, species=None, origin=None, form=None)
    check(any(r[0] == result['latest'] and r[1] == 'Canada' for r in rows), 'total national absent')
    return result


def britain(data):
    rows = []
    for month, origin, dest, form, tonnes, value, _ in data['rows']:
        if origin != 'GB':
            continue
        label = data['meta']['forms'][str(form)]
        code, species = GB[label]
        check(dest and all(v is None or (math.isfinite(v) and v >= 0) for v in (tonnes,value)), 'HMRC')
        rows.append([str(month), code, dest, species, label, tonnes or None, value or None])
    result = table('month cn8 country species product tonnes thousand_GBP', rows, 3,
                   reporter='GB', farm_origin=None, production=None)
    check(result['latest'] == str(data['meta']['sources']['GB']['last']), 'période HMRC')
    return result


def norway(text, year, week):
    date = dt.date.fromisocalendar(year, week, 1).isoformat()
    url = text.splitlines()[0].removeprefix('# ')
    check(re.match(r'https://(en|www)\.seafood\.no/', url), 'origine NSC')
    rows, rejects, totals = [], [], {}
    for block in text.split('Norsk eksport av ')[1:]:
        heading, *lines = block.splitlines()
        if 'ørret' in heading or heading.startswith(('andre lakseprodukter','laks hittil i år')):
            continue
        product = NO[re.sub(r"(?<=\d) (?=0[0-9]{7})", ", ", heading.strip())]
        check(re.search(rf'uke 0?{week} {year} Kr/kg', block) and 'FOB-priser norsk grense' in block, 'en-tête NSC')
        for line in lines:
            if line.startswith('Oppsummering'):
                break
            if not line or line.startswith(('Datakilde=','hittil i','===','©','uke ','Mengde ','EU27 ')):
                continue
            fields = re.fullmatch(r'([^\d]+?) ([\d.]+) (\d+,\d{2})(?: [\d.]+ \d+,\d{2}){3}', line)
            if not fields:
                rejects.append([product, re.split(r' [0-9]', line)[0][:60]])
                continue
            market, tonnes, price = fields.groups()
            t = int(tonnes.replace('.', ''))
            if market == 'TOTALT':
                totals[product] = t
            else:
                rows.append([date, product, market, t, float(price.replace(',', '.'))])
    check(set(totals) == set(NO.values()), 'tableau NSC manquant')
    check(any(r[1] == 'fresh_whole' for r in rows), 'aucun marché frais')
    return table('week_start product destination_no tonnes FOB_NOK_kg', rows, 3,
                 origin='NO', species='salmon_unspecified', production=None,
                 url=url, excluded=rejects, totals_tonnes=totals)


def seafish(text):
    m = re.search(r'UK Seafood Export value, volume, price and annual growth by species and group\s+12 months to (\w+ \d{4})', text, re.I)
    check(m, 'table export Seafish absente')
    section = text[m.end():m.end()+700]
    check('Live weight' in section and 'Value £m' in section, 'base de poids Seafish')
    r = re.search(r'Salmon\s+Salmon\s+£([\d.]+)\s+([+-]?[\d.]+)%\s*[▲▼]?\s*([\d,]+)\s+([+-]?[\d.]+)%', section)
    check(r, 'ligne saumon Seafish')
    retail_change = re.search(r'UK salmon retail sales[^.]{0,100}volumes (up|down) ([\d.]+)% over the same period', text)
    return dict(latest=dt.datetime.strptime(m[1], '%B %Y').strftime('%Y-%m'), months=12,
                reporter='GB', species='salmon_unspecified', form=None, farm_origin=None,
                exports_million_GBP=float(r[1]), exports_value_yoy_pct=float(r[2]),
                exports_live_equivalent_tonnes=int(r[3].replace(',', '')), exports_volume_yoy_pct=float(r[4]),
                retail_volume_yoy_pct=(float(retail_change[2]) * (1 if retail_change[1]=='up' else -1)
                                       if retail_change else None))


def mowi(text):
    body = ' '.join(text.split())
    section = re.search(r'Salmon of Scottish origin \(EUR million\) (Q[1-4]) (20\d\d) '
                        r'Q[1-4] 20\d\d YTD 20\d\d YTD 20\d\d Operational revenue '
                        r'.{1,1300}?Contract share ([\d.]+) ?% [\d.]+ ?% [\d.]+ ?% [\d.]+ ?%', body, re.I)
    check(section and 0 <= float(section[3]) <= 100, 'table brute Mowi Ecosse')
    return dict(latest=section[2]+section[1], operator='Mowi', origin='Scotland', species='salmon_unspecified',
                contract_share_pct=float(section[3]))


def formats(raw):
    """Ventilations glissantes Seafish, sans addition aux donnees HMRC."""
    import xml.etree.ElementTree as xml
    rows = []
    with zipfile.ZipFile(io.BytesIO(raw)) as z:
        check(sum(f.file_size for f in z.infolist()) < 180_000_000, 'taille XLSX')
        ss = [''.join(c.itertext()) for c in xml.fromstring(z.read('xl/sharedStrings.xml'))]
        for index, flow in [(5, 'Import'), (9, 'Export')]:
            sheet = xml.fromstring(z.read(f'xl/worksheets/sheet{index}.xml'))
            def cells(row):
                return {c.get('r').rstrip('0123456789'): ss[int(c.findtext('{*}v'))]
                        if c.get('t') == 's' else c.findtext('{*}v') for c in row}
            first, second, *body = sheet.findall('.//{*}row')
            period = re.fullmatch(r'TY = 12 months to (\w+ \d{4})', cells(first)['A'].strip())[1]
            month = dt.datetime.strptime(period, '%B %Y').strftime('%Y-%m')
            columns = cells(second)
            count = 0
            for row in body:
                d = {columns[k]: v for k,v in cells(row).items() if k in columns}
                if d.get('Species') != 'Salmon' or d['sorted_by'] != 'Value_TY':
                    continue
                check(d['flow'] == flow and d['value_unit'] == '£ million' and
                      d['weight_unit'] == 'tonnes', 'unité ou flux Seafish')
                metrics = [float(d[k]) if d[k] is not None else None for k in
                           ('value_TY','product_weight_TY','live_weight_TY')]
                check(all(v is None or (math.isfinite(v) and v >= 0) for v in metrics), 'valeur Seafish')
                if metrics == [0, 0, 0]:
                    continue
                rows.append([month,flow,d['Country'],d['Preservation'],d['Presentation'],*metrics])
                count += 1
            check(count, 'aucune ligne saumon')
    return table('end_month flow partner preservation presentation million_GBP product_tonnes live_equivalent_tonnes',
                 rows, 5, months=12, reporter='GB', farm_origin=None, species='salmon_unspecified')


def production(raw):
    rows=[]
    with zipfile.ZipFile(io.BytesIO(raw)) as z, z.open('32100107.csv') as stream:
        for d in csv.DictReader(io.TextIOWrapper(stream, encoding='utf-8-sig')):
            if d['Finfish and shellfish'] != 'Salmon':
                continue
            unit={('Tonnes','units'):'tonnes',('Dollars','thousands'):'thousand_CAD'}[d['UOM'],d['SCALAR_FACTOR']]
            value=int(d['VALUE']) if d['VALUE'] else None
            rows.append([d['REF_DATE'],d['GEO'],unit,value,d['STATUS']])
    check(any(r[3] is not None for r in rows),'aucune valeur production')
    return table('year geography unit value status',rows,3,production='aquaculture',species='salmon_unspecified')
