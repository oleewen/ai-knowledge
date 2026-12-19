from unittest import TestCase
from modules.core.development.evaluation import evaluate


class EvaluationTests(TestCase):
    def test_status(self):
        args = ("demo","2026.12.19.1")
        passed = {"status":"PASS","evidence":"report#1"}
        self.assertEqual(evaluate(*args,[passed])["status"],"pass")
        self.assertEqual(evaluate(*args,[])["status"],"not-run")
        self.assertEqual(evaluate(*args,[passed,{"status":"NOT_RUN"}])["status"],"not-run")
        self.assertEqual(evaluate(*args,[{"status":"pass"}])["status"],"inconclusive")
        result = evaluate(*args,[{"status":"fail","evidence":"x"},{"status":"inconclusive"}])
        self.assertEqual(result["status"],"fail")
        self.assertEqual(len(result["assertions"]),2)
        with self.assertRaises(ValueError):
            evaluate(*args,[{"status":"unknown"}])
