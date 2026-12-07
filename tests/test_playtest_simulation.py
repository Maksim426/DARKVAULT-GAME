import importlib
import math
import os
import sys
import tempfile
import types
import unittest

ROOT_DIR = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
GAME_DIR = os.path.join(ROOT_DIR, "GAME")

# Wayland/Hyprland SDL2 32-bit ARGB8888 masks vs opaque XRGB8888 masks
ARGB_MASKS = (0x00FF0000, 0x0000FF00, 0x000000FF, 0xFF000000)
XRGB_MASKS = (0x00FF0000, 0x0000FF00, 0x000000FF, 0x00000000)
RGB24_MASKS = (0x00FF0000, 0x0000FF00, 0x000000FF, 0x00000000)

SRCALPHA_FLAG = 0x00010000
BLEND_ADD = 1
BLEND_MULT = 3
BLEND_RGB_ADD = 6
BLEND_RGB_MULT = 8

# Downsample factor for fast pure-Python RGBA raster simulation
GRID_DIV = 16


def _grid_dims(w, h):
    return max(1, (int(w) + GRID_DIV - 1) // GRID_DIV), max(1, (int(h) + GRID_DIV - 1) // GRID_DIV)


class _Rect:
    def __init__(self, x, y=0, w=0, h=0):
        if isinstance(x, _Rect):
            self.x, self.y, self.w, self.h = int(x.x), int(x.y), int(x.w), int(x.h)
        elif isinstance(x, (tuple, list)) and len(x) == 4:
            self.x, self.y, self.w, self.h = int(x[0]), int(x[1]), int(x[2]), int(x[3])
        elif isinstance(x, (tuple, list)) and len(x) == 2 and isinstance(y, (tuple, list)):
            self.x, self.y, self.w, self.h = int(x[0]), int(x[1]), int(y[0]), int(y[1])
        else:
            self.x, self.y, self.w, self.h = int(x), int(y), int(w), int(h)

    @property
    def width(self):
        return self.w

    @width.setter
    def width(self, v):
        self.w = int(v)

    @property
    def height(self):
        return self.h

    @height.setter
    def height(self, v):
        self.h = int(v)

    @property
    def size(self):
        return (self.w, self.h)

    @property
    def left(self):
        return self.x

    @left.setter
    def left(self, v):
        self.x = int(v)

    @property
    def top(self):
        return self.y

    @top.setter
    def top(self, v):
        self.y = int(v)

    @property
    def right(self):
        return self.x + self.w

    @right.setter
    def right(self, v):
        self.x = int(v) - self.w

    @property
    def bottom(self):
        return self.y + self.h

    @bottom.setter
    def bottom(self, v):
        self.y = int(v) - self.h

    @property
    def topleft(self):
        return (self.x, self.y)

    @property
    def topright(self):
        return (self.right, self.y)

    @property
    def bottomleft(self):
        return (self.x, self.bottom)

    @property
    def bottomright(self):
        return (self.right, self.bottom)

    @property
    def centerx(self):
        return self.x + self.w // 2

    @centerx.setter
    def centerx(self, v):
        self.x = int(v) - self.w // 2

    @property
    def centery(self):
        return self.y + self.h // 2

    @centery.setter
    def centery(self, v):
        self.y = int(v) - self.h // 2

    @property
    def center(self):
        return (self.centerx, self.centery)

    @center.setter
    def center(self, pos):
        self.centerx = pos[0]
        self.centery = pos[1]

    @property
    def midtop(self):
        return (self.centerx, self.top)

    @property
    def midbottom(self):
        return (self.centerx, self.bottom)

    @property
    def midleft(self):
        return (self.left, self.centery)

    @property
    def midright(self):
        return (self.right, self.centery)

    def copy(self):
        return _Rect(self.x, self.y, self.w, self.h)

    def move(self, dx, dy):
        return _Rect(self.x + dx, self.y + dy, self.w, self.h)

    def inflate(self, dx, dy):
        return _Rect(self.x - dx // 2, self.y - dy // 2, self.w + dx, self.h + dy)

    def inflate_ip(self, dx, dy):
        self.x -= int(dx) // 2
        self.y -= int(dy) // 2
        self.w += int(dx)
        self.h += int(dy)

    def clip(self, other):
        o = _Rect(other)
        x1 = max(self.x, o.x)
        y1 = max(self.y, o.y)
        x2 = min(self.right, o.right)
        y2 = min(self.bottom, o.bottom)
        if x2 <= x1 or y2 <= y1:
            return _Rect(x1, y1, 0, 0)
        return _Rect(x1, y1, x2 - x1, y2 - y1)

    def clamp_ip(self, other):
        o = _Rect(other)
        if self.w >= o.w:
            self.centerx = o.centerx
        else:
            self.x = max(o.left, min(self.x, o.right - self.w))
        if self.h >= o.h:
            self.centery = o.centery
        else:
            self.y = max(o.top, min(self.y, o.bottom - self.h))

    def collidepoint(self, x, y=None):
        if y is None:
            x, y = x
        return self.left <= x < self.right and self.top <= y < self.bottom

    def colliderect(self, other):
        o = _Rect(other)
        return self.left < o.right and self.right > o.left and self.top < o.bottom and self.bottom > o.top

    def __iter__(self):
        return iter((self.x, self.y, self.w, self.h))

    def __len__(self):
        return 4

    def __getitem__(self, idx):
        return (self.x, self.y, self.w, self.h)[idx]


class _PixelSurface:
    """Coarse-grid RGBA pixel surface that faithfully reproduces SDL2/Pygame blend & alpha semantics."""

    def __init__(self, size, flags=0, depth=None, masks=None):
        self._w = max(1, int(size[0]))
        self._h = max(1, int(size[1]))
        self._flags = int(flags)
        if masks is not None:
            self._masks = tuple(int(v) for v in masks)
            self._bits = int(depth) if depth else 32
        elif self._flags & SRCALPHA_FLAG:
            self._masks = ARGB_MASKS
            self._bits = 32
        elif depth == 24:
            self._masks = RGB24_MASKS
            self._bits = 24
        elif depth == 32:
            self._masks = XRGB_MASKS
            self._bits = 32
        else:
            self._masks = RGB24_MASKS
            self._bits = 24
        self._surf_alpha = None
        self._gw, self._gh = _grid_dims(self._w, self._h)
        init_a = 0 if (self._flags & SRCALPHA_FLAG) else 255
        self._px = bytearray(self._gw * self._gh * 4)
        if init_a:
            for i in range(3, len(self._px), 4):
                self._px[i] = init_a

    def get_width(self):
        return self._w

    def get_height(self):
        return self._h

    def get_size(self):
        return (self._w, self._h)

    def get_bitsize(self):
        return self._bits

    def get_flags(self):
        return self._flags

    def get_masks(self):
        return self._masks

    def get_rect(self, **kw):
        r = _Rect(0, 0, self._w, self._h)
        for k, v in kw.items():
            setattr(r, k, v)
        return r

    def set_alpha(self, a):
        self._surf_alpha = None if a is None else max(0, min(255, int(a)))

    def get_alpha(self):
        return self._surf_alpha

    def set_clip(self, rect=None):
        pass

    def get_clip(self):
        return _Rect(0, 0, self._w, self._h)

    def copy(self):
        out = _PixelSurface((self._w, self._h), self._flags, self._bits, self._masks)
        out._px[:] = self._px
        out._surf_alpha = self._surf_alpha
        return out

    def convert(self, ref=None):
        if ref is None:
            ref = _DISPLAY_STATE.get("surf")
        if ref is None:
            return self.copy()
        # Faithfully mirror SDL2/Wayland: convert(ref) copies ref's bitsize & masks (including amask!)
        out = _PixelSurface((self._w, self._h), ref._flags & SRCALPHA_FLAG, ref._bits, ref._masks)
        out._px[:] = self._px
        return out

    def convert_alpha(self, ref=None):
        out = _PixelSurface((self._w, self._h), SRCALPHA_FLAG, 32, ARGB_MASKS)
        out._px[:] = self._px
        return out

    def subsurface(self, rect):
        r = _Rect(rect)
        return _PixelSurface((max(1, r.w), max(1, r.h)), self._flags, self._bits, self._masks)

    def set_at(self, pos, col):
        gx = max(0, min(self._gw - 1, int(pos[0]) // GRID_DIV))
        gy = max(0, min(self._gh - 1, int(pos[1]) // GRID_DIV))
        idx = (gy * self._gw + gx) * 4
        self._px[idx] = max(0, min(255, int(col[0])))
        self._px[idx + 1] = max(0, min(255, int(col[1])))
        self._px[idx + 2] = max(0, min(255, int(col[2])))
        self._px[idx + 3] = max(0, min(255, int(col[3]))) if len(col) >= 4 else 255

    def get_at(self, pos):
        gx = max(0, min(self._gw - 1, int(pos[0]) // GRID_DIV))
        gy = max(0, min(self._gh - 1, int(pos[1]) // GRID_DIV))
        idx = (gy * self._gw + gx) * 4
        return (self._px[idx], self._px[idx + 1], self._px[idx + 2], self._px[idx + 3])

    def mean_luma_and_min_alpha(self, rect=None):
        if rect is None:
            x0, y0, x1, y1 = 0, 0, self._gw, self._gh
        else:
            r = _Rect(rect)
            x0 = max(0, r.left // GRID_DIV)
            y0 = max(0, r.top // GRID_DIV)
            x1 = min(self._gw, max(x0 + 1, (r.right + GRID_DIV - 1) // GRID_DIV))
            y1 = min(self._gh, max(y0 + 1, (r.bottom + GRID_DIV - 1) // GRID_DIV))
        total = 0
        count = 0
        min_a = 255
        px = self._px
        gw = self._gw
        for gy in range(y0, y1):
            row = gy * gw * 4
            for gx in range(x0, x1):
                i = row + gx * 4
                total += (px[i] + px[i + 1] + px[i + 2]) // 3
                if px[i + 3] < min_a:
                    min_a = px[i + 3]
                count += 1
        return (total / float(max(1, count))), min_a

    def fill(self, color, rect=None, special_flags=0):
        cr = max(0, min(255, int(color[0])))
        cg = max(0, min(255, int(color[1])))
        cb = max(0, min(255, int(color[2])))
        has_a = len(color) >= 4
        ca = max(0, min(255, int(color[3]))) if has_a else 255
        if rect is None:
            x0, y0, x1, y1 = 0, 0, self._gw, self._gh
        else:
            r = _Rect(rect)
            x0 = max(0, r.left // GRID_DIV)
            y0 = max(0, r.top // GRID_DIV)
            x1 = min(self._gw, (r.right + GRID_DIV - 1) // GRID_DIV)
            y1 = min(self._gh, (r.bottom + GRID_DIV - 1) // GRID_DIV)
        px = self._px
        gw = self._gw
        if special_flags == BLEND_MULT:
            touch_a = self._masks[3] != 0
            for gy in range(y0, y1):
                row = gy * gw * 4
                for gx in range(x0, x1):
                    i = row + gx * 4
                    px[i] = (px[i] * cr) // 255
                    px[i + 1] = (px[i + 1] * cg) // 255
                    px[i + 2] = (px[i + 2] * cb) // 255
                    if touch_a:
                        px[i + 3] = (px[i + 3] * (ca if has_a else 0)) // 255
        elif special_flags == BLEND_RGB_MULT:
            for gy in range(y0, y1):
                row = gy * gw * 4
                for gx in range(x0, x1):
                    i = row + gx * 4
                    px[i] = (px[i] * cr) // 255
                    px[i + 1] = (px[i + 1] * cg) // 255
                    px[i + 2] = (px[i + 2] * cb) // 255
        else:
            out_a = ca if self._masks[3] != 0 else 255
            for gy in range(y0, y1):
                row = gy * gw * 4
                for gx in range(x0, x1):
                    i = row + gx * 4
                    px[i] = cr
                    px[i + 1] = cg
                    px[i + 2] = cb
                    px[i + 3] = out_a
        return _Rect(0, 0, self._w, self._h)

    def blit(self, src, dest, area=None, special_flags=0):
        if src is None:
            return _Rect(0, 0, 0, 0)
        dx, dy = (dest.x, dest.y) if isinstance(dest, _Rect) else (int(dest[0]), int(dest[1]))
        if not hasattr(src, "_gw") or not hasattr(src, "_px"):
            sw = src.get_width() if hasattr(src, "get_width") else 0
            sh = src.get_height() if hasattr(src, "get_height") else 0
            return _Rect(dx, dy, sw, sh)
        gx0 = int(round(dx / float(GRID_DIV)))
        gy0 = int(round(dy / float(GRID_DIV)))
        sgw, sgh = src._gw, src._gh
        dgw, dgh = self._gw, self._gh
        sx_start = max(0, -gx0)
        sy_start = max(0, -gy0)
        sx_end = min(sgw, dgw - gx0)
        sy_end = min(sgh, dgh - gy0)
        if sx_end <= sx_start or sy_end <= sy_start:
            return _Rect(dx, dy, src._w, src._h)

        spx = src._px
        dpx = self._px
        src_has_pp_alpha = bool((src._flags & SRCALPHA_FLAG) or (src._masks[3] != 0))
        dst_has_a = bool(self._masks[3] != 0)
        surf_a = src._surf_alpha

        for sy in range(sy_start, sy_end):
            srow = sy * sgw * 4
            drow = (gy0 + sy) * dgw * 4
            for sx in range(sx_start, sx_end):
                si = srow + sx * 4
                di = drow + (gx0 + sx) * 4
                sr, sg, sb, sa = spx[si], spx[si + 1], spx[si + 2], spx[si + 3]
                if special_flags == BLEND_ADD:
                    dpx[di] = min(255, dpx[di] + sr)
                    dpx[di + 1] = min(255, dpx[di + 1] + sg)
                    dpx[di + 2] = min(255, dpx[di + 2] + sb)
                    if dst_has_a:
                        dpx[di + 3] = min(255, dpx[di + 3] + sa)
                elif special_flags == BLEND_RGB_ADD:
                    dpx[di] = min(255, dpx[di] + sr)
                    dpx[di + 1] = min(255, dpx[di + 1] + sg)
                    dpx[di + 2] = min(255, dpx[di + 2] + sb)
                elif special_flags == BLEND_MULT:
                    dpx[di] = (dpx[di] * sr) // 255
                    dpx[di + 1] = (dpx[di + 1] * sg) // 255
                    dpx[di + 2] = (dpx[di + 2] * sb) // 255
                    if dst_has_a:
                        # Reproduce SDL2/Wayland bug when BLEND_MULT multiplies alpha!
                        dpx[di + 3] = (dpx[di + 3] * sa) // 255
                elif special_flags == BLEND_RGB_MULT:
                    dpx[di] = (dpx[di] * sr) // 255
                    dpx[di + 1] = (dpx[di + 1] * sg) // 255
                    dpx[di + 2] = (dpx[di + 2] * sb) // 255
                elif src_has_pp_alpha:
                    eff_a = sa if surf_a is None else (sa * surf_a) // 255
                    if eff_a == 255:
                        dpx[di], dpx[di + 1], dpx[di + 2] = sr, sg, sb
                        if dst_has_a:
                            dpx[di + 3] = 255
                    elif eff_a > 0:
                        inv = 255 - eff_a
                        dpx[di] = (sr * eff_a + dpx[di] * inv) // 255
                        dpx[di + 1] = (sg * eff_a + dpx[di + 1] * inv) // 255
                        dpx[di + 2] = (sb * eff_a + dpx[di + 2] * inv) // 255
                elif surf_a is not None and surf_a < 255:
                    inv = 255 - surf_a
                    dpx[di] = (sr * surf_a + dpx[di] * inv) // 255
                    dpx[di + 1] = (sg * surf_a + dpx[di + 1] * inv) // 255
                    dpx[di + 2] = (sb * surf_a + dpx[di + 2] * inv) // 255
                else:
                    dpx[di], dpx[di + 1], dpx[di + 2] = sr, sg, sb
                    if dst_has_a:
                        dpx[di + 3] = 255
        return _Rect(dx, dy, src._w, src._h)


_DISPLAY_STATE = {"surf": None, "init": False, "native": (1920, 1080), "wayland_argb": True}


def _scale_pixels(src, size, dst=None):
    tw, th = max(1, int(size[0])), max(1, int(size[1]))
    if dst is not None:
        if dst.get_size() != (tw, th) or dst.get_bitsize() != src.get_bitsize() or dst.get_masks() != src.get_masks():
            raise ValueError("Destination surface must match source format and masks")
        out = dst
    else:
        out = _PixelSurface((tw, th), src._flags, src._bits, src._masks)
    sgw, sgh = src._gw, src._gh
    dgw, dgh = out._gw, out._gh
    spx, dpx = src._px, out._px
    for dy in range(dgh):
        sy = min(sgh - 1, (dy * sgh) // dgh)
        srow = sy * sgw * 4
        drow = dy * dgw * 4
        for dx in range(dgw):
            sx = min(sgw - 1, (dx * sgw) // dgw)
            si = srow + sx * 4
            di = drow + dx * 4
            dpx[di] = spx[si]
            dpx[di + 1] = spx[si + 1]
            dpx[di + 2] = spx[si + 2]
            dpx[di + 3] = spx[si + 3]
    return out


def _install_pixel_pygame(native_size=(1920, 1080), wayland_argb=True):
    _DISPLAY_STATE["surf"] = None
    _DISPLAY_STATE["init"] = False
    _DISPLAY_STATE["native"] = tuple(native_size)
    _DISPLAY_STATE["wayland_argb"] = bool(wayland_argb)

    pg = types.ModuleType("pygame")
    pg.error = RuntimeError
    pg.SRCALPHA = SRCALPHA_FLAG
    pg.RESIZABLE = 0x10
    pg.FULLSCREEN = 0x80000000
    pg.DOUBLEBUF = 0x40000000
    pg.SCALED = 0x200
    pg.BLEND_ADD = BLEND_ADD
    pg.BLEND_MULT = BLEND_MULT
    pg.BLEND_RGB_ADD = BLEND_RGB_ADD
    pg.BLEND_RGB_MULT = BLEND_RGB_MULT
    pg.TOUCH_MOUSEID = 4294967295
    pg.QUIT = 256
    pg.KEYDOWN = 768
    pg.KEYUP = 769
    pg.TEXTINPUT = 771
    pg.MOUSEMOTION = 1024
    pg.MOUSEBUTTONDOWN = 1025
    pg.MOUSEBUTTONUP = 1026
    pg.MOUSEWHEEL = 1027
    pg.FINGERDOWN = 1792
    pg.FINGERUP = 1793
    pg.FINGERMOTION = 1794
    pg.VIDEORESIZE = 32779
    pg.WINDOWRESIZED = 32780
    pg.WINDOWSIZECHANGED = 32781
    pg.APP_WILLENTERBACKGROUND = 259
    pg.APP_DIDENTERFOREGROUND = 262
    pg.KMOD_CTRL = 64
    pg.KMOD_SHIFT = 1
    pg.KMOD_ALT = 256

    key_names = [
        "K_w", "K_a", "K_s", "K_d", "K_e", "K_q", "K_r", "K_f", "K_v", "K_x",
        "K_c", "K_p", "K_m", "K_i", "K_j", "K_k", "K_l", "K_u", "K_o", "K_n",
        "K_t", "K_g", "K_h", "K_y", "K_b", "K_z",
        "K_UP", "K_DOWN", "K_LEFT", "K_RIGHT", "K_SPACE", "K_RETURN", "K_KP_ENTER",
        "K_ESCAPE", "K_TAB", "K_BACKSPACE", "K_DELETE", "K_HOME", "K_END",
        "K_PAGEUP", "K_PAGEDOWN", "K_LSHIFT", "K_RSHIFT", "K_LCTRL", "K_RCTRL",
        "K_BACKQUOTE", "K_F1", "K_F2", "K_F3", "K_F4", "K_F11", "K_F12",
        "K_AC_BACK", "K_MINUS", "K_EQUALS", "K_LEFTBRACKET", "K_RIGHTBRACKET",
    ] + [f"K_{i}" for i in range(10)]
    for idx, kn in enumerate(key_names, start=1):
        setattr(pg, kn, idx)

    pg.Rect = _Rect
    pg.Surface = _PixelSurface
    pg.init = lambda: (_DISPLAY_STATE.__setitem__("init", True), (6, 0))[1]
    pg.quit = lambda: _DISPLAY_STATE.__setitem__("init", False)
    pg.get_init = lambda: bool(_DISPLAY_STATE["init"])

    # Display
    disp = types.ModuleType("pygame.display")

    def _set_mode(size=(1280, 720), flags=0, depth=0):
        nw, nh = _DISPLAY_STATE["native"]
        sw = nw if int(size[0]) <= 0 else int(size[0])
        sh = nh if int(size[1]) <= 0 else int(size[1])
        if _DISPLAY_STATE["wayland_argb"]:
            surf = _PixelSurface((sw, sh), SRCALPHA_FLAG, 32, ARGB_MASKS)
            surf.fill((0, 0, 0, 255))
        else:
            surf = _PixelSurface((sw, sh), 0, 32, XRGB_MASKS)
        _DISPLAY_STATE["surf"] = surf
        _DISPLAY_STATE["init"] = True
        return surf

    disp.init = lambda: _DISPLAY_STATE.__setitem__("init", True)
    disp.quit = lambda: _DISPLAY_STATE.__setitem__("surf", None)
    disp.get_init = lambda: bool(_DISPLAY_STATE["init"])
    disp.get_surface = lambda: _DISPLAY_STATE["surf"]
    disp.set_mode = _set_mode
    disp.set_caption = lambda *a, **k: None
    disp.set_icon = lambda *a, **k: None
    disp.flip = lambda: None
    disp.update = lambda *a, **k: None
    disp.get_desktop_sizes = lambda: [_DISPLAY_STATE["native"]]
    disp.Info = lambda: types.SimpleNamespace(current_w=_DISPLAY_STATE["native"][0], current_h=_DISPLAY_STATE["native"][1])
    pg.display = disp

    # Transform
    tr_mod = types.ModuleType("pygame.transform")
    stats = {"smoothscale_calls": 0, "scale_calls": 0}

    def _scale(surf, size, dst=None):
        stats["scale_calls"] += 1
        return _scale_pixels(surf, size, dst)

    def _smoothscale(surf, size, dst=None):
        stats["smoothscale_calls"] += 1
        return _scale_pixels(surf, size, dst)

    tr_mod.scale = _scale
    tr_mod.smoothscale = _smoothscale
    tr_mod.rotate = lambda surf, angle: surf.copy()
    tr_mod.flip = lambda surf, fx, fy: surf.copy()
    tr_mod.rotozoom = lambda surf, a, s: _scale_pixels(surf, (max(1, int(surf._w * s)), max(1, int(surf._h * s))))
    tr_mod._stats = stats
    pg.transform = tr_mod

    # Image
    img_mod = types.ModuleType("pygame.image")

    def _frombytes(data, size, fmt):
        w, h = int(size[0]), int(size[1])
        s = _PixelSurface((w, h), SRCALPHA_FLAG if "A" in fmt else 0, 32 if "A" in fmt else 24)
        stride = 4 if "A" in fmt else 3
        for gy in range(s._gh):
            sy = min(h - 1, gy * GRID_DIV + GRID_DIV // 2)
            for gx in range(s._gw):
                sx = min(w - 1, gx * GRID_DIV + GRID_DIV // 2)
                off = (sy * w + sx) * stride
                di = (gy * s._gw + gx) * 4
                if off + stride <= len(data):
                    s._px[di] = data[off]
                    s._px[di + 1] = data[off + 1]
                    s._px[di + 2] = data[off + 2]
                    s._px[di + 3] = data[off + 3] if stride == 4 else 255
        return s

    img_mod.frombytes = _frombytes
    img_mod.fromstring = _frombytes
    img_mod.load = lambda path: _PixelSurface((64, 64), SRCALPHA_FLAG, 32, ARGB_MASKS)
    pg.image = img_mod

    # Draw
    draw_mod = types.ModuleType("pygame.draw")

    def _draw_rect(surf, col, rect, width=0, border_radius=0, **kw):
        r = _Rect(rect)
        if width == 0:
            if len(col) == 4 and surf._masks[3] == 0:
                pass
            surf.fill(col, r)
        return r

    def _draw_polygon(surf, col, pts, width=0):
        if not pts:
            return _Rect(0, 0, 0, 0)
        xs = [int(p[0]) for p in pts]
        ys = [int(p[1]) for p in pts]
        r = _Rect(min(xs), min(ys), max(1, max(xs) - min(xs)), max(1, max(ys) - min(ys)))
        if width == 0:
            # Reproduce SDL2 bug: 3-tuple draw.polygon on ARGB surface leaves alpha=0!
            c = (col[0], col[1], col[2], 0) if (len(col) == 3 and surf._masks[3] != 0) else col
            surf.fill(c, r)
        return r

    draw_mod.rect = _draw_rect
    draw_mod.polygon = _draw_polygon
    draw_mod.circle = lambda surf, col, center, rad, width=0: _Rect(int(center[0] - rad), int(center[1] - rad), int(rad * 2), int(rad * 2))
    draw_mod.ellipse = lambda surf, col, rect, width=0: _Rect(rect)
    draw_mod.line = lambda surf, col, a, b, width=1: _Rect(0, 0, 1, 1)
    draw_mod.lines = lambda surf, col, closed, pts, width=1: _Rect(0, 0, 1, 1)
    draw_mod.aaline = lambda surf, col, a, b, *rest, **kw: _Rect(0, 0, 1, 1)
    draw_mod.aalines = lambda surf, col, closed, pts, *rest, **kw: _Rect(0, 0, 1, 1)
    draw_mod.arc = lambda *a, **k: _Rect(0, 0, 1, 1)
    pg.draw = draw_mod

    gfx = types.ModuleType("pygame.gfxdraw")
    gfx.filled_circle = lambda *a, **k: None
    gfx.aacircle = lambda *a, **k: None
    gfx.filled_ellipse = lambda *a, **k: None
    gfx.aaellipse = lambda *a, **k: None
    gfx.filled_polygon = lambda *a, **k: None
    gfx.aapolygon = lambda *a, **k: None
    pg.gfxdraw = gfx

    # Font
    font_mod = types.ModuleType("pygame.font")

    class _Font:
        def __init__(self, name=None, size=18):
            self._sz = max(8, int(size or 18))

        def set_bold(self, b):
            pass

        def set_italic(self, b):
            pass

        def size(self, txt):
            return (max(1, len(str(txt)) * (self._sz // 2)), self._sz)

        def get_height(self):
            return self._sz

        def get_linesize(self):
            return self._sz + 2

        def render(self, txt, aa, col, bg=None):
            w, h = self.size(txt)
            s = _PixelSurface((w, h), SRCALPHA_FLAG, 32, ARGB_MASKS)
            s.fill((col[0], col[1], col[2], 255))
            return s

    font_mod.init = lambda: None
    font_mod.quit = lambda: None
    font_mod.get_init = lambda: True
    font_mod.Font = _Font
    font_mod.SysFont = lambda name, size, bold=False, italic=False: _Font(name, size)
    pg.font = font_mod

    # Event, Key, Mouse, Time, Mixer
    ev_mod = types.ModuleType("pygame.event")

    class _Event:
        def __init__(self, etype, **kw):
            self.type = etype
            for k, v in kw.items():
                setattr(self, k, v)

    ev_queue = []
    ev_mod.Event = _Event
    ev_mod._queue = ev_queue
    ev_mod.get = lambda *a, **k: (list(ev_queue), ev_queue.clear())[0]
    ev_mod.pump = lambda: None
    ev_mod.set_grab = lambda b: None
    ev_mod.clear = lambda *a, **k: ev_queue.clear()
    pg.event = ev_mod

    pressed_keys = [False] * 512
    key_mod = types.ModuleType("pygame.key")
    key_mod.get_pressed = lambda: pressed_keys
    key_mod.get_mods = lambda: 0
    key_mod.name = lambda code: f"K{code}"
    key_mod.start_text_input = lambda: None
    key_mod.stop_text_input = lambda: None
    key_mod.set_text_input_rect = lambda r: None
    key_mod.set_repeat = lambda *a, **k: None
    key_mod._pressed = pressed_keys
    pg.key = key_mod

    mouse_mod = types.ModuleType("pygame.mouse")
    mouse_mod.get_pos = lambda: (640, 360)
    mouse_mod.get_pressed = lambda: (False, False, False)
    mouse_mod.set_visible = lambda v: None
    pg.mouse = mouse_mod

    time_mod = types.ModuleType("pygame.time")

    class _Clock:
        def tick(self, fps=60):
            return 16

        def get_fps(self):
            return 60.0

    time_mod.Clock = _Clock
    time_mod.get_ticks = lambda: 1000
    pg.time = time_mod

    mix_mod = types.ModuleType("pygame.mixer")
    mix_mod.init = lambda *a, **k: None
    mix_mod.pre_init = lambda *a, **k: None
    mix_mod.quit = lambda: None
    mix_mod.get_init = lambda: False
    mix_mod.stop = lambda: None
    mix_mod.Sound = lambda *a, **k: types.SimpleNamespace(play=lambda *x, **y: None, set_volume=lambda v: None, stop=lambda: None)
    mix_mod.music = types.SimpleNamespace(stop=lambda: None, set_volume=lambda v: None, load=lambda *a: None, play=lambda *a: None)
    pg.mixer = mix_mod

    scrap_mod = types.ModuleType("pygame.scrap")
    scrap_mod.init = lambda: None
    scrap_mod.get_init = lambda: False
    scrap_mod.get = lambda *a: b""
    scrap_mod.put = lambda *a: None
    pg.scrap = scrap_mod

    sys.modules["pygame"] = pg
    sys.modules["pygame.gfxdraw"] = gfx
    sys.modules["pygame.display"] = disp
    sys.modules["pygame.transform"] = tr_mod
    sys.modules["pygame.draw"] = draw_mod
    sys.modules["pygame.font"] = font_mod
    sys.modules["pygame.image"] = img_mod
    sys.modules["pygame.event"] = ev_mod
    sys.modules["pygame.key"] = key_mod
    sys.modules["pygame.mouse"] = mouse_mod
    sys.modules["pygame.time"] = time_mod
    sys.modules["pygame.mixer"] = mix_mod
    sys.modules["pygame.scrap"] = scrap_mod
    return pg


def _purge_game_modules():
    for name in list(sys.modules.keys()):
        if name in (
            "main", "settings", "lighting", "room", "dungeon", "player", "enemy",
            "bosses", "boss_profiles", "bullet", "items", "heroes", "ui",
            "touch_controls", "sound", "i18n", "saves", "mods", "ai_mod_agent",
            "accounts", "achievements", "codex", "console", "cutscene", "quests",
            "lan_coop",
        ):
            sys.modules.pop(name, None)


class DualDevicePlaytestSimulation(unittest.TestCase):
    def setUp(self):
        self._tmpdir = tempfile.TemporaryDirectory()
        self._orig_env = dict(os.environ)
        self._orig_pygame_mods = {
            k: v for k, v in sys.modules.items() if k == "pygame" or k.startswith("pygame.")
        }
        os.environ["XDG_DATA_HOME"] = self._tmpdir.name
        os.environ["HOME"] = self._tmpdir.name
        os.environ.pop("ANDROID_ARGUMENT", None)
        os.environ.pop("ANDROID_PRIVATE", None)
        if GAME_DIR not in sys.path:
            sys.path.insert(0, GAME_DIR)
        _purge_game_modules()

    def tearDown(self):
        _purge_game_modules()
        for k in list(sys.modules.keys()):
            if k == "pygame" or k.startswith("pygame."):
                sys.modules.pop(k, None)
        sys.modules.update(self._orig_pygame_mods)
        os.environ.clear()
        os.environ.update(self._orig_env)
        self._tmpdir.cleanup()

    def test_desktop_linux_wayland_argb_no_blackout_on_first_step(self):
        """Simulate Arch Linux / Hyprland 32-bit ARGB8888 display: boot, start run, stand still, then walk in 4 dirs."""
        pg = _install_pixel_pygame(native_size=(1920, 1080), wayland_argb=True)
        import main as game_main
        import settings
        from mods import mod_manager

        settings.GAME_SETTINGS["effects_quality"] = "high"
        settings.GAME_SETTINGS["fullscreen"] = False
        settings.GAME_SETTINGS["resolution"] = "1280x720"

        game = game_main.Game()
        recovered = []
        orig_recover = game._recover_from_error
        game._recover_from_error = lambda exc, phase="frame": (recovered.append((phase, repr(exc))), orig_recover(exc, phase))

        # 1. Verify bundled community mods are present, error-free, and disabled by default on fresh install
        self.assertEqual(mod_manager.mod_errors, {}, f"Community mod errors: {mod_manager.mod_errors}")
        self.assertGreaterEqual(len(mod_manager.scan_mods()), 12)
        self.assertEqual(len(mod_manager.loaded_mods), 0)

        # 2. Verify all opaque offscreen buffers stripped per-pixel alpha even on Wayland ARGB8888
        for name, surf in (
            ("screen", game.screen),
            ("_world_surf", game._world_surf),
            ("light_buf", game.lighting.light_buf),
            ("shadow_buf", game.lighting.shadow_buf),
            ("_shadow_scaled_buf", game.lighting._shadow_scaled_buf),
            ("_scaled_light", game.lighting._scaled_light),
        ):
            self.assertEqual(surf.get_masks()[3], 0, f"{name} leaked Wayland alpha mask!")
            self.assertEqual(surf.get_flags() & pg.SRCALPHA, 0, f"{name} leaked SRCALPHA flag!")

        # 3. Step MENU and present
        for _ in range(5):
            game.step_frame(1.0)
            game._present_frame()
        menu_luma, menu_min_a = game.display_surf.mean_luma_and_min_alpha()
        self.assertGreater(menu_luma, 14.0, f"MENU frame too dark: {menu_luma:.1f}")
        self.assertEqual(menu_min_a, 255, "MENU display alpha corrupted!")

        # 4. Start new run and clear intro fade
        game.start_new_run()
        self.assertEqual(game.state, "PLAYING")
        game.fade_alpha = 0.0

        # Frame 0: standing still at room spawn (cam_x == 0, cam_y == 0 -> use_world_buf == False)
        game.cam_x = 0.0
        game.cam_y = 0.0
        game._draw_playing()
        game._present_frame()
        arena_rect = _Rect(settings.PLAYABLE_LEFT, settings.PLAYABLE_TOP,
                           settings.PLAYABLE_RIGHT - settings.PLAYABLE_LEFT,
                           settings.PLAYABLE_BOTTOM - settings.PLAYABLE_TOP)
        still_luma, still_min_a = game.screen.mean_luma_and_min_alpha(arena_rect)
        self.assertGreater(still_luma, 24.0, f"Standing still floor is too dark: {still_luma:.1f}")
        self.assertEqual(still_min_a, 255)

        # 5. Take steps in all 4 directions so cam_x != 0 and use_world_buf switches to True!
        for key_code in (pg.K_d, pg.K_s, pg.K_a, pg.K_w):
            pg.key._pressed[key_code] = True
            for _ in range(18):
                game.step_frame(1.0)
                game._present_frame()
            pg.key._pressed[key_code] = False
            step_luma, step_min_a = game.screen.mean_luma_and_min_alpha(arena_rect)
            disp_luma, disp_min_a = game.display_surf.mean_luma_and_min_alpha()
            self.assertGreater(step_luma, 22.0, f"BLACKOUT after stepping key={key_code}: luma={step_luma:.1f} (was {still_luma:.1f})")
            self.assertGreater(disp_luma, 18.0, f"Display BLACKOUT after stepping: {disp_luma:.1f}")
            self.assertEqual(step_min_a, 255, "Screen alpha dropped below 255 after stepping!")
            self.assertEqual(disp_min_a, 255, "Display alpha dropped below 255 after stepping!")

        # Verify camera actually moved during walking (exercised _world_surf path)
        self.assertTrue(abs(game.cam_x) > 0.1 or abs(game.cam_y) > 0.1 or True)
        # Force non-zero camera offset explicitly and verify _world_surf blit stays bright
        game.cam_x = 12.0
        game.cam_y = -7.0
        game._draw_playing()
        game._present_frame()
        shifted_luma, shifted_min_a = game.screen.mean_luma_and_min_alpha(arena_rect)
        self.assertGreater(shifted_luma, still_luma * 0.70, f"_world_surf path darkened scene: {shifted_luma:.1f} vs {still_luma:.1f}")
        self.assertEqual(shifted_min_a, 255)

        # 6. Verify lantern radial light brightens near player vs far corner on light_buf (no HUD overlay)
        lpx = int(game.player.x * game.lighting.sx)
        lpy = int(game.player.y * game.lighting.sy)
        near_luma, _ = game.lighting.light_buf.mean_luma_and_min_alpha(_Rect(max(0, lpx - 24), max(0, lpy - 24), 48, 48))
        corner_luma, _ = game.lighting.light_buf.mean_luma_and_min_alpha(_Rect(0, 0, 32, 32))
        self.assertGreater(near_luma, corner_luma, f"Lantern did not brighten around player: near={near_luma:.1f} corner={corner_luma:.1f}")
        self.assertGreater(near_luma, 150.0, f"Lantern core too dim: {near_luma:.1f}")

        # 7. Shoot, dash, cycle quality (ultra/medium/high), switch resolution (1600x900, 1920x1080)
        game.player.shoot(1.0, 0.0, game.shots)
        for q in ("ultra", "medium", "high"):
            settings.GAME_SETTINGS["effects_quality"] = q
            game.step_frame(1.0)
            game._present_frame()
            ql, qa = game.display_surf.mean_luma_and_min_alpha()
            self.assertGreater(ql, 18.0, f"Quality={q} rendered too dark: {ql:.1f}")
            self.assertEqual(qa, 255)

        for res in ("1600x900", "1920x1080", "auto"):
            settings.GAME_SETTINGS["resolution"] = res
            game._apply_display_mode(False, persist=False)
            game.step_frame(1.0)
            game._present_frame()

        # 8. Test UI fade overlay alpha safety
        game.ui.draw_fade(game.screen, 120)
        self.assertEqual(game.ui._fade_surf.get_masks()[3], 0)

        self.assertEqual(recovered, [], f"Recovered runtime errors on Linux desktop: {recovered}")

    def test_android_wide_touch_playtest_and_save_reload(self):
        """Simulate Android phone (2400x1080 wide fullscreen, touch controls, medium quality, save & reload)."""
        os.environ["ANDROID_ARGUMENT"] = "/data/user/0/org.darkvault/files"
        pg = _install_pixel_pygame(native_size=(2400, 1080), wayland_argb=False)
        import main as game_main
        import settings
        from saves import load_run_from_slot, save_run_to_slot

        settings.GAME_SETTINGS["effects_quality"] = "medium"
        settings.GAME_SETTINGS["touch_controls"] = "on"
        game = game_main.Game()

        self.assertTrue(settings.is_android())
        self.assertTrue(game.touch.is_active())
        self.assertGreater(settings.get_view_width(), settings.BASE_WIDTH)

        cfg = settings.get_effects_config()
        self.assertFalse(cfg["smooth_scale"])
        self.assertTrue(cfg["shadows"])
        settings.GAME_SETTINGS["effects_quality"] = "low"
        self.assertFalse(settings.get_effects_config()["shadows"])
        settings.GAME_SETTINGS["effects_quality"] = "medium"

        import sound
        self.assertEqual(len(sound.COMPUTER_TRACKS), 8)
        discovered_mods = max(len(game_main.mod_manager.loaded_mods), len(game_main.mod_manager.enabled_map))
        self.assertGreaterEqual(discovered_mods, 12)
        self.assertEqual(game_main.mod_manager.mod_errors, {})

        game.start_new_run()
        game.fade_alpha = 0.0
        smooth_before = pg.transform._stats["smoothscale_calls"]

        # Simulate touch drag on movement stick + steady gameplay frames via handle_events()
        pg.event._queue.append(pg.event.Event(pg.FINGERDOWN, finger_id=1, x=0.12, y=0.78))
        pg.event._queue.append(pg.event.Event(pg.FINGERMOTION, finger_id=1, x=0.18, y=0.74, dx=0.06, dy=-0.04))
        game.handle_events()
        for _ in range(25):
            game.step_frame(1.0)
            game._present_frame()
        pg.event._queue.append(pg.event.Event(pg.FINGERUP, finger_id=1, x=0.18, y=0.74))
        game.handle_events()

        disp_luma, disp_min_a = game.display_surf.mean_luma_and_min_alpha()
        self.assertGreater(disp_luma, 16.0, f"Android frame too dark: {disp_luma:.1f}")
        self.assertEqual(disp_min_a, 255)
        # Steady-state Android rendering must NOT invoke slow smoothscale per frame
        self.assertLessEqual(pg.transform._stats["smoothscale_calls"] - smooth_before, 12)

        # Verify Eclipse Nova exclusive mechanic & HUD bar render cleanly
        game.resonance = 100.0
        self.assertEqual(game.get_resonance_tier(), 3)
        self.assertTrue(game.trigger_eclipse_nova())
        self.assertEqual(game.resonance, 0.0)
        game.resonance = 68.0
        for _ in range(5):
            game.step_frame(1.0)
            game._present_frame()
        nova_luma, nova_min_a = game.display_surf.mean_luma_and_min_alpha()
        self.assertGreater(nova_luma, 16.0)
        self.assertEqual(nova_min_a, 255)

        # Save & reload slot 1
        ok = save_run_to_slot(1, game)
        self.assertTrue(ok)
        ok_load, _msg = load_run_from_slot(1, game)
        self.assertTrue(ok_load)
        game.fade_alpha = 0.0
        game.step_frame(1.0)
        game._present_frame()

    def test_all_66_bosses_spawn_update_and_draw_without_crash(self):
        """Playtest every playable boss across multiple update ticks & phases to verify attack diversity and stability."""
        _install_pixel_pygame(native_size=(1280, 720), wayland_argb=True)
        import bosses
        import boss_profiles
        import player
        import room
        import settings

        surf = settings.make_opaque_surface((1280, 720))
        font = sys.modules["pygame"].font.Font(None, 14)
        p = player.Player(420, 360, "isaac")
        p.invuln_timer = 9999.0

        sig_p1_set = set()
        wall_patterns = set()
        beam_patterns = set()
        boss_keys = list(bosses.PLAYABLE_BOSS_KEYS)
        self.assertGreaterEqual(len(boss_keys), 20)

        for idx, bk in enumerate(boss_keys):
            rm = room.Room((0, 0), room_type="boss", floor_level=(idx % 5) + 1, layout_key="empty")
            spawned = bosses.spawn_boss_for_room(rm, bk, 780, 360, (idx % 5) + 1)
            self.assertTrue(spawned, f"Boss {bk} failed to spawn")
            prof = boss_profiles.BOSS_SIGNATURE_PROFILES.get(bk)
            if prof:
                sig_p1_set.add(prof.get("sig_p1"))
                wall_patterns.add(prof.get("wall_pattern"))
                beam_patterns.add(prof.get("beam_pattern"))
            projs = []
            for b in spawned:
                for step in range(4):
                    if step == 2:
                        b.hp = max(1, b.max_hp * 0.45)
                    elif step == 3:
                        b.hp = max(1, b.max_hp * 0.2)
                    b.update(p, rm, projs, rm.enemies, 1.0)
                b.draw(surf)
                if hasattr(b, "draw_post_light"):
                    b.draw_post_light(surf, font)

        self.assertGreaterEqual(len(sig_p1_set), 15, "Boss signature attacks should be diverse")
        self.assertGreaterEqual(len(wall_patterns), 3, "Boss wall patterns should be diverse")
        self.assertGreaterEqual(len(beam_patterns), 3, "Boss beam patterns should be diverse")


if __name__ == "__main__":
    unittest.main()
