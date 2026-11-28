import unittest
from evaluator import demo, evaluate

class EvaluatorTests(unittest.TestCase):
    def test_good(self):
        r=evaluate(demo())
        self.assertEqual(r["score"],100)
        self.assertTrue(r["release_gate"])
    def test_bad(self):
        r=evaluate(demo(True))
        self.assertFalse(r["release_gate"])
        failures={c["check"] for c in r["checks"] if not c["passed"]}
        self.assertTrue({"section:Verification","python:1","citation:unknown","evidence:1"} <= failures)
        self.assertEqual(r["metrics"]["claim_recall"],0)
    def test_missing_claim(self):
        c=demo()
        c["answer"]["claims"]=[]
        self.assertFalse(evaluate(c)["release_gate"])
    def test_unknown_source(self):
        c=demo()
        c["answer"]["claims"][0]["source_id"]="missing"
        self.assertFalse(evaluate(c)["release_gate"])
    def test_empty_evidence(self):
        c=demo()
        c["answer"]["claims"][0]["evidence"]=""
        self.assertFalse(evaluate(c)["release_gate"])
    def test_heading_skip(self):
        c=demo()
        c["markdown"]=c["markdown"].replace("## Procedure","#### Procedure")
        self.assertFalse(evaluate(c)["release_gate"])
    def test_heading_in_code(self):
        c=demo(True)
        c["markdown"] += "\n~~~text\n## Verification\n~~~\n"
        self.assertFalse(next(x["passed"] for x in evaluate(c)["checks"] if x["check"]=="section:Verification"))
    def test_normalization(self):
        c=demo()
        c["answer"]["claims"][0]["text"]="TOKEN  lifetime is 60 minutes."
        self.assertTrue(evaluate(c)["release_gate"])
    def test_never_executes_code(self):
        c=demo()
        c["markdown"]=c["markdown"].replace("ttl = timedelta(minutes=60)","raise RuntimeError('not executed')")
        self.assertTrue(evaluate(c)["release_gate"])

if __name__=="__main__":
    unittest.main()
