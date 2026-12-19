# Copyright (c) 2026 Skitzelles - Bird Whistle
# SPDX-License-Identifier: MIT
"""Bird Whistle: drop in any song, get a clean whistle version to teach your bird."""
import os
import sys
import threading
import queue
import subprocess
import winsound
import tkinter as tk
from tkinter import ttk, filedialog

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)

try:
    from tkinterdnd2 import TkinterDnD, DND_FILES
    Base = TkinterDnD.Tk
except Exception:  # drag-and-drop is a nicety; the Add button still works
    TkinterDnD, DND_FILES, Base = None, None, tk.Tk

OUT_DIR = os.path.join(os.path.expanduser("~"), "Music", "Bird Whistles")
MY_WHISTLE = os.path.join(OUT_DIR, "My whistle.wav")
VOICES = ["Real whistle (built-in)", "My whistle"]
RECORD_SECONDS = 20

BG, PANEL, ACCENT, TEXT, DIM = "#10262b", "#183840", "#2fb3c4", "#eef6f7", "#8fb3b8"

SPEEDS = {"Normal speed": 1.0, "A bit slower": 0.85, "Slow (learning)": 0.7, "Very slow": 0.55}
CLIPS = {"Whole song": None, "First 15 seconds": 15, "First 30 seconds": 30, "First minute": 60}
REPEATS = {"Play once": 1, "Repeat 3 times": 3, "Repeat 5 times": 5, "Repeat 10 times": 10}
AUDIO_TYPES = ("*.mp3 *.m4a *.aac *.flac *.wav *.ogg *.opus *.wma *.aiff *.aif *.alac "
               "*.mp4 *.mkv *.webm *.mov *.avi")


class App(Base):
    def __init__(self):
        super().__init__()
        self.title("Bird Whistle")
        self.geometry("620x820")
        self.minsize(520, 560)
        self.configure(bg=BG)
        try:
            self.iconbitmap(os.path.join(HERE, "icon.ico"))
        except Exception:
            pass
        self.jobs = queue.Queue()
        self.events = queue.Queue()
        self.busy = False
        self.results = []
        self._style()
        self._build()
        threading.Thread(target=self._worker, daemon=True).start()
        self.after(100, self._poll)

    def _style(self):
        s = ttk.Style(self)
        s.theme_use("clam")
        s.configure("TCombobox", fieldbackground=PANEL, background=PANEL, foreground=TEXT,
                    arrowcolor=TEXT, bordercolor=PANEL, lightcolor=PANEL, darkcolor=PANEL)
        s.map("TCombobox", fieldbackground=[("readonly", PANEL)], foreground=[("readonly", TEXT)],
              selectbackground=[("readonly", PANEL)], selectforeground=[("readonly", TEXT)])
        self.option_add("*TCombobox*Listbox.background", PANEL)
        self.option_add("*TCombobox*Listbox.foreground", TEXT)
        self.option_add("*TCombobox*Listbox.selectBackground", ACCENT)
        self.option_add("*TCombobox*Listbox.font", ("Segoe UI", 11))
        s.configure("Horizontal.TProgressbar", troughcolor=PANEL, background=ACCENT,
                    bordercolor=PANEL, lightcolor=ACCENT, darkcolor=ACCENT)

    def _button(self, parent, text, cmd, primary=False):
        b = tk.Label(parent, text=text, bg=ACCENT if primary else PANEL,
                     fg=BG if primary else TEXT, font=("Segoe UI Semibold", 11),
                     padx=16, pady=8, cursor="hand2")
        b.bind("<Button-1>", lambda e: cmd())
        return b

    def _build(self):
        tk.Label(self, text="Bird Whistle", bg=BG, fg=TEXT,
                 font=("Segoe UI Semibold", 22)).pack(pady=(18, 0))
        tk.Label(self, text="Turn any song into a whistle your bird can learn",
                 bg=BG, fg=DIM, font=("Segoe UI", 11)).pack()

        self.drop = tk.Label(self, text="Drop music files here\nor click to choose",
                             bg=PANEL, fg=TEXT, font=("Segoe UI", 14), height=5,
                             cursor="hand2", relief="flat")
        self.drop.pack(fill="x", padx=24, pady=16)
        self.drop.bind("<Button-1>", lambda e: self._choose())
        if DND_FILES:
            self.drop.drop_target_register(DND_FILES)
            self.drop.dnd_bind("<<Drop>>", lambda e: self._add(self.tk.splitlist(e.data)))

        opts = tk.Frame(self, bg=BG)
        opts.pack(fill="x", padx=24)
        from whistle_engine import BIRDS
        self.v_bird = self._combo(opts, 0, "Bird", list(BIRDS), "Cockatiel")
        self.v_speed = self._combo(opts, 1, "Speed", list(SPEEDS), "Normal speed")
        self.v_clip = self._combo(opts, 2, "Length", list(CLIPS), "Whole song")
        self.v_rep = self._combo(opts, 3, "Repeat", list(REPEATS), "Play once")
        self.v_voice = self._combo(opts, 4, "Whistle", VOICES,
                                   VOICES[1] if os.path.isfile(MY_WHISTLE) else VOICES[0])
        opts.columnconfigure(1, weight=1)

        mine = tk.Frame(self, bg=BG)
        mine.pack(fill="x", padx=24, pady=(6, 0))
        self.rec_btn = self._button(mine, "●  Record my whistle", self._record)
        self.rec_btn.pack(side="left")
        self._button(mine, "Use a whistle file", self._load_whistle).pack(side="left", padx=8)
        self._button(mine, "▶ Hear it", self._play_mine).pack(side="left")

        self.v_fill = tk.BooleanVar(value=True)
        tk.Checkbutton(self, text="Whistle the music parts too (when nobody is singing)", variable=self.v_fill,
                       bg=BG, fg=TEXT, selectcolor=PANEL, activebackground=BG,
                       activeforeground=TEXT, font=("Segoe UI", 10)).pack(anchor="w", padx=20, pady=(6, 0))
        self.v_snap = tk.BooleanVar(value=True)
        tk.Checkbutton(self, text="Clean notes (easier for birds to copy; off = the singer's exact voice)", variable=self.v_snap,
                       bg=BG, fg=TEXT, selectcolor=PANEL, activebackground=BG,
                       activeforeground=TEXT, font=("Segoe UI", 10)).pack(anchor="w", padx=20, pady=(6, 0))

        self.status = tk.Label(self, text="Ready", bg=BG, fg=DIM, font=("Segoe UI", 10), anchor="w")
        self.status.pack(fill="x", padx=24, pady=(10, 2))
        self.bar = ttk.Progressbar(self, maximum=1.0)
        self.bar.pack(fill="x", padx=24)

        row = tk.Frame(self, bg=BG)
        row.pack(side="bottom", fill="x", padx=24, pady=(0, 18))
        self._button(row, "▶  Play", self._play, primary=True).pack(side="left")
        self._button(row, "■  Stop", self._stop).pack(side="left", padx=8)
        self._button(row, "Open folder", self._open_folder).pack(side="right")
        self.listbox = tk.Listbox(self, bg=PANEL, fg=TEXT, font=("Segoe UI", 11), bd=0,
                                  highlightthickness=0, selectbackground=ACCENT,
                                  selectforeground=BG, activestyle="none", height=5)
        self.listbox.pack(fill="both", expand=True, padx=24, pady=12)
        self.listbox.bind("<Double-Button-1>", lambda e: self._play())


    def _combo(self, parent, r, label, values, default):
        tk.Label(parent, text=label, bg=BG, fg=DIM, font=("Segoe UI", 10)).grid(
            row=r, column=0, sticky="w", pady=4, padx=(0, 12))
        v = tk.StringVar(value=default)
        c = ttk.Combobox(parent, textvariable=v, values=values, state="readonly",
                         font=("Segoe UI", 11))
        c.grid(row=r, column=1, sticky="ew", pady=4)
        return v

    def _choose(self):
        files = filedialog.askopenfilenames(title="Choose songs",
                                            filetypes=[("Music", AUDIO_TYPES), ("All files", "*.*")])
        self._add(files)

    def _add(self, files):
        for f in files:
            if os.path.isfile(f):
                self.jobs.put((f, self._settings()))
                self.events.put(("queued", os.path.basename(f)))

    def _settings(self):
        return dict(bird=self.v_bird.get(), speed=SPEEDS[self.v_speed.get()],
                    clip_seconds=CLIPS[self.v_clip.get()], repeats=REPEATS[self.v_rep.get()],
                    snap=self.v_snap.get(), fill_music=self.v_fill.get(),
                    voice=MY_WHISTLE if self.v_voice.get() == VOICES[1] and os.path.isfile(MY_WHISTLE) else None)

    def _worker(self):
        import whistle_engine as eng  # heavy (torch); load off the UI thread
        while True:
            path, opts = self.jobs.get()
            name = os.path.basename(path)
            try:
                out, source, secs = eng.convert(
                    path, OUT_DIR, progress=lambda p, m: self.events.put(("progress", p, f"{name}: {m}")),
                    **opts)
                self.events.put(("done", out, source, secs))
            except Exception as e:
                self.events.put(("error", name, str(e) or type(e).__name__))

    def _poll(self):
        try:
            while True:
                ev = self.events.get_nowait()
                if ev[0] == "queued":
                    self.status.config(text=f"Added {ev[1]}")
                elif ev[0] == "progress":
                    self.bar["value"] = ev[1]
                    self.status.config(text=ev[2])
                elif ev[0] == "done":
                    out, source, secs = ev[1:]
                    self.results.append(out)
                    title = os.path.basename(out)[:-4]
                    self.listbox.insert("end", f"  {title}   ({int(secs)}s, from the {source})")
                    self.listbox.selection_clear(0, "end")
                    self.listbox.selection_set("end")
                    self.status.config(text=f"Done! Saved to Music\\Bird Whistles")
                elif ev[0] == "status":
                    self.status.config(text=ev[1])
                elif ev[0] == "voice_ok":
                    self.v_voice.set(VOICES[1])
                    self.status.config(text=f"Got your whistle ({ev[1]:.0f}s of whistling). New songs will use it.")
                elif ev[0] == "error":
                    self.bar["value"] = 0
                    self.status.config(text=f"Couldn't convert {ev[1]}: {ev[2]}")
        except queue.Empty:
            pass
        self.after(100, self._poll)

    def _record(self):
        """Record the owner's own whistle; the bird hears a whistle it knows."""
        if getattr(self, "_recording", False):
            return
        self._recording = True

        def run():
            try:
                import numpy as np
                import sounddevice as sd
                import soundfile as sf
                for c in (3, 2, 1):
                    self.events.put(("status", f"Get ready to whistle... {c}"))
                    sd.sleep(1000)
                sr = 44100
                rec = sd.rec(int(RECORD_SECONDS * sr), samplerate=sr, channels=1, dtype="float32")
                for left in range(RECORD_SECONDS, 0, -1):
                    self.events.put(("status", f"Recording - whistle any tune, long and short notes... {left}s"))
                    sd.sleep(1000)
                sd.wait()
                os.makedirs(OUT_DIR, exist_ok=True)
                tmp = MY_WHISTLE + ".new.wav"
                sf.write(tmp, rec[:, 0], sr)
                self._check_and_keep(tmp)
            except Exception as e:
                self.events.put(("status", f"Couldn't record: {e}"))
            finally:
                self._recording = False

        threading.Thread(target=run, daemon=True).start()

    def _check_and_keep(self, path):
        import whistle_engine as eng
        try:
            _, regions = eng.analyse_voice(path)
            secs = sum(b - a for a, b in regions) / eng.SR
            if secs < 2.0:
                raise ValueError(f"only {secs:.1f}s of whistling heard - try again, closer to the mic")
        except Exception as e:
            self.events.put(("status", f"Whistle not used: {e}"))
            try:
                os.remove(path)
            except OSError:
                pass
            return
        import shutil
        if path != MY_WHISTLE:
            shutil.copyfile(path, MY_WHISTLE)
            if path.endswith(".new.wav"):
                os.remove(path)
        eng._voice_cache.clear()
        self.events.put(("voice_ok", secs))

    def _load_whistle(self):
        f = filedialog.askopenfilename(title="Choose a recording of you whistling",
                                       filetypes=[("Audio", AUDIO_TYPES), ("All files", "*.*")])
        if f:
            def run():
                import whistle_engine as eng
                import soundfile as sf
                try:
                    a = eng.decode(f).mean(0)
                    os.makedirs(OUT_DIR, exist_ok=True)
                    tmp = MY_WHISTLE + ".new.wav"
                    sf.write(tmp, a, eng.SR)
                    self._check_and_keep(tmp)
                except Exception as e:
                    self.events.put(("status", f"Couldn't use that file: {e}"))
            threading.Thread(target=run, daemon=True).start()

    def _play_mine(self):
        if os.path.isfile(MY_WHISTLE):
            winsound.PlaySound(MY_WHISTLE, winsound.SND_FILENAME | winsound.SND_ASYNC)
        else:
            self.status.config(text="No whistle of yours yet - press Record my whistle")

    def _play(self):
        sel = self.listbox.curselection()
        if sel:
            winsound.PlaySound(self.results[sel[0]], winsound.SND_FILENAME | winsound.SND_ASYNC)

    def _stop(self):
        winsound.PlaySound(None, 0)

    def _open_folder(self):
        os.makedirs(OUT_DIR, exist_ok=True)
        subprocess.Popen(["explorer", OUT_DIR])


if __name__ == "__main__":
    App().mainloop()
