import sys
import numpy as np
from PIL import Image
import glob

def detect_orientation(img_path):
    img = Image.open(img_path).convert('L')
    arr = np.array(img)
    
    # Calculate variance of row means vs column means
    # For horizontal text, row means vary a lot (text line = dark, space = light)
    row_means = np.mean(arr, axis=1)
    col_means = np.mean(arr, axis=0)
    
    var_row = np.var(row_means)
    var_col = np.var(col_means)
    
    print(f"File: {img_path}")
    print(f"Var of row means: {var_row}")
    print(f"Var of col means: {var_col}")
    
    # If var_col > var_row, text is likely vertical (needs rotation)
    if var_col > var_row:
        print("-> Likely vertical text (needs rotation)")
    else:
        print("-> Likely horizontal text")
    print("---")

for f in glob.glob("../assets/*.png"):
    detect_orientation(f)
