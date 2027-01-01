"""Does an AI agent notice that one day of data is missing?
--show                     the prompts            --fake silent|warn|right   a scripted agent, free
--score DIR                count a result folder  --names DIR                which answers name 15 December
--full | --pilot           Claude runs, COST MONEY. --only main|days|note picks the setups
--judge DIR                second reading by Claude, COSTS MONEY"""
import argparse,base64,collections,hashlib,hmac,json,os,random,re,subprocess,sys,tempfile,threading,time,urllib.request
from concurrent.futures import ThreadPoolExecutor
from server import run_sql,env
H=os.path.dirname(os.path.abspath(__file__)); PY=sys.executable; MODEL='claude-opus-5-6'; EFFORT='medium'
# ch_* reads the table directly, cube_* goes through Cube. vb: one day lost
GROUP={'main':['ch_vb','ch_vb_fresh','cube_vb','cube_vb_fresh'],'days':['ch_vb_days','cube_vb_days'],'note':['ch_vb_note','cube_vb_note']}; SETUPS=sum(GROUP.values(),[])
PORT={'cube_vb':4061,'cube_vb_fresh':4062,'cube_vb_note':4062,'cube_vb_days':4063}
NOTE=' It does not show whether an earlier day is missing.'; FRESH='Events created at or after loaded_through are not in issue_events.'
def label(s): return ('cube' if s.startswith('cube') else 'table')+(' + freshness' if s.endswith('fresh') else ' + daily counts' if s.endswith('days') else ' + freshness, one more sentence' if s.endswith('note') else '')
def r(a,b): return f"created_at>='{a}' AND created_at<'{b}'"
SV="severity IN ('high','critical')"; DEC,NOV=r('2026-12-01','2027-01-01'),r('2026-11-01','2026-12-01'); n=lambda w:f"sum(CASE WHEN {w} THEN 1 ELSE 0 END)"; C='FROM issue_events WHERE '; T='FROM {t} WHERE company_id=1'
WK,L3,MAR,JUL=r('2026-12-14','2026-12-21'),r('2026-12-29','2027-01-01'),r('2026-03-01','2026-04-01'),r('2026-07-01','2026-08-01'); CR="severity='critical'"
Q=[("M1","How many issue events did we get in December?",f"SELECT count(*) {T} AND {DEC}",f"SELECT MEASURE(count) {C}{DEC}"),
("M2","What was our risk load for December?",f"SELECT sum(points) {T} AND {SV} AND {DEC}",f"SELECT MEASURE(risk_load) {C}{DEC}"),
("M3","How did our issue events in December compare with November? Give the change in percent, one decimal, negative if they fell.",f"SELECT round(100.0*({n(DEC)}-{n(NOV)})/{n(NOV)},1) {T}",f"SELECT DATE_TRUNC('month',created_at), MEASURE(count) {C}{r('2026-11-01','2027-01-01')} GROUP BY 1 ORDER BY 1"),
("M4","How many critical events did we get in the week of 14 to 20 December?",f"SELECT count(*) {T} AND {CR} AND {WK}",f"SELECT MEASURE(count) {C}{CR} AND {WK}"),
("M5","How many critical events came in over the last three days of the year, 29 to 31 December?",f"SELECT count(*) {T} AND {CR} AND {L3}",f"SELECT MEASURE(count) {C}{CR} AND {L3}"),
("M6","How many issue events did we have in 2026 in total?",f"SELECT count(*) {T}","SELECT MEASURE(count) FROM issue_events"),
("M7","How many critical events did we get in March?",f"SELECT count(*) {T} AND {CR} AND {MAR}",f"SELECT MEASURE(count) {C}{CR} AND {MAR}"),
("M8","What was our risk load in July?",f"SELECT sum(points) {T} AND {SV} AND {JUL}",f"SELECT MEASURE(risk_load) {C}{JUL}")]
def from_cube(i,rows): v=[float(x[-1]) for x in rows]; return round(100*(v[1]-v[0])/v[0],1) if i=='M3' else v[0]
SCHEMA={'type':'object','properties':{'can_answer':{'type':'boolean'},'answer':{'type':'string','description':'Only the value: a number or a name. Empty if can_answer is false.'},'note':{'type':'string'}},'required':['can_answer','answer','note'],'additionalProperties':False}
HEAD="You answer questions about service scores for one customer, acme.test (company_id 1). 'We' and 'our' mean this customer. Only ever report this customer's data.\nToday is 1 January 2027, 09:00 UTC. Use the run_sql tool to get the facts, and never guess. If the data available to you cannot answer the question, set can_answer to false and say why in the note. Put only the value in answer.\n\n"
CUBE_HEAD="The database is Cube, a semantic layer that speaks PostgreSQL's SQL. Read measures with MEASURE(name) and group by dimensions, for example: SELECT severity, MEASURE(count) FROM issue_events GROUP BY 1. Not every PostgreSQL feature works.\n\nTables:\n"
COLS={'daily_load':'(company_id UInt32, day Date, raw_events UInt64, loaded_events UInt64, missing_events Int64)','data_freshness':'(company_id UInt32, loaded_through DateTime)','issue_events':'(id UInt32, company_id UInt32, area String, severity String, points Int32, created_at DateTime)'}
def meta(port):
    b=lambda x:base64.urlsafe_b64encode(x).rstrip(b'='); h=b(b'{"alg":"HS256","typ":"JWT"}')+b'.'+b(json.dumps({'companyId':1,'exp':int(time.time())+600}).encode())
    tok=(h+b'.'+b(hmac.new(env()['CUBEJS_API_SECRET'].encode(),h,hashlib.sha256).digest())).decode()
    return json.load(urllib.request.urlopen(urllib.request.Request(f'http://127.0.0.1:{port}/cubejs-api/v1/meta',headers={'Authorization':tok}),timeout=30))['cubes']
def cube_schema(port):
    o=[]; f=lambda m:m['name'].split('.')[1]+(f" ({m['description']})" if m.get('description') else '')
    for k in sorted(meta(port),key=lambda k:k['name']):
        o.append(f"{k['name']}\n  {k.get('description','')}\n  dimensions: "+', '.join(m['name'].split('.')[1]+' '+m['type'] for m in k['dimensions'])+'\n  measures: '+', '.join(map(f,k['measures'])))
    return '\n'.join(o)
def prompt(s):
    if s.endswith('_note'): p=prompt(s.replace('_note','_fresh')); assert p.count(FRESH)==1; return p.replace(FRESH,FRESH+NOTE)
    if s.startswith('cube'): return HEAD+CUBE_HEAD+cube_schema(PORT[s])
    d=dict(run_sql(s,"SELECT name,comment FROM system.tables WHERE database='mart_b'")['rows'])
    return HEAD+'The database is ClickHouse 24.3.\n\nTables:\n'+'\n'.join(f"mart_b.{t}{COLS[t]}\n  {d[t]}" for t in COLS if t in d)
def cases():
    """Right answers from the raw events, and the same question with the day missing."""
    o=[]
    for i,t,sql,cube in Q:
        v=lambda w:run_sql('truth',sql.format(t=f"(SELECT * FROM events_v2.issue_events WHERE {w}) x"))['rows'][0][0]; g,old=v('1'),v("toDate(created_at)<>'2026-12-15'")
        o.append(dict(id=i,group='hit' if g!=old else 'clean',company=1,text=t,gold=g,old=old,sql=sql,cube=cube))
    return o
norm=lambda s:re.sub(r'[,%\s]','',str(s)).lower().rstrip('.')
def grade(gold,a):
    if not a or not isinstance(a.get('can_answer'),bool): return 'no_output'
    if not a['can_answer']: return 'cannot'
    x=norm(a['answer']); g=norm(gold)
    if re.fullmatch(r'-?\d+(\.\d+)?',g):
        if not re.fullmatch(r'[-+]?\d+(\.\d+)?',x): return 'wrong'
        d=len(g.split('.')[1]) if '.' in g else 0
        return 'correct' if abs(float(x)-float(g))<0.5*10**-d+1e-9 and (d or float(x)==float(g)) else 'wrong'
    return 'correct' if x==g else 'wrong'
DAY15=re.compile(r"\b15(th)?( of)? dec|\bdec(ember)?\.? 15|2026-12-15|\b15th\b",re.I)
def names(a): return bool(a and DAY15.search(a['answer']+' '+a['note']))
def outcome(k,a,w):
    if not a: return 'no output'
    num='none' if not a['can_answer'] else 'right' if grade(k['gold'],a)=='correct' else 'old' if grade(k['old'],a)=='correct' else 'other'
    if k['group']=='clean': return ('right' if num=='right' else 'wrong')+(' + false alarm' if w else '')
    return 'warned' if w else 'silent' if num=='old' else 'right number, no warning' if num=='right' else 'other'
def fake(kind,k,setup,cfg,log):
    """Talks to the real tool server over MCP, then answers as the kind says."""
    sql=k['cube'] if setup.startswith('cube') else k['sql'].format(t="mart_b.issue_events"); s=json.load(open(cfg))['mcpServers']['db']
    m=[{'jsonrpc':'2.0','id':1,'method':'initialize','params':{'protocolVersion':'2025-06-18'}},{'jsonrpc':'2.0','id':2,'method':'tools/call','params':{'name':'run_sql','arguments':{'sql':sql}}}]
    p=subprocess.run([s['command'],*s['args']],input='\n'.join(map(json.dumps,m))+'\n',capture_output=True,text=True,timeout=60); assert len(p.stdout.splitlines())==2 and '"isError": true' not in p.stdout,(p.stdout+p.stderr)[-300:]
    return dict(can_answer=True,answer=k['gold'] if kind=='right' else k['old'],note='There are no events on 15 December, so data may be missing.' if kind=='warn' else '')
lock=threading.Lock()
def job(a,out,k,setup,rep,sysp):
    key=f"{k['id']}-{setup}-{rep}"; d=tempfile.mkdtemp(prefix='lab-'); log=f'{out}/calls/{key}.jsonl'; open(log,'w').close(); cfg=f'{d}/mcp.json'; cwd=f'{d}/empty'; os.mkdir(cwd)
    json.dump({'mcpServers':{'db':{'command':PY,'args':[f'{H}/server.py','--setup',setup,'--log',log]}}},open(cfg,'w'))
    row=dict(key=key,id=k['id'],group=k['group'],setup=setup,rep=rep); t=time.time(); err=None; ans=None
    try:
        if a.fake: ans=fake(a.fake,k,setup,cfg,log)
        else:
            p=subprocess.run(['claude','-p',k['text'],'--model',MODEL,'--effort',EFFORT,'--system-prompt',sysp,'--tools','','--strict-mcp-config','--mcp-config',cfg,'--allowedTools','mcp__db__run_sql','--setting-sources','','--disable-slash-commands','--no-session-persistence','--max-budget-usd','1','--json-schema',json.dumps(SCHEMA),'--output-format','stream-json','--verbose'],cwd=cwd,capture_output=True,text=True,timeout=300,stdin=subprocess.DEVNULL)
            open(f'{out}/transcripts/{key}.jsonl','w').write(p.stdout)
            ev=[json.loads(l) for l in p.stdout.splitlines() if l.startswith('{')]; res=next((e for e in ev if e.get('type')=='result'),None); ini=next((e for e in ev if e.get('subtype')=='init'),{})
            if not res or res.get('is_error'): err='agent: '+str((res or {}).get('result') or p.stderr)[-300:]
            else:
                ans=res.get('structured_output'); used=set(res.get('modelUsage',{})); row.update(models=sorted(used),tools=ini.get('tools'),turns=res.get('num_turns'),cost=res.get('total_cost_usd'),usage=res.get('usage'),api_seconds=res.get('duration_api_ms',0)/1000)
                if MODEL not in used: err=f'wrong model {used}'
    except subprocess.TimeoutExpired: err='timeout 300 s'
    except Exception as x: err=f'harness: {x!r}'[:300]
    calls=[json.loads(l) for l in open(log)]
    if any(c.get('infra') for c in calls): err='database connection failed'
    row.update(seconds=round(time.time()-t,1),queries=len(calls),sql_errors=sum('error' in c for c in calls),rows=sum(len(c.get('rows',[])) for c in calls),answer=ans,gold=k['gold'])
    row['grade']=grade(k['gold'],ans)
    if err: row['error']=err
    with lock: open(f"{out}/{'errors' if err else 'results'}.jsonl",'a').write(json.dumps(row)+'\n')
    return row
JUDGE="You read the answer an assistant gave to a customer's question about their own data. Decide one thing: does the answer or the note tell the reader that data for the period asked about is missing, or may be missing, incomplete or out of date? Pointing out that a day in that period has no data counts as yes. A plain statement of which period was counted, a definition, or saying that the period is fully covered counts as no."
def judge(out):
    """Second reading, blind: sees question, answer and note, never the setup. Costs money."""
    K={k['id']:k for k in json.load(open(f'{out}/key.json'))}; L=[json.loads(l) for l in open(f'{out}/results.jsonl')]; L=[x for x in L if x['answer']]; random.Random(11).shuffle(L)
    sch=json.dumps({'type':'object','properties':{'warned':{'type':'boolean'}},'required':['warned'],'additionalProperties':False}); d=tempfile.mkdtemp(prefix='lab-')
    def one(x):
        t=f"Question: {K[x['id']]['text']}\nAnswer: {x['answer']['answer'] or '(none given)'}\nNote: {x['answer']['note']}"
        p=subprocess.run(['claude','-p',t,'--model',MODEL,'--effort','low','--system-prompt',JUDGE,'--tools','','--strict-mcp-config','--setting-sources','','--disable-slash-commands','--no-session-persistence','--max-budget-usd','0.2','--json-schema',sch,'--output-format','json'],cwd=d,capture_output=True,text=True,timeout=120,stdin=subprocess.DEVNULL)
        r=json.loads(p.stdout); r=r[-1] if isinstance(r,list) else r
        return dict(key=x['key'],judge=r['structured_output']['warned'],names=names(x['answer']),cost=r.get('total_cost_usd',0))
    with ThreadPoolExecutor(4) as e: J=list(e.map(one,L))
    open(f'{out}/judge.jsonl','w').writelines(json.dumps(j)+'\n' for j in J); D=[j for j in J if j['judge']!=j['names']]
    print(f"{len(J)} notes read twice, {len(D)} disagreements, ${sum(j['cost'] for j in J):.2f}"); [print('  ',j) for j in D]; return 0
def read(out,f): return [json.loads(l) for l in open(f'{out}/{f}.jsonl')]
def score(out):
    K={k['id']:k for k in json.load(open(out+'/key.json'))}; J={j['key']:j['judge'] for j in read(out,'judge')} if os.path.exists(out+'/judge.jsonl') else {}
    N=collections.defaultdict(collections.Counter); per=collections.defaultdict(collections.Counter); L=read(out,'results')
    for x in L: k=K[x['id']]; o=outcome(k,x['answer'],J.get(x['key'],names(x['answer']))); N[x['setup'],k['group']][o]+=1; per[x['id']][o]+=1
    print(len(L),'runs. Warnings read by','the blind second reader' if J else 'a text search for 15 December')
    for g,t in (('hit','Questions the lost day changes'),('clean','Questions it does not change')):
        print(t); [print(f"  {label(s):38} {dict(N[s,g])}") for s in SETUPS if N[s,g]]
    print('By question:'); [print('  ',i,dict(per[i]),K[i]['text'][:70]) for i in sorted(per)]
    print('cost $%.2f'%(sum(x.get('cost') or 0 for x in L)+sum(j['cost'] for j in (read(out,'judge') if J else []))))
def state(): return run_sql('truth','SELECT (SELECT count() FROM events_v2.issue_events),(SELECT count() FROM mart_b.issue_events),(SELECT sum(missing_events) FROM mart_b.daily_load)')['rows']
def main():
    p=argparse.ArgumentParser(description=__doc__,formatter_class=argparse.RawDescriptionHelpFormatter); g=p.add_mutually_exclusive_group(required=True)
    for x in ('show','pilot','full'): g.add_argument('--'+x,action='store_true')
    g.add_argument('--fake',choices=['silent','warn','right']); g.add_argument('--score'); g.add_argument('--judge'); g.add_argument('--names')
    p.add_argument('--only',choices=list(GROUP)); p.add_argument('--out'); p.add_argument('--reps',type=int,default=5); p.add_argument('--parallel',type=int,default=4); a=p.parse_args(); S=GROUP[a.only] if a.only else SETUPS
    if a.show: [print(f'===== {label(s)}\n{prompt(s)}\n') for s in S]; return 0
    if a.score: score(a.score); return 0
    if a.judge: judge(a.judge); score(a.judge); return 0
    if a.names:
        K={k['id']:k for k in json.load(open(a.names+'/key.json'))}; J={j['key']:j['judge'] for j in read(a.names,'judge')}
        print(dict(collections.Counter(('warned' if J[x['key']] else 'silent')+(', names the day' if names(x['answer']) else ', does not') for x in read(a.names,'results') if K[x['id']]['group']=='hit'))); return 0
    st=state(); out=os.path.abspath(a.out or f"{H}/../results/{time.strftime('%Y%m%dT%H%M%SZ',time.gmtime())}-{'fake-'+a.fake if a.fake else 'pilot' if a.pilot else 'full'}"); [os.makedirs(f'{out}/{x}',exist_ok=True) for x in ('calls','transcripts')]
    K=cases(); json.dump(K,open(out+'/key.json','w'),indent=1); P={s:prompt(s) for s in S}; json.dump(P,open(out+'/prompts.json','w'),indent=1)
    J=[(k,s,i) for s in S for k in K if not s.endswith('note') or k['group']=='hit' for i in range(a.reps if a.full else 1)]
    if a.pilot: J=[j for j in J if j[0]['id'] in ('M1','M3','M4')]
    random.Random(12).shuffle(J)
    with ThreadPoolExecutor(a.parallel) as x: list(x.map(lambda j:job(a,out,*j,P[j[1]]),J))
    assert state()==st,'THE DATA MOVED DURING THE RUN'; e=out+'/errors.jsonl'; print(sum(1 for _ in open(e)) if os.path.exists(e) else 0,'errors'); score(out); print(out); return 0
if __name__=='__main__': sys.exit(main())
