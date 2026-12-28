"""Nested refits of the screened CNNs and fixed diagnostic ablations."""
from time import perf_counter
import torch
import numpy as np
from src.detection import research_phase_7_3b as cnn
from src.detection.research_phase_7_3b import d,out,read,save,digest,Path
from src.detection.research_phase_7_2b import checkpoint
from src.detection.research_phase_7_3a_rocket import memory

ARMS={'common':['clean','augmented','stats','normalized','weighted','shuffled','mask'],
      'year':['clean','augmented']}
SCOPES=('01','02','12')

def features(raw,stats,ids,arm):
    if arm=='mask':
        # Both observed and missing calendar slots carry an observed binary status.
        raw=np.isfinite(raw).astype(np.float32)
    if arm=='shuffled':
        signal=d.source.representation(raw,'shuffle731',ids)
        return torch.from_numpy(signal),torch.tensor(np.arcsinh(stats),dtype=torch.float32)
    return cnn.arrays(raw,stats,'shape' if arm=='normalized' else 'absolute')

def infer(result,data,indices):
    return cnn.predict(cnn.restore(result,data[0].shape[1]),data,indices,result['scale'],result['offset'])

def fit_arm(c,arm):
    start=perf_counter()
    folder=out/c.name/arm
    data=features(c.readings,c.profiles.to_numpy(),c.ids,arm)
    args=(arm=='augmented',arm=='stats',arm=='weighted')
    y=torch.tensor(c.y,dtype=torch.float32)
    for scope in SCOPES:
        train,test=c.split(scope)
        scores={}
        epochs=[]
        for a,b in (scope,scope[::-1]):
            fit=c.split(a)[0]
            val=c.split(b)[0]
            assert not np.intersect1d(test,np.r_[fit,val]).size
            result=cnn.fit(folder/(a+'to'+b),data,y,fit,val,*args)
            scores[a]=np.full(len(y),np.nan)
            scores[a][val]=infer(result,data,val)
            epochs.append(result['epoch'])
        inner=d.inner_scores(c.frame,scope,scores)
        ref=d.inner_scores(c.frame,scope,c.scores)
        n=(sum(epochs)+1)//2
        target=folder/scope
        model=cnn.fit(target,data,y,train,[],*args,epochs=n)
        pred=infer(model,data,test)
        checkpoint(target/'scores.npz',train=train,test=test,inner=inner,outer=pred)
        policy=dict(epochs=epochs,refit=n,inner_ap=float(cnn.ap(c.y[train],inner)),
                    threshold=d.cutoff(c.y[train],inner),blend=d.cutoff(c.y[train],(inner+ref)/2),
                    model=digest(target/'model.pt'),scores=digest(target/'scores.npz'))
        save(target/'policy.json',policy)
        print(c.name,arm,scope,policy['inner_ap'],n,flush=True)
    print('completed',c.name,arm,round(perf_counter()-start),memory(),flush=True)

def run():
    loaded=d.inputs()
    cfg=read(out/'config.json')
    assert cfg['code']==digest(Path(cnn.__file__)) and cfg['data']==digest(Path(d.__file__))
    protocol=dict(source=digest(Path(__file__)),arms=ARMS,reference=d.FIT_HASHES,config=digest(out/'config.json'))
    if (out/'plan.json').exists() and read(out/'plan.json')!=protocol: raise ValueError('Changed training plan')
    save(out/'plan.json',protocol)
    primary=d.cohort('common',loaded)
    valid=primary.split('1')[0]
    pilot={}
    for arm in ('clean','augmented'):
        result=torch.load(out/'common'/arm/'0to1/model.pt',weights_only=True)
        pilot[arm]=dict(epoch=result['epoch'],ap=result['ap'])
        if result['ap']<cfg['minimum_ap']: raise ValueError('Review pilot before extending')
    pilot['reference']=float(cnn.ap(primary.y[valid],primary.scores['0'][valid]))
    save(out/'screen.json',pilot)
    print(pilot,flush=True)
    for name,arms in ARMS.items():
        c=primary if name=='common' else d.cohort(name,loaded)
        for arm in arms:
            fit_arm(c,arm)

if __name__=='__main__':run()
