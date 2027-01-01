from pathlib import Path
import json,re,unittest
import probe

dash=json.loads(Path(__file__).with_name('leonida-replica-lab.json').read_text(encoding="utf-8"))
vehicle="ev=replica_first_car admit=2_3_0_1_0 bound=2_3_0_1_0 screen=1_2_0_1_1 coll=1_1_0_2_0 delay=2_1_1_1 at_screen=3_1_1 cap=0"
ped=vehicle.replace('_car','_ped').replace('cap=0','cap=1')
combat="ev=melee_npc peer=0 npc=4 stale=1 unknown=1 empty=2 proposed=3 hp_drop=1 no_drop=1 unread=1 call_failed=0 absent=0"
def parse(lines):
    b=probe.new_bucket()
    for i,line in enumerate(lines):
        probe.add(b,"00:01:02 [stats] STATS from="+str(8000+i)+" "+line)
    return probe.finish(b)
class Checks(unittest.TestCase):
    def test_delivery(self):
        for line in (vehicle,ped,combat):
            self.assertLess(len(line),400)
            self.assertRegex(line,r"^[A-Za-z0-9_=\. -]+$")
        result=parse([vehicle,ped,combat,vehicle+" skipped=1"])
        self.assertEqual(result["sync_first_car_reports"],2)
        self.assertEqual(result["sync_first_car_from5to10"],4)
        self.assertEqual(result["sync_first_car_late"],2)
        self.assertEqual(result["sync_first_ped_cap"],1)
        self.assertEqual(result["sync_npc_npc"],4)
        self.assertEqual(result["sync_npc_hp_drop"],1)
        self.assertFalse(any("800" in k for k in result))
    def test_incomplete(self):
        for line in (vehicle.replace('1_2_0_1_1','1_2_0_1'),vehicle.replace('3_1_1','3_1_2'),
                     vehicle.replace('cap=0','cap=2'),combat+' npc=9',combat[:52],combat+' extra=0',
                     combat.replace('unknown=1','unknown=-1'),vehicle.replace('_car','_plane'),
                     "ev=traffic_pop show=3,1", "ev=heartbeat"):
            r=parse([line])
            self.assertFalse(any(k.startswith(('sync_npc_','sync_first_')) for k in r),line)
    def test_dashboard(self):
        data=parse([vehicle,ped,combat])
        panels=[x for x in dash['panels'] if x['type']=='timeseries']
        self.assertEqual(len(panels),10)
        positions=set()
        series=0
        for p in dash['panels']:
            g=p["gridPos"]
            for x in range(g["x"],g["x"]+g["w"]):
                for y in range(g["y"],g["y"]+g["h"]):
                    self.assertLess(x,24)
                    self.assertNotIn((x,y),positions)
                    positions.add((x,y))
            for q in p.get('targets',[]):
                self.assertEqual(q['datasource']['uid'],'leonida-prom')
                self.assertTrue(q['expr'].startswith("leonida_sync_"))
                self.assertIn(q['expr'].removeprefix('leonida_'),data)
                series+=1
        self.assertEqual(series,45)
if __name__=="__main__":
    unittest.main(verbosity=2)
