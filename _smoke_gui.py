import traceback
import tkinter as tk
import main

result = {
    'finished': False,
    'data_ok': False,
    'n_cats': 0,
    'first_cat': None,
    'error': None,
}

root = tk.Tk()
root.withdraw()
try:
    app = main.Fallout4CheatApp(root)
except Exception:
    result['error'] = traceback.format_exc()
    result['finished'] = True
    root.destroy()
else:
    def show_main():
        try:
            app.load_data()
            result['data_ok'] = app.data_ok
            result['n_cats'] = len(app.category_buttons)
            cats = list(app.category_buttons.keys())
            result['first_cat'] = cats[0] if cats else None
        except Exception:
            result['error'] = traceback.format_exc()
        finally:
            result['finished'] = True
            root.after(150, root.destroy)

    main.SplashScreen(root, on_finish=show_main)
    root.after(6000, root.destroy)
    root.mainloop()

print('RESULT:', result)
assert result['finished'], 'animation on_finish did not fire'
assert result['error'] is None, result['error']
assert result['data_ok'], 'data_ok is False'
assert result['n_cats'] >= 10, 'too few categories: %d' % result['n_cats']
print('SMOKE_OK categories=%d first=%s' % (result['n_cats'], result['first_cat']))
