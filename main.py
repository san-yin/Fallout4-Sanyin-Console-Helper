#!/usr/bin/env python3
# -*- coding: utf-8 -*-
# Copyright (c) 2026 三音大人
# 本项目采用 MIT 开源协议，转载请注明原出处。
"""
《辐射4》一键控制台作弊工具（Windows）

功能：
1. 从 items.json 读取物品分类、中文名称、控制台命令。
2. 自动查找 Fallout 4 窗口并强制切换到前台。
3. 通过 Windows API 将游戏线程切换到英文键盘布局，避免中文输入法拦截。
4. 自动打开控制台、逐字输入命令、回车执行、关闭控制台。

依赖：
    python -m pip install pyautogui

注意：
- 建议游戏使用“无边框窗口”模式。
- 如果 Fallout 4 以管理员身份运行，本程序也必须以管理员身份运行，否则
  Windows 的 UIPI 机制会阻止模拟按键。
- 打包为 exe 后，请将 items.json 放在 exe 同目录；程序会优先读取该文件，
  找不到时再回退到当前工作目录或 PyInstaller 的临时解包目录。
"""

from __future__ import annotations

import ctypes
import ctypes.wintypes as wintypes
import json
import queue
import re
import sys
import threading
import time
from dataclasses import dataclass
from pathlib import Path
from typing import Callable, Dict, List, Optional, Tuple

try:
    import pyautogui
except ImportError as exc:
    raise SystemExit(
        "缺少依赖 pyautogui。请先运行：\n"
        "    python -m pip install pyautogui"
    ) from exc

try:
    import pyperclip
except ImportError:
    # 只有启用剪贴板兼容模式时才需要；pyautogui 通常会一并安装。
    pyperclip = None

import tkinter as tk
from tkinter import messagebox, ttk


def enable_dpi_awareness() -> None:
    """开启 Windows 高 DPI 感知，避免高分屏下界面与字体发虚。"""
    try:
        ctypes.windll.shcore.SetProcessDpiAwareness(1)
    except Exception:
        try:
            ctypes.windll.user32.SetProcessDPIAware()
        except Exception:
            pass


# 必须在创建任何窗口之前调用，所以放在模块导入阶段执行。
enable_dpi_awareness()

# ---------------------------------------------------------------------------
# UI 自适应度量（创建主窗口后由 setup_ui_metrics 按屏幕重新计算）
# ---------------------------------------------------------------------------

UI_FONT_FAMILY = "Microsoft YaHei"
UI_MONO_FAMILY = "Consolas"
UI_BASE_FONT = 11
UI_SMALL_FONT = 9
UI_TITLE_FONT = 16
UI_ROW_HEIGHT = 26
UI_PAD = 10


def setup_ui_metrics(root: tk.Misc) -> None:
    """按屏幕分辨率计算字号、行高与间距，兼顾大屏舒展与小屏完整。"""
    global UI_BASE_FONT, UI_SMALL_FONT, UI_TITLE_FONT, UI_ROW_HEIGHT, UI_PAD

    try:
        screen_width = root.winfo_screenwidth()
    except tk.TclError:
        screen_width = 1920

    # 超宽屏 / 4K 字大一点，1080p 保持 11 号，更小的屏幕压缩到 10 号。
    if screen_width >= 3200:
        base = 13
    elif screen_width >= 2560:
        base = 12
    elif screen_width >= 1920:
        base = 11
    else:
        base = 10

    UI_BASE_FONT = base
    UI_TITLE_FONT = base + 5
    UI_SMALL_FONT = max(9, base - 2)
    UI_ROW_HEIGHT = int(base * 2.4)
    UI_PAD = max(8, base - 1)

    # 让 Tk 的缩放与屏幕 DPI 对齐，保证高分屏下字号不发虚、比例正确。
    try:
        root.tk.call("tk", "scaling", root.winfo_fpixels("1i") / 72.0)
    except tk.TclError:
        pass


def compute_window_geometry(root: tk.Misc) -> str:
    """默认窗口宽占屏幕 40%、高占屏幕 70%，居中且不超出屏幕。"""
    screen_w = root.winfo_screenwidth()
    screen_h = root.winfo_screenheight()
    width = min(screen_w, max(800, int(screen_w * 0.4)))
    height = min(screen_h, max(600, int(screen_h * 0.7)))
    x = max(0, (screen_w - width) // 2)
    y = max(0, (screen_h - height) // 2)
    return f"{width}x{height}+{x}+{y}"


# ---------------------------------------------------------------------------
# 常量配置
# ---------------------------------------------------------------------------

APP_TITLE = "《辐射4》一键控制台作弊"
WINDOW_TITLE = "《辐射4》一键控制台作弊 By——三音 v1.9"
CREDIT_LINE = "By 三音大人 & 三音猫 & 三音"
ABOUT_TITLE = "项目发起 / 维护：三音大人、三音猫、三音"
ABOUT_DESC = (
    "开发说明：本项目由三音提出需求、三音大人设计、三音猫测试，"
    "并使用 Deepseek 网页版以及 Trae 编程助手辅助生成和修改代码。"
)
TIPS_TEXT = (
    "无边框窗口模式 · 双击列表项即可发送 · "
    "若游戏以管理员身份运行，本工具也需管理员权限"
)


def get_app_dir() -> Path:
    """返回当前程序所在目录。

    打包成 exe 后，__file__ 指向 PyInstaller 的临时解包目录（_MEIxxxx），
    不能用来定位用户放在 exe 旁边的 items.json，因此优先使用 sys.executable。
    """
    if getattr(sys, "frozen", False):
        return Path(sys.executable).resolve().parent
    return Path(__file__).resolve().parent


def resolve_items_file() -> Path:
    """按优先级查找 items.json，兼容源码运行与 PyInstaller 打包运行。"""
    app_dir = get_app_dir()

    candidates = [app_dir / "items.json"]

    # 某些启动方式下 sys.argv[0] 比 __file__ 更接近用户看到的程序路径。
    try:
        argv_dir = Path(sys.argv[0]).resolve().parent
        candidates.append(argv_dir / "items.json")
    except (OSError, ValueError, IndexError):
        pass

    # 从其他目录启动 exe 时，也尝试当前工作目录。
    try:
        candidates.append(Path.cwd().resolve() / "items.json")
    except OSError:
        pass

    # 兼容通过 --add-data 把 items.json 一起打包进 exe 的情况。
    meipass = getattr(sys, "_MEIPASS", None)
    if meipass:
        candidates.append(Path(meipass) / "items.json")

    seen: set[Path] = set()
    for candidate in candidates:
        try:
            candidate = candidate.resolve()
        except OSError:
            pass
        if candidate in seen:
            continue
        seen.add(candidate)
        if candidate.is_file():
            return candidate

    # 全部找不到时返回首选路径，让 load_items 给出明确的报错位置。
    return app_dir / "items.json"


ITEMS_FILE = resolve_items_file()

# 每一步都留出足够时间，避免游戏尚未响应就发送下一条按键。
FOCUS_SETTLE_DELAY = 0.5       # 切换窗口焦点后等待
CONSOLE_OPEN_DELAY = 0.5       # 打开控制台后等待
KEY_INTERVAL = 0.02            # 逐字输入时每个字符之间的间隔
COMMAND_SETTLE_DELAY = 0.2     # 输入完命令后等待
ENTER_SETTLE_DELAY = 0.5       # 回车执行后等待
CONSOLE_CLOSE_DELAY = 0.5      # 关闭控制台前等待
INPUT_SWITCH_DELAY = 0.15      # 切换输入法后等待

# 回车兼容性设置。Fallout 4 对某些模拟回车不敏感，因此使用扫描码并延长按压时间。
ENTER_HOLD_SECONDS = 0.05      # 回车按下后保持 50ms 再抬起
ENTER_FALLBACK_DELAY = 0.15    # 主回车与小键盘回车之间的间隔

# 批量发送时每条指令之后的间隔。辐射4 控制台接收过快会吞掉指令，因此不能省。
BATCH_COMMAND_DELAY = 0.15

# 如果逐字输入仍然不稳定，可将此项改为 True，改为“复制到剪贴板 + Ctrl+V”。
USE_CLIPBOARD_INPUT = False

# ---------------------------------------------------------------------------
# Windows API
# ---------------------------------------------------------------------------

user32 = ctypes.WinDLL("user32", use_last_error=True)
kernel32 = ctypes.WinDLL("kernel32", use_last_error=True)

SW_RESTORE = 9
SW_SHOW = 5
GA_ROOT = 2
KLF_ACTIVATE = 0x00000001
WM_INPUTLANGCHANGEREQUEST = 0x0050
PROCESS_QUERY_LIMITED_INFORMATION = 0x1000
ENGLISH_US_LAYOUT = "00000409"
LANG_ENGLISH = 0x09
VK_OEM_3 = 0xC0              # 美式键盘上 1 键左侧的 ` / ~ 物理键
VK_RETURN = 0x0D
SCANCODE_ENTER = 0x1C        # 主键盘回车和小键盘回车共用的扫描码
KEYEVENTF_KEYUP = 0x0002
KEYEVENTF_EXTENDEDKEY = 0x0001
KEYEVENTF_SCANCODE = 0x0008
INPUT_KEYBOARD = 1
SMTO_ABORTIFHUNG = 0x0002

# 标题里带 “Fallout 4” 的浏览器窗口不应被误当成游戏窗口。
BROWSER_EXES = {
    "chrome.exe",
    "msedge.exe",
    "firefox.exe",
    "opera.exe",
    "brave.exe",
    "vivaldi.exe",
    "iexplore.exe",
}

ULONG_PTR = ctypes.c_size_t


class MOUSEINPUT(ctypes.Structure):
    _fields_ = [
        ("dx", wintypes.LONG),
        ("dy", wintypes.LONG),
        ("mouseData", wintypes.DWORD),
        ("dwFlags", wintypes.DWORD),
        ("time", wintypes.DWORD),
        ("dwExtraInfo", ULONG_PTR),
    ]


class KEYBDINPUT(ctypes.Structure):
    _fields_ = [
        ("wVk", wintypes.WORD),
        ("wScan", wintypes.WORD),
        ("dwFlags", wintypes.DWORD),
        ("time", wintypes.DWORD),
        ("dwExtraInfo", ULONG_PTR),
    ]


class HARDWAREINPUT(ctypes.Structure):
    _fields_ = [
        ("uMsg", wintypes.DWORD),
        ("wParamL", wintypes.WORD),
        ("wParamH", wintypes.WORD),
    ]


class INPUTUNION(ctypes.Union):
    _fields_ = [
        ("mi", MOUSEINPUT),
        ("ki", KEYBDINPUT),
        ("hi", HARDWAREINPUT),
    ]


class INPUT(ctypes.Structure):
    _anonymous_ = ("u",)
    _fields_ = [
        ("type", wintypes.DWORD),
        ("u", INPUTUNION),
    ]


EnumWindowsProc = ctypes.WINFUNCTYPE(wintypes.BOOL, wintypes.HWND, wintypes.LPARAM)

user32.EnumWindows.argtypes = [EnumWindowsProc, wintypes.LPARAM]
user32.EnumWindows.restype = wintypes.BOOL

user32.IsWindowVisible.argtypes = [wintypes.HWND]
user32.IsWindowVisible.restype = wintypes.BOOL

user32.GetWindowTextLengthW.argtypes = [wintypes.HWND]
user32.GetWindowTextLengthW.restype = ctypes.c_int

user32.GetWindowTextW.argtypes = [wintypes.HWND, wintypes.LPWSTR, ctypes.c_int]
user32.GetWindowTextW.restype = ctypes.c_int

user32.GetWindowThreadProcessId.argtypes = [
    wintypes.HWND,
    ctypes.POINTER(wintypes.DWORD),
]
user32.GetWindowThreadProcessId.restype = wintypes.DWORD

user32.GetWindowRect.argtypes = [wintypes.HWND, ctypes.POINTER(wintypes.RECT)]
user32.GetWindowRect.restype = wintypes.BOOL

user32.IsIconic.argtypes = [wintypes.HWND]
user32.IsIconic.restype = wintypes.BOOL

user32.ShowWindow.argtypes = [wintypes.HWND, ctypes.c_int]
user32.ShowWindow.restype = wintypes.BOOL

user32.SetForegroundWindow.argtypes = [wintypes.HWND]
user32.SetForegroundWindow.restype = wintypes.BOOL

user32.BringWindowToTop.argtypes = [wintypes.HWND]
user32.BringWindowToTop.restype = wintypes.BOOL

user32.SetFocus.argtypes = [wintypes.HWND]
user32.SetFocus.restype = wintypes.HWND

user32.SwitchToThisWindow.argtypes = [wintypes.HWND, wintypes.BOOL]
user32.SwitchToThisWindow.restype = None

user32.GetForegroundWindow.argtypes = []
user32.GetForegroundWindow.restype = wintypes.HWND

user32.GetAncestor.argtypes = [wintypes.HWND, wintypes.UINT]
user32.GetAncestor.restype = wintypes.HWND

user32.AttachThreadInput.argtypes = [
    wintypes.DWORD,
    wintypes.DWORD,
    wintypes.BOOL,
]
user32.AttachThreadInput.restype = wintypes.BOOL

user32.LoadKeyboardLayoutW.argtypes = [wintypes.LPCWSTR, wintypes.UINT]
user32.LoadKeyboardLayoutW.restype = wintypes.HANDLE

user32.ActivateKeyboardLayout.argtypes = [wintypes.HANDLE, wintypes.UINT]
user32.ActivateKeyboardLayout.restype = wintypes.HANDLE

user32.GetKeyboardLayout.argtypes = [wintypes.DWORD]
user32.GetKeyboardLayout.restype = wintypes.HANDLE

user32.PostMessageW.argtypes = [
    wintypes.HWND,
    wintypes.UINT,
    wintypes.WPARAM,
    wintypes.LPARAM,
]
user32.PostMessageW.restype = wintypes.BOOL

user32.SendMessageTimeoutW.argtypes = [
    wintypes.HWND,
    wintypes.UINT,
    wintypes.WPARAM,
    wintypes.LPARAM,
    wintypes.UINT,
    wintypes.UINT,
    ctypes.POINTER(ctypes.c_size_t),
]
user32.SendMessageTimeoutW.restype = ctypes.c_size_t

user32.PeekMessageW.argtypes = [
    ctypes.POINTER(wintypes.MSG),
    wintypes.HWND,
    wintypes.UINT,
    wintypes.UINT,
    wintypes.UINT,
]
user32.PeekMessageW.restype = wintypes.BOOL

user32.keybd_event.argtypes = [
    wintypes.BYTE,
    wintypes.BYTE,
    wintypes.DWORD,
    ctypes.c_size_t,
]
user32.keybd_event.restype = None

user32.SendInput.argtypes = [
    wintypes.UINT,
    ctypes.POINTER(INPUT),
    ctypes.c_int,
]
user32.SendInput.restype = wintypes.UINT

kernel32.GetCurrentThreadId.argtypes = []
kernel32.GetCurrentThreadId.restype = wintypes.DWORD

kernel32.OpenProcess.argtypes = [wintypes.DWORD, wintypes.BOOL, wintypes.DWORD]
kernel32.OpenProcess.restype = wintypes.HANDLE

kernel32.QueryFullProcessImageNameW.argtypes = [
    wintypes.HANDLE,
    wintypes.DWORD,
    wintypes.LPWSTR,
    ctypes.POINTER(wintypes.DWORD),
]
kernel32.QueryFullProcessImageNameW.restype = wintypes.BOOL

kernel32.CloseHandle.argtypes = [wintypes.HANDLE]
kernel32.CloseHandle.restype = wintypes.BOOL


class AutomationError(RuntimeError):
    """发送过程中可以直接展示给用户看的错误。"""


@dataclass(frozen=True)
class WindowInfo:
    hwnd: int
    title: str
    exe: str


@dataclass(frozen=True)
class Item:
    category: str
    name: str
    commands: Tuple[str, ...]
    direct_to_inventory: bool
    description: str = ""

    @property
    def mode_label(self) -> str:
        if len(self.commands) > 1:
            return f"多步操作（{len(self.commands)} 条命令）"
        return "直接放入背包" if self.direct_to_inventory else "在脚下生成"


# ---------------------------------------------------------------------------
# 数据加载
# ---------------------------------------------------------------------------


def _required_text(raw: dict, key: str, index: int) -> str:
    value = raw.get(key)
    if not isinstance(value, str) or not value.strip():
        raise ValueError(f"第 {index} 项缺少有效的“{key}”字段")
    return value.strip()


def _parse_commands(raw_code: object, index: int) -> Tuple[str, ...]:
    """物品代码既可以是单个字符串，也可以是字符串数组（用于动力装甲多步操作）。"""
    if isinstance(raw_code, str):
        raw_values = [raw_code]
    elif isinstance(raw_code, list):
        raw_values = raw_code
    else:
        raise ValueError(f"第 {index} 项的“物品代码”必须是字符串或字符串数组")

    commands: List[str] = []
    for value in raw_values:
        if not isinstance(value, str) or not value.strip():
            raise ValueError(f"第 {index} 项包含空的物品代码")
        command = value.strip()
        if "\n" in command or "\r" in command:
            raise ValueError(f"第 {index} 项的物品代码不能包含换行，请拆成多条命令")
        if not command.isascii():
            raise ValueError(f"第 {index} 项的物品代码包含非 ASCII 字符：{command!r}")
        commands.append(command)

    if not commands:
        raise ValueError(f"第 {index} 项没有有效的物品代码")
    return tuple(commands)


def load_items(path: Path) -> Dict[str, List[Item]]:
    if not path.is_file():
        raise FileNotFoundError(f"未找到数据文件：{path}")

    with path.open("r", encoding="utf-8-sig") as file:
        data = json.load(file)

    if isinstance(data, dict):
        raw_items = data.get("物品列表")
    else:
        raw_items = data

    if not isinstance(raw_items, list):
        raise ValueError('items.json 顶层必须是对象（包含“物品列表”）或数组')

    grouped: Dict[str, List[Item]] = {}
    for index, raw in enumerate(raw_items, start=1):
        if not isinstance(raw, dict):
            raise ValueError(f"第 {index} 项不是 JSON 对象")

        category = _required_text(raw, "分类", index)
        name = _required_text(raw, "中文名称", index)
        direct_text = _required_text(raw, "是否直接入背包", index)
        if direct_text not in ("是", "否"):
            raise ValueError(f"第 {index} 项的“是否直接入背包”只能是“是”或“否”")

        commands = _parse_commands(raw.get("物品代码"), index)

        description_raw = raw.get("描述", "")
        if description_raw is None:
            description_raw = ""
        if not isinstance(description_raw, str):
            raise ValueError(f"第 {index} 项的“描述”必须是字符串")
        description = description_raw.strip()

        item = Item(
            category=category,
            name=name,
            commands=commands,
            direct_to_inventory=(direct_text == "是"),
            description=description,
        )
        grouped.setdefault(category, []).append(item)

    if not grouped:
        raise ValueError("物品列表为空")
    return grouped


# ---------------------------------------------------------------------------
# 窗口与输入法处理
# ---------------------------------------------------------------------------


def _hwnd_value(hwnd: object) -> int:
    """兼容 ctypes 回调中 HWND 可能是整数或 c_void_p 的情况。"""
    if hwnd is None:
        return 0
    if isinstance(hwnd, int):
        return hwnd
    value = getattr(hwnd, "value", None)
    return int(value) if value else 0


def _get_window_title(hwnd: int) -> str:
    length = user32.GetWindowTextLengthW(hwnd)
    if length <= 0:
        return ""
    buffer = ctypes.create_unicode_buffer(length + 1)
    user32.GetWindowTextW(hwnd, buffer, length + 1)
    return buffer.value.strip()


def _get_window_thread_id(hwnd: int) -> int:
    pid = wintypes.DWORD()
    return int(user32.GetWindowThreadProcessId(hwnd, ctypes.byref(pid)))


def _get_process_exe(pid: int) -> str:
    if not pid:
        return ""
    handle = kernel32.OpenProcess(PROCESS_QUERY_LIMITED_INFORMATION, False, pid)
    if not handle:
        return ""
    try:
        buffer = ctypes.create_unicode_buffer(1024)
        size = wintypes.DWORD(len(buffer))
        if kernel32.QueryFullProcessImageNameW(
            handle, 0, buffer, ctypes.byref(size)
        ):
            return Path(buffer.value).name.lower()
    finally:
        kernel32.CloseHandle(handle)
    return ""


def find_fallout_window() -> Optional[WindowInfo]:
    """按“标题包含 Fallout4”或“进程为 Fallout4.exe”查找游戏窗口。"""
    candidates: List[Tuple[int, int, int, str, str]] = []

    def enum_callback(hwnd: int, _lparam: int) -> bool:
        if not user32.IsWindowVisible(hwnd):
            return True

        title = _get_window_title(hwnd)
        pid = wintypes.DWORD()
        user32.GetWindowThreadProcessId(hwnd, ctypes.byref(pid))
        exe = _get_process_exe(int(pid.value))

        normalized_title = re.sub(r"[\s\-_:.]+", "", title).lower()
        title_match = "fallout4" in normalized_title
        exe_match = exe == "fallout4.exe"
        if not title_match and not exe_match:
            return True
        if not exe_match and exe in BROWSER_EXES:
            return True

        rect = wintypes.RECT()
        area = 0
        if user32.GetWindowRect(hwnd, ctypes.byref(rect)):
            width = max(0, rect.right - rect.left)
            height = max(0, rect.bottom - rect.top)
            area = width * height

        # 进程名匹配的权重远高于标题匹配，避免误选带有 Fallout 4 字样的浏览器窗口。
        score = (1000 if exe_match else 0) + (100 if title_match else 0)
        candidates.append((score, area, _hwnd_value(hwnd), title, exe))
        return True

    callback = EnumWindowsProc(enum_callback)
    user32.EnumWindows(callback, 0)

    if not candidates:
        return None

    candidates.sort(key=lambda row: (row[0], row[1]), reverse=True)
    _score, _area, hwnd, title, exe = candidates[0]
    return WindowInfo(hwnd=hwnd, title=title, exe=exe)


def _ensure_message_queue() -> None:
    """确保当前线程拥有消息队列，AttachThreadInput 才能稳定工作。"""
    message = wintypes.MSG()
    user32.PeekMessageW(ctypes.byref(message), None, 0, 0, 0)


def is_game_foreground(hwnd: int) -> bool:
    foreground = user32.GetForegroundWindow()
    if not foreground:
        return False
    if _hwnd_value(foreground) == hwnd:
        return True
    root = user32.GetAncestor(foreground, GA_ROOT)
    return _hwnd_value(root) == hwnd


def activate_window(hwnd: int) -> bool:
    """把游戏窗口强制切到前台，并等待其稳定。"""
    if user32.IsIconic(hwnd):
        user32.ShowWindow(hwnd, SW_RESTORE)
    else:
        user32.ShowWindow(hwnd, SW_SHOW)

    current_tid = int(kernel32.GetCurrentThreadId())
    target_tid = _get_window_thread_id(hwnd)
    foreground = user32.GetForegroundWindow()
    foreground_tid = _get_window_thread_id(_hwnd_value(foreground)) if foreground else 0

    attached: List[int] = []
    for tid in (foreground_tid, target_tid):
        if tid and tid != current_tid and tid not in attached:
            if user32.AttachThreadInput(current_tid, tid, True):
                attached.append(tid)

    try:
        user32.BringWindowToTop(hwnd)
        user32.SetForegroundWindow(hwnd)
        user32.SetFocus(hwnd)
    finally:
        for tid in reversed(attached):
            user32.AttachThreadInput(current_tid, tid, False)

    time.sleep(FOCUS_SETTLE_DELAY)
    if not is_game_foreground(hwnd):
        # 某些系统上前台锁定更严格，SwitchToThisWindow 作为兜底。
        user32.SwitchToThisWindow(hwnd, True)
        time.sleep(0.3)

    return is_game_foreground(hwnd)


def switch_to_english_input(hwnd: int) -> None:
    """将游戏窗口所属线程切换到英文（美国）键盘布局。"""
    hkl = user32.LoadKeyboardLayoutW(ENGLISH_US_LAYOUT, KLF_ACTIVATE)
    if not hkl:
        error_code = ctypes.get_last_error()
        raise AutomationError(
            f"无法加载英文键盘布局（Win32 错误码：{error_code}）"
        )

    target_tid = _get_window_thread_id(hwnd)
    if not target_tid:
        raise AutomationError("无法获取游戏窗口的线程 ID")

    current_tid = int(kernel32.GetCurrentThreadId())
    attached = False
    if target_tid != current_tid:
        attached = bool(user32.AttachThreadInput(current_tid, target_tid, True))

    try:
        # 附加输入线程后激活英文布局，并同步请求目标窗口切换输入语言。
        user32.ActivateKeyboardLayout(hkl, KLF_ACTIVATE)
        user32.PostMessageW(
            hwnd,
            WM_INPUTLANGCHANGEREQUEST,
            0,
            wintypes.LPARAM(hkl),
        )
        # 同步等待目标窗口处理切换请求；游戏繁忙时最多等待 500ms。
        message_result = ctypes.c_size_t()
        user32.SendMessageTimeoutW(
            hwnd,
            WM_INPUTLANGCHANGEREQUEST,
            0,
            wintypes.LPARAM(hkl),
            SMTO_ABORTIFHUNG,
            500,
            ctypes.byref(message_result),
        )
    finally:
        if attached:
            user32.AttachThreadInput(current_tid, target_tid, False)

    time.sleep(INPUT_SWITCH_DELAY)
    active_layout = user32.GetKeyboardLayout(target_tid)
    language_id = (int(active_layout) & 0x03FF) if active_layout else 0
    if language_id != LANG_ENGLISH:
        raise AutomationError(
            f"输入法切换失败（当前语言 ID：0x{language_id:04X}）。"
            "请手动切换到英文输入法后重试。"
        )


def press_console_key() -> None:
    """发送 ` / ~ 物理键（VK_OEM_3），用于打开或关闭 Fallout 4 控制台。"""
    user32.keybd_event(VK_OEM_3, 0, 0, 0)
    time.sleep(0.03)
    user32.keybd_event(VK_OEM_3, 0, KEYEVENTF_KEYUP, 0)


def type_text(text: str) -> None:
    """逐字输入文本，并处理 PyAutoGUI 不支持的大写字母。"""
    supported_keys = set(pyautogui.KEYBOARD_KEYS)

    for char in text:
        if char in supported_keys:
            pyautogui.press(char)
        elif char.isalpha() and char.lower() in supported_keys:
            # PyAutoGUI 的键盘表只有小写字母，十六进制 ID 中的 A-F 需要 Shift。
            pyautogui.keyDown("shift")
            try:
                pyautogui.press(char.lower())
            finally:
                pyautogui.keyUp("shift")
        else:
            raise AutomationError(f"无法模拟输入字符：{char!r}")

        time.sleep(KEY_INTERVAL)


def validate_commands(commands: List[str]) -> None:
    """发送前一次性校验所有命令，避免执行到一半才因字符无法模拟而中断。"""
    if USE_CLIPBOARD_INPUT:
        return

    supported_keys = set(pyautogui.KEYBOARD_KEYS)
    for line_no, command in enumerate(commands, start=1):
        for char in command:
            if char < " " or char == "\x7f":
                raise AutomationError(
                    f"第 {line_no} 行含有制表符等不可见字符，请删除后重试"
                )
            if char in supported_keys:
                continue
            if char.isalpha() and char.lower() in supported_keys:
                continue
            raise AutomationError(
                f"第 {line_no} 行含有无法模拟输入的字符：{char!r}。"
                "请只使用英文半角字符，例如 player.additem 00171B2B 1"
            )


def _send_enter_input(flags: int) -> None:
    """通过 SendInput 发送一次回车键的按下或抬起事件。"""
    event = INPUT()
    event.type = INPUT_KEYBOARD
    event.ki.wVk = VK_RETURN
    event.ki.wScan = SCANCODE_ENTER
    event.ki.dwFlags = flags
    event.ki.time = 0
    event.ki.dwExtraInfo = 0

    sent = user32.SendInput(1, ctypes.byref(event), ctypes.sizeof(INPUT))
    if sent != 1:
        error_code = ctypes.get_last_error()
        raise AutomationError(
            f"SendInput 发送回车失败（Win32 错误码：{error_code}）"
        )


def send_enter_scan_code(extended: bool = False) -> None:
    """用硬件扫描码发送回车，按下 50ms 后再抬起。

    extended=False：主键盘回车；
    extended=True ：小键盘回车（扫描码相同，但带扩展键标志）。
    """
    flags = KEYEVENTF_SCANCODE
    if extended:
        flags |= KEYEVENTF_EXTENDEDKEY

    _send_enter_input(flags)
    time.sleep(ENTER_HOLD_SECONDS)
    _send_enter_input(flags | KEYEVENTF_KEYUP)


def press_enter() -> None:
    """增强版回车：先发主键盘回车，再补发小键盘回车。

    如果游戏已经接受第一次回车，第二次回车落在空控制台行上通常是无操作；
    如果第一次被游戏忽略，小键盘回车可以作为兜底。
    """
    send_enter_scan_code(extended=False)
    time.sleep(ENTER_FALLBACK_DELAY)
    send_enter_scan_code(extended=True)


def paste_text(text: str) -> None:
    """可选的剪贴板兼容模式：复制命令后模拟 Ctrl+V。"""
    if pyperclip is None:
        raise AutomationError(
            "缺少 pyperclip，无法使用剪贴板粘贴模式。请运行："
            "python -m pip install pyperclip"
        )

    previous = None
    try:
        previous = pyperclip.paste()
    except Exception:
        pass

    try:
        pyperclip.copy(text)
        time.sleep(0.05)
        pyautogui.hotkey("ctrl", "v")
        time.sleep(0.2)
    finally:
        if previous is not None:
            try:
                pyperclip.copy(previous)
            except Exception:
                pass


# ---------------------------------------------------------------------------
# GUI
# ---------------------------------------------------------------------------


class SplashScreen:
    """无边框黑色启动窗口：淡入 → 停留 → 淡出。

    全程使用 Tkinter 的 after() 调度透明度，不调用 time.sleep，
    不阻塞主线程。总时长约 2.3 秒（淡入 0.4s + 停留 1.5s + 淡出 0.4s）。
    """

    WIDTH = 700
    HEIGHT = 690
    FADE_STEP = 0.05
    FADE_INTERVAL_MS = 20
    HOLD_MS = 1500

    def __init__(
        self,
        master: tk.Tk,
        on_finish: Optional[Callable[[], None]] = None,
    ) -> None:
        self.on_finish = on_finish
        self._alpha = 0.0
        self._phase = "fade_in"

        self.window = tk.Toplevel(master)
        self.window.configure(bg="#000000")
        self.window.overrideredirect(True)
        self.window.attributes("-topmost", True)
        self.window.attributes("-alpha", 0.0)

        sw = self.window.winfo_screenwidth()
        sh = self.window.winfo_screenheight()
        scale = UI_BASE_FONT / 11
        width = min(sw - 40, int(self.WIDTH * scale))
        height = min(sh - 40, int(self.HEIGHT * scale))
        x = max(0, (sw - width) // 2)
        y = max(0, (sh - height) // 2)
        self.window.geometry(f"{width}x{height}+{x}+{y}")

        holder = tk.Frame(self.window, bg="#000000")
        holder.place(relx=0.5, rely=0.5, anchor="center")

        tk.Label(
            holder,
            text=ABOUT_TITLE,
            bg="#000000",
            fg="#ffffff",
            font=(UI_FONT_FAMILY, UI_TITLE_FONT - 1, "bold"),
        ).pack(pady=(0, int(14 * scale)))
        tk.Label(
            holder,
            text=ABOUT_DESC,
            bg="#000000",
            fg="#e5e7eb",
            font=(UI_FONT_FAMILY, UI_BASE_FONT),
            wraplength=int(560 * scale),
            justify="center",
        ).pack()

        # 底部居中显示版本号
        tk.Label(
            self.window,
            text="版本：v1.9",
            bg="#000000",
            fg="#9ca3af",
            font=(UI_FONT_FAMILY, UI_SMALL_FONT),
        ).place(relx=0.5, rely=1.0, y=-int(44 * scale), anchor="s")

        self.window.after(60, self._tick)

    def _tick(self) -> None:
        try:
            if self._phase == "fade_in":
                self._alpha = min(1.0, self._alpha + self.FADE_STEP)
                self.window.attributes("-alpha", self._alpha)
                if self._alpha >= 1.0:
                    self._phase = "hold"
                    self.window.after(self.HOLD_MS, self._start_fade_out)
                    return
                self.window.after(self.FADE_INTERVAL_MS, self._tick)
            elif self._phase == "hold":
                self._start_fade_out()
            elif self._phase == "fade_out":
                self._alpha = max(0.0, self._alpha - self.FADE_STEP)
                self.window.attributes("-alpha", self._alpha)
                if self._alpha <= 0.0:
                    self._finish()
                    return
                self.window.after(self.FADE_INTERVAL_MS, self._tick)
        except tk.TclError:
            # 窗口已被提前销毁，忽略。
            pass

    def _start_fade_out(self) -> None:
        self._phase = "fade_out"
        self._tick()

    def _finish(self) -> None:
        try:
            self.window.destroy()
        except tk.TclError:
            pass
        if self.on_finish is not None:
            self.on_finish()


class Fallout4CheatApp:
    def __init__(self, root: tk.Tk) -> None:
        self.root = root
        self.root.title(WINDOW_TITLE)
        setup_ui_metrics(self.root)
        self.root.geometry(compute_window_geometry(self.root))
        self.root.minsize(800, 600)
        self.root.resizable(True, True)
        self.root.configure(bg="#f3f4f6")
        self._code_lines = 5

        self.items_by_category: Dict[str, List[Item]] = {}
        self.visible_items: List[Item] = []
        self.category_buttons: Dict[str, tk.Button] = {}
        self.category_var = tk.StringVar()
        self.search_var = tk.StringVar()
        self._search_after_id: Optional[str] = None
        self.busy = False
        self.data_ok = False
        self._about_win: Optional[tk.Toplevel] = None

        # 已勾选的物品，键为 (分类, 中文名称)。跨分类保留，便于跨类别批量发送。
        self.checked: set[Tuple[str, str]] = set()

        self.event_queue: queue.Queue = queue.Queue()

        self._build_style()
        self._build_ui()
        self.root.after(100, self._poll_events)
        # 数据加载延迟到启动动画结束后，由 main() 调用 load_data()。

    # ------------------------------------------------------------------
    # 界面构建
    # ------------------------------------------------------------------

    def _build_style(self) -> None:
        style = ttk.Style(self.root)
        try:
            style.theme_use("clam")
        except tk.TclError:
            pass

        style.configure("TFrame", background="#f3f4f6")
        style.configure(
            "TLabel",
            background="#f3f4f6",
            foreground="#1f2937",
            font=(UI_FONT_FAMILY, UI_BASE_FONT),
        )
        style.configure(
            "Title.TLabel",
            font=(UI_FONT_FAMILY, UI_TITLE_FONT, "bold"),
            foreground="#111827",
        )
        style.configure(
            "Sub.TLabel",
            font=(UI_FONT_FAMILY, UI_SMALL_FONT),
            foreground="#6b7280",
        )
        style.configure(
            "Credit.TLabel",
            font=(UI_FONT_FAMILY, UI_SMALL_FONT),
            foreground="#9ca3af",
        )
        style.configure(
            "Section.TLabel",
            font=(UI_FONT_FAMILY, UI_BASE_FONT, "bold"),
            foreground="#374151",
        )
        style.configure(
            "TLabelframe",
            background="#f3f4f6",
            bordercolor="#d1d5db",
        )
        style.configure(
            "TLabelframe.Label",
            background="#f3f4f6",
            foreground="#374151",
            font=(UI_FONT_FAMILY, UI_BASE_FONT, "bold"),
        )
        style.configure(
            "TCombobox",
            font=(UI_FONT_FAMILY, UI_BASE_FONT),
            padding=4,
        )
        style.configure(
            "TEntry",
            font=(UI_FONT_FAMILY, UI_BASE_FONT),
            padding=4,
        )
        style.configure(
            "TButton",
            font=(UI_FONT_FAMILY, UI_BASE_FONT),
            padding=(UI_PAD, max(4, UI_PAD // 2)),
        )
        style.configure(
            "Treeview",
            font=(UI_FONT_FAMILY, UI_BASE_FONT),
            rowheight=UI_ROW_HEIGHT,
            background="#ffffff",
            fieldbackground="#ffffff",
        )
        style.configure(
            "Treeview.Heading",
            font=(UI_FONT_FAMILY, UI_SMALL_FONT, "bold"),
        )

    def _build_ui(self) -> None:
        main = ttk.Frame(self.root, padding=UI_PAD)
        main.pack(fill="both", expand=True)

        # ---- 顶部：标题 + 署名 + 操作提示 ----
        header = ttk.Frame(main)
        header.pack(fill="x")
        ttk.Label(header, text=APP_TITLE, style="Title.TLabel").pack(anchor="w")
        ttk.Label(header, text=CREDIT_LINE, style="Credit.TLabel").pack(
            anchor="w", pady=(1, 0)
        )
        self._tips_label = ttk.Label(header, text=TIPS_TEXT, style="Sub.TLabel")
        self._tips_label.pack(anchor="w", pady=(4, UI_PAD))
        self._tips_visible = True

        # ---- 主体：左（分类按钮） / 右（物品列表 + 详情） ----
        body = ttk.Frame(main)
        body.pack(fill="both", expand=True)
        # 左右比例 1:3：分类列随窗口缩放，给物品列表和输入框留出更多空间。
        body.grid_columnconfigure(0, weight=1, uniform="split")
        body.grid_columnconfigure(1, weight=3, uniform="split")
        body.grid_rowconfigure(0, weight=1)

        # 左侧：分类按钮（动态生成，可滚动）
        left = ttk.Frame(body)
        left.grid(row=0, column=0, sticky="nsew", padx=(0, UI_PAD))

        ttk.Label(left, text="物品分类", style="Section.TLabel").pack(
            anchor="w", pady=(0, 4)
        )

        cat_canvas = tk.Canvas(
            left, bg="#f3f4f6", highlightthickness=0, width=10
        )
        self._cat_canvas = cat_canvas
        cat_scroll = ttk.Scrollbar(left, orient="vertical", command=cat_canvas.yview)
        self.cat_inner = ttk.Frame(cat_canvas)
        self.cat_inner.bind(
            "<Configure>",
            lambda _e: cat_canvas.configure(scrollregion=cat_canvas.bbox("all")),
        )
        self._cat_window = cat_canvas.create_window(
            (0, 0), window=self.cat_inner, anchor="nw"
        )
        cat_canvas.bind("<Configure>", self._on_cat_canvas_resize)
        cat_canvas.configure(yscrollcommand=cat_scroll.set)
        cat_canvas.pack(side="left", fill="both", expand=True)
        cat_scroll.pack(side="right", fill="y")

        def _cat_scroll(event: tk.Event) -> None:
            cat_canvas.yview_scroll(int(-event.delta / 120), "units")

        cat_canvas.bind("<MouseWheel>", _cat_scroll)
        self.cat_inner.bind("<MouseWheel>", _cat_scroll)

        # 右侧：列表 + 详情
        right = ttk.Frame(body)
        right.grid(row=0, column=1, sticky="nsew")

        right_header = ttk.Frame(right)
        right_header.pack(fill="x", pady=(0, 4))
        self.list_title_label = ttk.Label(
            right_header, text="物品列表", style="Section.TLabel"
        )
        self.list_title_label.pack(side="left")

        # 全局搜索：清空按钮固定在右侧，输入框占据剩余宽度，窗口拉伸时自适应。
        self.search_clear_button = ttk.Button(
            right_header,
            text="清空",
            width=5,
            command=self._clear_search,
        )
        self.search_clear_button.pack(side="right")
        ttk.Label(right_header, text="搜索", style="Sub.TLabel").pack(
            side="left", padx=(UI_PAD, 4)
        )
        self.search_entry = ttk.Entry(right_header, textvariable=self.search_var)
        self.search_entry.pack(side="left", fill="x", expand=True)
        self.search_var.trace_add("write", self._on_search_changed)

        # 勾选工具行：全选 / 全不选 / 全选当前分类
        tools_row = ttk.Frame(right)
        tools_row.pack(fill="x", pady=(4, 6))

        self.check_all_button = ttk.Button(
            tools_row, text="全选", width=7, command=self._check_all
        )
        self.check_all_button.pack(side="left")
        self.uncheck_all_button = ttk.Button(
            tools_row, text="全不选", width=7, command=self._uncheck_all
        )
        self.uncheck_all_button.pack(side="left", padx=(6, 0))
        self.check_category_button = ttk.Button(
            tools_row, text="全选当前分类", command=self._check_current_category
        )
        self.check_category_button.pack(side="left", padx=(6, 0))

        self.count_label = ttk.Label(tools_row, text="", style="Sub.TLabel")
        self.count_label.pack(side="right")

        # 物品列表（带勾选列的表格）
        list_frame = ttk.Frame(right)
        list_frame.pack(fill="both", expand=True)

        self.tree = ttk.Treeview(
            list_frame,
            columns=("check", "name"),
            show="headings",
            selectmode="browse",
            height=8,
        )
        self.tree.heading("check", text="勾选")
        self.tree.heading("name", text="物品名称")
        check_width = int(UI_BASE_FONT * 5)
        self.tree.column(
            "check", width=check_width, minwidth=check_width, anchor="center",
            stretch=False,
        )
        self.tree.column(
            "name",
            width=int(UI_BASE_FONT * 27),
            minwidth=int(UI_BASE_FONT * 14),
            anchor="w",
            stretch=True,
        )
        self.tree.pack(side="left", fill="both", expand=True)

        list_scrollbar = ttk.Scrollbar(
            list_frame,
            orient="vertical",
            command=self.tree.yview,
        )
        list_scrollbar.pack(side="right", fill="y")
        self.tree.configure(yscrollcommand=list_scrollbar.set)
        self.tree.bind("<<TreeviewSelect>>", self._on_select)
        self.tree.bind("<Button-1>", self._on_tree_click)
        self.tree.bind("<Double-Button-1>", self._on_double_click)

        # 物品详情
        detail = ttk.LabelFrame(right, text="物品详情", padding=UI_PAD)
        detail.pack(fill="x", pady=(UI_PAD, 0))

        self.detail_name_var = tk.StringVar(value="请选择一个物品")
        ttk.Label(
            detail,
            textvariable=self.detail_name_var,
            font=(UI_FONT_FAMILY, UI_BASE_FONT + 1, "bold"),
        ).pack(anchor="w")

        self.detail_meta_var = tk.StringVar(value="")
        ttk.Label(
            detail,
            textvariable=self.detail_meta_var,
            style="Sub.TLabel",
        ).pack(anchor="w", pady=(2, 6))

        # 物品专属描述（如扩容操作前提），默认隐藏，仅在数据提供“描述”时显示。
        self.detail_desc_var = tk.StringVar(value="")
        self.detail_desc_label = tk.Label(
            detail,
            textvariable=self.detail_desc_var,
            bg="#f3f4f6",
            fg="#c2410c",
            font=(UI_FONT_FAMILY, UI_SMALL_FONT, "bold"),
            justify="left",
            anchor="w",
            wraplength=int(UI_BASE_FONT * 42),
        )
        self.detail_desc_label.bind(
            "<Configure>",
            lambda e: self.detail_desc_label.configure(
                wraplength=max(200, e.width - 4)
            ),
        )

        code_frame = ttk.Frame(detail)
        self.code_frame = code_frame
        code_frame.pack(fill="x")
        self.code_text = tk.Text(
            code_frame,
            height=5,
            width=30,
            wrap="none",
            font=(UI_MONO_FAMILY, max(10, UI_BASE_FONT)),
            bg="#ffffff",
            fg="#111827",
            insertbackground="#111827",
            relief="flat",
            padx=UI_PAD,
            pady=max(6, UI_PAD - 2),
            spacing1=2,
            spacing3=2,
            highlightthickness=1,
            highlightbackground="#d1d5db",
        )
        self.code_text.pack(side="left", fill="x", expand=True)

        code_scrollbar = ttk.Scrollbar(
            code_frame,
            orient="vertical",
            command=self.code_text.yview,
        )
        code_scrollbar.pack(side="right", fill="y")
        self.code_text.configure(yscrollcommand=code_scrollbar.set)

        # 编辑提示放在输入框正下方，浅灰小字，只增加很小的高度。
        self.code_hint_label = ttk.Label(
            detail,
            text="提示：此框内容可自由编辑修改（支持修改数量或直接粘贴自定义代码发送）。",
            style="Sub.TLabel",
            justify="left",
            wraplength=int(UI_BASE_FONT * 50),
        )
        self.code_hint_label.pack(anchor="w", fill="x", pady=(4, 0))
        self.code_hint_label.bind(
            "<Configure>",
            lambda e: self.code_hint_label.configure(
                wraplength=max(200, e.width - 4)
            ),
        )

        # 让详情/指令编辑框优先占住底部空间，空间不足时优先压缩上方列表，
        # 保证编辑框始终能完整显示多行指令。
        list_frame.pack_forget()
        detail.pack_forget()
        detail.pack(side="bottom", fill="x", pady=(UI_PAD, 0))
        list_frame.pack(fill="both", expand=True)

        # 操作区
        action_row = ttk.Frame(main)
        action_row.pack(fill="x", pady=(UI_PAD + 2, UI_PAD - 2))

        self.summon_button = tk.Button(
            action_row,
            text="一键召唤",
            command=self._on_summon,
            bg="#2e7d32",
            fg="#ffffff",
            activebackground="#1b5e20",
            activeforeground="#ffffff",
            disabledforeground="#d1d5db",
            relief="flat",
            bd=0,
            padx=int(UI_PAD * 2.8),
            pady=UI_PAD,
            font=(UI_FONT_FAMILY, UI_BASE_FONT, "bold"),
            cursor="hand2",
        )
        self.summon_button.pack(side="left")
        self.summon_button.configure(state="disabled")

        ttk.Label(
            action_row,
            text="勾选多项后点一键召唤即可批量发送",
            style="Sub.TLabel",
        ).pack(side="left", padx=(int(UI_PAD * 1.6), 0))

        # 底部状态栏 + 关于按钮
        status_row = ttk.Frame(main)
        status_row.pack(fill="x", pady=(2, 0))

        self.about_button = tk.Button(
            status_row,
            text="关于",
            command=self._show_about,
            bg="#ffffff",
            fg="#374151",
            activebackground="#e5e7eb",
            activeforeground="#111827",
            relief="flat",
            bd=1,
            padx=UI_PAD + 4,
            pady=max(4, UI_PAD // 2),
            font=(UI_FONT_FAMILY, UI_SMALL_FONT),
            cursor="hand2",
        )
        self.about_button.pack(side="right")

        self.status_var = tk.StringVar(value="正在加载物品数据...")
        self.status_label = tk.Label(
            status_row,
            textvariable=self.status_var,
            anchor="w",
            justify="left",
            bg="#ffffff",
            fg="#374151",
            relief="solid",
            bd=1,
            padx=UI_PAD + 2,
            pady=max(6, UI_PAD - 2),
            wraplength=int(UI_BASE_FONT * 47),
            height=2,
            font=(UI_FONT_FAMILY, UI_SMALL_FONT),
        )
        self.status_label.pack(side="left", fill="x", expand=True, padx=(0, UI_PAD))

        # 重新安排底部区域的 pack 顺序：先占住底部空间，再让主体填充剩余区域，
        # 确保「一键召唤」和状态栏在任何窗口高度下都不会被列表挤掉。
        body.pack_forget()
        action_row.pack_forget()
        status_row.pack_forget()
        status_row.pack(side="bottom", fill="x", pady=(2, 0))
        action_row.pack(side="bottom", fill="x", pady=(UI_PAD + 2, UI_PAD - 2))
        body.pack(fill="both", expand=True)

        # 窗口拉伸时同步调整指令框行数，让代码框随窗口一起放大。
        self.root.bind("<Configure>", self._on_root_resize, add="+")
        self.status_label.bind("<Configure>", self._on_status_resize, add="+")

    def _on_cat_canvas_resize(self, event: tk.Event) -> None:
        """分类画布随左列宽度自适应，避免拉宽窗口后留下空白。"""
        self._cat_canvas.itemconfigure(
            self._cat_window, width=max(60, event.width)
        )

    def _on_root_resize(self, event: tk.Event) -> None:
        """窗口高度变化时调整指令框行数，并在矮窗口下隐藏提示行。"""
        if event.widget is not self.root:
            return

        # 至少保留 3 行指令（满足 3~4 行的可读性要求），窗口越高显示越多。
        lines = max(3, min(10, int(event.height / 170)))
        if lines != self._code_lines:
            self._code_lines = lines
            try:
                self.code_text.configure(height=lines)
            except (AttributeError, tk.TclError):
                pass

        # 窗口被压得很矮时优先保证列表与按钮可见，提示行先让位。
        compact = event.height < 680
        if compact and self._tips_visible:
            self._tips_label.pack_forget()
            self._tips_visible = False
            self.status_label.configure(height=1)
        elif not compact and not self._tips_visible:
            self._tips_label.pack(anchor="w", pady=(4, UI_PAD))
            self._tips_visible = True
            self.status_label.configure(height=2)

    def _on_status_resize(self, event: tk.Event) -> None:
        self.status_label.configure(wraplength=max(200, event.width - 24))

    # ------------------------------------------------------------------
    # 数据加载与列表刷新
    # ------------------------------------------------------------------

    def load_data(self) -> None:
        """供外部在启动动画结束后触发数据加载。"""
        self._load_data()

    def _load_data(self) -> None:
        try:
            self.items_by_category = load_items(ITEMS_FILE)
        except Exception as exc:
            self.data_ok = False
            self._set_status(f"数据加载失败：{exc}", "error")
            self._update_action_buttons()
            messagebox.showerror(
                APP_TITLE,
                f"无法加载 items.json：\n{exc}",
                parent=self.root,
            )
            return

        categories = list(self.items_by_category.keys())
        self.data_ok = True
        self._update_action_buttons()

        self._build_category_buttons(categories)
        total = sum(len(items) for items in self.items_by_category.values())
        self._set_status(
            f"准备就绪：已加载 {total} 个物品，共 {len(categories)} 个分类。",
            "info",
        )

    def _refresh_list(self) -> None:
        for iid in self.tree.get_children():
            self.tree.delete(iid)

        keyword = self.search_var.get().strip()
        if keyword:
            needle = keyword.casefold()
            self.visible_items = [
                item
                for items in self.items_by_category.values()
                for item in items
                if needle in item.name.casefold()
            ]
            self.list_title_label.configure(text="搜索结果")
            self.count_label.configure(text=f"全局 {len(self.visible_items)} 项")
        else:
            category = self.category_var.get()
            self.visible_items = list(self.items_by_category.get(category, []))
            self.list_title_label.configure(text="物品列表")
            self.count_label.configure(text=f"{len(self.visible_items)} 项")

        for index, item in enumerate(self.visible_items):
            self.tree.insert(
                "",
                "end",
                iid=str(index),
                values=(self._mark_for(item), item.name),
            )

        if self.visible_items:
            self.tree.selection_set("0")
            self.tree.focus("0")
            self._update_detail()
        else:
            self._clear_detail()

        self._update_action_buttons()

    # ------------------------------------------------------------------
    # 全局搜索
    # ------------------------------------------------------------------

    def _on_search_changed(self, *_args) -> None:
        """输入变化后延迟 200ms 再刷新，避免逐字输入时频繁重绘。"""
        self._cancel_search_timer()
        self._search_after_id = self.root.after(200, self._apply_search)

    def _apply_search(self) -> None:
        self._search_after_id = None
        self._refresh_list()

    def _cancel_search_timer(self) -> None:
        if self._search_after_id is not None:
            try:
                self.root.after_cancel(self._search_after_id)
            except tk.TclError:
                pass
            self._search_after_id = None

    def _discard_search(self) -> None:
        """清空搜索词且不触发列表刷新，供切换分类时复用。"""
        self._cancel_search_timer()
        if self.search_var.get():
            self.search_var.set("")
        self._cancel_search_timer()

    def _clear_search(self) -> None:
        self._discard_search()
        self._refresh_list()

    def _clear_detail(self) -> None:
        self.detail_name_var.set("请选择一个物品")
        self.detail_meta_var.set("")
        self.detail_desc_var.set("")
        self.detail_desc_label.pack_forget()
        self._set_code_text("")

    def _set_code_text(self, text: str) -> None:
        # 文本框始终可编辑，直接覆盖内容即可（切换分类/物品时不弹确认）。
        self.code_text.delete("1.0", "end")
        self.code_text.insert("1.0", text)

    def _get_selected_item(self) -> Optional[Item]:
        selection = self.tree.selection()
        if not selection:
            return None
        try:
            index = int(selection[0])
        except ValueError:
            return None
        if 0 <= index < len(self.visible_items):
            return self.visible_items[index]
        return None

    # ------------------------------------------------------------------
    # 勾选状态
    # ------------------------------------------------------------------

    @staticmethod
    def _item_key(item: Item) -> Tuple[str, str]:
        return (item.category, item.name)

    def _mark_for(self, item: Item) -> str:
        return "[√]" if self._item_key(item) in self.checked else "[ ]"

    def _item_by_iid(self, iid: str) -> Optional[Item]:
        try:
            index = int(iid)
        except ValueError:
            return None
        if 0 <= index < len(self.visible_items):
            return self.visible_items[index]
        return None

    def _refresh_marks(self) -> None:
        for iid in self.tree.get_children():
            item = self._item_by_iid(iid)
            if item is not None:
                self.tree.item(iid, values=(self._mark_for(item), item.name))

    def _toggle_item(self, item: Item) -> None:
        key = self._item_key(item)
        if key in self.checked:
            self.checked.discard(key)
        else:
            self.checked.add(key)

    def _on_tree_click(self, event: tk.Event) -> None:
        """点击「勾选」列时切换该项的勾选状态。"""
        if self.busy:
            return
        if self.tree.identify_region(event.x, event.y) != "cell":
            return
        if self.tree.identify_column(event.x) != "#1":
            return

        iid = self.tree.identify_row(event.y)
        item = self._item_by_iid(iid) if iid else None
        if item is None:
            return

        self._toggle_item(item)
        self.tree.item(iid, values=(self._mark_for(item), item.name))
        self._update_action_buttons()

    def _check_all(self) -> None:
        if self.busy:
            return
        for items in self.items_by_category.values():
            for item in items:
                self.checked.add(self._item_key(item))
        self._refresh_marks()
        self._update_action_buttons()

    def _uncheck_all(self) -> None:
        if self.busy:
            return
        self.checked.clear()
        self._refresh_marks()
        self._update_action_buttons()

    def _check_current_category(self) -> None:
        if self.busy:
            return
        # 搜索状态下勾选当前搜索结果，普通状态下即当前分类的全部物品。
        for item in self.visible_items:
            self.checked.add(self._item_key(item))
        self._refresh_marks()
        self._update_action_buttons()

    def _checked_items(self) -> List[Item]:
        """按分类顺序返回所有被勾选的物品。"""
        result: List[Item] = []
        for items in self.items_by_category.values():
            for item in items:
                if self._item_key(item) in self.checked:
                    result.append(item)
        return result

    def _update_action_buttons(self) -> None:
        if not self.data_ok or self.busy:
            self.summon_button.configure(state="disabled")
            return
        self.summon_button.configure(state="normal")

    def _get_editor_commands(self) -> List[str]:
        """读取“物品详情”文本框【当前】内容，按行拆成命令列表。

        玩家可能已经在框里修改过数量或新增/删除行，因此执行时一律以
        文本框里的实时内容为准，而不是 JSON 里的原始代码。空行忽略。
        """
        raw = self.code_text.get("1.0", "end-1c")
        commands: List[str] = []
        for line in raw.splitlines():
            command = line.strip()
            if command:
                commands.append(command)
        return commands

    def _update_detail(self) -> None:
        item = self._get_selected_item()
        if item is None:
            self._clear_detail()
            return

        self.detail_name_var.set(item.name)
        self.detail_meta_var.set(
            f"{item.category} · {item.mode_label} · 共 {len(item.commands)} 条命令"
        )

        # 专属描述（例如扩容前的操作警告）用醒目的橙色加粗显示。
        if item.description:
            self.detail_desc_var.set(item.description)
            if self.detail_desc_label.winfo_manager() != "pack":
                self.detail_desc_label.pack(
                    anchor="w", fill="x", pady=(0, 6), before=self.code_frame
                )
        else:
            self.detail_desc_var.set("")
            self.detail_desc_label.pack_forget()

        self._set_code_text("\n".join(item.commands))

    # ------------------------------------------------------------------
    # 界面事件
    # ------------------------------------------------------------------

    @staticmethod
    def _cat_button_style(active: bool) -> dict:
        if active:
            return {
                "bg": "#2e7d32",
                "fg": "#ffffff",
                "activebackground": "#1b5e20",
                "activeforeground": "#ffffff",
            }
        return {
            "bg": "#ffffff",
            "fg": "#111827",
            "activebackground": "#e5e7eb",
            "activeforeground": "#111827",
        }

    def _build_category_buttons(self, categories: List[str]) -> None:
        for child in self.cat_inner.winfo_children():
            child.destroy()
        self.category_buttons.clear()

        for category in categories:
            button = tk.Button(
                self.cat_inner,
                text=category,
                anchor="w",
                relief="flat",
                bd=0,
                padx=UI_PAD,
                pady=max(4, UI_PAD // 2),
                font=(UI_FONT_FAMILY, UI_BASE_FONT),
                cursor="hand2",
                command=lambda c=category: self._select_category(c),
            )
            button.configure(**self._cat_button_style(active=False))
            button.pack(fill="x", pady=1)
            button.bind("<MouseWheel>", self._on_cat_mousewheel)
            self.category_buttons[category] = button

        if categories:
            self._select_category(categories[0])

    def _on_cat_mousewheel(self, event: tk.Event) -> None:
        self._cat_canvas.yview_scroll(int(-event.delta / 120), "units")

    def _select_category(self, category: str) -> None:
        # 点击分类时退出全局搜索，回到该分类的完整列表。
        self._discard_search()
        self.category_var.set(category)
        for name, button in self.category_buttons.items():
            button.configure(**self._cat_button_style(active=(name == category)))
        self._refresh_list()

    def _show_about(self) -> None:
        if self._about_win is not None and self._about_win.winfo_exists():
            self._about_win.lift()
            self._about_win.focus_force()
            return

        win = tk.Toplevel(self.root)
        self._about_win = win
        win.title("关于")
        win.configure(bg="#ffffff")
        win.resizable(False, False)
        win.transient(self.root)

        scale = UI_BASE_FONT / 11
        width = min(self.root.winfo_screenwidth() - 80, int(520 * scale))
        height = min(self.root.winfo_screenheight() - 80, int(230 * scale))
        self.root.update_idletasks()
        root_x = self.root.winfo_x()
        root_y = self.root.winfo_y()
        root_w = max(self.root.winfo_width(), width)
        root_h = max(self.root.winfo_height(), height)
        x = root_x + (root_w - width) // 2
        y = root_y + (root_h - height) // 2
        win.geometry(f"{width}x{height}+{max(0, x)}+{max(0, y)}")

        tk.Label(
            win,
            text=ABOUT_TITLE,
            bg="#ffffff",
            fg="#111827",
            font=(UI_FONT_FAMILY, UI_TITLE_FONT - 2, "bold"),
        ).pack(pady=(int(30 * scale), 8), padx=24)
        tk.Label(
            win,
            text=ABOUT_DESC,
            bg="#ffffff",
            fg="#374151",
            font=(UI_FONT_FAMILY, UI_BASE_FONT),
            wraplength=int(460 * scale),
            justify="center",
        ).pack(padx=24)
        tk.Button(
            win,
            text="知道了",
            command=win.destroy,
            bg="#2e7d32",
            fg="#ffffff",
            activebackground="#1b5e20",
            activeforeground="#ffffff",
            relief="flat",
            bd=0,
            padx=int(22 * scale),
            pady=int(6 * scale),
            font=(UI_FONT_FAMILY, UI_BASE_FONT, "bold"),
            cursor="hand2",
        ).pack(pady=int(16 * scale))

        win.grab_set()
        win.focus_force()

    def _on_select(self, _event: tk.Event) -> None:
        self._update_detail()

    def _on_double_click(self, event: tk.Event) -> None:
        # 双击「勾选」列只用于勾选，不触发发送。
        if self.tree.identify_column(event.x) == "#1":
            return

        iid = self.tree.identify_row(event.y)
        item = self._item_by_iid(iid) if iid else None
        if item is None:
            return

        # 只有切换到【不同】物品时才重载文本框；双击同一个物品时保留
        # 玩家已经在文本框里改过的内容。
        current = self.tree.selection()
        changed = (not current) or (current[0] != iid)

        self.tree.selection_set(iid)
        self.tree.focus(iid)
        if changed:
            self._update_detail()
        self._on_summon()

    def _on_summon(self) -> None:
        if self.busy:
            return
        if not self.data_ok:
            self._set_status("物品数据未加载成功，无法发送。", "error")
            return

        # 勾选了多项时自动走批量发送；未勾选或只勾选 1 项时保持单发逻辑。
        checked = self._checked_items()
        if len(checked) > 1:
            self._start_batch(checked)
            return

        item = self._get_selected_item()
        if item is None:
            self._set_status("请先在列表中选择一个物品。", "warning")
            return

        # 以文本框里【当前】内容为准（玩家可能已修改数量或增删行）。
        commands = self._get_editor_commands()
        if not commands:
            self._set_status("物品详情中没有可执行的命令，请输入代码后再试。", "warning")
            return

        try:
            validate_commands(commands)
        except AutomationError as exc:
            self._set_status(f"代码校验未通过：{exc}", "error")
            return

        self.busy = True
        self._update_action_buttons()
        self._set_status("正在查找《辐射4》窗口...", "info")
        self.root.update_idletasks()

        try:
            window = self._acquire_game_window()
        except Exception as exc:
            self.busy = False
            self._update_action_buttons()
            self._set_status(f"发送失败：{exc}", "error")
            return

        self._set_status(f"正在准备发送：{item.name}", "info")
        worker = threading.Thread(
            target=self._send_worker,
            args=(item, commands, window),
            daemon=True,
        )
        worker.start()

    def _acquire_game_window(self) -> WindowInfo:
        """查找游戏窗口并切到前台，失败时抛出 AutomationError。"""
        window = find_fallout_window()
        if window is None:
            raise AutomationError(
                "未找到《辐射4》窗口。请确认游戏已启动，"
                "并使用无边框窗口模式。"
            )

        window_name = window.title or window.exe or "Fallout 4"
        self._set_status(
            f"已找到窗口「{window_name}」，正在切换焦点...",
            "info",
        )
        self.root.update_idletasks()

        if not activate_window(window.hwnd):
            raise AutomationError(
                "无法将《辐射4》切换到前台。"
                "请先手动点击一次游戏窗口，然后重试。"
            )
        return window

    def _start_batch(self, items: List[Item]) -> None:
        total = len(items)
        self.busy = True
        self._update_action_buttons()
        self._set_status(f"正在查找《辐射4》窗口...（待发送 {total} 项）", "info")
        self.root.update_idletasks()

        try:
            window = self._acquire_game_window()
        except Exception as exc:
            self.busy = False
            self._update_action_buttons()
            self._set_status(f"发送失败：{exc}", "error")
            return

        self._set_status(f"准备批量发送 {total} 项...", "info")
        worker = threading.Thread(
            target=self._batch_worker,
            args=(items, window),
            daemon=True,
        )
        worker.start()

    # ------------------------------------------------------------------
    # 后台发送线程
    # ------------------------------------------------------------------

    def _post_event(self, kind: str, message: Optional[str] = None) -> None:
        self.event_queue.put((kind, message))

    def _batch_worker(self, items: List[Item], window: WindowInfo) -> None:
        """依次发送所有勾选的物品，每条指令后留出间隔避免吞指令。"""
        console_opened = False
        success = 0
        total = len(items)

        try:
            _ensure_message_queue()

            self._post_event("info", "正在切换到英文输入法...")
            switch_to_english_input(window.hwnd)
            time.sleep(0.15)

            if not is_game_foreground(window.hwnd):
                raise AutomationError("游戏窗口失去了焦点，已中止批量发送。")

            press_console_key()
            console_opened = True
            time.sleep(CONSOLE_OPEN_DELAY)

            for index, item in enumerate(items, start=1):
                if not is_game_foreground(window.hwnd):
                    raise AutomationError("批量发送过程中游戏窗口失去焦点，已中止。")

                self._post_event(
                    "info",
                    f"正在发送：{item.name} ({index}/{total})...",
                )

                for command in item.commands:
                    if not is_game_foreground(window.hwnd):
                        raise AutomationError(
                            "批量发送过程中游戏窗口失去焦点，已中止。"
                        )

                    if USE_CLIPBOARD_INPUT:
                        paste_text(command)
                    else:
                        type_text(command)

                    # 辐射4 引擎接收过快会吞指令，必须保留这段间隔。
                    time.sleep(BATCH_COMMAND_DELAY)
                    press_enter()
                    time.sleep(BATCH_COMMAND_DELAY)

                success += 1

            time.sleep(CONSOLE_CLOSE_DELAY)
            press_console_key()
            console_opened = False
            time.sleep(0.2)

            self._post_event(
                "success",
                "执行完成",
            )
        except Exception as exc:
            self._post_event(
                "error",
                f"批量发送中止（已成功 {success}/{total} 项）：{exc}",
            )

            if console_opened and is_game_foreground(window.hwnd):
                try:
                    press_console_key()
                except Exception:
                    pass
        finally:
            self._post_event("done")

    def _send_worker(
        self, item: Item, commands: List[str], window: WindowInfo
    ) -> None:
        console_opened = False

        try:
            _ensure_message_queue()

            self._post_event("info", "正在切换到英文输入法...")
            switch_to_english_input(window.hwnd)
            time.sleep(0.15)

            if not is_game_foreground(window.hwnd):
                raise AutomationError("游戏窗口失去了焦点，已中止发送。")

            self._post_event(
                "info",
                f"正在发送代码：{item.name}（共 {len(commands)} 条命令）",
            )

            # 使用无 Shift 的波浪号物理键。Fallout 4 的控制台绑定的是该
            # 物理键，而不是字符“~”。
            press_console_key()
            console_opened = True
            time.sleep(CONSOLE_OPEN_DELAY)

            for index, command in enumerate(commands, start=1):
                if not is_game_foreground(window.hwnd):
                    raise AutomationError("发送过程中游戏窗口失去焦点，已中止。")

                if USE_CLIPBOARD_INPUT:
                    paste_text(command)
                else:
                    type_text(command)

                time.sleep(COMMAND_SETTLE_DELAY)
                press_enter()
                time.sleep(ENTER_SETTLE_DELAY)

                if len(commands) > 1:
                    self._post_event(
                        "info",
                        f"正在发送代码：{item.name} "
                        f"（{index}/{len(commands)}）",
                    )

            time.sleep(CONSOLE_CLOSE_DELAY)
            press_console_key()
            console_opened = False
            time.sleep(0.2)

            self._post_event(
                "success",
                f"发送成功：{item.name}（共 {len(commands)} 条命令）",
            )
        except Exception as exc:
            self._post_event("error", f"发送失败：{exc}")

            # 如果控制台已经打开但仍然处于游戏前台，尽量把它关掉，
            # 避免玩家回到游戏时被控制台挡住。
            if console_opened and is_game_foreground(window.hwnd):
                try:
                    press_console_key()
                except Exception:
                    pass
        finally:
            self._post_event("done")

    # ------------------------------------------------------------------
    # 状态栏事件循环
    # ------------------------------------------------------------------

    def _poll_events(self) -> None:
        try:
            while True:
                kind, message = self.event_queue.get_nowait()
                if kind == "done":
                    self.busy = False
                    self._update_action_buttons()
                elif message:
                    self._set_status(message, kind)
        except queue.Empty:
            pass
        finally:
            self.root.after(100, self._poll_events)

    def _set_status(self, message: str, kind: str = "info") -> None:
        colors = {
            "info": "#374151",
            "success": "#166534",
            "warning": "#b45309",
            "error": "#b91c1c",
        }
        self.status_var.set(message)
        self.status_label.configure(fg=colors.get(kind, colors["info"]))


# ---------------------------------------------------------------------------
# 程序入口
# ---------------------------------------------------------------------------


def main() -> None:
    # 关闭 PyAutoGUI 的“鼠标移动到屏幕角落即中断”功能；
    # 本工具不使用鼠标，且该功能会在鼠标恰好位于角落时导致发送失败。
    pyautogui.FAILSAFE = False
    pyautogui.PAUSE = 0.03

    root = tk.Tk()
    root.withdraw()  # 启动动画期间先隐藏主界面
    app = Fallout4CheatApp(root)

    def show_main() -> None:
        app.load_data()
        root.deiconify()
        root.lift()
        root.focus_force()

    SplashScreen(root, on_finish=show_main)
    root.mainloop()
    del app


if __name__ == "__main__":
    main()
