"""The original import path remains usable for pure model helpers."""
import unittest
import engine

class CompatibilityTests(unittest.TestCase):
    def test_old_import_exposes_exit_math(self):
        pool={"name":"pool","reserve_usd":3_000_000,"price_usd":2,"volume_h24":500_000}
        result=engine.exit_into_pool(100,pool)
        self.assertGreater(result["usd"],199.3)
        out=engine.realise(100,[pool])
        self.assertEqual(out["usd"],out["out_usd"])
        self.assertEqual(engine._verdict([pool],99,100),"liquid")

if __name__ == "__main__": unittest.main()
