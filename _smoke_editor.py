import threading as _t
import tkinter as tk
import main
from main import WindowInfo

root = tk.Tk()
root.withdraw()
app = main.Fallout4CheatApp(root)
app.load_data()

# 1. 文本框必须可编辑
assert str(app.code_text.cget('state')) == 'normal', 'code_text is not editable'

# 2. 多行拆分 + 忽略空行 + 去首尾空白
app._set_code_text('player.additem 0000000F 1000\n\n  player.additem 0000000A 5 \n')
cmds = app._get_editor_commands()
assert cmds == ['player.additem 0000000F 1000', 'player.additem 0000000A 5'], cmds

# 选中第一个分类，载入第一个物品
cats = list(app.items_by_category)
app._select_category(cats[0])

# 3. 玩家修改文本框后，_on_summon 必须把【修改后的内容】传给 worker
edited = 'player.additem 0000000F 999999'
app.code_text.delete('1.0', 'end')
app.code_text.insert('1.0', edited)
assert app._get_editor_commands() == [edited]

captured = {}
done = _t.Event()
def fake_worker(item, commands, window):
    captured['item'] = item.name
    captured['commands'] = list(commands)
    app.busy = False
    done.set()
app._send_worker = fake_worker
main.find_fallout_window = lambda: WindowInfo(hwnd=12345, title='Fallout 4', exe='fallout4.exe')
main.activate_window = lambda hwnd: True
app._on_summon()
assert done.wait(2.0), 'worker did not run in time'
assert captured.get('commands') == [edited], captured
assert not app.busy, 'busy should be reset by worker'

# 4. 文本框清空时，_on_summon 应提前返回、不启动 worker
app.code_text.delete('1.0', 'end')
app.busy = False
called = {'v': False}
def fake_worker2(item, commands, window):
    called['v'] = True
app._send_worker = fake_worker2
app._on_summon()
assert not called['v'], 'worker must not run when commands empty'
assert not app.busy
assert '没有可执行的命令' in app.status_var.get(), app.status_var.get()

# 5. 双击同一个物品：保留玩家修改；双击不同物品：重载
app._select_category(cats[0])
app.code_text.delete('1.0', 'end')
app.code_text.insert('1.0', 'MY_EDIT')
app.listbox.selection_clear(0, 'end')
app.listbox.selection_set(0)
app._on_summon = lambda: None  # 隔离：只验证文本框是否被重载

class FakeEvent:
    def __init__(self, y):
        self.y = y

# 同物品（index 0）
app.listbox.nearest = lambda y: 0
app._on_double_click(FakeEvent(0))
assert app.code_text.get('1.0', 'end-1c') == 'MY_EDIT', 'edit lost on same-item double-click'

# 不同物品（index 1）
app.listbox.nearest = lambda y: 1
app._on_double_click(FakeEvent(0))
reloaded = app.code_text.get('1.0', 'end-1c')
assert reloaded != 'MY_EDIT', 'should reload on different-item double-click'
assert reloaded.strip(), 'reloaded content should not be empty'

print('ALL_OK')
root.destroy()
