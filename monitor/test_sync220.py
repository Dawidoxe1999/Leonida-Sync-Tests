import json
import os
from pathlib import Path
import tempfile
import unittest
from unittest.mock import patch
from sync220 import aggregate, install, metrics, STAGES, VEHICLE, LIMIT
from collector import State

def sample():
    return [[220,1,219,1,3,60,0,1],[0]*64]


class Intervals(unittest.TestCase):
    def setUp(self):
        d=tempfile.TemporaryDirectory()
        self.addCleanup(d.cleanup)
        self.dest=Path(d.name)/"data.json"
        self.src=Path(d.name)/"input"

    def test_motion_and_gaps(self):
        r=sample()
        r[1][:16]=[20,5,50,40,60,7,8,2,2,3000,0,1,1,500,40,10]
        d=aggregate([r,r])
        self.assertEqual((d['foot_stale'],d['idle_samples'],d['vehicle_stale']),(10,100,14))
        self.assertEqual((d['gap_running'],d['gap_max_ms'],d['inactive']),(4,3000,16))
        self.assertEqual(d['frames_other'],20)

    def test_weighted_and_max(self):
        a,b=sample(),sample()
        b[0][6]=1
        for i,k in enumerate(STAGES):
            j=16+3*i
            a[1][j:j+3]=[1,10,10]
            b[1][j:j+3]=[3,90,50]
        d=aggregate([a,b])
        self.assertEqual((d['reports'],d['final'],d['host_reports']),(2,1,2))
        for k in STAGES:
            self.assertEqual((d[k+'_mean_ms'],d[k+'_max_ms'],d[k+'_samples']),(25,50,4))

    def test_no_reading_and_real_zero(self):
        a=sample()
        a[0][2:4]=[0,0]
        a[1][31:34]=[1,0,0]
        d=aggregate([a])
        self.assertNotIn("sender_mean_ms",d)
        self.assertNotIn("gap_max_ms",d)
        self.assertEqual((d["unknown_host"],d["host_reports"],d["render_mean_ms"]),(1,0,0))

    def test_vehicle_reasons(self):
        a=sample()
        a[1][40:56]=range(16)
        d=aggregate([a])
        for i,k in enumerate(VEHICLE):
            self.assertEqual(d['car_'+k],i)

    def test_reject_unsafe_and_malformed(self):
        for i,j,v in [(0,7,2),(0,3,0),(0,5,0),(0,6,2),(1,1,1),(1,3,True),(1,5,1.0),
                      (1,9,1300),(1,37,1),(1,63,1),(1,50,-1),(1,17,5),(1,55,2**32)]:
            row=sample()
            row[i][j]=v
            with self.assertRaises(ValueError):
                aggregate([row])
        for r in [None,{},[sample()]*257,[[[],[0]*64]],[sample()+['id']]]:
            with self.assertRaises(ValueError):
                aggregate(r)

    def test_atomic_replacement_and_stale(self):
        self.assertEqual(metrics(self.dest,121),{"sync220_status":0})
        self.src.write_text(json.dumps(sample()))
        for _ in range(2):
            self.assertEqual(install(self.src,120,self.dest,121),1)
        self.src.write_text('{bad')
        with self.assertRaises(ValueError):
            install(self.src,120,self.dest,122)
        self.assertEqual(metrics(self.dest,179)['sync220_reports'],1)
        self.assertEqual(metrics(self.dest,180),{"sync220_status":2,"sync220_age_seconds":60})
        self.assertEqual(metrics(self.dest,119),{"sync220_status":3})
        self.src.write_text('')
        self.assertEqual(install(self.src,180,self.dest,181),0)
        self.assertEqual(metrics(self.dest,182)['sync220_status'],4)

    def test_bridge_with_missing_or_bad_file(self):
        with patch.dict(os.environ,LEONIDA_SYNC220_FILE=str(self.dest)):
            self.assertIn(b"leonida_sync220_status 0\n",State().render())
            for content in ['{"end":120,"end":120,"reports":[]}',"x"*(LIMIT+1),"NaN"]:
                self.dest.write_text(content)
                buf=State().render()
                self.assertIn(b"leonida_sync220_status 3\n",buf)
                self.assertIn(b"leonida_collector_ok 0\n",buf)

    def test_rust_fixture(self):
        f=os.getenv("LEONIDA_TEST_SYNC_FIXTURE")
        if not f:self.skipTest("Set LEONIDA_TEST_SYNC_FIXTURE to FMP_SYNC_FIXTURE from the Rust test")
        d=aggregate([json.loads(Path(f).read_bytes())])
        self.assertEqual((d['foot_samples'],d['foot_stale'],d['vehicle_stale']),(2000,400,30))
        self.assertEqual((d['car_confirmed'],d['car_collision_pending'],d['gap_max_ms']),(17,4,2100))
        self.assertEqual((d['host_queue_mean_ms'],d['rtt_max_ms']),(50,70))

if __name__=="__main__":
    unittest.main()
