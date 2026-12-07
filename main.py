import os
import sys
import tkinter as tk
from tkinter import messagebox
import ctypes
import time
import math
from PIL import Image, ImageDraw, ImageTk

# Проверяем библиотеку для трея
try:
    import pystray
    from pystray import MenuItem as item
    HAS_TRAY = True
except ImportError:
    HAS_TRAY = False

# --- АВТОМАТИЧЕСКОЕ ДОБАВЛЕНИЕ В МЕНЮ «ПУСК» ---
def create_start_menu_shortcut():
    try:
        start_menu_path = os.path.join(
            os.environ["APPDATA"], 
            "Microsoft", "Windows", "Start Menu", "Programs"
        )
        shortcut_name = "My Pomodoro.lnk"
        shortcut_path = os.path.join(start_menu_path, shortcut_name)

        if not os.path.exists(shortcut_path):
            if getattr(sys, 'frozen', False):
                target_path = sys.executable
                icon_path = sys.executable
            else:
                target_path = os.path.abspath(__file__)
                icon_path = os.path.abspath("1.ico") if os.path.exists("1.ico") else target_path

            working_dir = os.path.dirname(target_path)

            ps_script = f"""
            $WshShell = New-Object -ComObject WScript.Shell
            $Shortcut = $WshShell.CreateShortcut("{shortcut_path}")
            $Shortcut.TargetPath = "{target_path}"
            $Shortcut.WorkingDirectory = "{working_dir}"
            $Shortcut.IconLocation = "{icon_path}, 0"
            $Shortcut.Save()
            """
            
            import subprocess
            subprocess.run(["powershell", "-Command", ps_script], capture_output=True, creationflags=0x08000000)
    except Exception as e:
        print(f"Не удалось создать ярлык в Пуске: {e}")

create_start_menu_shortcut()

# --- ПРОГРАММНАЯ ОТРИСОВКА ИКОНКИ ---
def generate_icon_image(size=256):
    img = Image.new("RGBA", (size, size), (0, 0, 0, 0))
    pixels = img.load()
    
    center_x = size * 0.35
    center_y = size * 0.35
    radius = size * 0.46
    
    for y in range(size):
        for x in range(size):
            dx = x - size / 2
            dy = y - size / 2
            dist_from_center = math.sqrt(dx * dx + dy * dy)
            
            if dist_from_center <= radius:
                alpha = 255
                if dist_from_center > radius - 1.5:
                    alpha = int(255 * (radius - dist_from_center) / 1.5)
                
                hx = (x - center_x) / (size * 0.8)
                hy = (y - center_y) / (size * 0.8)
                factor = min(1.0, math.sqrt(hx * hx + hy * hy))
                
                if factor < 0.35:
                    f = factor / 0.35
                    r = 255
                    g = int(215 * (1 - f) + 120 * f)
                    b = int(10 * (1 - f))
                else:
                    f = (factor - 0.35) / 0.65
                    r = 255
                    g = int(120 * (1 - f) + 10 * f)
                    b = 0
                
                pixels[x, y] = (r, g, b, alpha)
                
    draw = ImageDraw.Draw(img)
    margin = int(size * 0.02)
    draw.ellipse([margin, margin, size - margin, size - margin], outline=(0, 0, 0, 255), width=max(1, int(size * 0.03)))
    
    return img

icon_img = generate_icon_image(256)
icon_img.save("1.ico", format="ICO", sizes=[(16, 16), (32, 32), (48, 48), (64, 64), (128, 128), (256, 256)])

# Создаём главное квадратное окно
root = tk.Tk()
root.title("My Pomodoro")
root.geometry("340x340")
root.resizable(False, False)
root.configure(bg="#050506")

# --- УСТАНАВЛИВАЕМ ИКОНКУ ОКОШКА ---
try:
    root.iconbitmap("1.ico")
except Exception:
    pass

root.attributes("-topmost", True)

try:
    root.update()
    DWMWA_USE_IMMERSIVE_DARK_MODE = 20
    set_window_attribute = ctypes.windll.dwmapi.DwmSetWindowAttribute
    hwnd = ctypes.windll.user32.GetParent(root.winfo_id())
    set_window_attribute(hwnd, DWMWA_USE_IMMERSIVE_DARK_MODE, ctypes.byref(ctypes.c_int(1)), 4)
except Exception:
    pass

# Настройки времени цикла Pomodoro
TOTAL_WORK_TIME = 1500        
TOTAL_BREAK_TIME = 300        
TOTAL_LONG_BREAK_TIME = 1200  

time_left = float(TOTAL_WORK_TIME)
current_total_time = TOTAL_WORK_TIME
is_running = False
is_paused = False
is_work_time = True
completed_pomodoros = 0
last_tick = 0.0

# --- ПОЛЕ ДЛЯ ЗАДАЧИ ---
TASK_WIDTH = 220
TASK_HEIGHT = 28

task_canvas = tk.Canvas(root, width=TASK_WIDTH, height=TASK_HEIGHT, bg="#050506", highlightthickness=0)
task_canvas.pack(pady=(10, 2))

r, w, h = TASK_HEIGHT // 2, TASK_WIDTH, TASK_HEIGHT
points = [r, 1, w-r, 1, w-1, 1, w-1, r, w-1, h-r, w-1, h-1, w-r, h-1, r, h-1, 1, h-1, 1, h-r, 1, r, 1, 1]
task_canvas.create_polygon(points, smooth=True, fill="#111113", outline="#222226", width=1)

task_var = tk.StringVar(value="Task...")
task_entry = tk.Entry(
    root, 
    textvariable=task_var,
    font=("Segoe UI", 10), 
    fg="#8E8E93", 
    bg="#111113", 
    insertbackground="#FFFFFF", 
    relief="flat",
    justify="center"
)

entry_width = TASK_WIDTH - 24
entry_x = (340 - entry_width) // 2
task_entry.place(x=entry_x, y=14, width=entry_width, height=20)

def on_entry_click(event):
    if task_var.get() == "Task...":
        task_var.set("")
        task_entry.config(fg="#FFFFFF")

def on_focusout(event):
    if task_var.get() == "":
        task_var.set("Task...")
        task_entry.config(fg="#8E8E93")

task_entry.bind("<FocusIn>", on_entry_click)
task_entry.bind("<FocusOut>", on_focusout)


# --- КОМПАКТНЫЙ ХОЛСТ ДЛЯ ТАЙМЕРА ---
CANVAS_SIZE = 145
SCALE = 4  

timer_canvas = tk.Canvas(
    root,
    width=CANVAS_SIZE,
    height=CANVAS_SIZE,
    bg="#050506",
    highlightthickness=0
)
timer_canvas.pack(pady=2)

ring_image_id = timer_canvas.create_image(CANVAS_SIZE // 2, CANVAS_SIZE // 2)
current_ring_photo = None  

time_text = timer_canvas.create_text(
    CANVAS_SIZE / 2, CANVAS_SIZE / 2 - 8,
    text="25:00",
    fill="#FFFFFF",
    font=("Segoe UI", 25, "bold")
)

mode_text = timer_canvas.create_text(
    CANVAS_SIZE / 2, CANVAS_SIZE / 2 + 22,
    text="Work",
    fill="#8E8E93",
    font=("Segoe UI", 10)
)

def render_smooth_ring(fraction, arc_color):
    global current_ring_photo
    size = CANVAS_SIZE * SCALE
    margin = 14 * SCALE
    stroke = 4 * SCALE

    img = Image.new("RGBA", (size, size), (5, 5, 6, 255))
    draw = ImageDraw.Draw(img)
    bbox = [margin, margin, size - margin, size - margin]

    draw.ellipse(bbox, outline="#141416", width=stroke)

    if fraction > 0.001:
        angle = fraction * 360
        start_angle = -90
        end_angle = start_angle + angle
        draw.arc(bbox, start=start_angle, end=end_angle, fill=arc_color, width=stroke)

        cx, cy = size / 2, size / 2
        radius = (size - 2 * margin - stroke) / 2
        cap_r = stroke / 2 - 1

        for deg in (start_angle, end_angle):
            rad = math.radians(deg)
            px = cx + radius * math.cos(rad)
            py = cy + radius * math.sin(rad)
            draw.ellipse([px - cap_r, py - cap_r, px + cap_r, py + cap_r], fill=arc_color)

    smooth_img = img.resize((CANVAS_SIZE, CANVAS_SIZE), Image.Resampling.LANCZOS)
    current_ring_photo = ImageTk.PhotoImage(smooth_img)
    timer_canvas.itemconfig(ring_image_id, image=current_ring_photo)

render_smooth_ring(1.0, "#FF9F0A")

# --- СТЕКЛЯННЫЕ КНОПКИ ---
def create_glass_button(parent, text, command, width=220, height=28, text_color="#F5F5F7", font_size=10):
    canvas = tk.Canvas(parent, width=width, height=height, bg="#050506", highlightthickness=0, cursor="hand2")
    r, w, h = height // 2, width, height
    points = [r, 1, w-r, 1, w-1, 1, w-1, r, w-1, h-r, w-1, h-1, w-r, h-1, r, h-1, 1, h-1, 1, h-r, 1, r, 1, 1]
    shape = canvas.create_polygon(points, smooth=True, fill="#141416", outline="#28282C", width=1)
    text_item = canvas.create_text(w/2, h/2, text=text, fill=text_color, font=("Segoe UI", font_size, "bold"))

    canvas.bind("<Enter>", lambda e: canvas.itemconfig(shape, fill="#202024", outline="#3C3C42"))
    canvas.bind("<Leave>", lambda e: canvas.itemconfig(shape, fill="#141416", outline="#28282C"))
    canvas.bind("<Button-1>", lambda e: command())
    
    def update_button(new_text, new_color=None):
        canvas.itemconfig(text_item, text=new_text)
        if new_color:
            canvas.itemconfig(text_item, fill=new_color)
        
    canvas.update_button = update_button
    return canvas

# Логика таймера
def update_timer():
    global time_left, current_total_time, is_running, is_paused, is_work_time, completed_pomodoros, last_tick

    if is_running and not is_paused and time_left > 0:
        now = time.perf_counter()
        dt = now - last_tick
        last_tick = now
        time_left = max(0.0, time_left - dt)

        display_secs = int(time_left + 0.99)
        mins = display_secs // 60
        secs = display_secs % 60
        timer_canvas.itemconfig(time_text, text=f"{mins:02d}:{secs:02d}")

        color = "#FF9F0A" if is_work_time else "#2AC745"
        render_smooth_ring(time_left / current_total_time, color)

        root.after(16, update_timer)

    elif time_left <= 0 and is_running:
        is_running = False
        root.bell()

        if is_work_time:
            completed_pomodoros += 1
            is_work_time = False
            
            if completed_pomodoros % 4 == 0:
                current_total_time = TOTAL_LONG_BREAK_TIME
                time_left = float(TOTAL_LONG_BREAK_TIME)
                timer_canvas.itemconfig(mode_text, text="Long Break")
                messagebox.showinfo("Pomodoro", "Great job! 4 pomodoros done. Take a long break.")
            else:
                current_total_time = TOTAL_BREAK_TIME
                time_left = float(TOTAL_BREAK_TIME)
                timer_canvas.itemconfig(mode_text, text="Break")
                messagebox.showinfo("Pomodoro", "Time is up! Take a short break.")

            render_smooth_ring(1.0, "#2AC745")
            is_running = True
            btn_start.update_button("Start", "#FF9F0A")
            last_tick = time.perf_counter()
            update_timer()
        else:
            messagebox.showinfo("Pomodoro", "Break is over! Get back to work.")
            is_work_time = True
            current_total_time = TOTAL_WORK_TIME
            time_left = float(TOTAL_WORK_TIME)
            timer_canvas.itemconfig(time_text, text="25:00")
            timer_canvas.itemconfig(mode_text, text="Work")
            btn_start.update_button("Start", "#FF9F0A")
            render_smooth_ring(1.0, "#FF9F0A")

def start_click():
    global is_running, is_paused, last_tick
    if not is_running:
        is_running = True
        is_paused = False
        btn_start.update_button("Start", "#FF9F0A")
        last_tick = time.perf_counter()
        update_timer()
    elif is_paused:
        is_paused = False
        btn_start.update_button("Start", "#FF9F0A")
        last_tick = time.perf_counter()
        update_timer()

def pause_click():
    global is_paused
    if is_running and not is_paused:
        is_paused = True
        # Насыщенный цвет между жёлтым и оранжевым
        btn_start.update_button("Resume", "#FFA500")

def reset_click():
    global time_left, current_total_time, is_running, is_paused, is_work_time, completed_pomodoros
    is_running = False
    is_paused = False
    is_work_time = True
    completed_pomodoros = 0
    current_total_time = TOTAL_WORK_TIME
    time_left = float(TOTAL_WORK_TIME)
    timer_canvas.itemconfig(time_text, text="25:00")
    timer_canvas.itemconfig(mode_text, text="Work")
    btn_start.update_button("Start", "#FF9F0A")
    render_smooth_ring(1.0, "#FF9F0A")

# Кнопка Start (ширина 220)
btn_start = create_glass_button(root, "Start", start_click, width=220, height=28, text_color="#FF9F0A", font_size=10)
btn_start.pack(pady=2)

# Фрейм для Pause и Reset в ряд
frame_buttons = tk.Frame(root, bg="#050506")
frame_buttons.pack(pady=2)

btn_pause = create_glass_button(frame_buttons, "Pause", pause_click, width=108, height=28, text_color="#E5BE01", font_size=9)
btn_pause.pack(side="left", padx=2)

btn_reset = create_glass_button(frame_buttons, "Reset", reset_click, width=108, height=28, text_color="#8E8E93", font_size=9)
btn_reset.pack(side="left", padx=2)

# --- СИСТЕМНЫЙ ТРЕЙ ---
def hide_to_tray():
    root.withdraw()
    if HAS_TRAY:
        try:
            tray_image = Image.open("1.ico")
        except Exception:
            tray_image = Image.new('RGB', (64, 64), color=(5, 5, 6))
        
        def show_window(icon, item):
            icon.stop()
            root.after(0, root.deiconify)

        menu = (item('Restore', show_window), item('Exit', lambda icon, item: (icon.stop(), root.quit())))
        tray_icon = pystray.Icon("pomodoro", tray_image, "Pomodoro Timer", menu)
        
        import threading
        threading.Thread(target=tray_icon.run, daemon=True).start()

if HAS_TRAY:
    btn_tray = create_glass_button(root, "Hide to tray", hide_to_tray, width=220, height=28, text_color="#2AC745", font_size=9)
    btn_tray.pack(pady=2)

root.mainloop()