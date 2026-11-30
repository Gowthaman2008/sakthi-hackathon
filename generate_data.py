"""Synthetic demonstration data only. No real ABT-CPD records. Python 3.11+, stdlib."""
import csv, random, math, json
from pathlib import Path
from datetime import date,timedelta
R=random.Random(36); OUT=Path(__file__).parent/'data'; OUT.mkdir(exist_ok=True)
CATS=['Quality deviation','Physical defect','Packaging','Contamination / foreign matter','Infestation','Sensory characteristics','Weight / quantity','Process defect','Customer-specific concern']
DESC=['Quality differs from approved sample','Physical damage observed on receipt','Seal integrity issue reported','Foreign material reported by customer','Signs of infestation reported during inspection','Unusual sensory characteristics reported','Quantity below declared specification','Process-related inconsistency reported','Customer specification mismatch reported']
CAUSE=['Process variability','Handling damage','Sealing variation','Possible contamination pathway','Storage control gap','Process temperature variation','Filling variation','Process control drift','Specification mismatch']
ACTION=['Review process limits and repeat quality check','Review handling records and inspect affected lots','Inspect seals and verify sealing settings','Escalate to QA for investigation and isolate affected lot','Review storage and pest control records with QA','Review process records and repeat approved sensory check','Verify calibrated weighing and filling checks','Review control charts and investigate drift','Confirm customer requirements and release criteria']
B=[]; C=[]; epoch=date(2007,1,1); end=date(2025,12,31); obs=end+timedelta(days=30)
for y in range(2007,2026):
 start=date(y,1,1); span=(date(y+1,1,1)-start).days
 for n in range(500):
  d=start+timedelta(days=R.randrange(span)); product=f'P{R.randint(1,6):02d}'; line=f'L{R.randint(1,4):02d}'; customer=f'C{R.randint(1,24):03d}'; supplier=f'S{R.randint(1,8):02d}'; shift=R.choice(['A','B','C']); units=R.randint(300,4000)
  temp=round(R.gauss(0,1.0)+(.55 if line=='L03' else 0),2); moisture=round(R.gauss(0,1),2); weight=round(abs(R.gauss(0,1.15)),2); seal=round(max(0,R.gauss(1.1,0.7)+(.9 if line=='L03' else 0)),2); storage=R.randint(1,20); test=R.choices(['PASS','REVIEW'],[.90,.10])[0]
  logit=-4.35+.5*abs(temp)+.48*abs(moisture)+.50*weight+.55*seal+.055*storage+(.75 if test=='REVIEW' else 0)+(.3 if product=='P04' else 0)+(.18 if shift=='C' else 0)
  p=1/(1+math.exp(-logit)); outcome=int(R.random()<p)
  bid=f'SYN-{y}-{n+1:04d}'; row=dict(batch_id=bid,dispatch_date=d.isoformat(),product_id=product,customer_id=customer,line_id=line,supplier_id=supplier,shift=shift,units_dispatched=units,temp_deviation_z=temp,moisture_deviation_z=moisture,weight_deviation_pct=weight,seal_defect_pct=seal,storage_days=storage,test_result=test,complaint_within_30d=outcome,observation_end=(d+timedelta(days=30)).isoformat(),data_origin='SYNTHETIC'); B.append(row)
  if outcome:
   weights=[1,1,1+seal*2,1,1+storage/8,1+abs(temp)*2,1+weight*2,1+abs(moisture),1]; k=R.choices(range(len(CATS)),weights)[0]; cd=d+timedelta(days=R.randint(1,30)); status=R.choices(['Effective','Ineffective','Pending'],[.63,.22,.15])[0]; verified=(status!='Pending' and R.random()<.7); closed=cd+timedelta(days=R.randint(5,20)) if status!='Pending' else None
   if closed and closed>obs: closed=None; status='Pending'; verified=False
   C.append(dict(complaint_id=f'SYN-C-{len(C)+1:05d}',batch_id=bid,complaint_date=cd.isoformat(),customer_id=customer,product_id=product,category=CATS[k],complaint_text=DESC[k]+R.choice(['.','; review requested.','; customer requested investigation.']),severity=R.choice(['Low','Medium','High']),suspected_root_cause=CAUSE[k],root_cause_verified=int(verified),corrective_action=ACTION[k],action_effectiveness=status,closed_date=closed.isoformat() if closed else '',data_origin='SYNTHETIC'))
B.sort(key=lambda x:(x['dispatch_date'],x['batch_id'])); C.sort(key=lambda x:(x['complaint_date'],x['complaint_id']))
for name,rows in [('batches.csv',B),('complaints.csv',C)]:
 with (OUT/name).open('w',newline='',encoding='utf-8') as f:
  w=csv.DictWriter(f,fieldnames=rows[0]); w.writeheader(); w.writerows(rows)
# Independent pre-dispatch what-if records; no outcome or future fields.
base=dict(product_id='P04',customer_id='C003',line_id='L03',supplier_id='S02',shift='C',units_dispatched=1200)
with (OUT/'demo_scenarios.json').open('w') as f: json.dump({'data_origin':'SYNTHETIC','baseline':dict(base,temp_deviation_z=0.2,moisture_deviation_z=0.2,weight_deviation_pct=0.4,seal_defect_pct=0.3,storage_days=4,test_result='PASS'),'elevated_risk':dict(base,temp_deviation_z=2.2,moisture_deviation_z=1.9,weight_deviation_pct=2.6,seal_defect_pct=3.8,storage_days=18,test_result='REVIEW')},f,indent=2)
meta={'synthetic':True,'seed':36,'dispatch_years':'2007–2025 inclusive (19 years)','follow_up_cutoff':obs.isoformat(),'batches':len(B),'complaints':len(C),'negative_batches':sum(not x['complaint_within_30d'] for x in B),'positive_batches':sum(x['complaint_within_30d'] for x in B),'categories':CATS,'warning':'Simulated correlations and fictional identifiers only; no company data or real process limits.'}
(OUT/'dataset_summary.json').write_text(json.dumps(meta,indent=2),encoding='utf-8'); print(meta)
