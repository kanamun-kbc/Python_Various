# 録音ファイルの文字起こしアプリ（音声はPCの中だけで処理）
# 準備: pip install faster-whisper "av<19"   （av 19は aac を読めずエラーになる）
# 起動: python moji_okoshi.py
import queue
import threading
import tkinter as tk
from pathlib import Path
from tkinter import filedialog, messagebox, ttk

# 精度と速さ: base（速い） < small（中間） < medium（高精度で遅い・初期値）
MODELS = ["base", "small", "medium"]


# 画面の色（黒背景に白文字）
BG = "#1e1e1e"  # 背景
FG = "#ffffff"  # 文字
PANEL = "#333333"  # ボタンなどの色
HOVER = "#4a4a4a"  # マウスを乗せたときの色
DIM = "#777777"  # 押せないボタンの文字


# ボタンなどを暗い色にする
def dark_theme(root):
    style = ttk.Style(root)
    style.theme_use("clam")  # Windows標準のテーマは色が変わらないため
    root.config(bg=BG)
    style.configure(
        ".", background=BG, foreground=FG,
        bordercolor=PANEL, lightcolor=PANEL, darkcolor=PANEL,
    )
    style.configure("TButton", background=PANEL)
    style.map(
        "TButton",
        background=[("disabled", BG), ("active", HOVER)],
        foreground=[("disabled", DIM)],
    )
    style.configure("TCombobox", fieldbackground=PANEL, background=PANEL, arrowcolor=FG)
    style.map(
        "TCombobox",
        fieldbackground=[("readonly", PANEL)],
        foreground=[("readonly", FG)],
        selectbackground=[("readonly", PANEL)],
        selectforeground=[("readonly", FG)],
    )
    style.configure("TScrollbar", background=PANEL, troughcolor=BG, arrowcolor=FG)
    style.map("TScrollbar", background=[("active", HOVER), ("disabled", PANEL)])
    style.configure("TProgressbar", background="#3794ff", troughcolor=PANEL)
    # 精度の選択肢（開いたときの一覧）
    root.option_add("*TCombobox*Listbox.background", PANEL)
    root.option_add("*TCombobox*Listbox.foreground", FG)


# 秒を 分:秒 の形にする
def mmss(sec):
    return f"{int(sec // 60):02d}:{int(sec % 60):02d}"


class App:
    def __init__(self, root):
        self.root = root
        self.events = queue.Queue()  # 裏の処理から画面への連絡用
        self.path = None
        root.title("文字起こし")
        root.geometry("720x520")
        dark_theme(root)

        # 上の操作バー
        bar = ttk.Frame(root, padding=8)
        bar.pack(fill="x")
        self.open_btn = ttk.Button(bar, text="ファイルを選ぶ", command=self.choose)
        self.open_btn.pack(side="left")
        self.model = ttk.Combobox(bar, values=MODELS, state="readonly", width=8)
        self.model.set("medium")
        self.model.pack(side="left", padx=8)
        self.run_btn = ttk.Button(bar, text="文字起こし", command=self.start, state="disabled")
        self.run_btn.pack(side="left")
        self.save_btn = ttk.Button(bar, text="テキスト保存", command=self.save, state="disabled")
        self.save_btn.pack(side="left", padx=8)

        # 状態表示と進み具合
        self.status = ttk.Label(root, text="ファイルを選んでください", padding=(8, 0))
        self.status.pack(anchor="w")
        self.progress = ttk.Progressbar(root, maximum=100)
        self.progress.pack(fill="x", padx=8, pady=4)

        # 結果の表示欄
        box = ttk.Frame(root)
        box.pack(fill="both", expand=True, padx=8, pady=(0, 8))
        scroll = ttk.Scrollbar(box)  # ttk版は色を変えられる
        scroll.pack(side="right", fill="y")
        self.text = tk.Text(
            box, wrap="word", font=("Yu Gothic UI", 11),
            bg=BG, fg=FG, insertbackground=FG,
            borderwidth=0, highlightthickness=1,
            highlightbackground=PANEL, highlightcolor=PANEL,
            yscrollcommand=scroll.set,
        )
        self.text.pack(side="left", fill="both", expand=True)
        scroll.config(command=self.text.yview)

        self.poll()

    # ファイル選択
    def choose(self):
        path = filedialog.askopenfilename(
            filetypes=[("音声ファイル", "*.aac *.m4a *.mp3 *.wav"), ("すべて", "*.*")]
        )
        if path:
            self.path = Path(path)
            self.status.config(text=self.path.name)
            self.run_btn.config(state="normal")

    # 画面が固まらないように、別スレッドで実行する
    def start(self):
        for btn in (self.open_btn, self.run_btn, self.save_btn):
            btn.config(state="disabled")
        self.text.delete("1.0", "end")
        self.progress["value"] = 0
        self.status.config(text="準備中…（初回はモデルのダウンロードで数分かかります）")
        threading.Thread(
            target=self.work, args=(self.path, self.model.get()), daemon=True
        ).start()

    # 文字起こし本体
    def work(self, path, size):
        try:
            from faster_whisper import WhisperModel

            model = WhisperModel(size, device="cpu", compute_type="int8")
            segments, info = model.transcribe(
                str(path), language="ja", vad_filter=True  # 無音部分は飛ばす
            )
            for seg in segments:
                line = f"[{mmss(seg.start)}] {seg.text.strip()}\n"
                percent = min(seg.end / info.duration * 100, 100)
                self.events.put(("line", line, percent))
            self.events.put(("done",))
        except Exception as e:
            self.events.put(("error", str(e)))

    # 裏の処理からの連絡を画面に反映する
    def poll(self):
        while not self.events.empty():
            kind, *data = self.events.get()
            if kind == "line":
                self.text.insert("end", data[0])
                self.text.see("end")
                self.progress["value"] = data[1]
                self.status.config(text=f"文字起こし中… {data[1]:.0f}%")
            else:
                self.open_btn.config(state="normal")
                self.run_btn.config(state="normal")
                self.save_btn.config(state="normal")
                if kind == "done":
                    self.progress["value"] = 100
                    self.status.config(text="完了しました")
                else:
                    self.status.config(text="失敗しました")
                    messagebox.showerror("エラー", data[0])
        self.root.after(200, self.poll)

    # 結果をテキストファイルに保存する
    def save(self):
        path = filedialog.asksaveasfilename(
            defaultextension=".txt",
            initialfile=f"{self.path.stem}.txt",
            filetypes=[("テキスト", "*.txt")],
        )
        if path:
            Path(path).write_text(self.text.get("1.0", "end-1c"), encoding="utf-8")
            self.status.config(text="保存しました")


if __name__ == "__main__":
    root = tk.Tk()
    App(root)
    root.mainloop()
