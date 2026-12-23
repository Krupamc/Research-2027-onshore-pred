import pandas as pd
import numpy as np
from tensorflow import keras 
# type: ignore
import tensorflow
from joblib import dump
from numpy.lib.stride_tricks import sliding_window_view

keras.utils.set_random_seed(42)

target_col