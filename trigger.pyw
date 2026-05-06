import customtkinter as ctk
import tkinter as tk
from tkinter import messagebox
import threading
import time
import requests
import os
import sys
import pyautogui
from pynput import keyboard

# --------------- НАСТРОЙКИ ---------------
PASTEBIN_URL = "https://pastebin.com/raw/HLKdyxhL"   # Ваш список логинов:паролей
TARGET_PIXEL = (0xC1, 0x4F, 0x4F)                    # RGB цвет (0xC14F4F)
TARGET_COORDS = (960, 540)                            # Координаты поиска пикселя
CONFIG_FILE = "flash_trigger_config.ini"
APP_NAME = "Flash Trigger"
# ----------------------------------------

class LoginWindow(ctk.CTk):
    def __init__(self, on_success):
        super().__init__()
        self.on_success = on_success
        self.title(f"{APP_NAME} - Авторизация")
        self.geometry("400x280")
        self.resizable(False, False)
        ctk.set_appearance_mode("Dark")
        ctk.set_default_color_theme("blue")

        self.configure(fg_color="#1a1a1a")
        main = ctk.CTkFrame(self, corner_radius=20, fg_color="#2b2b2b")
        main.pack(padx=25, pady=25, fill="both", expand=True)

        ctk.CTkLabel(main, text="ВХОД В СИСТЕМУ",
                     font=ctk.CTkFont(size=18, weight="bold")).pack(pady=(15, 15))

        self.login_entry = ctk.CTkEntry(main, placeholder_text="Логин", width=280, height=40)
        self.login_entry.pack(pady=5)

        self.pass_entry = ctk.CTkEntry(main, placeholder_text="Пароль", show="*", width=280, height=40)
        self.pass_entry.pack(pady=5)

        self.status = ctk.CTkLabel(main, text="", text_color="red", font=ctk.CTkFont(size=13))
        self.status.pack(pady=5)

        self.login_btn = ctk.CTkButton(main, text="ВОЙТИ", command=self.check_login,
                                       height=40, width=180, corner_radius=10,
                                       fg_color="#007ACC", hover_color="#005F9E")
        self.login_btn.pack(pady=(10, 15))
        self.bind("<Return>", lambda event: self.check_login())

    def fetch_credentials(self):
        try:
            r = requests.get(PASTEBIN_URL, timeout=5)
            r.raise_for_status()
            creds = []
            for line in r.text.splitlines():
                if ':' in line:
                    user, pwd = line.strip().split(':', 1)
                    creds.append((user, pwd))
            return creds
        except Exception as e:
            self.status.configure(text=f"Ошибка сети: {e}")
            return None

    def check_login(self):
        user = self.login_entry.get().strip()
        pwd = self.pass_entry.get().strip()
        if not user or not pwd:
            self.status.configure(text="Заполните все поля")
            return
        creds = self.fetch_credentials()
        if creds is None:
            return
        if (user, pwd) in creds:
            self.destroy()
            self.on_success()
        else:
            self.status.configure(text="Неверный логин или пароль")


class TriggerApp(ctk.CTk):
    def __init__(self):
        super().__init__()
        self.title(f"{APP_NAME} - Управление")
        self.geometry("460x450")
        self.resizable(False, False)
        ctk.set_appearance_mode("Dark")
        ctk.set_default_color_theme("blue")

        self.trigger_key = keyboard.Key.shift
        self.trigger_key_name = "Shift"
        self.mode = "hold"
        self.global_enabled = False
        self.trigger_held = False
        self.toggle_state = False
        self.working = True
        self.capturing = False

        self.save_config_enabled = False

        self.load_config()

        self.build_ui()
        self.listener = keyboard.Listener(on_press=self.on_press, on_release=self.on_release)
        self.listener.start()
        self.worker = threading.Thread(target=self.pixel_loop, daemon=True)
        self.worker.start()

        self.protocol("WM_DELETE_WINDOW", self.safe_exit)

    def build_ui(self):
        main = ctk.CTkFrame(self, corner_radius=20, fg_color="#2b2b2b")
        main.pack(padx=25, pady=25, fill="both", expand=True)

        ctk.CTkLabel(main, text="Flash Trigger Professional",
                     font=ctk.CTkFont(size=18, weight="bold")).pack(pady=(10, 5))
        self.status_lbl = ctk.CTkLabel(main, text="● Неактивен", text_color="gray",
                                       font=ctk.CTkFont(size=14))
        self.status_lbl.pack(pady=(0, 5))

        ctl_frame = ctk.CTkFrame(main, corner_radius=12, fg_color="#3a3a3a")
        ctl_frame.pack(padx=15, pady=10, fill="x")

        self.switch_var = ctk.StringVar(value="off")
        self.enable_switch = ctk.CTkSwitch(ctl_frame, text="Активировать триггер",
                                           command=self.toggle_global,
                                           variable=self.switch_var,
                                           onvalue="on", offvalue="off")
        self.enable_switch.pack(padx=15, pady=(10, 5), anchor="w")

        key_row = ctk.CTkFrame(ctl_frame, fg_color="transparent")
        key_row.pack(padx=15, pady=5, fill="x")
        ctk.CTkLabel(key_row, text="Кнопка активации:").pack(side="left")
        self.key_btn = ctk.CTkButton(key_row, text=self.trigger_key_name,
                                     width=90, command=self.start_capture,
                                     fg_color="#555", hover_color="#777")
        self.key_btn.pack(side="left", padx=10)

        mode_row = ctk.CTkFrame(ctl_frame, fg_color="transparent")
        mode_row.pack(padx=15, pady=(5, 5), fill="x")
        ctk.CTkLabel(mode_row, text="Режим:").pack(side="left")
        self.mode_var = ctk.StringVar(value=self.mode)
        ctk.CTkRadioButton(mode_row, text="Удерживать", variable=self.mode_var,
                           value="hold", command=self.update_mode).pack(side="left", padx=10)
        ctk.CTkRadioButton(mode_row, text="Переключать", variable=self.mode_var,
                           value="toggle", command=self.update_mode).pack(side="left", padx=10)

        self.save_var = ctk.BooleanVar(value=self.save_config_enabled)
        self.save_check = ctk.CTkCheckBox(ctl_frame, text="Запоминать настройки",
                                          variable=self.save_var,
                                          command=self.toggle_save_config)
        self.save_check.pack(padx=15, pady=(5, 10), anchor="w")

        action_frame = ctk.CTkFrame(main, corner_radius=12, fg_color="#3a3a3a")
        action_frame.pack(padx=15, pady=5, fill="x")

        ctk.CTkButton(action_frame, text="🧹 ПАНИКА (очистить следы)",
                      fg_color="#8B0000", hover_color="#5C0000",
                      command=self.panic_clean).pack(padx=15, pady=(10, 5), fill="x")
        ctk.CTkButton(action_frame, text="❌ Выход",
                      fg_color="#444", hover_color="#666",
                      command=self.safe_exit).pack(padx=15, pady=(5, 10), fill="x")

        ctk.CTkLabel(main, text="Цвет: #C14F4F | Координаты: 960,540",
                     text_color="gray", font=ctk.CTkFont(size=11)).pack(pady=(10, 0))

        if self.global_enabled:
            self.enable_switch.select()
            self.switch_var.set("on")
            self.status_lbl.configure(text="● Активен", text_color="#4CAF50")
        else:
            self.enable_switch.deselect()
            self.switch_var.set("off")
            self.status_lbl.configure(text="● Неактивен", text_color="gray")

    def toggle_save_config(self):
        self.save_config_enabled = self.save_var.get()
        if self.save_config_enabled:
            self.save_config()
        else:
            self.delete_config_file()

    def delete_config_file(self):
        try:
            if os.path.exists(CONFIG_FILE):
                os.remove(CONFIG_FILE)
        except:
            pass

    def toggle_global(self):
        self.global_enabled = (self.switch_var.get() == "on")
        self.status_lbl.configure(
            text="● Активен" if self.global_enabled else "● Неактивен",
            text_color="#4CAF50" if self.global_enabled else "gray"
        )
        self.save_config()

    def update_mode(self):
        self.mode = self.mode_var.get()
        self.save_config()

    def start_capture(self):
        self.capturing = True
        self.key_btn.configure(text="Нажмите...", fg_color="#D97706")

    def set_trigger_key(self, key):
        self.capturing = False
        self.trigger_key = key
        try:
            name = key.name
        except AttributeError:
            name = key.char if hasattr(key, 'char') else str(key)
        self.trigger_key_name = name
        self.key_btn.configure(text=name, fg_color="#555")
        self.save_config()

    def on_press(self, key):
        if self.capturing:
            self.set_trigger_key(key)
            return
        if key == self.trigger_key:
            self.trigger_held = True
            if self.mode == "toggle":
                self.toggle_state = not self.toggle_state

    def on_release(self, key):
        if key == self.trigger_key:
            self.trigger_held = False

    def pixel_loop(self):
        while self.working:
            if self.global_enabled:
                active = (self.trigger_held if self.mode == "hold" else self.toggle_state)
                if active:
                    try:
                        px = pyautogui.pixel(TARGET_COORDS[0], TARGET_COORDS[1])
                        if px == TARGET_PIXEL:
                            pyautogui.click()
                    except:
                        pass
            time.sleep(0.001)

    def save_config(self):
        if not self.save_config_enabled:
            return
        try:
            with open(CONFIG_FILE, 'w') as f:
                f.write(f"key={self.trigger_key_name}\n")
                f.write(f"mode={self.mode}\n")
                f.write(f"enabled={self.global_enabled}\n")
        except:
            pass

    def load_config(self):
        if not os.path.exists(CONFIG_FILE):
            return
        try:
            with open(CONFIG_FILE) as f:
                lines = f.readlines()
            cfg = {}
            for line in lines:
                if '=' in line:
                    k, v = line.strip().split('=', 1)
                    cfg[k] = v

            name = cfg.get('key', 'Shift')
            self.trigger_key_name = name
            if name.lower() == 'shift':
                self.trigger_key = keyboard.Key.shift
            elif name.lower() == 'ctrl':
                self.trigger_key = keyboard.Key.ctrl_l
            elif name.lower() == 'alt':
                self.trigger_key = keyboard.Key.alt_l
            elif len(name) == 1:
                self.trigger_key = keyboard.KeyCode.from_char(name)
            else:
                self.trigger_key = keyboard.Key.shift

            self.mode = cfg.get('mode', 'hold')
            self.mode_var.set(self.mode)

            enabled = cfg.get('enabled', 'False') == 'True'
            self.global_enabled = enabled
            if enabled:
                self.switch_var.set('on')
            else:
                self.switch_var.set('off')
        except:
            pass

    def panic_clean(self):
        self.working = False
        self.global_enabled = False
        self.delete_config_file()
        self.destroy()
        sys.exit(0)

    def safe_exit(self):
        self.working = False
        if self.save_config_enabled:
            self.save_config()
        else:
            self.delete_config_file()
        self.destroy()
        sys.exit(0)


if __name__ == "__main__":
    def run_app():
        app = TriggerApp()
        app.mainloop()

    login = LoginWindow(on_success=run_app)
    login.mainloop()