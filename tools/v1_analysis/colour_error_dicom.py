import numpy as np, io, sys, csv, multiprocessing as mp, pydicom
from PIL import Image
R="/home/regula/source/dregula/c_decoder_output/"
Y=np.load(R+"reference_numpy/Y.npy",mmap_mode="r"); Co=np.load(R+"reference_numpy/Co.npy",mmap_mode="r"); Cg=np.load(R+"reference_numpy/Cg.npy",mmap_mode="r")
H,W=Y.shape
ds=pydicom.dcmread(R+"dicom_out/1v2/1_L0.dcm"); NF=int(ds.NumberOfFrames); MC,MR=ds.TotalPixelMatrixColumns,ds.TotalPixelMatrixRows
FR=list(pydicom.encaps.generate_pixel_data_frame(ds.PixelData,NF)); COLS=(MC+255)//256
OFF=191
def htrunc(x): return np.where(x>=0,x>>1,-((-x)>>1))
def ref_rgb(y,co,cg):
    t=y-htrunc(cg); g=t+cg; b=t-htrunc(co); r=b+co
    return np.clip(np.stack([r,g,b],-1),0,255)
def region(fx,fy,ox=0,oy=0):
    x0=fx*256-OFF+ox; y0=fy*256-OFF+oy
    xa,xb=max(x0,0),min(x0+256,W); ya,yb=max(y0,0),min(y0+256,H)
    if xb<=xa or yb<=ya: return None
    return xa,xb,ya,yb,xa-x0,ya-y0
def comp(i,ox=0,oy=0,hist=None):
    fx,fy=i%COLS,i//COLS; r=region(fx,fy,ox,oy)
    if r is None: return None
    xa,xb,ya,yb,ux,uy=r
    img=np.array(Image.open(io.BytesIO(FR[i]))).astype(np.int32)
    d=img[uy:uy+(yb-ya),ux:ux+(xb-xa)]
    y=Y[ya:yb,xa:xb].astype(np.int32); co=Co[ya:yb,xa:xb].astype(np.int32); cg=Cg[ya:yb,xa:xb].astype(np.int32)
    return fx,fy,d,y,co,cg
def stats(i):
    c=comp(i)
    if c is None: return None
    fx,fy,d,y,co,cg=c; n=y.size
    full=np.array(Image.open(io.BytesIO(FR[i]))).reshape(-1,3); const=int((full.min(0)==full.max(0)).all())
    ref=ref_rgb(y,co,cg); e=d-ref
    Rd,Gd,Bd=d[...,0],d[...,1],d[...,2]
    yd=(Rd+2*Gd+Bd)>>2; cbd=Bd-Gd; crd=Rd-Gd
    cbr=-htrunc(co)-cg; crr=cbr+co
    clamp=((d==0)|(d==255)).any(-1)|((ref==0)|(ref==255)).any(-1)
    ok=~clamp
    ey=(yd-y)[ok]; ecb=(cbd-cbr)[ok]; ecr=(crd-crr)[ok]
    h=np.zeros((6,25),np.int64)
    for k,a in enumerate((ey,ecb,ecr,e[...,0][ok],e[...,1][ok],e[...,2][ok])):
        h[k]=np.bincount(np.clip(a,-12,12)+12,minlength=25)
    m=ok.sum()
    out=dict(i=i,fx=fx,fy=fy,const=const,n=n,nok=int(m),meanY=float(y.mean()),stdY=float(y.std()),mabsCo=float(np.abs(co).mean()),mabsCg=float(np.abs(cg).mean()),
        fchroma=float(((co!=0)|(cg!=0)).mean()),fclamp=float(clamp.mean()),fwhite=float((ref.min(-1)>=250).mean()),
        eY_nz=int((ey!=0).sum()) if m else 0,
        meanCb=float(ecb.mean()) if m else 0.,meanCr=float(ecr.mean()) if m else 0.,stdCb=float(ecb.std()) if m else 0.,
        meanR=float(e[...,0][ok].mean()) if m else 0.,meanG=float(e[...,1][ok].mean()) if m else 0.,meanB=float(e[...,2][ok].mean()) if m else 0.,
        maxabs=int(np.abs(e).max()),
        r4=int((np.abs(e[...,0])>=4).sum()),g4=int((np.abs(e[...,1])>=4).sum()),b4=int((np.abs(e[...,2])>=4).sum()),
        any4=int((np.abs(e)>=4).any(-1).sum()),cb4=int((np.abs(ecb)>=4).sum()),cr4=int((np.abs(ecr)>=4).sum()))
    return out,h
if __name__=="__main__":
    if sys.argv[1]=="align":
        i=40*COLS+50; best=[]
        for oy in range(-3,4):
            for ox in range(-3,4):
                c=comp(i,ox,oy)
                if c is None: continue
                _,_,d,y,co,cg=c; yd=(d[...,0]+2*d[...,1]+d[...,2])>>2
                best.append((float((np.abs(yd-y)).mean()),ox,oy))
        best.sort(); print("best offsets (mean|Y'-Y|, ox, oy):",best[:3])
    else:
        idx=list(range(NF))
        with mp.get_context("fork").Pool(12) as p: res=p.map(stats,idx,chunksize=20)
        res=[r for r in res if r]
        rows=[r[0] for r in res]
        H6=np.stack([sum(r[1] for r in res if r[0]['const']==c) for c in (0,1)])
        np.save(R+"colour_analysis/hist_by_const.npy",H6)
        with open(R+"colour_analysis/frames_1v2_L0.csv","w",newline="") as f:
            w=csv.DictWriter(f,fieldnames=list(rows[0].keys())); w.writeheader(); w.writerows(rows)
        print("frames",len(rows))
