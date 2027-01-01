"""Rebuild Prometheus tests from the offline diagnostics fixture."""
from pathlib import Path
import tempfile, json
import sync220
root=Path(__file__).resolve().parent
d=json.loads((root/'dashboards/leonida-sync220.json').read_bytes())
q=[t['expr'] for panel in d['panels'] for t in panel.get('targets',[])]
with tempfile.TemporaryDirectory() as td:
    dest=Path(td)/'sample.json'
    sync220.install((root/'fixture-220.json'),120,dest,124)
    m={"leonida_"+k:v for k,v in sync220.metrics(dest,124).items()}
m["leonida_build"]=219
m.update(leonida_players_online=2,leonida_sync_frame250=2,leonida_sync_wait250=1,
         leonida_sync_trace_p95_peak=12.25,leonida_sync_target_p95_peak=0.25,
         leonida_sync_aim=15,leonida_sync_missing=3,leonida_sync_action_aimturn=1,
         leonida_sync_action_attempt=12,leonida_sync_action_paired=10,leonida_sync_action_noimpact=2)
def case(expr):
    if ' / ' in expr:
        value=[20,5,1000*100/1200][[k in expr for k in ('foot','vehicle','idle')].index(True)]
        return dict(expr=expr,eval_time='0m',exp_samples=[dict(labels='{}',value=value)])
    return dict(expr=expr,eval_time='0m',exp_samples=[dict(labels=expr+'{}',value=m[expr])])
doc=dict(rule_files=[],evaluation_interval='1m',tests=[dict(interval='1m',
   input_series=[dict(series=k+'{}',values=str(v)) for k,v in m.items()],promql_expr_test=[case(expr) for expr in q])])
(root/'dashboard-tests.yml').write_text(json.dumps(doc,indent=2),encoding='utf-8')

print(len(q),'expressions,',len(m),'series')
