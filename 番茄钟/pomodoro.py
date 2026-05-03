"""
Lialia - 番茄钟 Pomodoro Timer
45分钟学习 / 5分钟休息 · 可选背景音
"""

import tkinter as tk
from tkinter import messagebox, filedialog, ttk
import os
import sys
import json
import threading
import shutil

# ── 音频引擎 ──
try:
    import pygame
except ImportError:
    pygame = None

# ── 路径：支持 PyInstaller 打包 ──
if getattr(sys, "frozen", False):
    BASE_DIR = sys._MEIPASS  # 打包资源解压目录（只读）
    CONFIG_DIR = os.path.join(os.environ.get("APPDATA", os.path.expanduser("~")), "Pomodoro")
    AUDIO_DIR = os.path.join(CONFIG_DIR, "audio")
    # 首次运行：将内置音频复制到持久目录
    bundled_audio = os.path.join(BASE_DIR, "audio")
    if not os.path.isdir(AUDIO_DIR) and os.path.isdir(bundled_audio):
        shutil.copytree(bundled_audio, AUDIO_DIR)
else:
    BASE_DIR = os.path.dirname(os.path.abspath(__file__))
    CONFIG_DIR = BASE_DIR
    AUDIO_DIR = os.path.join(BASE_DIR, "audio")

CONFIG_FILE = os.path.join(CONFIG_DIR, "audio_config.json")

DEFAULT_CONFIG = {"water": "water.mp3", "bell": "bell.mp3", "music": "music.mp3"}


def load_config() -> dict:
    try:
        with open(CONFIG_FILE, encoding="utf-8") as f:
            cfg = json.load(f)
            return {k: cfg.get(k, DEFAULT_CONFIG[k]) for k in DEFAULT_CONFIG}
    except (FileNotFoundError, json.JSONDecodeError):
        return dict(DEFAULT_CONFIG)


def save_config(cfg: dict) -> None:
    os.makedirs(CONFIG_DIR, exist_ok=True)
    with open(CONFIG_FILE, "w", encoding="utf-8") as f:
        json.dump(cfg, f, ensure_ascii=False, indent=2)


def audio_path(name: str) -> str:
    return os.path.join(AUDIO_DIR, name)


def list_audio(prefix: str) -> list[str]:
    """列出 audio/ 下指定前缀的 mp3 文件"""
    if not os.path.isdir(AUDIO_DIR):
        return []
    return sorted(
        f for f in os.listdir(AUDIO_DIR)
        if f.startswith(prefix) and f.endswith(".mp3")
    )


def fmt_name(filename: str) -> str:
    """water2.mp3 → Water 2"""
    name = filename.rsplit(".", 1)[0]
    parts = name.split("_")
    if len(parts) >= 2 and parts[-1].isdigit():
        return parts[0].capitalize() + " " + parts[-1]
    return parts[0].capitalize() if parts else name


# ═══════════════════════════════════════════════════════════════
#  主应用
# ═══════════════════════════════════════════════════════════════

class PomodoroApp:
    STUDY_MINUTES = 45
    BREAK_MINUTES = 5
    STUDY_SEC = STUDY_MINUTES * 60
    BREAK_SEC = BREAK_MINUTES * 60

    BG = "#FFF8F0"
    FG = "#2C3E50"
    RED = "#E74C3C"
    BLUE = "#3498DB"
    ORANGE = "#E67E22"
    GREEN = "#27AE60"
    GRAY = "#95A5A6"

    def __init__(self) -> None:
        self.root = tk.Tk()
        self.root.title("🍅 Lialia")
        self.root.geometry("480x600")
        self.root.configure(bg=self.BG)
        self.root.resizable(False, False)

        self.remaining = self.STUDY_SEC
        self.is_study = True
        self.is_running = False
        self.cycle = 1
        self.audio_ready = False

        # 当前选中的音频文件
        cfg = load_config()
        self.water_file = cfg["water"]
        self.bell_file = cfg["bell"]
        self.music_file = cfg["music"]

        self._build_ui()
        self.root.after(300, self._init_audio)
        self.root.protocol("WM_DELETE_WINDOW", self._on_close)

    # ═══════════════════════════ 界面 ═══════════════════════════

    def _build_ui(self) -> None:
        tk.Label(self.root, text="🍅 Lialia",
                 font=("Microsoft YaHei", 30, "bold"),
                 bg=self.BG, fg=self.RED).pack(pady=(25, 0))

        self.phase_var = tk.StringVar(value="学习时间")
        self._phase_label = tk.Label(self.root, textvariable=self.phase_var,
                                     font=("Microsoft YaHei", 16),
                                     bg=self.BG, fg=self.ORANGE)
        self._phase_label.pack(pady=(5, 0))

        self.time_var = tk.StringVar(value=self._fmt(self.STUDY_SEC))
        tk.Label(self.root, textvariable=self.time_var,
                 font=("Consolas", 76, "bold"),
                 bg=self.BG, fg=self.FG).pack(pady=(5, 0))

        style = ttk.Style()
        style.theme_use("clam")
        style.configure("green.Horizontal.TProgressbar",
                        background=self.GREEN, troughcolor="#ECF0F1")
        self.progress = ttk.Progressbar(self.root, length=320,
                                        mode="determinate",
                                        style="green.Horizontal.TProgressbar")
        self.progress.pack(pady=(15, 5))

        self.cycle_var = tk.StringVar(value="第 1 个番茄")
        tk.Label(self.root, textvariable=self.cycle_var,
                 font=("Microsoft YaHei", 11),
                 bg=self.BG, fg=self.GRAY).pack()

        # 按钮行
        btn_f = tk.Frame(self.root, bg=self.BG)
        btn_f.pack(pady=(18, 10))

        self.start_btn = tk.Button(btn_f, text="开始",
                                   font=("Microsoft YaHei", 13), width=9,
                                   bg=self.RED, fg="white",
                                   relief="flat", bd=0, cursor="hand2",
                                   activebackground="#C0392B",
                                   command=self._toggle)
        self.start_btn.pack(side=tk.LEFT, padx=4)

        tk.Button(btn_f, text="重置", font=("Microsoft YaHei", 13), width=9,
                  bg=self.GRAY, fg="white", relief="flat", bd=0, cursor="hand2",
                  activebackground="#7F8C8D",
                  command=self._reset).pack(side=tk.LEFT, padx=4)

        self.skip_btn = tk.Button(btn_f, text="跳过", font=("Microsoft YaHei", 13),
                                  width=9, bg=self.ORANGE, fg="white",
                                  relief="flat", bd=0, cursor="hand2",
                                  activebackground="#D35400",
                                  command=self._skip_phase)
        self.skip_btn.pack(side=tk.LEFT, padx=4)

        # 音量
        vol_f = tk.Frame(self.root, bg=self.BG)
        vol_f.pack(pady=(8, 2))

        tk.Label(vol_f, text="🔊", font=("Segoe UI", 16),
                 bg=self.BG).pack(side=tk.LEFT, padx=(0, 8))

        self.volume_var = tk.DoubleVar(value=40)
        tk.Scale(vol_f, from_=0, to=100, orient=tk.HORIZONTAL,
                 variable=self.volume_var, length=200,
                 bg=self.BG, fg=self.FG, highlightthickness=0,
                 troughcolor="#ECF0F1", activebackground=self.BLUE,
                 command=self._on_volume).pack(side=tk.LEFT)

        self.vol_txt = tk.Label(vol_f, text="40%",
                                font=("Microsoft YaHei", 10),
                                bg=self.BG, fg=self.GRAY, width=4)
        self.vol_txt.pack(side=tk.LEFT)

        self.audio_lbl = tk.Label(self.root,
                                  text="⏳ 加载音频...",
                                  font=("Microsoft YaHei", 10),
                                  bg=self.BG, fg=self.GRAY)
        self.audio_lbl.pack(pady=(2, 0))

        # ── 音频选择按钮 ──
        audio_btn_f = tk.Frame(self.root, bg=self.BG)
        audio_btn_f.pack(pady=(6, 12))

        # 显示当前音频选择
        self.audio_sel_lbl = tk.Label(audio_btn_f,
                                      text="🎵 点击选择背景音",
                                      font=("Microsoft YaHei", 10),
                                      bg=self.BG, fg=self.BLUE,
                                      cursor="hand2")
        self.audio_sel_lbl.pack(side=tk.LEFT)
        self.audio_sel_lbl.bind("<Button-1>", lambda e: self._open_audio_settings())

        # ── 计时设置 ──
        set_f = tk.Frame(self.root, bg=self.BG)
        set_f.pack(pady=(6, 0))

        tk.Label(set_f, text="学习:", bg=self.BG, fg=self.GRAY,
                 font=("Microsoft YaHei", 10)).pack(side=tk.LEFT)
        self.study_spin = tk.Spinbox(set_f, from_=1, to=120, width=4,
                                     font=("Consolas", 11), justify="center")
        self.study_spin.pack(side=tk.LEFT, padx=(3, 2))
        self.study_spin.delete(0, tk.END)
        self.study_spin.insert(0, str(self.STUDY_MINUTES))
        tk.Label(set_f, text="min", bg=self.BG, fg=self.GRAY,
                 font=("Microsoft YaHei", 10)).pack(side=tk.LEFT, padx=(0, 12))

        tk.Label(set_f, text="休息:", bg=self.BG, fg=self.GRAY,
                 font=("Microsoft YaHei", 10)).pack(side=tk.LEFT)
        self.break_spin = tk.Spinbox(set_f, from_=1, to=60, width=4,
                                     font=("Consolas", 11), justify="center")
        self.break_spin.pack(side=tk.LEFT, padx=(3, 2))
        self.break_spin.delete(0, tk.END)
        self.break_spin.insert(0, str(self.BREAK_MINUTES))
        tk.Label(set_f, text="min", bg=self.BG, fg=self.GRAY,
                 font=("Microsoft YaHei", 10)).pack(side=tk.LEFT, padx=(0, 12))

        tk.Button(set_f, text="应用", font=("Microsoft YaHei", 9),
                  bg=self.GREEN, fg="white", relief="flat", bd=0,
                  cursor="hand2",
                  command=self._apply_settings).pack(side=tk.LEFT)

    # ═══════════════════════════ 音频选择对话框 ═══════════════════════════

    def _list_all_mp3(self) -> list[str]:
        """列出 audio/ 下所有 mp3"""
        if not os.path.isdir(AUDIO_DIR):
            return []
        return sorted(f for f in os.listdir(AUDIO_DIR) if f.endswith(".mp3"))

    def _open_audio_settings(self) -> None:
        dlg = tk.Toplevel(self.root)
        dlg.title("选择背景音")
        dlg.geometry("520x350")
        dlg.configure(bg=self.BG)
        dlg.resizable(False, False)
        dlg.transient(self.root)
        dlg.grab_set()

        tk.Label(dlg, text="为每个场景选择喜欢的音频，或用 📁 导入硬盘上的 MP3：",
                 font=("Microsoft YaHei", 11),
                 bg=self.BG, fg=self.FG).pack(pady=(16, 10))

        categories = [
            ("📖 学习背景音", "water", self.water_file),
            ("🔔 下课铃声", "bell", self.bell_file),
            ("🎵 课间音乐", "music", self.music_file),
        ]

        vars_ = {}
        combos = {}

        for label, prefix, current in categories:
            row = tk.Frame(dlg, bg=self.BG)
            row.pack(fill=tk.X, padx=25, pady=5)

            tk.Label(row, text=label, font=("Microsoft YaHei", 10),
                     bg=self.BG, fg=self.FG, width=14, anchor="w").pack(side=tk.LEFT)

            all_files = self._list_all_mp3()
            if not all_files:
                all_files = [current]

            var = tk.StringVar(value=current if current in all_files else all_files[0])
            vars_[prefix] = var

            cb = ttk.Combobox(row, textvariable=var, values=all_files,
                              state="readonly", width=22, font=("Microsoft YaHei", 10))
            cb.pack(side=tk.LEFT, padx=(8, 0))
            combos[prefix] = cb

            # 浏览按钮：从硬盘导入
            def browse(p=prefix, v=var, c=cb):
                path = filedialog.askopenfilename(
                    title="选择 MP3 文件",
                    filetypes=[("MP3 音频", "*.mp3"), ("所有文件", "*.*")],
                )
                if not path:
                    return
                basename = os.path.basename(path)
                dest = audio_path(basename)
                name_part, ext = os.path.splitext(basename)
                n = 1
                while os.path.exists(dest):
                    dest = audio_path(f"{name_part}_{n}{ext}")
                    n += 1
                shutil.copy2(path, dest)
                # 刷新下拉列表
                new_list = self._list_all_mp3()
                c["values"] = new_list
                v.set(os.path.basename(dest))
                # 刷新其他 combo 的列表
                for other_cb in combos.values():
                    if other_cb != c:
                        other_cb["values"] = new_list

            browse_btn = tk.Button(row, text="📁", font=("Segoe UI", 13),
                                   bg=self.BG, fg=self.BLUE,
                                   relief="flat", bd=0, cursor="hand2",
                                   command=browse)
            browse_btn.pack(side=tk.LEFT, padx=(4, 0))

            # 友好名称
            name_lbl = tk.Label(row, text="", font=("Microsoft YaHei", 9),
                                bg=self.BG, fg=self.GRAY, width=12, anchor="w")
            name_lbl.pack(side=tk.LEFT, padx=(6, 0))

            def update_name(*args, lbl=name_lbl, v=var):
                lbl.config(text=fmt_name(v.get()))
            var.trace_add("write", update_name)
            update_name()

        # 按钮
        btn_f = tk.Frame(dlg, bg=self.BG)
        btn_f.pack(pady=(16, 0))

        def confirm():
            self.water_file = vars_["water"].get()
            self.bell_file = vars_["bell"].get()
            self.music_file = vars_["music"].get()
            save_config({
                "water": self.water_file,
                "bell": self.bell_file,
                "music": self.music_file,
            })
            self._reload_audio()
            self._update_audio_label()
            dlg.destroy()

        tk.Button(btn_f, text="确定", font=("Microsoft YaHei", 11),
                  width=8, bg=self.GREEN, fg="white",
                  relief="flat", bd=0, cursor="hand2",
                  command=confirm).pack(side=tk.LEFT, padx=6)

        tk.Button(btn_f, text="取消", font=("Microsoft YaHei", 11),
                  width=8, bg=self.GRAY, fg="white",
                  relief="flat", bd=0, cursor="hand2",
                  command=dlg.destroy).pack(side=tk.LEFT, padx=6)

    def _update_audio_label(self) -> None:
        parts = [
            f"🌊 {fmt_name(self.water_file)}",
            f"🔔 {fmt_name(self.bell_file)}",
            f"🎵 {fmt_name(self.music_file)}",
        ]
        self.audio_sel_lbl.config(text="  |  ".join(parts))

    # ═══════════════════════════ 音频 ═══════════════════════════

    def _init_audio(self) -> None:
        if pygame is None:
            self.audio_lbl.config(
                text="⚠️ 请安装 pygame: pip install pygame",
                fg=self.RED)
            return

        # 先在后台检查文件是否存在（IO操作不阻塞界面）
        def _check():
            try:
                for name in (self.water_file, self.bell_file, self.music_file):
                    if not os.path.exists(audio_path(name)):
                        raise FileNotFoundError(f"找不到音频: {name}")
                # 检查通过后，在主线程初始化音频
                self.root.after(0, self._init_mixer)
            except Exception as e:
                self.root.after(0, lambda: self.audio_lbl.config(
                    text=f"⚠️ {e}", fg=self.RED))

        threading.Thread(target=_check, daemon=True).start()

    def _init_mixer(self) -> None:
        """在主线程初始化 pygame mixer 并开始播放"""
        try:
            pygame.mixer.init(frequency=44100, size=-16, channels=2)
            self.bell_sound = pygame.mixer.Sound(audio_path(self.bell_file))

            pygame.mixer.music.load(audio_path(self.water_file))
            pygame.mixer.music.set_volume(self.volume_var.get() / 100.0)
            pygame.mixer.music.play(loops=-1)

            self.audio_ready = True
            self._update_audio_label()
            self.audio_lbl.config(text="✅ 音频就绪", fg=self.GREEN)
        except Exception as e:
            self.audio_lbl.config(text=f"⚠️ {e}", fg=self.RED)

    def _reload_audio(self) -> None:
        """用户切换音频后重新加载"""
        if not self.audio_ready:
            return
        try:
            self.bell_sound = pygame.mixer.Sound(audio_path(self.bell_file))
            # 根据当前阶段决定播什么
            if self.is_study:
                self._play_bg(self.water_file)
            else:
                self._play_bg(self.music_file)
        except Exception as e:
            self.audio_lbl.config(text=f"⚠️ {e}", fg=self.RED)

    def _play_bg(self, name: str) -> None:
        if not self.audio_ready:
            return
        try:
            pygame.mixer.music.load(audio_path(name))
            pygame.mixer.music.set_volume(self.volume_var.get() / 100.0)
            pygame.mixer.music.play(loops=-1)
        except Exception as e:
            self.audio_lbl.config(text=f"⚠️ {e}", fg=self.RED)

    def _play_bell(self) -> None:
        if self.audio_ready and hasattr(self, "bell_sound"):
            try:
                self.bell_sound.play()
            except Exception:
                pass

    def _play_water(self) -> None:
        self._play_bg(self.water_file)

    def _play_music(self) -> None:
        self._play_bg(self.music_file)

    def _bell_and_switch(self, to_water: bool) -> None:
        self._play_bell()
        self.root.after(1500, lambda: (
            self._play_water() if to_water else self._play_music()
        ))

    def _stop_audio(self) -> None:
        if pygame is None:
            return
        try:
            if pygame.mixer.get_init():
                pygame.mixer.music.stop()
        except Exception:
            pass
        # 不调 mixer.quit()——某些 Windows 配置下会卡死
        # 进程退出时 Python 会自动清理

    def _on_volume(self, val: str) -> None:
        pct = int(float(val))
        self.vol_txt.config(text=f"{pct}%")
        if self.audio_ready:
            try:
                if pygame.mixer.get_init():
                    pygame.mixer.music.set_volume(pct / 100.0)
            except Exception:
                pass

    # ═══════════════════════════ 计时 ═══════════════════════════

    @staticmethod
    def _fmt(sec: int) -> str:
        return f"{sec // 60:02d}:{sec % 60:02d}"

    def _total(self) -> int:
        return self.STUDY_SEC if self.is_study else self.BREAK_SEC

    def _pct(self) -> float:
        t = self._total()
        return ((t - self.remaining) / t) * 100

    def _refresh(self) -> None:
        self.time_var.set(self._fmt(self.remaining))
        self.progress["value"] = self._pct()

    def _toggle(self) -> None:
        if self.is_running:
            self.is_running = False
            self.start_btn.config(text="继续", bg=self.GREEN,
                                  activebackground="#1E8449")
        else:
            self.is_running = True
            self.start_btn.config(text="暂停", bg=self.ORANGE,
                                  activebackground="#D35400")
            self._tick()

    def _tick(self) -> None:
        if not self.is_running:
            return
        self.remaining -= 1
        if self.remaining <= 0:
            self._phase_done()
            return
        self._refresh()
        self.root.after(1000, self._tick)

    def _phase_done(self) -> None:
        self.is_running = False

        if self.is_study:
            self.is_study = False
            self.remaining = self.BREAK_SEC
            self.phase_var.set("休息时间 ☕")
            self._phase_label.config(fg=self.BLUE)
            self.start_btn.config(bg=self.BLUE, activebackground="#2980B9")
            self._bell_and_switch(to_water=False)
            messagebox.showinfo("🍅 Lialia",
                                f"第 {self.cycle} 个番茄完成！\n🔔 下课铃响，休息一下吧 ☕")
        else:
            self.is_study = True
            self.remaining = self.STUDY_SEC
            self.cycle += 1
            self.phase_var.set("学习时间 📖")
            self._phase_label.config(fg=self.ORANGE)
            self.cycle_var.set(f"第 {self.cycle} 个番茄")
            self.start_btn.config(bg=self.RED, activebackground="#C0392B")
            self._bell_and_switch(to_water=True)
            messagebox.showinfo("🍅 Lialia",
                                f"休息结束！\n🔔 上课铃响，第 {self.cycle} 个番茄 💪")

        # 自动开始下一阶段
        self.is_running = True
        self.start_btn.config(text="暂停", bg=self.ORANGE,
                              activebackground="#D35400")
        self._refresh()
        self._tick()

    def _skip_phase(self) -> None:
        self.remaining = 1
        self._phase_done()  # 会自动开始下一阶段

    def _reset(self) -> None:
        self.is_running = False
        self.start_btn.config(text="开始", bg=self.RED,
                              activebackground="#C0392B")
        self.is_study = True
        self.remaining = self.STUDY_SEC
        self.cycle = 1
        self.phase_var.set("学习时间 📖")
        self._phase_label.config(fg=self.ORANGE)
        self.cycle_var.set("第 1 个番茄")
        if self.audio_ready:
            self._play_water()
        self._refresh()

    def _apply_settings(self) -> None:
        try:
            s = int(self.study_spin.get())
            b = int(self.break_spin.get())
            if s < 1 or b < 1:
                raise ValueError
            type(self).STUDY_MINUTES = s
            type(self).BREAK_MINUTES = b
            type(self).STUDY_SEC = s * 60
            type(self).BREAK_SEC = b * 60
            if not self.is_running:
                self.is_study = True
                self.remaining = self.STUDY_SEC
                self._refresh()
        except ValueError:
            messagebox.showerror("错误", "请输入有效的正整数")

    def _on_close(self) -> None:
        # 先销毁窗口保证界面立刻关闭
        self.root.destroy()
        # 后台静默清理音频
        if pygame is not None:
            threading.Thread(target=self._stop_audio, daemon=True).start()

    def run(self) -> None:
        self.root.mainloop()


if __name__ == "__main__":
    PomodoroApp().run()
