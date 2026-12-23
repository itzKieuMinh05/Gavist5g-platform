from models import *
import torch
from torch import nn
from torch.utils.data import TensorDataset,DataLoader
torch.set_num_threads(2)
torch.use_deterministic_algorithms(True)
exec(source[source.index('class CNN1DNet'):source.index('def train_eval_dl')])
z=load()
w,x=build_window_dataset(pd.read_csv(data),30,True)
assert w[['session_id','window_id']].equals(z[['session_id','window_id']])
test='test' in sys.argv
if test:assert Path('selection.json').exists()
rows=[]
for i in ([5] if test else range(5)):
    a,b=partition(z,i)
    u=x[a.index]
    mean=u.mean((0,1),keepdims=True)
    sd=np.maximum(u.std((0,1),keepdims=True),1e-6)
    xt=torch.from_numpy((u-mean)/sd)
    xv=torch.from_numpy((x[b.index]-mean)/sd)
    y=torch.tensor(a.y.values,dtype=torch.long)
    for name in ['CNN','BiLSTM-Attention','Transformer']:
        torch.manual_seed(S)
        net={'CNN':lambda:CNN1DNet(7,7),'BiLSTM-Attention':lambda:BiLSTMNet(7,7),'Transformer':lambda:TemporalTransformerNet(7,30,7)}[name]()
        crit=nn.CrossEntropyLoss(weight=len(y)/(7*torch.bincount(y).float()))
        opt=torch.optim.AdamW(net.parameters(),lr=.002,weight_decay=.0001)
        sched=torch.optim.lr_scheduler.CosineAnnealingLR(opt,T_max=2)
        dl=DataLoader(TensorDataset(xt,y),batch_size=256,shuffle=True)
        start=clock()
        for epoch in range(2):
            for xx,yy in dl:
                opt.zero_grad()
                loss=crit(net(xx),yy)
                loss.backward()
                opt.step()
            sched.step()
        fit_s=clock()-start
        net.eval()
        with torch.no_grad():
            def pred(xx):
                return torch.cat([net(q).argmax(1) for q in xx.split(256)]).numpy()
            ta,tf=score(a.y,pred(xt))
            start=clock()
            p=pred(xv)
            ms=(clock()-start)*1000/len(b)
        acc,f=score(b.y,p)
        rows.append(dict(outer=i,model=name,accuracy=acc,f1=f,train_acc=ta,train_f1=tf,gap=tf-f,fit_s=fit_s,ms_window=ms))
        print(i,name,fit_s,flush=True)
        save(rows,'deep_test' if test else 'deep_cv')
        save(b[['session_id','window_id','related','y']].assign(p=p),f'deep_{name}_{i}')
        if test:torch.save((net.state_dict(),mean,sd),name+'.pt')
