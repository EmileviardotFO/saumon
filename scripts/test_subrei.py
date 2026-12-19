import unittest,json
import subrei as s
class Test(unittest.TestCase):
    def test_links(self):
        self.assertEqual(s.canonical(s.SITE+'/a.pdf?sfvrsn=1'),s.SITE+'/a.pdf')
        self.assertTrue(s.relevant('/docs/default-source/estudios-y-documentos/minuta-mensual/avance.pdf'))
        self.assertFalse(s.relevant('/docs/acuerdos/appi-austria.pdf'))
        self.assertTrue(s.canonical(s.SITE+'/é.pdf').isascii())
    def test_parser(self):
        t="Enero - Noviembre 2026 Salmón, que entre enero y noviembre sumaron US$ 6.166 millones"
        self.assertEqual(s.candidate(t)['salmon_ytd_usd_m'],6166)
        self.assertIsNone(s.candidate(t.replace('Salmón','Salmón y trucha')))
        self.assertIsNone(s.candidate(t.replace('Noviembre 2026','Noviembre')))
    def test_series(self):
        r=s.estimates(json.loads(s.OUT.read_text())['reviewed'])
        self.assertEqual(next(x for x in r if x['period']==202611)['prev_usd_m'],622)
        self.assertEqual(s.estimates([{'period':202602,'ytd':1,'delta_yoy':1}]),[])
        self.assertEqual(s.estimates([{'period':202601,'ytd':8,'delta_yoy':2}])[0]['usd_m'],8)
    def test_monitor(self):
        d={'meta':{},'checks':{},'documents':{},'reviewed':[dict(period=202601,ytd=1,delta_yoy=0,source=s.SITE+'/a.pdf')],'bulletins':[],'additional':[]}
        def fake(u):
            if u.endswith('.pdf'):raise OSError()
            return ('SUBREI '+('salmon '*20)+'<a href="/detalle-noticias/2026/12/07/info">abc</a><a href="/a.pdf">abc</a><a href="https://evil.test/b.pdf">link</a>').encode()
        self.assertTrue(s.monitor(d,fake))
        self.assertEqual(len(d['documents']),1)
        self.assertFalse(any('evil' in k for k in d['pending']))
        before=d['documents'].copy()
        self.assertFalse(s.monitor(d,lambda u:b'blocked'))
        self.assertEqual(d['documents'],before)
        self.assertFalse(s.valid('https://subrei.gob.cl.example.net/'))
if __name__=='__main__':unittest.main()
