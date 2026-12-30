import unittest
from lead_hunter.qualification import qualify_company, normalize_contacts
from company_scanner import make_lead

class QualificationTests(unittest.TestCase):
    def setUp(self):
        self.row = {"name":"Стоматология Пример","city":"Минск","category_key":"amenity",
                    "category_value":"dentist","phone":"+375 29 123-45-67"}
        self.research = {"evidence":[{"kind":"name_match"}],"contacts":{},"digital_potential_score":75}

    def test_accepts_target_with_contact_and_identity(self):
        ok, _, contacts = qualify_company(self.row, self.research)
        self.assertTrue(ok)
        self.assertEqual(contacts["phone"], ["+375 29 123-45-67"])

    def test_rejects_belarusneft(self):
        ok, _, _ = qualify_company({**self.row,"name":"Беларуснефть"}, self.research)
        self.assertFalse(ok)

    def test_rejects_broad_non_target_category(self):
        ok, _, _ = qualify_company({**self.row,"category_key":"industrial","category_value":"oil"}, self.research)
        self.assertFalse(ok)

    def test_rejects_missing_contact(self):
        ok, _, _ = qualify_company({**self.row,"phone":""}, self.research)
        self.assertFalse(ok)

    def test_rejects_missing_identity_evidence(self):
        ok, _, _ = qualify_company(self.row, {"evidence":[],"contacts":{}})
        self.assertFalse(ok)

    def test_contacts_match_frontend_array_contract(self):
        contacts = normalize_contacts({"phone":"+375 29 123-45-67","email":"sales@example.by"}, {})
        self.assertEqual(contacts["phone"], ["+375 29 123-45-67"])
        self.assertEqual(contacts["email"], ["sales@example.by"])

    def test_make_lead_keeps_original_name_in_raw_record(self):
        lead = make_lead(self.row, self.research)
        self.assertIsNotNone(lead)
        self.assertIn("original_name", lead["original_text"])
        self.assertIsInstance(lead["contacts"]["phone"], list)

if __name__ == "__main__":
    unittest.main()
