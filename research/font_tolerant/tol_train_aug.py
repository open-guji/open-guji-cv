import numpy as np, cv2, random
import sys; import os; _R=os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__)))); sys.path.insert(0,_R+'/scripts'); sys.path.insert(0,_R)
from train_glyph_cnn import degrade
def aug_img(x,rng):
    return degrade(x.astype(np.uint8),rng)
def aug_render(im,rng):
    x=im.copy(); r=rng.random()
    if r<0.3: x=cv2.dilate(x,np.ones((2,2),np.uint8))
    elif r<0.55: x=cv2.erode(x,np.ones((2,2),np.uint8))
    if rng.random()<0.5:
        ang=rng.uniform(-5,5); sc=rng.uniform(0.9,1.08); tx,ty=rng.uniform(-3,3),rng.uniform(-3,3)
        M=cv2.getRotationMatrix2D((32,32),ang,sc); M[:,2]+=(tx,ty)
        x=cv2.warpAffine(x,M,(64,64),flags=cv2.INTER_NEAREST)
    return x
