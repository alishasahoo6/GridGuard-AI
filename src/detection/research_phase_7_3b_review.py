"""Verify exported decisions and render curves from the frozen CPU experiment."""
import numpy as np
import pandas as pd
import torch
from sklearn.metrics import average_precision_score
from src.detection import research_phase_7_3b_train as train
from src.detection.research_phase_7_3b import d, out, save, read, digest, Path
from src.detection.research_phase_7_3a_verify import check_metrics


def pilot_stress(src):
    c=d.cohort('common',src)
    valid=c.split('1')[0]
    fractions=np.random.default_rng(7308).random(len(src[0]))
    rows=[]
    for days in (0,*d.LENGTHS):
        x=c.readings[valid]
        if days:
            x=d.artificial(x,c.ids[valid],days,'recent',fractions)[0]
        data=train.features(x,c.profiles.iloc[valid].to_numpy(),c.ids[valid],'clean')
        for arm in ('clean','augmented'):
            result=torch.load(out/'common'/arm/'0to1/model.pt',weights_only=True)
            scores=train.infer(result,data,np.arange(len(valid)))
            rows.append([days,arm,average_precision_score(c.y[valid],scores)])
    pd.DataFrame(rows,columns=['days','model','AP']).to_csv(out/'pilot_stress.csv',index=False)


def charts():
    import matplotlib
    matplotlib.use('Agg')
    import matplotlib.pyplot as plt
    curves=pd.read_csv(out/'learning_curves.csv')
    fig,axes=plt.subplots(3,3,figsize=(13,9),sharex=True,sharey=True,layout='constrained')
    for ax,((cohort,arm),df) in zip(axes.flat,curves.groupby(['cohort','model'])):
        for name,series in df.dropna().groupby('scope'):
            ax.plot(series.epoch,series.validation_ap,label=name.replace('to',' → '),lw=1.4)
        ax.set_title(f"{d.WINDOWS[cohort]} days · {arm}")
        ax.grid(alpha=.18)
        ax.set_xticks([1,5,10,15])
    axes[0,0].legend(ncol=2,fontsize=7)
    fig.supxlabel('Epoch')
    fig.supylabel('Inner validation average precision')
    fig.savefig(out/'learning_curves.png',dpi=140)
    plt.close(fig)
    df=pd.read_csv(out/'comparison.csv')
    fig,axes=plt.subplots(1,2,figsize=(11,4.6),layout='constrained')
    for ax,cohort in zip(axes,('common','year')):
        for arm in ('rocket','clean','augmented','blend_clean','blend_augmented'):
            sub=df[(df.cohort==cohort)&(df.model==arm)].set_index('scenario')
            ax.plot([0,*d.LENGTHS],sub.loc[['clean',*['recent'+str(k) for k in d.LENGTHS]],'ap'],
                    label=arm.replace('blend_','ensemble + ').replace('rocket','MiniROCKET'),marker='o')
        ax.set_title(f"{d.WINDOWS[cohort]} days")
        ax.set(xlabel='Consecutive days removed in latest year',ylabel='Average precision',xticks=[0,*d.LENGTHS])
        ax.grid(alpha=.2)
    axes[1].legend(fontsize=8)
    fig.savefig(out/'gap_response.png',dpi=150)
    plt.close(fig)


def review():
    src=d.inputs()
    pilot_stress(src)
    results=read(out/'results.json')
    for filename,h in results['tables'].items():
        assert digest(out/filename)==h
    n=0
    for name in train.ARMS:
        c=d.cohort(name,src)
        folder=out/name/'predictions'
        order=pd.read_csv(folder/'order.csv',dtype={'consumer_id':str})
        pd.testing.assert_frame_equal(c.frame.reset_index(drop=True),order)
        for file in sorted(folder.glob('*.npz')):
            assert digest(file)==read(file.with_suffix('.json'))['digest']
            with np.load(file) as scores:
                assert all(np.isfinite(scores[a]).all() for a in scores.files)
                predictions=pd.concat([order,pd.DataFrame(dict(scores))],axis=1)
            for path in ('comparison','folds'):
                df=pd.read_csv(out/(path+'.csv'))
                rows=df[(df.cohort==name)&(df.scenario==file.stem)]
                check_metrics(rows,predictions,name)
                n+=len(rows)
    charts()
    summary=dict(verified=n,review=digest(Path(__file__)),torch=str(torch.__version__),
                 outer_models=sum(len(v)*3 for v in train.ARMS.values()),tables=results['tables'])
    save(out/'verification.json',summary)
    print(summary)

if __name__=='__main__':review()
