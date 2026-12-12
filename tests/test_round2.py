import tempfile
import unittest
from pathlib import Path
import numpy as np
from experiments.round2 import ROOT, load, analysis as a, config, corpus, representations as r, spectrum


class RoundTwo(unittest.TestCase):
    def test_stats_and_unknowns(self):
        self.assertAlmostEqual(a.wilson(59,60)[0],.9114,places=4)
        self.assertAlmostEqual(a.wilson(58,60)[0],.8864,places=4)
        self.assertIsNone(a.invoices([{"usage_complete":True, "backend":"substitute"}]))
        self.assertIsNone(a.cost([dict(passed=True,tokens=None)])["tokens_per_success"])
        self.assertIsNone(a.cost([dict(passed=False,tokens=42)])["tokens_per_success"])
        self.assertEqual(a.cost([dict(passed=False,tokens=42),dict(passed=True,tokens=3)])["tokens_per_success"],45)

    def test_paired_cluster_bounds_and_denominators(self):
        x = [dict(cluster=str(i), passed=True, tokens=3+i%2) for i in range(240)]
        y = [dict(row,tokens=10) for row in x[::-1]]
        with tempfile.TemporaryDirectory() as d:
            path = Path(d)/"pairs.npz"
            result = a.paired(x,y,path)
            self.assertEqual(result["verdict"], "PASS")
            self.assertLess(result["quality_interval"][0],0)
            with np.load(path) as draws:
                self.assertEqual(draws["indices"].shape,(10000,240))
            self.assertEqual(a.paired(x,y[:-1],path)["verdict"],"INCONCLUSIVE")
            with self.assertRaises(ValueError):
                a.paired(x+x,y,path)
            x[1]["tokens"] = None
            self.assertIsNone(a.paired(x,y,path)["savings_interval"])

    def test_no_implicit_real_execution(self):
        cfg = load(ROOT/"round2_config.template.json")
        self.assertTrue(config.blockers(cfg))
        with tempfile.TemporaryDirectory() as d:
            with self.assertRaisesRegex(ValueError,"BLOCKED"):
                config.freeze(cfg,Path(d),"pilot")
            self.assertIsNone(config.plan(cfg,Path(d))["estimated_cost"])

    def test_transport_and_extension_keys(self):
        keys = {"A":3,"~name":1,"version":4,"act":{"~A":"J","X":"j"}}
        self.assertEqual(r.remap(r.remap(keys),True),keys)
        case = corpus.pilot()[0]
        history = corpus.trajectory(case)
        catalog = r.Definitions()
        catalog.confirm(history[0]["act"])
        packet = r.frame(history[-2]["act"],5,4,catalog,case["domains"])
        self.assertTrue(all(r.negatives(packet,4,catalog,case["domains"]).values()))
        with tempfile.TemporaryDirectory() as d:
            rx, stats = r.transport(packet,Path(d)/"case.wav")
            self.assertEqual(rx,packet)
            self.assertEqual(stats["wav_bytes"],stats["pcm_bytes"]+44)

    def test_known_bin_and_full_scale(self):
        tone = np.cos(2*np.pi*3000*np.arange(24000)/24000)
        stats = spectrum.measure(tone)
        self.assertEqual(stats["peak_bin_hz"],3000)
        self.assertGreater(stats["rail_samples"],0)
        self.assertLess(stats["fraction_4k_8k"],1e-6)

    def test_real_driver_local_script_probe_cut_and_budget(self):
        from experiments.round2 import driver, semantic_probe
        case = corpus.pilot()[0]
        trace = iter(corpus.trajectory(case))
        seen = []

        def local(side,system,payload,**kwargs):
            if kwargs.get("purpose")=="probe":
                seen.append(payload)
                return r.compact(semantic_probe._interpret(payload))
            return r.compact(r.remap(next(trace)["act"]))

        with tempfile.TemporaryDirectory() as d:
            row = driver.scenario(case,"AB","J",local,Path(d),[],True)
            self.assertTrue(row["passed"])
            self.assertTrue(row["probe"]["end_to_end"])
            self.assertEqual(len(seen),1)
            self.assertNotIn('"outcome"', r.compact(seen[0]))
            def blocked(*args,**kwargs):
                if kwargs.get("purpose")=="translation":
                    raise driver.BudgetExceeded()
                self.assertFalse(kwargs.get("repair"))
                return "a proposed definition"
            with self.assertRaises(driver.BudgetExceeded):
                driver.scenario(case,"AB","N",blocked,Path(d),[])
