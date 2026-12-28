import numpy as np
from PIL import Image, ImageDraw, ImageFont

def make_test_img(text_dir='horiz'):
    img = Image.new('L', (400, 300), color=255)
    d = ImageDraw.Draw(img)
    # draw some lines of text (mocked as rectangles)
    if text_dir == 'horiz':
        for y in range(50, 250, 30):
            d.rectangle([50, y, 350, y+15], fill=0)
    else:
        for x in range(50, 350, 30):
            d.rectangle([x, 50, x+15, 250], fill=0)
    return img

def check_orientation(img):
    arr = np.array(img)
    row_means = np.mean(arr, axis=1)
    col_means = np.mean(arr, axis=0)
    var_row = np.var(row_means)
    var_col = np.var(col_means)
    return 'vertical' if var_col > var_row else 'horizontal'

print("Horizontal test:", check_orientation(make_test_img('horiz')))
print("Vertical test:", check_orientation(make_test_img('vert')))
