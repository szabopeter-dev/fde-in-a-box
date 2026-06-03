import unittest

from fdebox.agent import Agent
from fdebox.backends import LocalPlanner
from fdebox.ingest import build_db
from fdebox.tools import Toolbox


class TestAgent(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        build_db()
        cls.agent = Agent(Toolbox(), LocalPlanner())

    def _val(self, q):
        return self.agent.ask(q).rows[0][0]

    def test_count_customers(self):
        self.assertEqual(self._val("How many customers do we have?"), 8)

    def test_customers_in_germany(self):
        self.assertEqual(self._val("How many customers are in Germany?"), 3)

    def test_most_expensive_product(self):
        self.assertEqual(self._val("Which product has the highest unit price?"), "Support Pack")

    def test_entity_resolution_orders(self):
        # Acme spans two duplicate rows; both their orders should be counted
        self.assertEqual(self._val("How many orders did Acme place?"), 5)

    def test_eval_gate_passes(self):
        from eval.run_eval import run
        self.assertEqual(run(backend_name="local"), 0)


if __name__ == "__main__":
    unittest.main()
