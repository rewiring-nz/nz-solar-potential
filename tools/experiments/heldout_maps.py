"""The reader's maps for every drawn roof, each read by the fold model that
never saw it, read twice as the build reads (src/line_reader.py). Written to
<out>/<id>.npz (maps uint8 C H W, slide px) for the conversion experiments.

    python tools/experiments/heldout_maps.py data/line_set/runs/D_fold{}.pt data/line_set/heldout_D
"""
import sys, os, glob, random, numpy as np
sys.path.insert(0, '.'); sys.path.insert(0, 'tools')
import src.line_reader as LR
pattern, out = sys.argv[1], sys.argv[2]
os.makedirs(out, exist_ok=True)
SET = os.environ.get('SOLAR_LINES_SET', 'data/line_set/typed_set2')
FOLDS = os.environ.get('SOLAR_LINES_FOLDS')              # JSON {roof id: fold}; else the shuffled split
if FOLDS:
    import json
    ff = json.load(open(FOLDS)); groups = [[f'{SET}/hand/{k}.npz' for k, v in sorted(ff.items()) if v == i] for i in range(5)]
else:
    fs = sorted(glob.glob('data/line_set/typed_set/hand/*.npz')); random.Random(11).shuffle(fs); groups = [fs[k::5] for k in range(5)]
SURVEY = os.environ.get('SOLAR_LINES_SURVEY', '0') == '1'   # the set's last input channel is the surveyed outline
ONLY = os.environ.get('SOLAR_LINES_ONLY_FOLD')              # read this fold alone


def read_survey(img, mpp):
    """LR.read_twice for a picture whose last channel is the surveyed outline
    (tools/experiments/add_survey_channel.py): that channel is not LiDAR, so
    it is neither blanked for the first reading nor moved with the LiDAR."""
    from scipy.ndimage import binary_erosion
    from align_lidar_channels import slide_for, moved
    import torch, torch.nn.functional as F
    from train_roof_lines import SIZE as RUN

    def maps(im):
        x0 = im.astype(np.float32) / 255; acc = 0
        for k in range(8):
            x = x0[:, ::-1].copy() if k >= 4 else x0.copy()
            lidar = bool(x[..., 3:-1].any())
            if k >= 4 and lidar:
                x[..., 5] = 1 - x[..., 5]
            for _ in range(k % 4):
                x = np.rot90(x).copy()
                if lidar:
                    c5, c6 = x[..., 5].copy(), x[..., 6].copy(); x[..., 5], x[..., 6] = 1 - c6, c5
            t = torch.from_numpy(np.ascontiguousarray(x)).permute(2, 0, 1)[None]
            with torch.no_grad():
                p = torch.sigmoid(LR.net()(F.interpolate(t, size=(RUN, RUN), mode='bilinear', align_corners=False)))
                p = F.interpolate(p, size=t.shape[-2:], mode='bilinear', align_corners=False)[0].numpy()
            p = np.rot90(p, -(k % 4), axes=(1, 2))
            acc = acc + (p[:, :, ::-1] if k >= 4 else p)
        return np.ascontiguousarray(acc / 8)
    blank = img.copy(); blank[..., 3:-1] = 0
    p0 = maps(blank); roof = p0[7] > 0.5
    if roof.sum() < 400:
        return maps(img), (0, 0)
    dx, dy, _ = slide_for(img[..., :-1].astype(np.float32) / 255, (p0[0] * binary_erosion(roof, iterations=5)).astype(np.float32),
                          p0[5].astype(np.float32), roof, mpp)
    if dx or dy:
        m = moved(img, dx, dy); m[..., -1] = img[..., -1]; img = m
    return maps(img), (dx, dy)


for k in range(5):
    if ONLY is not None and k != int(ONLY):
        continue
    LR._NET.clear(); LR.MODEL = pattern.format(k)
    for f in groups[k]:
        name = os.path.basename(f)
        d = np.load(f'{SET}/hand/{name}')
        p, (dx, dy) = (read_survey if SURVEY else LR.read_twice)(d['image'], float(d['meta'][0]))
        np.savez_compressed(f'{out}/{name}', maps=(p * 255).astype(np.uint8), slide=np.array([dx, dy]), fold=k)
    print('fold', k, 'done', flush=True)
