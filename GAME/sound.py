import array
import math
import os
import random
import sys
import threading
import time
import pygame
import settings as _settings
from settings import GAME_SETTINGS, clamp

COMPUTER_TRACKS = [
    {"id": "signal_01", "i18n": "comp_track_0", "bpm": 92.0},
    {"id": "ash_fm", "i18n": "comp_track_1", "bpm": 112.0},
    {"id": "crypt_84", "i18n": "comp_track_2", "bpm": 104.0},
    {"id": "eclipse_wav", "i18n": "comp_track_3", "bpm": 78.0},
    {"id": "monolith_fm", "i18n": "comp_track_4", "bpm": 86.0},
    {"id": "glass_vault", "i18n": "comp_track_5", "bpm": 98.0},
    {"id": "iron_march", "i18n": "comp_track_6", "bpm": 126.0},
    {"id": "velvet_rain", "i18n": "comp_track_7", "bpm": 74.0},
]

_LUT_SIZE = 2048
_LUT_MASK = _LUT_SIZE - 1
_SIN_LUT = [math.sin(2.0 * math.pi * i / _LUT_SIZE) for i in range(_LUT_SIZE)]
_RAD_TO_LUT = _LUT_SIZE / (2.0 * math.pi)
_NOISE_RNG = random.Random(42069)
_NOISE_LUT = [_NOISE_RNG.uniform(-1.0, 1.0) for _ in range(4096)]
_NOISE_MASK = 4095
_AUDIO_CACHE_VER = 4


def _audio_cache_dir():
    try:
        fn = getattr(_settings, "get_user_data_dir", None)
        base = fn() if callable(fn) else os.path.join(os.path.expanduser("~"), ".darkvault")
        d = os.path.join(base, "audio_cache")
        os.makedirs(d, exist_ok=True)
        return d
    except Exception:
        return ""


def _read_cached_pcm(cache_name):
    cdir = _audio_cache_dir()
    if not cdir:
        return None
    p = os.path.join(cdir, cache_name)
    try:
        if os.path.isfile(p) and os.path.getsize(p) > 64:
            with open(p, "rb") as fh:
                return fh.read()
    except Exception:
        pass
    return None


def _write_cached_pcm(cache_name, data):
    if not data:
        return
    cdir = _audio_cache_dir()
    if not cdir:
        return
    p = os.path.join(cdir, cache_name)
    tmp = f"{p}.tmp"
    try:
        with open(tmp, "wb") as fh:
            fh.write(data)
        try:
            os.replace(tmp, p)
        except OSError:
            pass
    except Exception:
        try:
            if os.path.exists(tmp):
                os.remove(tmp)
        except Exception:
            pass


def _mono_to_pcm_bytes(mono_buf, channels):
    if channels >= 2:
        st = array.array("h", [0]) * (len(mono_buf) * 2)
        st[0::2] = mono_buf
        st[1::2] = mono_buf
        return st.tobytes()
    return mono_buf.tobytes()


class SoundBank:
    def __init__(self):
        self.sounds = {}
        self.enabled = False
        self._last_play = {}
        self._music_tracks = {}
        self._computer_tracks = {}
        self._music_pcm = {}
        self._computer_pcm = {}
        self._pending_music = set()
        self._pending_computer = set()
        self._priority_computer = []
        self._priority_music = []
        self._lock = threading.Lock()
        self._prewarm_event = threading.Event()
        self._music_channel = None
        self._computer_channel = None
        self._music_mode = "none"
        self._active_music_track = 0
        self._music_playing_ready = False
        self._computer_track_idx = -1
        self._computer_playing = False
        self._computer_gain = 0.0
        self._pending_target_computer_idx = None
        self._pending_target_music_key = None
        self._sample_rate = 22050
        self._mixer_channels = 2
        try:
            if not pygame.mixer.get_init():
                try:
                    pygame.mixer.init(frequency=self._sample_rate, size=-16, channels=2, buffer=512)
                except Exception:
                    pygame.mixer.init(frequency=self._sample_rate, size=-16, channels=1, buffer=512)
            init_info = pygame.mixer.get_init()
            if init_info and len(init_info) >= 3:
                self._sample_rate = int(init_info[0]) or 22050
                self._mixer_channels = max(1, int(init_info[2]))
            try:
                if hasattr(pygame.mixer, "set_num_channels"):
                    pygame.mixer.set_num_channels(16)
                if hasattr(pygame.mixer, "set_reserved"):
                    pygame.mixer.set_reserved(2)
                if hasattr(pygame.mixer, "Channel"):
                    self._music_channel = pygame.mixer.Channel(0)
                    self._computer_channel = pygame.mixer.Channel(1)
            except Exception:
                self._music_channel = None
                self._computer_channel = None
            self.enabled = True
            self._build_all()
            self._start_prewarm_thread()
        except Exception:
            self.enabled = False

    def _start_prewarm_thread(self):
        t = threading.Thread(target=self._prewarm_worker, name="darkvault-audio-prewarm", daemon=True)
        t.start()

    def _prewarm_worker(self):
        default_music = ["menu", "combat", "exploration", "boss", "sanctuary", "vault_secret", "forge", "cathedral", "abyss"]
        default_comp = list(range(len(COMPUTER_TRACKS)))
        idx_m = 0
        idx_c = 0
        # Defer background synthesis briefly so boot loading and first menu frames stay at full FPS.
        self._prewarm_event.wait(timeout=0.50)
        self._prewarm_event.clear()
        while True:
            task_kind = None
            task_val = None
            is_priority = False
            audio_on = bool(GAME_SETTINGS.get("sound_enabled", True)) and bool(GAME_SETTINGS.get("music_enabled", True))
            with self._lock:
                while self._priority_computer:
                    cand = self._priority_computer.pop(0)
                    if cand not in self._computer_pcm and cand not in self._computer_tracks:
                        task_kind, task_val, is_priority = "comp", cand, True
                        self._pending_computer.add(cand)
                        break
                if task_kind is None:
                    while self._priority_music:
                        cand = self._priority_music.pop(0)
                        if cand not in self._music_pcm and cand not in self._music_tracks:
                            task_kind, task_val, is_priority = "music", cand, True
                            self._pending_music.add(cand)
                            break
                if task_kind is None and audio_on:
                    while idx_m < len(default_music):
                        cand = default_music[idx_m]
                        idx_m += 1
                        if cand not in self._music_pcm and cand not in self._music_tracks and cand not in self._pending_music:
                            task_kind, task_val = "music", cand
                            self._pending_music.add(cand)
                            break
                if task_kind is None and audio_on:
                    while idx_c < len(default_comp):
                        cand = default_comp[idx_c]
                        idx_c += 1
                        if cand not in self._computer_pcm and cand not in self._computer_tracks and cand not in self._pending_computer:
                            task_kind, task_val = "comp", cand
                            self._pending_computer.add(cand)
                            break
            if task_kind is None:
                # Wait cleanly until new priority request or audio re-enabled; exit once all baked.
                self._prewarm_event.wait(timeout=0.75)
                self._prewarm_event.clear()
                with self._lock:
                    all_m = all((m in self._music_pcm or m in self._music_tracks) for m in default_music)
                    all_c = all((c in self._computer_pcm or c in self._computer_tracks) for c in default_comp)
                    if all_m and all_c and not self._priority_computer and not self._priority_music:
                        return
                continue
            ys = 0.0005 if is_priority else 0.008
            try:
                if task_kind == "music":
                    pcm = self._render_music_pcm(task_val, yield_sleep=ys)
                    with self._lock:
                        self._music_pcm[task_val] = pcm
                        self._pending_music.discard(task_val)
                else:
                    pcm_or_path = self._render_computer_pcm(task_val, yield_sleep=ys)
                    with self._lock:
                        self._computer_pcm[task_val] = pcm_or_path
                        self._pending_computer.discard(task_val)
                if not is_priority:
                    time.sleep(0.06)
            except Exception:
                with self._lock:
                    if task_kind == "music":
                        self._pending_music.discard(task_val)
                    else:
                        self._pending_computer.discard(task_val)

    def _samples_to_sound(self, mono_buf):
        return pygame.mixer.Sound(buffer=_mono_to_pcm_bytes(mono_buf, self._mixer_channels))

    def _synth(
        self,
        duration,
        freq_start,
        freq_end,
        volume=0.22,
        wave="sine",
        noise=0.0,
        harmonics=None,
        attack=0.02,
        decay_pow=1.5,
        vib_hz=0.0,
        vib_depth=0.0,
        sub_mix=0.0,
        lp_alpha=1.0,
    ):
        sr = self._sample_rate
        n = max(1, int(sr * duration))
        buf = array.array("h", [0]) * n
        phase = 0.0
        sub_phase = 0.0
        lut = _SIN_LUT
        mask = _LUT_MASK
        nz_lut = _NOISE_LUT
        nz_mask = _NOISE_MASK
        lut_per_sr = _LUT_SIZE / float(sr)
        inv_lut = 1.0 / _LUT_SIZE
        inv_n = 1.0 / n
        atk_n = max(1, int(n * attack))
        inv_atk = 1.0 / atk_n
        inv_dec = 1.0 / max(1, n - atk_n)
        lp_state = 0.0
        nz_off = int(freq_start * 13 + freq_end * 7) & nz_mask
        harms = harmonics or ()
        vib_step = vib_hz * lut_per_sr

        for i in range(n):
            t = i * inv_n
            freq = freq_start + (freq_end - freq_start) * t
            if vib_hz > 0.0:
                freq *= 1.0 + lut[int(i * vib_step) & mask] * vib_depth
            if freq < 20.0:
                freq = 20.0
            phase += freq * lut_per_sr
            ip = int(phase) & mask
            if wave == "square":
                val = 1.0 if lut[ip] >= 0.0 else -1.0
            elif wave == "saw":
                val = 2.0 * (ip * inv_lut) - 1.0
            elif wave == "tri":
                p = ip * inv_lut
                val = 4.0 * p - 1.0 if p < 0.5 else 3.0 - 4.0 * p
            else:
                val = lut[ip]

            for mult, amp in harms:
                val += lut[int(phase * mult) & mask] * amp

            if sub_mix > 0.0:
                sub_phase += (freq * 0.5) * lut_per_sr
                val = val * (1.0 - sub_mix) + lut[int(sub_phase) & mask] * sub_mix

            if noise > 0.0:
                nz = nz_lut[(i + nz_off) & nz_mask]
                val = val * (1.0 - noise) + nz * noise

            if lp_alpha < 0.999:
                lp_state += lp_alpha * (val - lp_state)
                val = lp_state

            if i < atk_n:
                env = i * inv_atk
            else:
                rem = 1.0 - (i - atk_n) * inv_dec
                if rem < 0.0:
                    rem = 0.0
                env = rem if decay_pow == 1.0 else (rem * rem if decay_pow == 2.0 else rem ** decay_pow)

            x = val * 1.15
            soft = x / (1.0 + (x if x >= 0.0 else -x) * 0.45)
            out = soft * env * volume
            sample = int(out * 32767.0)
            if sample > 32767:
                sample = 32767
            elif sample < -32767:
                sample = -32767
            buf[i] = sample
        return self._samples_to_sound(buf)

    def _synth_chord(self, notes, duration, volume=0.22, wave="tri", arpeggio_step=0.0):
        sr = self._sample_rate
        n = max(1, int(sr * duration))
        buf = array.array("h", [0]) * n
        lut = _SIN_LUT
        mask = _LUT_MASK
        lut_per_sr = _LUT_SIZE / float(sr)
        inv_lut = 1.0 / _LUT_SIZE
        phases = [0.0] * len(notes)
        incs = [freq * lut_per_sr for freq in notes]
        starts = [int(sr * arpeggio_step * idx) for idx in range(len(notes))]
        scale = 1.0 / max(1.0, len(notes) * 0.72)
        atk_den = max(1.0, sr * 0.015)

        for i in range(n):
            val = 0.0
            for idx in range(len(notes)):
                st = starts[idx]
                if i < st:
                    continue
                local_t = (i - st) / float(max(1, n - st))
                phases[idx] += incs[idx]
                ip = int(phases[idx]) & mask
                if wave == "tri":
                    p = ip * inv_lut
                    s = 4.0 * p - 1.0 if p < 0.5 else 3.0 - 4.0 * p
                elif wave == "saw":
                    s = 2.0 * (ip * inv_lut) - 1.0
                else:
                    s = lut[ip]
                s += 0.25 * lut[(ip * 2) & mask]
                local_atk = min(1.0, (i - st) / atk_den)
                rem = 1.0 - local_t
                local_env = local_atk * rem * (0.4 + 0.6 * rem)
                val += s * local_env
            x = val * scale * 1.1
            soft = x / (1.0 + (x if x >= 0.0 else -x) * 0.45)
            sample = int(soft * volume * 32767.0)
            if sample > 32767:
                sample = 32767
            elif sample < -32767:
                sample = -32767
            buf[i] = sample
        return self._samples_to_sound(buf)

    def _render_music_pcm(self, mode, yield_sleep=0.0):
        sr = self._sample_rate
        cache_key = f"music_{mode}_{sr}_{self._mixer_channels}_v{_AUDIO_CACHE_VER}.pcm"
        cached_bytes = _read_cached_pcm(cache_key)
        if cached_bytes is not None:
            return cached_bytes

        lut = _SIN_LUT
        mask = _LUT_MASK
        nz_lut = _NOISE_LUT
        nz_mask = _NOISE_MASK
        lut_per_sr = _LUT_SIZE / float(sr)
        inv_lut = 1.0 / _LUT_SIZE

        steps = 32
        if mode == "menu":
            bpm = 84.0
            bass_seq = [
                73.42, 73.42, 65.41, 65.41, 58.27, 58.27, 65.41, 55.00,
                73.42, 73.42, 87.31, 82.41, 58.27, 65.41, 55.00, 55.00,
            ]
            arp_seq = [
                293.66, 349.23, 440.00, 349.23, 261.63, 329.63, 392.00, 329.63,
                233.08, 293.66, 349.23, 293.66, 220.00, 277.18, 329.63, 277.18,
                293.66, 440.00, 523.25, 440.00, 349.23, 440.00, 587.33, 440.00,
                233.08, 349.23, 440.00, 349.23, 220.00, 329.63, 440.00, 277.18,
            ]
            bell_seq = [587.33, 0.0, 0.0, 0.0, 523.25, 0.0, 0.0, 0.0, 466.16, 0.0, 0.0, 0.0, 440.00, 0.0, 554.37, 0.0]
            vol = 0.145
            lp_k = 0.27
            echo_mix = 0.30
            hat_lvl = 0.03
            pad_ratio = 1.498
        elif mode == "boss":
            bpm = 136.0
            bass_seq = [
                73.42, 73.42, 77.78, 73.42, 65.41, 65.41, 69.30, 55.00,
                73.42, 87.31, 77.78, 73.42, 58.27, 65.41, 69.30, 55.00,
            ]
            arp_seq = [
                293.66, 311.13, 349.23, 440.00, 466.16, 440.00, 349.23, 311.13,
                293.66, 440.00, 466.16, 523.25, 440.00, 349.23, 311.13, 277.18,
                293.66, 349.23, 440.00, 587.33, 554.37, 466.16, 440.00, 349.23,
                311.13, 466.16, 523.25, 622.25, 587.33, 440.00, 349.23, 277.18,
            ]
            bell_seq = [587.33, 0.0, 622.25, 0.0, 698.46, 0.0, 587.33, 0.0, 554.37, 0.0, 587.33, 0.0, 440.00, 0.0, 554.37, 0.0]
            vol = 0.155
            lp_k = 0.34
            echo_mix = 0.24
            hat_lvl = 0.095
            pad_ratio = 1.414
        elif mode == "sanctuary":
            bpm = 76.0
            bass_seq = [
                87.31, 87.31, 73.42, 73.42, 65.41, 65.41, 82.41, 82.41,
                87.31, 87.31, 98.00, 98.00, 65.41, 73.42, 82.41, 65.41,
            ]
            arp_seq = [
                349.23, 440.00, 523.25, 0.0, 293.66, 392.00, 440.00, 0.0,
                261.63, 329.63, 392.00, 523.25, 329.63, 392.00, 493.88, 0.0,
                349.23, 523.25, 659.25, 523.25, 392.00, 493.88, 587.33, 0.0,
                261.63, 392.00, 440.00, 523.25, 329.63, 440.00, 392.00, 0.0,
            ]
            bell_seq = [698.46, 0.0, 0.0, 0.0, 659.25, 0.0, 0.0, 0.0, 587.33, 0.0, 0.0, 0.0, 523.25, 0.0, 659.25, 0.0]
            vol = 0.14
            lp_k = 0.24
            echo_mix = 0.38
            hat_lvl = 0.018
            pad_ratio = 1.25
        elif mode == "exploration":
            bpm = 82.0
            bass_seq = [
                73.42, 73.42, 65.41, 65.41, 58.27, 58.27, 65.41, 55.00,
                73.42, 73.42, 82.41, 73.42, 65.41, 65.41, 55.00, 55.00,
            ]
            arp_seq = [
                293.66, 0.0, 349.23, 440.00, 0.0, 349.23, 329.63, 0.0,
                261.63, 0.0, 329.63, 392.00, 0.0, 329.63, 293.66, 0.0,
                293.66, 440.00, 523.25, 0.0, 440.00, 392.00, 349.23, 0.0,
                261.63, 392.00, 440.00, 0.0, 329.63, 293.66, 220.00, 0.0,
            ]
            bell_seq = [587.33, 0.0, 0.0, 0.0, 523.25, 0.0, 0.0, 0.0, 440.00, 0.0, 0.0, 0.0, 392.00, 0.0, 440.00, 0.0]
            vol = 0.125
            lp_k = 0.22
            echo_mix = 0.42
            hat_lvl = 0.014
            pad_ratio = 1.498
        elif mode == "vault_secret":
            bpm = 68.0
            bass_seq = [
                61.74, 61.74, 58.27, 58.27, 55.00, 55.00, 61.74, 49.00,
                61.74, 61.74, 73.42, 69.30, 55.00, 55.00, 51.91, 49.00,
            ]
            arp_seq = [
                369.99, 0.0, 440.00, 554.37, 0.0, 493.88, 0.0, 440.00,
                329.63, 0.0, 415.30, 493.88, 0.0, 440.00, 0.0, 369.99,
                369.99, 554.37, 659.25, 0.0, 587.33, 0.0, 493.88, 0.0,
                311.13, 0.0, 392.00, 466.16, 0.0, 415.30, 369.99, 0.0,
            ]
            bell_seq = [739.99, 0.0, 0.0, 0.0, 659.25, 0.0, 0.0, 587.33, 554.37, 0.0, 0.0, 0.0, 493.88, 0.0, 0.0, 0.0]
            vol = 0.13
            lp_k = 0.21
            echo_mix = 0.48
            hat_lvl = 0.008
            pad_ratio = 1.334
        elif mode == "forge":
            bpm = 122.0
            bass_seq = [
                61.74, 61.74, 61.74, 73.42, 55.00, 55.00, 65.41, 58.27,
                61.74, 61.74, 82.41, 73.42, 55.00, 49.00, 58.27, 46.25,
            ]
            arp_seq = [
                246.94, 293.66, 369.99, 293.66, 246.94, 329.63, 369.99, 293.66,
                220.00, 261.63, 329.63, 261.63, 233.08, 293.66, 349.23, 293.66,
                246.94, 369.99, 440.00, 369.99, 329.63, 369.99, 493.88, 369.99,
                220.00, 329.63, 392.00, 329.63, 233.08, 293.66, 369.99, 246.94,
            ]
            bell_seq = [493.88, 0.0, 493.88, 0.0, 440.00, 0.0, 392.00, 0.0, 369.99, 0.0, 440.00, 0.0, 466.16, 0.0, 369.99, 0.0]
            vol = 0.148
            lp_k = 0.33
            echo_mix = 0.22
            hat_lvl = 0.082
            pad_ratio = 1.498
        elif mode == "cathedral":
            bpm = 90.0
            bass_seq = [
                69.30, 69.30, 65.41, 65.41, 61.74, 61.74, 51.91, 55.00,
                69.30, 69.30, 82.41, 77.78, 61.74, 58.27, 51.91, 46.25,
            ]
            arp_seq = [
                277.18, 329.63, 415.30, 554.37, 415.30, 329.63, 415.30, 329.63,
                261.63, 311.13, 392.00, 523.25, 392.00, 311.13, 392.00, 0.0,
                246.94, 293.66, 369.99, 493.88, 369.99, 293.66, 415.30, 329.63,
                207.65, 246.94, 311.13, 415.30, 329.63, 277.18, 246.94, 0.0,
            ]
            bell_seq = [554.37, 0.0, 0.0, 0.0, 523.25, 0.0, 0.0, 0.0, 493.88, 0.0, 0.0, 0.0, 415.30, 0.0, 493.88, 0.0]
            vol = 0.142
            lp_k = 0.26
            echo_mix = 0.44
            hat_lvl = 0.036
            pad_ratio = 1.25
        elif mode == "abyss":
            bpm = 96.0
            bass_seq = [
                55.00, 55.00, 51.91, 51.91, 49.00, 49.00, 46.25, 41.20,
                55.00, 55.00, 61.74, 58.27, 49.00, 46.25, 43.65, 41.20,
            ]
            arp_seq = [
                220.00, 261.63, 311.13, 261.63, 207.65, 246.94, 311.13, 0.0,
                196.00, 233.08, 293.66, 233.08, 185.00, 220.00, 277.18, 220.00,
                220.00, 311.13, 329.63, 311.13, 246.94, 293.66, 369.99, 293.66,
                196.00, 261.63, 311.13, 261.63, 185.00, 246.94, 220.00, 0.0,
            ]
            bell_seq = [440.00, 0.0, 0.0, 466.16, 415.30, 0.0, 0.0, 0.0, 392.00, 0.0, 0.0, 369.99, 329.63, 0.0, 0.0, 0.0]
            vol = 0.145
            lp_k = 0.25
            echo_mix = 0.36
            hat_lvl = 0.055
            pad_ratio = 1.414
        else:
            bpm = 108.0
            bass_seq = [
                65.41, 65.41, 77.78, 77.78, 58.27, 58.27, 61.74, 49.00,
                65.41, 65.41, 87.31, 77.78, 58.27, 55.00, 61.74, 49.00,
            ]
            arp_seq = [
                261.63, 311.13, 392.00, 311.13, 261.63, 349.23, 392.00, 311.13,
                233.08, 293.66, 349.23, 293.66, 246.94, 293.66, 392.00, 293.66,
                261.63, 392.00, 466.16, 392.00, 349.23, 392.00, 523.25, 392.00,
                233.08, 349.23, 466.16, 349.23, 246.94, 392.00, 493.88, 392.00,
            ]
            bell_seq = [523.25, 0.0, 0.0, 0.0, 466.16, 0.0, 523.25, 0.0, 392.00, 0.0, 0.0, 0.0, 493.88, 0.0, 392.00, 0.0]
            vol = 0.135
            lp_k = 0.29
            echo_mix = 0.26
            hat_lvl = 0.062
            pad_ratio = 1.498

        step_dur = 60.0 / bpm * 0.5
        dur = steps * step_dur
        n = max(1, int(sr * dur))
        step_n = max(1, n // steps)
        inv_step_n = 1.0 / step_n
        buf = array.array("h", [0]) * n
        p_bass = 0.0
        p_arp = 0.0
        p_pad = 0.0
        p_bell = 0.0
        p_kick = 0.0
        lp = 0.0
        echo_delay = max(1, int(sr * step_dur * 1.5))
        echo_buf = [0.0] * echo_delay
        echo_pos = 0
        fade_n = 160
        arp_soft = mode in ("menu", "sanctuary")
        is_boss = (mode == "boss")
        nz_off = (len(mode) * 313) & nz_mask
        yield_mask = 2047 if yield_sleep >= 0.005 else 4095

        for i in range(n):
            if yield_sleep > 0.0 and (i & yield_mask) == yield_mask:
                time.sleep(yield_sleep)
            s_idx = i // step_n
            if s_idx >= steps:
                s_idx = steps - 1
            local_t = (i % step_n) * inv_step_n
            b_freq = bass_seq[(s_idx // 2) % len(bass_seq)]
            a_freq = arp_seq[s_idx % len(arp_seq)]
            rem = 1.0 - local_t
            rem2 = rem * rem

            p_bass += b_freq * lut_per_sr
            p_pad += (b_freq * 2.0) * lut_per_sr

            ib = int(p_bass) & mask
            bp = ib * inv_lut
            bass_val = (4.0 * bp - 1.0 if bp < 0.5 else 3.0 - 4.0 * bp) * 0.62 + lut[int(p_bass * 0.5) & mask] * 0.38
            if is_boss or mode == "abyss":
                bass_val += (2.0 * bp - 1.0) * 0.16
            bass_env = 0.52 + 0.48 * rem

            arp_val = 0.0
            if a_freq > 1.0:
                p_arp += a_freq * lut_per_sr
                arp_atk = 1.0 if local_t * 14.0 >= 1.0 else local_t * 14.0
                arp_env = arp_atk * (rem2 if arp_soft else rem * (0.4 + 0.6 * rem))
                ia = int(p_arp) & mask
                arp_val = (lut[ia] * 0.68 + lut[(ia * 2) & mask] * 0.22 + lut[(ia * 3) & mask] * 0.10) * arp_env

            # Counter-melody bell/chime on phrase B (steps 16..31)
            bell_val = 0.0
            if s_idx >= 16:
                bl_freq = bell_seq[s_idx - 16]
                if bl_freq > 1.0:
                    p_bell += bl_freq * lut_per_sr
                    ibl = int(p_bell) & mask
                    bl_env = rem2 * (1.0 if local_t * 28.0 >= 1.0 else local_t * 28.0)
                    bell_val = (lut[ibl] * 0.72 + lut[int(p_bell * 2.756) & mask] * 0.28) * bl_env * 0.24

            # Harmonic organ / choir pad
            ipad = int(p_pad) & mask
            pad_val = (
                lut[ipad] * 0.52
                + lut[int(p_pad * pad_ratio) & mask] * 0.32
                + lut[(ipad * 2) & mask] * 0.16
            ) * (0.28 if mode in ("sanctuary", "abyss", "menu") else 0.22)

            kick_val = 0.0
            do_kick = (
                (is_boss and s_idx % 2 == 0)
                or (mode == "combat" and s_idx % 4 == 0)
                or (mode == "abyss" and (s_idx % 8 == 0 or s_idx % 8 == 6))
                or (mode in ("menu", "sanctuary") and s_idx % 8 == 0)
            )
            if do_kick:
                if local_t < 0.42:
                    kt = local_t * 2.38095
                    k_freq = (104.0 if is_boss else 92.0) - 56.0 * kt
                    p_kick += k_freq * lut_per_sr
                    kr = 1.0 - kt
                    kick_val = lut[int(p_kick) & mask] * (kr * kr) * (0.42 if is_boss else 0.26)
                else:
                    p_kick = 0.0

            hat_val = 0.0
            if hat_lvl > 0.0 and local_t < 0.18:
                if (is_boss and s_idx % 2 == 1) or (s_idx % 4 == 2) or (mode == "combat" and s_idx % 2 == 1):
                    hr = 1.0 - local_t * 5.555
                    h_scale = 1.0 if s_idx % 4 == 2 else 0.5
                    hat_val = nz_lut[(i + nz_off) & nz_mask] * (hr * hr) * hat_lvl * h_scale

            delayed = echo_buf[echo_pos]
            melody_dry = arp_val * 0.40 + bell_val
            melody_wet = melody_dry + delayed * echo_mix
            echo_buf[echo_pos] = melody_wet * 0.62
            echo_pos += 1
            if echo_pos >= echo_delay:
                echo_pos = 0

            raw = bass_val * bass_env * 0.46 + melody_wet + pad_val + kick_val + hat_val
            lp += lp_k * (raw - lp)
            if i < fade_n:
                edge = i / float(fade_n)
            elif i > n - fade_n:
                edge = (n - i) / float(fade_n)
            else:
                edge = 1.0

            x = lp * 1.12
            soft = x / (1.0 + (x if x >= 0.0 else -x) * 0.45)
            sample = int(soft * vol * edge * 32767.0)
            if sample > 32767:
                sample = 32767
            elif sample < -32767:
                sample = -32767
            buf[i] = sample

        out_bytes = _mono_to_pcm_bytes(buf, self._mixer_channels)
        _write_cached_pcm(cache_key, out_bytes)
        return out_bytes

    def _load_external_music_track(self, mode):
        try:
            base_dir = getattr(sys, "_MEIPASS", os.path.dirname(os.path.abspath(__file__)))
            safe_mode = "".join(ch for ch in str(mode) if ch.isalnum() or ch in ("_", "-"))
            if not safe_mode:
                return None
            for sub in (os.path.join("audio", "music"), "audio"):
                folder = os.path.join(base_dir, sub)
                if not os.path.isdir(folder):
                    continue
                for ext in (".ogg", ".wav", ".mp3"):
                    cand = os.path.join(folder, safe_mode + ext)
                    if os.path.isfile(cand):
                        try:
                            return pygame.mixer.Sound(cand)
                        except Exception:
                            continue
        except Exception:
            return None
        return None

    def _build_music_track(self, mode):
        cached = self._music_tracks.get(mode)
        if cached is not None:
            return cached
        ext_snd = self._load_external_music_track(mode)
        if ext_snd is not None:
            self._music_tracks[mode] = ext_snd
            return ext_snd
        with self._lock:
            pcm = self._music_pcm.pop(mode, None)
        if pcm is None:
            pcm = self._render_music_pcm(mode)
        snd = pygame.mixer.Sound(buffer=pcm)
        self._music_tracks[mode] = snd
        return snd

    def _get_or_request_music_track(self, mode):
        cached = self._music_tracks.get(mode)
        if cached is not None:
            return cached
        ext_snd = self._load_external_music_track(mode)
        if ext_snd is not None:
            self._music_tracks[mode] = ext_snd
            return ext_snd
        with self._lock:
            pcm = self._music_pcm.pop(mode, None)
        if pcm is not None:
            snd = pygame.mixer.Sound(buffer=pcm)
            self._music_tracks[mode] = snd
            return snd
        with self._lock:
            if mode not in self._pending_music and mode not in self._priority_music:
                self._priority_music.insert(0, mode)
                self._prewarm_event.set()
        return None

    def _render_computer_pcm(self, track_idx, yield_sleep=0.0):
        idx = int(track_idx) % len(COMPUTER_TRACKS)
        meta = COMPUTER_TRACKS[idx]
        base_dir = getattr(sys, "_MEIPASS", os.path.dirname(os.path.abspath(__file__)))
        audio_dir = os.path.join(base_dir, "audio")
        if os.environ.get("SDL_AUDIODRIVER") != "dummy":
            for ext in (".ogg", ".wav", ".mp3"):
                cand = os.path.join(audio_dir, meta["id"] + ext)
                if os.path.exists(cand):
                    try:
                        pygame.mixer.Sound(cand)
                        return ("file", cand)
                    except Exception:
                        pass

        sr = self._sample_rate
        cache_key = f"comp_{idx}_{sr}_{self._mixer_channels}_v{_AUDIO_CACHE_VER}.pcm"
        cached_bytes = _read_cached_pcm(cache_key)
        if cached_bytes is not None:
            return ("pcm", cached_bytes)

        lut = _SIN_LUT
        mask = _LUT_MASK
        nz_lut = _NOISE_LUT
        nz_mask = _NOISE_MASK
        lut_per_sr = _LUT_SIZE / float(sr)
        inv_lut = 1.0 / _LUT_SIZE

        if idx == 0:
            bpm = 92.0
            steps = 16
            step_dur = 60.0 / bpm * 0.5
            bass_seq = [110.00, 110.00, 87.31, 87.31, 98.00, 98.00, 82.41, 98.00]
            lead_seq = [
                440.00, 523.25, 659.25, 523.25, 440.00, 0.0, 392.00, 440.00,
                349.23, 440.00, 523.25, 440.00, 392.00, 493.88, 587.33, 493.88,
            ]
            lead_wave = "sine"
            vol = 0.23
            lp_k = 0.24
        elif idx == 1:
            bpm = 112.0
            steps = 16
            step_dur = 60.0 / bpm * 0.5
            bass_seq = [69.30, 69.30, 82.41, 82.41, 61.74, 61.74, 73.42, 65.41]
            lead_seq = [
                277.18, 329.63, 415.30, 554.37, 415.30, 329.63, 415.30, 493.88,
                329.63, 415.30, 493.88, 659.25, 493.88, 415.30, 369.99, 329.63,
            ]
            lead_wave = "saw"
            vol = 0.22
            lp_k = 0.30
        elif idx == 2:
            bpm = 104.0
            steps = 16
            step_dur = 60.0 / bpm * 0.5
            bass_seq = [82.41, 82.41, 98.00, 98.00, 73.42, 73.42, 65.41, 73.42]
            lead_seq = [
                329.63, 392.00, 493.88, 659.25, 587.33, 493.88, 392.00, 493.88,
                392.00, 493.88, 587.33, 783.99, 659.25, 587.33, 493.88, 392.00,
            ]
            lead_wave = "square"
            vol = 0.21
            lp_k = 0.34
        elif idx == 3:
            bpm = 78.0
            steps = 16
            step_dur = 60.0 / bpm * 0.5
            bass_seq = [87.31, 87.31, 77.78, 77.78, 69.30, 69.30, 65.41, 77.78]
            lead_seq = [
                349.23, 0.0, 523.25, 415.30, 349.23, 0.0, 622.25, 523.25,
                311.13, 0.0, 466.16, 392.00, 311.13, 0.0, 523.25, 466.16,
            ]
            lead_wave = "tri"
            vol = 0.24
            lp_k = 0.26
        elif idx == 4:
            # Monolith FM — Dark Cathedral Organ
            bpm = 86.0
            steps = 16
            step_dur = 60.0 / bpm * 0.5
            bass_seq = [61.74, 61.74, 55.00, 55.00, 49.00, 49.00, 55.00, 46.25]
            lead_seq = [
                246.94, 293.66, 369.99, 0.0, 220.00, 277.18, 329.63, 0.0,
                196.00, 246.94, 293.66, 369.99, 329.63, 293.66, 277.18, 220.00,
            ]
            lead_wave = "organ"
            vol = 0.23
            lp_k = 0.25
        elif idx == 5:
            # Glass Vault — Chime Noir
            bpm = 98.0
            steps = 16
            step_dur = 60.0 / bpm * 0.5
            bass_seq = [73.42, 73.42, 87.31, 87.31, 65.41, 65.41, 82.41, 73.42]
            lead_seq = [
                587.33, 0.0, 698.46, 523.25, 440.00, 0.0, 659.25, 587.33,
                523.25, 0.0, 698.46, 783.99, 659.25, 0.0, 587.33, 440.00,
            ]
            lead_wave = "bell"
            vol = 0.22
            lp_k = 0.36
        elif idx == 6:
            # Iron March — Industrial Pulse
            bpm = 126.0
            steps = 16
            step_dur = 60.0 / bpm * 0.5
            bass_seq = [55.00, 55.00, 65.41, 55.00, 58.27, 58.27, 61.74, 49.00]
            lead_seq = [
                220.00, 220.00, 261.63, 329.63, 233.08, 233.08, 293.66, 261.63,
                220.00, 329.63, 349.23, 329.63, 293.66, 261.63, 246.94, 220.00,
            ]
            lead_wave = "saw"
            vol = 0.21
            lp_k = 0.35
        else:
            # Velvet Rain — Lo-Fi Nocturne Piano
            bpm = 74.0
            steps = 16
            step_dur = 60.0 / bpm * 0.5
            bass_seq = [98.00, 98.00, 82.41, 82.41, 73.42, 73.42, 87.31, 82.41]
            lead_seq = [
                392.00, 493.88, 587.33, 0.0, 329.63, 440.00, 493.88, 0.0,
                293.66, 392.00, 440.00, 523.25, 493.88, 0.0, 440.00, 392.00,
            ]
            lead_wave = "sine"
            vol = 0.24
            lp_k = 0.22

        dur = steps * step_dur
        n = max(1, int(sr * dur))
        step_n = max(1, n // steps)
        inv_step_n = 1.0 / step_n
        buf = array.array("h", [0]) * n
        p_bass = 0.0
        p_lead = 0.0
        p_harm = 0.0
        p_pad = 0.0
        p_kick = 0.0
        lp = 0.0
        echo_delay = max(1, int(sr * step_dur * 1.5))
        echo_buf = [0.0] * echo_delay
        echo_pos = 0
        fade_n = 140
        has_wow = idx in (0, 3, 7)
        hiss_amp = 0.015 if idx == 7 else (0.012 if has_wow else 0.004)
        wow_step = 0.55 * lut_per_sr
        len_bass = len(bass_seq)
        len_lead = len(lead_seq)
        nz_off = idx * 509
        yield_mask = 2047 if yield_sleep >= 0.005 else 4095

        for i in range(n):
            if yield_sleep > 0.0 and (i & yield_mask) == yield_mask:
                time.sleep(yield_sleep)
            s_idx = i // step_n
            if s_idx >= steps:
                s_idx = steps - 1
            local_t = (i % step_n) * inv_step_n
            b_freq = bass_seq[(s_idx // 2) % len_bass]
            l_freq = lead_seq[s_idx % len_lead]
            wow = 1.0 + (0.0032 * lut[int(i * wow_step) & mask] if has_wow else 0.0)

            b_step = b_freq * wow * lut_per_sr
            p_bass += b_step
            p_pad += b_step * 2.0

            bp = (int(p_bass) & mask) * inv_lut
            bass_val = (4.0 * bp - 1.0 if bp < 0.5 else 3.0 - 4.0 * bp) * 0.65 + lut[int(p_bass * 0.5) & mask] * 0.35
            rem = 1.0 - local_t
            bass_env = 0.45 + 0.55 * rem

            lead_val = 0.0
            if l_freq > 1.0:
                l_step = l_freq * wow * lut_per_sr
                p_lead += l_step
                p_harm += l_step * 1.498
                l_atk = 1.0 if local_t * 16.0 >= 1.0 else local_t * 16.0
                l_env = l_atk * rem * (0.4 + 0.6 * rem)
                il = int(p_lead) & mask
                if lead_wave == "square":
                    lv = (1.0 if lut[il] >= 0.0 else -1.0) * 0.55 + lut[il] * 0.45
                elif lead_wave == "saw":
                    lv = (2.0 * (il * inv_lut) - 1.0) * 0.62 + lut[int(p_lead * 0.5) & mask] * 0.38
                elif lead_wave == "tri":
                    tp = il * inv_lut
                    lv = (4.0 * tp - 1.0 if tp < 0.5 else 3.0 - 4.0 * tp) * 0.7 + lut[(il * 2) & mask] * 0.25
                elif lead_wave == "organ":
                    lv = lut[il] * 0.48 + lut[(il * 2) & mask] * 0.28 + lut[(il * 3) & mask] * 0.14 + lut[(il * 4) & mask] * 0.10
                elif lead_wave == "bell":
                    lv = (lut[il] * 0.66 + lut[int(p_lead * 2.756) & mask] * 0.34) * (0.45 + 0.55 * rem)
                else:
                    lv = lut[il] * 0.72 + lut[(il * 2) & mask] * 0.22 + lut[(il * 3) & mask] * 0.06
                lead_val = (lv + lut[int(p_harm) & mask] * 0.16) * l_env

            ipad = int(p_pad) & mask
            pad_val = (lut[ipad] * 0.6 + lut[int(p_pad * 1.25) & mask] * 0.4) * 0.22

            perc = 0.0
            if s_idx % 4 == 0 and local_t < 0.45:
                kt = local_t * 2.2222
                p_kick += (102.0 - 62.0 * kt) * lut_per_sr
                kr = 1.0 - kt
                perc += lut[int(p_kick) & mask] * (kr * kr) * 0.34
            else:
                p_kick = 0.0
            if (s_idx % 4 == 2 or s_idx % 2 == 1) and local_t < 0.20:
                hat_amp = 0.12 if s_idx % 4 == 2 else 0.055
                hr = 1.0 - local_t * 5.0
                perc += nz_lut[(i + nz_off) & nz_mask] * (hr * hr) * hat_amp

            delayed = echo_buf[echo_pos]
            dry = lead_val * 0.52 + delayed * 0.34
            echo_buf[echo_pos] = dry * 0.75
            echo_pos += 1
            if echo_pos >= echo_delay:
                echo_pos = 0

            tape_hiss = nz_lut[(i + nz_off + 137) & nz_mask] * hiss_amp
            raw = bass_val * bass_env * 0.44 + dry + pad_val + perc + tape_hiss
            lp += lp_k * (raw - lp)

            if i < fade_n:
                edge = i / float(fade_n)
            elif i > n - fade_n:
                edge = (n - i) / float(fade_n)
            else:
                edge = 1.0

            x = lp * 1.15
            soft = x / (1.0 + (x if x >= 0.0 else -x) * 0.45)
            sample = int(soft * vol * edge * 32767.0)
            if sample > 32767:
                sample = 32767
            elif sample < -32767:
                sample = -32767
            buf[i] = sample

        out_bytes = _mono_to_pcm_bytes(buf, self._mixer_channels)
        _write_cached_pcm(cache_key, out_bytes)
        return ("pcm", out_bytes)

    def _sound_from_computer_payload(self, idx, payload):
        kind, data = payload
        if kind == "file":
            try:
                return pygame.mixer.Sound(data)
            except Exception:
                return None
        return pygame.mixer.Sound(buffer=data)

    def _build_computer_track(self, track_idx):
        idx = int(track_idx) % len(COMPUTER_TRACKS)
        cached = self._computer_tracks.get(idx)
        if cached is not None:
            return cached
        with self._lock:
            payload = self._computer_pcm.pop(idx, None)
        if payload is None:
            payload = self._render_computer_pcm(idx)
        snd = self._sound_from_computer_payload(idx, payload)
        if snd is not None:
            self._computer_tracks[idx] = snd
        return snd

    def _get_or_request_computer_track(self, track_idx):
        idx = int(track_idx) % len(COMPUTER_TRACKS)
        cached = self._computer_tracks.get(idx)
        if cached is not None:
            return cached
        with self._lock:
            payload = self._computer_pcm.pop(idx, None)
        if payload is not None:
            snd = self._sound_from_computer_payload(idx, payload)
            if snd is not None:
                self._computer_tracks[idx] = snd
                return snd
        # Not baked yet: schedule non-blocking priority synthesis in background worker
        with self._lock:
            if idx not in self._pending_computer and idx not in self._priority_computer:
                self._priority_computer.insert(0, idx)
                self._prewarm_event.set()
        return None

    def _bgm_duck_volume(self):
        if self._computer_playing and self._computer_gain > 0.01:
            # Smoothly fade OST completely out once terminal audio is clearly audible so tracks never clash.
            return clamp(1.0 - self._computer_gain * 4.6, 0.0, 1.0)
        return 1.0

    def update_music(self, mode="none"):
        if not self.enabled:
            return
        want_on = bool(GAME_SETTINGS.get("sound_enabled", True)) and bool(GAME_SETTINGS.get("music_enabled", True))
        target = mode if (want_on and mode in ("menu", "combat", "boss", "sanctuary", "abyss")) else "none"
        m_track = int(GAME_SETTINGS.get("music_track", 0))

        def _get_track():
            if m_track > 0 and target != "none":
                return self._get_or_request_computer_track(m_track - 1)
            return self._get_or_request_music_track(target)

        bgm_vol = self._bgm_duck_volume()
        track_changed = (m_track != self._active_music_track)
        if target == self._music_mode and not track_changed:
            if target != "none" and self._music_channel is not None:
                try:
                    busy = self._music_channel.get_busy() if hasattr(self._music_channel, "get_busy") else self._music_playing_ready
                    if (not self._music_playing_ready) or (not busy):
                        trk = _get_track()
                        if trk is not None:
                            self._music_channel.stop()
                            self._music_channel.play(trk, loops=-1)
                            self._music_channel.set_volume(bgm_vol, bgm_vol)
                            self._music_playing_ready = True
                    else:
                        self._music_channel.set_volume(bgm_vol, bgm_vol)
                except Exception:
                    pass
            return
        self._music_mode = target
        self._active_music_track = m_track
        self._music_playing_ready = False
        trk = _get_track() if target != "none" else None
        if self._music_channel is None:
            return
        try:
            self._music_channel.stop()
            if trk is not None:
                self._music_channel.play(trk, loops=-1)
                self._music_channel.set_volume(bgm_vol, bgm_vol)
                self._music_playing_ready = True
        except Exception:
            pass

    def stop_computer_audio(self):
        if self._computer_playing and self._computer_channel is not None:
            try:
                self._computer_channel.stop()
            except Exception:
                pass
        self._computer_playing = False
        self._computer_track_idx = -1
        self._computer_gain = 0.0
        if self._music_channel is not None:
            try:
                self._music_channel.set_volume(1.0, 1.0)
            except Exception:
                pass

    def compute_spatial_mix(self, comp_x, comp_y, listener_x, listener_y, max_dist=580.0):
        dx = float(comp_x) - float(listener_x)
        dy = float(comp_y) - float(listener_y)
        dist = math.hypot(dx, dy)
        if dist >= max_dist:
            return 0.0, 0.0, 0.0
        gain = clamp(((1.0 - dist / float(max_dist)) ** 1.35) * 0.94, 0.08, 0.94)
        pan = clamp(dx / 340.0, -0.85, 0.85)
        left = gain * clamp(1.0 - max(0.0, pan) * 0.80, 0.16, 1.0)
        right = gain * clamp(1.0 + min(0.0, pan) * 0.80, 0.16, 1.0)
        return gain, left, right

    def update_computer_audio(
        self,
        playing,
        track_idx,
        comp_x,
        comp_y,
        listener_x,
        listener_y,
        max_dist=580.0,
    ):
        if not self.enabled:
            return
        want_on = bool(GAME_SETTINGS.get("sound_enabled", True)) and bool(GAME_SETTINGS.get("music_enabled", True))
        if not playing or not want_on:
            self.stop_computer_audio()
            return
        gain, left, right = self.compute_spatial_mix(comp_x, comp_y, listener_x, listener_y, max_dist=max_dist)
        if gain <= 0.01:
            self.stop_computer_audio()
            return
        idx = int(track_idx) % len(COMPUTER_TRACKS)
        try:
            need_play = (not self._computer_playing) or (self._computer_track_idx != idx)
            if self._computer_channel is None:
                self._get_or_request_computer_track(idx)
                return
            if not need_play and hasattr(self._computer_channel, "get_busy") and not self._computer_channel.get_busy():
                need_play = True
            if need_play:
                trk = self._get_or_request_computer_track(idx)
                if trk is None:
                    # Still synthesizing in background worker: stop old track immediately without freezing frame
                    if self._computer_playing:
                        self._computer_channel.stop()
                        self._computer_playing = False
                        self._computer_track_idx = -1
                    return
                self._computer_channel.stop()
                self._computer_channel.play(trk, loops=-1)
                self._computer_track_idx = idx
                self._computer_playing = True
            self._computer_gain = float(gain)
            self._computer_channel.set_volume(left, right)
            if self._music_channel is not None:
                bgm_vol = self._bgm_duck_volume()
                self._music_channel.set_volume(bgm_vol, bgm_vol)
        except Exception:
            pass

    def _build_all(self):
        # Core player & world SFX (layered harmonics, warmer envelopes)
        self.sounds["shoot"] = self._synth(0.085, 580, 230, 0.16, "tri", noise=0.06, harmonics=[(2.0, 0.22)], lp_alpha=0.55)
        self.sounds["hit"] = self._synth(0.095, 240, 82, 0.22, "saw", noise=0.28, sub_mix=0.30, lp_alpha=0.45)
        self.sounds["hurt"] = self._synth(0.24, 210, 58, 0.28, "saw", noise=0.26, sub_mix=0.35, vib_hz=28.0, vib_depth=0.06, lp_alpha=0.5)
        self.sounds["pickup"] = self._synth_chord([587.33, 880.0], 0.16, 0.20, "tri", arpeggio_step=0.045)
        self.sounds["item"] = self._synth_chord([293.66, 440.0, 587.33, 880.0], 0.44, 0.24, "tri", arpeggio_step=0.065)
        self.sounds["door"] = self._synth(0.22, 130, 195, 0.23, "tri", noise=0.18, sub_mix=0.45, lp_alpha=0.38)
        self.sounds["bomb"] = self._synth(0.46, 135, 32, 0.34, "saw", noise=0.68, sub_mix=0.45, decay_pow=1.7, lp_alpha=0.35)
        self.sounds["boss"] = self._synth(0.52, 108, 46, 0.30, "saw", noise=0.22, harmonics=[(1.5, 0.35)], sub_mix=0.4, lp_alpha=0.4)
        self.sounds["teleport"] = self._synth(0.14, 520, 180, 0.19, "sine", noise=0.14, harmonics=[(2.5, 0.25)], vib_hz=22.0, vib_depth=0.08)
        self.sounds["die"] = self._synth_chord([293.66, 261.63, 220.0, 146.83], 0.62, 0.26, "saw", arpeggio_step=0.09)
        self.sounds["win"] = self._synth_chord([293.66, 369.99, 440.0, 587.33, 739.99], 0.56, 0.24, "tri", arpeggio_step=0.07)
        self.sounds["dice"] = self._synth_chord([440.0, 587.33, 783.99], 0.28, 0.22, "tri", arpeggio_step=0.05)
        self.sounds["beggar"] = self._synth_chord([523.25, 659.25], 0.17, 0.20, "sine", arpeggio_step=0.05)
        self.sounds["computer_beep"] = self._synth_chord([659.25, 987.77], 0.14, 0.20, "square", arpeggio_step=0.04)
        self.sounds["computer_switch"] = self._synth(0.11, 440, 880, 0.18, "tri", noise=0.08, harmonics=[(2.0, 0.25)])

        # Melee & destructible block SFX
        self.sounds["melee_swing"] = self._synth(0.11, 460, 140, 0.22, "tri", noise=0.48, harmonics=[(2.4, 0.18)], decay_pow=1.8, lp_alpha=0.58)
        self.sounds["melee_combo"] = self._synth(0.15, 620, 165, 0.26, "saw", noise=0.42, harmonics=[(2.0, 0.28), (3.0, 0.14)], sub_mix=0.25, lp_alpha=0.62)
        self.sounds["melee_hit"] = self._synth(0.11, 210, 62, 0.27, "square", noise=0.38, sub_mix=0.42, decay_pow=1.9, lp_alpha=0.48)
        self.sounds["melee_deflect"] = self._synth(0.14, 980, 1480, 0.22, "tri", noise=0.08, harmonics=[(2.76, 0.32)], decay_pow=2.1)
        self.sounds["block_break"] = self._synth(0.19, 175, 48, 0.25, "saw", noise=0.64, sub_mix=0.35, decay_pow=1.8, lp_alpha=0.42)
        self.sounds["chest_open"] = self._synth(0.24, 320, 660, 0.24, "tri", noise=0.14, sub_mix=0.22, decay_pow=1.4, lp_alpha=0.55)
        self.sounds["bench_rest"] = self._synth(0.32, 260, 392, 0.20, "sine", noise=0.05, sub_mix=0.28, decay_pow=1.2, lp_alpha=0.36)
        self.sounds["chat_ping"] = self._synth(0.08, 620, 840, 0.14, "sine", noise=0.02, sub_mix=0.08, decay_pow=1.6, lp_alpha=0.48)
        self.sounds["haggle_ok"] = self._synth(0.22, 440, 880, 0.22, "tri", noise=0.04, sub_mix=0.18, decay_pow=1.3, lp_alpha=0.52)

        # Custom enemy attack SFX
        self.sounds["enemy_spit"] = self._synth(0.09, 340, 170, 0.14, "sine", noise=0.22, vib_hz=18.0, vib_depth=0.06, lp_alpha=0.5)
        self.sounds["enemy_dash"] = self._synth(0.14, 240, 420, 0.16, "saw", noise=0.44, decay_pow=1.6, lp_alpha=0.52)
        self.sounds["enemy_jump"] = self._synth(0.13, 180, 390, 0.16, "tri", noise=0.14, sub_mix=0.25)
        self.sounds["enemy_mortar"] = self._synth(0.18, 165, 84, 0.19, "tri", noise=0.26, sub_mix=0.45, lp_alpha=0.36)
        self.sounds["enemy_pulse"] = self._synth(0.22, 320, 140, 0.18, "sine", harmonics=[(1.5, 0.30), (2.0, 0.18)], vib_hz=14.0, vib_depth=0.10)
        self.sounds["enemy_phantom"] = self._synth(0.20, 640, 290, 0.16, "sine", noise=0.18, harmonics=[(1.41, 0.25)], vib_hz=11.0, vib_depth=0.12)
        self.sounds["enemy_bone"] = self._synth(0.10, 720, 310, 0.16, "tri", noise=0.20, harmonics=[(2.6, 0.25)], decay_pow=2.0)
        self.sounds["enemy_split"] = self._synth(0.15, 480, 740, 0.16, "tri", noise=0.12, harmonics=[(1.5, 0.28)])
        self.sounds["enemy_fuse"] = self._synth(0.18, 520, 880, 0.15, "saw", noise=0.55, lp_alpha=0.65)

        # Custom boss attack & telegraph SFX
        self.sounds["boss_windup"] = self._synth(0.26, 130, 220, 0.22, "saw", noise=0.18, harmonics=[(1.5, 0.25)], sub_mix=0.35, attack=0.18, lp_alpha=0.42)
        self.sounds["boss_roar"] = self._synth(0.58, 128, 44, 0.32, "saw", noise=0.34, harmonics=[(1.33, 0.38), (2.0, 0.20)], sub_mix=0.45, vib_hz=9.0, vib_depth=0.08, lp_alpha=0.44)
        self.sounds["boss_beam"] = self._synth(0.32, 260, 190, 0.26, "saw", noise=0.22, harmonics=[(2.0, 0.35), (3.0, 0.22)], vib_hz=26.0, vib_depth=0.05, lp_alpha=0.58)
        self.sounds["boss_mortar"] = self._synth(0.24, 150, 56, 0.26, "tri", noise=0.35, sub_mix=0.50, lp_alpha=0.34)
        self.sounds["boss_dash"] = self._synth(0.20, 190, 92, 0.24, "saw", noise=0.48, sub_mix=0.35, lp_alpha=0.46)
        self.sounds["boss_homing"] = self._synth(0.26, 420, 620, 0.20, "sine", harmonics=[(1.5, 0.32), (2.25, 0.16)], vib_hz=16.0, vib_depth=0.11)
        self.sounds["boss_slam"] = self._synth(0.36, 125, 34, 0.32, "saw", noise=0.52, sub_mix=0.55, decay_pow=1.6, lp_alpha=0.32)
        self.sounds["boss_die"] = self._synth_chord([146.83, 130.81, 98.0, 65.41], 0.68, 0.30, "saw", arpeggio_step=0.08)

        # Progression & UI SFX
        self.sounds["hero_unlock"] = self._synth_chord([293.66, 440.0, 587.33, 739.99, 880.0], 0.65, 0.26, "tri", arpeggio_step=0.07)
        self.sounds["eclipse_nova"] = self._synth_chord([146.83, 293.66, 440.0, 587.33, 880.0], 0.58, 0.30, "tri", arpeggio_step=0.03)
        self.sounds["ui_click"] = self._synth(0.045, 520, 420, 0.12, "tri", decay_pow=2.2)
        self.sounds["ui_confirm"] = self._synth_chord([440.0, 659.25], 0.14, 0.16, "tri", arpeggio_step=0.035)

    def play(self, name, min_interval=0.045):
        if not self.enabled or not GAME_SETTINGS.get("sound_enabled", True):
            return
        snd = self.sounds.get(name)
        if snd is None:
            return
        now = time.monotonic()
        last = self._last_play.get(name, 0.0)
        if now - last < min_interval:
            return
        self._last_play[name] = now
        try:
            snd.play()
        except Exception:
            pass


_BANK = None


def get_sound_bank():
    global _BANK
    if _BANK is None:
        _BANK = SoundBank()
    return _BANK


_RECENT_SFX = []


def consume_recent_sfx():
    if not _RECENT_SFX:
        return []
    out = list(_RECENT_SFX)
    _RECENT_SFX.clear()
    return out


def play_sound(name, min_interval=0.045):
    if name and len(_RECENT_SFX) < 10 and name not in _RECENT_SFX:
        _RECENT_SFX.append(str(name))
    get_sound_bank().play(name, min_interval=min_interval)


def update_music(mode="none"):
    get_sound_bank().update_music(mode)


def update_computer_audio(playing, track_idx, comp_x, comp_y, listener_x, listener_y, max_dist=580.0):
    get_sound_bank().update_computer_audio(playing, track_idx, comp_x, comp_y, listener_x, listener_y, max_dist=max_dist)


def stop_computer_audio():
    get_sound_bank().stop_computer_audio()
