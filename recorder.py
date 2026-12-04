"""컴퓨터 안 소리 녹음기 (창 하나). 'LMS녹음.bat' 더블클릭으로 연다. 처음 한 번은 'setup.bat'.
- 지금 소리가 나가는 장치(스피커든 이어폰이든)의 소리를 그대로 녹음한다(WASAPI 루프백).
- 저장 폴더는 창에서 고른다(settings.json에 기억). 강의는 <저장 폴더>/<강좌>/<N>주차 <강좌>.m4a,
  주차를 비우면 <강좌> 날짜_시각.m4a. 끝내면 같은 폴더에 같은 이름의 .txt(전사본)를 만든다.
- 테스트 녹음은 <저장 폴더>/_테스트/testNN.m4a.
소리가 날 때만 녹음되므로 강의를 멈춘 구간은 파일에서 빠진다.
"""
import os, sys, time, queue, threading, subprocess, pathlib, array, collections
import json
import tkinter as tk
from tkinter import ttk, messagebox, filedialog
import pyaudiowpatch as pa
import imageio_ffmpeg

ROOT = pathlib.Path(__file__).resolve().parent
CONF = ROOT / 'settings.json'
FFMPEG = imageio_ffmpeg.get_ffmpeg_exe()


def load_conf():
    try:
        return json.loads(CONF.read_text(encoding='utf-8'))
    except Exception:
        return {}


def save_conf(c):
    CONF.write_text(json.dumps(c, ensure_ascii=False, indent=1), encoding='utf-8')
NOWIN = 0x08000000  # 변환·ffmpeg 창을 띄우지 않는다

# 색: 사이트·앱과 같은 파랑 + 상태색
C = dict(bg='#f5f6fa', card='#ffffff', ink='#11151d', muted='#5b6374', line='#dcdfe8', blue='#2345d6',
         blue_soft='#e8edfd', green='#16a34a', amber='#d97706', red='#c8321f', idle='#c3c8d4')
FONT = 'Malgun Gothic'


class Recorder:
    """루프백 녹음 하나. 소리 조각마다 ffmpeg로 넘기고, 크기(0~1)를 큐에 넣는다."""
    def __init__(self, out, levels):
        self.out, self.levels, self.bytes = out, levels, 0
        self.p = pa.PyAudio()
        spk = self.p.get_device_info_by_index(self.p.get_host_api_info_by_type(pa.paWASAPI)['defaultOutputDevice'])
        dev = next((d for d in self.p.get_loopback_device_info_generator() if spk['name'] in d['name']), None)
        if dev is None:
            self.p.terminate()
            raise RuntimeError(f'루프백 장치를 찾지 못했다: {spk["name"]}')
        self.rate, self.ch = int(dev['defaultSampleRate']), dev['maxInputChannels']
        out.parent.mkdir(parents=True, exist_ok=True)
        self.ff = subprocess.Popen([FFMPEG, '-y', '-loglevel', 'error', '-f', 's16le', '-ar', str(self.rate), '-ac', str(self.ch),
                                    '-i', '-', '-ar', '16000', '-ac', '1', '-c:a', 'aac', '-b:a', '48k', str(out)],
                                   stdin=subprocess.PIPE, creationflags=NOWIN)
        self.stream = self.p.open(format=pa.paInt16, channels=self.ch, rate=self.rate, input=True,
                                  input_device_index=dev['index'], frames_per_buffer=self.rate // 10,
                                  stream_callback=self._cb)

    def _cb(self, data, frames, info, status):
        self.ff.stdin.write(data)
        self.bytes += len(data)
        a = array.array('h', data)
        peak = max(max(a), -min(a)) / 32768 if a else 0.0
        self.levels.put(peak)
        return (None, pa.paContinue)

    def seconds(self):
        return self.bytes / (self.rate * self.ch * 2)

    def stop(self):
        self.stream.stop_stream(); self.stream.close(); self.p.terminate()
        self.ff.stdin.close(); self.ff.wait()
        if not self.bytes:
            self.out.unlink(missing_ok=True)   # 소리가 하나도 없으면 빈 파일을 남기지 않는다
        return self.seconds()


def output_device_name():
    try:
        p = pa.PyAudio()
        n = p.get_device_info_by_index(p.get_host_api_info_by_type(pa.paWASAPI)['defaultOutputDevice'])['name']
        p.terminate(); return n
    except Exception:
        return '알 수 없음'


class App(tk.Tk):
    def __init__(self):
        super().__init__()
        self.title('강의 녹음기')
        self.configure(bg=C['bg']); self.resizable(False, False)
        self.levels = queue.Queue(); self.hist = collections.deque([0.0] * 100, maxlen=100)
        self.conf = load_conf()
        self.rec = None; self.mode = None; self.proc = None; self.t0 = 0; self.last_sound = 0; self.last_test = None
        st = ttk.Style(self); st.theme_use('clam')
        st.configure('.', font=(FONT, 10), background=C['card'], foreground=C['ink'])
        st.configure('TRadiobutton', background=C['card'], font=(FONT, 11), indicatorsize=16, padding=(0, 2))
        st.configure('TCheckbutton', background=C['bg'])
        st.configure('Pri.TButton', background=C['blue'], foreground='white', font=(FONT, 11, 'bold'), padding=(14, 8), borderwidth=0)
        st.map('Pri.TButton', background=[('disabled', C['idle']), ('active', '#1b38b3')])
        st.configure('Stop.TButton', background=C['red'], foreground='white', font=(FONT, 12, 'bold'), padding=(14, 10), borderwidth=0)
        st.map('Stop.TButton', background=[('disabled', C['idle']), ('active', '#a72816')])
        st.configure('Sub.TButton', background=C['blue_soft'], foreground=C['blue'], font=(FONT, 10, 'bold'), padding=(12, 6), borderwidth=0)
        st.map('Sub.TButton', background=[('disabled', C['line'])])

        pad = dict(padx=16)
        tk.Label(self, text='강의 녹음기', bg=C['bg'], fg=C['ink'], font=(FONT, 15, 'bold')).pack(anchor='w', pady=(14, 0), **pad)
        self.dev_lbl = tk.Label(self, text='', bg=C['bg'], fg=C['muted'], font=(FONT, 9))
        self.dev_lbl.pack(anchor='w', **pad)

        # 저장 폴더
        f = self.card('저장 폴더', '녹음과 전사본이 이 폴더 아래 강좌 이름 폴더에 함께 저장된다.')
        fr = tk.Frame(f, bg=C['card']); fr.pack(fill='x', pady=(6, 0))
        self.dir = tk.StringVar(value=self.conf.get('dir') or str(pathlib.Path.home() / 'Documents' / '강의녹음'))
        tk.Label(fr, textvariable=self.dir, bg=C['card'], fg=C['ink'], font=(FONT, 9), wraplength=300, justify='left', anchor='w').pack(side='left', fill='x', expand=True)
        ttk.Button(fr, text='바꾸기', style='Sub.TButton', command=self.pick_dir).pack(side='right')
        ttk.Button(fr, text='열기', style='Sub.TButton', command=self.open_dir).pack(side='right', padx=(0, 6))

        # ① 테스트
        t = self.card('① 테스트 녹음', '강의 전에 소리가 잡히는지 확인한다. 끝내면 test01, test02… 로 저장된다.')
        row = tk.Frame(t, bg=C['card']); row.pack(anchor='w', pady=(6, 0))
        self.test_btn = ttk.Button(row, text='테스트 녹음', style='Sub.TButton', command=lambda: self.start('test'))
        self.test_btn.pack(side='left')
        self.play_btn = ttk.Button(row, text='▶ 들어보기', style='Sub.TButton', command=self.play_test, state='disabled')
        self.play_btn.pack(side='left', padx=(8, 0))

        # ② 강의
        c = self.card('② 강의 녹음', '강좌 이름을 쓰거나 고르고, 주차를 쓴 뒤 시작한다(주차는 비워도 된다).')
        self.subj = tk.StringVar(); self.subj.trace_add('write', lambda *_: self.validate())
        ttk.Combobox(c, textvariable=self.subj, values=self.conf.get('courses', []), font=(FONT, 11), width=30).pack(anchor='w', pady=(6, 0))
        wk = tk.Frame(c, bg=C['card']); wk.pack(anchor='w', pady=(6, 0))
        self.week = tk.StringVar(); self.week.trace_add('write', lambda *_: self.validate())
        e = tk.Entry(wk, textvariable=self.week, width=5, font=(FONT, 12), relief='solid', bd=1, justify='center')
        e.pack(side='left', padx=(0, 6))
        tk.Label(wk, text='주차', bg=C['card'], fg=C['muted'], font=(FONT, 10)).pack(side='left')
        self.start_btn = ttk.Button(c, text='녹음 시작', style='Pri.TButton', command=lambda: self.start('lecture'), state='disabled')
        self.start_btn.pack(fill='x', pady=(8, 0))

        # 상태
        s = self.card('상태', None)
        top = tk.Frame(s, bg=C['card']); top.pack(fill='x')
        self.light = tk.Canvas(top, width=26, height=26, bg=C['card'], highlightthickness=0)
        self.dot = self.light.create_oval(3, 3, 23, 23, fill=C['idle'], outline='')
        self.light.pack(side='left')
        self.state_lbl = tk.Label(top, text='대기 중', bg=C['card'], fg=C['ink'], font=(FONT, 11, 'bold'))
        self.state_lbl.pack(side='left', padx=8)
        self.time_lbl = tk.Label(top, text='00:00:00', bg=C['card'], fg=C['ink'], font=('Consolas', 13, 'bold'))
        self.time_lbl.pack(side='right')
        self.wave = tk.Canvas(s, height=70, bg=C['blue_soft'], highlightthickness=0)
        self.wave.pack(fill='x', pady=(8, 4))
        self.file_lbl = tk.Label(s, text='', bg=C['card'], fg=C['muted'], font=(FONT, 9), wraplength=420, justify='left')
        self.file_lbl.pack(anchor='w')

        self.stop_btn = ttk.Button(self, text='녹음 끝내기', style='Stop.TButton', command=self.stop, state='disabled')
        self.stop_btn.pack(fill='x', pady=(10, 4), **pad)
        self.auto_tr = tk.BooleanVar(value=True)
        ttk.Checkbutton(self, text='강의 녹음을 끝내면 바로 글로 바꾸기', variable=self.auto_tr).pack(anchor='w', **pad)
        ttk.Button(self, text='이미 있는 녹음 파일 글로 바꾸기', style='Sub.TButton', command=self.transcribe_file).pack(anchor='w', pady=(6, 0), **pad)
        self.msg = tk.Label(self, text='', bg=C['bg'], fg=C['blue'], font=(FONT, 9, 'bold'), wraplength=440, justify='left')
        self.msg.pack(anchor='w', pady=(4, 14), **pad)

        self.refresh_device(); self.draw_wave(); self.after(60, self.tick)
        self.protocol('WM_DELETE_WINDOW', self.on_close)

    def card(self, title, sub):
        f = tk.Frame(self, bg=C['card'], highlightbackground=C['line'], highlightthickness=1)
        f.pack(fill='x', padx=16, pady=(10, 0), ipadx=12, ipady=8)
        tk.Label(f, text=title, bg=C['card'], fg=C['blue'], font=(FONT, 11, 'bold')).pack(anchor='w', padx=12, pady=(6, 0))
        if sub:
            tk.Label(f, text=sub, bg=C['card'], fg=C['muted'], font=(FONT, 9), wraplength=400, justify='left').pack(anchor='w', padx=12)
        inner = tk.Frame(f, bg=C['card']); inner.pack(fill='x', padx=12)
        return inner

    def refresh_device(self):
        self.dev_lbl.config(text=f'녹음되는 소리: {output_device_name()} (지금 소리가 나오는 장치)')

    def validate(self):
        w = self.week.get().strip()
        ok = bool(self.clean(self.subj.get())) and (not w or w.isdigit()) and self.rec is None
        self.start_btn.config(state='normal' if ok else 'disabled')

    def next_path(self, mode):
        if mode == 'test':
            d = self.base() / '_테스트'; n = 1
            while (d / f'test{n:02d}.m4a').exists(): n += 1
            return d / f'test{n:02d}.m4a'
        s, w = self.clean(self.subj.get()), self.week.get().strip()
        stem = f'{w}주차 {s}' if w else f'{s} {time.strftime("%Y-%m-%d_%H%M")}'
        d = self.base() / s
        out, n = d / f'{stem}.m4a', 2
        while out.exists() or out.with_suffix('.txt').exists():   # 같은 이름이 있으면 덮지 않는다
            out = d / f'{stem} ({n}).m4a'; n += 1
        return out

    @staticmethod
    def clean(s):   # 파일 이름에 못 쓰는 글자를 뺀다
        return ''.join(ch for ch in s.strip() if ch not in '\\/:*?"<>|').strip(' .')

    def base(self):
        return pathlib.Path(self.dir.get())

    def pick_dir(self):
        d = filedialog.askdirectory(initialdir=self.dir.get() if os.path.isdir(self.dir.get()) else None, title='저장 폴더 고르기')
        if d:
            self.dir.set(os.path.normpath(d)); self.conf['dir'] = self.dir.get(); save_conf(self.conf)

    def open_dir(self):
        self.base().mkdir(parents=True, exist_ok=True); os.startfile(self.base())

    def start(self, mode):
        self.refresh_device()
        out = self.next_path(mode)
        if mode == 'lecture':   # 강좌 이름을 기억해 다음에 고를 수 있게
            s = self.clean(self.subj.get()); cs = [s] + [x for x in self.conf.get('courses', []) if x != s]
            self.conf.update(courses=cs[:20], dir=self.dir.get()); save_conf(self.conf)
        try:
            self.rec = Recorder(out, self.levels)
        except Exception as e:
            messagebox.showerror('녹음을 시작하지 못했다', str(e)); self.rec = None; return
        self.mode, self.t0, self.last_sound = mode, time.time(), 0
        self.hist.extend([0.0] * 100)
        self.file_lbl.config(text=f'저장할 곳: {out.relative_to(self.base())}')
        self.msg.config(text='강의를 재생한다. 초록불이 켜지면 정상이다.' if mode == 'lecture' else '아무 소리나 재생해 본다(유튜브 등). 초록불이 켜지면 정상이다.')
        for b in (self.test_btn, self.start_btn, self.play_btn): b.config(state='disabled')
        self.stop_btn.config(state='normal', text='테스트 끝내기' if mode == 'test' else '녹음 끝내기')

    def stop(self):
        if not self.rec:
            return
        rec, mode = self.rec, self.mode
        self.rec = None
        sec = rec.stop()
        self.stop_btn.config(state='disabled', text='녹음 끝내기')
        self.test_btn.config(state='normal'); self.validate()
        self.set_light(C['idle'], '대기 중')
        if not sec:
            self.msg.config(text='소리가 하나도 녹음되지 않아 파일을 남기지 않았다. 소리가 위 장치로 나오는지 확인한다.')
            return
        name = rec.out.relative_to(self.base())
        if mode == 'test':
            self.last_test = rec.out; self.play_btn.config(state='normal')
            self.msg.config(text=f'테스트 저장: {name} (소리 {sec:.0f}초). ▶ 들어보기로 확인한다.')
        elif self.auto_tr.get():
            self.msg.config(text=f'저장: {name} (소리 {sec / 60:.1f}분). 글로 바꾸는 중… (창을 닫지 않는다)')
            threading.Thread(target=self.transcribe, args=(rec.out,), daemon=True).start()
        else:
            self.msg.config(text=f'저장: {name} (소리 {sec / 60:.1f}분)')

    def transcribe(self, out):
        py = sys.executable.replace('pythonw.exe', 'python.exe')
        self.proc = subprocess.Popen([py, str(ROOT / 'transcribe_one.py'), str(out)], stdout=subprocess.PIPE, stderr=subprocess.STDOUT,
                                     text=True, encoding='utf-8', errors='replace', creationflags=NOWIN,
                                     env={**os.environ, 'PYTHONIOENCODING': 'utf-8'})
        tail, how = collections.deque(maxlen=8), ''
        for line in self.proc.stdout:
            line = line.strip(); tail.append(line)
            if line.startswith('MODEL'):
                how = 'GPU' if 'GPU' in line else 'CPU(느림)'
            elif line.startswith('PROGRESS'):
                pct = line.split()[1]
                self.after(0, lambda p=pct, h=how: self.msg.config(text=f'글로 바꾸는 중… {p}% ({h}, 창을 닫지 않는다)'))
        self.proc.wait(); self.proc = None
        txt = out.with_suffix('.txt')
        done = txt.exists() and txt.stat().st_size > 0
        err = '\n'.join(tail)[-400:]
        self.after(0, lambda: self.msg.config(text=f'저장 끝: {self.rel(txt)} (녹음과 같은 폴더)' if done else f'글 변환 실패. setup.bat을 다시 실행해 본다.\n{err}'))

    def rel(self, p):
        try:
            return p.relative_to(self.base())
        except ValueError:
            return p

    def transcribe_file(self):   # 이미 있는 녹음 파일을 글로 바꾼다(변환이 실패했을 때 다시 하기)
        f = filedialog.askopenfilename(initialdir=self.dir.get() if os.path.isdir(self.dir.get()) else None, title='글로 바꿀 녹음 파일',
                                       filetypes=[('녹음 파일', '*.m4a *.mp3 *.wav *.mp4 *.aac *.ogg'), ('모든 파일', '*.*')])
        if f and not self.proc and not self.rec:
            self.msg.config(text='글로 바꾸는 중… (창을 닫지 않는다)')
            threading.Thread(target=self.transcribe, args=(pathlib.Path(f),), daemon=True).start()

    def play_test(self):
        if self.last_test and self.last_test.exists():
            os.startfile(self.last_test)

    def set_light(self, color, text):
        self.light.itemconfig(self.dot, fill=color); self.state_lbl.config(text=text, fg=C['ink'] if color == C['idle'] else color)

    def tick(self):
        got = False
        while True:
            try:
                v = self.levels.get_nowait()
            except queue.Empty:
                break
            self.hist.append(v); got = True
            if v > 0.003:
                self.last_sound = time.time()
        if self.rec:
            if not got:
                self.hist.append(0.0)   # 소리가 없으면 루프백 데이터가 안 온다 → 파형을 0으로 흘린다
            el = time.time() - self.t0
            self.time_lbl.config(text=time.strftime('%H:%M:%S', time.gmtime(el)))
            if time.time() - self.last_sound < 1.0:
                self.set_light(C['green'], '녹음 중 — 소리 들어오는 중')
            elif el > 3:
                self.set_light(C['amber'], '녹음 중 — 소리 없음 (재생 중인지 확인)')
            else:
                self.set_light(C['amber'], '녹음 준비 — 소리를 기다리는 중')
            self.draw_wave()
        self.after(100 if self.rec else 300, self.tick)

    def draw_wave(self):
        w, h = max(self.wave.winfo_width(), 200), 70; self.wave.delete('all')
        self.wave.create_line(0, h / 2, w, h / 2, fill=C['line'])
        bw = w / len(self.hist)
        for i, v in enumerate(self.hist):
            amp = min(1.0, v * 3) * (h / 2 - 3)
            x = i * bw + bw / 2
            self.wave.create_line(x, h / 2 - amp, x, h / 2 + amp, width=max(1, bw - 1),
                                  fill=C['green'] if v > 0.003 else C['idle'])

    def on_close(self):
        if self.rec and not messagebox.askyesno('녹음 중', '녹음 중이다. 지금까지 녹음한 것을 저장하고 닫을까?'):
            return
        if self.proc and not messagebox.askyesno('글 변환 중', '글로 바꾸는 중이다. 닫으면 전사본이 만들어지지 않는다(녹음 파일은 남는다). 닫을까?'):
            return
        if self.proc:
            self.proc.kill()
        if self.rec:
            self.rec.stop()
        self.destroy()


if __name__ == '__main__':
    try:   # 고해상도 화면에서 창 글씨가 흐리지 않게
        import ctypes; ctypes.windll.shcore.SetProcessDpiAwareness(1)
    except Exception:
        pass
    App().mainloop()
