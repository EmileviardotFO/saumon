"""Sonde : quel serveur ERDDAP sert MUR-NASA (jplMURSST41) depuis GitHub Actions ?"""
import time, requests
HOSTS = ['https://coastwatch.noaa.gov/erddap', 'https://polarwatch.noaa.gov/erddap', 'https://upwell.pfeg.noaa.gov/erddap',
         'https://pae-paha.pacioos.hawaii.edu/erddap', 'https://comet.nefsc.noaa.gov/erddap', 'https://www.ncei.noaa.gov/erddap',
         'https://erddap.aoml.noaa.gov/hdb/erddap', 'https://apdrc.soest.hawaii.edu/erddap', 'https://erddap.emodnet.eu/erddap',
         'https://coastwatch.pfeg.noaa.gov/erddap']
for h in HOSTS:
    for ds in ('jplMURSST41', 'jplMURSST41anom1day', 'nasa_jpl_ostia_ghrsst', 'NOAA_DHW'):
        try:
            r = requests.get(f'{h}/griddap/{ds}.csv?' + ('analysed_sst' if ds != 'jplMURSST41anom1day' else 'sstAnom') + '[(last)][(-42.3)][(-73.3)]', timeout=90)
            print(h, ds, r.status_code, r.text.strip().splitlines()[-1][:120] if r.ok else r.text[:90].replace('\n', ' '))
        except Exception as e:
            print(h, ds, 'ERR', str(e)[:80])
        time.sleep(3)
    try:
        r = requests.get(f'{h}/search/index.csv?searchFor=MUR%20SST&itemsPerPage=20', timeout=60)
        if r.ok:
            for l in r.text.splitlines()[1:]:
                if 'MUR' in l or 'mur' in l: print('   ', l.split(',')[-1][:60], '|', l[:160])
    except Exception as e:
        print('  search ERR', str(e)[:60])
