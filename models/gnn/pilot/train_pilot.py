"""Reproducible small GNN pilot, not a validated generalization experiment."""
import json, hashlib, time
from pathlib import Path
import numpy as np
import torch
from torch import nn
from topology_permutator import constructed_seed,parse_cdl,enumerate_candidates,topology_ids,verify_logic
from sklearn.linear_model import Ridge
import matplotlib
matplotlib.use('Agg')
import matplotlib.pyplot as plt
ROOT=Path(__file__).resolve().parent
M=ROOT/'source_manifest.json'
torch.set_num_threads(1)
PIN=['A1','A2','B','B1','B2','C']
# Node types: NMOS, PMOS, input, internal, output, VDD, VSS; pin identity 6.
# Two bidirectional edge types: gate and diffusion. Merge D/S to match canonical identity.
rows=[]
for family,record in sorted(json.loads(M.read_text())['families'].items()):
    pins,seed=parse_cdl(constructed_seed(family))
    _,candidates=enumerate_candidates(family,pins,seed,include_reordered=True)
    graphs={topology_ids(family,pins,dev)[0]:dev for dev,*_ in candidates}
    assert set(graphs)=={c['fixed_pin_topology_id'] for c in record['candidates']}
    for r in record['realizations']:
        assert r['solver_feasible'] is True
        dev=graphs[r['fixed_pin_topology_id']];verify_logic(family,pins,dev)
        nets=sorted({v for d in dev for v in (d.drain,d.source,d.gate)})
        n=len(dev)+len(nets);x=np.zeros((n,13),np.float32);adj=np.zeros((2,n,n),np.float32)
        ni={v:i+len(dev) for i,v in enumerate(nets)}
        for i,d in enumerate(dev):
            x[i,0 if d.model.startswith('nmos') else 1]=1
            for rel,v in [(0,d.gate),(1,d.drain),(1,d.source)]:
                j=ni[v];adj[rel,i,j]+=1;adj[rel,j,i]+=1
        for v,j in ni.items():
            x[j,{'ZN':4,'VDD':5,'VSS':6}.get(v,2 if v in PIN else 3)]=1
            if v in PIN:x[j,7+PIN.index(v)]=1
        rows.append(dict(family=family,candidate=r['candidate'],id=r['fixed_pin_topology_id'],symmetry=r['symmetric_pin_topology_id'],status=r['status'],x=x,adj=adj,y=[r['width_cpp'],r['weighted_routing_cost']],size=len(dev),devices=[d.cdl() for d in dev]))
N=len(rows);maxn=max(len(r['x']) for r in rows)
x=torch.zeros(N,maxn,13);a=torch.zeros(N,2,maxn,maxn);mask=torch.zeros(N,maxn,1)
for i,r in enumerate(rows):
    n=len(r['x']);x[i,:n]=torch.tensor(r['x']);a[i,:,:n,:n]=torch.tensor(r['adj']);mask[i,:n]=1
Y=torch.tensor([r['y'] for r in rows],dtype=torch.float32)
class GNN(nn.Module):
    def __init__(self):
        super().__init__();self.embed=nn.Linear(13,48);self.self_layers=nn.ModuleList(nn.Linear(48,48) for _ in range(3));self.rel=nn.ModuleList(nn.ModuleList(nn.Linear(48,48,bias=False) for _ in range(2)) for _ in range(3));self.head=nn.Sequential(nn.Linear(96,32),nn.ReLU(),nn.Linear(32,2))
    def forward(self,x,a,mask):
        h=torch.relu(self.embed(x))*mask
        for sl,rl in zip(self.self_layers,self.rel):
            h=torch.relu(sl(h)+sum(layer(a[:,k]@h) for k,layer in enumerate(rl)))*mask
        dm=x[:,:,:2].sum(-1,keepdim=True)
        return self.head(torch.cat([(h*dm).sum(1),(h*(mask-dm)).sum(1)],-1))
def fit(train,test,seed,epochs=150):
    torch.manual_seed(seed);model=GNN();opt=torch.optim.Adam(model.parameters(),lr=.002)
    mean=Y[train].mean(0);std=Y[train].std(0,unbiased=False).clamp(min=.1);target=(Y-mean)/std;curve=[]
    for ep in range(epochs):
        model.train();opt.zero_grad();p=model(x[train],a[train],mask[train]);loss=nn.functional.mse_loss(p,target[train]);loss.backward();opt.step();curve.append(float(loss.detach()))
    model.eval()
    with torch.no_grad():pred=model(x[test],a[test],mask[test])*std+mean
    return model,mean,std,curve,pred.numpy()
start=time.monotonic();allidx=list(range(N));model,mean,std,curve,pred=fit(allidx,allidx,42)
torch.save(dict(state_dict=model.state_dict(),target_mean=mean,target_std=std,pin_order=PIN),ROOT/'pilot_checkpoint.pt')
Ynp=Y.numpy();folds=[];size=np.array([[r['size']] for r in rows]);families=sorted(set(r['family'] for r in rows))
for f in families:
    train=[i for i,r in enumerate(rows) if r['family']!=f];test=[i for i,r in enumerate(rows) if r['family']==f]
    base=np.tile(Ynp[train].mean(0),(len(test),1));ridge=Ridge(alpha=1).fit(size[train],Ynp[train]).predict(size[test]);predictions=[]
    for seed in (42,43,44):
        _,_,_,_,p=fit(train,test,seed);predictions.append(p)
    mae=lambda p:np.abs(p-Ynp[test]).mean(0).tolist()
    folds.append(dict(held_out=f,train_n=len(train),test_n=len(test),gnn_mae_by_seed=[mae(p) for p in predictions],mean_baseline_mae=mae(base),size_ridge_mae=mae(ridge)))
report=dict(n=N,families={f:sum(r['family']==f for r in rows) for f in families},symmetry_classes=len(set(r['symmetry'] for r in rows)),statuses={s:sum(r['status']==s for r in rows) for s in sorted(set(r['status'] for r in rows))},target_names=['width_cpp','weighted_routing_cost'],train_loss_initial=curve[0],train_loss_final=curve[-1],train_mae=np.abs(pred-Ynp).mean(0).tolist(),epochs=150,folds=folds,elapsed_s=time.monotonic()-start,manifest_sha256=hashlib.sha256(M.read_bytes()).hexdigest(),torch_version=torch.__version__)
(ROOT/'results.json').write_text(json.dumps(report,indent=2));(ROOT/'graphs.json').write_text(json.dumps([{k:v for k,v in r.items() if k not in ('x','adj')} for r in rows],indent=2))
fig,ax=plt.subplots(figsize=(7,4));ax.plot(range(1,len(curve)+1),curve);ax.set(xlabel='Epoch',ylabel='Standardized MSE (training)',title='Transistor GNN pilot — 40 graphs, training fit only');ax.grid(alpha=.2);fig.tight_layout();fig.savefig(ROOT/'training_loss.png',dpi=180);plt.close(fig)
print(json.dumps(report,indent=2))
