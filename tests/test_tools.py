import unittest

from fdebox.ingest import build_db
from fdebox.tools import Toolbox


class TestTools(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        build_db()
        cls.tb = Toolbox()

    def test_tables(self):
        self.assertEqual(set(self.tb.list_tables()), {"customers", "orders", "products"})

    def test_customer_count(self):
        _, rows = self.tb.run_sql("SELECT COUNT(*) FROM customers")
        self.assertEqual(rows[0][0], 8)

    def test_country_normalised(self):
        # Germany / DE / Deutschland all collapse to 'DE'
        _, rows = self.tb.run_sql("SELECT COUNT(*) FROM customers WHERE country='DE'")
        self.assertEqual(rows[0][0], 3)

    def test_amount_cleaned(self):
        # "147,50" (comma decimal) -> 147.5
        _, rows = self.tb.run_sql("SELECT amount FROM orders WHERE order_id=3")
        self.assertEqual(rows[0][0], 147.5)

    def test_date_normalised(self):
        # "15/02/2024" -> "2024-02-15"
        _, rows = self.tb.run_sql("SELECT signup_date FROM customers WHERE customer_id=2")
        self.assertEqual(rows[0][0], "2024-02-15")

    def test_resolve_entity_duplicates(self):
        # 'Acme GmbH' and 'Acme Gmbh' are both surfaced
        self.assertEqual(len(self.tb.resolve_entity("Acme")), 2)

    def test_read_only_guard(self):
        with self.assertRaises(ValueError):
            self.tb.run_sql("DROP TABLE customers")
        with self.assertRaises(ValueError):
            self.tb.run_sql("DELETE FROM customers")


if __name__ == "__main__":
    unittest.main()
