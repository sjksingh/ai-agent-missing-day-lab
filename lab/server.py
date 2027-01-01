"""The agent's only tool: run_sql over MCP stdio. One statement, 30 s, first 200 rows, every call logged. Holds the password."""
import sys,json,time,argparse,os,signal
import psycopg,urllib.request,urllib.error
HERE=os.path.dirname(os.path.abspath(__file__)); LIMIT=200
def env():
    return {k:v.strip('"\'') for k,v in (l.strip().split('=',1) for l in open(f'{HERE}/../.env') if '=' in l and l[0]!='#')}
def connect(setup):
    return psycopg.connect(host='127.0.0.1',port={'cube_vb':15461,'cube_vb_fresh':15462,'cube_vb_note':15462,'cube_vb_days':15463}[setup],dbname='cube',user='acme_reader',password=env()['ACME_SQL_PASSWORD'],connect_timeout=10,autocommit=True)
class Timeout(Exception): pass
def alarm(*_): raise Timeout()
def ch(setup,sql):
    e=env(); u,p={'truth':('default','CH_ADMIN_PASSWORD'),'ch_vb':('vb_reader','CH_AGENT_PASSWORD'),'ch_vb_fresh':('vb_fresh_reader','CH_AGENT_PASSWORD'),'ch_vb_note':('vb_fresh_reader','CH_AGENT_PASSWORD'),'ch_vb_days':('vb_days_reader','CH_AGENT_PASSWORD')}[setup]
    q=urllib.request.Request('http://127.0.0.1:58124/?default_format=JSONCompactStringsEachRowWithNames',data=sql.encode(),headers={'X-ClickHouse-User':u,'X-ClickHouse-Key':e[p]})
    try:
        with urllib.request.urlopen(q,timeout=35) as f:
            L=[]
            for line in f:
                L.append(line)
                if len(L)>LIMIT+1: break
        if not L: return {'error':'The statement returned no rows.'}
        rows=[json.loads(x) for x in L]
        if not all(isinstance(x,list) for x in rows): return {'error':'Do not use a FORMAT clause.'}
        return {'columns':rows[0],'rows':rows[1:LIMIT+1],'truncated':len(rows)>LIMIT+1}
    except urllib.error.HTTPError as x: return {'error':x.read().decode()[:600].strip()}
    except json.JSONDecodeError: return {'error':'Do not use a FORMAT clause.'}
    except TimeoutError: return {'error':'Stopped after 30 seconds.'}
    except urllib.error.URLError as x: return {'error':f'connection failed: {x}','infra':True}
def run_sql(setup,sql,log=None):
    t=time.time()
    r=pg(setup,sql) if setup.startswith('cube') else ch(setup,sql)
    if log: open(log,'a').write(json.dumps({'sql':sql,'seconds':round(time.time()-t,3),**r})+'\n')
    return r
def pg(setup,sql):
    r={}
    try:
        with connect(setup) as con:
            signal.signal(signal.SIGALRM,alarm); signal.alarm(30)
            try:
                cur=con.execute(sql)
                if cur.nextset(): r={'error':'Only one statement is allowed.'}
                elif cur.description is None: r={'error':'The statement returned no rows.'}
                else:
                    rows=cur.fetchmany(LIMIT+1); r={'columns':[d.name for d in cur.description],'rows':[[None if v is None else str(v) for v in x] for x in rows[:LIMIT]],'truncated':len(rows)>LIMIT}
            finally: signal.alarm(0)
    except Timeout: r={'error':'Stopped after 30 seconds.'}
    except psycopg.OperationalError as x: r={'error':str(x).strip()[:600],'infra':'connection' in str(x).lower()}
    except psycopg.Error as x: r={'error':str(x).strip()[:600]}
    return r
TOOL={'name':'run_sql','description':'Run one read-only SQL statement. Returns at most 200 rows.','inputSchema':{'type':'object','properties':{'sql':{'type':'string'}},'required':['sql'],'additionalProperties':False}}
if __name__=='__main__':
    a=argparse.ArgumentParser(); a.add_argument('--setup'); a.add_argument('--log'); a=a.parse_args()
    for line in sys.stdin:
        m=json.loads(line); i=m.get('id'); k=m.get('method')
        if i is None: continue
        if k=='initialize': res={'protocolVersion':m['params']['protocolVersion'],'capabilities':{'tools':{}},'serverInfo':{'name':'db','version':'1'}}
        elif k=='tools/list': res={'tools':[TOOL]}
        elif k=='tools/call':
            r=run_sql(a.setup,str(m['params']['arguments'].get('sql','')),a.log)
            res={'content':[{'type':'text','text':json.dumps({x:y for x,y in r.items() if x!='infra'})}],'isError':'error' in r}
        elif k=='ping': res={}
        else: print(json.dumps({'jsonrpc':'2.0','id':i,'error':{'code':-32601,'message':'unknown method'}}),flush=True); continue
        print(json.dumps({'jsonrpc':'2.0','id':i,'result':res}),flush=True)
