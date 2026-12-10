import unittest

import numpy as np
import pandas as pd

from src.detection.research_phase_6_5a import profile_path, ridge_parts


class InteractionModel:
    def predict_proba(self, x):
        score = x.a * x.b
        return np.column_stack([1-score, score])


class Center:
    def transform(self, x):
        return (np.asarray(x)-2)/2


class Linear:
    coef_ = np.array([2., -3.])


class EvidenceTests(unittest.TestCase):
    def test_interaction_split_between_orders(self):
        a = pd.Series(dict(a=0., b=0.))
        b = pd.Series(dict(a=1., b=1.))
        np.testing.assert_allclose(profile_path(InteractionModel(), a, b), [.5,.5])

    def test_unchanged_features_receive_zero(self):
        a = pd.Series(dict(a=1., b=.2))
        b = pd.Series(dict(a=1., b=.8))
        np.testing.assert_allclose(profile_path(InteractionModel(), a, b), [0.,.6])

    def test_ridge_uses_training_center_and_scale(self):
        np.testing.assert_allclose(ridge_parts([Center(), Linear()], [[2.,4.]]), [[0.,-3.]])
