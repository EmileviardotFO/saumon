"""Tests sans reseau via python3 -m unittest discover -s scripts/bassins."""
import io
import unittest
import tempfile
import zipfile
from pathlib import Path
from unittest.mock import patch

import collect
from commerce import CA, NO, britain, cimt, norway, seafish
from sources import buoy, monitor


def archive(lines):
    output = io.BytesIO()
    with zipfile.ZipFile(output,'w') as z:
        z.writestr('ODPFN016_202601N.csv','YearMonth,HS8,Country,Province,State,Value,Quantity,Unit of Measure\n'+
                   ''.join('202601,'+h+',US,BC,WA,100,10,'+u+'\n' for h,u in lines))
    return output.getvalue()


class Checks(unittest.TestCase):
    def test_ca(self):
        d=cimt(archive([(h,'KGM') for h in CA]),2026)
        self.assertEqual(len(d['rows']),8)
        self.assertEqual(d['products']['03044110'][:2],('atlantic',None))
        self.assertNotEqual(CA['03044190'][0],CA['03044110'][0])
        self.assertEqual(CA['03021411'][1],'farmed')
        self.assertEqual(CA['03021420'][0],'danube')
        self.assertIsNone(CA['03054100'][2])

    def test_unknown_and_duplicate(self):
        for lines in [[('03021411','TNE')],[('03021411','KGM')]*2,[('03021411','KGM'),('03044199','KGM')]]:
            with self.assertRaises(ValueError):
                cimt(archive(lines),2026)

    def test_nsc(self):
        full=' 10 31,20'*4+'\n'
        text='# https://en.seafood.no/test.pdf\n'
        for title in [*NO,'fersk ørret']:
            text+='Norsk eksport av '+title+'\nMengde i tonn, FOB-priser norsk grense\nuke 50 2026 Kr/kg\n'
            text+='TOTALT'+full+'EU27'+full+'Kina 1 40,00\n'
            text+=''.join('Land '+chr(65+i)+full for i in range(30))
        result=norway(text,2026,50)
        self.assertEqual(len(result['rows']),120)
        self.assertEqual(len(result['excluded']),4)
        with self.assertRaises(ValueError):
            norway(text,2026,49)

    def test_gb(self):
        result=britain({'meta':{'forms':{'2':'Fresh fillets'},'sources':{'GB':{'last':202604}}},
                        'rows':[[202604,'GB','US',2,4,22,24]]})
        self.assertIsNone(result['farm_origin'])
        self.assertEqual(result['rows'][0][3],'mixed_salmon')
        with self.assertRaises(ValueError):
            seafish('Salmon Salmon £100 200')

    def test_keep(self):
        with tempfile.TemporaryDirectory() as directory, patch.object(collect,'OUT',Path(directory)):
            collect.store('source','test',{'latest':'2026-01'})
            path=Path(directory)/'source.json'
            before=path.read_bytes()
            with self.assertRaises(ValueError):
                collect.store('source','test',{'latest':'2025-01'})
            self.assertEqual(before,path.read_bytes())

    def test_empty(self):
        with self.assertRaises(ValueError):
            monitor('test','https://example.org',b'<html>Access denied</html>')
        with self.assertRaises(ValueError):
            buoy(b'time,surface_temp_avg\nUTC,degree_C\n2026-01-01,NaN')

    def test_bcch(self):
        from sources import chile_series, BCCH_ID
        reply={'Codigo':0, 'Series':{'seriesId':BCCH_ID,'Obs':[
            dict(statusCode='OK',indexDateString='07-05-2026',value='3.1'),
            dict(statusCode='NA',indexDateString='08-05-2026',value='0')]}}
        self.assertEqual(chile_series(reply)['rows'],[['2026-05-07',3.1]])
        reply['Series']['seriesId']='other'
        with self.assertRaises(ValueError):
            chile_series(reply)

    def test_scotland(self):
        from commerce import mowi
        heading = 'Salmon of Scottish origin (EUR million) Q3 2026 Q3 2025 YTD 2026 YTD 2025 '
        sample = heading + 'Operational revenue 10 20 30 40\nContract share 35% 20% 10% 20%'
        self.assertEqual(mowi(sample)['contract_share_pct'],35)
        with self.assertRaises(ValueError):
            mowi(sample.replace('Scottish','Norwegian'))
