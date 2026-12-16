import os
import sys,copy,argparse; sys.path.insert(0,os.path.dirname(os.path.abspath(__file__)))
from tol2 import *
import torch.nn.functional as Fn
ap=argparse.ArgumentParser(); ap.add_argument('--steps',type=int,default=600); ap.add_argument('--bs',type=int,default=48)
ap.add_argument('--lr',type=float,default=3e-5); ap.add_argument('--tau',type=float,default=0.05); ap.add_argument('--reg',type=float,default=1.0)
ap.add_argument('--out',default=os.path.join(os.environ.get('EXP','.'),'tol.pt')); ap.add_argument('--hard',type=int,default=3); ap.add_argument('--evalevery',type=int,default=0); ap.add_argument('--head',action='store_true'); ap.add_argument('--eval0',action='store_true')
a=ap.parse_args()
torch.manual_seed(0); rng=random.Random(0); nrng=np.random.default_rng(0)
from open_guji_cv.clustering.cnn_candidates import shared
from open_guji_cv.clustering.emb_pack import load_current
cnn=shared(); cnn._ensure(); dev=cnn._dev
teacher=cnn._net.eval()
net=copy.deepcopy(cnn._net); net.eval()   # 冻 BN 统计，刻例批与渲染批分布不同
for p in teacher.parameters(): p.requires_grad=False
pack=load_current(download=True); M=pack.mat.astype(np.float32); M/=np.linalg.norm(M,axis=1,keepdims=True)+1e-9
pidx=pack.index
# 训练字：有训练刻例的字
per=collections.defaultdict(list)
for k in np.flatnonzero(TRAIN_MASK): per[CH[k]].append(k)
tchars=[c for c in per if c in pidx]
# 每个训练字的硬负：教师空间里最近的字（取自 pack 前 20 近邻，含留出字/任意字，不含刻例也行）
tm=M[[pidx[c] for c in tchars]]
nb={}
for s in range(0,len(tchars),2000):
    sim=tm[s:s+2000]@M.T; top=np.argpartition(-sim,30,axis=1)[:,:30]
    for i,row in enumerate(top):
        c=tchars[s+i]; row=row[np.argsort(-sim[i,row])]
        nb[c]=[pack.chars[j] for j in row if pack.chars[j]!=c][:12]
from tol_train_aug import aug_img, aug_render
def batch():
    anchors=rng.sample(tchars,a.bs//(1+a.hard)); chars=[]
    for c in anchors:
        chars.append(c)
        for h in rng.sample(nb[c],a.hard): chars.append(h)
    chars=list(dict.fromkeys(chars))
    R=render_chars(chars)                       # n×F×64×64
    ok=R.reshape(len(chars),len(FILES),-1).any(2)
    q=[];qi=[]
    for i,c in enumerate(chars):
        if c in per:
            k=rng.choice(per[c]); q.append(aug_img(X[k],rng)); qi.append(i)
    Rt=np.stack([[aug_render(R[i,f],rng) if ok[i,f] else R[i,f] for f in range(len(FILES))] for i in range(len(chars))])
    return chars,Rt,ok,np.stack(q),np.array(qi),R
if a.head:
    for n_,p in net.named_parameters(): p.requires_grad=n_.startswith('emb.')
print('trainable',sum(p.numel() for p in net.parameters() if p.requires_grad),flush=True)
opt=torch.optim.AdamW([p for p in net.parameters() if p.requires_grad],lr=a.lr,weight_decay=1e-4)
def emb(n,arr):
    x=torch.tensor(arr[:,None].astype(np.float32),device=dev); e,_,_=n(x); return Fn.normalize(e,dim=1)
if a.eval0: eval_net(net,dev,'step0')
t0=time.time()
for step in range(1,a.steps+1):
    chars,Rt,ok,q,qi,R0=batch(); n,F=Rt.shape[:2]
    eq=emb(net,q)                                   # nq×d
    er=emb(net,Rt.reshape(-1,64,64)).reshape(n,F,-1)
    okt=torch.tensor(ok,device=dev)
    cos=torch.einsum('qd,nfd->qnf',eq,er); cos=cos.masked_fill(~okt[None],-2).max(2).values   # nq×n
    loss_c=Fn.cross_entropy(cos/a.tau,torch.tensor(qi,device=dev))
    with torch.no_grad(): tr=emb(teacher,R0.reshape(-1,64,64)).reshape(n,F,-1)
    er0=emb(net,R0.reshape(-1,64,64)).reshape(n,F,-1)       # 未增广的渲染保持老空间
    loss_r=((er0-tr)**2).sum(-1)[okt].mean()
    loss=loss_c+a.reg*loss_r
    opt.zero_grad(); loss.backward(); opt.step()
    if step%20==0: print(step,f'{time.time()-t0:.0f}s loss_c={loss_c.item():.3f} reg={loss_r.item():.4f}',flush=True)
    if a.evalevery and step%a.evalevery==0: eval_net(net,dev,f'step{step}')
torch.save(net.state_dict(),a.out); eval_net(net,dev,'final')
