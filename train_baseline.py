"""Executable reference ML pipeline. Synthetic evaluation is not industrial validation."""
import json
from pathlib import Path
import numpy as np
import pandas as pd
import joblib
from sklearn.compose import ColumnTransformer
from sklearn.preprocessing import OneHotEncoder,StandardScaler,FunctionTransformer
from sklearn.impute import SimpleImputer
from sklearn.pipeline import Pipeline
from sklearn.linear_model import LogisticRegression
from sklearn.metrics import roc_auc_score,average_precision_score,brier_score_loss,precision_score,recall_score,f1_score,confusion_matrix
P=Path(__file__).parent; DATA=P/'data'; MODELS=P/'models'; MODELS.mkdir(exist_ok=True)
CAT=['product_id','customer_id','line_id','supplier_id','shift','test_result']; NUM=['units_dispatched','temp_deviation_z','moisture_deviation_z','weight_deviation_pct','seal_defect_pct','storage_days']; FEAT=CAT+NUM

def prep(df):
 x=df[FEAT].copy(); x['temp_deviation_z']=x['temp_deviation_z'].abs(); x['moisture_deviation_z']=x['moisture_deviation_z'].abs(); return x

def model():
 return Pipeline([('preprocess',ColumnTransformer([('cat',Pipeline([('impute',SimpleImputer(strategy='most_frequent')),('encode',OneHotEncoder(handle_unknown='ignore'))]),CAT),('num',Pipeline([('impute',SimpleImputer(strategy='median')),('scale',StandardScaler())]),NUM)])),('clf',LogisticRegression(max_iter=1000,random_state=36))])

def main():
 b=pd.read_csv(DATA/'batches.csv'); c=pd.read_csv(DATA/'complaints.csv'); d=pd.to_datetime(b.dispatch_date); end=pd.to_datetime(b.observation_end)
 train=b[end<'2022-01-01']; val=b[(d>='2022-01-01')&(end<'2024-01-01')]; test=b[d>='2024-01-01']; target='complaint_within_30d'
 m=model(); m.fit(prep(train),train[target]); v=m.predict_proba(prep(val))[:,1]; thresholds=np.arange(.10,.61,.01); threshold=float(max(thresholds,key=lambda t:f1_score(val[target],v>=t,zero_division=0))); prob=m.predict_proba(prep(test))[:,1]; pred=prob>=threshold
 ct=train.merge(c[['batch_id','category']],on='batch_id',how='inner',validate='one_to_one'); cm=model(); cm.fit(prep(ct),ct.category)
 # Log-odds feature contribution, relative to fitted intercept; not causal.
 demo=json.loads((DATA/'demo_scenarios.json').read_text()); scenarios={}
 for key in ['baseline','elevated_risk']:
  x=prep(pd.DataFrame([demo[key]])); p=float(m.predict_proba(x)[0,1]); catprobs=cm.predict_proba(x)[0]; idx=np.argsort(catprobs)[::-1][:3]; z=m.named_steps['preprocess'].transform(x); z=z.toarray() if hasattr(z,'toarray') else z; names=m.named_steps['preprocess'].get_feature_names_out(); contributions=z[0]*m.named_steps['clf'].coef_[0]; top=np.argsort(contributions)[::-1][:3]; scenarios[key]={'risk_30d':p,'alert':bool(p>=threshold),'conditional_categories':[{ 'category':str(cm.classes_[j]),'probability_given_complaint':float(catprobs[j])} for j in idx],'top_positive_log_odds_contributions':[{'feature':str(names[j]),'contribution':float(contributions[j])} for j in top]}
 report={'data_origin':'SYNTHETIC','model':'logistic regression','split':{'train':len(train),'validation':len(val),'test':len(test),'train_end':'outcome observed before 2022-01-01','validation_end':'outcome observed before 2024-01-01','test_dispatch':'2024–2025'},'threshold_selected_on_validation':threshold,'test':{'roc_auc':float(roc_auc_score(test[target],prob)),'pr_auc_average_precision':float(average_precision_score(test[target],prob)),'positive_prevalence':float(test[target].mean()),'brier':float(brier_score_loss(test[target],prob)),'precision':float(precision_score(test[target],pred,zero_division=0)),'recall':float(recall_score(test[target],pred,zero_division=0)),'f1':float(f1_score(test[target],pred,zero_division=0)),'confusion_matrix_tn_fp_fn_tp':confusion_matrix(test[target],pred,labels=[0,1]).ravel().tolist()},'demo':scenarios,'limitation':'Only synthetic data, designed correlations, no real-world validation. Conditional category model is demonstrative and not independently evaluated.'}
 joblib.dump(m,MODELS/'risk_model.joblib'); joblib.dump(cm,MODELS/'category_model.joblib'); (DATA/'baseline_results.json').write_text(json.dumps(report,indent=2),encoding='utf-8'); print(json.dumps(report,indent=2))
if __name__=='__main__': main()
