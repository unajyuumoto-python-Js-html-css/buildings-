from pathlib import Path
import re
import threading
import tkinter as tk
from pathlib import Path
from tkinter import filedialog, messagebox, ttk

from PIL import Image


APP_TITLE = "HOI4 buildings.txt State 整合性チェッカー"


class HOI4Checker:
    def __init__(self, root):
        self.root = root
        self.root.title(APP_TITLE)
        self.root.geometry("1000x760")

        self.buildings_path = tk.StringVar()
        self.province_path = tk.StringVar()
        self.definition_path = tk.StringVar()
        self.state_paths = []

        self.running = False
        self.rows = []
        self.warnings = []
        self.errors = []
        self.replacements = {}

        self.build_ui()

    # ---------- UI ----------
    def build_ui(self):
        main = ttk.Frame(self.root, padding=12)
        main.pack(fill="both", expand=True)

        ttk.Label(
            main,
            text="HOI4 buildings.txt State 整合性チェッカー",
            font=("", 16, "bold"),
        ).pack(anchor="w", pady=(0, 12))

        self.file_row(main, "buildings.txt", self.buildings_path)
        self.file_row(main, "province.bmp", self.province_path)
        self.file_row(main, "definition.csv", self.definition_path)

        row = ttk.Frame(main)
        row.pack(fill="x", pady=5)

        ttk.Label(row, text="Stateファイル", width=16).pack(side="left")
        ttk.Button(
            row,
            text="複数選択",
            command=self.select_states,
        ).pack(side="left")

        self.state_label = ttk.Label(row, text="未選択")
        self.state_label.pack(side="left", padx=8)

        buttons = ttk.Frame(main)
        buttons.pack(fill="x", pady=12)

        self.start_button = ttk.Button(
            buttons,
            text="▶ チェック開始",
            command=self.start_check,
        )
        self.start_button.pack(side="left")

        self.save_result_button = ttk.Button(
            buttons,
            text="💾 調査結果を保存",
            command=self.save_result,
        )
        self.save_result_button.pack(side="left", padx=8)

        self.save_fixed_button = ttk.Button(
            buttons,
            text="🔧 修正版 buildings.txt を保存",
            command=self.save_fixed,
            state="disabled",
        )
        self.save_fixed_button.pack(side="left")

        self.progress = ttk.Progressbar(
            main,
            mode="determinate",
        )
        self.progress.pack(fill="x", pady=(0, 5))

        self.status = ttk.Label(main, text="待機中")
        self.status.pack(anchor="w")

        ttk.Label(main, text="ログ / 結果").pack(anchor="w", pady=(10, 4))

        text_frame = ttk.Frame(main)
        text_frame.pack(fill="both", expand=True)

        self.log = tk.Text(text_frame, wrap="none")
        self.log.pack(side="left", fill="both", expand=True)

        scrollbar = ttk.Scrollbar(
            text_frame,
            orient="vertical",
            command=self.log.yview,
        )
        scrollbar.pack(side="right", fill="y")
        self.log.configure(yscrollcommand=scrollbar.set)

    def file_row(self, parent, label, variable):
        row = ttk.Frame(parent)
        row.pack(fill="x", pady=5)

        ttk.Label(row, text=label, width=16).pack(side="left")

        ttk.Entry(
            row,
            textvariable=variable,
        ).pack(side="left", fill="x", expand=True, padx=5)

        ttk.Button(
            row,
            text="選択",
            command=lambda: self.select_file(variable),
        ).pack(side="right")

    def select_file(self, variable):
        path = filedialog.askopenfilename()
        if path:
            variable.set(path)

    def select_states(self):
        paths = filedialog.askopenfilenames(
            title="調査対象のStateファイルを選択",
            filetypes=[
                ("HOI4 State files", "*.txt"),
                ("Text files", "*.txt"),
                ("All files", "*.*"),
            ],
        )

        if paths:
            self.state_paths = list(paths)
            self.state_label.config(
                text=f"{len(paths)} 個選択"
            )

    def log_write(self, text):
        def write():
            self.log.insert("end", text)
            self.log.see("end")

        self.root.after(0, write)

    def set_status(self, text):
        self.root.after(
            0,
            lambda: self.status.config(text=text),
        )

    def set_progress(self, value, maximum):
        def update():
            self.progress["maximum"] = max(maximum, 1)
            self.progress["value"] = value

        self.root.after(0, update)

    # ---------- Parsing ----------
    def parse_definition(self, path):
        color_to_province = {}

        with open(
            path,
            "r",
            encoding="utf-8-sig",
            errors="replace",
        ) as f:
            for line_no, raw in enumerate(f, 1):
                line = raw.strip()

                if not line or line.startswith("#"):
                    continue

                parts = line.split(";")

                if len(parts) < 4:
                    continue

                try:
                    province_id = int(parts[0])
                    rgb = (
                        int(float(parts[1])),
                        int(float(parts[2])),
                        int(float(parts[3])),
                    )

                    if all(0 <= x <= 255 for x in rgb):
                        color_to_province[rgb] = province_id

                except ValueError:
                    continue

        return color_to_province

    def parse_state_file(self, path):
        text = Path(path).read_text(
            encoding="utf-8-sig",
            errors="replace",
        )

        # コメントを除去
        clean = re.sub(r"#.*", "", text)

        state_match = re.search(
            r"\bid\s*=\s*(\d+)",
            clean,
        )

        if not state_match:
            raise ValueError(
                f"State IDを取得できません: {path}"
            )

        state_id = int(state_match.group(1))

        provinces_match = re.search(
            r"\bprovinces\s*=\s*\{(.*?)\}",
            clean,
            re.S,
        )

        if not provinces_match:
            provinces = set()
        else:
            provinces = set(
                int(x)
                for x in re.findall(
                    r"\b\d+\b",
                    provinces_match.group(1),
                )
            )

        return state_id, provinces

    def parse_states(self):
        states = {}

        for path in self.state_paths:
            state_id, provinces = self.parse_state_file(path)

            if state_id in states:
                raise ValueError(
                    f"State ID {state_id} が複数ファイルに存在します。"
                )

            states[state_id] = {
                "provinces": provinces,
                "file": path,
            }

        return states

    def parse_buildings(self, path):
        rows = []

        with open(
            path,
            "r",
            encoding="utf-8-sig",
            errors="replace",
        ) as f:
            for line_no, raw in enumerate(f, 1):
                original = raw.rstrip("\r\n")

                if not original.strip():
                    rows.append({
                        "line": line_no,
                        "original": original,
                        "blank": True,
                    })
                    continue

                if original.lstrip().startswith("#"):
                    rows.append({
                        "line": line_no,
                        "original": original,
                        "comment": True,
                    })
                    continue

                parts = original.split(";")

                if len(parts) < 7:
                    rows.append({
                        "line": line_no,
                        "original": original,
                        "error": "項目数が7未満",
                    })
                    continue

                try:
                    state_id = int(parts[0].strip())
                    building = parts[1].strip()

                    x = float(parts[2].strip())
                    y = float(parts[3].strip())
                    z = float(parts[4].strip())

                    rows.append({
                        "line": line_no,
                        "original": original,
                        "parts": parts,
                        "state": state_id,
                        "building": building,
                        "x": x,
                        "y": y,
                        "z": z,
                    })

                except ValueError:
                    rows.append({
                        "line": line_no,
                        "original": original,
                        "error": "State IDまたは座標の解析に失敗",
                    })

        return rows

    # ---------- Check ----------
    def start_check(self):
        if self.running:
            return

        if not self.buildings_path.get():
            messagebox.showerror(
                "不足",
                "buildings.txtを選択してください。",
            )
            return

        if not self.province_path.get():
            messagebox.showerror(
                "不足",
                "province.bmpを選択してください。",
            )
            return

        if not self.definition_path.get():
            messagebox.showerror(
                "不足",
                "definition.csvを選択してください。",
            )
            return

        if not self.state_paths:
            messagebox.showerror(
                "不足",
                "調査対象のStateファイルを1つ以上選択してください。",
            )
            return

        self.running = True
        self.start_button.config(state="disabled")
        self.save_fixed_button.config(state="disabled")

        self.log.delete("1.0", "end")
        self.progress["value"] = 0
        self.status.config(text="準備中...")

        threading.Thread(
            target=self.check,
            daemon=True,
        ).start()

    def check(self):
        try:
            self.warnings = []
            self.errors = []
            self.replacements = {}

            self.log_write(
                "============================================================\n"
                "HOI4 buildings.txt State 整合性チェッカー\n"
                "============================================================\n\n"
            )

            # definition.csv
            self.set_status("definition.csvを読み込んでいます...")
            color_to_province = self.parse_definition(
                self.definition_path.get()
            )

            self.log_write(
                f"definition.csv: {len(color_to_province):,} 色を読み込みました。\n"
            )

            # State files
            self.set_status("Stateファイルを解析しています...")
            states = self.parse_states()

            self.log_write(
                f"Stateファイル: {len(states):,} 個\n"
            )

            for state_id, info in states.items():
                self.log_write(
                    f"  State {state_id}: "
                    f"{len(info['provinces']):,} provinces\n"
                )

            # province.bmp
            self.set_status("province.bmpを読み込んでいます...")
            image = Image.open(
                self.province_path.get()
            ).convert("RGB")

            width, height = image.size
            pixels = image.load()

            self.log_write(
                f"province.bmp: {width} x {height}\n\n"
            )

            # buildings
            self.set_status("buildings.txtを読み込んでいます...")
            rows = self.parse_buildings(
                self.buildings_path.get()
            )

            self.rows = rows

            total = len(rows)

            self.log_write(
                f"buildings.txt: {total:,} 行\n\n"
            )

            self.set_progress(0, total)

            checked = 0
            outside_target = 0

            for index, row in enumerate(rows, 1):
                self.set_progress(index, total)

                if row.get("blank") or row.get("comment"):
                    continue

                if row.get("error"):
                    self.errors.append(row)
                    continue

                self.set_status(
                    f"チェック中... {index}/{total}"
                )

                # 建物座標 → BMP座標
                #
                # X: そのまま
                # Z: HOI4のZ軸は下から上なので画像Yを上下反転
                bmp_x = int(round(row["x"]))
                bmp_y = height - 1 - int(round(row["z"]))

                if not (
                    0 <= bmp_x < width
                    and 0 <= bmp_y < height
                ):
                    self.errors.append({
                        **row,
                        "error": (
                            f"province.bmp範囲外 "
                            f"(BMP={bmp_x},{bmp_y})"
                        ),
                    })
                    continue

                rgb = pixels[bmp_x, bmp_y]

                province_id = color_to_province.get(rgb)

                if province_id is None:
                    self.errors.append({
                        **row,
                        "error": (
                            f"definition.csvにRGB {rgb} "
                            f"が存在しません"
                        ),
                        "rgb": rgb,
                    })
                    continue

                # 調査対象Stateの中からProvinceを探す
                actual_states = []

                for state_id, info in states.items():
                    if province_id in info["provinces"]:
                        actual_states.append(state_id)

                if not actual_states:
                    outside_target += 1
                    checked += 1
                    continue

                # 複数Stateに同じProvinceがある場合は危険
                if len(actual_states) > 1:
                    self.errors.append({
                        **row,
                        "error": (
                            f"Province {province_id} が複数Stateに存在: "
                            f"{actual_states}"
                        ),
                        "province_id": province_id,
                        "rgb": rgb,
                        "actual_states": actual_states,
                    })
                    continue

                actual_state = actual_states[0]

                if actual_state != row["state"]:
                    warning = {
                        **row,
                        "province_id": province_id,
                        "rgb": rgb,
                        "actual_state": actual_state,
                    }

                    self.warnings.append(warning)

                    # 修正版ではState IDだけを変更
                    new_parts = list(row["parts"])
                    new_parts[0] = str(actual_state)

                    self.replacements[row["line"]] = ";".join(
                        new_parts
                    )

                checked += 1

            # 結果
            self.log_write(
                "\n============================================================\n"
                "結果\n"
                "============================================================\n"
                f"buildings.txt 行数          : {total:,}\n"
                f"判定できた建物              : {checked:,}\n"
                f"対象State外                  : {outside_target:,}\n"
                f"⚠ State不一致               : {len(self.warnings):,}\n"
                f"❌ エラー                    : {len(self.errors):,}\n"
                "============================================================\n\n"
            )

            if self.warnings:
                self.log_write(
                    "【⚠ State不一致】\n\n"
                )

                for n, item in enumerate(
                    self.warnings,
                    1,
                ):
                    self.log_write(
                        f"[{n}] buildings.txt {item['line']}行目\n"
                        f"  Building       : {item['building']}\n"
                        f"  Building State : {item['state']}\n"
                        f"  Province ID    : {item['province_id']}\n"
                        f"  RGB            : {item['rgb']}\n"
                        f"  X/Y/Z          : "
                        f"{item['x']:.2f} / "
                        f"{item['y']:.2f} / "
                        f"{item['z']:.2f}\n"
                        f"  実際のState    : "
                        f"{item['actual_state']}\n"
                        f"  修正後State    : "
                        f"{item['actual_state']}\n"
                        "  → 修正候補\n\n"
                    )

            if self.errors:
                self.log_write(
                    "【❌ エラー】\n\n"
                )

                for item in self.errors:
                    self.log_write(
                        f"buildings.txt {item['line']}行目\n"
                        f"  {item.get('error', '不明')}\n"
                        f"  原文: {item['original']}\n\n"
                    )

            self.log_write(
                "------------------------------------------------------------\n"
                "※ 元のファイルは一切変更していません。\n"
                "※ 修正版は「🔧 修正版 buildings.txt を保存」から別名保存できます。\n"
                "------------------------------------------------------------\n"
            )

            if self.warnings:
                self.root.after(
                    0,
                    lambda: self.save_fixed_button.config(
                        state="normal"
                    ),
                )

            self.set_status(
                f"完了：不一致 {len(self.warnings)} 件 / "
                f"エラー {len(self.errors)} 件"
            )

        except Exception as exc:
            self.log_write(
                "\n致命的エラー:\n"
                f"{type(exc).__name__}: {exc}\n"
            )

            self.set_status("エラーで終了")

            self.root.after(
                0,
                lambda: messagebox.showerror(
                    "エラー",
                    f"{type(exc).__name__}: {exc}",
                ),
            )

        finally:
            self.running = False
            self.root.after(
                0,
                lambda: self.start_button.config(
                    state="normal"
                ),
            )

    # ---------- Save ----------
    def save_result(self):
        text = self.log.get(
            "1.0",
            "end-1c",
        )

        if not text.strip():
            messagebox.showinfo(
                "保存",
                "まだ調査結果がありません。",
            )
            return

        path = filedialog.asksaveasfilename(
            title="調査結果を保存",
            defaultextension=".txt",
            filetypes=[
                ("Text files", "*.txt"),
                ("All files", "*.*"),
            ],
        )

        if not path:
            return

        Path(path).write_text(
            text,
            encoding="utf-8-sig",
        )

        messagebox.showinfo(
            "保存完了",
            f"調査結果を保存しました。\n\n{path}",
        )

    def save_fixed(self):
        if not self.replacements:
            messagebox.showinfo(
                "修正版",
                "修正可能なState不一致がありません。",
            )
            return

        source = Path(
            self.buildings_path.get()
        )

        path = filedialog.asksaveasfilename(
            title="修正版 buildings.txt を保存",
            initialfile=f"{source.stem}_fixed{source.suffix}",
            defaultextension=".txt",
            filetypes=[
                ("Text files", "*.txt"),
                ("All files", "*.*"),
            ],
        )

        if not path:
            return

        try:
            original_lines = source.read_text(
                encoding="utf-8-sig",
                errors="replace",
            ).splitlines(keepends=True)

            output = []

            for line_no, line in enumerate(
                original_lines,
                1,
            ):
                ending = ""

                if line.endswith("\r\n"):
                    ending = "\r\n"
                    content = line[:-2]
                elif line.endswith("\n"):
                    ending = "\n"
                    content = line[:-1]
                elif line.endswith("\r"):
                    ending = "\r"
                    content = line[:-1]
                else:
                    content = line

                if line_no in self.replacements:
                    output.append(
                        self.replacements[line_no]
                        + ending
                    )
                else:
                    output.append(line)

            Path(path).write_text(
                "".join(output),
                encoding="utf-8-sig",
                newline="",
            )

            messagebox.showinfo(
                "保存完了",
                "修正版 buildings.txt を保存しました。\n\n"
                f"{path}\n\n"
                f"変更した行: {len(self.replacements)} 行\n"
                "元のファイルは変更されていません。",
            )

        except Exception as exc:
            messagebox.showerror(
                "保存エラー",
                f"{type(exc).__name__}: {exc}",
            )


if __name__ == "__main__":
    root = tk.Tk()
    app = HOI4Checker(root)
    root.mainloop()