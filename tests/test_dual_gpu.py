import unittest
from creator_studio import dual_gpu, kaggle_ltx25


class DualGpuTests(unittest.TestCase):
    def test_device_isolation_and_legacy_default(self):
        self.assertEqual(kaggle_ltx25._device(0), (8191, kaggle_ltx25.BENCHMARK_ENV))
        port, env = kaggle_ltx25._device(1)
        self.assertEqual((port, env["CUDA_VISIBLE_DEVICES"]), (8192, "1"))
        self.assertEqual(kaggle_ltx25.BENCHMARK_ENV["CUDA_VISIBLE_DEVICES"], "0")
        for invalid in (-1, 2, True, "1"):
            with self.assertRaises(ValueError):
                kaggle_ltx25._device(invalid)

    def test_dependency_and_duplicate_rejected(self):
        a = dict(job_sha256="a", direction_sha256="d", scene_id="one", predecessor=None)
        b = dict(a, job_sha256="b", scene_id="two")
        dual_gpu.validate_pair([a, b])
        for pair in ([a, a], [a, dict(b, predecessor={"job_sha256":"a"})],
                     [a, dict(b, scene_id="one")]):
            with self.assertRaises(ValueError):
                dual_gpu.validate_pair(pair)

    def test_quota_double_debit_and_freshness(self):
        self.assertEqual(dual_gpu.budget(900, 950, 1600, 1000), 680)
        for args in ((900, 699, 1600, 1000), (900, 950, 500, 1000)):
            with self.assertRaises(ValueError):
                dual_gpu.budget(*args)


if __name__ == "__main__":
    unittest.main()
