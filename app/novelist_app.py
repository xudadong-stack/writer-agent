import customtkinter as ctk
import queue
import threading
import builtins
import sys
import os
import logging
from tkinter import messagebox, filedialog, Menu
from pathlib import Path

import tkinter

from agent.orchestrator import NovelSession, CancelledError
from agent.style_manager import StyleManager
from agent.memory import MemorySystem
from agent.exporter import Exporter
from utils.logger import get_logger, GUILogHandler
from utils.file_utils import init_project, list_projects

from tools.name_generator import NameGenerator
from tools.description_generator import DescriptionGenerator
from tools.common_descriptions import CommonDescriptions
from tools.plot_tropes import PlotTropes
from tools.character_archetypes import CharacterArchetypes
from tools.historical_figures import HistoricalFigures
from tools.dynasty_features import DynastyFeatures
from tools.cultivation_artifacts import CultivationArtifacts
from tools.martial_arts_manuals import MartialArtsManuals
from tools.miraculous_pills import MiraculousPills
from tools.sect_names import SectNames
from tools.eastern_weapons import EasternWeapons
from tools.western_weapons import WesternWeapons
from tools.fantasy_magic import FantasyMagic
from tools.mythical_beasts import MythicalBeasts
from tools.natural_treasures import NaturalTreasures
from tools.ancient_costumes import AncientCostumes
from tools.dharma_names import DharmaNames
from tools.country_names import CountryNames
from tools.eastern_place_names import EasternPlaceNames
from tools.western_place_names import WesternPlaceNames
from tools.eastern_person_names import EasternPersonNames
from tools.western_person_names import WesternPersonNames
from tools.acrostic_poem import AcrosticPoem
from tools.loader import load_tool_categories

logger = get_logger(__name__)


# ── Win11 Theme ──────────────────────────────────────────────
WIN11 = {
    "bg": "#F2F2F2",
    "sidebar_bg": "#F6F6F6",
    "card_bg": "#FFFFFF",
    "accent": "#0078D4",
    "accent_hover": "#106EBE",
    "accent_light": "#DEECF9",
    "text": "#1A1A1A",
    "text_secondary": "#666666",
    "text_on_accent": "#FFFFFF",
    "border": "#E5E5E5",
    "divider": "#E0E0E0",
    "hover_bg": "#EAEAEA",
    "active_bg": "#CCE4F7",
    "success": "#107C10",
    "warning": "#D83B01",
    "error": "#D13438",
    "radius": 7,
    "radius_lg": 10,
    "font_family": "Microsoft YaHei UI",
    "font_mono": "Cascadia Code",
}

# ── Book Theme (from Chapter.vue) ────────────────────────────
BOOK = {
    "bg": "#f5f0e8",
    "card_bg": "#fffef7",
    "sidebar_bg": "#f2ebdf",
    "text": "#3d3226",
    "text_secondary": "#8b7a62",
    "accent": "#c9a96e",
    "accent_hover": "#b8954a",
    "border": "#dbcfbe",
    "divider": "#e2d5c4",
    "hover_bg": "#ede4d5",
    "active_bg": "#e8dcc8",
    "success": "#27ae60",
    "error": "#c0392b",
    "font_serif": "Georgia",
    "font_serif_cn": "Microsoft YaHei UI",
    "font_mono": "Courier New",
    "radius": 6,
    "radius_lg": 10,
}

# ── Style helpers ────────────────────────────────────────────
NAV_ICONS = {
    "plan": "\U0001F4CB",
    "write": "✍️",
    "jump": "\U0001F50D",
    "read": "\U0001F4D6",
    "style": "\U0001F3A8",
    "stats": "\U0001F4CA",
    "export": "\U0001F4E4",
    "drift": "\U0001F52C",
}


# ═══════════════════════════════════════════════════════════════
#  I/O Redirector — bridges the CLI session to the GUI
# ═══════════════════════════════════════════════════════════════
class IORedirector:
    def __init__(self, app):
        self.app = app
        self.output_queue = queue.Queue()
        self.input_queue = queue.Queue()
        self.input_event = threading.Event()
        self.running = True

    def gui_print(self, *args, **kwargs):
        parts = []
        for a in args:
            parts.append(str(a))
        text = " ".join(parts)
        end = kwargs.get("end", "\n")
        if end != "\n":
            text += end
        self.output_queue.put(("print", text))

    def gui_input(self, prompt=""):
        self.output_queue.put(("input", prompt))
        self.input_event.clear()
        self.input_event.wait()
        return self.input_queue.get()

    def gui_choice(self, title, options):
        self.output_queue.put(("choice", (title, options)))
        self.input_event.clear()
        self.input_event.wait()
        return self.input_queue.get()

    def flush_output(self):
        while not self.output_queue.empty():
            kind, data = self.output_queue.get_nowait()
            if kind == "print":
                self.app._console_write(data)
            elif kind == "input":
                self.app._console_write(f"\n{data}\n", "system")
                self.app.cmd_entry.configure(placeholder_text="在此输入...")
                self.app.cmd_entry.focus_set()
                return True
            elif kind == "choice":
                title, options = data
                self.app._console_write(f"\n{title}：\n", "system")
                for i, opt in enumerate(options):
                    self.app._console_write(f"  [{i+1}] {opt}\n", "system")
                self.app._console_write("请输入编号选择（或回车取消）: ", "system")
                self.app._pending_choice = (title, options)
                self.app.cmd_entry.configure(placeholder_text="输入编号...")
                self.app.cmd_entry.focus_set()
                return True
        return False

    def provide_input(self, text):
        self.input_queue.put(text)
        self.input_event.set()


# ═══════════════════════════════════════════════════════════════
#  Input Dialog (modal)
# ═══════════════════════════════════════════════════════════════
class InputDialog(ctk.CTkToplevel):
    def __init__(self, parent, prompt="", title="输入"):
        super().__init__(parent)
        self.result = None

        self.title(title)

        self.grab_set()

        w, h = 480, 180
        sw = self.winfo_screenwidth()
        sh = self.winfo_screenheight()
        self.geometry(f"{w}x{h}+{(sw-w)//2}+{(sh-h)//2}")

        self.configure(fg_color=WIN11["bg"])

        self.grid_columnconfigure(0, weight=1)
        self.grid_rowconfigure(0, weight=1)

        frame = ctk.CTkFrame(self, fg_color=WIN11["card_bg"], corner_radius=WIN11["radius_lg"])
        frame.grid(row=0, column=0, padx=16, pady=16, sticky="nsew")
        frame.grid_columnconfigure(0, weight=1)
        frame.grid_rowconfigure(0, weight=0)
        frame.grid_rowconfigure(1, weight=1)
        frame.grid_rowconfigure(2, weight=0)

        lbl = ctk.CTkLabel(frame, text=prompt, wraplength=420,
                           font=(WIN11["font_family"], 13),
                           text_color=WIN11["text"])
        lbl.grid(row=0, column=0, padx=12, pady=(12, 8), sticky="w")

        self.entry = ctk.CTkEntry(frame, font=(WIN11["font_family"], 13),
                                   height=34, corner_radius=WIN11["radius"],
                                   fg_color=WIN11["bg"], border_color=WIN11["border"])
        self.entry.grid(row=1, column=0, padx=12, pady=(0, 12), sticky="ew")
        self.entry.focus_set()

        btn_frame = ctk.CTkFrame(frame, fg_color="transparent")
        btn_frame.grid(row=2, column=0, padx=12, pady=(0, 12), sticky="e")

        cancel_btn = ctk.CTkButton(btn_frame, text="取消",
                                    font=(WIN11["font_family"], 12),
                                    width=72, height=30,
                                    fg_color=WIN11["hover_bg"],
                                    text_color=WIN11["text"],
                                    hover_color=WIN11["border"],
                                    corner_radius=WIN11["radius"],
                                    command=self._cancel)
        cancel_btn.pack(side="right", padx=(8, 0))

        ok_btn = ctk.CTkButton(btn_frame, text="确定",
                                font=(WIN11["font_family"], 12, "bold"),
                                width=72, height=30,
                                fg_color=WIN11["accent"],
                                text_color=WIN11["text_on_accent"],
                                hover_color=WIN11["accent_hover"],
                                corner_radius=WIN11["radius"],
                                command=self._ok)
        ok_btn.pack(side="right")

        self.entry.bind("<Return>", lambda e: self._ok())
        self.entry.bind("<Escape>", lambda e: self._cancel())
        self.protocol("WM_DELETE_WINDOW", self._cancel)

        self.wait_window()

    def _ok(self):
        self.result = self.entry.get()
        self.destroy()

    def _cancel(self):
        self.result = ""
        self.destroy()


# ═══════════════════════════════════════════════════════════════
#  Multi-Field Input Dialog (for Write command)
# ═══════════════════════════════════════════════════════════════
class ChapterPlanDialog(ctk.CTkToplevel):
    def __init__(self, parent):
        super().__init__(parent)
        self.result = None

        self.title("新建章节")

        self.grab_set()

        w, h = 520, 360
        sw = self.winfo_screenwidth()
        sh = self.winfo_screenheight()
        self.geometry(f"{w}x{h}+{(sw-w)//2}+{(sh-h)//2}")
        self.configure(fg_color=WIN11["bg"])

        self.grid_columnconfigure(0, weight=1)
        self.grid_rowconfigure(0, weight=1)

        frame = ctk.CTkFrame(self, fg_color=WIN11["card_bg"], corner_radius=WIN11["radius_lg"])
        frame.grid(row=0, column=0, padx=16, pady=16, sticky="nsew")
        frame.grid_columnconfigure(0, weight=0)
        frame.grid_columnconfigure(1, weight=1)
        frame.grid_rowconfigure(5, weight=1)

        fields = [
            ("章节标题", "title"),
            ("核心事件", "core_event"),
            ("视角人物", "pov"),
            ("情绪基调", "mood"),
            ("结尾悬念（伏笔）", "hook"),
            ("伏笔揭晓章节（留空自动设至+3章）", "hook_target"),
        ]
        entries = {}

        for i, (label, key) in enumerate(fields):
            lbl = ctk.CTkLabel(frame, text=label, font=(WIN11["font_family"], 12),
                               text_color=WIN11["text"])
            lbl.grid(row=i, column=0, padx=(12, 8), pady=(10, 0), sticky="w")
            entry = ctk.CTkEntry(frame, font=(WIN11["font_family"], 13),
                                  height=32, corner_radius=WIN11["radius"],
                                  fg_color=WIN11["bg"], border_color=WIN11["border"])
            entry.grid(row=i, column=1, padx=(0, 12), pady=(10, 0), sticky="ew")
            entries[key] = entry

        btn_frame = ctk.CTkFrame(frame, fg_color="transparent")
        btn_frame.grid(row=len(fields) + 1, column=0, columnspan=2, pady=(12, 12), sticky="e")

        cancel_btn = ctk.CTkButton(btn_frame, text="取消",
                                    font=(WIN11["font_family"], 12),
                                    width=72, height=30,
                                    fg_color=WIN11["hover_bg"],
                                    text_color=WIN11["text"],
                                    hover_color=WIN11["border"],
                                    corner_radius=WIN11["radius"],
                                    command=self._cancel)
        cancel_btn.pack(side="right", padx=(8, 0))

        ok_btn = ctk.CTkButton(btn_frame, text="开始创作",
                                font=(WIN11["font_family"], 12, "bold"),
                                width=100, height=30,
                                fg_color=WIN11["accent"],
                                text_color=WIN11["text_on_accent"],
                                hover_color=WIN11["accent_hover"],
                                corner_radius=WIN11["radius"],
                                command=lambda: self._ok(entries))
        ok_btn.pack(side="right")

        entries["title"].focus_set()
        self.protocol("WM_DELETE_WINDOW", self._cancel)
        self.wait_window()

    def _ok(self, entries):
        self.result = {key: e.get().strip() for key, e in entries.items()}
        self.destroy()

    def _cancel(self):
        self.result = None
        self.destroy()


# ═══════════════════════════════════════════════════════════════
#  Outline Confirm Dialog — 弹窗显示大纲让用户确认
# ═══════════════════════════════════════════════════════════════
class OutlineConfirmDialog(ctk.CTkToplevel):
    def __init__(self, parent, outline):
        super().__init__(parent)
        self.result = None

        self.title("大纲确认")

        self.grab_set()

        w, h = 720, 600
        sw = self.winfo_screenwidth()
        sh = self.winfo_screenheight()
        self.geometry(f"{w}x{h}+{(sw-w)//2}+{(sh-h)//2}")
        self.configure(fg_color=WIN11["bg"])

        self.grid_columnconfigure(0, weight=1)
        self.grid_rowconfigure(0, weight=1)

        # Outer frame
        outer = ctk.CTkFrame(self, fg_color=WIN11["card_bg"], corner_radius=WIN11["radius_lg"])
        outer.grid(row=0, column=0, padx=16, pady=16, sticky="nsew")
        outer.grid_columnconfigure(0, weight=1)
        outer.grid_rowconfigure(0, weight=0)
        outer.grid_rowconfigure(1, weight=1)
        outer.grid_rowconfigure(2, weight=0)

        # Header
        header = ctk.CTkLabel(outer, text="📋 大纲规划",
                               font=(WIN11["font_family"], 18, "bold"),
                               text_color=WIN11["text"])
        header.grid(row=0, column=0, padx=16, pady=(16, 8), sticky="w")

        # Scrollable chapter list
        canvas = tkinter.Canvas(outer, highlightthickness=0, bg=WIN11["card_bg"])
        scrollbar = ctk.CTkScrollbar(outer, orientation="vertical", command=canvas.yview)
        scroll_frame = ctk.CTkFrame(canvas, fg_color="transparent")
        scroll_frame.grid_columnconfigure(0, weight=1)

        canvas.configure(yscrollcommand=scrollbar.set)
        canvas_window = canvas.create_window((0, 0), window=scroll_frame, anchor="nw")

        scroll_frame.bind("<Configure>", lambda e: canvas.configure(scrollregion=canvas.bbox("all")))
        canvas.bind("<Configure>", lambda e: canvas.itemconfig(canvas_window, width=e.width))

        canvas.grid(row=1, column=0, sticky="nsew", padx=(16, 0), pady=(0, 8))
        scrollbar.grid(row=1, column=1, sticky="ns", padx=(0, 16), pady=(0, 8))

        # Populate chapters
        for i, ch in enumerate(outline):
            ch_frame = ctk.CTkFrame(scroll_frame, fg_color=WIN11["bg"],
                                     corner_radius=WIN11["radius"])
            ch_frame.grid(row=i, column=0, padx=4, pady=(0, 8), sticky="ew")
            ch_frame.grid_columnconfigure(1, weight=1)

            # Chapter number badge
            badge = ctk.CTkLabel(ch_frame, text=f"第{ch['chapter_id']}章",
                                  font=(WIN11["font_family"], 13, "bold"),
                                  text_color=WIN11["accent"])
            badge.grid(row=0, column=0, padx=(12, 8), pady=(10, 0), sticky="w")

            # Title
            title_lbl = ctk.CTkLabel(ch_frame, text=ch.get("title", ""),
                                      font=(WIN11["font_family"], 16, "bold"),
                                      text_color=WIN11["text"])
            title_lbl.grid(row=0, column=1, padx=(0, 12), pady=(10, 0), sticky="w")

            # Core event (梗概)
            core_label = ctk.CTkLabel(ch_frame, text="梗概：",
                                       font=(WIN11["font_family"], 12),
                                       text_color=WIN11["text_secondary"])
            core_label.grid(row=1, column=0, padx=(12, 4), pady=(4, 0), sticky="ne")
            core_val = ctk.CTkLabel(ch_frame, text=ch.get("core_event", ""),
                                     font=(WIN11["font_family"], 12),
                                     text_color=WIN11["text"], wraplength=500,
                                     justify="left")
            core_val.grid(row=1, column=1, padx=(0, 12), pady=(4, 0), sticky="w")

            # Optional fields
            row = 2
            if ch.get("pov"):
                pov_lbl = ctk.CTkLabel(ch_frame, text=f"视角：{ch['pov']}",
                                        font=(WIN11["font_family"], 11),
                                        text_color=WIN11["text_secondary"])
                pov_lbl.grid(row=row, column=0, columnspan=2, padx=(12, 12), pady=(2, 0), sticky="w")
                row += 1
            if ch.get("mood"):
                mood_lbl = ctk.CTkLabel(ch_frame, text=f"基调：{ch['mood']}",
                                         font=(WIN11["font_family"], 11),
                                         text_color=WIN11["text_secondary"])
                mood_lbl.grid(row=row, column=0, columnspan=2, padx=(12, 12), pady=(2, 0), sticky="w")
                row += 1
            if ch.get("hook"):
                hook_lbl = ctk.CTkLabel(ch_frame, text=f"悬念：{ch['hook']}",
                                         font=(WIN11["font_family"], 11),
                                         text_color=WIN11["text_secondary"])
                hook_lbl.grid(row=row, column=0, columnspan=2, padx=(12, 12), pady=(2, 0), sticky="w")
                row += 1
            if ch.get("notes"):
                notes_lbl = ctk.CTkLabel(ch_frame, text=f"备注：{ch['notes']}",
                                          font=(WIN11["font_family"], 11),
                                          text_color=WIN11["text_secondary"])
                notes_lbl.grid(row=row, column=0, columnspan=2, padx=(12, 12), pady=(2, 8), sticky="w")

        # Button bar
        btn_frame = ctk.CTkFrame(outer, fg_color="transparent")
        btn_frame.grid(row=2, column=0, columnspan=2, padx=16, pady=(8, 16), sticky="ew")
        btn_frame.grid_columnconfigure(0, weight=1)
        btn_frame.grid_columnconfigure(1, weight=1)
        btn_frame.grid_columnconfigure(2, weight=1)
        btn_frame.grid_columnconfigure(3, weight=1)

        confirm_btn = ctk.CTkButton(btn_frame, text="✅ 确认大纲并开始写作",
                                     font=(WIN11["font_family"], 13, "bold"),
                                     fg_color=WIN11["accent"],
                                     text_color=WIN11["text_on_accent"],
                                     hover_color=WIN11["accent_hover"],
                                     corner_radius=WIN11["radius"],
                                     command=lambda: self._choose("1"))
        confirm_btn.grid(row=0, column=0, padx=(0, 4), sticky="ew")

        modify_btn = ctk.CTkButton(btn_frame, text="✏️ 修改大纲",
                                    font=(WIN11["font_family"], 13),
                                    fg_color=WIN11["hover_bg"],
                                    text_color=WIN11["text"],
                                    hover_color=WIN11["border"],
                                    corner_radius=WIN11["radius"],
                                    command=lambda: self._choose("2"))
        modify_btn.grid(row=0, column=1, padx=4, sticky="ew")

        regen_btn = ctk.CTkButton(btn_frame, text="🔄 重新生成",
                                   font=(WIN11["font_family"], 13),
                                   fg_color=WIN11["hover_bg"],
                                   text_color=WIN11["text"],
                                   hover_color=WIN11["border"],
                                   corner_radius=WIN11["radius"],
                                   command=lambda: self._choose("3"))
        regen_btn.grid(row=0, column=2, padx=4, sticky="ew")

        cancel_btn = ctk.CTkButton(btn_frame, text="❌ 取消",
                                    font=(WIN11["font_family"], 13),
                                    fg_color=WIN11["hover_bg"],
                                    text_color=WIN11["error"],
                                    hover_color=WIN11["border"],
                                    corner_radius=WIN11["radius"],
                                    command=lambda: self._choose("4"))
        cancel_btn.grid(row=0, column=3, padx=(4, 0), sticky="ew")

        self.bind("<Escape>", lambda e: self._choose("4"))
        self.protocol("WM_DELETE_WINDOW", lambda: self._choose("4"))

        self.wait_window()

    def _choose(self, value):
        self.result = value
        self.destroy()


# ═══════════════════════════════════════════════════════════════
#  Tool Registry — 从外部 JSON 加载工具定义
# ═══════════════════════════════════════════════════════════════
TOOL_CATEGORIES = load_tool_categories()


# ═══════════════════════════════════════════════════════════════
#  Tool Dialog — 24 个工具箱弹窗
# ═══════════════════════════════════════════════════════════════
class ToolDialog(ctk.CTkToplevel):
    def __init__(self, parent, llm_client):
        super().__init__(parent)
        self.llm = llm_client
        self.current_tool = None
        self.param_widgets = {}

        self.title("🔧 工具箱")
        self.grab_set()

        w, h = 700, 620
        sw = self.winfo_screenwidth()
        sh = self.winfo_screenheight()
        self.geometry(f"{w}x{h}+{(sw-w)//2}+{(sh-h)//2}")
        self.configure(fg_color=WIN11["bg"])

        self.grid_columnconfigure(0, weight=1)
        self.grid_rowconfigure(0, weight=1)

        outer = ctk.CTkFrame(self, fg_color=WIN11["card_bg"], corner_radius=WIN11["radius_lg"])
        outer.grid(row=0, column=0, padx=16, pady=16, sticky="nsew")
        outer.grid_columnconfigure(0, weight=1)
        outer.grid_rowconfigure(2, weight=1)

        # ── Header ──
        header = ctk.CTkLabel(outer, text="🔧 工具箱",
                               font=(WIN11["font_family"], 18, "bold"),
                               text_color=WIN11["text"])
        header.grid(row=0, column=0, padx=16, pady=(14, 6), sticky="w")

        # ── Category + Tool selectors ──
        selector_frame = ctk.CTkFrame(outer, fg_color="transparent")
        selector_frame.grid(row=1, column=0, padx=16, pady=(0, 8), sticky="ew")
        selector_frame.grid_columnconfigure(1, weight=1)
        selector_frame.grid_columnconfigure(3, weight=1)

        cat_lbl = ctk.CTkLabel(selector_frame, text="分类：",
                                font=(WIN11["font_family"], 12),
                                text_color=WIN11["text_secondary"])
        cat_lbl.grid(row=0, column=0, padx=(0, 4), sticky="w")

        cat_names = list(TOOL_CATEGORIES.keys())
        self.cat_var = ctk.StringVar(value=cat_names[0])
        cat_menu = ctk.CTkOptionMenu(selector_frame, values=cat_names,
                                      variable=self.cat_var,
                                      font=(WIN11["font_family"], 12),
                                      command=self._on_category_change)
        cat_menu.grid(row=0, column=1, padx=(0, 16), sticky="ew")

        tool_lbl = ctk.CTkLabel(selector_frame, text="工具：",
                                 font=(WIN11["font_family"], 12),
                                 text_color=WIN11["text_secondary"])
        tool_lbl.grid(row=0, column=2, padx=(0, 4), sticky="w")

        self.tool_var = ctk.StringVar()
        self.tool_menu = ctk.CTkOptionMenu(selector_frame, values=[],
                                            variable=self.tool_var,
                                            font=(WIN11["font_family"], 12),
                                            command=self._on_tool_change)
        self.tool_menu.grid(row=0, column=3, sticky="ew")

        # ── Params + Result split ──
        body = ctk.CTkFrame(outer, fg_color="transparent")
        body.grid(row=2, column=0, padx=16, pady=(0, 8), sticky="nsew")
        body.grid_columnconfigure(0, weight=1)
        body.grid_rowconfigure(0, weight=1)

        # Left: params
        param_outer = ctk.CTkFrame(body, fg_color=WIN11["bg"], corner_radius=WIN11["radius"])
        param_outer.grid(row=0, column=0, sticky="nsew", padx=(0, 8))
        param_outer.grid_columnconfigure(0, weight=1)
        param_outer.grid_rowconfigure(1, weight=1)

        param_header = ctk.CTkLabel(param_outer, text="参数设置",
                                     font=(WIN11["font_family"], 12, "bold"),
                                     text_color=WIN11["text"])
        param_header.grid(row=0, column=0, padx=10, pady=(8, 4), sticky="w")

        self.param_scroll = ctk.CTkScrollableFrame(param_outer, fg_color="transparent")
        self.param_scroll.grid(row=1, column=0, padx=8, pady=(0, 8), sticky="nsew")
        self.param_scroll.grid_columnconfigure(1, weight=1)

        # Right: result
        result_outer = ctk.CTkFrame(body, fg_color=WIN11["bg"], corner_radius=WIN11["radius"])
        result_outer.grid(row=0, column=1, sticky="nsew")
        result_outer.grid_columnconfigure(0, weight=1)
        result_outer.grid_rowconfigure(1, weight=1)

        result_header = ctk.CTkLabel(result_outer, text="生成结果",
                                      font=(WIN11["font_family"], 12, "bold"),
                                      text_color=WIN11["text"])
        result_header.grid(row=0, column=0, padx=10, pady=(8, 4), sticky="w")

        self.result_text = ctk.CTkTextbox(result_outer, wrap="word",
                                           font=(WIN11["font_mono"], 12),
                                           fg_color=WIN11["card_bg"])
        self.result_text.grid(row=1, column=0, padx=8, pady=(0, 8), sticky="nsew")

        # ── Progress bar ──
        self.progress = ctk.CTkProgressBar(outer, mode="indeterminate",
                                            fg_color=WIN11["border"],
                                            progress_color=WIN11["accent"],
                                            height=4, corner_radius=0)
        self.progress.grid(row=3, column=0, padx=16, sticky="ew")
        self.progress.grid_remove()

        # ── Button bar ──
        btn_frame = ctk.CTkFrame(outer, fg_color="transparent")
        btn_frame.grid(row=4, column=0, padx=16, pady=(4, 14), sticky="ew")
        btn_frame.grid_columnconfigure(0, weight=1)
        btn_frame.grid_columnconfigure(1, weight=1)

        self.gen_btn = ctk.CTkButton(btn_frame, text="🧙 生成",
                                      font=(WIN11["font_family"], 13, "bold"),
                                      fg_color=WIN11["accent"],
                                      text_color=WIN11["text_on_accent"],
                                      hover_color=WIN11["accent_hover"],
                                      corner_radius=WIN11["radius"],
                                      command=self._generate)
        self.gen_btn.grid(row=0, column=0, padx=(0, 4), sticky="ew")

        close_btn = ctk.CTkButton(btn_frame, text="关闭",
                                   font=(WIN11["font_family"], 13),
                                   fg_color=WIN11["hover_bg"],
                                   text_color=WIN11["text"],
                                   hover_color=WIN11["border"],
                                   corner_radius=WIN11["radius"],
                                   command=self.destroy)
        close_btn.grid(row=0, column=1, padx=(4, 0), sticky="ew")

        self.bind("<Escape>", lambda e: self.destroy())
        self.protocol("WM_DELETE_WINDOW", self.destroy)

        # ── Init ──
        self._on_category_change()
        self.wait_window()

    # ── Category / Tool switching ──

    def _on_category_change(self, cat_name=None):
        if cat_name is None:
            cat_name = self.cat_var.get()
        tools = [t["label"] for t in TOOL_CATEGORIES[cat_name]]
        self.tool_menu.configure(values=tools)
        if tools:
            self.tool_var.set(tools[0])
        self._on_tool_change()

    def _on_tool_change(self, tool_name=None):
        cat = self.cat_var.get()
        name = tool_name or self.tool_var.get()
        for t in TOOL_CATEGORIES[cat]:
            if t["label"] == name:
                self.current_tool = t
                self._rebuild_params()
                return
        self.current_tool = None

    def _rebuild_params(self):
        for w in self.param_scroll.winfo_children():
            w.destroy()
        self.param_widgets.clear()

        if not self.current_tool:
            return

        for i, p in enumerate(self.current_tool["params"]):
            lbl = ctk.CTkLabel(self.param_scroll, text=p["label"],
                                font=(WIN11["font_family"], 12),
                                text_color=WIN11["text"])
            lbl.grid(row=i, column=0, padx=(8, 4), pady=6, sticky="w")

            options = p.get("options")
            if options:
                widget = ctk.CTkComboBox(self.param_scroll, values=options,
                                          font=(WIN11["font_family"], 13),
                                          height=32, corner_radius=WIN11["radius"],
                                          fg_color=WIN11["card_bg"],
                                          border_color=WIN11["border"],
                                          dropdown_font=(WIN11["font_family"], 12))
                widget.set(p.get("default", options[0]))
            else:
                widget = ctk.CTkEntry(self.param_scroll,
                                       font=(WIN11["font_family"], 13),
                                       height=32, corner_radius=WIN11["radius"],
                                       fg_color=WIN11["card_bg"],
                                       border_color=WIN11["border"])
                widget.insert(0, p.get("default", ""))
            widget.grid(row=i, column=1, padx=(0, 8), pady=6, sticky="ew")
            self.param_widgets[p["key"]] = widget

    # ── Generation ──

    def _generate(self):
        self.result_text.delete("1.0", "end")
        if not self.current_tool:
            self.result_text.insert("1.0", "⚠ 请选择一个工具")
            return

        kwargs = {}
        for key, entry in self.param_widgets.items():
            val = entry.get().strip()
            if val:
                kwargs[key] = val

        self.gen_btn.configure(state="disabled", text="⏳ 生成中...")
        self.progress.grid()
        self.progress.start()
        self.update()

        try:
            tool_instance = self.current_tool["class"](self.llm)
            import json
            result = tool_instance.generate(**kwargs)

            if isinstance(result, dict) and "error" in result:
                self.result_text.insert("1.0", result.get("raw", "生成失败"))
            else:
                output = json.dumps(result, ensure_ascii=False, indent=2)
                self.result_text.insert("1.0", output)
        except Exception as e:
            self.result_text.insert("1.0", f"❌ 生成出错: {e}\n")
            import logging
            logging.getLogger(__name__).exception("Tool generation failed")
        finally:
            self.progress.stop()
            self.progress.grid_remove()
            self.gen_btn.configure(state="normal", text="🧙 生成")


# ═══════════════════════════════════════════════════════════════
#  Chapter Reader & Editor Dialog  (参照 Chapter.vue 风格)
# ═══════════════════════════════════════════════════════════════
class ChapterReaderDialog(ctk.CTkToplevel):
    def __init__(self, parent, chapters, session):
        super().__init__(parent)
        self.session = session
        self.chapters = chapters
        self._current_id = None
        self._edit_mode = False
        self._images = []
        self._image_labels = []

        self.title("章节阅读")

        self.grab_set()

        w, h = 1160, 920
        sw = self.winfo_screenwidth()
        sh = self.winfo_screenheight()
        self.geometry(f"{w}x{h}+{(sw-w)//2}+{(sh-h)//2}")
        self.configure(fg_color=BOOK["bg"])
        self.minsize(960, 660)

        self.grid_columnconfigure(0, weight=0, minsize=180)
        self.grid_columnconfigure(1, weight=1)
        self.grid_rowconfigure(1, weight=1)

        self._build_content_area()
        self._build_sidebar()

        if self.chapters:
            self._load_chapter(self.chapters[0]["id"])

    def _make_chapter_menu(self, ch_id):
        menu = tkinter.Menu(self, tearoff=False)
        menu.add_command(label="编辑此章", command=lambda: self._menu_edit(ch_id))
        menu.add_command(label="验证风格", command=lambda: self._menu_verify(ch_id))
        menu.add_command(label="删除此章", command=lambda: self._menu_delete(ch_id))
        return menu

    def _menu_edit(self, ch_id):
        if self._current_id != ch_id:
            self._load_chapter(ch_id)
        if not self._edit_mode:
            self._toggle_edit()

    def _menu_verify(self, ch_id):
        if self._current_id != ch_id:
            self._load_chapter(ch_id)
        StyleVerificationDialog(self, self.session, self._current_id)

    def _menu_delete(self, ch_id):
        self._current_id = ch_id
        self._delete_chapter()

    # ── Build: sidebar ──
    def _build_sidebar(self):
        sidebar = ctk.CTkFrame(self, fg_color=BOOK["card_bg"],
                                corner_radius=BOOK["radius_lg"], width=180,
                                border_width=1, border_color=BOOK["border"])
        sidebar.grid(row=0, column=0, rowspan=2, padx=(10, 4), pady=(10, 4), sticky="nsew")
        sidebar.grid_propagate(False)
        sidebar.grid_columnconfigure(0, weight=1)

        ctk.CTkLabel(sidebar, text="章节列表",
                      font=(BOOK["font_serif_cn"], 14, "bold"),
                      text_color=BOOK["text"]).grid(row=0, column=0, padx=10, pady=(10, 6), sticky="w")

        scroll = ctk.CTkScrollableFrame(sidebar, fg_color="transparent", corner_radius=0)
        scroll.grid(row=1, column=0, sticky="nsew")
        scroll.grid_columnconfigure(0, weight=1)
        sidebar.grid_rowconfigure(1, weight=1)
        self.sidebar_scroll = scroll

        self.chapter_buttons = {}
        for i, ch in enumerate(self.chapters):
            label = f"第{ch['id']}章 {ch['title']}"
            menu = self._make_chapter_menu(ch['id'])
            btn = ctk.CTkButton(scroll, text=label,
                                font=(BOOK["font_serif_cn"], 12),
                                anchor="w", height=30,
                                fg_color="transparent",
                                text_color=BOOK["text"],
                                hover_color=BOOK["hover_bg"],
                                corner_radius=BOOK["radius"],
                                command=lambda cid=ch['id']: self._load_chapter(cid))
            btn.grid(row=i, column=0, padx=6, pady=2, sticky="ew")
            btn.bind("<Button-3>", lambda e, m=menu: m.tk_popup(e.x_root, e.y_root))
            self.chapter_buttons[ch['id']] = btn

    # ── Build: scrollable content area ──
    def _build_content_area(self):
        self.content_frame = ctk.CTkScrollableFrame(self, fg_color=BOOK["card_bg"],
                                                     corner_radius=BOOK["radius_lg"],
                                                     border_width=1, border_color=BOOK["border"])
        self.content_frame.grid(row=1, column=1, padx=(4, 10), pady=(6, 4), sticky="nsew")
        self.content_frame.grid_columnconfigure(0, weight=1)
        self.content_frame.grid_rowconfigure(2, weight=1)

        # ── content text ──
        self.content_label = ctk.CTkLabel(self.content_frame, text="",
                                           font=(BOOK["font_serif"], 16),
                                           text_color=BOOK["text"],
                                           wraplength=660, justify="left")
        self.content_label.grid(row=0, column=0, padx=36, pady=(28, 20), sticky="w")

        # ── tables section ──
        self.tables_frame = ctk.CTkFrame(self.content_frame, fg_color="transparent")
        self.tables_frame.grid(row=1, column=0, padx=20, pady=(0, 16), sticky="ew")
        self.tables_frame.grid_columnconfigure(0, weight=1)

        # ── edit panel (hidden, as child of self for full-area replacement) ──
        self.edit_frame = ctk.CTkFrame(self, fg_color=BOOK["bg"],
                                        corner_radius=BOOK["radius_lg"])
        self.edit_frame.grid_columnconfigure(1, weight=1)
        self.edit_frame.grid_remove()

        # ── image section ──
        self.image_section = ctk.CTkFrame(self.content_frame, fg_color="transparent")
        self.image_section.grid(row=3, column=0, padx=20, pady=(0, 10), sticky="ew")
        self.image_section.grid_columnconfigure(0, weight=1)

        # image gallery inner frame
        self.image_gallery = ctk.CTkFrame(self.image_section, fg_color="transparent")
        self.image_gallery.grid(row=1, column=0, sticky="w")

        # upload button
        upload_frame = ctk.CTkFrame(self.image_section, fg_color="transparent")
        upload_frame.grid(row=2, column=0, pady=(8, 4), sticky="w")
        ctk.CTkLabel(upload_frame, text="配图:",
                      font=(BOOK["font_serif_cn"], 12, "bold"),
                      text_color=BOOK["text_secondary"]).pack(side="left", padx=(0, 8))
        upload_btn = ctk.CTkButton(upload_frame, text="上传图片",
                                    font=(BOOK["font_serif_cn"], 11),
                                    height=26, corner_radius=BOOK["radius"],
                                    fg_color="transparent",
                                    text_color=BOOK["text_secondary"],
                                    hover_color=BOOK["hover_bg"],
                                    border_width=1, border_color=BOOK["border"],
                                    command=self._upload_image)
        upload_btn.pack(side="left")

        # ── transparent centered navigation ──
        nav_frame = ctk.CTkFrame(self.content_frame, fg_color="transparent")
        nav_frame.grid(row=5, column=0, padx=20, pady=(16, 24), sticky="ew")
        nav_frame.grid_columnconfigure(0, weight=1)
        inner = ctk.CTkFrame(nav_frame, fg_color="transparent")
        inner.grid(row=0, column=0)

        nav_btn_st = {"font": (BOOK["font_serif_cn"], 13), "height": 32,
                       "corner_radius": BOOK["radius"],
                       "fg_color": "transparent", "text_color": BOOK["text_secondary"],
                       "hover_color": BOOK["active_bg"]}

        self.prev_btn = ctk.CTkButton(inner, text="← 上一章", **nav_btn_st, command=self._go_prev)
        self.prev_btn.pack(side="left", padx=(0, 6))

        self.home_btn = ctk.CTkButton(inner, text="目 录", width=70, **nav_btn_st, command=self._go_home)
        self.home_btn.pack(side="left", padx=6)

        self.next_btn = ctk.CTkButton(inner, text="下一章 →", **nav_btn_st, command=self._go_next)
        self.next_btn.pack(side="left", padx=(6, 0))

    # ══════════════════════════════════════════════════════════
    #  Chapter loading & display
    # ══════════════════════════════════════════════════════════

    def _load_chapter(self, ch_id):
        self._current_id = ch_id
        ch = self.session.load_chapter(ch_id)
        if not ch:
            return

        # nav state
        has_prev = ch_id > 1
        has_next = ch_id < len(self.chapters)
        self.prev_btn.configure(state="normal" if has_prev else "disabled")
        self.next_btn.configure(state="normal" if has_next else "disabled")

        # title
        title = ch.get("title", f"第{ch_id}章")

        # format content like Chapter.vue
        content = ch.get("content", "")
        display_text = self._format_content(content)
        self.content_label.configure(text=display_text if display_text else "(空)")

        # edit fields
        self._edit_title = title
        self._edit_summary = ch.get("summary", "")
        self._edit_image_prompt = ch.get("imagePrompt", "")
        self._edit_content = content.replace("\\\\", "\\").replace("\\n", "\n")

        # tables
        self._render_tables(ch)

        # reload image gallery
        self._render_images()

        # reset edit mode
        if self._edit_mode:
            self._toggle_edit()
        self._edit_mode = False

        # scroll to top
        self.content_frame._parent_canvas.yview_moveto(0)

        # highlight sidebar
        for cid, btn in self.chapter_buttons.items():
            if cid == ch_id:
                btn.configure(fg_color=BOOK["active_bg"], text_color=BOOK["accent"])
            else:
                btn.configure(fg_color="transparent", text_color=BOOK["text"])

    def _format_content(self, content):
        """Format content like Chapter.vue: unescape, filter title line, indent."""
        if not content:
            return ""
        # unescape
        text = (content.replace("\\\\", "\\").replace("\\n", "\n").replace("\\t", "\t")
                .replace("\\r", "\r").replace('\\"', '"'))
        lines = text.split("\n")
        # filter first line if it's a chapter title
        if lines and lines[0].strip().startswith("第") and "章" in lines[0]:
            lines = lines[1:]
        # indent non-empty lines
        indent = "　　"
        formatted = []
        for line in lines:
            if line.strip():
                formatted.append(indent + line)
            else:
                formatted.append("")
        result = "\n".join(formatted).rstrip()
        return result

    def _render_tables(self, ch):
        """Render data tables like Chapter.vue's tables-section."""
        for w in self.tables_frame.winfo_children():
            w.destroy()

        tables = ch.get("tables", [])
        if not tables:
            return

        # report header
        report_header = ch.get("reportHeader")
        if report_header:
            header_frame = ctk.CTkFrame(self.tables_frame, fg_color="transparent")
            header_frame.grid(row=0, column=0, pady=(0, 8), sticky="ew")
            header_frame.grid_columnconfigure(0, weight=1)
            ctk.CTkLabel(header_frame, text=report_header.get("title", ""),
                          font=(BOOK["font_serif_cn"], 20, "bold"),
                          text_color=BOOK["text"]).grid(row=0, column=0)
            ctk.CTkLabel(header_frame, text=report_header.get("subtitle", ""),
                          font=(BOOK["font_serif_cn"], 12),
                          text_color=BOOK["text_secondary"]).grid(row=1, column=0)
            sep2 = ctk.CTkFrame(self.tables_frame, fg_color=BOOK["accent"], height=2)
            sep2.grid(row=1, column=0, pady=(0, 12), sticky="ew")

        for ti, t in enumerate(tables):
            block = ctk.CTkFrame(self.tables_frame, fg_color=BOOK["card_bg"],
                                  corner_radius=BOOK["radius"],
                                  border_width=1, border_color=BOOK["border"])
            block.grid(row=2 + ti * 2, column=0, pady=(0, 12), sticky="ew")
            block.grid_columnconfigure(0, weight=1)

            # table title
            if t.get("title"):
                ctk.CTkLabel(block, text=t["title"],
                              font=(BOOK["font_serif_cn"], 13, "bold"),
                              text_color=BOOK["text"],
                              fg_color=BOOK["sidebar_bg"],
                              corner_radius=4).grid(row=0, column=0, padx=0, pady=0, sticky="ew")

            if t.get("headers"):
                # build table grid
                headers = t["headers"]
                rows = t.get("rows", [])
                num_cols = len(headers)
                for _ri, row_data in enumerate(rows):
                    cells = row_data.get("cells", [])
                    for ci in range(num_cols):
                        cell_text = cells[ci]["text"] if ci < len(cells) else ""
                        is_highlight = cells[ci].get("highlight", False) if ci < len(cells) else False
                        if _ri == 0:
                            # header row
                            lbl = ctk.CTkLabel(block, text=headers[ci],
                                                font=(BOOK["font_serif_cn"], 12, "bold"),
                                                text_color=BOOK["text"],
                                                fg_color=BOOK["sidebar_bg"],
                                                corner_radius=0)
                            lbl.grid(row=_ri + 1, column=ci, padx=1, pady=1, sticky="nsew")
                        else:
                            fg = BOOK["active_bg"] if is_highlight else "transparent"
                            tc = BOOK["accent"] if is_highlight else BOOK["text"]
                            lbl = ctk.CTkLabel(block, text=cell_text,
                                                font=(BOOK["font_serif_cn"], 12),
                                                text_color=tc,
                                                fg_color=fg,
                                                corner_radius=0)
                            lbl.grid(row=_ri + 1, column=ci, padx=1, pady=1, sticky="nsew")
                    block.grid_rowconfigure(_ri + 1, weight=0)

                for ci in range(num_cols):
                    block.grid_columnconfigure(ci, weight=1)

                # last row highlight
                if rows:
                    last_ri = len(rows)
                    for ci in range(num_cols):
                        for w in block.grid_slaves(row=last_ri):
                            if int(w.grid_info()["column"]) == ci:
                                w.configure(fg_color=BOOK["active_bg"])

            elif t.get("html"):
                lbl = ctk.CTkLabel(block, text=t["html"][:500],
                                    font=(BOOK["font_serif_cn"], 11),
                                    text_color=BOOK["text"],
                                    wraplength=600, justify="left")
                lbl.grid(row=1, column=0, padx=8, pady=6, sticky="w")

            # note
            if t.get("note"):
                note_frame = ctk.CTkFrame(block, fg_color=BOOK["sidebar_bg"], corner_radius=4)
                note_frame.grid(row=99, column=0, padx=6, pady=(4, 6), sticky="w")
                note_frame.grid_columnconfigure(0, weight=1)
                note_lbl = ctk.CTkLabel(note_frame, text=t["note"],
                                         font=(BOOK["font_serif_cn"], 11),
                                         text_color=BOOK["text_secondary"],
                                         wraplength=580, justify="left")
                note_lbl.grid(row=0, column=0, padx=8, pady=4, sticky="w")

    # ══════════════════════════════════════════════════════════
    #  Image gallery
    # ══════════════════════════════════════════════════════════

    def _render_images(self):
        for w in self.image_gallery.winfo_children():
            w.destroy()
        self._image_labels = []
        for idx, img in enumerate(self._images):
            self._add_image_thumb(img["url"], img.get("caption", ""), idx)

    def _add_image_thumb(self, url, caption, idx):
        """Add a single image thumbnail to the gallery."""
        try:
            from PIL import Image
            img_pil = None
            if url.startswith("data:"):
                import base64
                b64 = url.split(",", 1)[-1]
                img_data = base64.b64decode(b64)
                from io import BytesIO
                img_pil = Image.open(BytesIO(img_data))
            elif os.path.exists(url):
                img_pil = Image.open(url)
            else:
                return  # skip unavailable images

            img_pil.thumbnail((140, 140))
            ctk_img = ctk.CTkImage(img_pil, size=img_pil.size)

            frame = ctk.CTkFrame(self.image_gallery, fg_color="transparent")
            frame.pack(side="left", padx=4, pady=4)

            lbl = ctk.CTkLabel(frame, image=ctk_img, text="", cursor="hand2")
            lbl.image = ctk_img  # keep reference
            lbl.pack()
            lbl.bind("<Button-1>", lambda e, u=url: self._preview_image(u))

            # delete button
            del_btn = ctk.CTkButton(frame, text="✕",
                                     width=20, height=20,
                                     corner_radius=10,
                                     fg_color=BOOK["text_secondary"],
                                     text_color=BOOK["card_bg"],
                                     hover_color=BOOK["error"],
                                     font=(BOOK["font_serif_cn"], 10),
                                     command=lambda i=idx: self._remove_image(i))
            del_btn.place(relx=1.0, x=-4, y=4, anchor="ne")

            self._image_labels.append(lbl)
        except Exception:
            pass

    def _upload_image(self):
        from tkinter import filedialog
        path = filedialog.askopenfilename(
            title="选择图片",
            filetypes=[("图片文件", "*.png *.jpg *.jpeg *.gif *.bmp *.webp")]
        )
        if not path:
            return
        ch = self.session.load_chapter(self._current_id) if self._current_id else None
        if ch:
            images = ch.get("images", [])
            if isinstance(images, list):
                images.append({"url": path, "caption": os.path.basename(path)})
                # We'd need a save mechanism; for now store locally
        self._images.append({"url": path, "caption": os.path.basename(path)})
        self._add_image_thumb(path, os.path.basename(path), len(self._images) - 1)

    def _remove_image(self, idx):
        if 0 <= idx < len(self._images):
            self._images.pop(idx)
        self._render_images()

    def _preview_image(self, url):
        preview = ctk.CTkToplevel(self)
        preview.title("图片预览")

        preview.configure(fg_color="#1a1a2e")

        try:
            from PIL import Image
            img_pil = None
            if url.startswith("data:"):
                import base64
                b64 = url.split(",", 1)[-1]
                img_data = base64.b64decode(b64)
                from io import BytesIO
                img_pil = Image.open(BytesIO(img_data))
            elif os.path.exists(url):
                img_pil = Image.open(url)

            if img_pil:
                sw = self.winfo_screenwidth()
                sh = self.winfo_screenheight()
                max_w = int(sw * 0.85)
                max_h = int(sh * 0.85)
                img_pil.thumbnail((max_w, max_h))
                ctk_img = ctk.CTkImage(img_pil, size=img_pil.size)
                lbl = ctk.CTkLabel(preview, image=ctk_img, text="")
                lbl.image = ctk_img
                lbl.pack(padx=20, pady=20)
                w, h = img_pil.width + 60, img_pil.height + 80
                preview.geometry(f"{w}x{h}+{(sw-w)//2}+{(sh-h)//2}")
        except Exception:
            ctk.CTkLabel(preview, text="无法加载图片",
                          font=(BOOK["font_serif_cn"], 14),
                          text_color=BOOK["text_secondary"]).pack(padx=40, pady=40)

        close_btn = ctk.CTkButton(preview, text="关闭",
                                    font=(BOOK["font_serif_cn"], 12),
                                    corner_radius=BOOK["radius"],
                                    fg_color=BOOK["accent"],
                                    text_color=BOOK["card_bg"],
                                    command=preview.destroy)
        close_btn.pack(pady=(0, 16))
        preview.grab_set()

    # ══════════════════════════════════════════════════════════
    #  Navigation
    # ══════════════════════════════════════════════════════════

    def _go_prev(self):
        if self._current_id and self._current_id > 1:
            self._load_chapter(self._current_id - 1)

    def _go_next(self):
        if self._current_id and self._current_id < len(self.chapters):
            self._load_chapter(self._current_id + 1)

    def _go_home(self):
        self.destroy()

    def _delete_chapter(self):
        from tkinter import messagebox
        if not self._current_id:
            return
        confirm = messagebox.askyesno(
            "确认删除",
            f"确定要删除第{self._current_id}章吗？\n\n"
            "删除后后续章节的编号将自动前移（如ID 4→3、5→4...）。\n"
            "此操作不可撤销。"
        )
        if not confirm:
            return

        success = self.session.delete_chapter(self._current_id)
        if success:
            self.chapters = self.session.list_chapters()
            self._rebuild_sidebar()
            if self.chapters:
                target_id = min(self._current_id, len(self.chapters))
                self._load_chapter(self.chapters[target_id - 1]["id"])
            else:
                self.destroy()
            messagebox.showinfo("删除完成", f"第{self._current_id}章已删除")
        else:
            messagebox.showerror("删除失败", f"删除第{self._current_id}章失败")

    def _rebuild_sidebar(self):
        self.chapter_buttons = {}
        for w in self.sidebar_scroll.winfo_children():
            w.destroy()
        for i, ch in enumerate(self.chapters):
            label = f"第{ch['id']}章 {ch['title']}"
            menu = self._make_chapter_menu(ch['id'])
            btn = ctk.CTkButton(self.sidebar_scroll, text=label,
                                font=(BOOK["font_serif_cn"], 12),
                                anchor="w", height=30,
                                fg_color="transparent",
                                text_color=BOOK["text"],
                                hover_color=BOOK["hover_bg"],
                                corner_radius=BOOK["radius"],
                                command=lambda cid=ch['id']: self._load_chapter(cid))
            btn.grid(row=i, column=0, padx=6, pady=2, sticky="ew")
            btn.bind("<Button-3>", lambda e, m=menu: m.tk_popup(e.x_root, e.y_root))
            self.chapter_buttons[ch['id']] = btn

    # ══════════════════════════════════════════════════════════
    #  Edit mode (like Chapter.vue's edit-toggle)
    # ══════════════════════════════════════════════════════════

    def _toggle_edit(self):
        self._edit_mode = not self._edit_mode
        if self._edit_mode:
            self._show_edit_panel()
        else:
            self._hide_edit_panel()

    def _show_edit_panel(self):
        # hide entire content frame, replace with edit panel
        self.content_frame.grid_remove()

        self.edit_frame.grid(row=1, column=1, padx=(4, 10), pady=(6, 4), sticky="nsew")
        self.edit_frame.grid_columnconfigure(1, weight=1)
        self.edit_frame.grid_rowconfigure(3, weight=1)

        for w in self.edit_frame.winfo_children():
            w.destroy()

        row = 0
        fields = [
            ("标题", "title", self._edit_title),
            ("摘要", "summary", self._edit_summary),
            ("配图提示词", "image_prompt", self._edit_image_prompt),
        ]
        self._edit_entries = {}
        for label_text, key, val in fields:
            ctk.CTkLabel(self.edit_frame, text=label_text,
                          font=(BOOK["font_serif_cn"], 12),
                          text_color=BOOK["text_secondary"]).grid(
                row=row, column=0, padx=(12, 6), pady=(8, 0), sticky="w")
            entry = ctk.CTkEntry(self.edit_frame,
                                  font=(BOOK["font_serif_cn"], 13),
                                  height=32, corner_radius=BOOK["radius"],
                                  fg_color=BOOK["card_bg"],
                                  border_color=BOOK["border"],
                                  text_color=BOOK["text"])
            entry.grid(row=row, column=1, padx=(0, 12), pady=(8, 0), sticky="ew")
            entry.insert(0, val)
            self._edit_entries[key] = entry
            row += 1

        # content textarea
        ctk.CTkLabel(self.edit_frame, text="正文",
                      font=(BOOK["font_serif_cn"], 12),
                      text_color=BOOK["text_secondary"]).grid(
            row=row, column=0, padx=(12, 6), pady=(8, 0), sticky="nw")
        self._edit_content_box = ctk.CTkTextbox(self.edit_frame,
                                                  font=(BOOK["font_mono"], 12),
                                                  wrap="word",
                                                  fg_color=BOOK["card_bg"],
                                                  text_color=BOOK["text"],
                                                  border_width=1,
                                                  border_color=BOOK["border"],
                                                  corner_radius=BOOK["radius"])
        self._edit_content_box.grid(row=row, column=1, padx=(0, 12), pady=(8, 4), sticky="nsew")
        self._edit_content_box.insert("1.0", self._edit_content)
        row += 1

        # buttons
        btn_frame = ctk.CTkFrame(self.edit_frame, fg_color="transparent")
        btn_frame.grid(row=row, column=0, columnspan=2, pady=(8, 12))
        self._edit_msg = ctk.CTkLabel(btn_frame, text="",
                                       font=(BOOK["font_serif_cn"], 11),
                                       text_color=BOOK["success"])
        self._edit_msg.pack(side="top")
        btn_inner = ctk.CTkFrame(btn_frame, fg_color="transparent")
        btn_inner.pack(side="top", pady=(4, 0))
        ctk.CTkButton(btn_inner, text="保存到本地",
                       font=(BOOK["font_serif_cn"], 12),
                       height=30, corner_radius=BOOK["radius"],
                       fg_color=BOOK["accent"],
                       text_color=BOOK["card_bg"],
                       command=self._save_edit).pack(side="left", padx=4)
        ctk.CTkButton(btn_inner, text="复制 JSON",
                       font=(BOOK["font_serif_cn"], 12),
                       height=30, corner_radius=BOOK["radius"],
                       fg_color="transparent",
                       text_color=BOOK["text_secondary"],
                       hover_color=BOOK["hover_bg"],
                       border_width=1, border_color=BOOK["border"],
                       command=self._copy_json).pack(side="left", padx=4)

    def _hide_edit_panel(self):
        self.edit_frame.grid_remove()
        self.content_frame.grid(row=1, column=1, padx=(4, 10), pady=(6, 4), sticky="nsew")

    def _save_edit(self):
        if self._current_id is None:
            return
        title = self._edit_entries["title"].get().strip()
        summary = self._edit_entries["summary"].get().strip()
        image_prompt = self._edit_entries["image_prompt"].get().strip()
        content = self._edit_content_box.get("1.0", "end-1c")

        try:
            self.session.update_chapter_content(self._current_id, content, new_title=title)
            self._edit_msg.configure(text="✓ 已保存")
            self._load_chapter(self._current_id)
        except Exception as e:
            self._edit_msg.configure(text=f"保存失败: {e}",
                                      text_color=BOOK["error"])

    def _copy_json(self):
        if self._current_id is None:
            return
        ch = self.session.load_chapter(self._current_id)
        if not ch:
            return
        import json
        data = {
            "id": ch.get("id", self._current_id),
            "volume": ch.get("volume", 1),
            "title": self._edit_entries["title"].get().strip(),
            "summary": self._edit_entries["summary"].get().strip(),
            "imagePrompt": self._edit_entries["image_prompt"].get().strip(),
            "content": self._edit_content_box.get("1.0", "end-1c"),
        }
        try:
            text = json.dumps(data, ensure_ascii=False, indent=2)
            self.clipboard_clear()
            self.clipboard_append(text)
            self._edit_msg.configure(text="✓ JSON 已复制到剪贴板")
        except Exception as e:
            self._edit_msg.configure(text=f"复制失败: {e}",
                                      text_color=BOOK["error"])




# ═══════════════════════════════════════════════════════════════
#  Style Verification Dialog (separate window)
# ═══════════════════════════════════════════════════════════════
class StyleVerificationDialog(ctk.CTkToplevel):
    def __init__(self, parent, session, chapter_id):
        super().__init__(parent)
        self.session = session
        self._chapter_id = chapter_id
        self._parent = parent

        self.title(f"风格验证 - 第{chapter_id}章")


        w, h = 620, 520
        sw = self.winfo_screenwidth()
        sh = self.winfo_screenheight()
        self.geometry(f"{w}x{h}+{(sw-w)//2}+{(sh-h)//2}")
        self.configure(fg_color=BOOK["bg"])
        self.minsize(480, 360)

        self.grid_columnconfigure(0, weight=1)
        self.grid_rowconfigure(1, weight=1)

        # header
        header_frame = ctk.CTkFrame(self, fg_color=BOOK["card_bg"],
                                     corner_radius=BOOK["radius_lg"])
        header_frame.grid(row=0, column=0, padx=12, pady=(12, 4), sticky="ew")
        header_frame.grid_columnconfigure(0, weight=1)

        inner_h = ctk.CTkFrame(header_frame, fg_color="transparent")
        inner_h.pack(fill="x", padx=12, pady=8)

        ctk.CTkLabel(inner_h, text="风格验证",
                      font=(BOOK["font_serif_cn"], 15, "bold"),
                      text_color=BOOK["text"]).pack(side="left")

        self.verify_btn = ctk.CTkButton(inner_h, text="开始验证",
                                         font=(BOOK["font_serif_cn"], 12),
                                         width=90, height=28,
                                         corner_radius=BOOK["radius"],
                                         fg_color=BOOK["accent"],
                                         text_color=BOOK["card_bg"],
                                         command=self._run_verify)
        self.verify_btn.pack(side="right", padx=(4, 0))

        self.auto_fix_btn = ctk.CTkButton(inner_h, text="自动修改",
                                            font=(BOOK["font_serif_cn"], 12),
                                            width=80, height=28,
                                            corner_radius=BOOK["radius"],
                                            fg_color=BOOK["error"],
                                            text_color=BOOK["card_bg"],
                                            command=self._run_auto_fix)
        self.auto_fix_btn.pack(side="right", padx=(4, 0))
        self.auto_fix_btn.configure(state="disabled")

        self.verify_progress = ctk.CTkLabel(inner_h, text="",
                                             font=(BOOK["font_serif_cn"], 11),
                                             text_color=BOOK["text_secondary"])
        self.verify_progress.pack(side="right", padx=(8, 4))

        # progress bar
        self.verify_progress_bar = ctk.CTkProgressBar(header_frame,
                                                       height=6, corner_radius=3,
                                                       fg_color=BOOK["border"],
                                                       progress_color=BOOK["accent"])
        self.verify_progress_bar.pack(fill="x", padx=12, pady=(0, 8))
        self.verify_progress_bar.set(0)
        self.verify_progress_bar.pack_forget()

        # result area
        self.verify_result = ctk.CTkTextbox(self,
                                              font=(BOOK["font_mono"], 12),
                                              wrap="word",
                                              fg_color=BOOK["card_bg"],
                                              text_color=BOOK["text"],
                                              corner_radius=BOOK["radius_lg"])
        self.verify_result.grid(row=1, column=0, padx=12, pady=(4, 8), sticky="nsew")

        # close button
        btn_frame = ctk.CTkFrame(self, fg_color="transparent")
        btn_frame.grid(row=2, column=0, padx=12, pady=(0, 10), sticky="e")
        ctk.CTkButton(btn_frame, text="关闭",
                       font=(BOOK["font_serif_cn"], 12),
                       width=80, height=30,
                       fg_color=BOOK["accent"],
                       text_color=BOOK["card_bg"],
                       corner_radius=BOOK["radius"],
                       command=self.destroy).pack()

        self.grab_set()

    def _run_verify(self):
        if self._chapter_id is None:
            return
        self.verify_btn.configure(state="disabled", text="验证中...")
        self.verify_progress.configure(text="正在验证...")
        self.auto_fix_btn.configure(state="disabled")
        self.verify_progress_bar.set(0)
        self.verify_progress_bar.pack(fill="x", padx=12, pady=(0, 8))

        def on_progress(stage, pct):
            self.after(0, lambda: self.verify_progress.configure(text=stage))
            self.after(0, lambda: self.verify_progress_bar.set(pct))

        def task():
            try:
                result = self.session.verify_chapter_style(
                    self._chapter_id, progress_callback=on_progress)
                self.after(0, lambda: self._show_verify_result(result))
            except Exception as e:
                self.after(0, lambda: self._show_verify_error(str(e)))

        threading.Thread(target=task, daemon=True).start()

    def _show_verify_result(self, result):
        self.verify_btn.configure(state="normal", text="开始验证")
        self.verify_progress_bar.pack_forget()
        report = result.get("report", "")
        passed = result.get("passed", False)
        status = "✓ 合格" if passed else "✗ 未通过"
        self.verify_progress.configure(text=status)
        self.verify_result.delete("1.0", "end")
        self.verify_result.insert("1.0", report)
        self.auto_fix_btn.configure(state="normal" if not passed else "disabled")

    def _show_verify_error(self, error):
        self.verify_btn.configure(state="normal", text="开始验证")
        self.verify_progress_bar.pack_forget()
        self.verify_progress.configure(text="✗ 错误")
        self.verify_result.delete("1.0", "end")
        self.verify_result.insert("1.0", f"验证失败: {error}")
        self.auto_fix_btn.configure(state="disabled")

    def _run_auto_fix(self):
        if self._chapter_id is None:
            return
        self.auto_fix_btn.configure(state="disabled", text="修改中...")
        self.verify_btn.configure(state="disabled")
        report = self.verify_result.get("1.0", "end-1c")
        if not report.strip():
            return
        self.verify_progress_bar.set(0)
        self.verify_progress_bar.pack(fill="x", padx=12, pady=(0, 8))

        # load original content before fix
        ch = self.session.load_chapter(self._chapter_id)
        original_content = ch.get("content", "") if ch else ""

        def on_progress(stage, pct):
            self.after(0, lambda: self.verify_progress.configure(text=stage))
            self.after(0, lambda: self.verify_progress_bar.set(pct))

        def task():
            try:
                fixed = self.session.fix_chapter_style(
                    self._chapter_id, report,
                    progress_callback=on_progress, save=False)
                if fixed is not None:
                    self.after(0, lambda: self._show_diff(original_content, fixed))
            except Exception as e:
                self.after(0, lambda e=e: messagebox.showerror("自动修改失败", str(e)))
            finally:
                self.after(0, lambda: self.auto_fix_btn.configure(state="normal", text="自动修改"))
                self.after(0, lambda: self.verify_btn.configure(state="normal"))

        threading.Thread(target=task, daemon=True).start()

    def _show_diff(self, original_content, fixed_content):
        self.verify_progress_bar.pack_forget()
        self.verify_progress.configure(text="✓ 修改完成，请预览确认")
        DiffPreviewDialog(self, self.session, self._chapter_id,
                          original_content, fixed_content,
                          reader_ref=self._parent)


# ═══════════════════════════════════════════════════════════════
#  Diff Preview Dialog — synced scroll + WinMerge-style diff
# ═══════════════════════════════════════════════════════════════
class DiffPreviewDialog(ctk.CTkToplevel):
    def __init__(self, parent, session, chapter_id, original_content, fixed_content,
                 reader_ref=None):
        super().__init__(parent)
        self.session = session
        self._chapter_id = chapter_id
        self._original = original_content
        self._fixed = fixed_content
        self._saved = False
        self._reader_ref = reader_ref

        self.title(f"修改预览 - 第{chapter_id}章")

        w, h = 900, 660
        sw = self.winfo_screenwidth()
        sh = self.winfo_screenheight()
        self.geometry(f"{w}x{h}+{(sw-w)//2}+{(sh-h)//2}")
        self.configure(fg_color=BOOK["bg"])
        self.minsize(640, 420)

        self.grid_columnconfigure(0, weight=1)
        self.grid_rowconfigure(1, weight=1)

        # header
        head = ctk.CTkFrame(self, fg_color=BOOK["card_bg"],
                             corner_radius=BOOK["radius_lg"])
        head.grid(row=0, column=0, padx=12, pady=(12, 4), sticky="ew")
        head.grid_columnconfigure(0, weight=1)

        head_inner = ctk.CTkFrame(head, fg_color="transparent")
        head_inner.pack(fill="x", padx=12, pady=8)

        ctk.CTkLabel(head_inner, text="修改预览 — 请对比并确认是否保存",
                      font=(BOOK["font_serif_cn"], 14, "bold"),
                      text_color=BOOK["text"]).pack(side="left")

        self._diff_stats = ctk.CTkLabel(head_inner, text="",
                                         font=(BOOK["font_serif_cn"], 11),
                                         text_color=BOOK["text_secondary"])
        self._diff_stats.pack(side="right")

        # body: two-column + shared scrollbar
        body = ctk.CTkFrame(self, fg_color="transparent")
        body.grid(row=1, column=0, padx=12, pady=4, sticky="nsew")
        body.grid_columnconfigure(0, weight=1)
        body.grid_columnconfigure(1, weight=1)
        body.grid_columnconfigure(2, weight=0)
        body.grid_rowconfigure(0, weight=1)

        # ── left: original (read-only) ──
        left_frame = ctk.CTkFrame(body, fg_color=BOOK["card_bg"],
                                   corner_radius=BOOK["radius_lg"])
        left_frame.grid(row=0, column=0, padx=(0, 3), sticky="nsew")
        left_frame.grid_columnconfigure(0, weight=1)
        left_frame.grid_rowconfigure(1, weight=1)

        ctk.CTkLabel(left_frame, text="原文 (只读)",
                      font=(BOOK["font_serif_cn"], 12, "bold"),
                      text_color=BOOK["text_secondary"]).grid(
            row=0, column=0, padx=10, pady=(8, 2), sticky="w")

        # use tkinter.Text for full scrollbar control
        self._orig_text = tkinter.Text(left_frame,
                                        font=(BOOK["font_mono"], 11),
                                        wrap="word",
                                        relief="flat",
                                        borderwidth=0,
                                        padx=6, pady=4,
                                        bg=BOOK["bg"],
                                        fg=BOOK["text"],
                                        insertbackground=BOOK["text"])
        self._orig_text.grid(row=1, column=0, padx=6, pady=(0, 8), sticky="nsew")
        self._orig_text.configure(state="normal")

        # ── right: fixed (editable) ──
        right_frame = ctk.CTkFrame(body, fg_color=BOOK["card_bg"],
                                    corner_radius=BOOK["radius_lg"])
        right_frame.grid(row=0, column=1, padx=(3, 0), sticky="nsew")
        right_frame.grid_columnconfigure(0, weight=1)
        right_frame.grid_rowconfigure(1, weight=1)

        fix_header = ctk.CTkFrame(right_frame, fg_color="transparent")
        fix_header.grid(row=0, column=0, padx=10, pady=(8, 2), sticky="ew")

        ctk.CTkLabel(fix_header, text="修改后 (可编辑)",
                      font=(BOOK["font_serif_cn"], 12, "bold"),
                      text_color=BOOK["text_secondary"]).pack(side="left")

        self._fixed_text = tkinter.Text(right_frame,
                                         font=(BOOK["font_mono"], 11),
                                         wrap="word",
                                         relief="flat",
                                         borderwidth=0,
                                         padx=6, pady=4,
                                         bg=BOOK["bg"],
                                         fg=BOOK["text"],
                                         insertbackground=BOOK["text"])
        self._fixed_text.grid(row=1, column=0, padx=6, pady=(0, 8), sticky="nsew")

        # ── shared vertical scrollbar ──
        self._v_scroll = tkinter.Scrollbar(body, orient="vertical",
                                            elementborderwidth=0,
                                            bg=BOOK["border"],
                                            troughcolor=BOOK["bg"])
        self._v_scroll.grid(row=0, column=2, sticky="ns")

        # wire scrollbar <-> both text widgets
        self._scrolling = False
        self._orig_text.configure(yscrollcommand=self._on_orig_scroll)
        self._fixed_text.configure(yscrollcommand=self._on_fixed_scroll)
        self._v_scroll.configure(command=self._sync_both)

        # sync mousewheel across both panels
        self._orig_text.bind("<MouseWheel>", self._on_mousewheel)
        self._fixed_text.bind("<MouseWheel>", self._on_mousewheel)

        # populate with diff-highlighted content
        self._populate_diffs()

        # ── bottom buttons ──
        btn_frame = ctk.CTkFrame(self, fg_color="transparent")
        btn_frame.grid(row=2, column=0, padx=12, pady=(4, 12), sticky="e")

        ctk.CTkButton(btn_frame, text="放弃修改",
                       font=(BOOK["font_serif_cn"], 12),
                       width=100, height=32,
                       fg_color="transparent",
                       text_color=BOOK["text_secondary"],
                       hover_color=BOOK["hover_bg"],
                       border_width=1, border_color=BOOK["border"],
                       corner_radius=BOOK["radius"],
                       command=self._discard).pack(side="right", padx=(8, 0))

        self._save_btn = ctk.CTkButton(btn_frame, text="保存修改",
                                        font=(BOOK["font_serif_cn"], 12, "bold"),
                                        width=100, height=32,
                                        fg_color=BOOK["accent"],
                                        text_color=BOOK["card_bg"],
                                        corner_radius=BOOK["radius"],
                                        command=self._save)
        self._save_btn.pack(side="right")

        self.grab_set()
        self.protocol("WM_DELETE_WINDOW", self._discard)

    # ── diff computation ─────────────────────────────────────

    def _populate_diffs(self):
        import difflib
        orig_lines = self._original.splitlines(True)
        fixed_lines = self._fixed.splitlines(True)

        matcher = difflib.SequenceMatcher(None, orig_lines, fixed_lines)

        # configure tags
        self._orig_text.tag_config("deleted",
                                    background="#f5d0d0")
        self._orig_text.tag_config("equal_orig",
                                    background=BOOK["bg"])
        self._fixed_text.tag_config("added",
                                     background="#d0f0d0")
        self._fixed_text.tag_config("equal_fixed",
                                     background=BOOK["bg"])

        add_count = 0
        del_count = 0

        orig_tags = []
        fixed_tags = []

        for op, i1, i2, j1, j2 in matcher.get_opcodes():
            if op == "equal":
                for line in orig_lines[i1:i2]:
                    orig_tags.append((line, "equal_orig"))
                for line in fixed_lines[j1:j2]:
                    fixed_tags.append((line, "equal_fixed"))
            elif op == "replace":
                del_count += (i2 - i1)
                add_count += (j2 - j1)
                for line in orig_lines[i1:i2]:
                    orig_tags.append((line, "deleted"))
                for line in fixed_lines[j1:j2]:
                    fixed_tags.append((line, "added"))
            elif op == "delete":
                del_count += (i2 - i1)
                for line in orig_lines[i1:i2]:
                    orig_tags.append((line, "deleted"))
            elif op == "insert":
                add_count += (j2 - j1)
                for line in fixed_lines[j1:j2]:
                    fixed_tags.append((line, "added"))

        # insert orig
        self._orig_text.configure(state="normal")
        self._orig_text.delete("1.0", "end")
        for text, tag in orig_tags:
            self._orig_text.insert("end", text, tag)
        self._orig_text.configure(state="disabled")

        # insert fixed
        self._fixed_text.delete("1.0", "end")
        for text, tag in fixed_tags:
            self._fixed_text.insert("end", text, tag)

        # stats
        total = add_count + del_count
        if total > 0:
            self._diff_stats.configure(
                text=f"删除 {del_count} 行  +  新增 {add_count} 行")
        else:
            self._diff_stats.configure(text="内容一致，无差异")

    # ── scroll syncing ───────────────────────────────────────

    def _on_orig_scroll(self, *args):
        if not self._scrolling:
            self._scrolling = True
            self._v_scroll.set(*args)
            self._fixed_text.yview_moveto(args[0])
            self._scrolling = False

    def _on_fixed_scroll(self, *args):
        if not self._scrolling:
            self._scrolling = True
            self._v_scroll.set(*args)
            self._orig_text.yview_moveto(args[0])
            self._scrolling = False

    def _sync_both(self, action, value, *args):
        if not self._scrolling:
            self._scrolling = True
            self._orig_text.yview(action, value)
            self._fixed_text.yview(action, value)
            self._scrolling = False

    def _on_mousewheel(self, event):
        if not self._scrolling:
            self._scrolling = True
            delta = -1 if event.delta > 0 else 1
            self._orig_text.yview_scroll(delta, "units")
            self._fixed_text.yview_scroll(delta, "units")
            self._v_scroll.set(*self._orig_text.yview())
            self._scrolling = False

    # ── save / discard ───────────────────────────────────────

    def _save(self):
        content = self._fixed_text.get("1.0", "end-1c")
        try:
            self.session.update_chapter_content(self._chapter_id, content)
            # refresh the ChapterReaderDialog immediately
            if self._reader_ref is not None:
                try:
                    self._reader_ref._load_chapter(self._chapter_id)
                    self._reader_ref.update_idletasks()
                except Exception:
                    pass
            messagebox.showinfo("保存完成", f"第{self._chapter_id}章修改已保存。")
            # close parent StyleVerificationDialog so reader is visible
            try:
                self.master.destroy()
            except Exception:
                pass
            self.destroy()
        except Exception as e:
            messagebox.showerror("保存失败", str(e))

    def _discard(self):
        self.destroy()

    def destroy(self):
        super().destroy()


# ═══════════════════════════════════════════════════════════════
#  Character Manager Dialog
# ═══════════════════════════════════════════════════════════════
class CharacterManagerDialog(ctk.CTkToplevel):
    def __init__(self, parent, session):
        super().__init__(parent)
        self.session = session
        self.title("角色管理")
        self.geometry("780x580")
        self.minsize(600, 450)

        self.columnconfigure(0, weight=1)
        self.rowconfigure(0, weight=0)
        self.rowconfigure(1, weight=1)
        self.rowconfigure(2, weight=0)

        # ── Toolbar ──
        toolbar = ctk.CTkFrame(self, fg_color="transparent")
        toolbar.grid(row=0, column=0, padx=10, pady=(10, 4), sticky="ew")
        toolbar.columnconfigure(4, weight=1)

        ctk.CTkButton(toolbar, text="🔄 刷新", width=80,
                       command=self._refresh).grid(row=0, column=0, padx=(0, 6))
        ctk.CTkButton(toolbar, text="＋ 新建", width=80,
                       command=self._create).grid(row=0, column=1, padx=(0, 6))
        ctk.CTkButton(toolbar, text="✎ 编辑", width=80,
                       command=self._edit_selected).grid(row=0, column=2, padx=(0, 6))
        ctk.CTkButton(toolbar, text="📖 从章节提取", width=100,
                       command=self._extract_from_chapters).grid(row=0, column=3, padx=(0, 6))
        ctk.CTkButton(toolbar, text="✖ 删除", width=80,
                       command=self._delete_selected, fg_color=WIN11["error"],
                       hover_color="#A82B2B").grid(row=0, column=4, padx=(0, 6), sticky="e")

        # ── Character list ──
        self.list_frame = ctk.CTkScrollableFrame(self, fg_color=WIN11["card_bg"],
                                                   corner_radius=WIN11["radius_lg"])
        self.list_frame.grid(row=1, column=0, padx=10, pady=4, sticky="nsew")
        self.list_frame.columnconfigure(0, weight=1)

        # ── Character detail panel (必须在 _refresh 之前创建) ──
        self.detail_text = ctk.CTkTextbox(self, height=180, wrap="word",
                                            font=(WIN11["font_mono"], 11),
                                            fg_color=WIN11["card_bg"],
                                            corner_radius=WIN11["radius_lg"])
        self.detail_text.grid(row=2, column=0, padx=10, pady=(4, 10), sticky="ew")

        self._refresh()

        self.protocol("WM_DELETE_WINDOW", self.destroy)

    def _refresh(self):
        for w in self.list_frame.winfo_children():
            w.destroy()
        chars = self.session.list_characters()
        if not chars:
            ctk.CTkLabel(self.list_frame, text="暂无角色，请先创作章节或手动创建",
                          fg_color=WIN11["card_bg"], anchor="w",
                          text_color=WIN11["text_secondary"]).grid(row=0, column=0, padx=6, pady=8, sticky="ew")
            self.detail_text.delete("1.0", "end")
            self.detail_text.insert("1.0", "选择角色查看详情")
            return

        self._char_buttons = {}
        for i, c in enumerate(chars):
            traits = "、".join(c["traits"][:3]) if c["traits"] else "--"
            star = "★ " if c.get("isMain") else ""
            group_tag = f" [{c.get('group','')}]" if c.get("group") else ""
            label = f"{star}{c['name']}{group_tag}  ({c.get('role','')})  —  {traits}"
            btn = ctk.CTkButton(self.list_frame, text=label, anchor="w", height=32,
                                 fg_color="transparent", text_color=WIN11["text"],
                                 hover_color=WIN11["hover_bg"],
                                 corner_radius=6,
                                 command=lambda n=c["name"]: self._show_detail(n))
            btn.grid(row=i, column=0, padx=4, pady=1, sticky="ew")
            self._char_buttons[c["name"]] = btn

    def _show_detail(self, name):
        profile = self.session.view_character(name)
        if not profile:
            return
        self.detail_text.delete("1.0", "end")
        lines = [f"【{profile.get('name', '')}】"]
        if profile.get("title"):
            lines.append(f"  头衔: {profile['title']}")
        lines.append(f"  身份: {profile.get('role', '--')}")
        if profile.get("aliases"):
            lines.append(f"  别称: {'、'.join(profile['aliases'])}")
        if profile.get("group"):
            lines.append(f"  分组: {profile['group']}")
        if profile.get("isMain"):
            lines.append(f"  核心主角: 是")
        if profile.get("appearance"):
            lines.append(f"  外貌: {profile['appearance']}")
        if profile.get("background"):
            lines.append(f"  背景: {profile['background']}")
        lines.append(f"  描述: {profile.get('description', '--')}")
        if profile.get("firstAppearance"):
            lines.append(f"  首次登场: {profile['firstAppearance']}")
        traits = profile.get("traits", [])
        if traits:
            lines.append(f"  性格: {'、'.join(traits)}")
        rels = profile.get("relationships", [])
        if rels:
            lines.append(f"  关系:")
            for r in rels:
                lines.append(f"    - {r.get('name', '')} ({r.get('relation', '')})")
        self.detail_text.insert("1.0", "\n".join(lines))

    def _extract_from_chapters(self):
        from tkinter import messagebox
        import threading
        def task():
            try:
                n = self.session.extract_all_characters()
                self.after(0, lambda: messagebox.showinfo("提取完成", f"已从 {n} 章节中提取角色"))
                self.after(0, self._refresh)
            except Exception as e:
                self.after(0, lambda: messagebox.showerror("提取失败", str(e)))
        threading.Thread(target=task, daemon=True).start()
        messagebox.showinfo("提取中", "正在从已有章节提取角色，完成后将通知您")

    def _create(self):
        dlg = CharacterEditDialog(self, self.session, None)
        self.wait_window(dlg)
        self._refresh()

    def _edit_selected(self):
        chars = self.session.list_characters()
        if not chars:
            return
        names = [c["name"] for c in chars]
        dlg = CharacterSelectDialog(self, "编辑", names)
        self.wait_window(dlg)
        name = dlg.result
        if name:
            dlg2 = CharacterEditDialog(self, self.session, name)
            self.wait_window(dlg2)
            self._refresh()

    def _delete_selected(self):
        chars = self.session.list_characters()
        if not chars:
            return
        names = [c["name"] for c in chars]
        dlg = CharacterSelectDialog(self, "删除", names)
        self.wait_window(dlg)
        name = dlg.result
        if name:
            from tkinter import messagebox
            confirm = messagebox.askyesno("确认删除", f"确定要删除角色「{name}」吗？")
            if confirm:
                self.session.delete_character(name)
                self._refresh()


class CharacterSelectDialog(ctk.CTkToplevel):
    """角色选择下拉弹窗"""
    def __init__(self, parent, action, names):
        super().__init__(parent)
        self.title(action)
        self.result = None
        self.geometry("360x180")
        self.minsize(300, 150)
        self.resizable(False, False)

        self.transient(parent)
        self.grab_set()

        self.columnconfigure(0, weight=1)
        self.rowconfigure(0, weight=1)

        frame = ctk.CTkFrame(self, fg_color=WIN11["card_bg"],
                             corner_radius=WIN11["radius_lg"])
        frame.grid(row=0, column=0, padx=20, pady=20, sticky="nsew")
        frame.columnconfigure(0, weight=1)

        ctk.CTkLabel(frame, text=f"请选择要{action}的角色:",
                      anchor="w").grid(row=0, column=0, padx=10, pady=(10, 4), sticky="w")

        self.combo = ctk.CTkComboBox(frame, values=names, state="readonly")
        self.combo.grid(row=1, column=0, padx=10, pady=4, sticky="ew")
        if names:
            self.combo.set(names[0])

        btn_frame = ctk.CTkFrame(frame, fg_color="transparent")
        btn_frame.grid(row=2, column=0, padx=10, pady=(10, 6), sticky="ew")
        btn_frame.columnconfigure((0, 1), weight=1)

        ctk.CTkButton(btn_frame, text="取消",
                       command=self.destroy).grid(row=0, column=0, padx=(0, 4))
        ctk.CTkButton(btn_frame, text="确定",
                       command=self._confirm).grid(row=0, column=1, padx=(4, 0))

        self.bind("<Return>", lambda e: self._confirm())
        self.bind("<Escape>", lambda e: self.destroy())

    def _confirm(self):
        self.result = self.combo.get()
        self.destroy()


class CharacterEditDialog(ctk.CTkToplevel):
    """新建/编辑角色弹窗（支持完整档案字段）"""
    def __init__(self, parent, session, name=None):
        super().__init__(parent)
        self.session = session
        self.is_new = name is None

        if self.is_new:
            self.title("新建角色")
            self.data = {"name": "", "title": "", "role": "", "aliases": [], "group": "",
                         "isMain": False, "description": "", "appearance": "",
                         "background": "", "traits": [], "relationships": []}
        else:
            self.title(f"编辑角色: {name}")
            profile = session.view_character(name)
            self.data = profile if profile else {"name": name, "title": "", "role": "",
                                                  "aliases": [], "group": "", "isMain": False,
                                                  "description": "", "appearance": "",
                                                  "background": "", "traits": [], "relationships": []}

        self.geometry("620x900")
        self.minsize(520, 500)
        self.columnconfigure(0, weight=1)
        self.rowconfigure(0, weight=1)
        self.rowconfigure(1, weight=0)

        # ── Form ──
        form = ctk.CTkScrollableFrame(self, fg_color=WIN11["card_bg"],
                                       corner_radius=WIN11["radius_lg"])
        form.grid(row=0, column=0, padx=10, pady=10, sticky="nsew")
        form.columnconfigure(1, weight=1)

        row = 0
        # 姓名
        ctk.CTkLabel(form, text="姓名:", anchor="w").grid(row=row, column=0, padx=(10, 4), pady=6, sticky="w")
        self.name_var = ctk.StringVar(value=self.data.get("name", ""))
        ctk.CTkEntry(form, textvariable=self.name_var).grid(row=row, column=1, padx=(0, 10), pady=6, sticky="ew")
        row += 1

        # 头衔
        ctk.CTkLabel(form, text="头衔:", anchor="w").grid(row=row, column=0, padx=(10, 4), pady=6, sticky="w")
        self.title_var = ctk.StringVar(value=self.data.get("title", ""))
        ctk.CTkEntry(form, textvariable=self.title_var,
                      placeholder_text="如: 太宗皇帝").grid(row=row, column=1, padx=(0, 10), pady=6, sticky="ew")
        row += 1

        # 身份
        ctk.CTkLabel(form, text="身份:", anchor="w").grid(row=row, column=0, padx=(10, 4), pady=6, sticky="w")
        self.role_var = ctk.StringVar(value=self.data.get("role", ""))
        ctk.CTkEntry(form, textvariable=self.role_var).grid(row=row, column=1, padx=(0, 10), pady=6, sticky="ew")
        row += 1

        # 别称
        ctk.CTkLabel(form, text="别称:", anchor="w").grid(row=row, column=0, padx=(10, 4), pady=6, sticky="w")
        aliases_str = "、".join(self.data.get("aliases", []))
        self.aliases_var = ctk.StringVar(value=aliases_str)
        ctk.CTkEntry(form, textvariable=self.aliases_var,
                      placeholder_text="顿号分隔，如: 陛下、圣上").grid(row=row, column=1, padx=(0, 10), pady=6, sticky="ew")
        row += 1

        # 分组
        ctk.CTkLabel(form, text="分组:", anchor="w").grid(row=row, column=0, padx=(10, 4), pady=6, sticky="w")
        self.group_var = ctk.StringVar(value=self.data.get("group", ""))
        ctk.CTkEntry(form, textvariable=self.group_var,
                      placeholder_text="li/李氏 donggong/东宫 court/朝堂 external/外部").grid(row=row, column=1, padx=(0, 10), pady=6, sticky="ew")
        row += 1

        # 是否主角
        self.is_main_var = ctk.BooleanVar(value=self.data.get("isMain", False))
        ctk.CTkCheckBox(form, text="核心主角", variable=self.is_main_var).grid(row=row, column=0, columnspan=2, padx=10, pady=4, sticky="w")
        row += 1

        # 外貌
        ctk.CTkLabel(form, text="外貌:", anchor="w").grid(row=row, column=0, padx=(10, 4), pady=6, sticky="w")
        self.appearance_text = ctk.CTkTextbox(form, height=100, wrap="word")
        self.appearance_text.grid(row=row, column=1, padx=(0, 10), pady=6, sticky="ew")
        self.appearance_text.insert("1.0", self.data.get("appearance", ""))
        row += 1

        # 背景
        ctk.CTkLabel(form, text="背景:", anchor="w").grid(row=row, column=0, padx=(10, 4), pady=6, sticky="w")
        self.bg_text = ctk.CTkTextbox(form, height=100, wrap="word")
        self.bg_text.grid(row=row, column=1, padx=(0, 10), pady=6, sticky="ew")
        self.bg_text.insert("1.0", self.data.get("background", ""))
        row += 1

        # 描述
        ctk.CTkLabel(form, text="描述:", anchor="w").grid(row=row, column=0, padx=(10, 4), pady=6, sticky="w")
        self.desc_text = ctk.CTkTextbox(form, height=100, wrap="word")
        self.desc_text.grid(row=row, column=1, padx=(0, 10), pady=6, sticky="ew")
        self.desc_text.insert("1.0", self.data.get("description", ""))
        row += 1

        # 性格特征
        ctk.CTkLabel(form, text="性格特征:", anchor="w").grid(row=row, column=0, padx=(10, 4), pady=6, sticky="w")
        traits_str = "、".join(self.data.get("traits", []))
        self.traits_var = ctk.StringVar(value=traits_str)
        ctk.CTkEntry(form, textvariable=self.traits_var,
                      placeholder_text="用顿号分隔，如: 威严果断、关心儿子").grid(row=row, column=1, padx=(0, 10), pady=6, sticky="ew")
        row += 1

        # 关系
        ctk.CTkLabel(form, text="关系:", anchor="w").grid(row=row, column=0, padx=(10, 4), pady=6, sticky="w")
        rels_str = "、".join(f"{r['name']}({r['relation']})" for r in self.data.get("relationships", []) if r.get("name"))
        self.rels_var = ctk.StringVar(value=rels_str)
        ctk.CTkEntry(form, textvariable=self.rels_var,
                      placeholder_text="格式: 人物名(关系)，多项用顿号分隔").grid(row=row, column=1, padx=(0, 10), pady=6, sticky="ew")
        row += 1

        # ── Buttons ──
        btn_frame = ctk.CTkFrame(self, fg_color="transparent")
        btn_frame.grid(row=1, column=0, padx=10, pady=(0, 10), sticky="ew")
        btn_frame.columnconfigure(0, weight=1)
        btn_frame.columnconfigure(1, weight=1)

        ctk.CTkButton(btn_frame, text="取消", command=self.destroy,
                       fg_color=WIN11["text_secondary"]).grid(row=0, column=0, padx=(0, 6), sticky="ew")
        ctk.CTkButton(btn_frame, text="保存", command=self._save).grid(row=0, column=1, padx=(6, 0), sticky="ew")

        self.protocol("WM_DELETE_WINDOW", self.destroy)

    def _save(self):
        name = self.name_var.get().strip()
        if not name:
            from tkinter import messagebox
            messagebox.showwarning("提示", "姓名不能为空")
            return

        aliases_str = self.aliases_var.get().strip()
        aliases = [a.strip() for a in aliases_str.replace(",", "、").split("、") if a.strip()] if aliases_str else []

        data = {
            "name": name,
            "title": self.title_var.get().strip(),
            "role": self.role_var.get().strip(),
            "aliases": aliases,
            "group": self.group_var.get().strip(),
            "isMain": self.is_main_var.get(),
            "description": self.desc_text.get("1.0", "end-1c").strip(),
            "appearance": self.appearance_text.get("1.0", "end-1c").strip(),
            "background": self.bg_text.get("1.0", "end-1c").strip(),
            "traits": [],
            "relationships": []
        }
        traits_str = self.traits_var.get().strip()
        if traits_str:
            data["traits"] = [t.strip() for t in traits_str.replace(",", "、").split("、") if t.strip()]

        rels_str = self.rels_var.get().strip()
        if rels_str:
            parts = rels_str.replace("，", "、").replace(",", "、").split("、")
            for p in parts:
                p = p.strip()
                if not p:
                    continue
                if "(" in p and p.endswith(")"):
                    rname, _, rrel = p.partition("(")
                    rrel = rrel.rstrip(")")
                    data["relationships"].append({"name": rname.strip(), "relation": rrel.strip()})
                else:
                    data["relationships"].append({"name": p, "relation": ""})

        fpath = self.session.project_path / "characters" / f"{name}.json"
        old_name = self.data.get("name", "")
        if self.is_new and fpath.exists():
            from tkinter import messagebox
            messagebox.showwarning("提示", f"角色 {name} 已存在")
            return
        if not self.is_new and name != old_name:
            old_path = self.session.project_path / "characters" / f"{old_name}.json"
            if old_path.exists():
                try:
                    old_path.unlink()
                except Exception:
                    pass

        try:
            import json
            with open(fpath, 'w', encoding='utf-8') as f:
                json.dump(data, f, ensure_ascii=False, indent=2)
            state_parts = []
            if data.get("traits"):
                state_parts.append(f"性格: {'、'.join(data['traits'][:3])}")
            if data.get("role"):
                state_parts.append(f"身份: {data['role']}")
            if data.get("appearance") or data.get("description"):
                desc = data.get("appearance") or data.get("description", "")
                state_parts.append(f"描述: {desc[:80]}")
            self.session.memory.update_character_state(name, "；".join(state_parts))
            self.destroy()
        except Exception as e:
            from tkinter import messagebox
            messagebox.showerror("错误", f"保存失败: {e}")


# ═══════════════════════════════════════════════════════════════
#  Novel Blueprint Dialog — 小说核心设定编辑
# ═══════════════════════════════════════════════════════════════
class NovelBlueprintDialog(ctk.CTkToplevel):
    def __init__(self, parent, session):
        super().__init__(parent)
        self.session = session
        self.title("小说核心设定")
        self.geometry("780x620")
        self.minsize(640, 500)
        self.configure(fg_color=WIN11["bg"])
        self.grid_columnconfigure(0, weight=1)
        self.grid_rowconfigure(0, weight=1)

        self.data = session.load_novel_blueprint()
        if not self.data:
            self.data = {
                "novel_name": "",
                "five_questions": [],
                "seven_lines": [],
                "ten_volumes": [],
                "character_dynamics": {},
                "creation_principles": [],
                "ending_philosophy": ""
            }

        frame = ctk.CTkFrame(self, fg_color=WIN11["card_bg"], corner_radius=WIN11["radius_lg"])
        frame.grid(row=0, column=0, padx=12, pady=12, sticky="nsew")
        frame.grid_columnconfigure(0, weight=1)
        frame.grid_rowconfigure(0, weight=0)
        frame.grid_rowconfigure(1, weight=1)
        frame.grid_rowconfigure(2, weight=0)

        ctk.CTkLabel(frame, text="小说核心设定",
                      font=(WIN11["font_family"], 16, "bold"),
                      text_color=WIN11["text"]).grid(row=0, column=0, padx=14, pady=(12, 6), sticky="w")

        tab_view = ctk.CTkTabview(frame, corner_radius=WIN11["radius"],
                                   fg_color=WIN11["card_bg"],
                                   segmented_button_fg_color=WIN11["sidebar_bg"],
                                   segmented_button_selected_color=WIN11["accent"])
        tab_view.grid(row=1, column=0, padx=10, pady=(0, 6), sticky="nsew")

        # ── Tab 1: 基本信息 ──
        basic_tab = tab_view.add("基本信息")
        basic_tab.grid_columnconfigure(1, weight=1)
        r = 0
        ctk.CTkLabel(basic_tab, text="书名:", anchor="w",
                      font=(WIN11["font_family"], 12),
                      text_color=WIN11["text"]).grid(row=r, column=0, padx=8, pady=6, sticky="w")
        self.name_var = ctk.StringVar(value=self.data.get("novel_name", "大唐储君"))
        ctk.CTkEntry(basic_tab, textvariable=self.name_var,
                      font=(WIN11["font_family"], 13),
                      height=30, corner_radius=WIN11["radius"],
                      fg_color=WIN11["bg"], border_color=WIN11["border"]).grid(row=r, column=1, padx=(0, 8), pady=6, sticky="ew")
        r += 1

        ctk.CTkLabel(basic_tab, text="五个追问:", anchor="w",
                      font=(WIN11["font_family"], 12),
                      text_color=WIN11["text"]).grid(row=r, column=0, padx=8, pady=6, sticky="nw")
        qs = "、".join(self.data.get("five_questions", []))
        self.questions_text = ctk.CTkTextbox(basic_tab, height=80, wrap="word",
                                               font=(WIN11["font_family"], 12),
                                               fg_color=WIN11["bg"], corner_radius=WIN11["radius"])
        self.questions_text.grid(row=r, column=1, padx=(0, 8), pady=6, sticky="ew")
        self.questions_text.insert("1.0", qs)
        r += 1

        ctk.CTkLabel(basic_tab, text="七条并行线:", anchor="w",
                      font=(WIN11["font_family"], 12),
                      text_color=WIN11["text"]).grid(row=r, column=0, padx=8, pady=6, sticky="nw")
        lines_text = "\n".join(f"{l.get('name','')}: {l.get('description','')}" for l in self.data.get("seven_lines", []))
        self.lines_text = ctk.CTkTextbox(basic_tab, height=120, wrap="word",
                                          font=(WIN11["font_family"], 12),
                                          fg_color=WIN11["bg"], corner_radius=WIN11["radius"])
        self.lines_text.grid(row=r, column=1, padx=(0, 8), pady=6, sticky="ew")
        self.lines_text.insert("1.0", lines_text)
        r += 1

        ctk.CTkLabel(basic_tab, text="结局哲学:", anchor="w",
                      font=(WIN11["font_family"], 12),
                      text_color=WIN11["text"]).grid(row=r, column=0, padx=8, pady=6, sticky="nw")
        self.ending_text = ctk.CTkTextbox(basic_tab, height=60, wrap="word",
                                            font=(WIN11["font_family"], 12),
                                            fg_color=WIN11["bg"], corner_radius=WIN11["radius"])
        self.ending_text.grid(row=r, column=1, padx=(0, 8), pady=6, sticky="ew")
        self.ending_text.insert("1.0", self.data.get("ending_philosophy", ""))

        # ── Tab 2: 人物格局 ──
        char_tab = tab_view.add("人物格局")
        char_tab.grid_columnconfigure(1, weight=1)
        r = 0
        cd = self.data.get("character_dynamics", {})
        ctk.CTkLabel(char_tab, text="李世民定位:", anchor="w",
                      font=(WIN11["font_family"], 12),
                      text_color=WIN11["text"]).grid(row=r, column=0, padx=8, pady=6, sticky="nw")
        self.lis_var = ctk.CTkTextbox(char_tab, height=50, wrap="word",
                                        font=(WIN11["font_family"], 12),
                                        fg_color=WIN11["bg"], corner_radius=WIN11["radius"])
        self.lis_var.grid(row=r, column=1, padx=(0, 8), pady=6, sticky="ew")
        self.lis_var.insert("1.0", cd.get("li_shimin_role", ""))
        r += 1

        ctk.CTkLabel(char_tab, text="李泰定位:", anchor="w",
                      font=(WIN11["font_family"], 12),
                      text_color=WIN11["text"]).grid(row=r, column=0, padx=8, pady=6, sticky="nw")
        self.lit_var = ctk.CTkTextbox(char_tab, height=50, wrap="word",
                                        font=(WIN11["font_family"], 12),
                                        fg_color=WIN11["bg"], corner_radius=WIN11["radius"])
        self.lit_var.grid(row=r, column=1, padx=(0, 8), pady=6, sticky="ew")
        self.lit_var.insert("1.0", cd.get("li_tai_role", ""))
        r += 1

        ctk.CTkLabel(char_tab, text="唯一反派:", anchor="w",
                      font=(WIN11["font_family"], 12),
                      text_color=WIN11["text"]).grid(row=r, column=0, padx=8, pady=6, sticky="nw")
        self.anti_var = ctk.CTkTextbox(char_tab, height=50, wrap="word",
                                         font=(WIN11["font_family"], 12),
                                         fg_color=WIN11["bg"], corner_radius=WIN11["radius"])
        self.anti_var.grid(row=r, column=1, padx=(0, 8), pady=6, sticky="ew")
        self.anti_var.insert("1.0", cd.get("only_antagonist", ""))
        r += 1

        ctk.CTkLabel(char_tab, text="反派原则:", anchor="w",
                      font=(WIN11["font_family"], 12),
                      text_color=WIN11["text"]).grid(row=r, column=0, padx=8, pady=6, sticky="nw")
        self.ap_var = ctk.CTkTextbox(char_tab, height=50, wrap="word",
                                       font=(WIN11["font_family"], 12),
                                       fg_color=WIN11["bg"], corner_radius=WIN11["radius"])
        self.ap_var.grid(row=r, column=1, padx=(0, 8), pady=6, sticky="ew")
        self.ap_var.insert("1.0", cd.get("antagonist_principle", ""))

        # ── Tab 3: 创作原则 ──
        prin_tab = tab_view.add("创作原则")
        prin_tab.grid_columnconfigure(0, weight=1)
        prin_tab.grid_rowconfigure(0, weight=1)
        principles = "\n".join(f"• {p}" for p in self.data.get("creation_principles", []))
        self.prin_text = ctk.CTkTextbox(prin_tab, wrap="word",
                                          font=(WIN11["font_family"], 12),
                                          fg_color=WIN11["bg"], corner_radius=WIN11["radius"])
        self.prin_text.grid(row=0, column=0, padx=8, pady=8, sticky="nsew")
        self.prin_text.insert("1.0", principles)

        # ── Tab 4: 十卷结构（只读参考） ──
        vol_tab = tab_view.add("十卷结构")
        vol_tab.grid_columnconfigure(0, weight=1)
        vol_tab.grid_rowconfigure(0, weight=1)
        vols = self.data.get("ten_volumes", [])
        vol_lines = []
        for v in vols:
            vol_lines.append(f"卷{v.get('seq','?')} {v.get('name','')}（章{v.get('chapter_range','')}）：{v.get('core','')}")
        vol_text = "\n".join(vol_lines) if vol_lines else "十卷结构暂未定义"
        vol_box = ctk.CTkTextbox(vol_tab, wrap="word",
                                   font=(WIN11["font_family"], 12),
                                   fg_color=WIN11["bg"], corner_radius=WIN11["radius"])
        vol_box.grid(row=0, column=0, padx=8, pady=8, sticky="nsew")
        vol_box.insert("1.0", vol_text)
        vol_box.configure(state="disabled")

        # ── 保存按钮 ──
        btn_frame = ctk.CTkFrame(frame, fg_color="transparent")
        btn_frame.grid(row=2, column=0, padx=12, pady=(4, 12), sticky="e")

        def _save():
            try:
                # 解析基本信息
                qs_text = self.questions_text.get("1.0", "end-1c").strip()
                five_q = [q.strip() for q in qs_text.replace("、", "\n").replace("，", "\n").split("\n") if q.strip()]

                lines_raw = self.lines_text.get("1.0", "end-1c").strip()
                seven_lines = []
                for line in lines_raw.split("\n"):
                    line = line.strip()
                    if ":" in line:
                        name, desc = line.split(":", 1)
                        seven_lines.append({"name": name.strip(), "description": desc.strip()})

                self.data["novel_name"] = self.name_var.get().strip()
                self.data["five_questions"] = five_q
                self.data["seven_lines"] = seven_lines
                self.data["ending_philosophy"] = self.ending_text.get("1.0", "end-1c").strip()

                cd = self.data.setdefault("character_dynamics", {})
                cd["li_shimin_role"] = self.lis_var.get("1.0", "end-1c").strip()
                cd["li_tai_role"] = self.lit_var.get("1.0", "end-1c").strip()
                cd["only_antagonist"] = self.anti_var.get("1.0", "end-1c").strip()
                cd["antagonist_principle"] = self.ap_var.get("1.0", "end-1c").strip()

                prin_raw = self.prin_text.get("1.0", "end-1c").strip()
                principles = [p.strip().lstrip("•- ") for p in prin_raw.split("\n") if p.strip()]
                self.data["creation_principles"] = principles

                self.session.save_novel_blueprint(self.data)
                messagebox.showinfo("保存成功", "小说核心设定已保存")
                self.destroy()
            except Exception as e:
                messagebox.showerror("保存失败", str(e))

        ctk.CTkButton(btn_frame, text="取消",
                       font=(WIN11["font_family"], 12), width=72, height=30,
                       fg_color=WIN11["hover_bg"], text_color=WIN11["text"],
                       hover_color=WIN11["border"], corner_radius=WIN11["radius"],
                       command=self.destroy).pack(side="right", padx=(8, 0))
        ctk.CTkButton(btn_frame, text="保存设定",
                       font=(WIN11["font_family"], 12, "bold"), width=100, height=30,
                       fg_color=WIN11["accent"], text_color=WIN11["text_on_accent"],
                       hover_color=WIN11["accent_hover"], corner_radius=WIN11["radius"],
                       command=_save).pack(side="right")

        self.protocol("WM_DELETE_WINDOW", self.destroy)


# ═══════════════════════════════════════════════════════════════
#  Volume Core Confirm Dialog — 规划前确认卷核心梗概
# ═══════════════════════════════════════════════════════════════
class VolumeCoreConfirmDialog(ctk.CTkToplevel):
    def __init__(self, parent, volume_num, volume_name="", meta=None):
        super().__init__(parent)
        self.result = None

        self.title(f"确认卷{volume_num}核心梗概")
        self.grab_set()

        w, h = 600, 480
        sw = self.winfo_screenwidth()
        sh = self.winfo_screenheight()
        self.geometry(f"{w}x{h}+{(sw-w)//2}+{(sh-h)//2}")
        self.configure(fg_color=WIN11["bg"])
        self.minsize(520, 400)

        self.grid_columnconfigure(0, weight=1)
        self.grid_rowconfigure(0, weight=1)

        frame = ctk.CTkFrame(self, fg_color=WIN11["card_bg"], corner_radius=WIN11["radius_lg"])
        frame.grid(row=0, column=0, padx=14, pady=14, sticky="nsew")
        frame.grid_columnconfigure(0, weight=1)
        frame.grid_rowconfigure(0, weight=0)
        frame.grid_rowconfigure(1, weight=1)
        frame.grid_rowconfigure(2, weight=0)

        # 标题
        vol_label = f"卷{volume_num}"
        if volume_name:
            vol_label += f" · {volume_name}"
        header = ctk.CTkLabel(frame, text=f"📋 {vol_label} — 核心梗概",
                               font=(WIN11["font_family"], 16, "bold"),
                               text_color=WIN11["text"])
        header.grid(row=0, column=0, padx=14, pady=(14, 6), sticky="w")

        # 内容
        content_frame = ctk.CTkScrollableFrame(frame, fg_color=WIN11["bg"],
                                                 corner_radius=WIN11["radius"])
        content_frame.grid(row=1, column=0, padx=10, pady=(0, 6), sticky="nsew")
        content_frame.grid_columnconfigure(1, weight=1)

        lines = []
        if meta:
            if meta.get("core_summary"):
                lines.append(("核心主题", meta["core_summary"]))
            if meta.get("time_span"):
                lines.append(("时间跨度", meta["time_span"]))
            if meta.get("age_range"):
                lines.append(("主角年龄", meta["age_range"]))
            ltp = meta.get("long_term_plan", {})
            if ltp:
                ltp_text = "\n".join(f"第{i}年：{v}" for i, (k, v) in enumerate(ltp.items(), 1) if v)
                lines.append(("长期进程", ltp_text))
            arcs = meta.get("key_arcs", [])
            if arcs:
                lines.append(("关键故事线", "\n".join(f"• {a}" for a in arcs)))
            pillars = meta.get("industrial_pillars", [])
            if pillars:
                lines.append(("工业支柱", "\n".join(f"• {p}" for p in pillars)))

        r = 0
        for label, text in lines:
            ctk.CTkLabel(content_frame, text=label + "：",
                          font=(WIN11["font_family"], 12, "bold"),
                          text_color=WIN11["accent"]).grid(row=r, column=0, padx=(8, 4), pady=(8, 2), sticky="nw")
            txt = ctk.CTkLabel(content_frame, text=text,
                                font=(WIN11["font_family"], 12),
                                text_color=WIN11["text"],
                                wraplength=480, justify="left")
            txt.grid(row=r, column=1, padx=(0, 8), pady=(8, 2), sticky="w")
            r += 1

        if not lines:
            ctk.CTkLabel(content_frame, text="（卷核心梗概尚未设置，建议先设定再规划）",
                          font=(WIN11["font_family"], 12),
                          text_color=WIN11["text_secondary"]).grid(row=0, column=0, padx=8, pady=8)

        # 按钮
        btn_frame = ctk.CTkFrame(frame, fg_color="transparent")
        btn_frame.grid(row=2, column=0, padx=12, pady=(6, 14), sticky="ew")
        btn_frame.grid_columnconfigure(0, weight=1)

        ctk.CTkButton(btn_frame, text="取消规划",
                       font=(WIN11["font_family"], 12),
                       width=90, height=32,
                       fg_color=WIN11["hover_bg"],
                       text_color=WIN11["error"],
                       hover_color=WIN11["border"],
                       corner_radius=WIN11["radius"],
                       command=self._cancel).pack(side="left", padx=(0, 6))

        ctk.CTkButton(btn_frame, text="✏️ 编辑卷纲",
                       font=(WIN11["font_family"], 12),
                       width=100, height=32,
                       fg_color=WIN11["hover_bg"],
                       text_color=WIN11["text"],
                       hover_color=WIN11["border"],
                       corner_radius=WIN11["radius"],
                       command=self._edit).pack(side="right", padx=(6, 0))

        ctk.CTkButton(btn_frame, text="✅ 确认，开始规划",
                       font=(WIN11["font_family"], 12, "bold"),
                       width=140, height=32,
                       fg_color=WIN11["accent"],
                       text_color=WIN11["text_on_accent"],
                       hover_color=WIN11["accent_hover"],
                       corner_radius=WIN11["radius"],
                       command=self._ok).pack(side="right", padx=(0, 6))

        self.bind("<Escape>", lambda e: self._cancel())
        self.protocol("WM_DELETE_WINDOW", self._cancel)
        self.wait_window()

    def _ok(self):
        self.result = "ok"
        self.destroy()

    def _edit(self):
        self.result = "edit"
        self.destroy()

    def _cancel(self):
        self.result = "cancel"
        self.destroy()


# ═══════════════════════════════════════════════════════════════
#  Volume Summary Dialog — 卷核心梗概编辑
# ═══════════════════════════════════════════════════════════════
class VolumeSummaryDialog(ctk.CTkToplevel):
    def __init__(self, parent, session):
        super().__init__(parent)
        self.session = session
        self.title("卷核心梗概")
        self.geometry("800x680")
        self.minsize(640, 520)
        self.configure(fg_color=WIN11["bg"])
        self.grid_columnconfigure(0, weight=1)
        self.grid_rowconfigure(0, weight=1)

        frame = ctk.CTkFrame(self, fg_color=WIN11["card_bg"], corner_radius=WIN11["radius_lg"])
        frame.grid(row=0, column=0, padx=12, pady=12, sticky="nsew")
        frame.grid_columnconfigure(0, weight=1)
        frame.grid_rowconfigure(1, weight=0)
        frame.grid_rowconfigure(2, weight=1)
        frame.grid_rowconfigure(3, weight=0)

        # ── 卷选择器 ──
        top_frame = ctk.CTkFrame(frame, fg_color="transparent")
        top_frame.grid(row=0, column=0, padx=12, pady=(12, 4), sticky="ew")
        top_frame.grid_columnconfigure(1, weight=1)

        ctk.CTkLabel(top_frame, text="卷核心梗概",
                      font=(WIN11["font_family"], 16, "bold"),
                      text_color=WIN11["text"]).grid(row=0, column=0, padx=(0, 12), sticky="w")

        ctk.CTkLabel(top_frame, text="选择卷:", font=(WIN11["font_family"], 12),
                      text_color=WIN11["text_secondary"]).grid(row=0, column=1, padx=(0, 4), sticky="w")
        self.vol_var = ctk.StringVar(value="1")
        volume_nums = [str(i) for i in range(1, 11)]
        vol_menu = ctk.CTkOptionMenu(top_frame, values=volume_nums,
                                      variable=self.vol_var,
                                      font=(WIN11["font_family"], 12),
                                      command=self._on_volume_change)
        vol_menu.grid(row=0, column=2, padx=(0, 8), sticky="w")

        # 卷名显示
        self.vol_name_label = ctk.CTkLabel(top_frame, text="",
                                            font=(WIN11["font_family"], 12, "bold"),
                                            text_color=WIN11["accent"])
        self.vol_name_label.grid(row=0, column=3, sticky="w")

        # 根据 novel_blueprint 获取卷名映射
        self._vol_names = {}
        bp = session.load_novel_blueprint()
        for v in bp.get("ten_volumes", []):
            self._vol_names[str(v["seq"])] = v.get("name", "")

        # ── 表单 ──
        form_frame = ctk.CTkScrollableFrame(frame, fg_color=WIN11["bg"],
                                              corner_radius=WIN11["radius"])
        form_frame.grid(row=1, column=0, padx=10, pady=(4, 6), sticky="nsew")
        form_frame.grid_columnconfigure(1, weight=1)

        r = 0
        ctk.CTkLabel(form_frame, text="卷标题:", anchor="w",
                      font=(WIN11["font_family"], 12),
                      text_color=WIN11["text"]).grid(row=r, column=0, padx=8, pady=6, sticky="w")
        self.title_var = ctk.StringVar()
        ctk.CTkEntry(form_frame, textvariable=self.title_var,
                      font=(WIN11["font_family"], 13),
                      height=30, corner_radius=WIN11["radius"],
                      fg_color=WIN11["card_bg"], border_color=WIN11["border"]).grid(row=r, column=1, padx=(0, 8), pady=6, sticky="ew")
        r += 1

        ctk.CTkLabel(form_frame, text="时间跨度:", anchor="w",
                      font=(WIN11["font_family"], 12),
                      text_color=WIN11["text"]).grid(row=r, column=0, padx=8, pady=6, sticky="w")
        self.time_var = ctk.StringVar()
        ctk.CTkEntry(form_frame, textvariable=self.time_var,
                      font=(WIN11["font_family"], 13),
                      height=30, corner_radius=WIN11["radius"],
                      fg_color=WIN11["card_bg"], border_color=WIN11["border"]).grid(row=r, column=1, padx=(0, 8), pady=6, sticky="ew")
        r += 1

        ctk.CTkLabel(form_frame, text="主角年龄:", anchor="w",
                      font=(WIN11["font_family"], 12),
                      text_color=WIN11["text"]).grid(row=r, column=0, padx=8, pady=6, sticky="w")
        self.age_var = ctk.StringVar()
        ctk.CTkEntry(form_frame, textvariable=self.age_var,
                      font=(WIN11["font_family"], 13),
                      height=30, corner_radius=WIN11["radius"],
                      fg_color=WIN11["card_bg"], border_color=WIN11["border"]).grid(row=r, column=1, padx=(0, 8), pady=6, sticky="ew")
        r += 1

        ctk.CTkLabel(form_frame, text="卷核心主题:", anchor="w",
                      font=(WIN11["font_family"], 12),
                      text_color=WIN11["text"]).grid(row=r, column=0, padx=8, pady=6, sticky="nw")
        self.summary_text = ctk.CTkTextbox(form_frame, height=50, wrap="word",
                                             font=(WIN11["font_family"], 12),
                                             fg_color=WIN11["card_bg"], corner_radius=WIN11["radius"])
        self.summary_text.grid(row=r, column=1, padx=(0, 8), pady=6, sticky="ew")
        r += 1

        ctk.CTkLabel(form_frame, text="长期进程规划:", anchor="w",
                      font=(WIN11["font_family"], 12),
                      text_color=WIN11["text"]).grid(row=r, column=0, padx=8, pady=6, sticky="nw")
        self.plan_text = ctk.CTkTextbox(form_frame, height=80, wrap="word",
                                          font=(WIN11["font_family"], 12),
                                          fg_color=WIN11["card_bg"], corner_radius=WIN11["radius"])
        self.plan_text.grid(row=r, column=1, padx=(0, 8), pady=6, sticky="ew")
        r += 1

        ctk.CTkLabel(form_frame, text="关键故事线:", anchor="w",
                      font=(WIN11["font_family"], 12),
                      text_color=WIN11["text"]).grid(row=r, column=0, padx=8, pady=6, sticky="nw")
        self.arcs_text = ctk.CTkTextbox(form_frame, height=60, wrap="word",
                                          font=(WIN11["font_family"], 12),
                                          fg_color=WIN11["card_bg"], corner_radius=WIN11["radius"])
        self.arcs_text.grid(row=r, column=1, padx=(0, 8), pady=6, sticky="ew")
        r += 1

        ctk.CTkLabel(form_frame, text="工业体系五大支柱:", anchor="w",
                      font=(WIN11["font_family"], 12),
                      text_color=WIN11["text"]).grid(row=r, column=0, padx=8, pady=6, sticky="nw")
        self.pillar_text = ctk.CTkTextbox(form_frame, height=60, wrap="word",
                                            font=(WIN11["font_family"], 12),
                                            fg_color=WIN11["card_bg"], corner_radius=WIN11["radius"])
        self.pillar_text.grid(row=r, column=1, padx=(0, 8), pady=6, sticky="ew")
        r += 1

        ctk.CTkLabel(form_frame, text="写作风格指令:", anchor="w",
                      font=(WIN11["font_family"], 12),
                      text_color=WIN11["text"]).grid(row=r, column=0, padx=8, pady=6, sticky="nw")
        self.style_text = ctk.CTkTextbox(form_frame, height=80, wrap="word",
                                           font=(WIN11["font_family"], 12),
                                           fg_color=WIN11["card_bg"], corner_radius=WIN11["radius"])
        self.style_text.grid(row=r, column=1, padx=(0, 8), pady=6, sticky="ew")
        r += 1

        ctk.CTkLabel(form_frame, text="禁令:", anchor="w",
                      font=(WIN11["font_family"], 12),
                      text_color=WIN11["text"]).grid(row=r, column=0, padx=8, pady=6, sticky="nw")
        self.prohibit_text = ctk.CTkTextbox(form_frame, height=80, wrap="word",
                                              font=(WIN11["font_family"], 12),
                                              fg_color=WIN11["card_bg"], corner_radius=WIN11["radius"])
        self.prohibit_text.grid(row=r, column=1, padx=(0, 8), pady=6, sticky="ew")

        # ── 按钮 ──
        btn_frame = ctk.CTkFrame(frame, fg_color="transparent")
        btn_frame.grid(row=2, column=0, padx=12, pady=(4, 12), sticky="ew")
        btn_frame.grid_columnconfigure(0, weight=1)

        self._msg_label = ctk.CTkLabel(btn_frame, text="",
                                         font=(WIN11["font_family"], 11),
                                         text_color=WIN11["success"])
        self._msg_label.pack(side="left", padx=(0, 12))

        ctk.CTkButton(btn_frame, text="取消",
                       font=(WIN11["font_family"], 12), width=72, height=30,
                       fg_color=WIN11["hover_bg"], text_color=WIN11["text"],
                       hover_color=WIN11["border"], corner_radius=WIN11["radius"],
                       command=self.destroy).pack(side="right", padx=(8, 0))
        ctk.CTkButton(btn_frame, text="保存",
                       font=(WIN11["font_family"], 12, "bold"), width=80, height=30,
                       fg_color=WIN11["accent"], text_color=WIN11["text_on_accent"],
                       hover_color=WIN11["accent_hover"], corner_radius=WIN11["radius"],
                       command=self._save).pack(side="right")

        # ── 加载初始卷数据 ──
        self._load_volume_data("1")
        self.protocol("WM_DELETE_WINDOW", self.destroy)

    def _on_volume_change(self, vol_str):
        self._load_volume_data(vol_str)

    def _load_volume_data(self, vol_str):
        vol_num = int(vol_str)
        meta = self.session.load_volume_meta(vol_num)

        # 卷名
        vol_name = self._vol_names.get(vol_str, "")
        self.vol_name_label.configure(text=f"· {vol_name}" if vol_name else "")

        if meta:
            self.title_var.set(meta.get("title", f"卷{vol_num:02d}"))
            self.time_var.set(meta.get("time_span", ""))
            self.age_var.set(meta.get("age_range", ""))
            self.summary_text.delete("1.0", "end")
            self.summary_text.insert("1.0", meta.get("core_summary", ""))

            # 长期规划
            ltp = meta.get("long_term_plan", {})
            ltp_lines = []
            for i in range(1, 6):
                key = f"year_{i}"
                if key in ltp:
                    ltp_lines.append(f"第{i}年：{ltp[key]}")
            self.plan_text.delete("1.0", "end")
            self.plan_text.insert("1.0", "\n".join(ltp_lines))

            # 关键故事线
            self.arcs_text.delete("1.0", "end")
            self.arcs_text.insert("1.0", "\n".join(f"• {a}" for a in meta.get("key_arcs", [])))

            # 工业支柱
            self.pillar_text.delete("1.0", "end")
            self.pillar_text.insert("1.0", "\n".join(f"• {p}" for p in meta.get("industrial_pillars", [])))

            # 风格指令
            self.style_text.delete("1.0", "end")
            self.style_text.insert("1.0", "\n".join(f"• {c}" for c in meta.get("writing_style_commands", [])))

            # 禁令
            self.prohibit_text.delete("1.0", "end")
            self.prohibit_text.insert("1.0", "\n".join(f"• {p}" for p in meta.get("prohibitions", [])))
        else:
            self.title_var.set(f"卷{vol_num:02d}")
            self.time_var.set("")
            self.age_var.set("")
            for t in [self.summary_text, self.plan_text, self.arcs_text, self.pillar_text, self.style_text, self.prohibit_text]:
                t.delete("1.0", "end")

    def _save(self):
        try:
            vol_str = self.vol_var.get()
            vol_num = int(vol_str)

            # 解析长期规划
            plan_raw = self.plan_text.get("1.0", "end-1c").strip()
            long_term_plan = {}
            for line in plan_raw.split("\n"):
                line = line.strip()
                if "：" in line:
                    parts = line.split("：", 1)
                    idx = parts[0].replace("第", "").replace("年", "").strip()
                    if idx.isdigit() and 1 <= int(idx) <= 5:
                        long_term_plan[f"year_{idx}"] = parts[1].strip()

            def _parse_bullets(text):
                return [l.strip().lstrip("•- ") for l in text.split("\n") if l.strip()]

            meta = {
                "title": self.title_var.get().strip(),
                "core_summary": self.summary_text.get("1.0", "end-1c").strip(),
                "time_span": self.time_var.get().strip(),
                "age_range": self.age_var.get().strip(),
                "total_chapters": 0,
                "long_term_plan": long_term_plan,
                "industrial_pillars": _parse_bullets(self.pillar_text.get("1.0", "end-1c")),
                "key_arcs": _parse_bullets(self.arcs_text.get("1.0", "end-1c")),
                "writing_style_commands": _parse_bullets(self.style_text.get("1.0", "end-1c")),
                "prohibitions": _parse_bullets(self.prohibit_text.get("1.0", "end-1c")),
            }

            self.session.save_volume_meta(vol_num, meta)
            self._msg_label.configure(text="✓ 已保存")
            self.after(1500, lambda: self._msg_label.configure(text=""))
        except Exception as e:
            messagebox.showerror("保存失败", str(e))


# ═══════════════════════════════════════════════════════════════
#  Style Config Dialog
# ═══════════════════════════════════════════════════════════════
class StyleConfigDialog(ctk.CTkToplevel):
    def __init__(self, parent, style_mgr, manifest, on_switch=None):
        super().__init__(parent)
        self.style_mgr = style_mgr
        self.manifest = manifest
        self.on_switch = on_switch
        self._switch_result = None

        self.title("风格配置")

        self.grab_set()

        w, h = 700, 560
        sw = self.winfo_screenwidth()
        sh = self.winfo_screenheight()
        self.geometry(f"{w}x{h}+{(sw-w)//2}+{(sh-h)//2}")
        self.configure(fg_color=WIN11["bg"])

        self.grid_columnconfigure(0, weight=1)
        self.grid_rowconfigure(0, weight=1)

        frame = ctk.CTkFrame(self, fg_color=WIN11["card_bg"], corner_radius=WIN11["radius_lg"])
        frame.grid(row=0, column=0, padx=16, pady=16, sticky="nsew")
        frame.grid_columnconfigure(0, weight=1)
        frame.grid_rowconfigure(1, weight=1)
        frame.grid_rowconfigure(2, weight=0)

        cur_name = style_mgr.current_style.get("name", "未加载")
        header = ctk.CTkLabel(frame, text=f"当前风格: {cur_name}",
                               font=(WIN11["font_family"], 15, "bold"),
                               text_color=WIN11["text"])
        header.grid(row=0, column=0, padx=12, pady=(12, 8), sticky="w")

        tab_view = ctk.CTkTabview(frame, corner_radius=WIN11["radius"],
                                   fg_color=WIN11["card_bg"],
                                   segmented_button_fg_color=WIN11["sidebar_bg"],
                                   segmented_button_selected_color=WIN11["accent"],
                                   segmented_button_selected_hover_color=WIN11["accent_hover"])
        tab_view.grid(row=1, column=0, padx=12, pady=(0, 8), sticky="nsew")

        # Tab 1: rules
        rules_tab = tab_view.add("规则")
        rules_tab.grid_columnconfigure(0, weight=1)
        rules_tab.grid_rowconfigure(0, weight=1)
        rules_text = "\n".join(f"• {v}" for v in style_mgr.current_style.get("rules", {}).values())
        rules_box = ctk.CTkTextbox(rules_tab, font=(WIN11["font_family"], 12),
                                    wrap="word", corner_radius=WIN11["radius"],
                                    fg_color=WIN11["bg"])
        rules_box.grid(row=0, column=0, padx=8, pady=8, sticky="nsew")
        rules_box.insert("1.0", rules_text)
        rules_box.configure(state="disabled")

        # Tab 3: checklist
        chk_tab = tab_view.add("质检清单")
        chk_tab.grid_columnconfigure(0, weight=1)
        chk_tab.grid_rowconfigure(0, weight=1)
        chk_text = "\n".join(f"☑ {v}" for v in style_mgr.get_inspection_checklist())
        chk_box = ctk.CTkTextbox(chk_tab, font=(WIN11["font_family"], 12),
                                  wrap="word", corner_radius=WIN11["radius"],
                                  fg_color=WIN11["bg"])
        chk_box.grid(row=0, column=0, padx=8, pady=8, sticky="nsew")
        chk_box.insert("1.0", chk_text)
        chk_box.configure(state="disabled")

        # Tab 4: fine-tune
        tune_tab = tab_view.add("微调")
        tune_tab.grid_columnconfigure(1, weight=1)
        tune_tab.grid_rowconfigure(3, weight=1)

        ctk.CTkLabel(tune_tab, text="添加/覆盖规则",
                      font=(WIN11["font_family"], 12, "bold"),
                      text_color=WIN11["text"]).grid(row=0, column=0, padx=8, pady=(8, 2), sticky="w")
        self.rule_key_entry = ctk.CTkEntry(tune_tab, placeholder_text="规则键名",
                                            font=(WIN11["font_family"], 12),
                                            height=28, corner_radius=WIN11["radius"],
                                            fg_color=WIN11["bg"], border_color=WIN11["border"])
        self.rule_key_entry.grid(row=1, column=0, padx=8, pady=2, sticky="ew")
        self.rule_val_entry = ctk.CTkEntry(tune_tab, placeholder_text="规则内容",
                                            font=(WIN11["font_family"], 12),
                                            height=28, corner_radius=WIN11["radius"],
                                            fg_color=WIN11["bg"], border_color=WIN11["border"])
        self.rule_val_entry.grid(row=1, column=1, padx=8, pady=2, sticky="ew")
        ctk.CTkButton(tune_tab, text="添加规则", font=(WIN11["font_family"], 12),
                       width=80, height=28, corner_radius=WIN11["radius"],
                       fg_color=WIN11["accent"], text_color=WIN11["text_on_accent"],
                       hover_color=WIN11["accent_hover"],
                       command=self._add_rule).grid(row=2, column=1, padx=8, pady=4, sticky="e")

        # Tab 5: new style
        new_tab = tab_view.add("新建风格")
        new_tab.grid_columnconfigure(1, weight=1)
        new_tab.grid_rowconfigure(6, weight=1)

        row = 0
        ctk.CTkLabel(new_tab, text="风格名称",
                      font=(WIN11["font_family"], 12),
                      text_color=WIN11["text_secondary"]).grid(row=row, column=0, padx=(8, 4), pady=(10, 0), sticky="w")
        self.new_name_entry = ctk.CTkEntry(new_tab, placeholder_text="如：赛博朋克",
                                            font=(WIN11["font_family"], 13),
                                            height=30, corner_radius=WIN11["radius"],
                                            fg_color=WIN11["bg"], border_color=WIN11["border"])
        self.new_name_entry.grid(row=row, column=1, padx=(0, 8), pady=(10, 0), sticky="ew")
        row += 1

        ctk.CTkLabel(new_tab, text="风格描述",
                      font=(WIN11["font_family"], 12),
                      text_color=WIN11["text_secondary"]).grid(row=row, column=0, padx=(8, 4), pady=(6, 0), sticky="w")
        self.new_desc_entry = ctk.CTkEntry(new_tab, placeholder_text="简短描述此风格的特点",
                                            font=(WIN11["font_family"], 13),
                                            height=30, corner_radius=WIN11["radius"],
                                            fg_color=WIN11["bg"], border_color=WIN11["border"])
        self.new_desc_entry.grid(row=row, column=1, padx=(0, 8), pady=(6, 0), sticky="ew")
        row += 1

        ctk.CTkLabel(new_tab, text="规则（每行一条，格式：规则描述）",
                      font=(WIN11["font_family"], 12),
                      text_color=WIN11["text_secondary"]).grid(row=row, column=0, padx=(8, 4), pady=(6, 0), sticky="nw")
        self.new_rules_text = ctk.CTkTextbox(new_tab,
                                              font=(WIN11["font_family"], 12),
                                              height=90, corner_radius=WIN11["radius"],
                                              fg_color=WIN11["bg"], border_color=WIN11["border"])
        self.new_rules_text.grid(row=row, column=1, padx=(0, 8), pady=(6, 0), sticky="ew")
        row += 1

        ctk.CTkLabel(new_tab, text="示例（每行一段）",
                      font=(WIN11["font_family"], 12),
                      text_color=WIN11["text_secondary"]).grid(row=row, column=0, padx=(8, 4), pady=(6, 0), sticky="nw")
        self.new_examples_text = ctk.CTkTextbox(new_tab,
                                                 font=(WIN11["font_family"], 12),
                                                 height=70, corner_radius=WIN11["radius"],
                                                 fg_color=WIN11["bg"], border_color=WIN11["border"])
        self.new_examples_text.grid(row=row, column=1, padx=(0, 8), pady=(6, 0), sticky="ew")
        row += 1

        ctk.CTkLabel(new_tab, text="质检项（每行一条）",
                      font=(WIN11["font_family"], 12),
                      text_color=WIN11["text_secondary"]).grid(row=row, column=0, padx=(8, 4), pady=(6, 0), sticky="nw")
        self.new_checklist_text = ctk.CTkTextbox(new_tab,
                                                  font=(WIN11["font_family"], 12),
                                                  height=70, corner_radius=WIN11["radius"],
                                                  fg_color=WIN11["bg"], border_color=WIN11["border"])
        self.new_checklist_text.grid(row=row, column=1, padx=(0, 8), pady=(6, 0), sticky="ew")
        row += 1

        self.new_style_msg = ctk.CTkLabel(new_tab, text="",
                                           font=(WIN11["font_family"], 11),
                                           text_color=WIN11["success"])
        self.new_style_msg.grid(row=row, column=0, columnspan=2, padx=8, pady=(4, 0), sticky="w")
        row += 1

        btn_frame = ctk.CTkFrame(new_tab, fg_color="transparent")
        btn_frame.grid(row=row, column=0, columnspan=2, padx=8, pady=(6, 10), sticky="e")
        ctk.CTkButton(btn_frame, text="从当前风格复制",
                       font=(WIN11["font_family"], 12),
                       width=110, height=28, corner_radius=WIN11["radius"],
                       fg_color="transparent",
                       text_color=WIN11["text_secondary"],
                       hover_color=WIN11["hover_bg"],
                       border_width=1, border_color=WIN11["border"],
                       command=self._copy_current_style).pack(side="left", padx=(0, 6))
        ctk.CTkButton(btn_frame, text="保存并应用",
                       font=(WIN11["font_family"], 12, "bold"),
                       width=100, height=28, corner_radius=WIN11["radius"],
                       fg_color=WIN11["accent"], text_color=WIN11["text_on_accent"],
                       hover_color=WIN11["accent_hover"],
                       command=self._save_new_style).pack(side="left")

        # Tab 6: switch style
        switch_tab = tab_view.add("切换风格")
        switch_tab.grid_columnconfigure(0, weight=1)
        switch_tab.grid_rowconfigure(0, weight=1)

        canvas = ctk.CTkScrollableFrame(switch_tab, fg_color="transparent",
                                         corner_radius=WIN11["radius"])
        canvas.grid(row=0, column=0, padx=4, pady=4, sticky="nsew")
        canvas.grid_columnconfigure(0, weight=1)

        available = self.style_mgr.list_styles()
        for idx, sname in enumerate(available):
            is_current = sname == self.style_mgr.current_style.get("name")
            card = ctk.CTkFrame(canvas, fg_color=WIN11["card_bg"],
                                 corner_radius=WIN11["radius"],
                                 border_width=2,
                                 border_color=WIN11["accent"] if is_current else WIN11["border"])
            card.grid(row=idx, column=0, padx=8, pady=4, sticky="ew")
            card.grid_columnconfigure(0, weight=1)
            card.grid_columnconfigure(1, weight=0)

            line1 = f"{sname}"
            if is_current:
                line1 += "  ⭐ 当前使用中"
            ctk.CTkLabel(card, text=line1,
                          font=(WIN11["font_family"], 13, "bold"),
                          text_color=WIN11["text"]).grid(row=0, column=0, padx=10, pady=(6, 2), sticky="w")

            # Load description for preview
            desc = ""
            try:
                spath = self.style_mgr.styles_dir / f"{sname}.json"
                if spath.exists():
                    with open(spath, "r", encoding="utf-8") as sf:
                        sdata = __import__("json").load(sf)
                    desc = sdata.get("description", "")
            except Exception:
                pass
            if desc:
                ctk.CTkLabel(card, text=desc[:80] + ("..." if len(desc) > 80 else ""),
                              font=(WIN11["font_family"], 11),
                              text_color=WIN11["text_secondary"]).grid(row=1, column=0, padx=10, pady=(0, 6), sticky="w")

            if not is_current and self.on_switch:
                apply_btn = ctk.CTkButton(card, text="应用",
                                           font=(WIN11["font_family"], 12),
                                           width=60, height=26,
                                           corner_radius=WIN11["radius"],
                                           fg_color=WIN11["accent"],
                                           text_color=WIN11["text_on_accent"],
                                           hover_color=WIN11["accent_hover"],
                                           command=lambda ns=sname: self._do_switch(ns))
                apply_btn.grid(row=0, column=1, rowspan=2, padx=(4, 10), sticky="e")

        close_btn = ctk.CTkButton(frame, text="关闭",
                                   font=(WIN11["font_family"], 12),
                                   width=80, height=30,
                                   fg_color=WIN11["hover_bg"],
                                   text_color=WIN11["text"],
                                   hover_color=WIN11["border"],
                                   corner_radius=WIN11["radius"],
                                   command=self.destroy)
        close_btn.grid(row=2, column=0, padx=12, pady=(0, 12), sticky="e")

    def _save_new_style(self):
        name = self.new_name_entry.get().strip()
        if not name:
            self.new_style_msg.configure(text="请输入风格名称", text_color=WIN11["error"])
            return

        # 读取规则
        rules_text = self.new_rules_text.get("1.0", "end-1c").strip()
        rules = {}
        for i, line in enumerate(rules_text.split("\n"), 1):
            line = line.strip()
            if line:
                rules[f"rule_custom_{i}"] = line

        # 读取示例
        examples_text = self.new_examples_text.get("1.0", "end-1c").strip()
        examples = []
        for para in examples_text.split("\n\n"):
            para = para.strip()
            if para:
                examples.append({"type": "示例", "text": para})
        if not examples:
            examples.append({"type": "示例", "text": "此处可填写示例文本。"})

        # 读取质检项
        checklist_text = self.new_checklist_text.get("1.0", "end-1c").strip()
        checklist = [line.strip() for line in checklist_text.split("\n") if line.strip()]
        if not checklist:
            checklist = ["请在此处添加质检标准"]

        desc = self.new_desc_entry.get().strip() or f"自定义风格：{name}"

        style_data = {
            "name": name,
            "description": desc,
            "rules": rules,
            "examples": examples,
            "inspection_checklist": checklist,
        }

        try:
            self.style_mgr.save_style(name, style_data)
        except Exception as e:
            self.new_style_msg.configure(text=f"保存失败: {e}", text_color=WIN11["error"])
            return

        self.new_style_msg.configure(text=f"✓ 风格「{name}」已保存", text_color=WIN11["success"])

        # 询问是否立即应用
        apply = messagebox.askyesno("应用风格", f"风格「{name}」已保存，是否立即应用？")
        if apply and self.on_switch:
            self.on_switch(name)
            self._switch_result = name
            self.destroy()

    def _copy_current_style(self):
        cur = self.style_mgr.current_style
        if not cur:
            self.new_style_msg.configure(text="没有加载中的风格可供复制", text_color=WIN11["error"])
            return

        # 填入名称
        self.new_name_entry.delete(0, "end")
        self.new_name_entry.insert(0, cur.get("name", "新风格") + "_副本")

        # 填入描述
        self.new_desc_entry.delete(0, "end")
        self.new_desc_entry.insert(0, cur.get("description", ""))

        # 填入规则
        self.new_rules_text.delete("1.0", "end")
        rule_lines = list(cur.get("rules", {}).values())
        self.new_rules_text.insert("1.0", "\n".join(rule_lines))

        # 填入示例
        self.new_examples_text.delete("1.0", "end")
        ex_texts = [ex.get("text", "") for ex in cur.get("examples", [])]
        self.new_examples_text.insert("1.0", "\n\n".join(ex_texts))

        # 填入质检项
        self.new_checklist_text.delete("1.0", "end")
        self.new_checklist_text.insert("1.0", "\n".join(cur.get("inspection_checklist", [])))

        self.new_style_msg.configure(text="已从当前风格复制内容，可在此基础上修改", text_color=WIN11["success"])

    def _do_switch(self, new_name):
        if self.on_switch:
            self.on_switch(new_name)
            self._switch_result = new_name
            self.destroy()

    def _add_rule(self):
        key = self.rule_key_entry.get().strip()
        val = self.rule_val_entry.get().strip()
        if key and val:
            self.style_mgr.apply_overrides({"rules": {key: val}})
            self.manifest.capture_style_snapshot(self.style_mgr, f"微调规则: {key}")
            messagebox.showinfo("已更新", f"规则「{key}」已添加")
            self.rule_key_entry.delete(0, "end")
            self.rule_val_entry.delete(0, "end")



# ═══════════════════════════════════════════════════════════════
#  Main Application
# ═══════════════════════════════════════════════════════════════
class NovelistApp(ctk.CTk):
    def __init__(self):
        super().__init__()

        self.title("長篇小説創作系綟")
        self.geometry("1260x800")
        self.minsize(960, 600)
        self.configure(fg_color=WIN11["bg"])

        self.io = IORedirector(self)
        self.session = None
        self.style_mgr = None
        self.memory = None
        self.project_name = None
        self._waiting_for_input = False
        self._pending_confirm = None  # 待处理的确认：'clear_token' | 'clear_memory'
        self._pending_choice = None   # 待处理的选项：(title, options, result_ref, event)

        # 锁定/取消机制
        self._busy = False
        self._cancel_event = threading.Event()
        self._gui_log_handler = None

        self._build_ui()
        self.after(100, self._poll_io)
        self.after(100, self._startup_project_select)

    # ── UI Construction ──────────────────────────────────────

    def _build_ui(self):
        self.grid_columnconfigure(0, weight=0)
        self.grid_columnconfigure(1, weight=1)
        self.grid_rowconfigure(1, weight=1)
        self.grid_rowconfigure(2, weight=0)

        self._build_title_bar()
        self._build_sidebar()
        self._build_content()
        self._build_status_bar()

    def _build_title_bar(self):
        frame = ctk.CTkFrame(self, fg_color=WIN11["card_bg"], corner_radius=0,
                              height=40)
        frame.grid(row=0, column=0, columnspan=2, sticky="ew")
        frame.grid_columnconfigure(0, weight=1)
        frame.grid_propagate(False)

        title = ctk.CTkLabel(frame, text="長篇小説創作系絯",
                              font=(WIN11["font_family"], 14, "bold"),
                              text_color=WIN11["text"])
        title.grid(row=0, column=0, padx=16, pady=6, sticky="w")

    def _build_sidebar(self):
        self.sidebar = ctk.CTkFrame(self, width=160, fg_color=WIN11["sidebar_bg"],
                                     corner_radius=0)
        self.sidebar.grid(row=1, column=0, sticky="nsew")
        self.sidebar.grid_propagate(False)
        self.sidebar.grid_columnconfigure(0, weight=1)

        nav_items = [
            ("project", "\U0001F4C1", "项目"),
            ("new", "➕", "新建"),
            ("plan", "\U0001F4CB", "规划"),
            ("write", "✍️", "写作"),
            ("jump", "\U0001F50D", "跳转"),
            ("read", "\U0001F4D6", "阅读"),
            ("blueprint", "\U0001F3D6", "核心"),
            ("volume", "\U0001F4DC", "卷纲"),
            ("character", "\U0001F9D1", "角色"),
            ("style", "\U0001F3A8", "风格"),
            ("tools", "\U0001F6E0", "工具"),
            ("import", "\U0001F4E5", "导入"),
            ("stats", "\U0001F4CA", "统计"),
            ("export", "\U0001F4E4", "导出"),
            ("delete", "✖️", "删除"),
            ("drift", "\U0001F52C", "漂移"),
            ("foreshadow", "\U0001F3AD", "伏笔"),
        ]

        # Project info card
        info_frame = ctk.CTkFrame(self.sidebar, fg_color=WIN11["card_bg"],
                                   corner_radius=WIN11["radius_lg"])
        info_frame.grid(row=0, column=0, padx=10, pady=(12, 8), sticky="ew")
        info_frame.grid_columnconfigure(0, weight=1)
        self.project_label = ctk.CTkLabel(info_frame, text="项目: 加载中...",
                                           font=(WIN11["font_family"], 11, "bold"),
                                           text_color=WIN11["accent"],
                                           cursor="hand2")
        self.project_label.grid(row=0, column=0, padx=8, pady=(6, 2), sticky="w")
        self.project_label.bind("<Button-1>", lambda e: self._nav_click("project"))
        self.style_label = ctk.CTkLabel(info_frame, text="风格: 加载中... · 点击切换",
                                         font=(WIN11["font_family"], 10),
                                         text_color=WIN11["accent"],
                                         cursor="hand2")
        self.style_label.grid(row=1, column=0, padx=8, pady=(0, 6), sticky="w")
        self.style_label.bind("<Button-1>", lambda e: self._nav_click("style"))

        # Chapter counter
        self.chapter_label = ctk.CTkLabel(self.sidebar, text="章节: 第1章 · 点击重置",
                                           font=(WIN11["font_family"], 11),
                                           text_color=WIN11["accent"],
                                           cursor="hand2")
        self.chapter_label.grid(row=1, column=0, padx=14, pady=(4, 8), sticky="w")
        self.chapter_label.bind("<Button-1>", lambda e: self._clear_session_memory())

        # Navigation buttons
        self.nav_buttons = {}
        for i, (key, icon, label) in enumerate(nav_items):
            btn = ctk.CTkButton(self.sidebar, text=f"{icon}  {label}",
                                 font=(WIN11["font_family"], 13),
                                 anchor="w", height=36,
                                 fg_color="transparent",
                                 text_color=WIN11["text"],
                                 hover_color=WIN11["hover_bg"],
                                 corner_radius=WIN11["radius"],
                                 command=lambda k=key: self._nav_click(k))
            btn.grid(row=i + 2, column=0, padx=8, pady=2, sticky="ew")
            self.nav_buttons[key] = btn

        # Spacer + quit
        self.sidebar.grid_rowconfigure(12, weight=1)
        quit_btn = ctk.CTkButton(self.sidebar, text="⮿  退出",
                                  font=(WIN11["font_family"], 13),
                                  anchor="w", height=36,
                                  fg_color="transparent",
                                  text_color=WIN11["error"],
                                  hover_color=WIN11["hover_bg"],
                                  corner_radius=WIN11["radius"],
                                  command=self._on_quit)
        quit_btn.grid(row=13, column=0, padx=8, pady=(2, 12), sticky="ew")

    def _build_content(self):
        self.content_frame = ctk.CTkFrame(self, fg_color=WIN11["card_bg"],
                                            corner_radius=WIN11["radius_lg"])
        self.content_frame.grid(row=1, column=1, padx=(0, 12), pady=(8, 8), sticky="nsew")
        self.content_frame.grid_columnconfigure(0, weight=1)
        self.content_frame.grid_rowconfigure(0, weight=1)
        self.content_frame.grid_rowconfigure(1, weight=0)
        self.content_frame.grid_rowconfigure(2, weight=0)

        # Console (opencode 风格对话区)
        self.console = ctk.CTkTextbox(self.content_frame,
                                        font=(WIN11["font_mono"], 13),
                                        wrap="word",
                                        fg_color=WIN11["bg"],
                                        text_color=WIN11["text"],
                                        corner_radius=WIN11["radius_lg"],
                                        border_width=1,
                                        border_color=WIN11["border"])
        self.console.grid(row=0, column=0, padx=12, pady=(12, 4), sticky="nsew")
        self.console.tag_config("system", foreground=WIN11["text_secondary"])
        self.console.tag_config("user", foreground=WIN11["accent"])
        self.console.tag_config("success", foreground=WIN11["success"])
        self.console.tag_config("error", foreground=WIN11["error"])
        self.console.tag_config("title", foreground=WIN11["accent"])
        self.console.tag_config("warning", foreground=WIN11["warning"])
        self.console.insert("end", "欢迎使用長篇小説創作系絯\n", "title")
        self.console.insert("end", "点击左侧导航按钮开始创作...\n", "system")

        # Progress bar (hidden by default)
        self.progress_frame = ctk.CTkFrame(self.content_frame, fg_color="transparent", height=24)
        self.progress_frame.grid(row=2, column=0, padx=12, pady=(0, 4), sticky="ew")
        self.progress_frame.grid_columnconfigure(1, weight=1)
        self.stage_label = ctk.CTkLabel(self.progress_frame, text="",
                                         font=(WIN11["font_family"], 11),
                                         text_color=WIN11["accent"])
        self.stage_label.grid(row=0, column=0, padx=(0, 8), sticky="w")
        self.progress_bar = ctk.CTkProgressBar(self.progress_frame, height=6,
                                                corner_radius=3,
                                                fg_color=WIN11["border"],
                                                progress_color=WIN11["accent"])
        self.progress_bar.grid(row=0, column=1, sticky="ew")
        self.progress_bar.set(0)
        self.progress_frame.grid_remove()

        # Input bar (opencode 风格)
        input_frame = ctk.CTkFrame(self.content_frame, fg_color="transparent")
        input_frame.grid(row=3, column=0, padx=12, pady=(4, 12), sticky="ew")
        input_frame.grid_columnconfigure(0, weight=1)
        input_frame.grid_columnconfigure(1, weight=0)
        input_frame.grid_columnconfigure(2, weight=0)

        self.cmd_entry = ctk.CTkEntry(input_frame,
                                       placeholder_text="输入命令或信息...",
                                       font=(WIN11["font_family"], 13),
                                       height=36,
                                       corner_radius=WIN11["radius"],
                                       fg_color=WIN11["bg"],
                                       border_color=WIN11["border"])
        self.cmd_entry.grid(row=0, column=0, sticky="ew")
        self.cmd_entry.bind("<Return>", lambda e: self._submit_cmd())

        # 停止按钮（opencode 风格的 stop button，默认隐藏）
        self.stop_btn = ctk.CTkButton(input_frame, text="⏹ 停止",
                                       font=(WIN11["font_family"], 12, "bold"),
                                       width=72, height=36,
                                       corner_radius=WIN11["radius"],
                                       fg_color=WIN11["error"],
                                       text_color=WIN11["text_on_accent"],
                                       hover_color="#a83232",
                                       command=self._stop_operation)
        self.stop_btn.grid(row=0, column=1, padx=(0, 0))
        self.stop_btn.grid_remove()  # 默认隐藏

        self.send_btn = ctk.CTkButton(input_frame, text="发送",
                                       font=(WIN11["font_family"], 12, "bold"),
                                       width=64, height=36,
                                       corner_radius=WIN11["radius"],
                                       fg_color=WIN11["accent"],
                                       text_color=WIN11["text_on_accent"],
                                       hover_color=WIN11["accent_hover"],
                                       command=self._submit_cmd)
        self.send_btn.grid(row=0, column=2, padx=(8, 0))

    def _build_status_bar(self):
        frame = ctk.CTkFrame(self, fg_color=WIN11["sidebar_bg"], corner_radius=0,
                              height=28)
        frame.grid(row=2, column=0, columnspan=2, sticky="ew")
        frame.grid_columnconfigure(0, weight=1)
        frame.grid_propagate(False)

        inner = ctk.CTkFrame(frame, fg_color="transparent")
        inner.pack(fill="x", padx=16, pady=2)

        self.status_project = ctk.CTkLabel(inner,
                                            text="项目: 加载中...",
                                            font=(WIN11["font_family"], 10),
                                            text_color=WIN11["text_secondary"])
        self.status_project.pack(side="left", padx=(0, 16))

        self.status_style = ctk.CTkLabel(inner,
                                          text="风格: 加载中...",
                                          font=(WIN11["font_family"], 10),
                                          text_color=WIN11["text_secondary"])
        self.status_style.pack(side="left", padx=(0, 16))

        self.status_tokens = ctk.CTkLabel(inner,
                                           text="Token: 0 · 点击清除",
                                           font=(WIN11["font_family"], 10),
                                           text_color=WIN11["accent"],
                                           cursor="hand2")
        self.status_tokens.pack(side="left", padx=(0, 16))
        self.status_tokens.bind("<Button-1>", lambda e: self._clear_token_usage())

        self.status_chapter = ctk.CTkLabel(inner,
                                            text="章节: 0",
                                            font=(WIN11["font_family"], 10),
                                            text_color=WIN11["text_secondary"])
        self.status_chapter.pack(side="left")

    # ── Session Initialization ───────────────────────────────

    def _init_session(self, project_name):
        self.project_name = project_name
        project_path = f"projects/{project_name}"

        # Save previous session if switching
        if self.session:
            try:
                self.session.manifest.save()
            except Exception:
                pass

        init_project(project_path)

        self.style_mgr = StyleManager()
        available = self.style_mgr.list_styles()

        if not available:
            self._console_write("错误: styles/ 目录下没有风格文件\n")
            return

        # 既有项目已有风格记录，无需选择；新建项目才弹出风格选择
        is_existing = Path(project_path, "project_manifest.json").exists()
        if is_existing:
            style_name = available[0]
        else:
            style_name = available[0]
            if len(available) > 1:
                style_name = self._choose_style_dialog(available) or available[0]

        self.style_mgr.load_style(style_name)
        self.memory = MemorySystem(f"{project_path}/memory")

        self.session = NovelSession(
            project_path=project_path,
            style_manager=self.style_mgr,
            memory=self.memory,
            cancel_event=self._cancel_event
        )
        self.session._choice_fn = self.io.gui_choice

        style_name_display = self.style_mgr.current_style.get("name", style_name)
        self.style_label.configure(text=f"风格: {style_name_display} · 点击切换")
        self.status_style.configure(text=f"风格: {style_name_display}")
        self.status_project.configure(text=f"项目: {project_name}")
        self.project_label.configure(text=f"项目: {project_name} · 点击切换")

        summaries = self.memory.get_all_summaries()
        ch_count = len(summaries)
        if ch_count > 0:
            last_id = max(int(k) for k in summaries.keys())
            self.session.current_chapter = last_id + 1
            self.status_chapter.configure(text=f"章节: {last_id}")
        else:
            self.status_chapter.configure(text="章节: 0")

        self._console_write(f"项目已加载: {project_name}\n")
        self._console_write(f"当前风格: {style_name_display}\n")
        self._console_write(f"已完成章节: {ch_count}\n")
        self._console_write("准备就绪，请点击左侧按钮开始创作\n")
        self._update_stats()

    def _startup_project_select(self):
        projects = list_projects()
        if not projects:
            self._cmd_new()
            return
        if len(projects) == 1:
            self._init_session(projects[0]["dir"])
            return
        selected = self._choose_project_dialog(projects)
        if selected:
            self._init_session(selected)
        else:
            self._init_session(projects[0]["dir"])

    def _choose_project_dialog(self, projects):
        self._console_write("\n📁 请选择项目：\n", "system")
        for p in projects:
            self._console_write(f"  · {p['name']}\n", "system")
        dialog = ctk.CTkToplevel(self)
        dialog.title("选择项目")

        dialog.grab_set()
        w, h = 400, 100 + len(projects) * 50
        sw = self.winfo_screenwidth()
        sh = self.winfo_screenheight()
        dialog.geometry(f"{w}x{h}+{(sw-w)//2}+{(sh-h)//2}")
        dialog.configure(fg_color=WIN11["bg"])
        dialog.grid_columnconfigure(0, weight=1)

        result = [None]

        frame = ctk.CTkFrame(dialog, fg_color=WIN11["card_bg"],
                              corner_radius=WIN11["radius_lg"])
        frame.grid(row=0, column=0, padx=16, pady=16, sticky="nsew")
        frame.grid_columnconfigure(0, weight=1)

        ctk.CTkLabel(frame, text="请选择要创作的项目",
                      font=(WIN11["font_family"], 14, "bold"),
                      text_color=WIN11["text"]).grid(row=0, column=0, padx=12, pady=(12, 8))

        for i, p in enumerate(projects):
            btn = ctk.CTkButton(frame, text=f"\U0001F4D6  {p['name']}",
                                 font=(WIN11["font_family"], 13),
                                 height=36, anchor="w",
                                 fg_color="transparent",
                                 text_color=WIN11["text"],
                                 hover_color=WIN11["hover_bg"],
                                 corner_radius=WIN11["radius"],
                                 command=lambda d=p["dir"]: [result.__setitem__(0, d), dialog.destroy()])
            btn.grid(row=i + 1, column=0, padx=16, pady=3, sticky="ew")

        btn_frame = ctk.CTkFrame(frame, fg_color="transparent")
        btn_frame.grid(row=len(projects) + 1, column=0, pady=(12, 12))
        ctk.CTkButton(btn_frame, text="新建项目",
                       font=(WIN11["font_family"], 12),
                       width=100, height=30,
                       fg_color=WIN11["hover_bg"],
                       text_color=WIN11["text"],
                       hover_color=WIN11["border"],
                       corner_radius=WIN11["radius"],
                       command=lambda: [result.__setitem__(0, "__new__"), dialog.destroy()]
                       ).pack()

        dialog.wait_window()
        if result[0] == "__new__":
            return self._cmd_new()
        return result[0]

    def _choose_style_dialog(self, available):
        self._console_write("\n🎨 请选择风格包：\n", "system")
        for s in available:
            self._console_write(f"  · {s}\n", "system")
        dialog = ctk.CTkToplevel(self)
        dialog.title("选择风格")

        dialog.grab_set()
        w, h = 360, 280
        sw = self.winfo_screenwidth()
        sh = self.winfo_screenheight()
        dialog.geometry(f"{w}x{h}+{(sw-w)//2}+{(sh-h)//2}")
        dialog.configure(fg_color=WIN11["bg"])
        dialog.grid_columnconfigure(0, weight=1)
        dialog.grid_rowconfigure(0, weight=1)

        result = [available[0]]

        frame = ctk.CTkFrame(dialog, fg_color=WIN11["card_bg"],
                              corner_radius=WIN11["radius_lg"])
        frame.grid(row=0, column=0, padx=16, pady=16, sticky="nsew")
        frame.grid_columnconfigure(0, weight=1)

        ctk.CTkLabel(frame, text="请选择一个风格包",
                      font=(WIN11["font_family"], 14, "bold"),
                      text_color=WIN11["text"]).grid(row=0, column=0, padx=12, pady=(12, 8))

        var = ctk.StringVar(value=available[0])
        for i, s in enumerate(available):
            rb = ctk.CTkRadioButton(frame, text=s, variable=var, value=s,
                                     font=(WIN11["font_family"], 13),
                                     text_color=WIN11["text"],
                                     fg_color=WIN11["accent"])
            rb.grid(row=i + 1, column=0, padx=16, pady=4, sticky="w")

        btn_frame = ctk.CTkFrame(frame, fg_color="transparent")
        btn_frame.grid(row=len(available) + 1, column=0, pady=(12, 12))
        ctk.CTkButton(btn_frame, text="确定",
                       font=(WIN11["font_family"], 12, "bold"),
                       width=80, height=30,
                       fg_color=WIN11["accent"], text_color=WIN11["text_on_accent"],
                       hover_color=WIN11["accent_hover"],
                       corner_radius=WIN11["radius"],
                       command=lambda: [result.__setitem__(0, var.get()), dialog.destroy()]
                       ).pack()

        dialog.wait_window()
        return result[0]

    # ── I/O Polling ──────────────────────────────────────────

    def _poll_io(self):
        needs_input = self.io.flush_output()
        if needs_input:
            self._waiting_for_input = True
        else:
            self._waiting_for_input = False
        self.after(100, self._poll_io)

    def _submit_cmd(self):
        text = self.cmd_entry.get().strip()
        self.cmd_entry.delete(0, "end")

        # 处理待确认操作（主线程触发的确认）
        if self._pending_confirm:
            self._console_write(f">>> {text or '（回车取消）'}\n", "user")
            if text.lower() == "y":
                if self._pending_confirm == "clear_token":
                    self.memory.clear_token_usage()
                    self._console_write("✓ Token 记录已清除\n", "success")
                    self._update_stats()
                elif self._pending_confirm == "clear_memory":
                    n = self.memory.clear_all_memory()
                    self.session.current_chapter = 1
                    self._console_write(f"✓ 会话记忆已清除，共移除 {n} 个文件\n", "success")
                    self._console_write("章节号已重置为第1章\n")
                    self._update_stats()
            else:
                self._console_write("已取消\n")
            self._pending_confirm = None
            self.cmd_entry.configure(placeholder_text="输入命令或信息...")
            return

        # 处理待选项选择
        if self._pending_choice:
            self._console_write(f">>> {text}\n", "user")
            title, options = self._pending_choice
            if text == "":
                # 回车取消
                self.io.input_queue.put(len(options))  # 选最后一项（取消）
                self.io.input_event.set()
                self._pending_choice = None
                self.cmd_entry.configure(placeholder_text="输入命令或信息...")
                return
            try:
                num = int(text)
                if 1 <= num <= len(options):
                    self.io.input_queue.put(num)
                    self.io.input_event.set()
                    self._pending_choice = None
                    self.cmd_entry.configure(placeholder_text="输入命令或信息...")
                    return
                else:
                    self._console_write(f"请输入 1-{len(options)} 之间的数字\n", "error")
                    self.cmd_entry.configure(placeholder_text="输入编号...")
                    return
            except ValueError:
                self._console_write("请输入数字编号\n", "error")
                self.cmd_entry.configure(placeholder_text="输入编号...")
                return

        if not text:
            return

        if self._waiting_for_input:
            self.io.provide_input(text)
            self._console_write(f">>> {text}\n", "user")
        else:
            self._console_write(f"\n> {text}\n", "user")

    def _console_write(self, text, tag=None):
        """写入控制台，支持标签着色。"""
        if tag:
            self.console.insert("end", text, tag)
        else:
            # 自动检测消息类型
            if text.startswith("⚠") or text.startswith("错误:"):
                self.console.insert("end", text, "error")
            elif text.startswith("✓") or text.startswith("【") or text.startswith("===") or text.startswith("⏹"):
                self.console.insert("end", text, "success")
            elif text.startswith(">>>") or text.startswith("\n> ") or text.startswith("> "):
                self.console.insert("end", text, "user")
            elif text.startswith("📖"):
                self.console.insert("end", text, "title")
            else:
                self.console.insert("end", text, "system")
        self.console.see("end")
        self.console.update()

    # ── Navigation ───────────────────────────────────────────

    def _nav_click(self, key):
        if self._busy:
            self._console_write("⚠ 系统正忙，请等待当前操作完成或点击「停止」按钮\n")
            return
        if key in ("project", "new"):
            getattr(self, f"_cmd_{key}")()
            return
        if not self.session:
            self._console_write("请先加载项目\n")
            return
        self._run_session_method(f"_cmd_{key}")

    def _run_session_method(self, method_name):
        self.lock_ui()
        def task():
            orig_print = builtins.print
            orig_input = builtins.input
            builtins.print = self.io.gui_print
            builtins.input = self.io.gui_input
            try:
                getattr(self, method_name)()
            except CancelledError:
                self.io.gui_print("\n⏹ 操作已取消\n")
            except Exception as e:
                self.io.gui_print(f"错误: {e}")
                logger.exception(f"Command {method_name} failed")
            finally:
                builtins.print = orig_print
                builtins.input = orig_input
                self.after(0, self._update_stats)
                self.after(0, self.unlock_ui)

        t = threading.Thread(target=task, daemon=True)
        t.start()

    def _stop_operation(self):
        """停止当前操作。"""
        self._cancel_event.set()
        self.io.gui_print("\n⏹ 正在停止...（等待当前步骤完成）\n")
        self.stop_btn.configure(state="disabled", text="正在停止...")

    def _update_stats(self):
        try:
            token_stats = self.memory.get_token_stats()
            total = token_stats["total_tokens"]
            self.status_tokens.configure(text=f"Token: {total} · 点击清除")
            ch_id = self.session.current_chapter
            self.chapter_label.configure(text=f"章节: 第{ch_id}章")
            self.status_chapter.configure(text=f"章节: {ch_id}")
        except Exception:
            pass

    def _clear_token_usage(self):
        self._console_write("\n⚠ 将清除当前项目所有 Token 消耗记录（此操作不可撤销）\n", "warning")
        self._console_write("输入 y 确认，其他任意键取消：\n", "system")
        self._pending_confirm = "clear_token"

    def _clear_session_memory(self):
        self._console_write("\n⚠ 将清除当前会话所有记忆（此操作不可撤销）\n", "warning")
        self._console_write("包括：章节梗概、人物状态、情节线、意象追踪、伏笔、情感弧线等\n", "system")
        self._console_write("输入 y 确认，其他任意键取消：\n", "system")
        self._pending_confirm = "clear_memory"

    # ── UI Locking ────────────────────────────────────────────

    def lock_ui(self):
        """锁定 UI 导航按钮，显示停止按钮。输入框保留以便对话交互。"""
        self._busy = True
        self._cancel_event.clear()
        # 禁用侧边栏导航按钮
        for key, btn in self.nav_buttons.items():
            btn.configure(state="disabled")
        # 输入框保持可用，以便后台线程通过对话区交互
        self.send_btn.configure(state="disabled")
        # 显示停止按钮
        self.stop_btn.grid()
        # 安装日志 handler
        self._install_gui_logger()

    def unlock_ui(self):
        """解锁 UI，恢复操作，隐藏停止按钮。"""
        self._busy = False
        self._cancel_event.clear()
        # 启用侧边栏导航按钮
        for key, btn in self.nav_buttons.items():
            btn.configure(state="normal")
        # 启用输入框
        self.cmd_entry.configure(state="normal")
        self.send_btn.configure(state="normal")
        # 重置并隐藏停止按钮
        self.stop_btn.configure(state="normal", text="⏹ 停止")
        self.stop_btn.grid_remove()
        # 移除日志 handler
        self._remove_gui_logger()

    def _install_gui_logger(self):
        """安装 GUI 日志 handler，将日志实时显示到控制台。"""
        if self._gui_log_handler is None:
            self._gui_log_handler = GUILogHandler(self)
            root = logging.getLogger()
            root.addHandler(self._gui_log_handler)

    def _remove_gui_logger(self):
        """移除 GUI 日志 handler。"""
        if self._gui_log_handler is not None:
            root = logging.getLogger()
            root.removeHandler(self._gui_log_handler)
            self._gui_log_handler = None

    # ── Command Implementations ──────────────────────────────

    def _cmd_project(self):
        projects = list_projects()
        if not projects:
            self._console_write("没有可用的项目，请新建一个\n")
            return
        selected = self._choose_project_dialog(projects)
        if selected and selected != self.project_name:
            self._init_session(selected)

    def _cmd_new(self):
        name = self._input_dialog("输入项目名称:", "新建项目")
        if not name or not name.strip():
            self._console_write("已取消新建\n")
            return None
        name = name.strip()
        project_path = f"projects/{name}"
        if Path(project_path).exists():
            self._console_write(f"项目已存在: {name}，直接打开\n")
        init_project(project_path)
        self._init_session(name)
        return name

    def _cmd_plan(self):
        # 第一步：询问章节数量
        num_str = self._input_dialog("请输入要规划的章节数量:", "大纲规划")
        if not num_str:
            self.io.gui_print("\n已取消规划\n")
            return
        try:
            num_chapters = max(1, int(num_str.strip()))
        except ValueError:
            num_chapters = 5
            self.io.gui_print(f"\n输入无效，使用默认值 {num_chapters} 章\n")

        # 第二步：确认当前卷核心梗概
        vol_num = self.session.current_volume
        vol_meta = self.session.load_volume_meta(vol_num)

        # 从 novel_blueprint 获取卷名
        bp = self.session.load_novel_blueprint()
        vol_name = ""
        for v in bp.get("ten_volumes", []):
            if v.get("seq") == vol_num:
                vol_name = v.get("name", "")
                break

        confirm = VolumeCoreConfirmDialog(self, vol_num, vol_name, vol_meta)
        self.wait_window(confirm)
        if confirm.result is None:
            self.io.gui_print("\n已取消规划\n")
            return
        if confirm.result == "edit":
            # 用户选择编辑 → 打开卷梗概编辑面板，编辑后重新进入规划
            dlg = VolumeSummaryDialog(self, self.session)
            self.wait_window(dlg)
            # 编辑完成后继续
        elif confirm.result == "cancel":
            self.io.gui_print("\n已取消规划\n")
            return
        # confirm.result == "ok" → 继续

        # 第三步：生成大纲
        self.io.gui_print(f"\n{'='*60}")
        self.io.gui_print("【正在生成大纲...】")
        self.io.gui_print(f"{'='*60}")
        outline = self.session.plan_outline(num_chapters)
        if not outline:
            self.io.gui_print("大纲生成失败\n")
            return
        if isinstance(outline, dict) and "error" in outline:
            self.io.gui_print(f"规划失败: {outline.get('raw', '未知错误')}\n")
            return

        # 第四步：弹窗显示大纲让用户确认
        while True:
            self._cancel_event.clear()
            choice = OutlineConfirmDialog(self, outline).result
            if choice == "1":
                break
            elif choice == "2":
                self._modify_outline(outline)
            elif choice == "3":
                self.io.gui_print("\n正在重新生成大纲...")
                outline = self.session.plan_outline(num_chapters)
                if not outline or (isinstance(outline, dict) and "error" in outline):
                    self.io.gui_print("重新生成失败\n")
                    return
            else:
                self.io.gui_print("\n已取消规划\n")
                return

        # 第五步：确认后开始写作
        self.io.gui_print(f"\n{'='*60}")
        self.io.gui_print("大纲已确认，开始创作各章...")
        self.io.gui_print(f"{'='*60}")

        for ch in outline:
            try:
                result = self.session.create_chapter(ch)
                if result is None:
                    self.io.gui_print(f"\n⏹ 第{ch['chapter_id']}章创作中止\n")
                    break
                self.io.gui_print(f"\n✓ 第{result['chapter_id']}章「{result['title']}」完成\n")
            except CancelledError:
                self.io.gui_print(f"\n⏹ 第{ch['chapter_id']}章已取消\n")
                break

        self.io.gui_print("\n大纲规划及写作流程结束\n")

    def _modify_outline(self, outline):
        """交互式修改大纲。"""
        ch_idx_str = self._input_dialog(
            f"请输入要修改的章节序号 (1-{len(outline)}):",
            "修改大纲"
        )
        if not ch_idx_str:
            return
        try:
            ch_idx = int(ch_idx_str.strip()) - 1
            if ch_idx < 0 or ch_idx >= len(outline):
                self.io.gui_print("无效的章节序号\n")
                return
        except ValueError:
            self.io.gui_print("无效输入\n")
            return

        ch = outline[ch_idx]
        fields = [
            ("1", "title", "标题"),
            ("2", "core_event", "核心事件"),
            ("3", "pov", "视角人物"),
            ("4", "mood", "情绪基调"),
            ("5", "hook", "悬念"),
            ("6", "notes", "备注"),
        ]
        field_list = "  ".join(f"[{k}] {v}" for k, _, v in fields)
        self.io.gui_print(f"\n当前第{ch_idx+1}章: {ch.get('title', '')}")
        self.io.gui_print(field_list)
        field_choice = self._input_dialog("请选择要修改的字段编号:", "修改字段")
        field_map = {k: key for k, key, _ in fields}
        if field_choice not in field_map:
            self.io.gui_print("无效的选择\n")
            return

        self.io.gui_print(f"\n当前值: {ch.get(field_map[field_choice], '')}")
        new_val = self._input_dialog("请输入新值:", "修改内容")
        if new_val is not None:
            outline[ch_idx][field_map[field_choice]] = new_val
            self.io.gui_print("✓ 已更新\n")

    def _cmd_write(self):
        dialog = ChapterPlanDialog(self)
        data = dialog.result
        if data is None:
            self.io.gui_print("已取消写作\n")
            return

        chapter_plan = {
            "chapter_id": self.session.current_chapter,
            "volume": self.session.current_volume,
            "title": data.get("title", f"第{self.session.current_chapter}章"),
            "core_event": data.get("core_event", ""),
            "pov": data.get("pov", ""),
            "mood": data.get("mood", ""),
            "hook": data.get("hook", ""),
            "hook_target": data.get("hook_target", ""),
        }
        self.session.create_chapter(chapter_plan)

    def _cmd_jump(self):
        cid = self._input_dialog("请输入要跳转的章节号:", "跳转章节")
        if cid and cid.isdigit():
            self.session.jump_to_chapter(int(cid))
        else:
            self.io.gui_print("请输入数字")

    def _cmd_read(self):
        chapters = self.session.list_chapters()
        if not chapters:
            self.io.gui_print("没有已完成的章节\n")
            return
        dlg = ChapterReaderDialog(self, chapters, self.session)
        self.wait_window(dlg)

    def _cmd_delete(self):
        chapters = self.session.list_chapters()
        if not chapters:
            self.io.gui_print("没有可删除的章节\n")
            return
        cid_str = self._input_dialog("请输入要删除的章节号:", "删除章节")
        if not cid_str or not cid_str.strip().isdigit():
            self.io.gui_print("操作已取消或输入无效\n")
            return
        cid = int(cid_str.strip())
        self.io.gui_print(f"\n⚠ 确定要删除第{cid}章吗？（删除后后续章节编号将自动前移，此操作不可撤销）\n")
        confirm = self.io.gui_input("输入 y 确认，其他任意键取消：").strip().lower()
        if confirm == "y":
            if self.session.delete_chapter(cid):
                self.io.gui_print(f"\n✓ 第{cid}章已删除，后续章节ID已自动调整\n")
            else:
                self.io.gui_print(f"\n删除失败: 第{cid}章不存在\n")
        else:
            self.io.gui_print("\n已取消删除\n")

    def _cmd_blueprint(self):
        if not self.session:
            self._console_write("请先打开一个项目\n")
            return
        dlg = NovelBlueprintDialog(self, self.session)
        self.wait_window(dlg)

    def _cmd_volume(self):
        if not self.session:
            self._console_write("请先打开一个项目\n")
            return
        dlg = VolumeSummaryDialog(self, self.session)
        self.wait_window(dlg)

    def _cmd_character(self):
        if not self.session:
            self._console_write("请先打开一个项目\n")
            return
        dlg = CharacterManagerDialog(self, self.session)
        self.wait_window(dlg)

    def _cmd_style(self):
        def on_switch(new_name):
            self._switch_style(new_name)
        dialog = StyleConfigDialog(self, self.style_mgr, self.session.manifest, on_switch=on_switch)
        self.wait_window(dialog)

    def _switch_style(self, new_name):
        try:
            self.style_mgr.load_style(new_name)
            self.session.manifest.capture_style_snapshot(
                self.style_mgr, f"切换风格: {new_name}"
            )
            display_name = self.style_mgr.current_style.get("name", new_name)
            self.style_label.configure(text=f"风格: {display_name}")
            self.status_style.configure(text=f"风格: {display_name}")
            self._console_write(f"\n风格已切换为: {display_name}\n")
        except Exception as e:
            self._console_write(f"\n风格切换失败: {e}\n")
            logger.exception("风格切换失败")

    def _cmd_stats(self):
        summaries = self.memory.get_all_summaries()
        token_stats = self.memory.get_token_stats()

        self.io.gui_print(f"\n=== 统计信息 ===\n")
        self.io.gui_print(f"已完成章节数: {len(summaries)}")
        self.io.gui_print(f"LLM调用总次数: {token_stats['total_calls']}")
        self.io.gui_print(f"总Token消耗: {token_stats['total_tokens']}")
        self.io.gui_print(f"预估总费用: ${token_stats['total_cost']}")
        if token_stats['by_role']:
            self.io.gui_print("")
            for role, data in token_stats['by_role'].items():
                self.io.gui_print(f"  {role}: {data['calls']}次, {data['tokens']} tokens")
        self.io.gui_print("")

    def _cmd_export(self):
        exporter = Exporter(str(self.session.project_path))
        choice = self.io.gui_choice("选择导出格式",
                                     ["导出 Markdown", "导出 Epub"])
        if choice == 1:
            path = exporter.export_markdown()
            if path:
                self.io.gui_print(f"已导出: {path}\n")
        elif choice == 2:
            path = exporter.export_epub()
            if path:
                self.io.gui_print(f"已导出: {path}\n")
            else:
                self.io.gui_print("Epub导出需要安装 ebooklib: pip install ebooklib\n")

    def _cmd_tools(self):
        self.io.gui_print("\n打开工具箱...\n")
        llm = self.session.llm if self.session else None
        if not llm:
            self.io.gui_print("⚠ 请先加载项目\n")
            return
        ToolDialog(self, llm)

    def _cmd_import(self):
        choice = self.io.gui_choice("选择导入类型", ["风格导入（学习样本文本）", "章节导入（导入外部章节内容）"])
        if choice == 1:
            self._cmd_import_style()
        elif choice == 2:
            self._cmd_import_chapter()
        else:
            self.io.gui_print("\n已取消导入\n")

    def _cmd_import_style(self):
        file_path = filedialog.askopenfilename(
            title="选择风格样本文本",
            filetypes=[("文本文件", "*.txt *.md"), ("JSON 文件", "*.json"), ("Word 文档", "*.docx"), ("所有文件", "*.*")]
        )
        if not file_path:
            self.io.gui_print("\n已取消导入\n")
            return

        self.io.gui_print(f"\n正在读取文件: {Path(file_path).name} ...\n")
        try:
            analysis = self.session.import_and_analyze_style(file_path)
        except Exception as e:
            self.io.gui_print(f"\n导入/分析失败: {e}\n")
            logger.exception("风格导入失败")
            return

        comp = self.style_mgr.compare_with_analysis(analysis)

        self.io.gui_print(f"\n{'='*60}")
        self.io.gui_print("【风格分析结果与当前风格对比】")
        self.io.gui_print(f"{'='*60}")
        self.io.gui_print(f"新风格: {comp['name']['new']}  →  当前: {comp['name']['current']}")
        self.io.gui_print(f"新描述: {comp['description']['new']}")
        self.io.gui_print(f"当前描述: {comp['description']['current']}")
        self.io.gui_print(f"\n── 规则对比 ──")
        new_r = comp['rules']['new']
        conf_r = comp['rules']['conflicts']
        sim_r = comp['rules']['similar']
        if new_r:
            self.io.gui_print(f"  [新增规则 {len(new_r)} 条]")
            for k, v in new_r.items():
                self.io.gui_print(f"    + {v}")
        if sim_r:
            self.io.gui_print(f"  [与现有规则相似 {len(sim_r)} 条]")
            for k, v in sim_r.items():
                self.io.gui_print(f"    ≈ 现有: {v['current']}")
                self.io.gui_print(f"      新:  {v['new']}")
        if conf_r:
            self.io.gui_print(f"  [规则冲突 {len(conf_r)} 条]")
            for k, v in conf_r.items():
                self.io.gui_print(f"    ! 现有: {v['current']}")
                self.io.gui_print(f"      新:  {v['new']}")
        if not new_r and not conf_r and not sim_r:
            self.io.gui_print("  (无新规则)")

        self.io.gui_print(f"\n── 质检清单对比 ──")
        new_c = comp['checklist']['new']
        if new_c:
            self.io.gui_print(f"  [新增 {len(new_c)} 项]")
            for item in new_c:
                self.io.gui_print(f"    + {item}")
        else:
            self.io.gui_print("  (无新增项)")
        self.io.gui_print(f"{'='*60}")

        result = self._import_choice_dialog(comp)
        if result is None:
            self.io.gui_print("\n已取消\n")
            return

        choices = result
        try:
            self.session.apply_imported_style(analysis, choices)
            display_name = self.style_mgr.current_style.get("name", "已更新")
            self.style_label.configure(text=f"风格: {display_name}")
            self.status_style.configure(text=f"风格: {display_name}")
            self.io.gui_print(f"\n风格已更新: {display_name}\n")
        except Exception as e:
            self.io.gui_print(f"\n应用风格失败: {e}\n")
            logger.exception("应用导入风格失败")

    def set_progress(self, stage: str, value: float):
        """Called from worker thread (via after) to update the progress bar."""
        if value >= 1.0:
            self.progress_frame.grid_remove()
        elif value < 0:
            self.progress_frame.grid_remove()
        else:
            self.progress_frame.grid()
            self.stage_label.configure(text=stage)
            self.progress_bar.set(value)
        self.update_idletasks()

    def _cmd_import_chapter(self):
        file_path = filedialog.askopenfilename(
            title="选择要导入的章节文件",
            filetypes=[("文本文件", "*.txt *.md"), ("JSON 文件", "*.json"), ("Word 文档", "*.docx"), ("所有文件", "*.*")]
        )
        if not file_path:
            self.io.gui_print("\n已取消章节导入\n")
            return

        ch_title = self._input_dialog("请输入章节标题（留空自动从首行识别）:", "章节标题")
        if ch_title is None:
            self.io.gui_print("\n已取消\n")
            return

        ch_id_str = self._input_dialog("请输入章节编号（留空自动分配）:", "章节编号")
        if ch_id_str is None:
            self.io.gui_print("\n已取消\n")
            return

        ch_id = int(ch_id_str.strip()) if ch_id_str and ch_id_str.strip().isdigit() else None

        def progress_callback(stage, pct):
            self.after(0, lambda: self.set_progress(stage, pct))

        # ---- Phase 1: 读取 + 质检 ----
        try:
            self.io.gui_print("正在读取文件并质检...\n")
            result = self.session.import_chapter_inspect(
                file_path=file_path,
                chapter_title=ch_title.strip() if ch_title.strip() else "",
                chapter_id=ch_id,
                progress_callback=progress_callback
            )
        except Exception as e:
            self.io.gui_print(f"\n质检阶段失败: {e}\n")
            logger.exception("章节导入质检失败")
            self.after(0, lambda: self.set_progress("", 1.0))
            return

        if result.get("status") == "error":
            self.io.gui_print(f"\n导入错误: {result.get('error')}\n")
            self.after(0, lambda: self.set_progress("", 1.0))
            return

        # ---- Phase 2: GUI 选择处理方式 ----
        if result["passed"]:
            choice = self.io.gui_choice("质检通过 — 章节符合项目风格规范",
                                         ["保存并导入", "取消"])
            if choice != 1:
                self.io.gui_print("\n已取消导入\n")
                self.after(0, lambda: self.set_progress("", 1.0))
                return
            action = "save"
        else:
            choice = self.io.gui_choice("质检未通过 — 请选择处理方式",
                                         ["自动修改并保存", "忽略继续并保存", "取消导入"])
            if choice == 1:
                action = "auto_revise"
            elif choice == 2:
                action = "ignore"
            else:
                self.io.gui_print("\n已取消导入\n")
                self.after(0, lambda: self.set_progress("", 1.0))
                return

        # ---- Phase 2b: 执行修改/保存 ----
        try:
            final = self.session.import_chapter_complete(
                text=result["content"],
                chapter_plan=result["chapter_plan"],
                action=action,
                report=result.get("report", ""),
                progress_callback=progress_callback
            )
            if final:
                self._update_stats()
                self.io.gui_print(f"\n✓ 导入完成：第{final['chapter_id']}章「{final['title']}」已成功导入\n")
        except Exception as e:
            self.io.gui_print(f"\n保存阶段失败: {e}\n")
            logger.exception("章节导入保存失败")
            self.io.gui_print(f"错误: 章节导入保存失败 - {e}\n")
        finally:
            self.after(0, lambda: self.set_progress("", 1.0))

    def _import_choice_dialog(self, comp: dict) -> dict | None:
        dlg = ctk.CTkToplevel(self)
        dlg.title("应用风格分析")

        dlg.grab_set()
        w, h = 600, 520
        sw = self.winfo_screenwidth()
        sh = self.winfo_screenheight()
        dlg.geometry(f"{w}x{h}+{(sw-w)//2}+{(sh-h)//2}")
        dlg.configure(fg_color=WIN11["bg"])
        dlg.grid_columnconfigure(0, weight=1)
        dlg.grid_rowconfigure(1, weight=1)

        result = {}

        frame = ctk.CTkFrame(dlg, fg_color=WIN11["card_bg"], corner_radius=WIN11["radius_lg"])
        frame.grid(row=0, column=0, padx=12, pady=(12, 4), sticky="nsew")
        frame.grid_columnconfigure(0, weight=1)
        frame.grid_rowconfigure(1, weight=1)
        frame.grid_rowconfigure(2, weight=0)

        ctk.CTkLabel(frame, text="选择各部分的合并方式",
                     font=(WIN11["font_family"], 14, "bold"),
                     text_color=WIN11["text"]).grid(row=0, column=0, padx=12, pady=(10, 6), sticky="w")

        scroll = ctk.CTkScrollableFrame(frame, fg_color="transparent", corner_radius=WIN11["radius"])
        scroll.grid(row=1, column=0, padx=8, pady=(0, 4), sticky="nsew")
        scroll.grid_columnconfigure(0, weight=1)

        row_idx = 0

        def add_separator():
            nonlocal row_idx
            sep = ctk.CTkFrame(scroll, fg_color=WIN11["divider"], height=1)
            sep.grid(row=row_idx, column=0, padx=4, pady=4, sticky="ew")
            row_idx += 1

        def add_label(text, bold=False):
            nonlocal row_idx
            lbl = ctk.CTkLabel(scroll, text=text,
                               font=(WIN11["font_family"], 12, "bold") if bold else (WIN11["font_family"], 12),
                               text_color=WIN11["text"])
            lbl.grid(row=row_idx, column=0, padx=8, pady=(4, 0), sticky="w")
            row_idx += 1

        choices_map = {}

        # ── 规则 ──
        new_r = comp['rules']['new']
        conf_r = comp['rules']['conflicts']
        sim_r = comp['rules']['similar']
        add_label(f"规则 (新增{len(new_r)}, 冲突{len(conf_r)}, 相似{len(sim_r)})", bold=True)
        var_r = ctk.StringVar(value="merge")
        rb_r_frame = ctk.CTkFrame(scroll, fg_color="transparent")
        rb_r_frame.grid(row=row_idx, column=0, padx=8, pady=2, sticky="w")
        row_idx += 1
        ctk.CTkRadioButton(rb_r_frame, text="替换全部", variable=var_r, value="replace",
                           font=(WIN11["font_family"], 11), text_color=WIN11["text"]).pack(side="left", padx=(0, 12))
        ctk.CTkRadioButton(rb_r_frame, text="合并新增", variable=var_r, value="merge",
                           font=(WIN11["font_family"], 11), text_color=WIN11["text"]).pack(side="left", padx=(0, 12))
        ctk.CTkRadioButton(rb_r_frame, text="跳过", variable=var_r, value="skip",
                           font=(WIN11["font_family"], 11), text_color=WIN11["text"]).pack(side="left")
        choices_map["rules_action"] = var_r

        # 冲突/相似规则逐项
        conflict_vars = {}
        all_conflict = {}
        all_conflict.update(conf_r)
        all_conflict.update(sim_r)
        if all_conflict:
            add_label("冲突/相似规则逐项选择:")
            for k, v in all_conflict.items():
                cv = ctk.StringVar(value="keep")
                f2 = ctk.CTkFrame(scroll, fg_color=WIN11["bg"], corner_radius=4)
                f2.grid(row=row_idx, column=0, padx=12, pady=2, sticky="ew")
                row_idx += 1
                f2.grid_columnconfigure(0, weight=1)
                ctk.CTkLabel(f2, text=f"当前: {v['current'][:60]}...",
                             font=(WIN11["font_family"], 10), text_color=WIN11["text"]).grid(row=0, column=0, padx=6, pady=(4, 0), sticky="w")
                ctk.CTkLabel(f2, text=f"新  : {v['new'][:60]}...",
                             font=(WIN11["font_family"], 10), text_color=WIN11["text"]).grid(row=1, column=0, padx=6, pady=(0, 2), sticky="w")
                ctk.CTkRadioButton(f2, text="保留当前", variable=cv, value="keep",
                                   font=(WIN11["font_family"], 10), text_color=WIN11["text"]).grid(row=2, column=0, padx=6, pady=(0, 2), sticky="w")
                ctk.CTkRadioButton(f2, text="覆盖为新", variable=cv, value="overwrite",
                                   font=(WIN11["font_family"], 10), text_color=WIN11["text"]).grid(row=3, column=0, padx=6, pady=(0, 4), sticky="w")
                conflict_vars[k] = cv

        add_separator()

        # ── 质检清单 ──
        new_c = comp['checklist']['new']
        add_label(f"质检清单 (新增{len(new_c)}项)", bold=True)
        var_c = ctk.StringVar(value="merge")
        rb_c_frame = ctk.CTkFrame(scroll, fg_color="transparent")
        rb_c_frame.grid(row=row_idx, column=0, padx=8, pady=2, sticky="w")
        row_idx += 1
        ctk.CTkRadioButton(rb_c_frame, text="替换全部", variable=var_c, value="replace",
                           font=(WIN11["font_family"], 11), text_color=WIN11["text"]).pack(side="left", padx=(0, 12))
        ctk.CTkRadioButton(rb_c_frame, text="合并新增", variable=var_c, value="merge",
                           font=(WIN11["font_family"], 11), text_color=WIN11["text"]).pack(side="left", padx=(0, 12))
        ctk.CTkRadioButton(rb_c_frame, text="跳过", variable=var_c, value="skip",
                           font=(WIN11["font_family"], 11), text_color=WIN11["text"]).pack(side="left")
        choices_map["checklist"] = var_c

        # 底部按钮
        btn_frame = ctk.CTkFrame(frame, fg_color="transparent")
        btn_frame.grid(row=2, column=0, padx=12, pady=(4, 10), sticky="e")
        btn_frame.grid_columnconfigure(0, weight=1)

        def on_cancel():
            result.clear()
            dlg.destroy()

        def on_apply():
            result["name"] = True
            result["description"] = True
            ra = choices_map["rules_action"].get()
            if ra == "skip":
                result["rules"] = {"action": "skip"}
            elif ra == "replace":
                result["rules"] = {"action": "replace"}
            else:
                conflicts = {}
                for k, cv in conflict_vars.items():
                    if cv.get() == "overwrite":
                        conflicts[k] = "overwrite"
                result["rules"] = {"action": "merge", "conflicts": conflicts}

            result["checklist"] = choices_map["checklist"].get()
            result["examples"] = "merge"
            dlg.destroy()

        ctk.CTkButton(btn_frame, text="取消",
                      font=(WIN11["font_family"], 12), width=72, height=30,
                      fg_color=WIN11["hover_bg"], text_color=WIN11["text"],
                      hover_color=WIN11["border"], corner_radius=WIN11["radius"],
                      command=on_cancel).pack(side="right", padx=(8, 0))
        ctk.CTkButton(btn_frame, text="应用",
                      font=(WIN11["font_family"], 12, "bold"), width=72, height=30,
                      fg_color=WIN11["accent"], text_color=WIN11["text_on_accent"],
                      hover_color=WIN11["accent_hover"], corner_radius=WIN11["radius"],
                      command=on_apply).pack(side="right")

        dlg.wait_window()
        return result if result else None

    def _cmd_drift(self):
        summaries = self.memory.get_all_summaries()
        if not summaries:
            self.io.gui_print("无已写章节可检测\n")
            return

        last_id = max(int(k) for k in summaries.keys())
        ch = self.session.load_chapter(last_id)
        if ch and ch.get("content"):
            report = self.style_mgr.detect_drift(ch["content"])
            self.io.gui_print(f"\n=== 风格漂移检测 ===\n")
            self.io.gui_print(f"报告: {report['report']}")
            for issue in report.get("issues", []):
                self.io.gui_print(f"  - {issue}")
            self.io.gui_print("")
        else:
            self.io.gui_print("无已写章节可检测\n")

    def _cmd_foreshadow(self):
        """伏笔查看和管理"""
        if not self.session:
            self._console_write("请先打开一个项目\n")
            return
        self._console_write("\n【伏笔管理】\n", "title")
        # 显示伏笔概览
        all_f = self.session.memory.get_foreshadowing(include_resolved=True)
        unresolved = {k: v for k, v in all_f.items() if not v.get("resolved")}
        self._console_write(f"未解伏笔: {len(unresolved)} 个 | 总伏笔: {len(all_f)} 个\n", "system")
        if unresolved:
            for fid in sorted(unresolved.keys(), key=int):
                f = unresolved[fid]
                hint = f.get("hint", "")
                target = f.get("target_chapter", "?")
                source = f.get("source_chapter", "?")
                self._console_write(f"  #{fid}（第{source}章→第{target}章）: {hint[:80]}\n", "system")
        if all_f:
            self._console_write("已揭晓伏笔：\n", "system")
            for fid in sorted(all_f.keys(), key=int):
                f = all_f[fid]
                if f.get("resolved"):
                    hint = f.get("hint", "")
                    resolved_at = f.get("resolved_at_chapter", "?")
                    self._console_write(f"  #{fid}（第{resolved_at}章揭晓）: {hint[:80]}\n", "system")

        self._console_write("\n操作：在 cmd 可输入 `foreshadow add 伏笔描述 目标章节` 添加\n", "system")

    # ── Dialog Helpers ───────────────────────────────────────

    def _input_dialog(self, prompt, title="输入"):
        """在控制台显示提示，再弹出输入框"""
        self._console_write(f"\n{prompt}\n", "system")
        dlg = InputDialog(self, prompt, title)
        return dlg.result

    def _show_input_prompt(self, prompt):
        """对话式输入：控制台显示提示，用户直接在输入框输入"""
        self._console_write(f"\n{prompt}\n", "system")
        self.cmd_entry.configure(placeholder_text="在此输入...")
        self.cmd_entry.focus_set()
        # _waiting_for_input 已在 _poll_io 中设为 True



    def _choice_dialog(self, title, options):
        """弃用：保留兼容性，已不直接调用"""
        # fallback: 走 IO 管道
        return self.io.gui_choice(title, options)

    # ── Quit ─────────────────────────────────────────────────

    def _on_quit(self):
        try:
            if self.session:
                self.session.manifest.save()
        except Exception:
            pass
        self.destroy()
