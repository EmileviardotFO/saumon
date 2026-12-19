import unittest
import build_app_views as app
from route_matrix import us_cost


class Routes(unittest.TestCase):
    def test_weighted_cost(self):
        c = us_cost([[1,'FO',2,1,10,0,1,4], [2,'FO',2,3,30,0,0,2]])
        self.assertEqual((c['freight'], c['duty'], c['arrival'], c['rate']), (1.5, .25, 11.75, 2.5))
        self.assertIsNone(us_cost([[1,'FO',2,1,10,0,None,4]]))
        self.assertIsNone(us_cost([]))

    def test_product_scope(self):
        v = app.route_view()['routes']
        self.assertEqual(len(v['cells']), 13)
        for m, groups in v['cells'].items():
            self.assertEqual(set(groups), {'0','1','2','3','5'})
            self.assertTrue(v['health'][m][2].startswith('https://'))
            for group in groups.values():
                for o, r in group.items():
                    self.assertNotEqual(m, o)
                    if m != 'US':
                        self.assertNotIn('freight', r)
                    if 'arrival' in r:
                        self.assertAlmostEqual(r['arrival'], r['customs']+r['freight']+r['duty'], places=4)
        self.assertIsNone(v['cells']['EU']['0']['IS']['rate'])
        self.assertIsNone(v['cells']['EU']['2']['FO']['rate'])
        self.assertNotIn('rates',v['book'])
        for d,products in v['cells'].items():
            for f,group in products.items():
                for row in group.values():
                    if row['t'] is not None:
                        self.assertTrue(v['status'][d][f]['source'])
                        self.assertIn(v['status'][d][f]['month'],v['period'])
                    if d not in ('HK','SG','US'):
                        self.assertIsNone(row['rate'])

    def test_rollover_and_reported_weights(self):
        import refresh_route_imports as api
        from unittest.mock import patch
        import datetime,json
        self.assertEqual(api.months(datetime.date(2027,1,1)),[202612,202611])
        raw=dict(reporterCode=392,period='202610',flowCode='M',partner2Code=0,motCode=0,
                 customsCode='C00',partnerCode=579,isNetWgtEstimated=False,isReported=True,
                 netWgt=1234,cmdCode='030214')
        with patch.object(api,'fetch',return_value=json.dumps({'data':[raw,dict(raw,partnerCode=234,isNetWgtEstimated=True)]})):
            self.assertEqual(api.comtrade('JP',202610),{('0','NO'):1.234})

    def test_reject_duplicate_file(self):
        import gacc_monthly as g, tempfile
        from pathlib import Path
        with tempfile.TemporaryDirectory() as d:
            p=Path(d)/'sample.csv'
            header='Date of data,Commodity code,Trading partner code,Trading partner,Quantity,Unit,US dollar\n'
            row='202610,03021410,357,Faroe Islands,1000,Kilogram,9800\n'
            p.write_text(header+row+row)
            with self.assertRaises(ValueError):g.read(p)
            p.write_text(header+row.replace('Kilogram','Tonne'))
            with self.assertRaises(ValueError):g.read(p)


if __name__ == '__main__':
    unittest.main()
