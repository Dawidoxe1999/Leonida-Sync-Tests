import json
import unittest
import urllib.parse
import urllib.request
from unittest.mock import patch
from collector import State, ROOT
from probe import new_bucket,add,finish,snapshot_event,stage_minutes,STAGE_KEYS


class ParserTests(unittest.TestCase):
    def test_server_roster(self):
        from probe import roster_count
        self.assertEqual(roster_count('16:40:12 {"players":[{},{}],"sixm_status":1}'), 2)
        self.assertEqual(roster_count('{"players":[],"sixm_status":1}'), 0)
        self.assertIsNone(roster_count('{"resources":[],"sixm_status":1}'))
        self.assertIsNone(roster_count('{"players":null,"sixm_status":1}'))


    def test_spawn(self):
        b = new_bucket()
        add(b, "22:24:56 [stats] STATS from=14 ev=skin_make_failed why=not_on_foot unknown=0")
        add(b, "[stats] STATS from=14 ev=skin_changed")
        add(b, "[chat] [xel_core] [scene] #15 spawn 1 done")
        add(b, "22:24:56 [xel_core] [scene] #14 their own look: not on foot; LC2 spawn assembled=false")
        add(b, "[xel_core] [scene] #14 spawn 1 done")
        add(b, "[xel_core] [scene] #14 LC2 spawn blocked: landing not confirmed")
        m = finish(b)
        for key in ("skin_failed","skin_changed","skin_on_foot_error","spawn_done","spawn_blocked","spawn_fallback"):
            self.assertEqual(m[key],1)
        self.assertEqual(m["spawn_assembled"],0)
        self.assertNotIn("their own look",str(m))

    def test_xel(self):
        b = new_bucket()
        add(b, '[chat] [xel_core] [xlhealth] healthy=0 waiting=900 lost=10 rev=2')
        self.assertNotIn("xel_healthy",b)
        add(b,'22:11:23 [xel_core] [xlhealth] healthy=0 waiting=23 lost=6 rev=21201')
        add(b,'22:11:53 [xel_core] [xlhealth] healthy=1 waiting=1 lost=7 rev=21201')
        m = finish(b)
        self.assertEqual([m["xel_"+k] for k in ("healthy","waiting","lost","rev")],[0,23,7,21201])
        self.assertNotIn("xel_lost", finish(new_bucket()))

    def test_grouping(self):
        b=new_bucket()
        for line in ['gap src=player leap_m=22','gap src=ambient_shared leap_m=120',
                     'gap src=player leap_m=0','local_hp_loss network_impact_since_sample=1',
                     'population_coverage foot_expected=0 foot_ready=0 moving_ready=1 moving_expected=2']:
            add(b,'20:00:00 [stats] STATS from=42 ev='+line)
        for t in (40,36):
            add(b,f'[stats] STATS from=9 peer=1 frames=100 rtt_ms={t} frame_max_ms=1100')
        add(b,'[chat] [stats] STATS from=7 ev=gap src=player leap_m=240')
        add(b,'[xel_core] database: GAVE UP on one change (private): dummy_secret')
        m=finish(b)
        for k,v in dict(reporters=2,player_gaps=2,player_jumps=1,jump_max=22,
                        ambient_gaps=1,hp_network=1,db_abandoned=1,db_errors=1,
                        moving_checks=1,moving_short=1,long_frames=2,ping_ms=38).items():
            self.assertEqual(m[k],v)
        self.assertNotIn("foot_checks",m)
        self.assertNotIn("dummy_secret",str(m))

    def test_data_gap(self):
        s=State()
        self.assertNotIn(b'service_up',s.render())
        d=dict(system=dict(service_up=1,cpu_total_ticks=100,cpu_busy_ticks=20,sample_seconds=100,resources=74),
               run="r",end=60,buckets={"60":finish(new_bucket())})
        s.update(d)
        self.assertIn(b'leonida_reporters 0',s.render())
        self.assertNotIn(b'ping_ms',s.render())
        with patch("collector.time.time",return_value=s.last_ok+100):
            self.assertIn(b'collector_ok 0',s.render())
            self.assertNotIn(b'service_up',s.render())
        d.update(system=dict(service_up=0),run="",buckets={})
        s.update(d)
        self.assertNotIn(b'resources',s.render())
        self.assertIn(b'service_up 0',s.render())


def get(url):
    with urllib.request.urlopen(url,timeout=8) as r:
        return json.load(r)


class SyncTests(unittest.TestCase):
    def test_intervals(self):
        road = '17:52:12 [lrp_sync_diag] [syncRoad] period=15 density=30 asked=3 timeout=1 invalid=0 unavailable=0 unbound=0 shared=1 driver=1 near=2 frame=1 foot=1 footFrame=1 same=2 level=0 far=1 stuck=1 maxDm=125 relief=0 holds=0 skipped=0'
        view = '17:52:12 [lrp_sync_diag] [syncView] period=15 aim=3 missing=1 unknown=0 pairs=5 glass=3 bits=2 doors=0 body=0 settled=0 handoffs=2'
        b=new_bucket()
        for line in (road,road.replace('125','75'),view,view,road.replace('period=15','period=0'),view.replace('period=15','period=0'),road.replace('frame=1','frame=-1'),view.replace('missing=1','missing=4'),view+' label=1'):
            add(b,line)
        m=finish(b)
        self.assertEqual((m['sync_peak_m'],m['sync_density'],m['sync_frame'],m['sync_footframe']),(12.5,30,2,2))
        self.assertEqual((m['sync_missing'],m['sync_glass'],m['sync_bits'],m['sync_view_batches']),(2,6,4,2))
        self.assertNotIn('sync_label',m)
        self.assertEqual(m['reporters'],0)
    def test_stalls(self):
        b=new_bucket()
        for msg in ('traffic_stall src=npc_copy car=24','vehicle_recover src=ambient_shared car=24 why=persistent err_m=53.2',
                    'vehicle_recover src=ambient_shared car=34 why=flight err_m=340.3','vehicle_window requested=13 gate_site=20 gate_budget=61',
                    'pedspawn begin=11 matched=9 discover_timeout=0'):
            add(b,'[stats] STATS from=42 ev='+msg)
        m=finish(b)
        self.assertEqual((m['sync_stall_npc_copy'],m['sync_persistent'],m['sync_recovery_m']),(1,1,53.2))
        self.assertEqual((m['sync_gate_budget'],m['sync_matched'],m['sync_gate_site']),(61,9,20))
        self.assertNotIn('sync_peak_m',m)
        self.assertNotIn('sync_car',m)
    def test_observed_health(self):
        fight='[lrp_sync_diag] [syncFight] weapon=bare reported=9 hpBefore=120 hpAfter=120 armourBefore=5 armourAfter=5 ragdollReported=false overlap=false nearDeny=- afterMs=780 lowestHp=120 lowestArmour=5'
        b=new_bucket()
        for l in (fight, fight.replace('overlap=false','overlap=true'),fight.replace('lowestHp=120','lowestHp=88'),fight.replace('nearDeny=-','nearDeny=xel_state')):
            add(b,l)
        m=finish(b)
        self.assertEqual((m['sync_impacts'],m['sync_clean'],m['sync_no_loss']),(4,2,1))
    def test_dashboard_layout(self):
        for name in ('leonida','leonida-sync'):
            data=json.loads((ROOT/'dashboards'/(name+'.json')).read_bytes())
            positions=set()
            ids=set()
            for panel in data['panels']:
                self.assertNotIn(panel['id'],ids)
                ids.add(panel['id'])
                g=panel['gridPos']
                self.assertLessEqual(g['x']+g['w'],24)
                cells={(x,y) for x in range(g['x'],g['x']+g['w']) for y in range(g['y'],g['y']+g['h'])}
                self.assertFalse(positions & cells,panel['title'])
                positions.update(cells)


class SessionTests(unittest.TestCase):
    def test_motion_outcome(self):
        b=new_bucket()
        for item in ('traffic_burst_end gap_before_m=4 gap_after_m=1 travel_m=5',
                     'traffic_burst_end gap_before_m=22 gap_after_m=31.4 travel_m=0.0',
                     'traffic_burst_end gap_before_m=2 gap_after_m=4 travel_m=-1.0',
                     'vehicle_carry_end src=npc_copy read_mps=-1 owner_mps=12',
                     'vehicle_carry_end src=ambient_shared read_mps=0.1 owner_mps=8',
                     'traffic_stall src=ambient_shared kick_gate=forward'):
            add(b,'[stats] STATS from=42 ev='+item)
        m=finish(b)
        for name,val in dict(burst_ends=2,burst_better=1,burst_worse_still=1,carry_ends=1,carry_still=1,gate_kick_forward=1,gate_kick_sent=0).items():
            self.assertEqual(m['sync_'+name],val)

    def test_damage_peak(self):
        b=new_bucket()
        f='[lrp_sync_diag] [syncFight] weapon=bare hpBefore=170 armourBefore=33 lowestHp=0 lowestArmour=0 overlap=false nearDeny=- afterMs=696'
        for t in (f,f.replace('bare','other'),f.replace('false','true'),f.replace('170','30').replace('lowestHp=0','lowestHp=17')):
            add(b,t)
        m=finish(b)
        self.assertEqual((m['sync_bare_events'],m['sync_bare_deaths'],m['sync_bare_peak']),(2,1,170))
        self.assertNotIn('sync_bare_peak',finish(new_bucket()))

    def test_counts_and_gauges(self):
        b=new_bucket()
        r="[lrp_sync_diag] [syncRange] period=15 nearN=2 nearGot=281 nearGap=8 midN=1 midGot=70 midGap=20 farN=0 farGot=0 farGap=0 capped=0 during=1"
        a="[lrp_sync_diag] [syncApi] period=15 clients=2 bridge=1 nearby=2 camera=2"
        for line in (r,r,r.replace("15 ","0 "),r+" during=1","[chat] "+r,a,a.replace("bridge=1","bridge=2"),a.replace("nearby=2","nearby=3")):
            add(b,line)
        m=finish(b)
        for name,val in dict(range_batches=2,range_neargot=562,range_midgap=40,range_during=2,api_batches=2,api_clients=2,api_bridge=2).items():
            self.assertEqual(m["sync_"+name],val)
        self.assertNotIn("sync_pop_close",m)

    def test_pop_and_reject(self):
        b=new_bucket()
        p="[lrp_sync_diag] [syncPop] period=15 samples=3 close=1 shown=2 waitTwo=0 lostNear=1 gone=2 offTarget=12 scored=67 capped=0"
        for line in (p,p.replace("gone=2","gone=0"),p.replace("close=1","close=4"),p.replace("scored=67","scored=3"),
                     "[lrp_sync_diag] [syncReject] reason=object_xel_unknown count=3",
                     "[lrp_sync_diag] [syncReject] reason=xel_unknown count=1",
                     "[xel_core] [street] retry failed 4","[chat] [xel_core] [street] retry failed 4"):
            add(b,line)
        m=finish(b)
        for name,val in dict(pop_batches=1,pop_close=1,pop_offtarget=12,unknown_object=3,unknown_player=1,street_retry=1).items():
            self.assertEqual(m["sync_"+name],val)

    def test_trace_and_stalls(self):
        b=new_bucket()
        t="[stats] STATS from=21 ev=veh_trace role=traffic scored=141 err_p95=302.38 err_max=308.57 tgt_p95=0.03 actual_mps=0 owner_mps=31.4 away_m=61"
        s="[stats] STATS from=21 ev=traffic_stall src=ambient_shared gap_m=280.6"
        for line in (t,t.replace("141","6"),t.replace("traffic","player"),t.replace("0.03","-1"),s,s,s.replace("21","22"),s.replace("STATS","FLIGHT")):
            add(b,line)
        m=finish(b)
        for name,val in dict(trace_windows=1,trace_peak=308.57,trace_near_peak=308.57,target_p95_peak=0.03,body_behind=1,still_trace=1,stall_sources=2,top_stalls=2,stall_peak=280.6).items():
            self.assertEqual(m["sync_"+name],val)
        self.assertEqual(m['traffic_stalls'],3)
        self.assertNotIn('_stall_sources',m)

    def test_wait(self):
        b=new_bucket()
        add(b,"[stats] STATS from=1 peer=2 frames=811 late=17 got=132 lost=65 frame_max_ms=250 wait_max_ms=249")
        add(b,"[stats] STATS from=2 peer=1 frames=811 late=17 got=132 lost=65 frame_max_ms=120 wait_max_ms=608")
        m=finish(b)
        for name,val in dict(frame250=1,wait250=1,net_seq_gap=130,net_frames=1622,net_late=34).items():
            self.assertEqual(m["sync_"+name],val)


class StageTests(unittest.TestCase):
    a='[lrp_sync_diag] [syncAction] aimLate=1 aimStillMissing=1 aimEnded=1 aimTurn=1 attempt=3 native=1 unknown=1 paired=1 noImpact=1 large=1'
    r='[lrp_sync_diag] [syncReplica] retry=5 repeatGap=4 clear=1 checks=3 confirmed=2 retired=1 refused=1'

    def report(self,kind,n=1):
        ev=snapshot_event(self.r if kind=='Replica' else self.a)
        return [kind,*[n*x for x in ev[1:]]]

    def data(self,events,run='a',begin=0):
        times=[str(begin+60*(i+1)) for i in range(len(events))]
        return dict(run=run,stages=dict(zip(times,events)),end=int(times[-1]),
                    system=dict(service_up=1,cpu_total_ticks=100,cpu_busy_ticks=20,sample_seconds=1),
                    buckets={t:dict(sync_range_batches=4,sync_api_batches=4) for t in times})

    def test_strict_format(self):
        self.assertEqual(snapshot_event('23:10:01 '+self.r),['Replica',5,4,1,3,2,1,1])
        self.assertEqual(snapshot_event(self.a),['Action',1,1,1,1,3,1,1,1,1,1])
        for bad in ['chat '+self.a,self.r+' bad=2',self.r.replace('clear','retry'),
                    self.r.replace('retry=5','retry=4'),self.r.replace('refused=1','refused=0'),
                    self.a.replace('large=1','large=-1'),self.a.replace('paired=1','paired=3'),
                    self.a.replace('unknown=1','unknown=4')]:
            self.assertIsNone(snapshot_event(bad))

    def test_all_fields_repeats_and_silence(self):
        e=lambda n:[self.report(k,n) for k in STAGE_KEYS]
        d=self.data([e(3),e(3)+e(4)+e(5)+e(5),[]])
        stage_minutes(d)
        for kind,names in STAGE_KEYS.items():
            for name,count in zip(names,self.report(kind)[1:]):
                key='sync_'+kind.lower()+'_'+name.lower()
                self.assertNotIn(key,d['buckets']['60'])
                self.assertEqual(d['buckets']['120'][key],2*count)
                self.assertEqual(d['buckets']['180'][key],0)

    def test_reset_and_overflow(self):
        start=snapshot_event('lrp_sync_diag 1.7.0 restarted: 2 server, 1 client script')
        self.assertEqual(start,['start'])
        for marker in (start,['overflow']):
            a=lambda n:self.report('Action',n)
            d=self.data([[a(9)],[marker,a(11)],[a(12)],[a(1)],[a(2)]])
            stage_minutes(d)
            self.assertEqual([r.get('sync_action_attempt') for r in d['buckets'].values()],[None,None,3,None,3])

    def test_gap_and_heartbeat(self):
        r=self.report('Replica')
        d=self.data([[r],[],[],[r],[]])
        d['buckets']['120']['sync_api_batches']=0
        prior=stage_minutes(d)
        self.assertEqual([x.get('sync_replica_retry') for x in d['buckets'].values()],[None,None,None,None,0])
        later=self.data([[self.report('Replica',8)]],begin=420)
        stage_minutes(later,prior)
        self.assertNotIn('sync_replica_retry',later['buckets']['480'])

    def test_seed_incremental_and_new_service(self):
        s=State()
        d=self.data([[self.report('Replica',10)]])
        d['seeds']=[self.report('Replica',9)]
        s.update(d)
        self.assertEqual(s.last['sync_replica_retry'],5)
        s.update(self.data([[self.report('Replica',12)]],begin=60))
        self.assertEqual(s.last['sync_replica_retry'],10)
        s.update(self.data([[self.report('Replica',18)]],run='b',begin=120))
        self.assertNotIn('sync_replica_retry',s.metrics)


@unittest.skipUnless(__import__('os').getenv('RUN_LOCAL_MONITOR') == '1', 'optional local Grafana + Prometheus')
class RunningMonitor(unittest.TestCase):
    def test_local(self):
        g='http://127.0.0.1:3030'
        p='http://127.0.0.1:9090'
        self.assertEqual(get(g+'/api/health')['database'],'ok')
        remote=get(g+'/api/dashboards/uid/leonida-live')['dashboard']
        source=json.loads((ROOT/'dashboards/leonida.json').read_text(encoding="utf-8"))
        self.assertEqual(len(remote['panels']),len(source['panels']))
        self.assertEqual(get(g+'/api/datasources/uid/leonida-prom/health')['status'].lower(),'ok')
        for panel in source['panels']:
            for target in panel.get('targets',[]):
                expr=target['expr'].replace('$__range','1h')
                response=get(p+'/api/v1/query?'+urllib.parse.urlencode(dict(query=expr)))
                self.assertEqual(response['status'],'success',expr)
        self.assertEqual(get(p+'/api/v1/query?query=leonida_collector_ok')['data']['result'][0]['value'][1],'1')
        extra=get(g+'/api/dashboards/uid/leonida-sync')['dashboard']
        self.assertEqual(extra['panels'], json.loads((ROOT/'dashboards/leonida-sync.json').read_bytes())['panels'])
        for panel in extra['panels']:
            for target in panel.get('targets',[]):
                expr=target['expr'].replace('$__range','1h')
                response=get(p+'/api/v1/query?'+urllib.parse.urlencode(dict(query=expr)))
                self.assertEqual(response['status'],'success',expr)
        for metric in ('sync_view_batches','sync_road_batches','sync_density','sync_range_batches','sync_api_batches'):
            result=get(p+'/api/v1/query?query=leonida_'+metric)['data']['result']
            self.assertTrue(result,metric)
        rules=get(p+'/api/v1/rules')['data']['groups'][0]['rules']
        self.assertEqual(len(rules),8)
        self.assertTrue(all(r['health']=='ok' for r in rules))


if __name__=='__main__':
    unittest.main()
