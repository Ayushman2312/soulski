"""Swap the guide's photos for the club's own, printed the same way: 45-degree dot screen in pine ink on cream,
same size, same torn edge and drop shadow (the original image's mask and edge pixels are kept)."""
import io

import numpy as np
import pymupdf
from PIL import Image, ImageFilter

DARK = np.array([16, 34, 27], float)
LIGHT = np.array([242, 243, 238], float)


def _screen_period(gray):
    h, w = gray.shape
    c = gray[h // 2 - 128:h // 2 + 128, w // 2 - 128:w // 2 + 128]
    F = np.abs(np.fft.fftshift(np.fft.fft2(c - c.mean())))
    F[125:132, 125:132] = 0
    iy, ix = np.unravel_index(F.argmax(), F.shape)
    return float(1 / max(abs(ix - 128) / 256, abs(iy - 128) / 256))  # dots repeat every this many px along x and y


def _cover(src, w, h, fx=0.5, fy=0.5, zoom=1.0):
    im = Image.open(src).convert("RGB")
    sw, sh = im.size
    s = max(w / sw, h / sh) * zoom
    cw, ch = w / s, h / s
    x0 = max(min(max(fx * sw - cw / 2, 0), sw - cw), 0)   # the outer max: a full-size side can be a hair over by rounding
    y0 = max(min(max(fy * sh - ch / 2, 0), sh - ch), 0)
    return im.resize((w, h), Image.LANCZOS, box=(x0, y0, x0 + cw, y0 + ch))


def halftone(doc, xref, src, fx=0.5, fy=0.5, zoom=1.0, gamma=1.0, contrast=1.0, seed=0):
    info = doc.extract_image(xref)
    base = np.asarray(Image.open(io.BytesIO(info["image"])).convert("RGB")).astype(float)
    smask = info.get("smask")
    mask = np.asarray(Image.open(io.BytesIO(doc.extract_image(smask)["image"])).convert("L"))
    h, w = mask.shape
    if base.shape[:2] != (h, w):
        base = np.asarray(Image.fromarray(base.astype(np.uint8)).resize((w, h))).astype(float)
    period = _screen_period(base.mean(axis=2))

    photo = _cover(src, w, h, fx, fy, zoom)
    g = np.asarray(photo.convert("L").filter(ImageFilter.GaussianBlur(period * 0.25))).astype(float)
    core = mask >= 250
    lo, hi = np.percentile(g[core], [1, 99])
    lum = np.clip((g - lo) / max(hi - lo, 1), 0, 1)
    lum = np.clip((lum - 0.5) * contrast + 0.5, 0, 1) ** gamma
    dark = 1 - lum

    yy, xx = np.mgrid[0:h, 0:w].astype(float)
    f = 1 / period
    t = 0.5 + 0.25 * (np.cos(2 * np.pi * f * (xx + yy)) + np.cos(2 * np.pi * f * (xx - yy)))
    ink = np.clip((t - (1 - dark)) / 0.12 + 0.5, 0, 1)[..., None]
    out = LIGHT * (1 - ink) + DARK * ink
    rng = np.random.default_rng(seed)
    grain = (rng.random((h, w)) < 0.3) & (ink[..., 0] < 0.05)
    out[grain] = 252

    inner = np.asarray(Image.fromarray((core * 255).astype(np.uint8)).filter(ImageFilter.MinFilter(5))) > 0
    res = np.where(inner[..., None], out, base).astype(np.uint8)
    rgb = pymupdf.Pixmap(pymupdf.csRGB, w, h, res.tobytes(), False)
    alpha = pymupdf.Pixmap(pymupdf.csGRAY, w, h, mask.astype(np.uint8).tobytes(), False)
    return pymupdf.Pixmap(rgb, alpha), period


def replace(doc, page_no, xref, src, **kw):
    pix, period = halftone(doc, xref, src, **kw)
    doc[page_no - 1].replace_image(xref, pixmap=pix)
    return period


def _template(doc, xref):
    """An existing photo's base pixels (drop shadow) and torn-edge mask, as PIL images of the same size."""
    info = doc.extract_image(xref)
    base = Image.open(io.BytesIO(info["image"])).convert("RGB")
    mask = Image.open(io.BytesIO(doc.extract_image(info["smask"])["image"])).convert("L")
    if base.size != mask.size:
        base = base.resize(mask.size, Image.LANCZOS)
    return base, mask


def _sharp(im):
    return im.filter(ImageFilter.UnsharpMask(radius=1.2, percent=40, threshold=2))


def stack(doc, page_no, xref, srcs, sx=1.0, gutter_pt=3.5, pt_w=None):
    """Several landscape photos, one under another, inside one torn-edge frame. The frame is first made sx times
    as wide (pixels too, so the photos keep their shape); the photos are separated by cream gutters.
    srcs: [(path, dict(fx=, fy=, zoom=)), ...]. pt_w: the frame's width in points before sx (for the gutter).
    Returns each photo's visible band [(top, bottom)], as fractions of the frame's height."""
    base, mask = _template(doc, xref)
    w, h = mask.size
    nw = round(w * sx)
    base, mask = base.resize((nw, h), Image.LANCZOS), mask.resize((nw, h), Image.LANCZOS)
    m = np.asarray(mask)
    rows = np.nonzero((m >= 250)[:, nw // 4:3 * nw // 4].all(axis=1))[0]
    r0, r1 = int(rows.min()), int(rows.max()) + 1
    g = gutter_pt * (w / pt_w if pt_w else 4.17)
    n = len(srcs)
    sh = (r1 - r0 - (n - 1) * g) / n
    canvas = np.empty((h, nw, 3), float)
    canvas[:] = LIGHT
    for i, (src, kw) in enumerate(srcs):
        ya = 0 if i == 0 else round(r0 + i * (sh + g))
        yb = h if i == n - 1 else round(r0 + i * (sh + g) + sh)
        canvas[ya:yb] = np.asarray(_sharp(_cover(src, nw, yb - ya, **kw)))
    res = np.where((m >= 128)[..., None], canvas, np.asarray(base).astype(float)).astype(np.uint8)
    rgb = pymupdf.Pixmap(pymupdf.csRGB, nw, h, res.tobytes(), False)
    alpha = pymupdf.Pixmap(pymupdf.csGRAY, nw, h, m.astype(np.uint8).tobytes(), False)
    doc[page_no - 1].replace_image(xref, pixmap=pymupdf.Pixmap(rgb, alpha))
    # where each photo shows, as fractions of the frame's height from the top
    return [((r0 + i * (sh + g)) / h, (r0 + i * (sh + g) + sh) / h) for i in range(n)]


def torn(doc, xref, src, vis_w, vis_h, out_png, fx=0.5, fy=0.5, zoom=1.0, ppt=4.2):
    """A new photo with another photo's torn edge and drop shadow, sized so its visible part is vis_w x vis_h pt.
    Saves an RGBA PNG; returns (box_w, box_h, off_x, off_y) in pt: the whole image and where the visible part starts."""
    base, mask = _template(doc, xref)
    w, h = mask.size
    ys, xs = np.nonzero(np.asarray(mask) >= 250)
    c0, c1, r0, r1 = xs.min(), xs.max() + 1, ys.min(), ys.max() + 1
    box_w, box_h = vis_w * w / (c1 - c0), vis_h * h / (r1 - r0)
    pw, ph = round(box_w * ppt), round(box_h * ppt)
    base, mask = base.resize((pw, ph), Image.LANCZOS), mask.resize((pw, ph), Image.LANCZOS)
    m = np.asarray(mask)
    # the photo is fitted to the visible part; the torn fringe around it continues the photo's edge pixels
    vx0, vy0 = round(c0 / w * pw), round(r0 / h * ph)
    vx1, vy1 = round(c1 / w * pw), round(r1 / h * ph)
    photo = np.asarray(_sharp(_cover(src, vx1 - vx0, vy1 - vy0, fx, fy, zoom)))
    canvas = np.pad(photo, ((vy0, ph - vy1), (vx0, pw - vx1), (0, 0)), mode="edge").astype(float)
    res = np.where((m >= 128)[..., None], canvas, np.asarray(base).astype(float)).astype(np.uint8)
    im = Image.fromarray(res)
    im.putalpha(mask)
    im.save(out_png)
    return box_w, box_h, c0 / w * box_w, r0 / h * box_h


def _edge_noise(n, amp, rng, straight=False):
    """A torn-paper edge profile: n samples of layered random wobble, in the same units as amp.
    straight: only the fine tearing, no long waves, so the edge stays on a straight line."""
    out = np.zeros(n)
    layers = ((24.0, 0.55), (9.0, 0.3), (4.0, 0.15)) if straight else \
        ((n / 3, 0.45), (n / 9, 0.3), (n / 30, 0.17), (6, 0.08))
    for period, weight in layers:
        k = max(int(n / max(period, 2)) + 2, 3)
        pts = rng.uniform(-1, 1, k)
        out += np.interp(np.linspace(0, k - 1, n), np.arange(k), pts) * weight
    return out * amp


def torn_paper(w_pt, h_pt, rgb, out_png, seed=1, ppt=10, amp_pt=0.9, margin_pt=3.0, straight=False):
    """A coloured scrap of paper w_pt x h_pt with torn edges, a pale fibrous rim where it tore (like the photos'
    edges) and a soft drop shadow. straight: the edges tear finely but stay level and plumb (no slant).
    Saves an RGBA PNG; returns (box_w, box_h, off_x, off_y) in pt."""
    rng = np.random.default_rng(seed)
    m = margin_pt * ppt
    W, H = round((w_pt + 2 * margin_pt) * ppt), round((h_pt + 2 * margin_pt) * ppt)
    a = amp_pt * ppt
    top = m + _edge_noise(W, a, rng, straight)
    bot = H - m + _edge_noise(W, a, rng, straight)
    lef = m + _edge_noise(H, a, rng, straight)
    rig = W - m + _edge_noise(H, a, rng, straight)
    yy, xx = np.mgrid[0:H, 0:W].astype(float)
    inside = (yy > top[None, :]) & (yy < bot[None, :]) & (xx > lef[:, None]) & (xx < rig[:, None])
    paper = Image.fromarray((inside * 255).astype(np.uint8)).filter(ImageFilter.GaussianBlur(0.6))
    # the torn rim: a thin, uneven pale band just inside the edge
    rim_w = 0.35 * ppt + _edge_noise(W, 0.25 * ppt, rng)
    rim_h = 0.35 * ppt + _edge_noise(H, 0.25 * ppt, rng)
    core = (yy > top[None, :] + rim_w[None, :]) & (yy < bot[None, :] - rim_w[None, :]) & \
           (xx > lef[:, None] + rim_h[:, None]) & (xx < rig[:, None] - rim_h[:, None])
    core = np.asarray(Image.fromarray((core * 255).astype(np.uint8)).filter(ImageFilter.GaussianBlur(0.5))) / 255.0
    col = np.array(rgb, float) * 255
    rimc = np.array([247, 244, 234], float)
    face = rimc * (1 - core[..., None]) + col * core[..., None]
    # drop shadow, down and slightly right, as on the photos
    sh = Image.fromarray((inside * 255).astype(np.uint8)).filter(ImageFilter.GaussianBlur(1.1 * ppt))
    sh = np.roll(np.roll(np.asarray(sh) / 255.0, round(0.9 * ppt), axis=0), round(0.3 * ppt), axis=1) * 0.32
    pa = np.asarray(paper) / 255.0
    alpha = pa + sh * (1 - pa)
    rgbo = (face * pa[..., None] + DARK * sh[..., None] * (1 - pa[..., None])) / np.maximum(alpha, 1e-6)[..., None]
    im = Image.fromarray(np.clip(rgbo, 0, 255).astype(np.uint8))
    im.putalpha(Image.fromarray((alpha * 255).astype(np.uint8)))
    im.save(out_png)
    return W / ppt, H / ppt, margin_pt, margin_pt


def colour(doc, page_no, xref, src, fx=0.5, fy=0.5, zoom=1.0, **_):
    """The photo in full colour inside the same torn-edge mask; the drop shadow around it is kept."""
    info = doc.extract_image(xref)
    base = np.asarray(Image.open(io.BytesIO(info["image"])).convert("RGB")).astype(float)
    mask = np.asarray(Image.open(io.BytesIO(doc.extract_image(info["smask"])["image"])).convert("L"))
    h, w = mask.shape
    if base.shape[:2] != (h, w):
        base = np.asarray(Image.fromarray(base.astype(np.uint8)).resize((w, h))).astype(float)
    photo = _cover(src, w, h, fx, fy, zoom).filter(ImageFilter.UnsharpMask(radius=1.2, percent=40, threshold=2))
    res = np.where((mask >= 128)[..., None], np.asarray(photo).astype(float), base).astype(np.uint8)
    rgb = pymupdf.Pixmap(pymupdf.csRGB, w, h, res.tobytes(), False)
    alpha = pymupdf.Pixmap(pymupdf.csGRAY, w, h, mask.astype(np.uint8).tobytes(), False)
    doc[page_no - 1].replace_image(xref, pixmap=pymupdf.Pixmap(rgb, alpha))
