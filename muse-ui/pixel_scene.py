"""Small raster scene for the Coco kiosk. No external images or animation files."""
import math

import cairo

WIDTH, HEIGHT = 96, 72
LOGO = {
    "C": ("01110", "11011", "11000", "11000", "11000", "11011", "01110"),
    "O": ("01110", "11011", "11011", "11011", "11011", "11011", "01110"),
}


def color(cr, value):
    cr.set_source_rgb(*(int(value[i:i + 2], 16) / 255 for i in (0, 2, 4)))


def rect(cr, x, y, w, h, fill):
    color(cr, fill)
    cr.rectangle(x, y, w, h)
    cr.fill()


def poly(cr, points, fill):
    color(cr, fill)
    cr.move_to(*points[0])
    for point in points[1:]:
        cr.line_to(*point)
    cr.close_path()
    cr.fill()


def oval(cr, x, y, rx, ry, fill):
    cr.save()
    cr.translate(x, y)
    cr.scale(rx, ry)
    color(cr, fill)
    cr.arc(0, 0, 1, 0, math.tau)
    cr.fill()
    cr.restore()


def wordmark(cr):
    for layer, shade in ((1, "a34d55"), (0, "ffbf82")):
        for i, letter in enumerate("COCO"):
            for y, line in enumerate(LOGO[letter]):
                for x, dot in enumerate(line):
                    if dot == "1":
                        rect(cr, 24+i*13+x*2, 2+y*2+layer, 2, 2, shade)


def render(state, frame, connected=None):
    surface = cairo.ImageSurface(cairo.FORMAT_ARGB32, WIDTH, HEIGHT)
    cr = cairo.Context(surface)
    cr.set_antialias(cairo.ANTIALIAS_NONE)
    wordmark(cr)
    dot = {None: "8490a3", True: "88dfac", False: "f28c96"}[connected]
    rect(cr, 76, 8, 1, 3, dot)
    rect(cr, 75, 9, 3, 1, dot)

    # Recessed night window and deliberately stepped highlights.
    poly(cr, [(17,69),(17,36),(22,28),(32,24),(64,24),(74,28),(79,36),(79,69)], "263148")
    poly(cr, [(20,66),(20,37),(25,30),(33,27),(63,27),(71,30),(76,37),(76,66)], "151c2a")
    rect(cr, 20, 39, 2, 26, "58b6c4")
    rect(cr, 74, 39, 2, 26, "c676ac")
    rect(cr, 23, 35, 1, 21, "315063")
    rect(cr, 72, 35, 1, 21, "583c60")
    for i, (x, y) in enumerate(((30,35),(35,30),(66,36),(68,45),(28,49),(62,31))):
        rect(cr, x, y, 1, 1, "a9c9c4" if (frame // 3 + i) % 5 == 0 else "4c5870")
    rect(cr, 12, 67, 72, 4, "593f4f")
    rect(cr, 13, 67, 70, 1, "a07774")
    rect(cr, 16, 71, 32, 1, "4d9daa")
    rect(cr, 48, 71, 32, 1, "a96197")

    cr.save()
    bob = 1 if state in ("listening", "speaking") and frame % 6 in (2, 3) else 0
    cr.translate(0, bob)
    # Coco, an original lilac woodland companion with a fern and orange scarf.
    outline = "222435"
    fur = "817b95"
    light = "aca4b1"
    dark = "625e79"
    poly(cr, [(25,61),(25,52),(30,43),(33,39),(30,29),(31,24),(35,24),(41,33),
              (55,33),(61,24),(65,24),(66,29),(63,39),(65,43),(70,52),(71,61),
              (67,67),(30,67)], outline)
    poly(cr, [(28,60),(29,51),(34,43),(37,40),(33,28),(33,26),(35,27),(40,36),
              (56,36),(62,27),(64,26),(63,35),(60,40),(64,44),(68,53),(68,61),
              (64,65),(32,65)], fur)
    poly(cr, [(34,28),(38,36),(37,38),(35,34)], "d29baa")
    poly(cr, [(62,29),(58,36),(59,38),(61,34)], "d29baa")
    poly(cr, [(28,54),(31,46),(35,43),(34,48),(31,56),(32,63),(29,61)], light)
    poly(cr, [(65,47),(68,55),(68,61),(65,64),(62,64),(65,58)], dark)
    oval(cr, 48, 57, 15, 8, "ebd6b6")
    oval(cr, 34, 63, 5, 4, outline)
    oval(cr, 62, 63, 5, 4, outline)
    oval(cr, 34, 63, 3, 2, "9589a1")
    oval(cr, 62, 63, 3, 2, "9589a1")
    if frame % 24 == 23:
        rect(cr, 36, 43, 7, 1, outline)
        rect(cr, 53, 43, 7, 1, outline)
    else:
        for x in (39, 57):
            oval(cr, x, 42, 4, 4, "f9e9d9")
            oval(cr, x + (1 if state == "listening" else 0), 43, 2, 2, outline)
            rect(cr, x, 41, 1, 1, "f9e9d9")
    rect(cr, 46, 44, 4, 2, outline)
    rect(cr, 33, 46, 5, 2, "de999c")
    rect(cr, 58, 46, 5, 2, "de999c")
    if state == "speaking" and frame % 4 in (1, 2):
        oval(cr, 48, 48, 3, 2, outline)
        rect(cr, 47, 49, 2, 1, "e899a2")
    else:
        poly(cr, [(44,47),(47,48),(49,48),(52,47),(51,49),(45,49)], outline)
    poly(cr, [(37,49),(47,51),(58,49),(59,52),(51,54),(41,53)], "ec9f74")

    if state == "reading":
        poly(cr, [(37,54),(43,53),(48,55),(53,53),(59,54),(58,63),(48,65),(38,63)], "62394e")
        poly(cr, [(38,54),(43,54),(48,56),(53,54),(58,54),(57,60),(48,63),(39,60)], "f4dca8")
        rect(cr, 48, 56, 1, 7, "ae795d")
        if frame % 6 in (2, 3):
            poly(cr, [(48,56),(53,51),(56,51),(54,55)], "fff1d2")
    else:
        rect(cr, 44, 57, 3, 1, "ab927c")
        rect(cr, 50, 57, 3, 1, "ab927c")
        rect(cr, 47, 60, 3, 1, "ab927c")
    poly(cr, [(43,31),(43,28),(48,25),(53,24),(51,28),(47,31)], "486f61")
    poly(cr, [(44,30),(47,27),(51,25),(50,28),(47,30)], "93b583")
    rect(cr, 51, 23, 2, 2, "7c965f")
    cr.restore()

    if state == "chatting":
        rect(cr, 74, 29, 14, 8, "27384c")
        rect(cr, 76, 37, 3, 2, "27384c")
        for i in range(3):
            rect(cr, 77 + i*3, 33, 1, 1, "a0ddcf" if (frame // 2) % 3 == i else "63829b")
    if state in ("listening", "speaking"):
        ink = "f0a1c8" if state == "speaking" else "85d0cf"
        for i in range(3):
            n = (frame + i) % 3 + 1
            rect(cr, 81 + 2*i, 49 - n, 1, n * 2, ink)
    return surface
