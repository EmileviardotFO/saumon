import unittest
from unittest.mock import patch
import build_app_views as app


class Intelligence(unittest.TestCase):
    def test_horizons(self):
        def market(name, price, annual):
            return dict(name=name, kt=2, price=price, vol=3, price_12m=annual,
                        vol_12m=10, origins=[dict(origin='Norway', kt=1)])
        trade = dict(meta=dict(months='test', generated='test', method='', unit='', limits=[]),
                     markets=[], asia=[market('A', 3, None), market('B', 3, 1), market('C', -1, 5)])
        with patch.object(app, 'load', side_effect=[trade, dict(reviewed='test', checks={})]):
            v = app.intelligence_view()
        self.assertEqual(v['headline']['value'], 2)
        self.assertEqual(v['tiles'][0][0], 'B')
        self.assertEqual(v['sections'][0]['rows'][1][-1], '—')
        self.assertIn('50%', v['rankings'][0]['rows'][0]['sub'])
        self.assertEqual(v['links'], [])

    def test_bands(self):
        rows = [dict(k=202701+i, tot=100, kt5=60, kt6=25) for i in range(3)]
        g = dict(volume=dict(scenarios=dict(central=rows)))
        self.assertEqual([r[1] for r in app.size_bands(g)[0]['rows']], ['120.0','105.0','75.0','300.0'])
        rows[0]['kt6'] = 61
        self.assertFalse(app.size_bands(g))
        rows.pop(0)
        self.assertFalse(app.size_bands(g))


if __name__ == '__main__':
    unittest.main()
