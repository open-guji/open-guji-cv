import numpy as np, os, json, collections, random, time, cv2
EXP=os.environ.get('EXP',os.path.expanduser('~/exp'))
from pathlib import Path
import torch
torch.set_num_threads(4)
from open_guji_cv.clustering.font_candidates import _font_files
from open_guji_cv.clustering.synth import render_char
from open_guji_cv.clustering.normalize import normalize_patch
from open_guji_cv.utils.image_io import imread as cv_imread
ROOT=Path(os.environ.get('DS','/home/user/open-guji-dataset'))/'char-candidates'
D=np.load(os.path.join(EXP,'sj_ex.npz')); X=D['X']; CH=D['ch']; IDS=D['ids']; HUM=D['hum']
cnt=collections.Counter(CH.tolist())
GOLD=[json.loads(l) for l in open(ROOT/'items.jsonl',encoding='utf-8')]
GOLD=[r for r in GOLD if r['book']=='988g3f0wsu' and r['expected']['status']=='char' and r['expected'].get('char') and r.get('crop') and not r['stratum'].get('selfcheck_flag') and not r['stratum'].get('train_overlap')]
def patch(r):
    g=cv_imread(str(ROOT.parent/r['crop']['path']),cv2.IMREAD_GRAYSCALE)
    if g is None: return None
    return (g>127).astype(np.uint8) if r['crop']['kind']=='norm64' else normalize_patch(g)
GQ=[];GP=[]
for r in GOLD:
    p=patch(r)
    if p is not None: GQ.append(r); GP.append(p)
GP=np.stack(GP); GC=[r['expected']['char'] for r in GQ]
HELD={c for c in set(GC) if cnt[c]<=10}
GCELL={f"{r['vol_n']:02d}:{r['cell']}" for r in GQ}
def is_gold_cell(iid): return iid.split(':',1)[1] in GCELL
TRAIN_MASK=np.array([ (CH[k] not in HELD) and not is_gold_cell(IDS[k]) and CH[k] not in '□○' for k in range(len(CH))])
FILES=_font_files()
def render_chars(chars):
    R=np.zeros((len(chars),len(FILES),64,64),np.uint8)
    for i,c in enumerate(chars):
        for f,fp in enumerate(FILES):
            try: im=render_char(c,fp,size=64)
            except Exception: im=None
            if im is not None and im.any(): R[i,f]=im
    return R
def get_full_renders():
    p=os.path.join(EXP,'full_renders.npy')
    from open_guji_cv.clustering.emb_pack import load_current
    chars=load_current(download=True).chars
    if not os.path.exists(p):
        m=np.lib.format.open_memmap(p,mode='w+',dtype=np.uint8,shape=(len(chars),len(FILES),64,64))
        for s in range(0,len(chars),2000): m[s:s+2000]=render_chars(chars[s:s+2000])
        m.flush()
    R=np.load(p,mmap_mode='r')
    if os.environ.get('FULL'): return chars,R
    sj=set(CH.tolist()); idx=[i for i,c in enumerate(chars) if c in sj]
    rest=[i for i,c in enumerate(chars) if c not in sj]; random.Random(3).shuffle(rest)
    sel=sorted(idx+rest[:6000])
    return [chars[i] for i in sel],R[sel]
def embed(net,arr,dev,bs=1024):
    out=[]
    with torch.no_grad():
        for i in range(0,len(arr),bs):
            x=torch.tensor(np.asarray(arr[i:i+bs])[:,None].astype(np.float32),device=dev)
            e,_,_=net(x); out.append((e/(e.norm(dim=1,keepdim=True)+1e-9)).cpu().numpy().astype(np.float16))
    return np.concatenate(out)
def eval_net(net,dev,tag='',log=print):
    t=time.time(); net.eval()
    chars,R=get_full_renders(); N,F=R.shape[:2]
    T=np.zeros((N,F,256),np.float16); ok=np.zeros((N,F),bool)
    for s in range(0,N,4000):
        blk=np.asarray(R[s:s+4000]); o=blk.reshape(len(blk),F,-1).any(2); ok[s:s+4000]=o
        T[s:s+4000]=embed(net,blk.reshape(-1,64,64),dev).reshape(len(blk),F,-1)
    T[~ok]=0
    mean=T.astype(np.float32).sum(1)/np.maximum(ok.sum(1,keepdims=True),1); mean/=(np.linalg.norm(mean,axis=1,keepdims=True)+1e-9)
    Q=embed(net,GP,dev).astype(np.float32)
    idx={c:i for i,c in enumerate(chars)}
    res={}
    for name,sel in (('held',[i for i,c in enumerate(GC) if c in HELD]),('seen',[i for i,c in enumerate(GC) if c not in HELD]),('all',list(range(len(GC))))):
        sel=[i for i in sel if GC[i] in idx]
        q=Q[sel]; gg=np.array([idx[GC[i]] for i in sel])
        Smean=q@mean.T
        Smax=np.full((len(sel),N),-1,np.float32)
        for f in range(F):
            s=q@T[:,f].astype(np.float32).T; s[:,~ok[:,f]]=-1; Smax=np.maximum(Smax,s)
        for mode,S in (('mean',Smean),('max',Smax)):
            gs=S[np.arange(len(gg)),gg]; rk=(S>gs[:,None]).sum(1)+1
            res[f'{name}/{mode}']=tuple(round(100*float((rk<=t_).mean()),1) for t_ in (1,3,10))+(len(gg),)
    log(tag,f'{time.time()-t:.0f}s',res); return res
