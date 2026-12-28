import unittest
import importlib.util
import numpy as np
import pandas as pd

if importlib.util.find_spec("torch") is None:
    raise unittest.SkipTest("Isolated PyTorch research dependencies required")

from src.detection import research_phase_7_3b as cnn
from src.detection import research_phase_7_3b_train as train
from src.detection.research_phase_7_3b import torch, d


class TemporalTests(unittest.TestCase):
    def test_partial_filter_rescales_for_support_including_even_width(self):
        for k in (3,7,28):
            conv=torch.nn.Conv1d(1,1,k,bias=False)
            conv.weight.data.fill_(1.)
            x=torch.ones(2,1,70)
            mask=torch.zeros_like(x)
            mask[0,:,::2]=1
            x[mask==0]=400
            output,valid=cnn.partial(conv,x,mask)
            self.assertEqual(output.shape,x.shape)
            torch.testing.assert_close(output,valid*k)
            self.assertEqual(output[1].abs().sum(),0)

    def test_observed_zero_has_support(self):
        raw=np.array([[1.,np.nan,0.,3.],[2.,1.,0.,9.]])
        inputs=cnn.arrays(raw,np.ones((2,27)),'absolute')
        x,m,_=cnn.batch(inputs,[0],cnn.scaler(inputs,[0,1]))
        self.assertEqual(m[0,0].tolist(),[1,0,1,1])
        self.assertEqual(x[0,1].tolist(),[0,0,1,0])
        self.assertEqual(x[0,0,1],0)

    def test_population_moments_use_only_fit(self):
        x=np.arange(72,dtype=float).reshape(3,-1)
        stats=np.ones((3,27))
        a=cnn.scaler(cnn.arrays(x,stats,'absolute'),[0,1])
        x[2]=1e8
        stats[2]=4e7
        b=cnn.scaler(cnn.arrays(x,stats,'absolute'),[0,1])
        for z,w in zip(a,b):torch.testing.assert_close(z,w)

    def test_mask_control_is_invariant_to_values(self):
        x=np.array([[np.nan,0.,9.,2.]])
        a=train.features(x,np.ones((1,27)),[0],'mask')[0]
        b=train.features(x+100,np.ones((1,27)),[0],'mask')[0]
        torch.testing.assert_close(a,b)

    def test_shuffling_preserves_support_and_values(self):
        x=np.arange(80,dtype=float).reshape(2,-1)
        x[:,::6]=np.nan
        a,b=[train.features(x,np.ones((2,27)),[7,8],arm)[0] for arm in ('clean','shuffled')]
        torch.testing.assert_close(a.isnan(),b.isnan())
        torch.testing.assert_close(a.sort().values,b.sort().values,equal_nan=True)

    def test_eval_is_deterministic_and_empty_windows_safe(self):
        for width in (365,1035):
            model=cnn.Net(width,True).eval()
            x=torch.rand(4,2,width)
            mask=torch.zeros(4,1,width)
            stats=torch.zeros(4,27)
            a=model(x,mask,stats)
            self.assertTrue(torch.isfinite(a).all())
            torch.testing.assert_close(a,model(x*40,mask,stats))

    def test_stress_scope_and_original_unchanged(self):
        raw=np.ones((2,1035))
        for days in d.LENGTHS:
            for loc in ('recent','early'):
                out,starts=d.artificial(raw,[1,0],days,loc,np.array([0,.999]))
                np.testing.assert_array_equal(np.isnan(out).sum(1),days)
                self.assertTrue(np.all(starts>=670) if loc=='recent' else np.all(starts+days<=670))
        self.assertTrue(np.isfinite(raw).all())

    def test_inner_pool_excludes_outer_scores(self):
        frame=pd.DataFrame({'phase_7_partition':np.repeat(d.FOLDS,2)})
        paths={'1':np.array([999,999,999,999,4,5]),'2':np.array([999,999,2,3,999,999])}
        np.testing.assert_array_equal(d.inner_scores(frame,'12',paths),[2,3,4,5])

    def test_augmentation_reproducible_and_nonmutating(self):
        x=np.ones((60,365))
        inputs=cnn.arrays(x,np.ones((60,27)),'absolute')
        ix=np.arange(60)
        scale=cnn.scaler(inputs,ix)
        torch.manual_seed(7)
        a=cnn.batch(inputs,ix,scale,True)[1]
        torch.manual_seed(7)
        b=cnn.batch(inputs,ix,scale,True)[1]
        torch.testing.assert_close(a,b)
        lengths=set((365-a.sum(-1)).flatten().tolist())
        self.assertTrue(len(lengths)>1 and lengths.issubset({0,*d.LENGTHS}))
        self.assertTrue(cnn.batch(inputs,ix,scale)[1].all())

if __name__=='__main__':unittest.main()
