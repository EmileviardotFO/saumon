#!/usr/bin/env python3
"""
Tests hors reseau de la relecture partielle de Comtrade (scripts/update_national_trade.py).
Lit data/national_trade.json et data/cn_imports.json, n'ecrit que dans un dossier temporaire.

    python3 -B scripts/test_national_trade.py
"""
import contextlib
import datetime as dt
import io
import json
import os
import re
import sys
import tempfile
import unittest
from unittest import mock

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import update_national_trade as u  # noqa: E402

DATA = os.path.join(u.ROOT, 'data')
JOUR = dt.date(2026, 12, 28)
TOUS = [y * 100 + m for y in range(2023, 2027) for m in range(1, 13)]


class Mois(unittest.TestCase):
    def test_sans_historique_tout_est_lu(self):
        self.assertEqual(u.comtrade_months(set(), JOUR), TOUS)

    def test_recents_absents_et_rotation(self):
        ask = u.comtrade_months(set(TOUS) - {202305}, JOUR)
        self.assertLessEqual(set(TOUS[-8:]) | {202305}, set(ask))
        self.assertEqual(ask, sorted(set(ask)))
        self.assertLessEqual(len(ask), 8 + 1 + 5)

    def test_tout_est_relu_en_cinq_semaines(self):
        vus = set()
        for s in range(5):
            for j in (0, 3):                      # lundi, jeudi
                vus |= set(u.comtrade_months(set(TOUS), dt.date(2026, 10, 5) + dt.timedelta(7 * s + j)))
        self.assertLessEqual({x for x in TOUS if x <= 202610}, vus)


class Passage(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self.tmp.cleanup)
        self.urls, self.codes = [], {}
        for nom, val in (('DBG', self.tmp.name), ('CN_OUT', os.path.join(self.tmp.name, 'cn.json'))):
            p = mock.patch.object(u, nom, val)
            p.start()
            self.addCleanup(p.stop)
        for cible, val in ((u.time, 'sleep'),):
            p = mock.patch.object(cible, val, lambda s: None)
            p.start()
            self.addCleanup(p.stop)
        p = mock.patch.object(u, 'http', self.http)
        p.start()
        self.addCleanup(p.stop)

    def http(self, url, *a, **k):
        self.urls.append(url)
        ym, flux = int(re.search(r'period=(\d+)', url)[1]), re.search(r'flowCode=(\w)', url)[1]
        st = self.codes.get(ym, 200)
        ligne = {'partnerCode': 579, 'partnerISO': 'NOR', 'partnerDesc': 'Norway', 'flowCode': flux, 'cmdCode': '030214',
                 'netWgt': 1000, 'primaryValue': 9000}
        return st, json.dumps({'data': [ligne]}).encode() if st == 200 else b''

    def lancer(self, f, *a):
        with contextlib.redirect_stdout(io.StringIO()):
            return f(*a, u.iso_map(), {'USD': {202301: 1.1}})

    def test_chine_garde_l_historique(self):
        avant = json.load(io.open(os.path.join(DATA, 'cn_imports.json'), encoding='utf-8'))['rows']
        json.dump({'rows': avant}, io.open(u.CN_OUT, 'w', encoding='utf-8'))
        rate = max(x[0] for x in avant if x[6] == 'HK')
        self.codes[rate] = 429
        self.lancer(u.fetch_cn_imports)
        apres = json.load(io.open(u.CN_OUT, encoding='utf-8'))['rows']
        relus = {(int(re.search(r'period=(\d+)', x)[1]), 'CN' if 'reporterCode=156' in x else 'HK') for x in self.urls}
        relus -= {(rate, 'CN'), (rate, 'HK')}
        self.assertEqual([x for x in avant if (x[0], x[6]) not in relus], [x for x in apres if (x[0], x[6]) not in relus])
        self.assertLess(len(relus), 2 * len(TOUS))
        self.assertEqual(len({(x[0], x[1], x[2], x[6]) for x in apres}), len(apres))     # aucun doublon

    def test_chine_muette_ne_touche_pas_au_fichier(self):
        json.dump({'rows': [[202301, 'NO', 0, 1, 9, 8, 'HK']]}, io.open(u.CN_OUT, 'w', encoding='utf-8'))
        avant = open(u.CN_OUT).read()
        self.codes = dict.fromkeys(range(202301, 203000), 429)
        with self.assertRaises(RuntimeError):
            self.lancer(u.fetch_cn_imports)
        self.assertEqual(open(u.CN_OUT).read(), avant)

    def test_export_relecture_partielle(self):
        have = {x[0] for x in json.load(io.open(os.path.join(DATA, 'national_trade.json'), encoding='utf-8'))['rows'] if x[1] == 'CL'}
        with contextlib.redirect_stdout(io.StringIO()):
            r, m = u.fetch_comtrade('CL', u.SOURCES['CL'], u.iso_map(), {'USD': {202301: 1.1}}, have)
        self.assertEqual(sorted({x[0] for x in r}), u.comtrade_months(have))
        self.assertLessEqual(len(self.urls), 16)


if __name__ == '__main__':
    unittest.main()
