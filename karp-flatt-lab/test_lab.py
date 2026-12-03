"""Small deterministic regression checks, never submission telemetry."""
import contextlib
import io
import tempfile
import unittest
from pathlib import Path
import common
import task1_gil
import task2_ipc
import task3_shm
import task4_granularity
import verify_lab


class Kernels(unittest.TestCase):
    def test_gil_parity(self):
        reference=task1_gil.run(17,'serial',1)[0]
        for model in ('threads','processes'):
            self.assertEqual(reference,task1_gil.run(17,model,4)[0])

    def test_stencil_edges_and_odd_steps(self):
        for n in (1,3,17):
            for steps in (1,2,5):
                expected=task2_ipc.run(n,steps,1)[0]
                self.assertEqual(expected,task2_ipc.run(n,steps,4)[0])
                self.assertEqual(expected,task3_shm.run(n,steps,4)[0])

    def test_granularity_parity(self):
        expected=task4_granularity.run(31,64,1,'serial')[0]
        for mode in ('static','medium','dynamic'):
            self.assertEqual(expected,task4_granularity.run(31,64,4,mode)[0])

    def test_metric(self):
        self.assertEqual(common.metric(10,5,2)['karp_flatt'],0)
        self.assertEqual(common.metric(10,10,4)['karp_flatt'],1)
        self.assertLess(common.metric(10,2,4)['karp_flatt'],0)

    def test_tamper_and_duration_rejected(self):
        before=common.clock()
        sum(range(100))
        after=common.clock()
        value=common.elapsed(before,after)
        verify_lab.timing(value)
        value['wall_seconds']+=1
        with self.assertRaises(ValueError):
            verify_lab.timing(value)
        with tempfile.TemporaryDirectory() as directory:
            path=Path(directory)/'bad.jsonl'
            path.write_text('{"task":"task1","schema":1,"record_sha256":"bad"}\n')
            with self.assertRaises(ValueError):
                verify_lab.read_log(path,'task1',True)


if __name__=='__main__':
    unittest.main()
