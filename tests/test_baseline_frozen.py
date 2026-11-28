"""The frozen v1 engine in baseline/v1 must never change.

Matches against v1 are only meaningful if v1 is exactly the original code
(commit 45d087f). These hashes were taken when the files were copied.
"""

import hashlib
import os
import unittest

from helpers import ROOT

FROZEN = {
    "board.py": "02572ba6ca042d211f5cd4b84bafc09e4e874d0022674f8a1afbc43d8d987737",
    "evaluate.py": "9073249b062fbcef16d0c494d251812ea9b6ab4885088746ffeb489acdb172ec",
    "main.py": "a01a5d4acff5dcb1b4741f9c6eeb4d0d06c11e359649b88edc24e3b7f1417272",
    "moves.py": "a49c1668eac5fbce1ce2f59317b6ecbd2b77d75deb223d6f3a5a86fb5115b403",
    "search.py": "a8de4abc2e2b0e28b9a250d675eb5031cbc1308f5480a36e4775cac911209e64",
}


class BaselineFrozenTest(unittest.TestCase):
    def test_hashes(self):
        for name, expected in FROZEN.items():
            with self.subTest(file=name):
                path = os.path.join(ROOT, "baseline", "v1", name)
                with open(path, "rb") as f:
                    self.assertEqual(hashlib.sha256(f.read()).hexdigest(), expected)


if __name__ == "__main__":
    unittest.main()
