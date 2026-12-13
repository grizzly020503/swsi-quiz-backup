"""Compose full-bleed square icon masters from the J source art.
The source brushwork and paper are kept as-is; only the black rounded-corner
area is replaced, by paper texture tiled from the source's own blank margin."""
from PIL import Image, ImageFilter
import numpy as np, sys
import os
# Run from the repo root or anywhere: the source is read from final_J/source/.
S=os.path.join(os.path.dirname(os.path.abspath(__file__)),'..','final_J','source','')
src=np.asarray(Image.open(S+'J_source.png').convert('RGB')).astype(float)
N=src.shape[0]
CONTENT=(144,216,1139,1088)           # x0,y0,x1,y1 of the ink, measured
CX=(CONTENT[0]+CONTENT[2])/2; CY=(CONTENT[1]+CONTENT[3])/2

RNG=np.random.default_rng(20261213)
SOURCES=[(96,206,250,1010),(150,560,965,1150)]   # blank paper areas (y0,y1,x0,x1)
def paper(w,h,P=96,step=56):
    """Seamless paper at source scale: random blank-paper patches cross-faded
    with feathered weights, so no tile or mirror repeat shows."""
    acc=np.zeros((h+P,w+P,3)); wsum=np.zeros((h+P,w+P,1))
    t=np.minimum(np.arange(P)+1,P-np.arange(P))/(P/2); win=np.minimum(t[:,None],t[None,:])[...,None]**1.5
    for y in range(0,h,step):
        for x in range(0,w,step):
            y0,y1,x0,x1=SOURCES[RNG.integers(len(SOURCES))]
            sy=RNG.integers(y0,y1-P); sx=RNG.integers(x0,x1-P)
            acc[y:y+P,x:x+P]+=src[sy:sy+P,sx:sx+P]*win; wsum[y:y+P,x:x+P]+=win
    out=(acc/np.maximum(wsum,1e-6))[:h,:w]
    # averaging overlaps softens grain; restore its amplitude, then match tone
    ref_patch=src[96:206,250:1010].reshape(-1,3)
    out=(out-out.reshape(-1,3).mean(0))*(ref_patch.std(0)/np.maximum(out.reshape(-1,3).std(0),1e-6))
    ref=src[560:760,95:135].reshape(-1,3).mean(0)
    return out+ref

PAPER_FLAT=np.array([248.0,234.0,209.0])
def simplified():
    """Small-size variant: same shapes, flat paper, faint ink strengthened."""
    p=PAPER_FLAT
    d=np.clip(p-src,0,None)                  # how much darker than paper, per channel
    mag=np.linalg.norm(d,axis=2,keepdims=True)
    dmax=mag.max()
    floor=0.07*dmax                            # paper grain below this is dropped
    keep=np.clip((mag-floor)/(0.05*dmax),0,1)  # soft edge instead of a hard cut
    target=np.maximum(mag,np.minimum(0.5*dmax,mag*2.3))   # lift only pale washes
    gain=np.where(mag>1e-6,keep*target/np.maximum(mag,1e-6),0)
    out=p-d*gain
    return np.clip(out,0,255)

def inner_mask():
    # Outside = the black rounded-corner areas only (art never reaches the corners).
    lum=src.mean(2); C=340
    corner=np.zeros(lum.shape,bool)
    for ys in (slice(0,C),slice(N-C,N)):
        for xs in (slice(0,C),slice(N-C,N)): corner[ys,xs]=True
    edge=np.zeros(lum.shape,bool); edge[:6,:]=edge[-6:,:]=edge[:,:6]=edge[:,-6:]=True
    inside=~((lum<60)&corner)&~edge
    m=Image.fromarray((inside*255).astype(np.uint8))
    m=m.filter(ImageFilter.MinFilter(141)).filter(ImageFilter.GaussianBlur(36))
    return np.asarray(m).astype(float)/255

MASK=inner_mask()

def compose(size,content_frac,out,center=None,simplify=False):
    """content_frac: width of the art bbox as a fraction of the canvas."""
    W=2048                                         # work at high res
    cx,cy=center if center else (CX,CY)
    scale=content_frac*W/(CONTENT[2]-CONTENT[0])
    sw=int(round(N*scale))
    base_src=simplified() if simplify else src
    img=np.asarray(Image.fromarray(np.clip(base_src,0,255).astype(np.uint8)).resize((sw,sw),Image.LANCZOS)).astype(float)
    m=np.asarray(Image.fromarray((MASK*255).astype(np.uint8)).resize((sw,sw),Image.LANCZOS)).astype(float)[...,None]/255
    base=int(np.ceil(W/scale))+2
    canvas=np.full((W,W,3),PAPER_FLAT) if simplify else np.asarray(Image.fromarray(np.clip(paper(base,base),0,255).astype(np.uint8)).resize((int(round(base*scale)),)*2,Image.LANCZOS)).astype(float)[:W,:W]
    ox=int(round(W/2-cx*scale)); oy=int(round(W/2-cy*scale))
    # paste with clipping
    x0,y0=max(ox,0),max(oy,0); x1,y1=min(ox+sw,W),min(oy+sw,W)
    sx0,sy0=x0-ox,y0-oy
    reg=img[sy0:sy0+(y1-y0),sx0:sx0+(x1-x0)]; mm=m[sy0:sy0+(y1-y0),sx0:sx0+(x1-x0)]
    canvas[y0:y1,x0:x1]=reg*mm+canvas[y0:y1,x0:x1]*(1-mm)
    Image.fromarray(np.clip(canvas,0,255).astype(np.uint8)).resize((size,size),Image.LANCZOS).save(out)

if __name__=='__main__':
    import json
    opts=json.loads(sys.argv[4]) if len(sys.argv)>4 else {}
    compose(int(sys.argv[1]),float(sys.argv[2]),sys.argv[3],**opts)
