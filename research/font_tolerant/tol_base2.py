import os
import sys; sys.path.insert(0,os.path.dirname(os.path.abspath(__file__)))
from tol2 import *
print('train',TRAIN_MASK.sum(),'held chars',len(HELD),'gold',len(GQ))
from open_guji_cv.clustering.cnn_candidates import shared
cnn=shared(); cnn._ensure(); eval_net(cnn._net,cnn._dev,'r5')
