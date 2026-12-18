import io
import json
import sys
import unittest
from pathlib import Path
sys.path.insert(0,str(Path(__file__).resolve().parents[1]/"scripts"))
import science_verified_archive as s

DOI="10.1234/example"
def xml(doi=DOI,license="https://creativecommons.org/licenses/by/4.0/",kind="research-article"):
    return f'<article article-type="{kind}" xmlns:xlink="http://www.w3.org/1999/xlink"><front><article-meta><article-id pub-id-type="doi">{doi}</article-id><permissions><license xlink:href="{license}"/></permissions></article-meta></front><body><p>text</p></body></article>'.encode()

class Missing(Exception):
    response={"Error":{"Code":"NoSuchKey"}}

class Store:
    def __init__(self):
        self.objects={};self.puts=0
    def get_object(self,Bucket,Key):
        if Key not in self.objects: raise Missing()
        return {"Body":io.BytesIO(self.objects[Key])}
    def put_object(self,Bucket,Key,Body):
        self.puts+=1;self.objects[Key]=Body

class TestArchive(unittest.TestCase):
    def test_license(self):
        self.assertEqual(s.check_xml(xml(),DOI),"https://creativecommons.org/licenses/by/4.0/")
    def test_wrong_doi(self):
        with self.assertRaisesRegex(ValueError,"doi_mismatch"): s.check_xml(xml("10.1234/other"),DOI)
    def test_nc(self):
        with self.assertRaisesRegex(ValueError,"license_unconfirmed"): s.check_xml(xml(license="https://creativecommons.org/licenses/by-nc/4.0/"),DOI)
    def test_retraction(self):
        with self.assertRaisesRegex(ValueError,"excluded_article_type"): s.check_xml(xml(kind="retraction"),DOI)
    def test_invalid_html(self):
        with self.assertRaisesRegex(ValueError,"not_article"): s.check_xml(b"<html/>",DOI)
    def test_entities(self):
        with self.assertRaisesRegex(ValueError,"xml_entity"): s.check_xml(b'<!DOCTYPE article [<!ENTITY x "bad">]><article/>',DOI)
    def test_replay(self):
        store=Store()
        m,created=s.archive(store,"b",DOI,xml(),"PMC1","1-1")
        self.assertTrue(created); self.assertEqual(store.puts,2)
        self.assertEqual(s.existing(store,"b",DOI),m)
        self.assertEqual(store.puts,2)
    def test_corrupt(self):
        store=Store()
        m,_=s.archive(store,"b",DOI,xml(),"PMC1","1-1")
        store.objects[m["key"]]=b"bad"
        with self.assertRaisesRegex(ValueError,"checksum_mismatch"): s.existing(store,"b",DOI)
        self.assertEqual(store.puts,2)
    def test_registry(self):
        store=Store();m,_=s.archive(store,"b",DOI,xml(),"PMC1","1-1")
        old="| [10.1234/Example](https://doi.org/10.1234/example) | title |\nSee 10.2222/citation\n"
        new=s.registry_append(old,[m])
        self.assertEqual(s.registry_dois(new),{DOI})
        self.assertEqual(s.registry_append(new,[m]),new)
        self.assertEqual(s.counters(new,[m,m])["pilot_verified_unique_dois"],1)
        self.assertIsNone(s.counters(new,[m])["global_archives"])
    def test_missing_license_no_put(self):
        store=Store()
        with self.assertRaises(ValueError): s.archive(store,"b",DOI,xml(license="unknown"),"PMC1","1-1")
        self.assertEqual(store.puts,0)

if __name__=="__main__": unittest.main()
