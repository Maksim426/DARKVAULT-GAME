import ast
import os
import sys
import types
import unittest

ROOT_DIR = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
GAME_DIR = os.path.join(ROOT_DIR, "GAME")
if GAME_DIR not in sys.path:
    sys.path.insert(0, GAME_DIR)


def _install_pygame_stub():
    if "pygame" in sys.modules:
        return sys.modules["pygame"]

    pg = types.ModuleType("pygame")
    pg.SRCALPHA = 65536
    pg.BLEND_MULT = 3
    pg.BLEND_ADD = 1
    pg.K_w = 119
    pg.K_s = 115
    pg.K_a = 97
    pg.K_d = 100
    pg.K_UP = 1073741906
    pg.K_DOWN = 1073741905
    pg.K_LEFT = 1073741904
    pg.K_RIGHT = 1073741903
    pg.K_LSHIFT = 1073742049
    pg.K_f = 102
    pg.K_v = 118
    pg.K_x = 120
    pg.K_e = 101
    pg.K_SPACE = 32
    pg.K_TAB = 9

    class Rect:
        def __init__(self, x=0, y=0, w=0, h=0):
            if hasattr(x, "__len__") and len(x) == 4:
                x, y, w, h = x
            self.x = int(x)
            self.y = int(y)
            self.w = int(w)
            self.h = int(h)

        @property
        def width(self):
            return self.w

        @property
        def height(self):
            return self.h

        @property
        def left(self):
            return self.x

        @property
        def right(self):
            return self.x + self.w

        @property
        def top(self):
            return self.y

        @property
        def bottom(self):
            return self.y + self.h

        @property
        def centerx(self):
            return self.x + self.w // 2

        @property
        def centery(self):
            return self.y + self.h // 2

        @property
        def center(self):
            return (self.centerx, self.centery)

        @property
        def topleft(self):
            return (self.x, self.y)

        def inflate(self, dw, dh):
            return Rect(self.x - dw // 2, self.y - dh // 2, self.w + dw, self.h + dh)

        def collidepoint(self, px, py=None):
            if py is None:
                px, py = px
            return self.x <= px < self.x + self.w and self.y <= py < self.y + self.h

        def colliderect(self, other):
            return (
                self.x < other.x + other.w
                and self.x + self.w > other.x
                and self.y < other.y + other.h
                and self.y + self.h > other.y
            )

    class Surface:
        def __init__(self, size, flags=0):
            self._w = max(1, int(size[0]))
            self._h = max(1, int(size[1]))
            self._flags = flags
            self._pixels = {}

        def get_size(self):
            return (self._w, self._h)

        def get_width(self):
            return self._w

        def get_height(self):
            return self._h

        def get_bitsize(self):
            return 32

        def convert(self):
            return self

        def convert_alpha(self):
            return self

        def fill(self, color, rect=None, special_flags=0):
            return Rect(0, 0, self._w, self._h)

        def blit(self, source, dest, area=None, special_flags=0):
            return Rect(0, 0, source.get_width(), source.get_height())

        def set_at(self, pos, color):
            self._pixels[(int(pos[0]), int(pos[1]))] = color

        def get_clip(self):
            return Rect(0, 0, self._w, self._h)

        def set_clip(self, rc):
            pass

    pg.Rect = Rect
    pg.Surface = Surface

    display = types.ModuleType("pygame.display")
    display.get_init = lambda: False
    display.get_surface = lambda: None
    pg.__path__ = []
    pg.display = display
    sys.modules["pygame.display"] = display

    draw = types.ModuleType("pygame.draw")
    draw.rect = lambda *a, **kw: Rect(0, 0, 1, 1)
    draw.line = lambda *a, **kw: Rect(0, 0, 1, 1)
    draw.circle = lambda *a, **kw: Rect(0, 0, 1, 1)
    draw.ellipse = lambda *a, **kw: Rect(0, 0, 1, 1)
    draw.polygon = lambda *a, **kw: Rect(0, 0, 1, 1)
    draw.aaline = lambda *a, **kw: Rect(0, 0, 1, 1)
    draw.aalines = lambda *a, **kw: Rect(0, 0, 1, 1)
    pg.draw = draw
    sys.modules["pygame.draw"] = draw

    gfxdraw = types.ModuleType("pygame.gfxdraw")
    gfxdraw.filled_circle = lambda *a, **kw: None
    gfxdraw.aacircle = lambda *a, **kw: None
    gfxdraw.filled_ellipse = lambda *a, **kw: None
    gfxdraw.aaellipse = lambda *a, **kw: None
    gfxdraw.filled_polygon = lambda *a, **kw: None
    gfxdraw.aapolygon = lambda *a, **kw: None
    pg.gfxdraw = gfxdraw
    sys.modules["pygame.gfxdraw"] = gfxdraw

    transform = types.ModuleType("pygame.transform")
    transform.scale = lambda s, size, dst=None: dst if dst is not None else Surface(size, s._flags)
    transform.smoothscale = lambda s, size, dst=None: dst if dst is not None else Surface(size, s._flags)
    pg.transform = transform
    sys.modules["pygame.transform"] = transform

    image = types.ModuleType("pygame.image")
    image.frombytes = lambda data, size, fmt: Surface(size, pg.SRCALPHA)
    image.fromstring = lambda data, size, fmt: Surface(size, pg.SRCALPHA)
    pg.image = image
    sys.modules["pygame.image"] = image

    font_mod = types.ModuleType("pygame.font")
    font_mod.Font = lambda *a, **kw: types.SimpleNamespace(
        render=lambda *fa, **fkw: Surface((12, 12), pg.SRCALPHA),
        size=lambda txt: (len(str(txt)) * 8, 12),
    )
    pg.font = font_mod
    sys.modules["pygame.font"] = font_mod

    mixer = types.ModuleType("pygame.mixer")
    mixer.get_init = lambda: None
    pg.mixer = mixer
    sys.modules["pygame.mixer"] = mixer

    sys.modules["pygame"] = pg
    return pg


class TestGamePerfAndItchWorkflow(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        _install_pygame_stub()
        import settings
        import room
        import sound

        cls.settings = settings
        cls.room = room
        cls.sound = sound

    def test_prewarm_populates_common_caches_and_quantizes(self):
        self.settings.clear_render_caches(include_text=False)
        self.settings.prewarm_common_render_caches(view_w=1280, light_w=480, light_h=270)
        self.assertGreater(len(self.settings._RADIAL_LIGHT_CACHE), 0)
        self.assertGreater(len(self.settings._SHADOW_CACHE), 0)
        self.assertGreater(len(self.settings._PARTICLE_CACHE), 0)
        self.assertGreater(len(self.settings._DISC_CACHE), 0)
        self.assertGreater(len(self.settings._VIGNETTE_CACHE), 0)

        # Quantization avoids unique surface rebuilds on slight flicker oscillations
        s1 = self.settings.get_radial_light_surf(197.0, 151)
        s2 = self.settings.get_radial_light_surf(199.0, 156)
        self.assertIs(s1, s2)

        p1 = self.settings.get_particle_surf(2, 232, 170)
        p2 = self.settings.get_particle_surf(2, 238, 185)
        self.assertIs(p1, p2)

    def test_wide_backdrop_strip_caching(self):
        pg = sys.modules["pygame"]
        screen = pg.Surface((1600, 720))
        self.room._WIDE_BACKDROP_CACHE.clear()
        self.room.draw_wide_backdrop(screen, 1600, 160, {"bg": (8, 8, 8), "wall": (14, 14, 14), "wall_top": (30, 30, 30), "wall_trim": (74, 74, 74)}, extra_pad=32)
        self.assertEqual(len(self.room._WIDE_BACKDROP_CACHE), 1)

    def test_sound_pcm_yield_synthesis(self):
        bank = object.__new__(self.sound.SoundBank)
        bank._sample_rate = 22050
        bank._mixer_channels = 2
        pcm = bank._render_music_pcm("menu", yield_sleep=0.0001)
        self.assertIsInstance(pcm, bytes)
        self.assertGreater(len(pcm), 1000)

    def test_ast_cache_preservation_and_preview_throttling(self):
        with open(os.path.join(GAME_DIR, "main.py"), "r", encoding="utf-8") as fh:
            main_src = fh.read()
        with open(os.path.join(GAME_DIR, "saves.py"), "r", encoding="utf-8") as fh:
            saves_src = fh.read()

        main_tree = ast.parse(main_src)
        saves_tree = ast.parse(saves_src)

        def _find_func(tree, name):
            for node in ast.walk(tree):
                if isinstance(node, ast.FunctionDef) and node.name == name:
                    return node
            return None

        gen_floor = _find_func(main_tree, "_generate_floor")
        self.assertIsNotNone(gen_floor)
        gen_calls = [
            getattr(n.func, "id", "")
            for n in ast.walk(gen_floor)
            if isinstance(n, ast.Call)
        ]
        self.assertNotIn("clear_render_caches", gen_calls)
        self.assertIn("self._prewarm_floor_assets" if False else "_prewarm_floor_assets", [
            getattr(n.func, "attr", getattr(n.func, "id", ""))
            for n in ast.walk(gen_floor)
            if isinstance(n, ast.Call)
        ])

        load_slot = _find_func(saves_tree, "load_run_from_slot")
        self.assertIsNotNone(load_slot)
        load_calls = [
            getattr(n.func, "id", "")
            for n in ast.walk(load_slot)
            if isinstance(n, ast.Call)
        ]
        self.assertNotIn("clear_render_caches", load_calls)

        ret_menu = _find_func(main_tree, "_return_to_menu")
        self.assertIsNotNone(ret_menu)
        self.assertIn("BLEND_MULT", main_src)
        self.assertIn("invalidate_cache", main_src)

    def test_itch_workflow_security_and_channels(self):
        wf_path = os.path.join(ROOT_DIR, ".github", "workflows", "build-installers.yml")
        with open(wf_path, "r", encoding="utf-8") as fh:
            wf = fh.read()
        self.assertNotIn("\t", wf)
        self.assertNotIn("MheRIQC1YyHkVuX7kuyjDdyrTFvWv79T4ooEBEn4", wf)
        self.assertIn("secrets.BUTLER_API_KEY", wf)
        self.assertIn("maksim426/darkvault-game:windows", wf)
        for chan in (
            "maksim426/darkvault-game:windows",
            "maksim426/darkvault-game:linux",
            "maksim426/darkvault-game:linux-deb",
            "maksim426/darkvault-game:linux-tar-gz",
            "maksim426/darkvault-game:android",
        ):
            self.assertIn(chan, wf)

    def test_alpha_2_0_version_author_and_localization(self):
        import i18n
        import tempfile
        import build_common

        self.assertEqual(self.settings.GAME_VERSION, "Alpha 2.7")
        self.assertEqual(self.settings.APP_AUTHOR, "WeaveNode Lab")
        self.assertIn("Alpha 2.7", self.settings.TITLE)
        self.assertEqual(i18n.TEXTS["ru"]["alpha_badge"], "АЛЬФА 2.7")
        self.assertEqual(i18n.TEXTS["en"]["alpha_badge"], "ALPHA 2.7")
        for key in ("loading_prepare", "loading_layout", "loading_rooms", "loading_optimize"):
            self.assertIn(key, i18n.TEXTS["ru"])
            self.assertIn(key, i18n.TEXTS["en"])

        for rel in ("buildozer.spec", os.path.join("Android installer", "buildozer.spec")):
            spec_path = os.path.join(ROOT_DIR, rel)
            with open(spec_path, "r", encoding="utf-8") as fh:
                spec_txt = fh.read()
            self.assertIn("version = 2.7.0", spec_txt)

        with tempfile.TemporaryDirectory() as tmp:
            vf = os.path.join(tmp, "ver.txt")
            build_common.generate_windows_version_file(vf)
            with open(vf, "r", encoding="utf-8") as fh:
                vtxt = fh.read()
            self.assertIn("WeaveNode Lab", vtxt)
            self.assertIn("2.7.0-alpha", vtxt)
            self.assertIn("(2, 7, 0, 0)", vtxt)

    def test_resolve_display_metrics_resolution_binding(self):
        # Auto windowed on 1920x1080 preserves 16:9 within desktop bounds
        m_auto = self.settings.resolve_display_metrics((1920, 1080), None, "auto", fullscreen=False, android=False)
        self.assertEqual(m_auto["mode_size"], (1280, 720))
        self.assertEqual(m_auto["view_width"], 1280)

        # Clamping on small 1366x768 monitor preserves 16:9 aspect ratio inside usable area
        m_small = self.settings.resolve_display_metrics((1366, 768), (1920, 1080), "auto", fullscreen=False, android=False)
        mw, mh = m_small["mode_size"]
        self.assertLessEqual(mw, 1334)
        self.assertLessEqual(mh, 704)
        self.assertAlmostEqual(mw / float(mh), 16.0 / 9.0, delta=0.02)
        self.assertEqual(m_small["view_width"], 1280)

        # Fullscreen uses native (0, 0) instead of modesetting, while binding view_width to explicit resolution
        m_fs_169 = self.settings.resolve_display_metrics((2560, 1080), (1280, 720), "auto", fullscreen=True, android=False)
        self.assertEqual(m_fs_169["mode_size"], (0, 0))
        self.assertEqual(m_fs_169["view_width"], 1280)
        self.assertEqual(
            self.settings.compute_wide_view_width(2560, 1080, resolution_choice=(1280, 720), wide_mode="auto"),
            1280,
        )

        # Fullscreen auto on 21:9 adapts widescreen view_width
        m_fs_wide = self.settings.resolve_display_metrics((2560, 1080), None, "auto", fullscreen=True, android=False)
        self.assertEqual(m_fs_wide["mode_size"], (0, 0))
        self.assertGreater(m_fs_wide["view_width"], 1280)

        # Wide mode override forces widescreen ratio
        m_20_9 = self.settings.resolve_display_metrics((1920, 1080), (1920, 1080), "20:9", fullscreen=False, android=False)
        self.assertEqual(m_20_9["view_width"], 1600)

    def test_dungeon_generator_reports_loading_progress(self):
        from dungeon import DungeonGenerator

        events = []
        gen = DungeonGenerator(floor_level=1, seed="DV-TEST-12", game_mode="classic")
        rooms = gen.generate_floor(progress_cb=lambda frac, stage, detail="": events.append((frac, stage, detail)))
        self.assertGreater(len(rooms), 3)
        self.assertGreater(len(events), 2)
        fracs = [e[0] for e in events]
        self.assertEqual(fracs, sorted(fracs))
        self.assertGreaterEqual(fracs[-1], 0.99)

    def test_pre_level_loading_screen_and_display_ast(self):
        with open(os.path.join(GAME_DIR, "main.py"), "r", encoding="utf-8") as fh:
            main_src = fh.read()
        tree = ast.parse(main_src)
        game_cls = next(
            (node for node in ast.walk(tree) if isinstance(node, ast.ClassDef) and node.name == "Game"),
            None,
        )
        self.assertIsNotNone(game_cls)

        def _find_method(name):
            for node in game_cls.body:
                if isinstance(node, ast.FunctionDef) and node.name == name:
                    return node
            return None

        init_fn = _find_method("__init__")
        self.assertIsNotNone(init_fn)
        init_src = ast.get_source_segment(main_src, init_fn)
        self.assertIn("LightingSystem(BASE_WIDTH, SCREEN_HEIGHT)", init_src)
        self.assertIn("self._scaled_mode = False", init_src)

        pres_fn = _find_method("_present_frame")
        self.assertIsNotNone(pres_fn)
        self.assertNotIn("_present_scale_buf", ast.get_source_segment(main_src, pres_fn))

        gen_fn = _find_method("_generate_floor")
        gen_src = ast.get_source_segment(main_src, gen_fn)
        self.assertIn('"loading_prepare"', gen_src)
        self.assertLess(gen_src.index('"loading_prepare"'), gen_src.index("DungeonGenerator("))
        self.assertIn("self._prewarm_floor_assets", gen_src)
        self.assertIn("self._drain_clock()", gen_src)

    def test_boss_scaled_sprite_cache_quantization(self):
        import bosses

        bosses._BOSS_SCALED_CACHE.clear()
        pg = sys.modules["pygame"]
        surf = pg.Surface((320, 240))
        bosses.draw_boss_visual(surf, "monstro", 160, 120, 28, style=0, lum=210, scale_x=1.14, scale_y=0.88)
        count_after_first = len(bosses._BOSS_SCALED_CACHE)
        bosses.draw_boss_visual(surf, "monstro", 160, 120, 28, style=0, lum=212, scale_x=1.142, scale_y=0.882)
        self.assertEqual(len(bosses._BOSS_SCALED_CACHE), count_after_first)


if __name__ == "__main__":
    unittest.main()
