"""Held-out check of SafeNormalizer: tune on half the brands, test on the rest (200 splits).

    python -m src.safe_norm_heldout
"""
import itertools, numpy as np, pandas as pd
from src.normalize import CatalogueNormalizer, SafeNormalizer
from src.safe_norm_eval import outcomes, CAT
d=pd.read_csv('results/recognition/gemini_rxhandbd.csv',keep_default_na=False)
b85=CatalogueNormalizer(CAT,0.85)
gold={g:set(b85.normalize(g)['matched_generic'] or []) for g in d.gold.unique()}
reads=list(zip(d.gold,d.vlm_text))
# precompute outcomes per config
cfgs=list(itertools.product([0.86,0.88,0.90,0.92,0.94],[0.04,0.06,0.08,0.10],[3,4,5],[False,True]))
O={c:outcomes(SafeNormalizer(CAT,0.85,*c),reads,gold) for c in cfgs}
B={t:outcomes(CatalogueNormalizer(CAT,t),reads,gold) for t in np.round(np.arange(0.70,0.975,0.01),2)}
O85=B[0.85]
rng=np.random.default_rng(0); res=[]
# split by brand so the same medicine is never in both halves
brands=d.gold.str.lower().unique()
for it in range(200):
    tr=set(rng.choice(brands,len(brands)//2,replace=False))
    m=np.array([g.lower() in tr for g in d.gold]); te=~m
    # tune: config with wrong<=3.5% maximizing correct on train
    best=max(cfgs,key=lambda c:((O[c][m]=='wrong').mean()<=0.035, (O[c][m]=='correct').mean()))
    # baseline tuned the same way: threshold with wrong<=3.5% maximizing correct on train
    bt=max(B,key=lambda t:((B[t][m]=='wrong').mean()<=0.035,(B[t][m]=='correct').mean()))
    res.append([(O[best][te]=='correct').mean(),(O[best][te]=='wrong').mean(),
                (B[bt][te]=='correct').mean(),(B[bt][te]=='wrong').mean(),
                (O85[te]=='correct').mean(),(O85[te]=='wrong').mean()])
r=pd.DataFrame(res,columns=['safe_correct','safe_wrong','tunedthr_correct','tunedthr_wrong','b85_correct','b85_wrong'])
print(r.describe().loc[['mean','std']].round(3).to_string())
for a,b in [('safe_correct','tunedthr_correct'),('safe_wrong','tunedthr_wrong'),('safe_wrong','b85_wrong'),('safe_correct','b85_correct')]:
    x=r[a]-r[b]; print(a,'-',b, round(x.mean(),3), np.percentile(x,[2.5,97.5]).round(3))
r.to_csv('results/tables/safe_norm_heldout.csv',index=False)
