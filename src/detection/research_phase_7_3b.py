"""CPU pilot and independently gated outer folds."""
import time, copy, json, os
from pathlib import Path
import numpy as np
import torch
from torch import nn
import torch.nn.functional as F
from sklearn.metrics import average_precision_score as ap
from src.detection import research_phase_7_3b_data as d
from src.detection.research_phase_7_2a import save, read, digest
from src.detection.research_phase_7_3a_rocket import memory
torch.set_num_threads(4)
torch.set_num_interop_threads(1)
torch.use_deterministic_algorithms(True)
out=d.run_path(d.DEFAULT_RUN)
out.mkdir(exist_ok=True)
B=128

def partial(layer,x,m):
    k=layer.kernel_size[0]
    pad=((k-1)//2,k//2)
    support=F.avg_pool1d(F.pad(m,pad),k,layer.stride[0])
    result=layer(F.pad(x*m,pad))/support.clamp_min(1/k)
    return result*(support>0), (support>0).float()

class Net(nn.Module):
    def __init__(self,width,stats=False):
        super().__init__()
        self.stem=nn.ModuleList(nn.Conv1d(2,8,k,stride=3,bias=False) for k in (3,7,28))
        self.norm=nn.BatchNorm1d(24)
        self.res=nn.Conv1d(24,24,3,bias=False)
        self.bn=nn.BatchNorm1d(24)
        self.calendar=nn.Linear(width,16)
        self.stats=stats
        self.head=nn.Sequential(nn.BatchNorm1d(24*9+16+27*stats),nn.Dropout(.3),
            nn.Linear(24*9+16+27*stats,48),nn.SiLU(),nn.Dropout(.25),nn.Linear(48,1))
    def forward(self,x,m,s):
        parts=[partial(layer,x,m) for layer in self.stem]
        h=F.silu(self.norm(torch.cat([p[0] for p in parts],1)))
        valid=parts[-1][1]
        pool=lambda t:F.avg_pool1d(t,4,4,ceil_mode=True)
        h=pool(h*valid)/pool(valid).clamp_min(.25)
        valid=(pool(valid)>0).float()
        r,_=partial(self.res,h,valid)
        h=(h+F.silu(self.bn(r)))*valid
        avg=F.adaptive_avg_pool1d(h,8)/F.adaptive_avg_pool1d(valid,8).clamp_min(1e-6)
        peak=h.masked_fill(valid==0,-1e5).amax(-1)*valid.amax(-1)
        features=[avg.flatten(1),peak,self.calendar(1-m[:,0])]
        if self.stats: features.append(s)
        return self.head(torch.cat(features,1)).flatten()

def arrays(raw,stats,mode):
    vals=d.source.representation(raw,mode)
    return torch.from_numpy(vals),torch.tensor(np.arcsinh(stats),dtype=torch.float32)

def scaler(data,train):
    x,s=data
    v=x[train]
    v=v[v.isfinite()]
    return v.mean(),v.std().clamp_min(.01),s[train].mean(0),s[train].std(0).clamp_min(.01)

def batch(data,i,scale,aug=False):
    x,s=data[0][i],data[1][i]
    if aug:
        length=torch.tensor(d.LENGTHS)[torch.randint(4,(len(i),1))]
        start=(torch.rand(len(i),1)*(x.size(1)-length+1)).long()
        days=torch.arange(x.size(1))-start
        drop=(days>=0)&(days<length)&(torch.rand(len(i),1)<.55)
        x=x.masked_fill(drop,float('nan'))
    m=x.isfinite().float()[:,None]
    return torch.stack([((x-scale[0])/scale[1]).nan_to_num(),(x==0).float()],1),m,((s-scale[2])/scale[3]).clamp(-6,6)

@torch.no_grad()
def predict(net,data,ids,scale,offset=0):
    net.eval()
    return torch.cat([(net(*batch(data,i,scale))-offset).sigmoid() for i in np.array_split(ids,int(np.ceil(len(ids)/B)))]).numpy()

def step(net,opt,y,data,train,scale,aug,w):
    net.train()
    for i in np.array_split(np.random.permutation(train),int(np.ceil(len(train)/B))):
        opt.zero_grad(set_to_none=True)
        loss=F.binary_cross_entropy_with_logits(net(*batch(data,i,scale,aug)),y[i],pos_weight=w)
        loss.backward()
        nn.utils.clip_grad_norm_(net.parameters(),2)
        opt.step()

def fit(folder,data,y,train,val,aug,stats,weighted,epochs=15):
    folder.mkdir(exist_ok=True,parents=True)
    file=folder/'model.pt'
    if file.exists(): return torch.load(file,weights_only=True)
    torch.manual_seed(733)
    np.random.seed(733)
    net=Net(data[0].shape[1],stats)
    opt=torch.optim.AdamW(net.parameters(),lr=.002,weight_decay=.01)
    scale=scaler(data,train)
    w=torch.tensor(float((1-y[train].mean())/y[train].mean()) if weighted else 1.)
    best=-1
    curve=[]
    for epoch in range(1,epochs+1):
        start=time.perf_counter()
        step(net,opt,y,data,train,scale,aug,w)
        score=predict(net,data,val,scale,w.log()) if len(val) else None
        metric=float(ap(y[val],score)) if len(val) else 0.
        curve.append([epoch,metric,time.perf_counter()-start])
        print(folder.name,curve[-1],flush=True)
        if metric>best or not len(val):
            best=metric
            result=dict(state=copy.deepcopy(net.state_dict()),scale=scale,epoch=epoch,
                        offset=w.log(),stats=stats,ap=metric)
        save(folder/'curve.json',curve)
        if epoch-result['epoch']>=4: break
    torch.save(result,file.with_suffix('.tmp'))
    file.with_suffix('.tmp').replace(file)
    return result

def restore(result,width):
    model=Net(width,result['stats'])
    model.load_state_dict(result['state'])
    return model

def pilot():
    src=d.inputs()
    c=d.cohort('common',src)
    train=c.split('0')[0]
    val=c.split('1')[0]
    y=torch.tensor(c.y,dtype=torch.float32)
    data=arrays(c.readings,c.profiles.to_numpy(),'absolute')
    protocol=dict(code=digest(Path(__file__)),data=digest(Path(d.__file__)),torch=str(torch.__version__),
                  seed=733,threads=4,batch=B,epochs=15,patience=4,minimum_ap=.24,
                  train='0',valid='1',arms=['clean','augmented'])
    if (out/'config.json').exists() and read(out/'config.json')!=protocol: raise ValueError('Changed protocol')
    save(out/'config.json',protocol)
    if not (out/'benchmark.json').exists():
        torch.manual_seed(733)
        net=Net(1035)
        opt=torch.optim.AdamW(net.parameters())
        scale=scaler(data,train)
        for n in (128,1024):
            t=time.perf_counter()
            step(net,opt,y,data,train[:n],scale,True,torch.tensor(1.))
            elapsed=time.perf_counter()-t
        report=dict(rows=n,seconds=elapsed,rows_s=n/elapsed,**memory())
        print(report,flush=True)
        save(out/'benchmark.json',report)
    if read(out/'benchmark.json')['rows_s']<60: return
    for aug in (False,True):
        fit(out/'common'/('augmented' if aug else 'clean')/'0to1',data,y,train,val,aug,False,False)

if __name__=='__main__':pilot()
