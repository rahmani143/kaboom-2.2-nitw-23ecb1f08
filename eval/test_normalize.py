import unittest
from eval.normalize import (
    company_tokens, is_role_email, name_key, name_relation, norm_email, norm_phone,
    same_company, title_key,
)

class TestNormalize(unittest.TestCase):
    def test_email(self):
        self.assertEqual(norm_email("Priya.Nair@Northwind-Logistics.example "), "priya.nair@northwind-logistics.example")
        self.assertEqual(norm_email("not-an-email"), "")
        self.assertEqual(norm_email(""), "")
    def test_role_email(self):
        self.assertTrue(is_role_email("sales@x.example")); self.assertTrue(is_role_email("info2@x.example"))
        self.assertFalse(is_role_email("maria.santos@x.example"))
    def test_phone(self):
        self.assertEqual(norm_phone("+1 (415) 555-0134"), norm_phone("415-555-0134"))
        self.assertEqual(norm_phone("555-0134"), "")        # too short: treated as missing, never guessed
    def test_names(self):
        self.assertEqual(name_relation(name_key("Robert", "Alvarez"), name_key("Bob", "Alvarez")), "exact")
        self.assertEqual(name_relation(name_key("José", "García"), name_key("Jose", "Garcia")), "exact")
        self.assertEqual(name_relation(name_key("Rebecca J.", "Holt"), name_key("Rebecca", "Holt")), "exact")
        self.assertEqual(name_relation(name_key("Jonathan", "Mercer"), name_key("Jonathon", "Mercer")), "fuzzy")
        self.assertEqual(name_relation(name_key("Kenji", "Watanabe"), name_key("Watanabe", "Kenji")), "swapped")
        self.assertEqual(name_relation(name_key("David", "Chen"), name_key("Maria", "Santos")), "different")
        self.assertEqual(name_relation(name_key("", ""), name_key("Maria", "Santos")), "missing")
    def test_titles(self):
        a, b, c = title_key("VP, Engineering"), title_key("Vice President of Engineering"), title_key("VP Eng")
        self.assertTrue(a == b == c)
        self.assertEqual(title_key("Head of IT"), title_key("Head Of Information Technology"))
        self.assertEqual(title_key("Director, Sales"), title_key("Sales Director"))
        self.assertNotEqual(title_key("Senior Manager, Operations"), title_key("Director of Operations"))
    def test_company(self):
        t = company_tokens
        self.assertTrue(same_company(t("Marlow & Finch Legal"), t("Marlow and Finch LLP")))
        self.assertTrue(same_company(t("Northwind Logistics Inc."), t("NORTHWIND LOGISTICS")))
        self.assertTrue(same_company(t("Helios Energy Partners"), t("Helios Energy")))
        self.assertFalse(same_company(t("Kestrel Manufacturing"), t("Lumen Retail Group")))
        self.assertIsNone(same_company(t(""), t("Orbital Foods")))

if __name__ == "__main__": unittest.main()
