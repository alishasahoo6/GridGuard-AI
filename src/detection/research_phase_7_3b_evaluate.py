"""Replay models, lock thresholds and stress held-out histories without updating weights."""
from time import perf_counter
import joblib
import numpy as np
import pandas as pd
import torch
from src.detection import research_phase_7_3b_train as train
from src.detection.research_phase_7_3b import out,d,save,read,digest,Path
from src.detection.research_phase_7_2b import checkpoint
from src.detection.research_phase_7_2a import matched_recall
from src.detection.research_phase_7_2b_evaluation import counts,subgroups,top_mask
from src.detection import research_phase_7_3a_metrics as metrics

def frozen_gap(c,raw,profiles):
    result=np.empty(len(c.y))
    for scope in train.SCOPES:
        _,test=c.split(scope)
        bundle=joblib.load(c.directory/scope/'tree.joblib')
        inputs={'stats':profiles[test]}
        for key,rocket in bundle['transforms'].items():
            inputs[key]=rocket.transform(raw[test],c.ids[test])
        design=d.accepted.design(inputs,bundle['channels'],slice(None))
        result[test]=d.accepted.predict(bundle['model'],design)
    return result

def verify_model(c,arm,scope):
    path=out/c.name/arm/scope
    policy=read(path/'policy.json')
    if policy['model']!=digest(path/'model.pt') or policy['scores']!=digest(path/'scores.npz'):
        raise ValueError('Changed checkpoint')
    fit,test=c.split(scope)
    with np.load(path/'scores.npz') as s:
        np.testing.assert_array_equal(s['train'],fit)
        np.testing.assert_array_equal(s['test'],test)
        inner=s['inner']
        ref=d.inner_scores(c.frame,scope,c.scores)
        assert d.cutoff(c.y[fit],inner)==policy['threshold']
        assert d.cutoff(c.y[fit],(inner+ref)/2)==policy['blend']
        pred=s['outer']
    return torch.load(path/'model.pt',weights_only=True),policy,pred

def scenario(c,days,location,frac,folder):
    tag=location+str(days) if days else 'clean'
    path=folder/(tag+'.npz')
    if path.with_suffix('.json').exists():
        if digest(path)!=read(path.with_suffix('.json'))['digest']: raise ValueError('Invalid scores')
        return
    t=perf_counter()
    raw=c.readings
    stats=c.profiles.to_numpy()
    records={}
    ref=np.empty(len(c.y))
    limits=np.empty(len(c.y))
    if days:
        raw,starts=d.artificial(raw,c.ids,days,location,frac)
        records.update(start=starts,removed=np.isfinite(c.readings).sum(1)-np.isfinite(raw).sum(1))
        if location=='recent':
            stats=d.gaps.compute_profiles(raw[:,-365:],c.ids,list(c.profiles.columns))
        ref=frozen_gap(c,raw,stats)
        # Repeat the accepted 90-day experiment exactly.
        if days==90:
            if c.name=='common':
                file=d.FROZEN/'history_gaps/predictions.csv'
                expected=location+'_1035_tree'
            else:
                file=d.FROZEN/'year_predictions.csv'
                expected='gap90_tree'
            archived=pd.read_csv(file,usecols=['consumer_id',expected],float_precision='round_trip')
            np.testing.assert_array_equal(archived.consumer_id,c.frame.consumer_id)
            np.testing.assert_allclose(ref,archived[expected],atol=1e-12,rtol=0)
    for scope in train.SCOPES:
        _,test=c.split(scope)
        if not days:ref[test]=c.scores[scope][test]
        limits[test]=c.decisions[scope]
    records.update(rocket=ref,rocket_flag=ref>=limits)
    for arm in train.ARMS[c.name]:
        data=train.features(raw,stats,c.ids,arm)
        scores=np.empty(len(c.y))
        thresholds=np.empty_like(scores)
        blends=np.empty_like(scores)
        for scope in train.SCOPES:
            _,test=c.split(scope)
            model,policy,saved=verify_model(c,arm,scope)
            scores[test]=train.infer(model,data,test)
            if not days:np.testing.assert_allclose(scores[test],saved,atol=1e-7,rtol=0)
            thresholds[test]=policy['threshold']
            blends[test]=policy['blend']
        records[arm]=scores
        records[arm+'_flag']=scores>=thresholds
        if arm in ('clean','augmented','stats'):
            blend=(scores+ref)/2
            records['blend_'+arm]=blend
            records['blend_'+arm+'_flag']=blend>=blends
        del data
    checkpoint(path,**records)
    save(path.with_suffix('.json'),dict(digest=digest(path),seconds=perf_counter()-t))
    print(c.name,tag,{a:round(metrics.measure(c.y,v,records[a+'_flag'])['ap'],5)
                      for a,v in records.items() if a+'_flag' in records},flush=True)

def intervals(c,arms,points):
    # Common component draws for every clean/stress model and for all contrasts.
    _,group=np.unique(c.frame.audit_group,return_inverse=True)
    n=group.max()+1
    ranked={k:metrics.Ranked(c.y,*v) for k,v in arms.items()}
    draws=300
    samples={k:np.empty((draws,len(metrics.FIELDS))) for k in arms}
    rng=np.random.default_rng(733)
    for i in range(draws):
        weights=np.bincount(rng.integers(n,size=n),minlength=n)[group]
        for key,r in ranked.items():samples[key][i]=r.draw(weights)
    for key,values in samples.items():
        case,model=key
        refs=[None,(case,'rocket'),('clean',model)]
        if model in ('augmented','normalized','shuffled','mask','stats','weighted'):refs.append((case,'clean'))
        if model.startswith('blend_'):refs.append((case,model[6:]))
        for ref in dict.fromkeys(refs):
            if ref==key:continue
            ci=np.percentile(values-(samples[ref] if ref else 0),[2.5,97.5],axis=0)
            for j,metric in enumerate(metrics.FIELDS):
                yield dict(cohort=c.name,scenario=case,model=model,reference='/'.join(ref) if ref else '',
                           metric=metric,estimate=points[key][metric]-(points[ref][metric] if ref else 0),
                           low=ci[0,j],high=ci[1,j])

def run():
    if read(out/'plan.json')['source']!=digest(Path(train.__file__)): raise ValueError('Changed trainer')
    src=d.inputs()
    fractions=np.random.default_rng(d.accepted.GAP_SEED).random(len(src[0]))
    tables={name:[] for name in ('comparison','folds','subgroups','intervals','support')}
    for name in train.ARMS:
        c=d.cohort(name,src)
        folder=out/name/'predictions'
        folder.mkdir(exist_ok=True)
        c.frame.to_csv(folder/'order.csv',index=False)
        arms,points={},{}
        p90=np.empty(len(c.y))
        for scope in train.SCOPES:
            fit,test=c.split(scope)
            p90[test]=c.profiles.iloc[fit].mean_consumption.quantile(.9)
        slices=subgroups(c.profiles,p90)
        cases=[(0,'clean')]+[(v,'recent') for v in d.LENGTHS]
        if name=='common':cases.append((90,'early'))
        for days,location in cases:
            scenario(c,days,location,fractions,folder)
            case=location+str(days) if days else 'clean'
            with np.load(folder/(case+'.npz')) as z:
                if days:tables['support'].append(dict(cohort=name,scenario=case,removed=z['removed'].mean()))
                for model in (k for k in z.files if k+'_flag' in z.files):
                    s,flag=z[model],z[model+'_flag']
                    key=(case,model)
                    arms[key]=(s,flag)
                    info=dict(cohort=name,scenario=case,model=model)
                    points[key]=metrics.measure(c.y,s,flag)
                    tables['comparison'].append(dict(**info,**points[key],prior_recovered=int(c.frame.missed[flag].sum())))
                    for fold in d.FOLDS:
                        ix=c.frame.phase_7_partition.eq(fold).to_numpy()
                        tables['folds'].append(dict(**info,fold=fold,**metrics.measure(c.y[ix],s[ix],flag[ix])))
                    k=matched_recall(c.y,s,[.35])['0.35']['inspections']
                    for policy,picked in [('nested',flag),('recall35',top_mask(s,k))]:
                        for group,ix in slices.items():
                            tables['subgroups'].append(dict(**info,group=group,policy=policy,**counts(c.y[ix],picked[ix])))
        tables['intervals'].extend(intervals(c,arms,points))
        for key,table in tables.items():pd.DataFrame(table).to_csv(out/(key+'.csv'),index=False)
    curves=[]
    for path in sorted(out.glob('*/*/*/curve.json')):
        name,arm,scope,_=path.relative_to(out).parts
        curves.extend(dict(cohort=name,model=arm,scope=scope,epoch=e,validation_ap=ap if 'to' in scope else None,
                           seconds=secs) for e,ap,secs in read(path))
    pd.DataFrame(curves).to_csv(out/'learning_curves.csv',index=False)
    save(out/'results.json',dict(code=digest(Path(__file__)),draws=300,tables={p.name:digest(p) for p in out.glob('*.csv')},
                                  epochs=len(curves),training_seconds=sum(c['seconds'] for c in curves)))

if __name__=='__main__':run()
