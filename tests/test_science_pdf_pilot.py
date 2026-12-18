import io
import sys
import unittest
from unittest.mock import patch
from pathlib import Path
sys.path.insert(0,str(Path(__file__).resolve().parents[1]/"scripts"))
import science_pdf_pilot as p
from test_science_verified_archive import Store, DOI

class Page:
    def __init__(self,text): self.text=text
    def extract_text(self): return self.text

class Reader:
    is_encrypted=False
    def __init__(self,first,last): self.pages=[Page(first),Page(last)]
    
class TestPDF(unittest.TestCase):
    def test_url_policy(self):
        self.assertTrue(p.allowed_url("https://www.nature.com/a.pdf"))
        for url in ["http://nature.com/a.pdf","https://nature.com.evil.com/a.pdf","https://user@nature.com/a.pdf","https://127.0.0.1/x","https://nature.com:81/x"]:
            self.assertFalse(p.allowed_url(url))
    def test_valid_pdf_and_replay(self):
        with patch("pypdf.PdfReader",return_value=Reader(DOI+" Open Access", "Creative Commons Attribution 4.0 International License")):
            data=b"%PDF- test"
            self.assertEqual(p.check_pdf(data,DOI),p.BY4)
            store=Store();m,created=p.archive_pdf(store,"b",DOI,data,"https://nature.com/a.pdf","1-1")
            self.assertTrue(created)
            self.assertEqual(p.core.existing(store,"b",DOI),m)
            self.assertEqual(store.puts,2)
    def test_nc(self):
        with patch("pypdf.PdfReader",return_value=Reader(DOI,"https://creativecommons.org/licenses/by-nc/4.0/")):
            with self.assertRaises(ValueError): p.check_pdf(b"%PDF-test",DOI)
    def test_wrong_doi(self):
        with patch("pypdf.PdfReader",return_value=Reader("10.1234/other",p.BY4)):
            with self.assertRaisesRegex(ValueError,"doi_mismatch"): p.check_pdf(b"%PDF-test",DOI)
    def test_fake_pdf(self):
        with self.assertRaisesRegex(ValueError,"not_bounded_pdf"): p.check_pdf(b"<html>blocked</html>",DOI)
    def test_retraction(self):
        with patch("pypdf.PdfReader",return_value=Reader(DOI+" Retraction Notice",p.BY4)):
            with self.assertRaisesRegex(ValueError,"excluded_article_type"): p.check_pdf(b"%PDF-test",DOI)

if __name__=="__main__": unittest.main()
