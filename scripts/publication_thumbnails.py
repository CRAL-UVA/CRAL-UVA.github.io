#!/usr/bin/env python3
"""
Gives every paper on the publications page a thumbnail cropped from the
paper's own Figure 1: the figure a paper puts up front to show what it is
about. Each thumbnail is cut to the 4:3 shape of the page's thumbnail panel,
from the part of the figure that best fills it.

Reads the papers from stdin, as scripts/publication_entries.js prints them,
and writes images/publications/<name>.webp for each paper that has no
thumbnail yet. A paper that already has one, under any extension, is left
alone, so to use a different image, save it under the same name and it stays.

    node scripts/publication_entries.js | python3 scripts/publication_thumbnails.py

Options:
    --only TEXT   only papers whose name contains TEXT
    --figure N    crop figure N instead of figure 1
    --force       rebuild thumbnails that already exist
    --pdf PATH    use this PDF rather than looking one up; give it with
                  --only for a paper whose PDF is not online

A paper's PDF comes from its arXiv id, then its url field, then an arXiv
title search, then Semantic Scholar's open access copy. A paper with none of
those gets no thumbnail and the page shows it without one.

Needs PyMuPDF, Pillow, and NumPy:  pip install pymupdf pillow numpy
"""

import argparse
import difflib
import json
import re
import sys
import time
import urllib.error
import urllib.parse
import urllib.request
import xml.etree.ElementTree as ET
from pathlib import Path

import fitz  # PyMuPDF
import numpy as np
from PIL import Image, ImageChops

ROOT = Path(__file__).resolve().parent.parent
OUT_DIR = ROOT / "images" / "publications"

USER_AGENT = "Mozilla/5.0 (compatible; publication-thumbnails/1.0)"
MAX_PDF_BYTES = 80 * 1024 * 1024

THUMB_W, THUMB_H = 640, 480   # saved size: the 4:3 of the page's panel
# How fill_crop chooses the part of a figure to show; see its docstring.
ANALYSIS = 720         # px the figure is scored at: enough to see a caption
MIN_SCALE = 0.45       # the crop may zoom in to this share of the largest one
CUT_PENALTY = 1.0      # what an edge costs when it slices text or a diagram
PHOTO_CUT = 0.25       # an edge through a photo costs this share of that
CUT_REACH = 0.004      # ink this share of the figure's longer side away on
                       # both sides of an edge makes it a cut, not a gutter
WORD_REACH = 0.02      # for text, this share across, to span word spaces
LINE_REACH = 0.012     # and this share down, to span the space between lines
TEXT_GAIN = 25         # slicing this many times less than a full edge of text
                       # already costs a full cut: one clipped word is enough
MARGIN = 0.12          # white the crop may take in past the figure's edge,
                       # as a share of the figure's shorter side
MARGIN_PENALTY = 0.6   # what a crop made all of that white would cost
PHOTO_MARGIN = 10      # times that, for white beside a photo: it shows as a band
FIGURE_PAGES = 15      # pages to look through for the figure's caption
IMAGE_PAGES = 4        # pages to look through for a picture when there is none
CAPTION_GAP = 22       # pt of blank space allowed between parts of one figure
FIRST_GAP = 48         # and between a caption and the figure it belongs to
SMALL_TEXT = 0.92      # text at most this fraction of body size can be a label
SHORT_LINE = 0.3       # so can a line at most this fraction of the page wide
LABEL_MARGIN = 10      # pt from the drawing a label can sit and still be cropped in

# Seconds to leave between calls to each host, as each asks.
POLITE = {
    "export.arxiv.org": 3.1,
    "arxiv.org": 1.0,
    "api.semanticscholar.org": 1.2,
}

LABEL = re.compile(r"^\s*(fig(?:ure)?\.?|table)\s*\d", re.I)


def log(message):
    print(message, file=sys.stderr, flush=True)


# ------------------------------------------------------------------ network

_last_call = {}


def fetch(url, timeout=60):
    host = urllib.parse.urlparse(url).netloc
    wait = _last_call.get(host, 0) + POLITE.get(host, 0.5) - time.time()
    if wait > 0:
        time.sleep(wait)

    request = urllib.request.Request(url, headers={"User-Agent": USER_AGENT})
    for attempt in range(4):
        try:
            with urllib.request.urlopen(request, timeout=timeout) as response:
                _last_call[host] = time.time()
                return response.read(MAX_PDF_BYTES + 1)
        except urllib.error.HTTPError as err:
            _last_call[host] = time.time()
            if err.code in (429, 503) and attempt < 3:
                time.sleep(5 * 2 ** attempt)
                continue
            raise


def norm(title):
    return re.sub(r"[^a-z0-9]+", " ", (title or "").lower()).strip()


def same_title(a, b):
    a, b = norm(a), norm(b)
    if not a or not b:
        return False
    if a == b:
        return True
    shorter, longer = sorted((a, b), key=len)
    if len(shorter) >= 30 and longer.startswith(shorter):
        return True
    return difflib.SequenceMatcher(None, a, b).ratio() >= 0.9


def arxiv_pdf(arxiv_id):
    return "https://arxiv.org/pdf/" + arxiv_id


def arxiv_search(title):
    """The arXiv id of the paper with this title, or None."""
    words = norm(title).split()
    queries = ['ti:"%s"' % " ".join(words)]
    long_words = [w for w in words if len(w) > 3][:8]
    if long_words:
        queries.append(" AND ".join("ti:" + w for w in long_words))

    atom = "{http://www.w3.org/2005/Atom}"
    for query in queries:
        url = "https://export.arxiv.org/api/query?" + urllib.parse.urlencode(
            {"search_query": query, "max_results": 5})
        root = ET.fromstring(fetch(url))
        for entry in root.findall(atom + "entry"):
            if not same_title(entry.findtext(atom + "title"), title):
                continue
            found = re.search(r"/abs/(.+?)(v\d+)?$", entry.findtext(atom + "id") or "")
            if found:
                return found.group(1)
    return None


def semantic_scholar(paper):
    """PDF urls Semantic Scholar knows for this paper, arXiv first."""
    fields = "title,externalIds,openAccessPdf"
    if paper.get("doi"):
        url = ("https://api.semanticscholar.org/graph/v1/paper/DOI:" +
               urllib.parse.quote(paper["doi"]) + "?fields=" + fields)
    else:
        url = ("https://api.semanticscholar.org/graph/v1/paper/search/match?" +
               urllib.parse.urlencode({"query": paper["title"], "fields": fields}))
    try:
        data = json.loads(fetch(url))
    except urllib.error.HTTPError as err:
        if err.code == 404:
            return []
        raise

    record = (data.get("data") or [data])[0]
    if not same_title(record.get("title"), paper["title"]):
        return []

    urls = []
    arxiv_id = (record.get("externalIds") or {}).get("ArXiv")
    if arxiv_id:
        urls.append(arxiv_pdf(arxiv_id))
    open_pdf = (record.get("openAccessPdf") or {}).get("url")
    if open_pdf:
        urls.append(open_pdf)
    return urls


def pdf_urls(paper):
    """Where the paper's PDF might be, best guess first, looked up lazily."""
    if paper.get("arxiv"):
        yield arxiv_pdf(paper["arxiv"])

    url = paper.get("url") or ""
    if re.search(r"\.pdf($|\?)|arxiv\.org/(abs|pdf)/", url, re.I):
        yield re.sub(r"arxiv\.org/abs/", "arxiv.org/pdf/", url)

    # A lookup that fails moves on to the next one rather than ending the hunt.
    try:
        found = arxiv_search(paper["title"])
    except Exception as err:  # noqa: BLE001
        log("  arXiv search failed: %s" % err)
        found = None
    if found:
        yield arxiv_pdf(found)

    try:
        urls = semantic_scholar(paper)
    except Exception as err:  # noqa: BLE001
        log("  Semantic Scholar lookup failed: %s" % err)
        urls = []
    for url in urls:
        yield url


def download_pdf(url):
    data = fetch(url)
    if len(data) > MAX_PDF_BYTES or not data.startswith(b"%PDF"):
        return None
    return data


# ------------------------------------------------------------------ figures

def text_lines(page):
    """Each line of text on the page, with its block and font size."""
    lines = []
    for block in page.get_text("dict")["blocks"]:
        if block.get("type") != 0 or not block["lines"]:
            continue
        first = "".join(s["text"] for s in block["lines"][0]["spans"])
        long_block = len(block["lines"]) >= 3
        for line in block["lines"]:
            spans = [s for s in line["spans"] if s["text"].strip()]
            if not spans:
                continue
            lines.append({
                "text": "".join(s["text"] for s in line["spans"]).strip(),
                "rect": fitz.Rect(line["bbox"]),
                "block": fitz.Rect(block["bbox"]),
                "size": max(s["size"] for s in spans),
                "in_label": bool(LABEL.match(first)),
                "long_block": long_block,
            })
    return lines


def body_size(doc):
    """The font size most of the text in the first pages is set in."""
    counts = {}
    for page in list(doc)[:3]:
        for block in page.get_text("dict")["blocks"]:
            for line in block.get("lines", []):
                for span in line["spans"]:
                    size = round(span["size"], 1)
                    counts[size] = counts.get(size, 0) + len(span["text"])
    return max(counts, key=counts.get) if counts else 10.0


def paragraph_lines(page, lines):
    """Lines of running text: full width lines in a block of three or more."""
    width = page.rect.width
    return [l["rect"] for l in lines
            if l["long_block"] and l["rect"].width > width * SHORT_LINE]


def under_text(rect, paragraphs):
    """True when a drawing sits under running text. Nothing in a figure
    does: it is a shaded text box, or part of a figure clipped out of view,
    which the PDF still reports where it would have been."""
    for line in paragraphs:
        overlap = rect & line
        if overlap.width > 5 and overlap.height > line.height / 2:
            return True
    return False


def graphics(page):
    """Rectangles covered by images and drawn paths."""
    width, height = page.rect.width, page.rect.height
    rects = []
    for info in page.get_image_info():
        rect = fitz.Rect(info["bbox"]) & page.rect
        if rect.width > 3 and rect.height > 3:
            rects.append(rect)
    for drawing in page.get_drawings():
        r = drawing["rect"]
        rect = fitz.Rect(max(r.x0, 0), max(r.y0, 0),
                         min(r.x1, width), min(r.y1, height))
        if rect.width < 0.5 and rect.height < 0.5:
            continue
        if rect.width * rect.height > 0.85 * width * height:
            continue  # a page background
        rects.append(rect)
    return rects


def is_label(line, size, width):
    """Text that can belong to a figure: set smaller than the body or too
    short to be a line of it, and not much bigger than the body, as titles
    are."""
    if line["in_label"] or line["size"] > size * 1.15:
        return False
    return line["size"] <= size * SMALL_TEXT or line["rect"].width <= width * SHORT_LINE


def figure_above(page, caption, lines, size):
    """The figure sitting above a caption.

    Grows up from the caption through whatever drawing, picture, or label
    comes within CAPTION_GAP of it, so body text, an abstract, or another
    figure's caption ends the figure. The first step may be longer, as
    nothing but the figure sits between it and its caption. Only drawings
    and pictures can widen it into a neighbouring column. The crop is the
    drawn part plus its labels: those beside or under it, and those right
    above it, so front matter sitting just over a figure stays out."""
    width = page.rect.width
    mid = width / 2
    centre = (caption["block"].x0 + caption["block"].x1) / 2
    if abs(centre - mid) < 0.08 * width:
        span = [0, width]            # a full width figure
    elif centre < mid:
        span = [0, mid]              # left column
    else:
        span = [mid, width]          # right column

    caption_top = top = caption["block"].y0
    paragraphs = paragraph_lines(page, lines)
    pieces = [(r, True) for r in graphics(page)
              if r.y1 <= top + 2 and not under_text(r, paragraphs)]
    pieces += [(l["rect"], False) for l in lines
               if l["rect"].y1 <= top + 2 and is_label(l, size, width)]

    used = set()
    grew = True
    while grew:
        grew = False
        for i, (rect, drawn) in enumerate(pieces):
            if i in used:
                continue
            if rect.x1 <= span[0] + 1 or rect.x0 >= span[1] - 1:
                continue
            if rect.y1 < top - (CAPTION_GAP if used else FIRST_GAP):
                continue
            used.add(i)
            top = min(top, rect.y0)
            if drawn:
                span = [min(span[0], rect.x0), max(span[1], rect.x1)]
            grew = True

    drawn_parts = [pieces[i][0] for i in used if pieces[i][1]]
    if not drawn_parts:
        return None
    region = fitz.Rect(drawn_parts[0])
    for rect in drawn_parts[1:]:
        region |= rect
    # Labels beside or under the drawing, down to the caption, are part of
    # the figure. Above it, only a label right against it and no wider than
    # it is: a line of front matter can sit just as close.
    near = region + (-LABEL_MARGIN, -LABEL_MARGIN, LABEL_MARGIN, LABEL_MARGIN)
    drawn_top = region.y0
    for i in used:
        rect, drawn = pieces[i]
        if drawn:
            continue
        beside = rect.y0 >= drawn_top - 2
        against = (rect.intersects(near) and
                   rect.x0 >= near.x0 and rect.x1 <= near.x1)
        if beside or against:
            region |= rect

    # Stop short of the caption, which a figure's lines can run right up to,
    # leaving room for the padding the crop adds.
    region.y1 = min(region.y1, caption_top - 4)
    if region.height < 30 or region.width * region.height < 0.015 * width * page.rect.height:
        return None
    return region


def find_figure(doc, number):
    """(page, rect) of figure `number`, or None."""
    size = body_size(doc)
    caption = re.compile(
        r"^\s*fig(?:ure)?\.?\s*%d(?!\d)(?!\.\d)\s*(\S?)" % number, re.I)
    best = None
    for page_no in range(min(len(doc), FIGURE_PAGES)):
        page = doc[page_no]
        lines = text_lines(page)
        for line in lines:
            match = caption.match(line["text"])
            if not match:
                continue
            region = figure_above(page, line, lines, size)
            if region is None:
                continue
            # "Fig. 1:" is a caption; "Fig. 1 shows" is a sentence.
            score = 2 if match.group(1) in (":", ".", "|", "-", "–", "—", "") else 0
            if best is None or score > best[0]:
                best = (score, page, region)
        if best and best[0] == 2:
            break
    return (best[1], best[2]) if best else None


def largest_image(doc):
    """The biggest picture in the first pages, when no caption can be found."""
    best = None
    for page in list(doc)[:IMAGE_PAGES]:
        area = page.rect.width * page.rect.height
        for info in page.get_image_info():
            rect = fitz.Rect(info["bbox"]) & page.rect
            share = rect.width * rect.height / area
            if share > 0.06 and (best is None or share > best[0]):
                best = (share, page, rect)
    return (best[1], best[2]) if best else None


def crossings(ink, axis, reach):
    """Where a cut would go through the figure. Entry b along `axis` is 1 for
    each row (or column) in which ink sits within `reach` px on both sides of
    the cut before index b: a cut there splits a word, a line, or a picture,
    where a cut in a gutter between panels splits nothing. A reach past the
    space between words and between lines keeps a cut from taking half a
    title or a paragraph and calling it clean."""
    ink = np.moveaxis(ink, axis, -1).astype(np.int32)
    length = ink.shape[-1]
    running = np.concatenate([np.zeros(ink.shape[:-1] + (1,), np.int32),
                              np.cumsum(ink, axis=-1)], axis=-1)
    cut = np.arange(length + 1)
    before = running[..., cut] - running[..., np.maximum(cut - reach, 0)]
    after = running[..., np.minimum(cut + reach, length)] - running[..., cut]
    return np.moveaxis(((before > 0) & (after > 0)).astype(np.float32), -1, axis)


def summed(values, axes):
    """Running sums over `axes`, led by a row and column of zeros, so the sum
    over any run or rectangle is a difference of entries."""
    out = values.astype(np.float64)
    for axis in axes:
        out = np.cumsum(out, axis=axis)
    return np.pad(out, [(1, 0) if a in axes else (0, 0) for a in range(2)])


def around(values, r):
    """The mean of `values` over the square of radius r round each pixel."""
    t = summed(np.pad(values.astype(np.float32), r, mode="edge"), (0, 1))
    k = 2 * r + 1
    return (t[k:, k:] - t[:-k, k:] - t[k:, :-k] + t[:-k, :-k]) / k ** 2


def long_line(ink, axis, length, thick=3):
    """Ink that is part of a thin straight run along `axis` about `length`
    long, dashed or not: a rule or a box's side, where bold text, however
    full a row of it is, runs thicker than `thick` px."""
    run = summed(np.pad(ink, [(length, length) if a == axis else (0, 0) for a in range(2)]),
                 (axis,))
    total = (run[2 * length + 1:] - run[:-2 * length - 1]) if axis == 0 else \
            (run[:, 2 * length + 1:] - run[:, :-2 * length - 1])
    line = total > length
    across = 1 - axis
    beside = np.pad(line, [(thick, thick) if a == across else (0, 0) for a in range(2)])
    n = line.shape[across]
    above = beside[:n] if across == 0 else beside[:, :n]
    below = beside[2 * thick:] if across == 0 else beside[:, 2 * thick:]
    return ink & line & ~(above & below)


def fill_crop(image):
    """The 4:3 window of a figure that best fills the thumbnail panel.

    Tries every window from the largest that fits down to MIN_SCALE of it, at
    every position, and keeps the one with the best score:

    - plus the share it holds of what makes a figure worth looking at:
      colour first, then edges and line work, never white space;
    - minus CUT_PENALTY for each edge that slices text, a line, or a box.
      Thin strokes on a light ground are what text and diagrams are made of,
      and clipping even one word looks broken, so TEXT_GAIN makes a small
      slice cost nearly a full cut. An edge that runs between two words of
      a line, or between two lines of a caption, cuts it as surely. An edge
      through a photo costs only PHOTO_CUT of a cut, as a photo running off
      the frame looks natural;
    - minus MARGIN_PENALTY for the share of the window that is white margin
      past the figure's edge, PHOTO_MARGIN times that beside a photo, where
      white would show as a band. A little margin lets an edge reach a gutter.

    So a photo fills the panel edge to edge, cropped rather than letterboxed,
    and a diagram of separate panels is framed on whole panels with its edges
    in the gutters."""
    aspect = THUMB_W / THUMB_H
    width, height = image.size
    if abs(width / height - aspect) < 0.02:
        return image

    small = image.copy()
    small.thumbnail((ANALYSIS, ANALYSIS))
    w, h = small.size
    pixels = np.asarray(small, dtype=np.float32) / 255
    lum = pixels @ np.array([0.299, 0.587, 0.114], dtype=np.float32)
    chroma = pixels.max(axis=2) - pixels.min(axis=2)
    dy, dx = np.gradient(lum)
    edges = np.minimum(np.hypot(dx, dy) * 4, 1)
    ink = (lum < 0.92) | (chroma > 0.08)
    interest = chroma + 0.5 * edges + 0.2 * ink

    # Dark marks on a mostly light ground are text or diagram lines, however
    # bold. The rest of the ink, photos and pale fills, is safe to cut.
    r = max(4, round(0.015 * max(w, h)))
    stroke = (lum < 0.8) & (around(lum > 0.85, r) > 0.5)
    photo = ink & ~stroke

    # Room for a white margin round the figure. Margin beside a photo costs
    # more; what decides is what lies at the edge of the figure's ink, past
    # the few px of white the trim left round it.
    m = max(2, round(MARGIN * min(w, h)))
    worth = summed(np.pad(interest, m), (0, 1))
    total = worth[-1, -1] or 1.0
    white = 1 - np.pad(np.ones((h, w)), m)
    rows, cols = np.flatnonzero(ink.any(axis=1)), np.flatnonzero(ink.any(axis=0))
    top, bottom = (rows[0], rows[-1] + 1) if rows.size else (0, h)
    left, right = (cols[0], cols[-1] + 1) if cols.size else (0, w)
    beside_photo = np.pad(photo[top:bottom, left:right].astype(np.float32),
                          ((top + m, h - bottom + m), (left + m, w - right + m)), mode="edge")
    margin = summed(white * (1 + (PHOTO_MARGIN - 1) * beside_photo), (0, 1))

    # An edge through a line of text cuts it in a space between words too, and
    # one through a caption cuts it between its lines, so for text the cut
    # test looks further. Long rules are not text: boxed panels have them on
    # either side of the gutter an edge should go down.
    words = stroke & ~long_line(stroke, 0, max(8, round(0.08 * h))) \
                   & ~long_line(stroke, 1, max(8, round(0.08 * w)))
    stroke, photo, words = np.pad(stroke, m), np.pad(photo, m), np.pad(words, m)
    size = max(w, h)
    gap = max(2, round(CUT_REACH * size))
    cuts_x = [summed(np.maximum(crossings(stroke, 1, gap),
                                crossings(words, 1, max(gap, round(WORD_REACH * size)))), (0,)),
              summed(crossings(photo, 1, 2), (0,))]
    cuts_y = [summed(np.maximum(crossings(stroke, 0, gap),
                                crossings(words, 0, max(gap, round(LINE_REACH * size)))), (1,)),
              summed(crossings(photo, 0, 2), (1,))]
    canvas_w, canvas_h = w + 2 * m, h + 2 * m

    def edge_cost(text_share, photo_share):
        return np.minimum(1, text_share * TEXT_GAIN) + PHOTO_CUT * photo_share

    largest_w = min(canvas_w, round(canvas_h * aspect))
    best = None
    for scale in np.linspace(1.0, MIN_SCALE, 12):
        win_w = max(4, round(largest_w * scale))
        win_h = round(win_w / aspect)
        if win_h > canvas_h or win_h < 3:
            continue
        x0 = np.arange(canvas_w - win_w + 1)[None, :]
        y0 = np.arange(canvas_h - win_h + 1)[:, None]
        x1, y1 = x0 + win_w, y0 + win_h

        def box(t):
            return t[y1, x1] - t[y0, x1] - t[y1, x0] + t[y0, x0]

        def upright(t, x):
            return (t[y1, x] - t[y0, x]) / win_h

        def level(t, y):
            return (t[y, x1] - t[y, x0]) / win_w

        cost = (edge_cost(upright(cuts_x[0], x0), upright(cuts_x[1], x0)) +
                edge_cost(upright(cuts_x[0], x1), upright(cuts_x[1], x1)) +
                edge_cost(level(cuts_y[0], y0), level(cuts_y[1], y0)) +
                edge_cost(level(cuts_y[0], y1), level(cuts_y[1], y1)))
        score = (box(worth) / total - CUT_PENALTY * cost
                 - MARGIN_PENALTY * box(margin) / (win_w * win_h))
        at = np.unravel_index(np.argmax(score), score.shape)
        if best is None or score[at] > best[0]:
            best = (score[at], int(x0[0, at[1]]) - m, int(y0[at[0], 0]) - m, win_w)

    _, x0, y0, win_w = best
    factor = width / w
    crop_h = round(win_w * factor / aspect)
    crop_w = round(crop_h * aspect)
    left, top = round(x0 * factor), round(y0 * factor)
    if left >= 0 and top >= 0 and left + crop_w <= width and top + crop_h <= height:
        return image.crop((left, top, left + crop_w, top + crop_h))
    canvas = Image.new("RGB", (crop_w, crop_h), "white")
    canvas.paste(image, (-left, -top))
    return canvas


def save_thumbnail(page, rect, path):
    clip = fitz.Rect(rect.x0 - 3, rect.y0 - 3, rect.x1 + 3, rect.y1 + 3) & page.rect
    # Render big enough that even the smallest window fill_crop may pick
    # has the pixels the thumbnail is saved at.
    aspect = THUMB_W / THUMB_H
    largest_h = min(clip.height, clip.width / aspect)
    zoom = 1.1 * THUMB_H / (MIN_SCALE * largest_h)
    zoom = min(max(zoom, 1.5), 12, 6000 / max(clip.width, clip.height))
    pix = page.get_pixmap(matrix=fitz.Matrix(zoom, zoom), clip=clip, alpha=False)
    image = Image.frombytes("RGB", (pix.width, pix.height), pix.samples)

    # trim the white margin the crop leaves
    mask = ImageChops.difference(image, Image.new("RGB", image.size, "white"))
    box = mask.convert("L").point(lambda v: 255 if v > 16 else 0).getbbox()
    if box:
        pad = 6
        image = image.crop((max(box[0] - pad, 0), max(box[1] - pad, 0),
                            min(box[2] + pad, image.width), min(box[3] + pad, image.height)))

    image = fill_crop(image).resize((THUMB_W, THUMB_H), Image.LANCZOS)
    path.parent.mkdir(parents=True, exist_ok=True)
    image.save(path, "WEBP", quality=82, method=6)


def thumbnail_from(pdf_bytes, number, path):
    """Crops figure `number` out of the PDF into path. True when it did."""
    doc = fitz.open(stream=pdf_bytes, filetype="pdf")
    try:
        found = find_figure(doc, number) or (largest_image(doc) if number == 1 else None)
        if not found:
            return False
        save_thumbnail(found[0], found[1], path)
        return True
    finally:
        doc.close()


# ------------------------------------------------------------------ main

def existing(name):
    return [p for p in OUT_DIR.glob(name + ".*")] if OUT_DIR.exists() else []


def build(paper, args):
    name = paper["name"]
    path = OUT_DIR / (name + ".webp")
    old = existing(name)
    if old and not args.force:
        return "kept"

    tried = []
    for source in ([args.pdf] if args.pdf else pdf_urls(paper)):
        try:
            data = Path(source).read_bytes() if args.pdf else download_pdf(source)
            if not data:
                tried.append("%s (not a PDF)" % source)
                continue
            if thumbnail_from(data, args.figure, path):
                for stale in old:
                    if stale != path:
                        stale.unlink()
                return "made from " + source
            tried.append("%s (no figure %d found)" % (source, args.figure))
        except Exception as err:  # noqa: BLE001 - one bad source should not end the hunt
            tried.append("%s (%s)" % (source, err))

    return "missed: " + ("; ".join(tried) if tried else "no PDF found")


def main():
    parser = argparse.ArgumentParser(description=__doc__.split("\n\n")[0])
    parser.add_argument("--only", default="")
    parser.add_argument("--figure", type=int, default=1)
    parser.add_argument("--force", action="store_true")
    parser.add_argument("--pdf")
    args = parser.parse_args()

    papers = [p for p in json.load(sys.stdin) if args.only in p["name"]]
    if args.pdf and len(papers) != 1:
        sys.exit("--pdf needs --only to pick out exactly one paper")

    seen = set()
    made = missed = 0
    for paper in papers:
        if paper["name"] in seen:
            continue
        seen.add(paper["name"])
        try:
            result = build(paper, args)
        except Exception as err:  # noqa: BLE001 - report and carry on
            result = "missed: %s" % err
        if result != "kept":
            log("%s: %s" % (paper["name"], result))
        made += result.startswith("made")
        missed += result.startswith("missed")

    log("%d made, %d missed, %d already had one" % (made, missed, len(seen) - made - missed))


if __name__ == "__main__":
    main()
