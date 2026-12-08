"""VideoDL - en simpel app til at downloade YouTube-videoer (bygget oven paa yt-dlp)."""

import queue
import threading
import tkinter as tk
from pathlib import Path
from tkinter import filedialog, messagebox, ttk

import yt_dlp

try:  # medfoelgende ffmpeg, saa brugeren ikke selv skal installere det
    import imageio_ffmpeg

    FFMPEG = imageio_ffmpeg.get_ffmpeg_exe()
except Exception:
    FFMPEG = None

APP_TITLE = "VideoDL"
DEFAULT_DIR = Path.home() / "Downloads"


class Downloader:
    """Koerer yt-dlp i en baggrundstraad og sender beskeder til GUI'en via en kø."""

    def __init__(self, messages: "queue.Queue"):
        self.messages = messages

    def _hook(self, d):
        if d["status"] == "downloading":
            total = d.get("total_bytes") or d.get("total_bytes_estimate")
            done = d.get("downloaded_bytes", 0)
            pct = (done / total * 100) if total else 0
            speed = d.get("_speed_str", "").strip()
            self.messages.put(("progress", pct, f"Henter... {pct:.0f}%  {speed}"))
        elif d["status"] == "finished":
            self.messages.put(("progress", 100, "Behandler fil..."))

    def run(self, url: str, folder: str, audio_only: bool):
        opts = {
            "outtmpl": str(Path(folder) / "%(title)s.%(ext)s"),
            "progress_hooks": [self._hook],
            "noplaylist": True,
            "quiet": True,
            "no_warnings": True,
        }
        if FFMPEG:
            opts["ffmpeg_location"] = FFMPEG
        if audio_only:
            opts["format"] = "bestaudio/best"
            opts["postprocessors"] = [
                {"key": "FFmpegExtractAudio", "preferredcodec": "mp3", "preferredquality": "192"}
            ]
        else:
            opts["format"] = "bestvideo[ext=mp4]+bestaudio[ext=m4a]/best[ext=mp4]/best"
            opts["merge_output_format"] = "mp4"
        try:
            with yt_dlp.YoutubeDL(opts) as ydl:
                ydl.download([url])
            self.messages.put(("done", "Færdig! Filen ligger i den valgte mappe."))
        except Exception as exc:  # vis fejlen i stedet for at crashe
            self.messages.put(("error", str(exc)))


class App(tk.Tk):
    def __init__(self):
        super().__init__()
        self.title(APP_TITLE)
        self.geometry("520x260")
        self.resizable(False, False)
        self.messages: "queue.Queue" = queue.Queue()
        self.folder = tk.StringVar(value=str(DEFAULT_DIR))
        self.mode = tk.StringVar(value="video")
        self._build()
        self.after(100, self._poll)

    def _build(self):
        pad = {"padx": 12, "pady": 6}
        frm = ttk.Frame(self)
        frm.pack(fill="both", expand=True, **pad)

        ttk.Label(frm, text="Link til video:").grid(row=0, column=0, sticky="w")
        self.url = ttk.Entry(frm, width=60)
        self.url.grid(row=1, column=0, columnspan=3, sticky="we", pady=(0, 8))

        ttk.Radiobutton(frm, text="Video (MP4)", variable=self.mode, value="video").grid(row=2, column=0, sticky="w")
        ttk.Radiobutton(frm, text="Kun lyd (MP3)", variable=self.mode, value="audio").grid(row=2, column=1, sticky="w")

        ttk.Label(frm, text="Gem i:").grid(row=3, column=0, sticky="w", pady=(10, 0))
        ttk.Entry(frm, textvariable=self.folder, width=48).grid(row=4, column=0, columnspan=2, sticky="we")
        ttk.Button(frm, text="Vælg...", command=self._choose).grid(row=4, column=2, padx=(6, 0))

        self.btn = ttk.Button(frm, text="Download", command=self._start)
        self.btn.grid(row=5, column=0, columnspan=3, pady=12, sticky="we")

        self.bar = ttk.Progressbar(frm, maximum=100)
        self.bar.grid(row=6, column=0, columnspan=3, sticky="we")
        self.status = ttk.Label(frm, text="Indsæt et link og tryk Download.")
        self.status.grid(row=7, column=0, columnspan=3, sticky="w", pady=(4, 0))
        frm.columnconfigure(0, weight=1)

    def _choose(self):
        picked = filedialog.askdirectory(initialdir=self.folder.get())
        if picked:
            self.folder.set(picked)

    def _start(self):
        url = self.url.get().strip()
        if not url.startswith(("http://", "https://")):
            messagebox.showwarning(APP_TITLE, "Indsæt et gyldigt link (starter med https://).")
            return
        self.btn.state(["disabled"])
        self.bar["value"] = 0
        self.status.config(text="Starter...")
        worker = Downloader(self.messages)
        threading.Thread(
            target=worker.run,
            args=(url, self.folder.get(), self.mode.get() == "audio"),
            daemon=True,
        ).start()

    def _poll(self):
        try:
            while True:
                msg = self.messages.get_nowait()
                if msg[0] == "progress":
                    self.bar["value"] = msg[1]
                    self.status.config(text=msg[2])
                elif msg[0] == "done":
                    self.bar["value"] = 100
                    self.status.config(text=msg[1])
                    self.btn.state(["!disabled"])
                elif msg[0] == "error":
                    self.status.config(text="Fejl - se besked.")
                    self.btn.state(["!disabled"])
                    messagebox.showerror(APP_TITLE, msg[1][:600])
        except queue.Empty:
            pass
        self.after(100, self._poll)


if __name__ == "__main__":
    App().mainloop()
