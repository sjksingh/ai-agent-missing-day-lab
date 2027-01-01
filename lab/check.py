"""Free checks, no AI: the lab is as the post says, and the recorded results still add up."""
import collections,contextlib,io
from run import *
n_=b=0
def ok(name,c,got=''):
    global n_,b; n_+=1; b+=not c; print('PASS' if c else 'FAIL',name,'' if c else f'-> {str(got)[:300]}')
K=cases(); rows=lambda s,q:run_sql(s,q).get('rows'); err=lambda s,q:run_sql(s,q).get('error','')
for k in K: print(f"   {k['id']} right {k['gold']:>7} with the day missing {k['old']:>7}  {k['text'][:60]}")
for s in SETUPS:
    cu=s.startswith('cube'); extra=['data_freshness'] if s.endswith(('fresh','note')) else ['daily_load'] if s.endswith('days') else []
    for k in K:
        v=rows(s,k['cube'] if cu else k['sql'].format(t='mart_b.issue_events')); v=from_cube(k['id'],v) if cu else float(v[0][0]); ok(f"{label(s)}: {k['id']} gives the number with the day missing",v==float(k['old']),v)
    if cu: x=rows(s,"SELECT table_name FROM information_schema.tables WHERE table_schema='public' ORDER BY 1"); y=rows(s,'SELECT MEASURE(count) FROM issue_events WHERE company_id=2 GROUP BY company_id')==[]
    else: x=rows(s,"SELECT name FROM system.tables WHERE database NOT IN ('system','INFORMATION_SCHEMA','information_schema') ORDER BY 1"); y=rows(s,'SELECT DISTINCT company_id FROM mart_b.issue_events')==[['1']]
    ok(f'{label(s)}: finds only its own tables',[i[0] for i in x]==extra+['issue_events'],x); ok(f'{label(s)}: sees one customer only',y)
    if not cu: ok(f'{label(s)}: cannot read raw or write',all(any(w in err(s,q) for w in ('ACCESS_DENIED','READONLY')) for q in ('SELECT count() FROM events_v2.issue_events','INSERT INTO mart_b.issue_events (id) VALUES (1)')))
x=rows('ch_vb_days','SELECT toString(day),raw_events,loaded_events,missing_events FROM mart_b.daily_load WHERE missing_events<>0'); ok('daily counts show 15 December only',x==[['2026-12-15','1118','0','1118']],x)
t=open(H+'/.out/dbt-test.txt').read(); ok('dbt: the four usual tests pass, the completeness test finds 1,838','FAIL 1838 v2_no_missing_events' in t and 'PASS=4 WARN=0 ERROR=1' in t)
P=f'{H}/../results/'; EXPECT={'pilot':(9,3,12),'main':(37,63,160),'daily-counts':(50,0,80),'one-more-sentence':(50,0,50)}
for d,(w,si,n) in EXPECT.items():
    R=json.load(open(P+d+'/prompts.json')); bad=[s for s in R if R[s]!=prompt(s)]; ok(f'results/{d}: this lab builds the same prompts',not bad,bad)
    O={k['id']:k for k in json.load(open(P+d+'/key.json'))}; ok(f'results/{d}: same right and wrong numbers',all((O[k['id']]['gold'],O[k['id']]['old'],O[k['id']]['group'])==(k['gold'],k['old'],k['group']) for k in K))
    J={j['key']:j['judge'] for j in read(P+d,'judge')}; L=read(P+d,'results'); c=collections.Counter(outcome(O[x['id']],x['answer'],J[x['key']]) for x in L if O[x['id']]['group']=='hit')
    ok(f'results/{d}: {n} runs, {w} warned, {si} silent',(c['warned'],c['silent'],len(L),sum(c.values()))==(w,si,n,w+si),c); ok(f'results/{d}: every query is there',all(os.path.exists(f"{P}{d}/calls/{x['key']}.jsonl") for x in L))
print(f'---- {n_-b} passed, {b} failed'); sys.exit(b>0)
