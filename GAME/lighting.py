import math
import pygame
import settings as _settings
from settings import SCREEN_HEIGHT, SCREEN_WIDTH, _prune_cache, clamp, is_android, register_render_cache

_LOCAL_RADIAL_CACHE = register_render_cache({})
_LOCAL_BLOOM_CACHE = register_render_cache({})
_LOCAL_VIGNETTE_CACHE = register_render_cache({})


def _blend_mult_flag():
    return getattr(pygame, "BLEND_RGB_MULT", getattr(pygame, "BLEND_MULT", 0))


def _blend_add_flag():
    return getattr(pygame, "BLEND_RGB_ADD", getattr(pygame, "BLEND_ADD", 0))


def _make_opaque(size, ref=None):
    fn = getattr(_settings, "make_opaque_surface", None)
    if fn is not None:
        return fn(size, ref=ref)
    s = pygame.Surface((max(1, int(size[0])), max(1, int(size[1]))))
    try:
        s.set_alpha(None)
    except Exception:
        pass
    return s


def _to_opaque(surf, ref=None):
    fn = getattr(_settings, "to_opaque_surface", None)
    if fn is not None:
        return fn(surf, ref=ref)
    return surf


def _can_scale_into(src, dst, size):
    fn = getattr(_settings, "can_scale_into", None)
    if fn is not None:
        return fn(src, dst, size)
    return dst is not None and dst.get_size() == tuple(size) and dst.get_bitsize() == src.get_bitsize()


def _radial_light_surf(radius, peak_lum=235):
    fn = getattr(_settings, "get_radial_light_surf", None)
    if fn is not None:
        return fn(radius, peak_lum)
    ir = max(12, int(round(radius)))
    il = int(clamp((int(peak_lum) // 8) * 8, 8, 255))
    key = (ir, il)
    cached = _LOCAL_RADIAL_CACHE.get(key)
    if cached is not None:
        return cached
    _prune_cache(_LOCAL_RADIAL_CACHE, 48)
    gs = 96
    buf = bytearray(gs * gs * 4)
    half = gs * 0.5
    inv_r = 1.0 / half
    for y in range(gs):
        dy = (y + 0.5 - half) * inv_r
        dy2 = dy * dy
        row_off = y * gs * 4
        for x in range(gs):
            dx = (x + 0.5 - half) * inv_r
            d2 = dx * dx + dy2
            if d2 < 1.0:
                d = math.sqrt(d2)
                smooth = 1.0 - d * d * (3.0 - 2.0 * d)
                val = int(il * (smooth ** 1.85))
                if val > 0:
                    idx = row_off + x * 4
                    buf[idx] = val
                    buf[idx + 1] = val
                    buf[idx + 2] = val
                    buf[idx + 3] = 255
    if hasattr(pygame.image, "frombytes"):
        raw_surf = pygame.image.frombytes(bytes(buf), (gs, gs), "RGBA")
    else:
        raw_surf = pygame.image.fromstring(bytes(buf), (gs, gs), "RGBA")
    scaled = (pygame.transform.scale if is_android() else pygame.transform.smoothscale)(raw_surf, (ir * 2, ir * 2))
    out = _make_opaque((ir * 2, ir * 2))
    out.fill((0, 0, 0))
    out.blit(scaled, (0, 0))
    _LOCAL_RADIAL_CACHE[key] = out
    return out


def _bloom_light_surf(radius, peak_lum=26):
    fn = getattr(_settings, "get_bloom_surf", None)
    if fn is not None:
        return fn(radius, peak_lum)
    ir = max(12, int(round(radius)))
    il = int(clamp((int(peak_lum) // 4) * 4, 4, 140))
    key = (ir, il)
    cached = _LOCAL_BLOOM_CACHE.get(key)
    if cached is not None:
        return cached
    gs = 96
    buf = bytearray(gs * gs * 4)
    half = gs * 0.5
    inv_r = 1.0 / half
    exp = math.exp
    for y in range(gs):
        dy = (y + 0.5 - half) * inv_r
        dy2 = dy * dy
        row_off = y * gs * 4
        for x in range(gs):
            dx = (x + 0.5 - half) * inv_r
            d2 = dx * dx + dy2
            if d2 < 1.0:
                edge = 1.0 - d2
                val = int(round(il * exp(-3.6 * d2) * (edge * edge)))
                if val > 0:
                    idx = row_off + x * 4
                    buf[idx] = val
                    buf[idx + 1] = val
                    buf[idx + 2] = val
                    buf[idx + 3] = 255
    if hasattr(pygame.image, "frombytes"):
        raw_surf = pygame.image.frombytes(bytes(buf), (gs, gs), "RGBA")
    else:
        raw_surf = pygame.image.fromstring(bytes(buf), (gs, gs), "RGBA")
    scaled = (pygame.transform.scale if is_android() else pygame.transform.smoothscale)(raw_surf, (ir * 2, ir * 2))
    out = _make_opaque((ir * 2, ir * 2))
    out.fill((0, 0, 0))
    out.blit(scaled, (0, 0))
    _LOCAL_BLOOM_CACHE[key] = out
    return out


def _vignette_surf(w, h, strength):
    fn = getattr(_settings, "get_vignette_surf", None)
    if fn is not None:
        return fn(w, h, strength)
    ist = int(clamp((int(strength) // 8) * 8, 40, 235))
    key = (int(w), int(h), ist)
    cached = _LOCAL_VIGNETTE_CACHE.get(key)
    if cached is not None:
        return cached
    bw, bh = 160, 90
    buf = bytearray(bw * bh * 4)
    inv_hx = 1.0 / (bw * 0.56)
    inv_hy = 1.0 / (bh * 0.58)
    for y in range(bh):
        dy = (y + 0.5 - bh * 0.5) * inv_hy
        dy2 = dy * dy
        row_off = y * bw * 4
        for x in range(bw):
            dx = (x + 0.5 - bw * 0.5) * inv_hx
            r = math.sqrt(dx * dx + dy2)
            t = clamp((r - 0.52) / 0.74, 0.0, 1.0)
            s = t * t * (3.0 - 2.0 * t)
            a = int(ist * (s ** 1.35))
            if a > 0:
                buf[row_off + x * 4 + 3] = a
    if hasattr(pygame.image, "frombytes"):
        raw_surf = pygame.image.frombytes(bytes(buf), (bw, bh), "RGBA")
    else:
        raw_surf = pygame.image.fromstring(bytes(buf), (bw, bh), "RGBA")
    surf = pygame.transform.smoothscale(raw_surf, (int(w), int(h)))
    if pygame.display.get_init() and pygame.display.get_surface() is not None:
        surf = surf.convert_alpha()
    _LOCAL_VIGNETTE_CACHE[key] = surf
    return surf


_GOD_RAYS_CACHE = register_render_cache({})
_FILM_GRAIN_CACHE = register_render_cache({})


def _get_god_rays_surf(w, h):
    """Cached premultiplied black-edged diagonal cathedral light shafts for Ultra noir graphics."""
    key = (int(w), int(h))
    cached = _GOD_RAYS_CACHE.get(key)
    if cached is not None:
        return cached
    if len(_GOD_RAYS_CACHE) >= 4:
        _GOD_RAYS_CACHE.clear()
    surf = _make_opaque((int(w), int(h)))
    surf.fill((0, 0, 0))
    # 3 slanted volumetric dust beams sweeping from upper-left to lower-right
    beams = (
        (0.08, 0.22, 0.34, 0.56, 13),
        (0.42, 0.55, 0.70, 0.90, 16),
        (0.76, 0.87, 1.04, 1.18, 10),
    )
    for x0_f, x1_f, bx0_f, bx1_f, peak in beams:
        # Multi-pass nested trapezoids approximate soft Gaussian shaft falloff without per-pixel loops
        for frac, lum_scale in ((1.0, 0.32), (0.68, 0.58), (0.36, 1.0)):
            cx_top = (x0_f + x1_f) * 0.5
            hw_top = (x1_f - x0_f) * 0.5 * frac
            cx_bot = (bx0_f + bx1_f) * 0.5
            hw_bot = (bx1_f - bx0_f) * 0.5 * frac
            val = max(2, int(round(peak * lum_scale)))
            pts = [
                (int(w * (cx_top - hw_top)), 0),
                (int(w * (cx_top + hw_top)), 0),
                (int(w * (cx_bot + hw_bot)), int(h)),
                (int(w * (cx_bot - hw_bot)), int(h)),
            ]
            pygame.draw.polygon(surf, (val, val, val), pts)
    _GOD_RAYS_CACHE[key] = surf
    return surf


def _get_film_grain_surf(variant):
    """Tiny cached 160x90 silver-halide film-grain tile blitted cheaply on Ultra PC."""
    v = int(variant) % 3
    cached = _FILM_GRAIN_CACHE.get(v)
    if cached is not None:
        return cached
    _prune_cache(_FILM_GRAIN_CACHE, 8)
    tw, th = 160, 90
    surf = _make_opaque((tw, th))
    surf.fill((0, 0, 0))
    seed = (v + 1) * 19381
    for i in range(210):
        seed = (seed * 1103515245 + 12345) & 0x7FFFFFFF
        gx = seed % tw
        seed = (seed * 1103515245 + 12345) & 0x7FFFFFFF
        gy = seed % th
        val = 10 + (seed % 11)
        surf.fill((val, val, val), (gx, gy, 1, 1))
    _FILM_GRAIN_CACHE[v] = surf
    return surf


class LightingSystem:
    def __init__(self, width=SCREEN_WIDTH, height=SCREEN_HEIGHT):
        self.width = int(width)
        self.height = int(height)
        cfg = _settings.get_effects_config()
        self.lw = int(cfg["light_w"])
        self.lh = int(cfg["light_h"])
        self.sx = self.lw / float(self.width)
        self.sy = self.lh / float(self.height)
        self.light_buf = _make_opaque((self.lw, self.lh))
        spw, sph = self._desired_shadow_size(cfg)
        self.shadow_px_w = spw
        self.shadow_px_h = sph
        self.shadow_buf = _make_opaque((self.shadow_px_w, self.shadow_px_h))
        self._shadow_scaled_buf = _make_opaque((self.lw, self.lh))
        self._scaled_light = _make_opaque((self.width, self.height))
        self._display_converted = False
        self._last_buf_sig = None
        self._last_cfg = cfg
        self._silhouette_cache = {}
        self._ensure_display_formats()

    def _is_ultra_pc(self):
        return (not _settings.is_android()) and (_settings.GAME_SETTINGS.get("effects_quality", "high") == "ultra")

    def _desired_shadow_size(self, cfg=None):
        if _settings.is_android():
            return max(160, self.width // 6), max(90, self.height // 6)
        if self._is_ultra_pc():
            return max(320, self.width // 2), max(180, self.height // 2)
        return max(214, self.width // 4), max(120, self.height // 4)

    def _sync_quality_buffers(self):
        sig = (
            _settings.GAME_SETTINGS.get("effects_quality", "high"),
            _settings.GAME_SETTINGS.get("resolution", "auto"),
            _settings.is_android(),
            self.width,
            self.height,
        )
        if sig == self._last_buf_sig and self._last_cfg is not None:
            return self._last_cfg
        self._last_buf_sig = sig
        cfg = _settings.get_effects_config()
        self._last_cfg = cfg
        r_scale = _settings.get_resolution_light_scale() if hasattr(_settings, "get_resolution_light_scale") else 1.0
        wide_scale = self.width / float(SCREEN_WIDTH) if self.width > SCREEN_WIDTH else 1.0
        nw = int(clamp(round(cfg["light_w"] * wide_scale * r_scale), 192, self.width))
        nh = int(clamp(round(cfg["light_h"] * r_scale), 108, self.height))
        spw, sph = self._desired_shadow_size(cfg)
        if nw != self.lw or nh != self.lh:
            self.lw = nw
            self.lh = nh
            self.sx = self.lw / float(self.width)
            self.sy = self.lh / float(self.height)
            self.light_buf = _make_opaque((self.lw, self.lh))
            self._shadow_scaled_buf = _make_opaque((self.lw, self.lh))
            self._display_converted = False
            self._silhouette_cache.clear()
        if spw != self.shadow_px_w or sph != self.shadow_px_h:
            self.shadow_px_w = spw
            self.shadow_px_h = sph
            self.shadow_buf = _make_opaque((self.shadow_px_w, self.shadow_px_h))
            self._display_converted = False
            self._silhouette_cache.clear()
        return cfg

    def resize(self, width, height):
        nw = max(320, int(width))
        nh = max(240, int(height))
        if nw == self.width and nh == self.height:
            return
        self.width = nw
        self.height = nh
        self.sx = self.lw / float(self.width)
        self.sy = self.lh / float(self.height)
        spw, sph = self._desired_shadow_size()
        self.shadow_px_w = spw
        self.shadow_px_h = sph
        self.shadow_buf = _make_opaque((self.shadow_px_w, self.shadow_px_h))
        self._scaled_light = _make_opaque((self.width, self.height))
        self.reset_display_formats()
        self._silhouette_cache.clear()

    def reset_display_formats(self):
        self._display_converted = False
        self._last_buf_sig = None

    def _ensure_display_formats(self, target_surf=None):
        if self._display_converted:
            return
        try:
            ref = target_surf if target_surf is not None else (pygame.display.get_surface() if pygame.display.get_init() else None)
            if ref is not None:
                self.light_buf = _to_opaque(self.light_buf, ref=ref)
                self.shadow_buf = _to_opaque(self.shadow_buf, ref=ref)
                self._shadow_scaled_buf = _to_opaque(self._shadow_scaled_buf, ref=ref)
                self._scaled_light = _to_opaque(self._scaled_light, ref=ref)
                self._display_converted = True
        except Exception:
            self._display_converted = False

    def _blit_light(self, x, y, rad_px, peak_lum):
        lr = max(10, int(round(rad_px * self.sx)))
        lsurf = _radial_light_surf(lr, peak_lum)
        self.light_buf.blit(
            lsurf,
            (int(round(x * self.sx - lr)), int(round(y * self.sy - lr))),
            special_flags=_blend_add_flag(),
        )

    @staticmethod
    def _chaikin_smooth(pts, iterations=1):
        out = list(pts)
        for _ in range(iterations):
            nxt = []
            n = len(out)
            for i in range(n):
                ax, ay = out[i]
                bx, by = out[(i + 1) % n]
                nxt.append((ax * 0.75 + bx * 0.25, ay * 0.75 + by * 0.25))
                nxt.append((ax * 0.25 + bx * 0.75, ay * 0.25 + by * 0.75))
            out = nxt
        return out

    @staticmethod
    def _ellipse_silhouette(cx, cy, rx, ry, steps=12):
        return [
            (cx + math.cos(i * 2.0 * math.pi / steps) * rx,
             cy + math.sin(i * 2.0 * math.pi / steps) * ry)
            for i in range(steps)
        ]

    def _get_obstacle_silhouette(self, obs, sx, sy):
        """Return convex silhouette matching the actual drawn sprite contour (cached per obstacle rect)."""
        r = obs.rect
        kind = getattr(obs, "kind", "rock")
        ckey = (id(obs), kind, r.x, r.y, r.w, r.h, round(sx, 4), round(sy, 4))
        cached = self._silhouette_cache.get(ckey)
        if cached is not None:
            return cached
        if len(self._silhouette_cache) > 512:
            self._silhouette_cache.clear()
        cx = r.centerx * sx
        cy = r.centery * sy
        ux = max(3.5, (r.width * 0.5) * sx)
        uy = max(3.5, (r.height * 0.5) * sy)

        if kind in ("rock", "tinted_rock"):
            raw = [
                (-68.0 / 96.0, 40.0 / 96.0),
                (-76.0 / 96.0, -16.0 / 96.0),
                (-36.0 / 96.0, -68.0 / 96.0),
                (44.0 / 96.0, -64.0 / 96.0),
                (76.0 / 96.0, -12.0 / 96.0),
                (64.0 / 96.0, 48.0 / 96.0),
                (-12.0 / 96.0, 68.0 / 96.0),
            ]
            pts = [(cx + px * ux, cy + py * uy) for px, py in raw]
            res = self._chaikin_smooth(pts, iterations=1)
        elif kind == "poop":
            raw = [
                (-0.24, -0.52),
                (0.24, -0.52),
                (0.52, -0.10),
                (0.66, 0.28),
                (0.50, 0.62),
                (0.0, 0.70),
                (-0.50, 0.62),
                (-0.66, 0.28),
                (-0.52, -0.10),
            ]
            res = [(cx + px * ux, cy + py * uy) for px, py in raw]
        elif kind == "urn":
            res = self._ellipse_silhouette(cx, cy + uy * 0.08, ux * 0.50, uy * 0.58, steps=12)
        elif kind == "pillar":
            steps = 12
            rx = ux * 0.76
            ry = uy * 0.78
            res = [
                (cx + math.copysign(abs(math.cos(a)) ** 0.72, math.cos(a)) * rx,
                 cy + math.copysign(abs(math.sin(a)) ** 0.72, math.sin(a)) * ry)
                for a in (i * 2.0 * math.pi / steps for i in range(steps))
            ]
        elif kind == "turret":
            raw = [
                (-56.0 / 96.0, 54.0 / 96.0),
                (-72.0 / 96.0, 0.0),
                (-50.0 / 96.0, -56.0 / 96.0),
                (50.0 / 96.0, -56.0 / 96.0),
                (72.0 / 96.0, 0.0),
                (56.0 / 96.0, 54.0 / 96.0),
            ]
            res = [(cx + px * ux, cy + py * uy) for px, py in raw]
        elif kind == "barrier":
            steps = 12
            rx = ux * 0.80
            ry = uy * 0.72
            res = [
                (cx + math.copysign(abs(math.cos(a)) ** 0.65, math.cos(a)) * rx,
                 cy + math.copysign(abs(math.sin(a)) ** 0.65, math.sin(a)) * ry)
                for a in (i * 2.0 * math.pi / steps for i in range(steps))
            ]
        else:
            res = self._ellipse_silhouette(cx, cy, ux * 0.72, uy * 0.72, steps=12)
        self._silhouette_cache[ckey] = res
        return res

    @staticmethod
    def _build_shadow_layers(slx, sly, scx, scy, pts, extrude):
        """Build 4 unified tapered shadow polygons (far-tail, penumbra, mid, umbra) from object terminator."""
        n = len(pts)
        if n < 3:
            return None
        vx = scx - slx
        vy = scy - sly
        dist = math.hypot(vx, vy)
        if dist < 1e-3:
            return None
        dir_x = vx / dist
        dir_y = vy / dist

        min_ang = 1e9
        max_ang = -1e9
        idx_min = 0
        idx_max = 0
        for i, (px, py) in enumerate(pts):
            rx = px - slx
            ry = py - sly
            dot = rx * dir_x + ry * dir_y
            cross = dir_x * ry - dir_y * rx
            ang = math.atan2(cross, dot)
            if ang < min_ang:
                min_ang = ang
                idx_min = i
            if ang > max_ang:
                max_ang = ang
                idx_max = i

        if max_ang - min_ang >= math.pi * 0.96 or max_ang - min_ang < 0.02:
            return None

        path_fwd = []
        i = idx_max
        while True:
            path_fwd.append(pts[i])
            if i == idx_min:
                break
            i = (i + 1) % n

        path_rev = []
        i = idx_max
        while True:
            path_rev.append(pts[i])
            if i == idx_min:
                break
            i = (i - 1) % n

        def _avg_proj(path):
            return sum((px - slx) * dir_x + (py - sly) * dir_y for px, py in path) / max(1, len(path))

        back_arc = path_fwd if _avg_proj(path_fwd) >= _avg_proj(path_rev) else path_rev

        p_left = pts[idx_min]
        p_right = pts[idx_max]

        def _extrude_pt(px, py, length, spread_rad=0.0):
            rx = px - slx
            ry = py - sly
            d = math.hypot(rx, ry) or 1.0
            ux = rx / d
            uy = ry / d
            if spread_rad != 0.0:
                cs = math.cos(spread_rad)
                sn = math.sin(spread_rad)
                ux, uy = ux * cs - uy * sn, ux * sn + uy * cs
            return (px + ux * length, py + uy * length)

        center = (scx, scy)
        m = len(back_arc)

        # 0. Soft outer far-end tapered feather so shadow smoothly fades into darkness instead of stopping sharply
        tail_far = []
        for k, (bx, by) in enumerate(back_arc):
            t = (k / float(max(1, m - 1))) * 2.0 - 1.0
            spread = -t * 0.095
            bell = 1.0 - 0.16 * (t * t)
            tail_far.append(_extrude_pt(bx, by, extrude * 1.46 * bell, spread))
        poly_tail = [p_left, center, p_right] + tail_far

        # 1. Penumbra (soft intermediate halo)
        pen_far = []
        for k, (bx, by) in enumerate(back_arc):
            t = (k / float(max(1, m - 1))) * 2.0 - 1.0
            spread = -t * 0.052
            pen_far.append(_extrude_pt(bx, by, extrude * 1.12, spread))
        poly_pen = [p_left, center, p_right] + pen_far

        # 2. Mid shadow (exact tangent projection following silhouette contour)
        mid_far = [_extrude_pt(bx, by, extrude * 0.72) for bx, by in back_arc]
        poly_mid = [p_left, center, p_right] + mid_far

        # 3. Core umbra (deep base anchor inset toward center so sides soften cleanly)
        p_left_in = (scx + (p_left[0] - scx) * 0.84, scy + (p_left[1] - scy) * 0.84)
        p_right_in = (scx + (p_right[0] - scx) * 0.84, scy + (p_right[1] - scy) * 0.84)
        umb_far = [
            _extrude_pt(
                scx + (bx - scx) * 0.86,
                scy + (by - scy) * 0.86,
                extrude * 0.36,
            )
            for bx, by in back_arc
        ]
        poly_umb = [p_left_in, center, p_right_in] + umb_far

        return poly_tail, poly_pen, poly_mid, poly_umb

    def _collect_entity_casters(self, room, psx, psy, include_entities=True):
        """Return lightweight shadow-caster descriptors (ocx, ocy, pts, k_mul, alpha_mul) for dynamic actors."""
        if not include_entities:
            return []
        casters = []
        for b in getattr(room, "bosses", ()):
            if not getattr(b, "alive", False):
                continue
            r = max(14.0, float(getattr(b, "radius", 28.0)))
            sx_b = float(getattr(b, "scale_x", 1.0))
            az = max(0.0, float(getattr(b, "air_z", 0.0)))
            air_atten = clamp(1.0 - az * 0.012, 0.32, 1.0)
            ocx = float(b.x)
            ocy = float(b.y) + r * 0.35
            pts = self._ellipse_silhouette(ocx * psx, ocy * psy, r * 0.78 * sx_b * psx, r * 0.56 * psy, steps=12)
            casters.append((ocx, ocy, pts, 1.28, 0.90 * air_atten))

        for en in getattr(room, "enemies", ()):
            if not getattr(en, "alive", False):
                continue
            r = max(8.0, float(getattr(en, "radius", 14.0)))
            az = max(0.0, float(getattr(en, "air_z", 0.0)))
            etype = getattr(en, "enemy_type", "")
            flying = etype in ("fly", "pooter", "boil", "whispering_phantom", "many_eyed_watcher", "obsidian_automaton", "pulse_sentinel")
            a_mul = (0.52 if flying else 0.78) * clamp(1.0 - az * 0.014, 0.30, 1.0)
            ocx = float(en.x)
            ocy = float(en.y) + r * 0.42
            pts = self._ellipse_silhouette(ocx * psx, ocy * psy, r * 0.72 * psx, r * 0.50 * psy, steps=10)
            casters.append((ocx, ocy, pts, 0.92 if flying else 0.98, a_mul))

        for mon in getattr(room, "monoliths", ()):
            if not getattr(mon, "alive", False):
                continue
            ocx = float(mon.x)
            ocy = float(mon.y) + 8.0
            pts = self._ellipse_silhouette(ocx * psx, ocy * psy, 18.0 * psx, 12.0 * psy, steps=10)
            casters.append((ocx, ocy, pts, 1.32, 0.85))

        for ped in getattr(room, "pedestals", ()):
            if not getattr(ped, "alive", False):
                continue
            ocx = float(ped.x)
            ocy = float(ped.y) + 8.0
            pts = self._ellipse_silhouette(ocx * psx, ocy * psy, 15.0 * psx, 10.0 * psy, steps=10)
            casters.append((ocx, ocy, pts, 1.05, 0.76))

        for mac in getattr(room, "machines", ()):
            if not getattr(mac, "alive", True):
                continue
            ocx = float(mac.x)
            ocy = float(mac.y) + 8.0
            pts = self._ellipse_silhouette(ocx * psx, ocy * psy, 19.0 * psx, 12.0 * psy, steps=10)
            casters.append((ocx, ocy, pts, 1.22, 0.82))

        for sk in getattr(room, "shopkeepers", ()):
            if not getattr(sk, "alive", True):
                continue
            ocx = float(sk.x)
            ocy = float(sk.y) + 12.0
            pts = self._ellipse_silhouette(ocx * psx, ocy * psy, 11.0 * psx, 6.5 * psy, steps=14)
            casters.append((ocx, ocy, pts, 0.74, 0.46))

        for bg in getattr(room, "beggars", ()):
            if not getattr(bg, "alive", True):
                continue
            ocx = float(bg.x)
            ocy = float(bg.y) + 11.0
            pts = self._ellipse_silhouette(ocx * psx, ocy * psy, 9.5 * psx, 6.0 * psy, steps=14)
            casters.append((ocx, ocy, pts, 0.68, 0.42))

        return casters

    def _cast_obstacle_shadows(self, lx, ly, obstacles, shadow_reach=340.0, intensity=1.0, entity_casters=None):
        # Rasterize shadows onto shadow_buf (1/2-res smoothscale on Ultra PC, 1/4-res pixel-art elsewhere)
        psx = self.shadow_px_w / float(self.width)
        psy = self.shadow_px_h / float(self.height)
        slx = lx * psx
        sly = ly * psy
        reach_sq = shadow_reach * shadow_reach
        inten = clamp(float(intensity), 0.15, 1.35)
        kind_scale = {
            "pillar": 1.48,
            "urn": 1.14,
            "rock": 1.06,
            "tinted_rock": 1.08,
            "poop": 0.84,
            "turret": 1.18,
            "barrier": 1.10,
        }

        tail_batch = []
        pen_batch = []
        mid_batch = []
        umb_batch = []

        for obs in obstacles:
            if not obs.alive:
                continue
            if obs.kind == "brazier":
                continue
            if not getattr(obs, "casts_shadow", obs.kind in ("rock", "tinted_rock", "pillar", "poop", "urn", "turret", "barrier")):
                continue
            r = obs.rect
            ocx, ocy = r.centerx, r.centery
            dx = ocx - lx
            dy = ocy - ly
            dist_sq = dx * dx + dy * dy
            if dist_sq > reach_sq or dist_sq < 64.0:
                continue

            dist = math.sqrt(dist_sq)
            atten = clamp(1.0 - dist / shadow_reach, 0.22, 1.0)
            k_mul = kind_scale.get(obs.kind, 1.0)
            is_mob = _settings.is_android()
            extrude_mult = 1.85 if not is_mob else 0.75
            extrude = (44.0 + 68.0 * atten) * psx * extrude_mult * k_mul
            umbra_alpha = int(134 * atten * inten)
            mid_alpha = int(80 * atten * inten)
            penumbra_alpha = int(38 * atten * inten)
            tail_alpha = int(18 * atten * inten)

            pts = self._get_obstacle_silhouette(obs, psx, psy)
            layers = self._build_shadow_layers(slx, sly, ocx * psx, ocy * psy, pts, extrude)
            if layers is None:
                continue
            poly_tail, poly_pen, poly_mid, poly_umb = layers
            if tail_alpha >= 4:
                tail_batch.append((tail_alpha, [(int(round(px)), int(round(py))) for px, py in poly_tail]))
            pen_batch.append((penumbra_alpha, [(int(round(px)), int(round(py))) for px, py in poly_pen]))
            mid_batch.append((mid_alpha, [(int(round(px)), int(round(py))) for px, py in poly_mid]))
            umb_batch.append((umbra_alpha, [(int(round(px)), int(round(py))) for px, py in poly_umb]))

        if entity_casters:
            for ocx, ocy, pts, k_mul, a_mul in entity_casters:
                dx = ocx - lx
                dy = ocy - ly
                dist_sq = dx * dx + dy * dy
                if dist_sq > reach_sq or dist_sq < 100.0:
                    continue
                dist = math.sqrt(dist_sq)
                atten = clamp(1.0 - dist / shadow_reach, 0.20, 1.0) * a_mul
                if atten < 0.08:
                    continue
                extrude = (34.0 + 54.0 * atten) * psx * 1.18 * k_mul
                umbra_alpha = int(116 * atten * inten)
                mid_alpha = int(68 * atten * inten)
                penumbra_alpha = int(32 * atten * inten)
                tail_alpha = int(14 * atten * inten)
                layers = self._build_shadow_layers(slx, sly, ocx * psx, ocy * psy, pts, extrude)
                if layers is None:
                    continue
                poly_tail, poly_pen, poly_mid, poly_umb = layers
                if tail_alpha >= 4:
                    tail_batch.append((tail_alpha, [(int(round(px)), int(round(py))) for px, py in poly_tail]))
                pen_batch.append((penumbra_alpha, [(int(round(px)), int(round(py))) for px, py in poly_pen]))
                mid_batch.append((mid_alpha, [(int(round(px)), int(round(py))) for px, py in poly_mid]))
                umb_batch.append((umbra_alpha, [(int(round(px)), int(round(py))) for px, py in poly_umb]))

        if not pen_batch:
            return

        fast_mobile = _settings.is_android() or (_settings.GAME_SETTINGS.get("effects_quality", "high") == "medium")
        min_dark = 96 if inten >= 0.7 else 156
        self.shadow_buf.fill((255, 255, 255))
        if not fast_mobile:
            for alpha, poly in tail_batch:
                dark = int(clamp(255 - int(alpha * 0.88), min_dark, 255))
                pygame.draw.polygon(self.shadow_buf, (dark, dark, dark), poly)
        for alpha, poly in pen_batch:
            dark = int(clamp(255 - int(alpha * 0.92), min_dark, 255))
            pygame.draw.polygon(self.shadow_buf, (dark, dark, dark), poly)
        if not fast_mobile:
            for alpha, poly in mid_batch:
                dark = int(clamp(255 - int(alpha * 0.88), min_dark, 255))
                pygame.draw.polygon(self.shadow_buf, (dark, dark, dark), poly)
        for alpha, poly in umb_batch:
            dark = int(clamp(255 - int(alpha * 0.94), min_dark, 255))
            pygame.draw.polygon(self.shadow_buf, (dark, dark, dark), poly)

        mult_flag = _blend_mult_flag()
        scale_fn = pygame.transform.smoothscale if self._is_ultra_pc() else pygame.transform.scale
        if _can_scale_into(self.shadow_buf, self._shadow_scaled_buf, (self.lw, self.lh)):
            try:
                scale_fn(self.shadow_buf, (self.lw, self.lh), self._shadow_scaled_buf)
                self.light_buf.blit(self._shadow_scaled_buf, (0, 0), special_flags=mult_flag)
                return
            except Exception:
                pass
        scaled_sh = scale_fn(self.shadow_buf, (self.lw, self.lh))
        self.light_buf.blit(scaled_sh, (0, 0), special_flags=mult_flag)

    def render_floor_shadows(
        self,
        screen,
        focus_x,
        focus_y,
        room,
        time_acc=0.0,
        lantern_fuel=1.0,
        preview_mode=False,
    ):
        """Multiply directional cast shadows onto the floor layer BEFORE drawing objects/sprites."""
        sw, sh = screen.get_size()
        if sw != self.width or sh != self.height:
            self.resize(sw, sh)
        cfg = self._sync_quality_buffers()
        if not cfg.get("shadows", True):
            return
        self._ensure_display_formats(screen)
        fuel = clamp(lantern_fuel, 0.14, 1.75)
        q_t = int(time_acc * 0.5) * 2.0

        # Reuse light_buf filled with pure white so multiplying applies ONLY directional shadows
        self.light_buf.fill((255, 255, 255))
        psx = self.shadow_px_w / float(self.width)
        psy = self.shadow_px_h / float(self.height)
        ent_casters = self._collect_entity_casters(
            room,
            psx,
            psy,
            include_entities=(not preview_mode),
        )
        self._cast_obstacle_shadows(
            focus_x,
            focus_y,
            room.obstacles,
            shadow_reach=370.0 * fuel,
            intensity=1.06,
            entity_casters=ent_casters,
        )
        if not preview_mode:
            sec_mult = float(cfg.get("shadow_sec_mult", 0.65))
            if sec_mult > 0.05:
                sec_lights = []
                for obs in room.obstacles:
                    if obs.alive and obs.kind == "brazier":
                        bf_s = 0.94 + 0.06 * math.sin(q_t * 0.23 + obs.rect.x * 0.05)
                        sec_lights.append((obs.rect.centerx, obs.rect.centery, 250.0 * bf_s, 0.44 * sec_mult * bf_s))
                for idx_t, (tx, ty) in enumerate(getattr(room, "torch_positions", ())):
                    tf_s = 0.93 + 0.07 * math.sin(q_t * 0.17 + idx_t * 1.9)
                    sec_lights.append((tx, ty, 232.0 * tf_s, 0.38 * sec_mult * tf_s))
                sec_lights.sort(key=lambda s: (s[0] - focus_x) ** 2 + (s[1] - focus_y) ** 2)
                q_cur = _settings.GAME_SETTINGS.get("effects_quality", "medium")
                if _settings.is_android():
                    max_sec = 2 if q_cur in ("high", "ultra") else (1 if q_cur == "medium" else 0)
                else:
                    max_sec = 5 if self._is_ultra_pc() else (3 if q_cur == "high" else 1)
                cast_ent_sec = (not _settings.is_android()) and q_cur in ("high", "ultra")
                for slx, sly, s_reach, s_int in sec_lights[:max_sec]:
                    self._cast_obstacle_shadows(
                        slx,
                        sly,
                        room.obstacles,
                        shadow_reach=s_reach,
                        intensity=s_int,
                        entity_casters=ent_casters if cast_ent_sec else None,
                    )

        mult_flag = _blend_mult_flag()
        if self.lw == self.width and self.lh == self.height:
            screen.blit(self.light_buf, (0, 0), special_flags=mult_flag)
        else:
            scale_fn = pygame.transform.smoothscale if self._is_ultra_pc() else pygame.transform.scale
            if _can_scale_into(self.light_buf, self._scaled_light, (self.width, self.height)):
                try:
                    scale_fn(self.light_buf, (self.width, self.height), self._scaled_light)
                except Exception:
                    self._scaled_light = scale_fn(self.light_buf, (self.width, self.height))
            else:
                self._scaled_light = scale_fn(self.light_buf, (self.width, self.height))
            screen.blit(self._scaled_light, (0, 0), special_flags=mult_flag)

    def render(
        self,
        screen,
        focus_x,
        focus_y,
        room,
        time_acc=0.0,
        lantern_fuel=1.0,
        aim_dir=(0.0, 0.0),
        extra_lights=None,
        preview_mode=False,
        skip_shadows=False,
    ):
        sw, sh = screen.get_size()
        if sw != self.width or sh != self.height:
            self.resize(sw, sh)
        cfg = self._sync_quality_buffers()
        self._ensure_display_formats(screen)
        fuel = clamp(lantern_fuel, 0.14, 1.75)
        base_amb = room.theme.get("ambient", 0.48)
        amb_bias = int(cfg.get("ambient_bias", 0))
        amb = int(clamp(round(255 * base_amb * (0.64 + 0.36 * min(1.0, fuel))) + amb_bias, 62, 212))
        if not cfg.get("vignette", True):
            amb = min(218, amb + 14)
        self.light_buf.fill((amb, amb, amb))

        q_t = int(time_acc * 0.5) * 2.0
        flicker = 1.0 + 0.024 * math.sin(q_t * 0.19) + 0.010 * math.sin(q_t * 0.47)
        main_rad = clamp(348.0 * fuel * flicker, 150.0, 610.0)
        main_lum = int(clamp(216 * (0.52 + 0.48 * min(1.0, fuel)), 112, 242))
        self._blit_light(focus_x, focus_y, main_rad, main_lum)
        if cfg.get("rim_light", False) and not _settings.is_android():
            self._blit_light(focus_x, focus_y, main_rad * 0.42, int(main_lum * (0.28 if self._is_ultra_pc() else 0.14)))

        ax, ay = aim_dir
        if ax != 0.0 or ay != 0.0:
            ad = math.hypot(ax, ay) or 1.0
            ux, uy = ax / ad, ay / ad
            cx1 = focus_x + ux * 88.0 * fuel
            cy1 = focus_y + uy * 88.0 * fuel
            self._blit_light(cx1, cy1, main_rad * 0.58, int(92 * min(1.0, fuel)))
            if self._is_ultra_pc():
                cx2 = focus_x + ux * 165.0 * fuel
                cy2 = focus_y + uy * 165.0 * fuel
                self._blit_light(cx2, cy2, main_rad * 0.42, int(52 * min(1.0, fuel)))

        if cfg.get("shadows", True) and not skip_shadows:
            psx = self.shadow_px_w / float(self.width)
            psy = self.shadow_px_h / float(self.height)
            ent_casters = self._collect_entity_casters(
                room,
                psx,
                psy,
                include_entities=(not preview_mode),
            )
            self._cast_obstacle_shadows(
                focus_x,
                focus_y,
                room.obstacles,
                shadow_reach=370.0 * fuel,
                intensity=1.06,
                entity_casters=ent_casters,
            )
            if not preview_mode:
                sec_lights = []
                for obs in room.obstacles:
                    if obs.alive and obs.kind == "brazier":
                        bf_s = 0.94 + 0.06 * math.sin(q_t * 0.23 + obs.rect.x * 0.05)
                        sec_lights.append((obs.rect.centerx, obs.rect.centery, 265.0 * bf_s, 0.64 * bf_s))
                for idx_t, (tx, ty) in enumerate(getattr(room, "torch_positions", ())):
                    tf_s = 0.93 + 0.07 * math.sin(q_t * 0.17 + idx_t * 1.9)
                    sec_lights.append((tx, ty, 248.0 * tf_s, 0.56 * tf_s))
                sec_lights.sort(key=lambda s: (s[0] - focus_x) ** 2 + (s[1] - focus_y) ** 2)
                q_cur = _settings.GAME_SETTINGS.get("effects_quality", "medium")
                if _settings.is_android():
                    max_sec = 2 if q_cur in ("high", "ultra") else (1 if q_cur == "medium" else 0)
                else:
                    max_sec = 6 if self._is_ultra_pc() else (4 if q_cur == "high" else 2)
                cast_ent_sec = (not _settings.is_android()) and q_cur in ("high", "ultra")
                for slx, sly, s_reach, s_int in sec_lights[:max_sec]:
                    self._cast_obstacle_shadows(
                        slx,
                        sly,
                        room.obstacles,
                        shadow_reach=s_reach,
                        intensity=s_int,
                        entity_casters=ent_casters if cast_ent_sec else None,
                    )

        for idx, (tx, ty) in enumerate(room.torch_positions):
            tf = 0.90 + 0.10 * math.sin(q_t * 0.17 + idx * 1.9)
            self._blit_light(tx, ty, 198.0 * tf, int(156 * tf))

        for obs in room.obstacles:
            if obs.alive and obs.kind == "brazier":
                bf = 0.92 + 0.08 * math.sin(q_t * 0.23 + obs.rect.x * 0.05)
                self._blit_light(obs.rect.centerx, obs.rect.centery, 180.0 * bf, int(148 * bf))

        for door in room.doors.values():
            if not door.secret or door.opened:
                self._blit_light(door.rect.centerx, door.rect.centery, 118.0, 72)

        for mon in getattr(room, "monoliths", ()):
            if mon.alive:
                m_pulse = 0.88 + 0.12 * math.sin(q_t * 0.11)
                self._blit_light(mon.x, mon.y - 8, 180.0 * m_pulse, 158)

        for tot in getattr(room, "combat_totems", ()):
            if getattr(tot, "alive", False):
                t_pulse = 0.85 + 0.15 * math.sin(q_t * 0.27 + getattr(tot, "x", 0.0) * 0.03)
                self._blit_light(tot.x, tot.y - 6, 130.0 + 35.0 * t_pulse, int(138 * (0.85 + 0.15 * t_pulse)))

        altar_pos = getattr(room, "oath_altar_pos", None)
        if altar_pos is not None:
            ax_p, ay_p = altar_pos
            a_pulse = 0.90 + 0.10 * math.sin(q_t * 0.14)
            self._blit_light(ax_p, ay_p - 6, 146.0 * a_pulse, int(122 * a_pulse))

        for ped in room.pedestals:
            if ped.alive:
                self._blit_light(ped.x, ped.y - 8, 130.0, 116)

        if extra_lights:
            max_extra = 10 if _settings.is_android() else 28
            blitted = 0
            for lx, ly, lrad, lalpha in extra_lights:
                if blitted >= max_extra:
                    break
                r_eff = max(85.0, lrad * 1.25)
                if lx + r_eff < 0.0 or lx - r_eff > self.width or ly + r_eff < 0.0 or ly - r_eff > self.height:
                    continue
                self._blit_light(lx, ly, r_eff, int(clamp(lalpha * 0.78, 42, 195)))
                blitted += 1

        if cfg.get("vignette", True):
            vig_mult = float(cfg.get("vignette_mult", 1.0))
            vig_str = int(clamp((98 - 22 * min(1.0, fuel)) * vig_mult, 44, 152))
            self.light_buf.blit(_vignette_surf(self.lw, self.lh, vig_str), (0, 0))

        mult_flag = _blend_mult_flag()
        if self.lw == self.width and self.lh == self.height:
            screen.blit(self.light_buf, (0, 0), special_flags=mult_flag)
        else:
            use_smooth = self._is_ultra_pc() or (
                bool(cfg.get("smooth_scale", True))
                and not _settings.is_android()
                and self.lw * 2 <= self.width
            )
            scale_fn = pygame.transform.smoothscale if use_smooth else pygame.transform.scale
            if _can_scale_into(self.light_buf, self._scaled_light, (self.width, self.height)):
                try:
                    scale_fn(self.light_buf, (self.width, self.height), self._scaled_light)
                except Exception:
                    self._scaled_light = scale_fn(self.light_buf, (self.width, self.height))
            else:
                self._scaled_light = scale_fn(self.light_buf, (self.width, self.height))
            screen.blit(self._scaled_light, (0, 0), special_flags=mult_flag)

        if cfg.get("bloom", False) and not preview_mode:
            # Premultiplied black-edged RGB Gaussian bloom: preserves rich atmospheric darks without white circles
            add_flag = _blend_add_flag()
            p_bloom = _bloom_light_surf(74, 18)
            screen.blit(
                p_bloom,
                (int(round(focus_x - p_bloom.get_width() * 0.5)), int(round(focus_y - p_bloom.get_height() * 0.5))),
                special_flags=add_flag,
            )
            t_outer = _bloom_light_surf(56, 26)
            t_core = _bloom_light_surf(24, 20)
            hw_o, hh_o = t_outer.get_width() * 0.5, t_outer.get_height() * 0.5
            hw_c, hh_c = t_core.get_width() * 0.5, t_core.get_height() * 0.5
            for tx, ty in room.torch_positions:
                screen.blit(t_outer, (int(round(tx - hw_o)), int(round(ty - hh_o))), special_flags=add_flag)
                screen.blit(t_core, (int(round(tx - hw_c)), int(round(ty - hh_c))), special_flags=add_flag)
            for obs in room.obstacles:
                if obs.alive and obs.kind == "brazier":
                    bx, by = obs.rect.centerx, obs.rect.centery
                    screen.blit(t_outer, (int(round(bx - hw_o)), int(round(by - hh_o))), special_flags=add_flag)
                    screen.blit(t_core, (int(round(bx - hw_c)), int(round(by - hh_c))), special_flags=add_flag)
            m_bloom = _bloom_light_surf(46, 18)
            hw_m, hh_m = m_bloom.get_width() * 0.5, m_bloom.get_height() * 0.5
            for mon in getattr(room, "monoliths", ()):
                if mon.alive:
                    screen.blit(m_bloom, (int(round(mon.x - hw_m)), int(round(mon.y - 8 - hh_m))), special_flags=add_flag)
            for ped in getattr(room, "pedestals", ()):
                if ped.alive:
                    screen.blit(m_bloom, (int(round(ped.x - hw_m)), int(round(ped.y - 10 - hh_m))), special_flags=add_flag)
            t_bloom = _bloom_light_surf(42, 20)
            hw_t, hh_t = t_bloom.get_width() * 0.5, t_bloom.get_height() * 0.5
            for tot in getattr(room, "combat_totems", ()):
                if getattr(tot, "alive", False):
                    screen.blit(t_bloom, (int(round(tot.x - hw_t)), int(round(tot.y - 6 - hh_t))), special_flags=add_flag)
            altar_pos = getattr(room, "oath_altar_pos", None)
            if altar_pos is not None:
                ax_p, ay_p = altar_pos
                screen.blit(t_bloom, (int(round(ax_p - hw_t)), int(round(ay_p - 6 - hh_t))), special_flags=add_flag)

        if cfg.get("god_rays", False) and self._is_ultra_pc() and not preview_mode:
            add_flag = _blend_add_flag()
            rays = _get_god_rays_surf(self.width, self.height)
            sway_x = int(round(math.sin(time_acc * 0.022) * 18.0))
            screen.blit(rays, (sway_x, 0), special_flags=add_flag)

        if cfg.get("film_grain", False) and self._is_ultra_pc() and not preview_mode:
            add_flag = _blend_add_flag()
            tile = _get_film_grain_surf(int(time_acc * 0.25) % 3)
            tw, th = tile.get_size()
            ox = -int((time_acc * 11) % tw) // 2
            oy = -int((time_acc * 7) % th) // 2
            for gy in range(oy, self.height, th * 2):
                for gx in range(ox, self.width, tw * 2):
                    screen.blit(tile, (gx, gy), special_flags=add_flag)
