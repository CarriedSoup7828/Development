"""Offline desktop UI. No browser, web server, network requests or recent-file list."""
from pathlib import Path
from threading import Thread
from queue import Queue, Empty
import tkinter as tk
from tkinter import ttk, filedialog, messagebox
from PIL import ImageTk
from layout import ROLES, Cell, read_document
from generate import generate, new_key, bundle


class Generator:
    def __init__(self, window):
        self.window = window
        window.title('TestGenerator  ·  Локальная замена данных')
        window.geometry('1240x870')
        window.minsize(940, 620)
        window.configure(bg='#f2f5fb')
        self.layouts, self.originals, self.history, self.checked = [], [], [], set()
        self.key = new_key()
        self.index = 0
        self.events = Queue()
        self.busy = False
        self.zoom = 1
        self.scan = tk.BooleanVar()
        self.whole = tk.BooleanVar()
        self.ocr = tk.BooleanVar()
        self.verified = tk.BooleanVar()
        self.status = tk.StringVar(value='Откройте PDF, PNG, JPG, TIFF или WebP. Файлы обрабатываются только на этом компьютере.')
        self.counter = tk.StringVar(value='Нет документа')
        style = ttk.Style()
        style.theme_use('clam')
        style.configure('.', font=('Segoe UI', 10), background='#f2f5fb', foreground='#1a304c')
        style.configure('TButton', padding=(10, 6), background='white')
        style.configure('Accent.TButton', background='#2456dc', foreground='white')
        style.map('Accent.TButton', background=[('disabled', '#8290a8'), ('active', '#1744ac')])
        bar = self.bar()
        self.open = ttk.Button(bar, text='Открыть документ', style='Accent.TButton', command=self.choose)
        self.open.pack(side='left')
        ttk.Checkbutton(bar, text='OCR для всех страниц PDF', variable=self.ocr).pack(side='left', padx=12)
        ttk.Label(bar, text='←   Оригинал остаётся в памяти. В пакет попадает только новая отрисовка.').pack(side='left')
        tools = self.bar()
        ttk.Label(tools, text='Назначить поле').pack(side='left')
        self.kind = ttk.Combobox(tools, width=23, values=list(ROLES.values()), state='readonly')
        self.kind.current(0)
        self.kind.pack(side='left', padx=8)
        ttk.Button(tools, text='Отменить правку', command=self.undo).pack(side='left')
        ttk.Checkbutton(tools, text='Имитация скана', variable=self.scan, command=self.invalidate).pack(side='left', padx=14)
        ttk.Button(tools, text='Другие значения', command=self.reroll).pack(side='left')
        for label, delta in [(' + ', .5), (' − ', -.5)]:
            ttk.Button(tools, text=label, width=3, command=lambda d=delta:self.resize(d)).pack(side='right')
        ttk.Label(tools, text='Масштаб ').pack(side='right')
        ttk.Label(window, text='Слева выберите поле щелчком или обведите область мышью. Справа проверьте результат. Зелёным отмечены товары.').pack(pady=5)
        labels = self.bar()
        for text in ('ОРИГИНАЛ  ·  только локальный просмотр', 'УЧЕБНАЯ КОПИЯ  ·  вымышленные данные'):
            ttk.Label(labels, text=text, anchor='center', font=('Segoe UI',10,'bold')).pack(side='left', expand=True, fill='x')
        nav = self.bar('bottom')
        ttk.Button(nav, text='←', width=3, command=lambda:self.turn(-1)).pack(side='left')
        ttk.Label(nav, textvariable=self.counter, padding=(8,0)).pack(side='left')
        ttk.Button(nav, text='→', width=3, command=lambda:self.turn(1)).pack(side='left')
        ttk.Checkbutton(nav, text='Страница проверена', variable=self.verified, command=self.toggle_check).pack(side='left', padx=16)
        ttk.Checkbutton(nav, text='Одна карточка на документ', variable=self.whole,
                        command=self.show).pack(side='left')
        self.save = ttk.Button(nav, text='Сохранить ZIP для сайта', command=self.export, style='Accent.TButton', state='disabled')
        self.save.pack(side='right')
        ttk.Label(window, textvariable=self.status, foreground='#1747ae', wraplength=920).pack(side='bottom', pady=5)
        view = ttk.Frame(window)
        view.pack(fill='both', expand=True, padx=14)
        self.canvases = []
        self.photos = []
        for i in range(2):
            box = ttk.Frame(view)
            box.grid(column=i, row=0, sticky='nsew', padx=3)
            view.columnconfigure(i, weight=1, uniform='views')
            canvas = tk.Canvas(box, background='#dfe6ef', highlightthickness=0)
            h = ttk.Scrollbar(box, orient='horizontal', command=canvas.xview)
            v = ttk.Scrollbar(box, orient='vertical', command=canvas.yview)
            canvas.configure(xscrollcommand=h.set, yscrollcommand=v.set)
            v.pack(side='right', fill='y')
            h.pack(side='bottom', fill='x')
            canvas.pack(fill='both', expand=True)
            canvas.bind('<MouseWheel>', self.wheel)
            self.canvases.append(canvas)
        view.rowconfigure(0, weight=1)
        self.left = self.canvases[0]
        self.left.configure(cursor='crosshair')
        self.left.bind('<ButtonPress-1>', self.start)
        self.left.bind('<B1-Motion>', self.drag)
        self.left.bind('<ButtonRelease-1>', self.edit)
        self.timer = None
        self.left.bind('<Configure>', self.defer)

    def bar(self, side='top'):
        frame = ttk.Frame(self.window)
        frame.pack(fill='x', padx=18, pady=7, side=side)
        return frame

    def defer(self, _event):
        if self.timer:
            self.window.after_cancel(self.timer)
        self.timer = self.window.after(200, self.show)

    def choose(self):
        path = filedialog.askopenfilename(filetypes=[('Документы','*.pdf *.png *.jpg *.jpeg *.tif *.tiff *.bmp *.webp')])
        if not path:
            return
        self.busy = True
        self.open.configure(state='disabled')
        self.save.configure(state='disabled')
        self.status.set('Обработка на этом компьютере…')
        self.layouts.clear()
        self.originals.clear()
        self.history.clear()
        self.checked.clear()
        self.photos.clear()
        self.index = 0
        self.zoom = 1
        self.key = new_key()
        self.verified.set(False)
        self.whole.set(False)
        for canvas in self.canvases:
            canvas.delete('all')
        Thread(target=self.load, args=(path, self.ocr.get()), daemon=True).start()
        self.window.after(100, self.poll)

    def load(self, path, ocr):
        try:
            for layout, preview in read_document(path, ocr):
                self.events.put(('page', (layout, preview)))
            self.events.put(('done', None))
        except Exception:
            self.events.put(('error', None))

    def poll(self):
        try:
            kind, data = self.events.get_nowait()
        except Empty:
            self.window.after(100, self.poll)
            return
        if kind == 'page':
            self.layouts.append(data[0])
            self.originals.append(data[1])
            self.history.append([])
            self.status.set(f'Обработано страниц: {len(self.layouts)}…')
            self.window.after(10, self.poll)
            return
        self.busy = False
        self.open.configure(state='normal')
        if kind == 'error' or not self.layouts:
            self.layouts.clear()
            self.originals.clear()
            self.counter.set('Нет документа')
            self.status.set('Не удалось прочитать файл. Проверьте формат, отсутствие пароля, лимит 30 страниц и наличие русского OCR Windows.')
            return
        self.turn(0)

    def wheel(self, event):
        for canvas in self.canvases:
            canvas.yview_scroll(-int(event.delta/120)*3, 'units')

    def resize(self, delta):
        self.zoom = min(4, max(1, self.zoom+delta))
        self.show()

    def turn(self, delta):
        if self.busy or not 0 <= self.index+delta < len(self.layouts):
            return
        self.index += delta
        for canvas in self.canvases:
            canvas.yview_moveto(0)
            canvas.xview_moveto(0)
        self.show()

    def show(self):
        if self.busy or not self.layouts:
            return
        page = self.layouts[self.index]
        image, cards = generate(page, self.key, self.index+1, self.scan.get())
        self.photos = []
        self.scale = max(1, self.left.winfo_width()) * self.zoom / page.size[0]
        for canvas, src in zip(self.canvases, (self.originals[self.index], image)):
            width = max(1, int(canvas.winfo_width()*self.zoom))
            height = max(1, int(width*src.height/src.width))
            photo = ImageTk.PhotoImage(src.resize((width,height)))
            self.photos.append(photo)
            canvas.delete('all')
            canvas.create_image(0, 0, anchor='nw', image=photo)
            canvas.configure(scrollregion=(0,0,width,height))
        for cell in page.cells:
            color = {'item':'#00a462','skip':'#c15336','text':'#9098a5'}.get(cell.role, '#4383e2')
            self.left.create_rectangle(*(v*self.scale for v in cell.box), outline=color)
        self.counter.set(f'{self.index+1} из {len(self.layouts)}')
        self.verified.set(self.index in self.checked)
        self.confirm()
        method = 'OCR Windows' if page.scanned else 'Текст PDF'
        mode = 'Одна карточка без сумм' if self.whole.get() else f'Позиций на странице: {len(cards)}'
        self.status.set(f'{method} · {mode} · Проверено страниц: {len(self.checked)} из {len(self.layouts)}.')

    def start(self, e):
        self.origin = (self.left.canvasx(e.x), self.left.canvasy(e.y))

    def drag(self, e):
        self.left.delete('drag')
        self.left.create_rectangle(*self.origin, self.left.canvasx(e.x), self.left.canvasy(e.y),
                                   outline='#194df2', width=2, tags='drag')

    def edit(self, e):
        self.left.delete('drag')
        if self.busy or not self.layouts or not hasattr(self, 'scale'):
            return
        page = self.layouts[self.index]
        x, y = (round(v/self.scale) for v in self.origin)
        u, v = round(self.left.canvasx(e.x)/self.scale), round(self.left.canvasy(e.y)/self.scale)
        role = list(ROLES)[self.kind.current()]
        old = list(page.cells)
        if abs(x-u)<6 or abs(y-v)<6:
            for i, cell in reversed(list(enumerate(page.cells))):
                a,b,c,d = cell.box
                if a <= x <= c and b <= y <= d:
                    page.cells[i] = Cell(cell.box,role)
                    break
            else:
                return
        else:
            x,u = max(0,min(x,u)),min(page.size[0],max(x,u))
            y,v = max(0,min(y,v)),min(page.size[1],max(y,v))
            if x>=u or y>=v:
                return
            page.cells = [c for c in old if not (x <= (c.box[0]+c.box[2])/2 <= u and y <= (c.box[1]+c.box[3])/2 <= v)]
            page.cells.append(Cell((x,y,u,v),role))
        self.history[self.index].append(old)
        self.checked.discard(self.index)
        self.show()

    def undo(self):
        if not self.busy and self.layouts and self.history[self.index]:
            self.layouts[self.index].cells = self.history[self.index].pop()
            self.checked.discard(self.index)
            self.show()

    def reroll(self):
        self.key = new_key()
        self.invalidate()

    def invalidate(self):
        self.checked.clear()
        self.show()

    def toggle_check(self):
        self.confirm()
        self.show()

    def confirm(self):
        if self.busy or not self.layouts:
            self.verified.set(False)
            return
        if self.verified.get():
            self.checked.add(self.index)
        else:
            self.checked.discard(self.index)
        ready = len(self.checked)==len(self.layouts) and (self.whole.get() or
                    any(c.role=='item' for p in self.layouts for c in p.cells))
        self.save.configure(state='normal' if ready else 'disabled')

    def export(self):
        folder = filedialog.askdirectory(title='Папка для нового учебного пакета')
        if not folder:
            return
        target = Path(folder) / f'tg-{self.key}.zip'
        try:
            data = bundle(self.layouts, self.key, self.scan.get(), self.whole.get())
            with target.open('xb') as f:
                f.write(data)
            self.status.set(f'Создан {target.name}. На сайте выберите «Добавление карточек» → «Выбрать JSON или ZIP».')
        except FileExistsError:
            messagebox.showwarning('Файл существует', 'Выберите другую папку или создайте другие значения.')
        except ValueError as exc:
            messagebox.showerror('Экспорт', str(exc))
        except Exception:
            messagebox.showerror('Экспорт', 'Проверьте доступ к папке и свободное место.')


if __name__ == '__main__':
    root = tk.Tk()
    app = Generator(root)
    root.mainloop()
