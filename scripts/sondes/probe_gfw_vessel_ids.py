"""Sonde : fiche d'identite des navires les plus actifs entre les fermes et les usines de Terre-Neuve (registre de
Global Fishing Watch : type, longueur, tonnage, pavillon, proprietaire, periodes d'emission AIS), pour separer les
wellboats (transport de poisson vivant) des navires de service.

Lit   la liste VESSELS ci-dessous (MMSI publics, releves par probe_gfw_site_history.py).
Ecrit sonde_out/vessel_ids.json et un tableau dans le journal. Rien n'est publie.

    workflow « Sonde ponctuelle », script : probe_gfw_vessel_ids.py
"""
import json
import os
import pathlib
import time

import requests

OUT = pathlib.Path(__file__).resolve().parent.parent.parent / 'sonde_out'
tok = next((os.environ[k].strip() for k in ('S_GGLOBALFISHING_KEY', 'GGLOBALFISHING_KEY', 'S_GFW_TOKEN', 'GFW_TOKEN') if os.environ.get(k)), None)
H = {'Authorization': f'Bearer {tok}'}
VESSELS = [('316318000', 'MARINE EAGLE'), ('316015840', 'MULTI QUALITY'), ('316005705', 'AQUA LEADER'), ('316007877', 'MABURY'), ('316051497', '360 CONTENDER'), ('316003150', 'MARINE TRADER'), ('259385000', 'INTER VIKING'), ('316052045', 'MULTI VISION'), ('316050385', '360 HANDLER'), ('316024306', '360 COMMANDER'), ('316041623', 'KC COMMANDER'), ('316024671', 'NORTHERN HARVESTER'), ('316006910', '360 SUPPLIER'), ('316001962', 'GRAND RETRIEVER'), ('316037084', '360 SUPPORTER'), ('316037524', '360 SERVER'), ('316039248', 'MULTI GREEN'), ('316018751', 'RONJA'), ('316028133', 'SOUTHERN GAMBLER'), ('316013660', 'COLBY PERCE'), ('316042778', 'M/V AUNT MALI'), ('316052044', 'MULTI OCEAN'), ('316003867', 'C H NOEL'), ('316002518', 'OCEANPROVIDER1'), ('316028385', 'ATLANTIC HARVESTER 2'), ('316001298', 'MARINE VOYAGER'), ('316018010', 'MULTI SAFETY'), ('316046603', 'RED ISLANDER'), ('316035264', 'NORCON TRITON'), ('316047486', 'RAGGED ISLANDER'), ('316001828', 'RONJA CARRIER'), ('316008770', 'ROY KRISTIAN'), ('316060272', 'AQUA MENIGU'), ('316005264', 'AQUA ENDEAVOUR 1'), ('316057266', 'AQUA PLAMU'), ('316021294', 'AQUA JEWEL')]


def main():
    if not tok:
        print('pas de cle GFW'); return
    OUT.mkdir(exist_ok=True)
    res = {}
    for mmsi, name in VESSELS:
        try:
            r = requests.get('https://gateway.api.globalfishingwatch.org/v3/vessels/search', headers=H, timeout=60,
                             params={'query': mmsi, 'datasets[0]': 'public-global-vessel-identity:latest', 'limit': 5})
            if not r.ok:
                print(f'ATTENTION {mmsi} {name} : HTTP {r.status_code} {r.text[:150]}'); continue
            E = [e for e in r.json().get('entries', []) if any(str(s.get('ssvid')) == mmsi for s in e.get('selfReportedInfo') or [])]
        except Exception as e:  # noqa: BLE001
            print(f'ATTENTION {mmsi} {name} : {str(e)[:120]}'); continue
        res[mmsi] = E
        for e in E:
            reg = (e.get('registryInfo') or [{}])[0] if e.get('registryInfo') else {}
            own = sorted({str(o.get('name')) for o in e.get('registryOwners') or [] if o.get('name')})
            cs = (e.get('combinedSourcesInfo') or [{}])[0]
            typ = sorted({str(t.get('name')) for t in cs.get('shiptypes') or []}); gear = sorted({str(t.get('name')) for t in cs.get('geartypes') or []})
            for s in e.get('selfReportedInfo') or []:
                if str(s.get('ssvid')) == mmsi:
                    print(f"{mmsi} {str(s.get('shipname'))[:22]:22} {str(s.get('flag')):4} imo {str(s.get('imo') or reg.get('imo') or '-'):9} "
                          f"L {reg.get('lengthM') or '-'} m, {reg.get('tonnageGt') or '-'} GT | {','.join(typ)} / {','.join(gear)} | "
                          f"AIS {str(s.get('transmissionDateFrom'))[:10]} -> {str(s.get('transmissionDateTo'))[:10]} | proprietaire {'; '.join(own) or '-'}")
        if not E:
            print(f'{mmsi} {name} : aucune fiche')
        time.sleep(0.3)
    json.dump(res, open(OUT / 'vessel_ids.json', 'w', encoding='utf-8'), ensure_ascii=False)


if __name__ == '__main__':
    main()
