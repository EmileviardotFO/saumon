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
        self.assertEqual(v['cells']['EU']['2']['FO']['rate'], 0)
        self.assertNotEqual(v['cells']['EU']['2']['NO']['rate'], v['cells']['EU']['5']['NO']['rate'])


if __name__ == '__main__':
    unittest.main()
