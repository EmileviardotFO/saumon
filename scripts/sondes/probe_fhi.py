"""Sonde : page FHI du gouvernement ecossais, liens du classeur, date du dernier evenement ; et acces Salmon Scotland."""
import io, re, requests, openpyxl, datetime as dt
H = {'User-Agent': 'Mozilla/5.0 (X11; Linux x86_64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/124 Safari/537.36'}
r = requests.get('https://www.gov.scot/publications/fish-health-inspectorate-mortality-information/', headers=H, timeout=60)
print('page', r.status_code, len(r.text))
print('dates', re.findall(r'(?:Last updated|Published|updated)[^<]{0,80}', r.text)[:6])
links = re.findall(r'href="([^"]+\.xlsx[^"]*)"', r.text); print('links', links)
for h in links[:2]:
    u = h if h.startswith('http') else 'https://www.gov.scot' + h
    x = requests.get(u, headers=H, timeout=120); print(u, x.status_code, len(x.content), x.headers.get('last-modified'))
    wb = openpyxl.load_workbook(io.BytesIO(x.content), read_only=True, data_only=True)
    for ws in wb.worksheets:
        ds = [v for row in ws.iter_rows(values_only=True) for v in row if isinstance(v, dt.datetime)]
        print('  sheet', ws.title, ws.max_row, 'max date', max(ds) if ds else None)
for u in ('https://www.salmonscotland.co.uk/reports', 'https://www.salmonscotland.co.uk/reports/monthly-mortality-rate-october-2026'):
    x = requests.get(u, headers=H, timeout=60); print('SS', u, x.status_code, x.headers.get('server'), x.headers.get('cf-ray'), x.text[:160].replace('\n', ' '))
