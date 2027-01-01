"""500,000 made-up events of 2026, the same on every run. Every day has events, weekends, holidays and the last days of
December are quieter. Chosen so that December is slightly above November: there one lost day changes the answer most.
Writes lab/.out/events.csv: id,company_id,area,severity,points,created_at"""
import csv,datetime as dt,os,random
R=random.Random(2026); O=os.path.join(os.path.dirname(os.path.abspath(__file__)),'.out'); os.makedirs(O,exist_ok=True)
DAYS=[dt.date(2026,1,1)+dt.timedelta(i) for i in range(365)]; QUIET={(1,1),(7,3),(11,26),(11,27),(12,24),(12,25),(12,31)}
def weights(): return [(0.35 if d.weekday()>4 else 0.55 if (d.month,d.day) in QUIET else 0.8 if (d.month,d.day)>=(12,21) else 1)*(1+0.18*i/365)*R.uniform(.96,1.04) for i,d in enumerate(DAYS)]
rows=[]
for c,n in ((1,300000),(2,200000)):
    for d in R.choices(DAYS,weights(),k=n):
        h=R.choices(range(24),[1,1,1,1,1,2,3,5,8,10,10,9,8,9,10,9,8,6,4,3,2,2,1,1])[0]
        rows.append((dt.datetime(d.year,d.month,d.day,h,R.randrange(60),R.randrange(60)),c,R.choice(['uploads','mobile','sync','exports','search','reports']),R.choices(['low','medium','high','critical'],[40,35,18,7])[0],R.randint(1,9)))
rows.sort()
with open(O+'/events.csv','w',newline='') as f:
    w=csv.writer(f)
    for i,(t,c,fa,s,p) in enumerate(rows,1): w.writerow((i,c,fa,s,p,t))
print(len(rows),'events')
