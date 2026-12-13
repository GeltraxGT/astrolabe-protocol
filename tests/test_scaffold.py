import unittest

class ScaffoldTest(unittest.TestCase):
    def test_contract_exists(self):
        import os
        self.assertTrue(os.path.exists("CONTRACT.md"))

if __name__ == "__main__":
    unittest.main()
