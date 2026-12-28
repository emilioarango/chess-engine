"""Frozen baselines must never change.

Matches against v1 and v2 are only meaningful if those trees stay exactly
the original code. v1 hashes were taken from commit 45d087f; v2 hashes
from commit 500d5dc.
"""

import hashlib
import os
import unittest

from helpers import ROOT

FROZEN_V1 = {
    "board.py": "02572ba6ca042d211f5cd4b84bafc09e4e874d0022674f8a1afbc43d8d987737",
    "evaluate.py": "9073249b062fbcef16d0c494d251812ea9b6ab4885088746ffeb489acdb172ec",
    "main.py": "a01a5d4acff5dcb1b4741f9c6eeb4d0d06c11e359649b88edc24e3b7f1417272",
    "moves.py": "a49c1668eac5fbce1ce2f59317b6ecbd2b77d75deb223d6f3a5a86fb5115b403",
    "search.py": "a8de4abc2e2b0e28b9a250d675eb5031cbc1308f5480a36e4775cac911209e64",
}

FROZEN_V2 = {
    "board.py": "6f7c34e19b76a3b3356a9084d2ccf1a8ff403fceeb99ecf05cecae3b369b5eaa",
    "evaluate.py": "a4fd731025a63be5746e091372e59807cf349f15109d4ce91cfdd7258177db6c",
    "main.py": "fc15d054e74d55276b9002c2400b93a1f2c62483978006b862a88c70781896cc",
    "moves.py": "b0c698eb1c06ff799ec500b697c5009d39ce297d6da1b9395a85e15c7c02ceb1",
    "rules.py": "90254fbd6682d5a9317373a71058e2d960cc618d83e0ff0ab0a27c21f3db1d8d",
    "search.py": "691fa0a8e5807ea8826b444df81abb1ac54ab21e4ebd62c5075faeb9ea0af976",
    "tt.py": "212f4966fc8684bdf287a277d6f4bf8f69c40adf576c5e8072f54180c3244754",
    "uci.py": "429a459909719d1061a11d397cb68d90c09349affc59c4159614f7160aeac52a",
    "zobrist.py": "3e0fc8612927160892e2510e166a18c2fab96af4cdfcc717c68346112dd3f07a",
}


class BaselineFrozenTest(unittest.TestCase):
    def _check(self, directory, expected):
        for name, digest in expected.items():
            with self.subTest(file="%s/%s" % (directory, name)):
                path = os.path.join(ROOT, directory, name)
                with open(path, "rb") as f:
                    self.assertEqual(hashlib.sha256(f.read()).hexdigest(), digest)

    def test_v1_hashes(self):
        self._check("baseline/v1", FROZEN_V1)

    def test_v2_hashes(self):
        self._check("baseline/v2", FROZEN_V2)


if __name__ == "__main__":
    unittest.main()
