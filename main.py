"""
PURCHASE PIG REV 1.2, CITO MEDICAL

Release notes (1.1):
- Added "payment method" to file names.

This program is a complete desktop application designed to manage and automate a company's Purchase Order (PO) workflow. 
It acts as a central hub for logging purchases, generating official PO documents, and organizing related files like estimates,
receipts, and packing slips.

Here is a breakdown of its main capabilities and architectural rules:

Core Functionality
Centralized PO Logging: The application provides a user interface to enter purchase details (Project Code, Supplier, Cost, Requester,
Description, etc.) and synchronizes this data directly with a master Google Sheet "PO Log". Note that high-level descriptions 
are kept exclusively in this log and are not pushed to the generated PO documents.

Automated Document Generation (PUSH TO PO): The "PUSH TO PO" button has dual functionality. It pushes entered data to an existing 
PO Google Sheet. However, if no PO Google Sheet exists yet, it seamlessly intercepts the request, creates a new file from a 
predefined Google Drive template, and then fills in the specified cells (shipping, dates, and contact details).

File Management & config.json Paths: The GUI features a 5-column layout with dynamic collapse/expand functionality 
(controlled by large, bold + and - toggle buttons). Four of these panels (PO Document, Estimate, Order Receipt, and Packing Slip) 
manage local files. The "OPEN FOLDER" and "UPLOAD / SAVE" buttons for ALL four of these panels must strictly interface with 
local computer drive paths defined in the config.json file (folder_po_save, folder_estimates, folder_receipts, folder_packing). 
The program automatically renames uploaded files systematically (e.g., attaching the PO number and supplier name) and saves them 
into these specific local folders.

Visual Status Indicators: 
To instantly signal if a generated PO file exists in Google Drive, the header of the PO Document panel dynamically changes color. 
When an entry is selected, it will display as gray (e.g., "PO - 1234") if no document exists, and it will pop to green the moment 
the background Drive search confirms the file has been created.

Advanced Features
AI Data Extraction: Using the Gemini AI model, the program features an "ESTIMATE" panel (located between the PO and Receipt panels) 
and an "ORDER RECEIPT" panel. Both panels can scan uploaded images or PDFs to automatically extract itemized purchase details 
(Quantity, Part Number, Description, Price, etc.) via a shared, dynamic AI extraction method.

Review and Push: After the AI extracts the items from an estimate or receipt, it presents them in a "Review Window" where the user 
can verify or delete rows before automatically pushing the formatted items directly into the Google Sheet PO file. Upon inserting 
the items, the PO Google Sheet will automatically auto-fit the itemized columns and rows ("Fit to Data", specifically targeting the area from cell A16 down to K25 and beyond if extended) to ensure all pushed text cleanly 
fits the allocated space, stretching the document cell height and width as required based on data length.

Network Resilience: The Google API connections are wrapped in automatic retry logic to ensure that temporary network drops 
don't crash the program while reading or writing to the cloud.



"""

import os
import shutil
import tkinter as tk
from tkinter import ttk, messagebox, filedialog
from datetime import datetime
import sys
import webbrowser
import calendar
import glob
import subprocess
import logging
from logging.handlers import RotatingFileHandler
import traceback
import threading
import queue
import re
from typing import Callable, Any, Optional
import numpy as np

from config import ConfigManager, BASE_DIR, INTERNAL_ASSET_DIR
from google_api import GoogleAPIModel
from llm_api import ReceiptParserLLM, GENAI_AVAILABLE

# --- CHECK FOR LIBRARIES ---
try: 
    import fitz
    PDF_PREVIEW_AVAILABLE = True
except ImportError: 
    PDF_PREVIEW_AVAILABLE = False

try: 
    from tkinterdnd2 import TkinterDnD, DND_FILES
    DND_AVAILABLE = True
except ImportError: 
    DND_AVAILABLE = False

try: 
    from PIL import Image, ImageTk
    PIL_AVAILABLE = True
except ImportError: 
    PIL_AVAILABLE = False

# Load config early so the logger has access to the file path
_temp_cm = ConfigManager()

# Logging Setup with Size Limitation (0.5MB max)
LOG_FILE = os.path.join(BASE_DIR, _temp_cm.settings.file_debug_log)
log_handler = RotatingFileHandler(LOG_FILE, maxBytes=500*1024, backupCount=1)
logging.basicConfig(
    handlers=[log_handler],
    level=logging.INFO, 
    format='%(asctime)s - %(levelname)s - %(message)s', 
    datefmt='%Y-%m-%d %H:%M:%S'
)

def handle_exception(exc_type, exc_value, exc_traceback):
    if issubclass(exc_type, KeyboardInterrupt):
        sys.__excepthook__(exc_type, exc_value, exc_traceback)
        return
    # Force print to console so it never fails silently again
    traceback.print_exception(exc_type, exc_value, exc_traceback)
    logging.critical("Uncaught exception", exc_info=(exc_type, exc_value, exc_traceback))
    try:
        if 'app' in globals() and app.root:
             app.root.after(0, lambda: messagebox.showerror("Critical Error", f"An unexpected error occurred.\nSee app_debug.log.\n\nError: {exc_value}"))
    except: pass
sys.excepthook = handle_exception

class ToolTip(object):
    def __init__(self, widget, text='widget info'):
        self.wait_time = 500
        self.wrap_length = 180
        self.widget = widget
        self.text = text
        self.widget.bind("<Enter>", self.enter)
        self.widget.bind("<Leave>", self.leave)
        self.widget.bind("<ButtonPress>", self.leave)
        self.id = None
        self.tw = None
    def enter(self, event=None): self.schedule()
    def leave(self, event=None): self.unschedule(); self.hidetip()
    def schedule(self): self.unschedule(); self.id = self.widget.after(self.wait_time, self.showtip)
    def unschedule(self):
        id = self.id
        self.id = None
        if id: self.widget.after_cancel(id)
    def showtip(self, event=None):
        x = y = 0
        x, y, cx, cy = self.widget.bbox("insert")
        x += self.widget.winfo_rootx() + 25
        y += self.widget.winfo_rooty() + 20
        self.tw = tk.Toplevel(self.widget)
        self.tw.wm_overrideredirect(True)
        self.tw.wm_geometry("+%d+%d" % (x, y))
        label = tk.Label(self.tw, text=self.text, justify='left', background="#ffffe0", relief='solid', borderwidth=1, wraplength=self.wrap_length, font=("Source Code Pro", 9))
        label.pack(ipadx=1)
    def hidetip(self):
        tw = self.tw
        self.tw= None
        if tw: tw.destroy()

class CalendarPicker(tk.Toplevel):
    def __init__(self, parent, callback_func, start_date=None):
        super().__init__(parent)
        self.callback = callback_func
        self.title("Select Date")
        self.geometry("250x250")
        self.resizable(False, False)
        x = parent.winfo_pointerx() - 125
        y = parent.winfo_pointery()
        self.geometry(f"+{x}+{y}")
        self.current_date = start_date if start_date else datetime.now()
        self.year = self.current_date.year
        self.month = self.current_date.month
        self.build_ui()
    def build_ui(self):
        for widget in self.winfo_children(): widget.destroy()
        header = ttk.Frame(self)
        header.pack(fill='x', pady=5)
        ttk.Button(header, text="<", width=3, command=self.prev_month).pack(side='left', padx=10)
        self.lbl_month = ttk.Label(header, text=f"{calendar.month_name[self.month]} {self.year}", font=("Source Code Pro", 10, "bold"))
        self.lbl_month.pack(side='left', expand=True)
        ttk.Button(header, text=">", width=3, command=self.next_month).pack(side='right', padx=10)
        days_frame = ttk.Frame(self)
        days_frame.pack(fill='x', padx=5)
        days = ["Mo", "Tu", "We", "Th", "Fr", "Sa", "Su"]
        for i, day in enumerate(days): ttk.Label(days_frame, text=day, anchor='center', width=4).grid(row=0, column=i, pady=2)
        cal_frame = ttk.Frame(self)
        cal_frame.pack(fill='both', expand=True, padx=5)
        cal = calendar.monthcalendar(self.year, self.month)
        for r, week in enumerate(cal):
            for c, day in enumerate(week):
                if day == 0: ttk.Label(cal_frame, text="", width=4).grid(row=r, column=c)
                else:
                    btn = tk.Button(cal_frame, text=str(day), width=3, relief='flat', bg='white', command=lambda d=day: self.select_date(d))
                    btn.grid(row=r, column=c, padx=1, pady=1)
    def prev_month(self):
        self.month -= 1
        if self.month == 0: self.month, self.year = 12, self.year - 1
        self.build_ui()
    def next_month(self):
        self.month += 1
        if self.month == 13: self.month, self.year = 1, self.year + 1
        self.build_ui()
    def select_date(self, day):
        self.callback(f"{self.year}-{self.month:02d}-{day:02d}")
        self.destroy()

class ReviewWindow(tk.Toplevel):
    def __init__(self, parent, data, on_approve):
        super().__init__(parent)
        self.title("AI Extraction Review")
        self.geometry("800x400")
        self.data = data
        self.on_approve = on_approve
        
        lbl = ttk.Label(self, text="Review extracted items before pushing to PO. Double-click to edit.", font=("Source Code Pro", 12, "bold"))
        lbl.pack(pady=10)

        columns = ("qty", "part_number", "description", "unit_price", "line_total", "revision")
        self.tree = ttk.Treeview(self, columns=columns, show='headings', height=10)
        self.tree.heading("qty", text="Qty")
        self.tree.heading("part_number", text="Part No.")
        self.tree.heading("description", text="Description")
        self.tree.heading("unit_price", text="Unit Price")
        self.tree.heading("line_total", text="Total")
        self.tree.heading("revision", text="Rev")
        
        self.tree.column("qty", width=120, anchor='center')
        self.tree.column("part_number", width=120)
        self.tree.column("description", width=280)
        self.tree.column("unit_price", width=100, anchor='e')
        self.tree.column("line_total", width=100, anchor='e')
        self.tree.column("revision", width=50, anchor='center')
        self.tree.pack(fill=tk.BOTH, expand=True, padx=10)

        for item in self.data:
            rev = str(item.get('revision', '')).strip()
            if rev.lower() in ['null', 'none', 'undefined']: rev = ''
            
            self.tree.insert("", tk.END, values=(
                item.get('qty',''), 
                item.get('part_number',''), 
                item.get('description',''), 
                item.get('unit_price',''), 
                item.get('line_total',''),
                rev
            ))

        btn_frame = ttk.Frame(self)
        btn_frame.pack(fill=tk.X, pady=10, padx=10)
        
        btn_del = ttk.Button(btn_frame, text="Delete Selected Row", command=self.delete_row)
        btn_del.pack(side=tk.LEFT)

        btn_approve = ttk.Button(btn_frame, text="APPROVE & PUSH TO PO", command=self.approve)
        btn_approve.pack(side=tk.RIGHT)

    def delete_row(self):
        selected = self.tree.selection()
        if selected: self.tree.delete(selected[0])

    def approve(self):
        approved_data = []
        for child in self.tree.get_children():
            v = self.tree.item(child, 'values')
            approved_data.append({
                'qty': v[0], 
                'part_number': v[1], 
                'description': v[2], 
                'unit_price': v[3], 
                'line_total': v[4],
                'revision': v[5]
            })
        self.on_approve(approved_data)
        self.destroy()

class PurchaseLoggerGUI:
    def __init__(self, root: tk.Tk):
        self.root = root
        title_suffix = "" if DND_AVAILABLE else " (Drag-and-Drop Disabled)"
        self.root.title(f"Purchase Manager - Pro Edition{title_suffix}")
        self._set_window_icon()
        
        self.root.geometry("1650x1050")

        self.cm = ConfigManager()
        self.cfg = self.cm.settings
        self.api: Optional[GoogleAPIModel] = None
        
        self.task_queue = queue.Queue()
        self.is_running = True
        self.worker_thread = threading.Thread(target=self._worker_loop, daemon=True)
        self.worker_thread.start()

        style = ttk.Style()
        style.theme_use('clam')
        window_bg = "#f0f0f0"
        self.root.configure(bg=window_bg)
        
        main_font = ("Source Code Pro", 10)
        
        # Base ttk configurations
        style.configure(".", font=main_font)
        style.configure("TFrame", background=window_bg)
        style.configure("TLabel", background=window_bg, font=main_font)
        style.configure("TButton", background="#e1e1e1", font=main_font)
        style.configure("TLabelframe", background=window_bg, bordercolor="#999999")
        style.configure("TLabelframe.Label", background=window_bg, font=("Source Code Pro", 10, "bold"))
        style.configure("TEntry", fieldbackground="white", bordercolor="#999999", font=main_font)
        style.configure("TCombobox", fieldbackground="white", bordercolor="#999999", font=main_font)
        style.map('TEntry', fieldbackground=[('disabled', '#f0f0f0')])
        style.map('TCombobox', fieldbackground=[('disabled', '#f0f0f0')])
        
        style.configure("Toggle.TButton", font=("Source Code Pro", 10))

        self.debounce_timer = None
        self.editing_row_index = None
        self.history = {'codes': [], 'types': ["R&D", "Production"], 'suppliers': [], 'requesters': [], 'payments': []}
        self.supplier_db = {}
        
        self.current_po_file_id = None
        self.current_po_url = None
        self.active_po_number = None
        self.log_requestor = None

        self.estimate_path_var = tk.StringVar()
        self.receipt_path_var = tk.StringVar()
        self.receipt_path_var.trace_add("write", self._on_receipt_staged)
        self.packing_slip_path_var = tk.StringVar()
        self.po_panel_supplier_var = tk.StringVar()
        
        self.staged_receipt = None
        
        self.tk_preview_estimate = None
        self.tk_preview_receipt = None
        self.tk_preview_packing = None
        self.tk_preview_pages = {'estimate': [], 'receipt': [], 'packing': []}
        
        self._build_ui(window_bg)
        
        self.root.protocol("WM_DELETE_WINDOW", self.on_closing)
        self.check_for_updates()
        self.root.after(100, self.initialize_api)

    def _set_window_icon(self):
        candidates = [
            os.path.join(INTERNAL_ASSET_DIR, "images", "purchase_pig.ico"),
            os.path.join(BASE_DIR, "images", "purchase_pig.ico"),
            os.path.join(INTERNAL_ASSET_DIR, "purchase_pig.ico"),
            os.path.join(BASE_DIR, "purchase_pig.ico"),
        ]
        for path in candidates:
            if not os.path.exists(path):
                continue
            try:
                self.root.iconbitmap(path)
            except Exception:
                pass
            if PIL_AVAILABLE:
                try:
                    img = Image.open(path)
                    self._window_icon = ImageTk.PhotoImage(img)
                    self.root.iconphoto(True, self._window_icon)
                except Exception:
                    pass
            return

    def on_closing(self):
        if getattr(self, 'staged_receipt', None):
            ans = messagebox.askyesnocancel("Unsaved Receipt", "You have an unsaved receipt staged in memory.\n\nDo you want to save it (Populate PO Log) before closing?")
            if ans is True:
                self.upload_receipt()
                return # Abort close for now, let it save
            elif ans is None:
                return # Cancel close
            else:
                self.staged_receipt = None # Discard and proceed
                
        self.is_running = False
        self.task_queue.put(None) 
        self.root.destroy()

    def _worker_loop(self):
        while self.is_running:
            task = self.task_queue.get()
            if task is None: break
            
            target_func, callback_func = task
            try:
                res = target_func()
                if self.is_running:
                    # Wrap the callback execution so unhandled exceptions don't crash silently 
                    # and we can reliably clear the busy state
                    def _safe_callback(cb=callback_func, r=res):
                        try:
                            cb(r, None)
                        except Exception as cb_err:
                            logging.error(f"Async callback failed: {cb_err}", exc_info=True)
                            self.toggle_busy_state(False)
                    self.root.after(0, _safe_callback)
            except Exception as e:
                logging.error(f"Async task failed: {e}", exc_info=True)
                if self.is_running:
                    def _safe_err_callback(cb=callback_func, err=e):
                        try:
                            cb(None, err)
                        except Exception as cb_err:
                            logging.error(f"Async error callback failed: {cb_err}", exc_info=True)
                            self.toggle_busy_state(False)
                    self.root.after(0, _safe_err_callback)
            finally:
                self.task_queue.task_done()

    def run_async(self, target_func: Callable, callback_func: Callable):
        self.task_queue.put((target_func, callback_func))

    def toggle_busy_state(self, busy=True):
        self.root.config(cursor='watch' if busy else '')
        always_interactive = [self.btn_submit, self.btn_search, self.btn_open_log]
        attach_buttons = [
            self.btn_browse_estimate, self.btn_upload_estimate,
            self.btn_browse_receipt, self.btn_upload_receipt,
            self.btn_browse_packing, self.btn_upload_packing,
        ]
        drive_buttons = [self.btn_push_po, self.btn_pull_po, self.btn_open_browser]
        ai_buttons = [self.btn_ai_extract_est, self.btn_ai_extract_rec]

        if busy:
            for btn in always_interactive + attach_buttons + drive_buttons + ai_buttons + [self.btn_open_materials_log]:
                try: btn.config(state='disabled')
                except: pass
            
            try: self.list_recent.config(state='disabled')
            except: pass
            
            self.progress.pack(side=tk.RIGHT, padx=(0, 10))
            self.progress.start(10)
        else:
            for btn in always_interactive + [self.btn_open_materials_log]:
                try: btn.config(state='normal')
                except: pass
            
            po_loaded = bool(self.active_po_number)
            for btn in attach_buttons:
                try: btn.config(state='normal' if po_loaded else 'disabled')
                except: pass
            drive_loaded = bool(self.current_po_file_id)
            for btn in drive_buttons:
                try: btn.config(state='normal' if drive_loaded else 'disabled')
                except: pass
            if po_loaded:
                if getattr(self.estimate_preview_label, 'target_file', None):
                    self.btn_ai_extract_est.config(state='normal')
                if getattr(self.receipt_preview_label, 'target_file', None):
                    self.btn_ai_extract_rec.config(state='normal')
            
            try: self.list_recent.config(state='normal')
            except: pass
            
            self.progress.stop()
            self.progress.pack_forget()

    def check_for_updates(self):
        import os, re
        CURRENT_VERSION = "1.0.0.0" # fallback
        try:
            # Try to read version from version_info.txt
            version_file = os.path.join(os.path.dirname(__file__), 'version_info.txt')
            if os.path.exists(version_file):
                with open(version_file, 'r', encoding='utf-8') as f:
                    content = f.read()
                    match = re.search(r"FileVersion',\s*'([\d\.]+)'", content)
                    if match:
                        CURRENT_VERSION = match.group(1)
                    else:
                        # try filevers
                        match2 = re.search(r"filevers=\((\d+),\s*(\d+),\s*(\d+),\s*(\d+)\)", content)
                        if match2:
                            CURRENT_VERSION = f"{match2.group(1)}.{match2.group(2)}.{match2.group(3)}.{match2.group(4)}"
        except Exception as e:
            logging.warning(f"Failed to read version_info.txt: {e}")

        repo = getattr(self.cfg, 'github_repo', '').strip()
        
        if not repo:
            logging.info("Update check skipped: No github_repo configured in config.json")
            return
            
        def _check():
            import urllib.request
            import urllib.error
            import json
            
            api_url = f"https://api.github.com/repos/{repo}/releases/latest"
            try:
                req = urllib.request.Request(api_url, headers={'User-Agent': 'PurchasePig-Updater'})
                with urllib.request.urlopen(req, timeout=5) as response:
                    data = json.loads(response.read().decode())
                    latest_tag = data.get('tag_name', '').lstrip('v')
                    
                    if latest_tag:
                        try:
                            # Compare semantic versions (e.g. 1.4.0.1 > 1.4.0.0)
                            latest_tuple = tuple(map(int, latest_tag.split('.')))
                            current_tuple = tuple(map(int, CURRENT_VERSION.split('.')))
                            is_newer = latest_tuple > current_tuple
                        except Exception:
                            # Fallback if tags are not purely dotted numbers
                            is_newer = latest_tag != CURRENT_VERSION

                        if is_newer:
                            # Find the .exe asset
                            download_url = None
                            for asset in data.get('assets', []):
                                if asset['name'].endswith('.exe'):
                                    download_url = asset['browser_download_url']
                                    break
                            return latest_tag, download_url
            except Exception as e:
                logging.warning(f"Failed to check for updates from {repo}: {e}")
            return None, None
            
        def _prompt(res, err):
            if err or not res: 
                return
                
            latest_tag, download_url = res
            if not latest_tag or not download_url: 
                return
            
            ans = messagebox.askyesno(
                "Update Available", 
                f"A new version of Purchase PIG (v{latest_tag}) is available.\n\nDo you want to download and install it now?"
            )
            if ans:
                self.status_var.set(f"Downloading v{latest_tag}...")
                self.toggle_busy_state(True)
                
                def _download_and_run():
                    import tempfile
                    import urllib.request
                    import subprocess
                    import os
                    
                    try:
                        temp_dir = tempfile.gettempdir()
                        installer_path = os.path.join(temp_dir, f"PurchasePig_Setup_v{latest_tag}.exe")
                        
                        req = urllib.request.Request(download_url, headers={'User-Agent': 'PurchasePig-Updater'})
                        with urllib.request.urlopen(req, timeout=30) as response:
                            with open(installer_path, 'wb') as f:
                                f.write(response.read())
                                
                        subprocess.Popen([installer_path, '/VERYSILENT', '/SUPPRESSMSGBOXES', '/NORESTART'])
                        return True
                    except Exception as e:
                        logging.error(f"Failed to download or run installer: {e}")
                        return False
                        
                def _download_done(success, dl_err):
                    if success:
                        self.on_closing()
                    else:
                        self.toggle_busy_state(False)
                        messagebox.showerror("Update Error", "Failed to download or start the update.")
                        self.status_var.set("Update failed.")
                        
                self.run_async(_download_and_run, _download_done)
            else:
                self.status_var.set("Update skipped.")

        # Run the check via background thread so it doesn't block UI loading
        self.run_async(_check, _prompt)

    def initialize_api(self):
        self.toggle_busy_state(True)
        self.status_var.set("Authenticating Google API...")
        def _auth(): return GoogleAPIModel()
        def _auth_done(api, err):
            if err:
                self.status_var.set("Offline / Auth Error")
                messagebox.showerror("Auth Error", str(err))
                self.toggle_busy_state(False)
            else:
                self.api = api
                self.load_sheet_history()
        self.run_async(_auth, _auth_done)

    def _build_ui(self, window_bg):
        self.main_wrapper = ttk.Frame(self.root)
        self.main_wrapper.pack(fill=tk.BOTH, expand=True)

        self.canvas = tk.Canvas(self.main_wrapper, bg=window_bg, highlightthickness=0)
        self.v_scroll = ttk.Scrollbar(self.main_wrapper, orient="vertical", command=self.canvas.yview)
        self.h_scroll = ttk.Scrollbar(self.main_wrapper, orient="horizontal", command=self.canvas.xview)
        
        self.canvas.configure(yscrollcommand=self.v_scroll.set, xscrollcommand=self.h_scroll.set)
        
        self.v_scroll.pack(side=tk.RIGHT, fill=tk.Y)
        self.h_scroll.pack(side=tk.BOTTOM, fill=tk.X)
        self.canvas.pack(side=tk.LEFT, fill=tk.BOTH, expand=True)

        self.main_frame = ttk.Frame(self.canvas)
        self.canvas_window = self.canvas.create_window((0, 0), window=self.main_frame, anchor="nw")

        self.main_frame.bind("<Configure>", lambda e: self.canvas.configure(scrollregion=self.canvas.bbox("all")))
        
        def on_canvas_configure(event):
            req_w = self.main_frame.winfo_reqwidth()
            req_h = self.main_frame.winfo_reqheight()
            self.canvas.itemconfig(self.canvas_window, width=max(event.width, req_w), height=max(event.height, req_h))
        self.canvas.bind("<Configure>", on_canvas_configure)

        def _on_mousewheel(event):
            delta = int(-1 * event.delta) if sys.platform == "darwin" else int(-1 * (event.delta / 120))
            over = None
            try:
                over = self.root.winfo_containing(event.x_root, event.y_root)
            except Exception:
                pass
            if over is not None and hasattr(self, "list_recent") and str(over) == str(self.list_recent):
                self.list_recent.yview_scroll(delta, "units")
            else:
                self.canvas.yview_scroll(delta, "units")
        self.canvas.bind_all("<MouseWheel>", _on_mousewheel)

        self.top_frame = ttk.Frame(self.main_frame, padding="10")
        self.top_frame.pack(side=tk.TOP, fill=tk.X)

        self.status_frame = ttk.Frame(self.main_frame, padding="5")
        self.status_frame.pack(side=tk.BOTTOM, fill=tk.X)
        self.status_var = tk.StringVar(value="Initializing...")
        
        self.rev_lbl = ttk.Label(self.status_frame, text="PROJECT: PURCHASE PIG, REV 1.4", font=("Source Code Pro", 10, "bold"))
        self.rev_lbl.pack(side=tk.LEFT, padx=(5, 10))
        ToolTip(self.rev_lbl, 'REV 1.4: Refactored document handling, Google Sheets caching fixes, listbox optimizations, and improved logging.')
        
        self.lbl_status = ttk.Label(self.status_frame, textvariable=self.status_var, foreground="blue", font=("Source Code Pro", 15), anchor="center")
        self.lbl_status.pack(side=tk.LEFT, fill=tk.X, expand=True)
        
        self.progress = ttk.Progressbar(self.status_frame, mode='indeterminate')

        self.bottom_frame = ttk.Frame(self.main_frame, padding="10")
        self.bottom_frame.pack(side=tk.TOP, fill=tk.BOTH, expand=True)
        
        box_style = {"bg": window_bg, "highlightbackground": "#888888", "highlightthickness": 1}

        self.bottom_frame.grid_rowconfigure(0, weight=1)

        self.box_log = tk.Frame(self.bottom_frame, **box_style)
        self.box_po = tk.Frame(self.bottom_frame, **box_style)
        self.box_estimate = tk.Frame(self.bottom_frame, **box_style)
        self.box_receipt = tk.Frame(self.bottom_frame, **box_style)
        self.box_packing = tk.Frame(self.bottom_frame, **box_style)
        
        self.expanded_boxes = [self.box_log, self.box_po, self.box_estimate, self.box_receipt, self.box_packing]

        self.inner_log = ttk.Frame(self.box_log, padding=15)
        self.inner_log.pack(fill=tk.BOTH, expand=True)
        self.inner_po = ttk.Frame(self.box_po, padding=15)
        self.inner_po.pack(fill=tk.BOTH, expand=True)
        self.inner_estimate = ttk.Frame(self.box_estimate, padding=15)
        self.inner_estimate.pack(fill=tk.BOTH, expand=True)
        self.inner_receipt = ttk.Frame(self.box_receipt, padding=15)
        self.inner_receipt.pack(fill=tk.BOTH, expand=True)
        self.inner_packing = ttk.Frame(self.box_packing, padding=15)
        self.inner_packing.pack(fill=tk.BOTH, expand=True)

        self.head_font = ("Source Code Pro", 16, "bold")
        
        self.logo_label = ttk.Label(self.top_frame, anchor="center")
        self.logo_label.pack(side=tk.TOP, pady=5)

        logo_path = getattr(self.cm, 'logo_path', os.path.join(BASE_DIR, 'Cito_White.jpg'))
        if PIL_AVAILABLE and os.path.exists(logo_path):
            try:
                img = Image.open(logo_path)
                w_percent = (160 / float(img.size[0]))
                h_size = int((float(img.size[1]) * float(w_percent)))
                self.logo_tk = ImageTk.PhotoImage(img.resize((160, h_size), Image.Resampling.LANCZOS))
                self.logo_label.config(image=self.logo_tk)
            except: pass

        self._build_log_panel()
        self._build_po_panel()
        self._build_estimate_panel()
        self._build_receipt_panel()
        self._build_packing_panel()

        self.widget_map = {
            self.box_code: 'codes', self.box_type: 'types',
            self.box_req: 'requesters', self.box_pay: 'payments'
        }

        # Startup default: Only PO LOG is expanded, all others collapsed
        self.col_states = [True, False, False, False, False]
        
        self._refresh_columns()

    def _refresh_columns(self):
        for i in range(5):
            if self.col_states[i]:
                self.expanded_boxes[i].grid(row=0, column=i, sticky="nsew", padx=2, pady=5)
                self.bottom_frame.grid_columnconfigure(i, weight=1, uniform="equal_cols")
                if hasattr(self, 'toggle_buttons'):
                    self.toggle_buttons[i].state(['pressed'])
            else:
                self.expanded_boxes[i].grid_remove()
                self.bottom_frame.grid_columnconfigure(i, weight=0, uniform="")
                if hasattr(self, 'toggle_buttons'):
                    self.toggle_buttons[i].state(['!pressed'])

    def toggle_column(self, col_index):
        # Prevent collapsing if it's the only visible column
        if self.col_states[col_index] and sum(self.col_states) <= 1:
            return
            
        # Warn if leaving the receipt panel (index 3) and there's a staged receipt
        if col_index == 3 and self.col_states[col_index] and getattr(self, 'staged_receipt', None):
            ans = messagebox.askyesnocancel("Unsaved Receipt", "You have an unsaved receipt staged in memory.\n\nDo you want to save it (Populate PO Log) before hiding the receipt panel?")
            if ans is True:
                self.upload_receipt()
                return
            elif ans is None:
                return
            else:
                self.staged_receipt = None
                self.receipt_path_var.set("")
            
        self.col_states[col_index] = not self.col_states[col_index]
        self._refresh_columns()

    def _build_log_panel(self):
        header_frm = ttk.Frame(self.inner_log)
        header_frm.grid(row=0, column=0, columnspan=2, sticky="ew", pady=(0, 20))
        
        titles = ["PO LOG", "PO DOC", "QUOTES RECEIVED", "RECEIPT", "PACKING LIST"]

        self.toggle_buttons = []
        
        # Configure a generic toggle style that fits with the rest of the app
        style = ttk.Style()
        style.configure("Toggle.TButton", font=("Source Code Pro", 10, "bold"))
        
        for i, title in enumerate(titles):
            header_frm.grid_columnconfigure(i, weight=1, uniform="equal_cols")
            
            btn = ttk.Button(
                header_frm, 
                text=title, 
                style="Toggle.TButton",
                command=lambda idx=i: self.toggle_column(idx)
            )
            btn.grid(row=0, column=i, sticky="ew", padx=2, pady=(0, 5))
            self.toggle_buttons.append(btn)
        
        # We need to manually set the states for the initial render here since we moved it
        for i in range(5):
            self.toggle_buttons[i].state(['pressed'])

        def create_field(label_text, row, field_type='combo'):
            ttk.Label(self.inner_log, text=label_text).grid(row=row+1, column=0, sticky=tk.W, pady=5)
            if field_type == 'combo':
                box = ttk.Combobox(self.inner_log, width=28)
                box.bind('<KeyRelease>', self.check_input)
                if label_text == "Supplier:": box.bind('<<ComboboxSelected>>', self.on_supplier_selected)
            else:
                box = ttk.Entry(self.inner_log, width=30)
            box.grid(row=row+1, column=1, pady=5, sticky="ew")
            return box

        self.inner_log.columnconfigure(1, weight=1)
        self.box_code = create_field("Project Code:", 0, 'combo')
        self.box_type = create_field("Type:", 1, 'combo')
        self.box_supplier = create_field("Supplier:", 2, 'combo')
        self.box_desc = create_field("Description:", 3, 'entry')
        self.box_cost = create_field("Cost:", 4, 'entry')
        self.box_req = create_field("Requestor:", 5, 'combo')
        self.box_pay = create_field("Payment Method:", 6, 'combo')
        self.box_pay['values'] = ["debit card", "credit card", "account", "other", "N/A"]
        self.box_comment = create_field("Comment:", 7, 'entry')

        self.btn_submit = ttk.Button(self.inner_log, text="PUSH TO PO LOG", command=self.submit_data)
        self.btn_submit.grid(row=9, column=0, columnspan=2, pady=(15, 5))
        ToolTip(self.btn_submit, "Save or update this entry in the Google Sheet PO Log.")

        search_frame = ttk.LabelFrame(self.inner_log, text="Edit Existing PO", padding=10)
        search_frame.grid(row=11, column=0, columnspan=2, sticky="ew", pady=(15, 0))
        ttk.Label(search_frame, text="PO # to Edit:").grid(row=0, column=0, padx=5, sticky="w")
        self.box_search_id = ttk.Entry(search_frame, width=15)
        self.box_search_id.grid(row=0, column=1, padx=5, sticky="w")
        self.box_search_id.bind('<Return>', lambda e: self.search_po())

        btn_frm = ttk.Frame(search_frame)
        btn_frm.grid(row=1, column=0, columnspan=2, pady=(10,0))
        
        self.btn_search = ttk.Button(btn_frm, text="PULL FROM PO LOG", width=18, command=self.search_po)
        self.btn_search.pack(side=tk.LEFT, padx=(0, 5))
        ToolTip(self.btn_search, "Retrieve an existing PO from the Google Sheet.")
        
        self.btn_clear = ttk.Button(btn_frm, text="CLEAR/NEW", width=12, command=self.clear_form)
        self.btn_clear.pack(side=tk.LEFT, padx=(5, 0))
        ToolTip(self.btn_clear, "Clear the form to start a new PO.")
        
        self.btn_open_log = ttk.Button(btn_frm, text="OPEN PO LOG", width=15, command=self.open_po_log_sheet)
        self.btn_open_log.pack(side=tk.LEFT, padx=(5, 0))
        ToolTip(self.btn_open_log, "Open the master PO Log Google Sheet in your browser.")

        self.recent_frame = ttk.LabelFrame(self.inner_log, text="All Entries - Click to Edit", padding=10)
        self.recent_frame.grid(row=12, column=0, columnspan=2, sticky="nsew", pady=(15, 10))
        list_container = ttk.Frame(self.recent_frame)
        list_container.pack(fill=tk.BOTH, expand=True)
        scrollbar = ttk.Scrollbar(list_container, orient="vertical")
        self.list_recent = tk.Listbox(list_container, height=8, font=("Source Code Pro", 9), activestyle='none', relief="solid", yscrollcommand=scrollbar.set, exportselection=False)
        scrollbar.config(command=self.list_recent.yview)
        scrollbar.pack(side=tk.RIGHT, fill=tk.Y)
        self.list_recent.pack(side=tk.LEFT, fill=tk.BOTH, expand=True)
        self.list_recent.bind('<<ListboxSelect>>', self.on_recent_click)
        self.list_recent.bind('<Up>', self._move_recent_selection)
        self.list_recent.bind('<Down>', self._move_recent_selection)

    def _build_po_panel(self):
        header_frm = ttk.Frame(self.inner_po)
        header_frm.pack(side=tk.TOP, fill=tk.X, pady=(0, 20))
        self.lbl_head_po = ttk.Label(header_frm, text="PO", font=self.head_font, foreground="black")
        self.lbl_head_po.pack(side=tk.LEFT, expand=True)
        
        self.right_form_frame = ttk.LabelFrame(self.inner_po, text="Shipping & Contact Details", padding=15, height=540)
        self.right_form_frame.pack_propagate(False)
        self.right_form_frame.pack(side=tk.TOP, fill=tk.BOTH, expand=False, pady=0)
        self.right_form_frame.columnconfigure(1, weight=1)

        self.extra_inputs = {}
        self.date_button = None
        ttk.Label(self.right_form_frame, text="Supplier:").grid(row=0, column=0, sticky="w", pady=5)
        self.box_po_supplier = ttk.Entry(self.right_form_frame, width=25, textvariable=self.po_panel_supplier_var, state='disabled')
        self.box_po_supplier.grid(row=0, column=1, pady=5, padx=5, sticky="ew")

        def add_right_row(label, var_key, row, widget_type="entry", values=None):
            ttk.Label(self.right_form_frame, text=label).grid(row=row, column=0, sticky="w", pady=5)
            if widget_type == "date":
                frm = ttk.Frame(self.right_form_frame)
                frm.grid(row=row, column=1, pady=5, padx=5, sticky="ew")
                box = ttk.Entry(frm, width=20, state='disabled')
                box.pack(side='left', fill=tk.X, expand=True)
                btn = ttk.Button(frm, text="▼", width=3, state='disabled', command=lambda: self.open_calendar(box))
                btn.pack(side='left', padx=(2, 0))
                self.extra_inputs[var_key] = box
                self.date_button = btn
                return box
            if widget_type == "combo":
                box = ttk.Combobox(self.right_form_frame, values=values, width=25, state='disabled')
            else:
                box = ttk.Entry(self.right_form_frame, width=25, state='disabled')
            box.grid(row=row, column=1, pady=5, padx=5, sticky="ew")
            self.extra_inputs[var_key] = box
            return box

        add_right_row("Due Date (YYYY-MM-DD):", "D4", 1, "date")
        add_right_row("Shipping Instructions:", "D5", 2, "combo", ["OVERNIGHT", "2 DAY", "3 DAY", "GROUND", "PICKUP", "FREIGHT"])
        add_right_row("Confirmation #:", "D6", 3)
        add_right_row("Contact Name:", "D9", 4)
        add_right_row("Street Address:", "D10", 5)
        add_right_row("City / State / Zip:", "D11", 6)
        add_right_row("Phone No:", "D12", 7)
        add_right_row("Email:", "D13", 8)

        btn_container = ttk.Frame(self.inner_po)
        btn_container.pack(side=tk.BOTTOM, pady=(0, 5), fill=tk.X)
        btn_container.columnconfigure(0, weight=1)
        btn_container.columnconfigure(1, weight=1)
        btn_container.rowconfigure(0, minsize=40)
        btn_container.rowconfigure(1, minsize=40)

        self.btn_push_po = ttk.Button(btn_container, text="PUSH TO PO", command=self.update_sheet_details, state='disabled')
        self.btn_push_po.grid(row=0, column=0, sticky="ew", pady=3, padx=(0, 2))
        ToolTip(self.btn_push_po, "Write these details directly into the Google Docs PO file.")
        
        self.btn_pull_po = ttk.Button(btn_container, text="PULL FROM PO", command=self.pull_po_details, state='disabled')
        self.btn_pull_po.grid(row=0, column=1, sticky="ew", pady=3, padx=(2, 0))
        ToolTip(self.btn_pull_po, "Import details from the existing Google Docs PO file.")

        self.btn_open_browser = ttk.Button(btn_container, text="OPEN PO", command=self.open_browser_link, state='disabled')
        self.btn_open_browser.grid(row=1, column=0, sticky="ew", pady=3, padx=(0, 2))
        ToolTip(self.btn_open_browser, "Open the generated PO document in your web browser.")
        
        self.btn_open_po_folder = ttk.Button(btn_container, text="OPEN FOLDER", command=lambda: self.open_local_folder(self.cm.po_folder))
        self.btn_open_po_folder.grid(row=1, column=1, sticky="ew", pady=3, padx=(2, 0))
        ToolTip(self.btn_open_po_folder, "Open the local folder where POs are stored.")

    def _build_estimate_panel(self):
        header_frm = ttk.Frame(self.inner_estimate)
        header_frm.pack(side=tk.TOP, fill=tk.X, pady=(0, 20))
        self.lbl_head_estimate = ttk.Label(header_frm, text="QUOTES RECEIVED", font=self.head_font, foreground="black")
        self.lbl_head_estimate.pack(side=tk.LEFT, expand=True)
        
        dnd_text = " (Drag & Drop Supported)" if DND_AVAILABLE else ""
        self.estimate_frame = ttk.LabelFrame(self.inner_estimate, text=f"Attach File{dnd_text}", padding=15, height=130)
        self.estimate_frame.pack_propagate(False)
        self.estimate_frame.pack(side=tk.TOP, fill=tk.X, pady=(0, 10))
        
        self.entry_estimate_path = ttk.Entry(self.estimate_frame, textvariable=self.estimate_path_var, state='readonly')
        self.entry_estimate_path.pack(fill=tk.X, pady=(0, 10))
        btn_frame_1 = ttk.Frame(self.estimate_frame)
        btn_frame_1.pack(fill=tk.X)
        for col in range(3):
            btn_frame_1.columnconfigure(col, weight=1, uniform="est_attach")
        btn_frame_1.rowconfigure(0, minsize=40)
        
        self.btn_browse_estimate = ttk.Button(btn_frame_1, text="BROWSE", command=lambda: self.browse_file(self.estimate_path_var), state='disabled')
        self.btn_browse_estimate.grid(row=0, column=0, sticky="nsew", padx=(0, 3), pady=2)
        ToolTip(self.btn_browse_estimate, "Select a local estimate file.")
        
        self.btn_upload_estimate = ttk.Button(btn_frame_1, text="UPLOAD/SAVE", command=self.upload_estimate, state='disabled')
        self.btn_upload_estimate.grid(row=0, column=1, sticky="nsew", padx=3, pady=2)
        ToolTip(self.btn_upload_estimate, "Rename and save the estimate file locally.")
        
        self.estimate_preview_container = tk.Frame(self.inner_estimate, width=350, height=400, bg="#e0e0e0")
        self.estimate_preview_container.pack_propagate(False)
        self.estimate_preview_container.pack(side=tk.TOP, padx=5, pady=5)
        self.estimate_preview_label = ttk.Label(self.estimate_preview_container, text="No Preview Available", background="#e0e0e0", anchor="center")
        self.estimate_preview_label.pack(fill=tk.BOTH, expand=True)

        btn_container = ttk.Frame(self.inner_estimate)
        btn_container.pack(side=tk.BOTTOM, pady=(0, 5), fill=tk.X)
        btn_container.columnconfigure(0, weight=1)
        btn_container.rowconfigure(0, minsize=40)
        btn_container.rowconfigure(1, minsize=40)

        self.btn_ai_extract_est = ttk.Button(btn_container, text="AI EXTRACT ITEMS", command=lambda: self.extract_document_ai(self.estimate_preview_label, "estimate"), state='disabled')
        self.btn_ai_extract_est.grid(row=0, column=0, sticky="ew", pady=3)
        ToolTip(self.btn_ai_extract_est, "Uses AI to scan the estimate and map items to PO columns.")

        self.btn_open_estimate_folder = ttk.Button(btn_container, text="OPEN FOLDER", command=lambda: self.open_local_folder(self.cm.estimate_folder))
        self.btn_open_estimate_folder.grid(row=1, column=0, sticky="ew", pady=3)
        ToolTip(self.btn_open_estimate_folder, "Open the local folder where estimates are saved.")

        if DND_AVAILABLE:
            for widget in [self.entry_estimate_path, self.estimate_frame, self.inner_estimate]:
                widget.drop_target_register(DND_FILES)
                widget.dnd_bind('<<Drop>>', lambda e: self.handle_drop(e, self.estimate_path_var))

    def _build_receipt_panel(self):
        header_frm = ttk.Frame(self.inner_receipt)
        header_frm.pack(side=tk.TOP, fill=tk.X, pady=(0, 20))
        self.lbl_head_receipt = ttk.Label(header_frm, text="ORDER RECEIPT", font=self.head_font, foreground="black")
        self.lbl_head_receipt.pack(side=tk.LEFT, expand=True)
        
        dnd_text = " (Drag & Drop Supported)" if DND_AVAILABLE else ""
        self.receipt_frame = ttk.LabelFrame(self.inner_receipt, text=f"Attach File{dnd_text}", padding=15, height=130)
        self.receipt_frame.pack_propagate(False)
        self.receipt_frame.pack(side=tk.TOP, fill=tk.X, pady=(0, 10))
        
        self.entry_receipt_path = ttk.Entry(self.receipt_frame, textvariable=self.receipt_path_var, state='readonly')
        self.entry_receipt_path.pack(fill=tk.X, pady=(0, 10))
        btn_frame_1 = ttk.Frame(self.receipt_frame)
        btn_frame_1.pack(fill=tk.X)
        for col in range(3):
            btn_frame_1.columnconfigure(col, weight=1, uniform="rec_attach")
        btn_frame_1.rowconfigure(0, minsize=40)
        
        self.btn_browse_receipt = ttk.Button(btn_frame_1, text="BROWSE", command=lambda: self.browse_file(self.receipt_path_var), state='disabled')
        self.btn_browse_receipt.grid(row=0, column=0, sticky="nsew", padx=(0, 3), pady=2)
        ToolTip(self.btn_browse_receipt, "Select a local receipt file.")
        
        self.btn_upload_receipt = ttk.Button(btn_frame_1, text="Populate PO Log", command=self.upload_receipt, state='disabled')
        self.btn_upload_receipt.grid(row=0, column=1, sticky="nsew", padx=3, pady=2)
        ToolTip(self.btn_upload_receipt, "Rename and save the receipt file locally. Push receipt data to PO log.")
        
        self.receipt_preview_container = tk.Frame(self.inner_receipt, width=350, height=400, bg="#e0e0e0")
        self.receipt_preview_container.pack_propagate(False)
        self.receipt_preview_container.pack(side=tk.TOP, padx=5, pady=5)
        self.receipt_preview_label = ttk.Label(self.receipt_preview_container, text="No Preview Available", background="#e0e0e0", anchor="center")
        self.receipt_preview_label.pack(fill=tk.BOTH, expand=True)

        btn_container = ttk.Frame(self.inner_receipt)
        btn_container.pack(side=tk.BOTTOM, pady=(0, 5), fill=tk.X)
        btn_container.columnconfigure(0, weight=1)
        btn_container.rowconfigure(0, minsize=40)
        btn_container.rowconfigure(1, minsize=40)
        btn_container.rowconfigure(2, minsize=40)

        self.btn_ai_extract_rec = ttk.Button(btn_container, text="EXTRACT PO DATA", command=lambda: self.extract_document_ai(self.receipt_preview_label, "receipt"), state='disabled')
        self.btn_ai_extract_rec.grid(row=0, column=0, sticky="ew", pady=3)
        ToolTip(self.btn_ai_extract_rec, "Uses AI to scan the receipt and map items to PO columns.")
        
        self.btn_open_receipt_folder = ttk.Button(btn_container, text="OPEN FOLDER", command=lambda: self.open_local_folder(self.cm.receipt_folder))
        self.btn_open_receipt_folder.grid(row=1, column=0, sticky="ew", pady=3)
        ToolTip(self.btn_open_receipt_folder, "Open the local folder where receipts are saved.")

        if DND_AVAILABLE:
            for widget in [self.entry_receipt_path, self.receipt_frame, self.inner_receipt]:
                widget.drop_target_register(DND_FILES)
                widget.dnd_bind('<<Drop>>', lambda e: self.handle_drop(e, self.receipt_path_var))

    def _build_packing_panel(self):
        header_frm = ttk.Frame(self.inner_packing)
        header_frm.pack(side=tk.TOP, fill=tk.X, pady=(0, 20))
        self.lbl_head_packing = ttk.Label(header_frm, text="PACKING LIST", font=self.head_font, foreground="black")
        self.lbl_head_packing.pack(side=tk.LEFT, expand=True)
        
        dnd_text = " (Drag & Drop Supported)" if DND_AVAILABLE else ""
        self.packing_frame = ttk.LabelFrame(self.inner_packing, text=f"Attach File{dnd_text}", padding=15, height=130)
        self.packing_frame.pack_propagate(False)
        self.packing_frame.pack(side=tk.TOP, fill=tk.X, pady=(0, 10))
        
        self.entry_packing_path = ttk.Entry(self.packing_frame, textvariable=self.packing_slip_path_var, state='readonly')
        self.entry_packing_path.pack(fill=tk.X, pady=(0, 10))
        btn_frame_2 = ttk.Frame(self.packing_frame)
        btn_frame_2.pack(fill=tk.X)
        for col in range(3):
            btn_frame_2.columnconfigure(col, weight=1, uniform="pack_attach")
        btn_frame_2.rowconfigure(0, minsize=40)
        
        self.btn_browse_packing = ttk.Button(btn_frame_2, text="BROWSE", command=lambda: self.browse_file(self.packing_slip_path_var), state='disabled')
        self.btn_browse_packing.grid(row=0, column=0, sticky="nsew", padx=(0, 3), pady=2)
        ToolTip(self.btn_browse_packing, "Select a local packing slip file.")
        
        self.btn_upload_packing = ttk.Button(btn_frame_2, text="UPLOAD/SAVE", command=self.upload_packing_slip, state='disabled')
        self.btn_upload_packing.grid(row=0, column=1, sticky="nsew", padx=3, pady=2)
        ToolTip(self.btn_upload_packing, "Rename and save the packing slip file locally.")
        
        self.packing_preview_container = tk.Frame(self.inner_packing, width=350, height=400, bg="#e0e0e0")
        self.packing_preview_container.pack_propagate(False)
        self.packing_preview_container.pack(side=tk.TOP, padx=5, pady=5)
        self.packing_preview_label = ttk.Label(self.packing_preview_container, text="No Preview Available", background="#e0e0e0", anchor="center")
        self.packing_preview_label.pack(fill=tk.BOTH, expand=True)

        btn_container = ttk.Frame(self.inner_packing)
        btn_container.pack(side=tk.BOTTOM, pady=(0, 5), fill=tk.X)
        btn_container.columnconfigure(0, weight=1)
        btn_container.rowconfigure(0, minsize=40)
        btn_container.rowconfigure(1, minsize=40)

        self.btn_open_materials_log = ttk.Button(btn_container, text="OPEN MATERIALS LOG", command=self.open_materials_log)
        self.btn_open_materials_log.grid(row=0, column=0, sticky="ew", pady=3)
        ToolTip(self.btn_open_materials_log, "Open the Materials Receiving Log Google Sheet.")

        self.btn_open_packing_folder = ttk.Button(btn_container, text="OPEN FOLDER", command=lambda: self.open_local_folder(self.cm.packing_folder))
        self.btn_open_packing_folder.grid(row=1, column=0, sticky="ew", pady=3)
        ToolTip(self.btn_open_packing_folder, "Open the local folder where packing slips are saved.")

        if DND_AVAILABLE:
            for widget in [self.entry_packing_path, self.packing_frame, self.inner_packing]:
                widget.drop_target_register(DND_FILES)
                widget.dnd_bind('<<Drop>>', lambda e: self.handle_drop(e, self.packing_slip_path_var))

    def load_sheet_history(self, center_pid=None):
        self.status_var.set("Connecting to Google Sheets...")
        def _load():
            log_range = f"'PURCHASE LOG'!A2:L"
            db_range = f"'SUPPLIER ADDRESS'!A2:F"
            r_log = self.api.get_values(self.cfg.document_id, log_range)
            r_db = self.api.get_values(self.cfg.document_id, db_range)
            return r_log, r_db

        def _load_done(res, err):
            self.toggle_busy_state(False)
            if err:
                self.status_var.set("Offline / Auth Error")
                return
            rows_log, rows_db = res
            data = {'codes': [], 'types': ["R&D", "Production"], 'requesters': [], 'payments': []}
            for row in rows_log:
                if len(row) > 1 and row[1]: data['codes'].append(row[1])
                if len(row) > 3 and row[3]: data['types'].append(row[3])
                if len(row) > 8 and row[8]: data['requesters'].append(row[8])
                if len(row) > 9 and row[9]: data['payments'].append(row[9])
            for key in ['codes', 'types', 'requesters', 'payments']:
                self.history[key] = self._get_cleaned_suggestions(data[key])
            for widget, key in self.widget_map.items():
                self._apply_combo_values(widget, self.history[key])
            
            self.supplier_db = {}
            for row in rows_db:
                if len(row) > 0 and row[0]:
                    self.supplier_db[row[0]] = {
                        'contact': row[1] if len(row) > 1 else "",
                        'address': row[2] if len(row) > 2 else "",
                        'city':    row[3] if len(row) > 3 else "",
                        'phone':   row[4] if len(row) > 4 else "",
                        'email':   row[5] if len(row) > 5 else ""
                    }
            cleaned_supps = self._get_cleaned_suggestions(list(self.supplier_db.keys()))
            self.box_supplier['values'] = cleaned_supps
            self.history['suppliers'] = cleaned_supps
            self.update_recent_display(rows_log, center_pid=center_pid)
            self.status_var.set("Ready. Database Loaded.")
        self.run_async(_load, _load_done)

    def search_po(self, silent=False):
        if not silent and getattr(self, 'staged_receipt', None):
            ans = messagebox.askyesnocancel("Unsaved Receipt", "You have an unsaved receipt staged in memory.\n\nDo you want to save it (Populate PO Log) before switching POs?")
            if ans is True:
                self.upload_receipt()
                return
            elif ans is None:
                return
            else:
                self.staged_receipt = None
                self.receipt_path_var.set("")

        search_id = self.box_search_id.get().strip()
        if not search_id: return
        
        self.toggle_busy_state(True)
        if not silent:
            self.status_var.set(f"Pulling PO #{search_id} from Log...")
        
        def _search(): return self.api.get_values(self.cfg.document_id, f"'PURCHASE LOG'!A:L")
            
        def _search_done(rows, err):
            try:
                if err:
                    self.toggle_busy_state(False)
                    if not silent: messagebox.showerror("Error", str(err))
                    return
                    
                found_row, found_index = None, -1
                for i, row in enumerate(rows):
                    if len(row) > 2 and str(row[2]).strip() == search_id:
                        found_row, found_index = row, i + 1; break
                
                if found_row:
                    self.editing_row_index = found_index
                    get_val = lambda idx: found_row[idx] if len(found_row) > idx else ""
                    self.box_code.set(get_val(1)); self.box_type.set(get_val(3))
                    self.box_supplier.set(get_val(4)); self.po_panel_supplier_var.set(get_val(4))
                    self.box_desc.delete(0, tk.END); self.box_desc.insert(0, get_val(6))
                    self.box_cost.delete(0, tk.END); self.box_cost.insert(0, get_val(7))
                    self.log_requestor = get_val(8)
                    self._set_combo_value(self.box_req, self.log_requestor)
                    self.box_pay.set(get_val(9))
                    self.box_comment.delete(0, tk.END); self.box_comment.insert(0, get_val(11))
                    self.btn_submit.config(text="PUSH TO PO LOG")
                    
                    # Clear the internal state so the header turns gray before the Drive search finishes
                    self.current_po_file_id = None
                    self.update_section_headers(search_id, active=True)
                    self.status_var.set(f"Pulled PO #{search_id}. Searching Drive...")
                    self._chain_drive_search(search_id)
                else:
                    self.toggle_busy_state(False)
                    self.editing_row_index = None
                    self.log_requestor = None
                    if not silent:
                        self.status_var.set(f"PO #{search_id} not found. Fill form to create new.")
                        self.toggle_right_panel(enable=False)
                    else:
                        self.toggle_right_panel(enable=False, po_id=search_id)
            except Exception as e:
                self.toggle_busy_state(False)
                logging.error(f"Error in search_po callback: {e}", exc_info=True)
                raise
                    
        self.run_async(_search, _search_done)

    def submit_data(self, force=False, after_submit_callback=None):
        p_code = self.box_code.get()
        if not p_code: return messagebox.showwarning("Required", "Project Code is required!")
        
        self.toggle_busy_state(True)
        self.status_var.set("Synchronizing with PO Log...")
        
        search_id = self.box_search_id.get().strip()
        
        row_data = [
            datetime.now().strftime("%Y-%m-%d"), p_code, search_id if search_id else "ID_PLACEHOLDER",
            self.box_type.get(), self.box_supplier.get(), "", self.box_desc.get(), self.box_cost.get(), 
            self.box_req.get(), self.box_pay.get(), "", self.box_comment.get()
        ]
        
        logging.info(f"====== PUSH TO PO LOG TRIGGERED ======")
        logging.info(f"UI Description Field: '{self.box_desc.get()}'")
        logging.info(f"Row Data to push: {row_data}")
        
        # Verify if ai_parsed_cache has anything for this PO
        if hasattr(self, 'ai_parsed_cache'):
            logging.info(f"Current AI parsed cache state: {self.ai_parsed_cache}")
        
        def _check_and_submit():
            vals = self.api.get_values(self.cfg.document_id, f"'PURCHASE LOG'!C:C")
            
            if search_id:
                found_idx = -1
                for i, row in enumerate(vals):
                    if row and str(row[0]).strip() == search_id:
                        found_idx = i + 1
                        break
                
                if found_idx != -1:
                    range_name = f"'PURCHASE LOG'!A{found_idx}:L{found_idx}"
                    if not force:
                        existing = self.api.get_values(self.cfg.document_id, range_name)
                        has_val = existing and any(str(val).strip() for i, val in enumerate(existing[0]) if i not in (0, 2))
                        if has_val: return ('needs_confirm', search_id, found_idx)
                    
                    self.api.update_row(self.cfg.document_id, range_name, row_data)
                    return ('updated', search_id, found_idx)
                else:
                    row_data[2] = search_id
                    self.api.append_row(self.cfg.document_id, f"'PURCHASE LOG'!A:A", row_data)
                    return ('created', search_id, len(vals) + 1)
            else:
                next_id = 1
                if vals:
                    valid_ids = []
                    for v in vals:
                        if v and str(v[0]).strip().isdigit():
                            valid_ids.append(int(str(v[0]).strip()))
                    if valid_ids:
                        next_id = max(valid_ids) + 1
                
                new_po_id = str(next_id)
                row_data[2] = new_po_id
                
                self.api.append_row(self.cfg.document_id, f"'PURCHASE LOG'!A:A", row_data)
                return ('created', new_po_id, len(vals) + 1)

        def _submit_done(res, err):
            if err: 
                self.toggle_busy_state(False)
                return messagebox.showerror("Error", str(err))
            
            action, pid, idx = res
            if action == 'needs_confirm':
                self.toggle_busy_state(False)
                if messagebox.askyesno("Confirm Overwrite", "DESTINATION CELLS HAVE VALUES. IS IT OK TO OVERWRITE?"):
                    self.submit_data(force=True)
                return
                
            self.status_var.set(f"SUCCESS: {action.title()} PO #{pid}.")
            self.log_requestor = self.box_req.get()
            self.box_search_id.delete(0, tk.END)
            self.box_search_id.insert(0, str(pid))
            if idx: self.editing_row_index = idx
            
            # INSTANTLY update the listbox in-place to avoid Google Sheets API caching/delay issues.
            desc = self.box_desc.get().strip()
            d = desc[:45]+"..." if len(desc)>45 else desc
            new_text = f"PO# {pid:<10} | {d}"
            
            found = False
            for i in range(self.list_recent.size()):
                curr = self.list_recent.get(i)
                if "|" in curr:
                    item_pid = curr.split('|')[0].replace("PO#", "").strip()
                    if item_pid == str(pid):
                        if curr != new_text:
                            logging.info(f"INSTANT LISTBOX UPDATE: {curr} -> {new_text}")
                            self.list_recent.delete(i)
                            self.list_recent.insert(i, new_text)
                        
                        # Auto-scroll to center it
                        self.list_recent.selection_clear(0, tk.END)
                        view_index = max(0, i - 4)
                        self.list_recent.yview(view_index)
                        self.list_recent.selection_set(i)
                        self.list_recent.activate(i)
                        found = True
                        break
                        
            if not found:
                self.list_recent.insert(tk.END, new_text)
                last_idx = self.list_recent.size() - 1
                self.list_recent.selection_clear(0, tk.END)
                view_index = max(0, last_idx - 4)
                self.list_recent.yview(view_index)
                self.list_recent.selection_set(last_idx)
                self.list_recent.activate(last_idx)
            
            # Fetch the whole sheet in the background to get all fields,
            # but only update the visible rows in the listbox to avoid scroll jumping.
            self.load_sheet_history(center_pid=pid)
            
            # Clear the internal state so the header turns gray before the Drive search finishes
            self.current_po_file_id = None
            self.update_section_headers(str(pid), active=True)
            self._chain_drive_search(str(pid), pull_details=False)

            if after_submit_callback:
                after_submit_callback(pid)

        self.run_async(_check_and_submit, _submit_done)

    def _chain_drive_search(self, po_id, pull_details=True):
        self.status_var.set(f"Searching Drive for PO #{po_id}...")
        
        def _search():
            return self.api.search_drive_file(query="trashed=false", target_prefix=f"PO - {po_id}")
            
        def _search_done(file_info, err):
            if err:
                self.toggle_busy_state(False)
                self.status_var.set("Drive Search Failed.")
                return
                
            if file_info:
                self.toggle_right_panel(enable=True, po_id=po_id, url=file_info.get('webViewLink'), file_id=file_info.get('id'))
                
                if pull_details:
                    self.status_var.set(f"Found PO #{po_id} File. Loading details...")
                    self.pull_po_details(auto_load=True)
                else:
                    self.toggle_busy_state(False)
                    self.status_var.set(f"PO #{po_id} logged. PO File linked.")
            else:
                self.toggle_busy_state(False)
                self.toggle_right_panel(enable=True, po_id=po_id)
                self.status_var.set(f"PO #{po_id} logged. Click 'PUSH TO PO' to generate file.")
                
        self.run_async(_search, _search_done)

    def create_or_read_po(self):
        po_id = self.active_po_number
        if not po_id: return
        self.toggle_busy_state(True)
        self.status_var.set("Creating PO File from template...")
        
        def _create():
            new_name = self.build_new_filename("PO", "")
            return self.api.copy_file(self.cfg.po_template_id, new_name)
            
        def _create_done(file_meta, err):
            if err:
                self.toggle_busy_state(False)
                messagebox.showerror("Creation Error", str(err))
            else:
                self.toggle_right_panel(enable=True, po_id=po_id, url=file_meta.get('webViewLink'), file_id=file_meta.get('id'))
                self.status_var.set(f"Created {file_meta.get('name')}")
                self.update_sheet_details(is_new_po=True)
                
        self.run_async(_create, _create_done)

    def update_sheet_details(self, is_new_po=False):
        if not self.current_po_file_id: 
            self.create_or_read_po()
            return

        self.toggle_busy_state(True)
        self.status_var.set("Checking PO Document status...")
        
        def _check_and_update():
            if not is_new_po:
                existing = self.api.batch_get(self.current_po_file_id, ['D8'])
                if existing and existing[0].get('values') and str(existing[0]['values'][0][0]).strip():
                    return 'needs_confirm'
            
            updates = [{'range': 'D1', 'values': [[self.active_po_number]]},
                       {'range': 'D8', 'values': [[self.box_po_supplier.get()]]}]
            
            for cell, box in self.extra_inputs.items(): 
                updates.append({'range': cell, 'values': [[box.get()]]})
            
            updates.extend([
                {'range': 'D2', 'values': [[self.box_code.get()]]}, 
                {'range': 'D3', 'values': [[self.current_requestor()]]}
            ])
            
            self.api.batch_update(self.current_po_file_id, updates)
            return 'updated'
            
        def _update_done(res, err):
            if err: 
                self.toggle_busy_state(False)
                messagebox.showerror("Error", str(err))
                return
                
            if res == 'needs_confirm':
                self.toggle_busy_state(False)
                if messagebox.askyesno("Confirm Overwrite", "DESTINATION CELLS HAVE VALUES. IS IT OK TO OVERWRITE?"):
                    self.update_sheet_details(is_new_po=True)
                return

            self.status_var.set("PO File Updated. Syncing Log...")
            self.submit_data(force=True)
            
        self.run_async(_check_and_update, _update_done)
    
    def pull_po_details(self, auto_load=False):
        if not self.current_po_file_id: 
            return
            
        self.toggle_busy_state(True)
        self.status_var.set("Pulling details from PO Document...")
        
        def _pull():
            ranges = list(self.extra_inputs.keys())
            results = self.api.batch_get(self.current_po_file_id, ranges)
            return results, ranges
            
        def _pull_done(res, err):
            self.toggle_busy_state(False)
            if err:
                if not auto_load:
                    messagebox.showerror("Error", f"Failed to pull PO data: {err}")
                self.status_var.set("Failed to pull PO details.")
                return
                
            data, ranges = res
            for i, cell in enumerate(ranges):
                val = ""
                if data and i < len(data) and data[i].get('values'):
                    val = str(data[i]['values'][0][0]).strip()
                self.safe_fill_entry(cell, val)
            self.status_var.set("PO details loaded successfully.")
                
        self.run_async(_pull, _pull_done)
    
    def add_receiving_entry(self, po_id):
        p_desc = self.box_desc.get(); p_supp = self.box_supplier.get(); p_code = self.box_code.get()
        def _rec():
            if not self.cfg.receiving_sheet_id: return False
            em = self.api.get_user_email()
            p_user = em.split("@")[0] if "@" in em else "Unknown"
            r_data = [datetime.now().strftime("%m/%d/%Y"), p_user, po_id, "SEE PACKING LIST", p_desc, "", p_supp, "", "", p_code]
            self.api.append_row(self.cfg.receiving_sheet_id, f"'{self.cfg.tab_name_receiving}'!A:J", r_data)
            return True
        self.run_async(_rec, lambda r, e: logging.info(f"Receiving log sync: {not bool(e)}"))

    def upload_estimate(self):
        self._save_attached_file(self.estimate_path_var, "ESTIMATE", self.cm.estimate_folder, classify_doc=True)

    def _on_receipt_staged(self, *args):
        # Triggers when a user selects or drag-and-drops a receipt
        fp = self.receipt_path_var.get()
        if not fp:
            self.staged_receipt = None
            return

        # Show preview
        self.receipt_preview_label.target_file = fp
        thumb = self._make_page_thumb(fp, 350, 400)
        if thumb:
            self.receipt_preview_label.config(image=thumb, text='')
            self.receipt_preview_label.image = thumb
        else:
            self.receipt_preview_label.config(image='', text='Preview Not Available')

        # Run AI extraction in memory and populate UI
        if not self.cfg.gemini_api_key:
            self.staged_receipt = {'path': fp, 'extracted_data': {}, 'document_type': None}
            return

        self.toggle_busy_state(True)
        self.status_var.set("Analyzing staged receipt...")

        def _analyze():
            try:
                def _get_image(filepath):
                    if filepath.lower().endswith('.pdf'):
                        if not PDF_PREVIEW_AVAILABLE: raise Exception("PyMuPDF required for PDF extraction.")
                        pix = fitz.open(filepath).load_page(0).get_pixmap(alpha=False)
                        return Image.frombytes("RGB", [pix.width, pix.height], pix.samples)
                    return Image.open(filepath).convert("RGB")
                img = _get_image(fp)
                parser = ReceiptParserLLM(self.cfg.gemini_api_key)
                document_type = parser.classify_document(img)
                extracted_data = parser.parse_po_log_data(img, doc_type=document_type or "document")
                return document_type, extracted_data
            except Exception as e:
                logging.warning(f"Classification failed: {e}")
                return None, {}

        def _done(res, err):
            self.toggle_busy_state(False)
            if err:
                logging.error(f"Receipt extraction error: {err}")
                self.staged_receipt = {'path': fp, 'extracted_data': {}, 'document_type': None}
            else:
                document_type, extracted_data = res
                self.staged_receipt = {'path': fp, 'extracted_data': extracted_data, 'document_type': document_type}
                self.status_var.set("Receipt staged in memory. Please review and Populate PO Log.")
                
                # Auto-populate UI if empty
                if extracted_data and not self.box_desc.get().strip():
                    if extracted_data.get('supplier'): 
                        self.box_supplier.set(extracted_data.get('supplier'))
                    if extracted_data.get('description'):
                        self.box_desc.delete(0, tk.END)
                        self.box_desc.insert(0, extracted_data.get('description'))
                    if extracted_data.get('cost'):
                        self.box_cost.delete(0, tk.END)
                        self.box_cost.insert(0, extracted_data.get('cost'))
                        
                    pay_val = extracted_data.get('payment_method')
                    if pay_val: 
                        pay_val_lower = pay_val.lower()
                        if 'debit' in pay_val_lower:
                            self.box_pay.set('debit card')
                        elif 'credit' in pay_val_lower or 'cc' in pay_val_lower:
                            self.box_pay.set('credit card')
                        elif 'account' in pay_val_lower:
                            self.box_pay.set('account')
                        elif 'invoice' in pay_val_lower or 'receipt' in pay_val_lower:
                            self.box_pay.set('N/A')
                        else:
                            self.box_pay.set('other')
                    elif not self.box_pay.get().strip():
                        self.box_pay.set('N/A')

        self.run_async(_analyze, _done)

    def upload_receipt(self):
        if not getattr(self, 'staged_receipt', None):
            return messagebox.showwarning("No File", "Select a receipt file first.")
        
        if not self.box_code.get().strip() or not self.current_requestor() or not self.box_type.get().strip():
            return messagebox.showwarning("Missing Fields", "Please fill out the PROJECT CODE, TYPE, and REQUESTER in the PO LOG panel.")

        # Chain 1: Save PO Panel Variables
        # Chain 2: The callback _commit_staged_receipt will write the receipt to disk
        self.submit_data(force=False, after_submit_callback=self._commit_staged_receipt)

    def _commit_staged_receipt(self, po_id):
        if not getattr(self, 'staged_receipt', None): return
        
        src = self.staged_receipt['path']
        extracted_data = self.staged_receipt['extracted_data']
        document_type = self.staged_receipt['document_type']
        
        # Clear staging immediately so we don't accidentally warn or commit again
        self.staged_receipt = None
        
        self.toggle_busy_state(True)
        def _commit():
            import glob, re
            _, ext = os.path.splitext(src)
            base_name = self.build_new_filename("RECEIPT", ext, doc=None, document_type=document_type, extracted_data=extracted_data)
            
            parts = base_name.split(", ", 2)
            if len(parts) == 3:
                base_without_ext = os.path.splitext(parts[2])[0]
                search_pattern = f"{parts[0]}, *, {base_without_ext}*"
            else:
                search_pattern = f"{os.path.splitext(base_name)[0]}*"
                
            folder = self.cm.receipt_folder
            existing = glob.glob(os.path.join(folder, search_pattern))
            
            max_counter = 0
            if existing:
                max_counter = 1
                for f in existing:
                    m = re.search(r'\s\((\d+)\)(?:\.[a-zA-Z0-9]+)?$', f)
                    if m:
                        c = int(m.group(1))
                        if c > max_counter:
                            max_counter = c
                            
            name_no_ext, ext_only = os.path.splitext(base_name)
            if max_counter >= 1:
                counter = max_counter + 1
                name = f"{name_no_ext} ({counter}){ext_only}"
                dest = os.path.join(folder, name)
                while os.path.exists(dest):
                    counter += 1
                    name = f"{name_no_ext} ({counter}){ext_only}"
                    dest = os.path.join(folder, name)
            else:
                name = base_name
                dest = os.path.join(folder, base_name)
                counter = 2
                while os.path.exists(dest):
                    name = f"{name_no_ext} ({counter}){ext_only}"
                    dest = os.path.join(folder, name)
                    counter += 1
                
            shutil.copy2(src, dest)
            
            if not hasattr(self, 'ai_parsed_cache'): self.ai_parsed_cache = {}
            if extracted_data: self.ai_parsed_cache[dest] = extracted_data
            
            self._auto_orient_image(dest)
                
            return name, extracted_data

        def _done(res, err):
            self.toggle_busy_state(False)
            if err: 
                messagebox.showerror("Upload Failed", str(err))
            else:
                name, ext_data = res
                self.receipt_path_var.set("") # this clears the staging UI implicitly
                self.status_var.set(f"Saved {name}")
                self.check_for_existing_files(po_id)
        
        self.run_async(_commit, _done)

    def upload_packing_slip(self):
        self._save_attached_file(
            self.packing_slip_path_var, "PACKING SLIP", self.cm.packing_folder,
            after_save=self.add_receiving_entry,
            classify_doc=True
        )

    def _save_attached_file(self, src_var, prefix, folder, recursive=False, after_save=None, classify_doc=False):
        src = src_var.get()
        if not src: return messagebox.showwarning("No File", "Select a file first.")
        
        if not self.box_code.get().strip() or not self.current_requestor() or not self.box_type.get().strip():
            return messagebox.showwarning("Missing Fields", "Please fill out the PROJECT CODE, TYPE, and REQUESTER in the PO LOG panel.")
            
        po_id = self.active_po_number or self.box_search_id.get().strip()
        doc = None
            
        # Capture UI state for background thread
        current_ui_supplier = self.box_supplier.get().strip()
        current_ui_cost = self.box_cost.get().strip()
            
        self.toggle_busy_state(True)
        def _upload():
            document_type = None
            extracted_data = {}
            if classify_doc and self.cfg.gemini_api_key:
                try:
                    def _get_image(filepath):
                        if filepath.lower().endswith('.pdf'):
                            if not PDF_PREVIEW_AVAILABLE: raise Exception("PyMuPDF required for PDF extraction.")
                            pix = fitz.open(filepath).load_page(0).get_pixmap(alpha=False)
                            return Image.frombytes("RGB", [pix.width, pix.height], pix.samples)
                        return Image.open(filepath).convert("RGB")
                    img = _get_image(src)
                    parser = ReceiptParserLLM(self.cfg.gemini_api_key)
                    document_type = parser.classify_document(img)
                    
                    # Always extract PO log data to fill in missing UI fields automatically
                    extracted_data = parser.parse_po_log_data(img, doc_type=document_type or "document")
                    logging.info(f"AI Extraction Result: {extracted_data}")
                except Exception as e:
                    logging.warning(f"Classification failed, falling back to prefix: {e}")

            import glob, re
            _, ext = os.path.splitext(src)
            base_name = self.build_new_filename(prefix, ext, doc=doc, document_type=document_type, extracted_data=extracted_data)
            
            # Split out the document type (always the second element) to create a wildcard pattern
            # This ensures we count existing files sharing the same PO/date/etc. regardless of document type
            parts = base_name.split(", ", 2)
            if len(parts) == 3:
                base_without_ext = os.path.splitext(parts[2])[0]
                search_pattern = f"{parts[0]}, *, {base_without_ext}*"
            else:
                search_pattern = f"{os.path.splitext(base_name)[0]}*"
                
            existing = glob.glob(os.path.join(folder, search_pattern))
            
            max_counter = 0
            if existing:
                max_counter = 1
                for f in existing:
                    # Look for (N) before the extension
                    m = re.search(r'\s\((\d+)\)(?:\.[a-zA-Z0-9]+)?$', f)
                    if m:
                        c = int(m.group(1))
                        if c > max_counter:
                            max_counter = c
                            
            name_no_ext, ext_only = os.path.splitext(base_name)
            if max_counter >= 1:
                counter = max_counter + 1
                name = f"{name_no_ext} ({counter}){ext_only}"
                dest = os.path.join(folder, name)
                
                # Double-check against exact filename collision
                while os.path.exists(dest):
                    counter += 1
                    name = f"{name_no_ext} ({counter}){ext_only}"
                    dest = os.path.join(folder, name)
            else:
                name = base_name
                dest = os.path.join(folder, base_name)
                # Fallback check just in case
                counter = 2
                while os.path.exists(dest):
                    name = f"{name_no_ext} ({counter}){ext_only}"
                    dest = os.path.join(folder, name)
                    counter += 1
                
            shutil.copy2(src, dest)
            
            if not hasattr(self, 'ai_parsed_cache'): self.ai_parsed_cache = {}
            if extracted_data: self.ai_parsed_cache[dest] = extracted_data
            
            # Content-based image orientation correction
            if prefix == "RECEIPT" or classify_doc:
                self._auto_orient_image(dest)
                
            return name, extracted_data
        def _done(res, err):
            self.toggle_busy_state(False)
            if err: messagebox.showerror("Upload Failed", str(err))
            else:
                name, extracted_data = res
                src_var.set(""); self.status_var.set(f"Saved {name}")
                
                # Automatically fill in any missing UI fields using the extracted data
                # NEW RULE: The FIRST document populates the PO log panel. Subsequent documents do NOT.
                if extracted_data and not self.box_desc.get().strip():
                    if extracted_data.get('supplier'): 
                        self.box_supplier.set(extracted_data.get('supplier'))
                    if extracted_data.get('description'):
                        self.box_desc.delete(0, tk.END)
                        self.box_desc.insert(0, extracted_data.get('description'))
                    if extracted_data.get('cost'):
                        self.box_cost.delete(0, tk.END)
                        self.box_cost.insert(0, extracted_data.get('cost'))
                        
                    pay_val = extracted_data.get('payment_method')
                    if pay_val: 
                        pay_val_lower = pay_val.lower()
                        if 'debit' in pay_val_lower:
                            self.box_pay.set('debit card')
                        elif 'credit' in pay_val_lower or 'cc' in pay_val_lower:
                            self.box_pay.set('credit card')
                        elif 'account' in pay_val_lower:
                            self.box_pay.set('account')
                        elif 'invoice' in pay_val_lower or 'receipt' in pay_val_lower:
                            self.box_pay.set('N/A')
                        else:
                            self.box_pay.set('other')
                    elif not self.box_pay.get().strip():
                        self.box_pay.set('N/A')
                        
                self.check_for_existing_files(self.active_po_number)
                if after_save and po_id:
                    after_save(po_id)
        self.run_async(_upload, _done)

    def open_po_log_sheet(self):
        if not self.cfg.document_id: return
        self.toggle_busy_state(True)
        self.status_var.set("Finding last row in PO Log...")
        def _open():
            gid = self.api.get_sheet_meta(self.cfg.document_id, 'PURCHASE LOG')
            vals = self.api.get_values(self.cfg.document_id, f"'PURCHASE LOG'!A:A")
            return gid, len(vals) + 1 if vals else 1
        def _done(res, err):
            self.toggle_busy_state(False)
            if err: webbrowser.open(f"https://docs.google.com/spreadsheets/d/{self.cfg.document_id}")
            else: webbrowser.open(f"https://docs.google.com/spreadsheets/d/{self.cfg.document_id}/edit#gid={res[0]}&range=A{res[1]}")
        self.run_async(_open, _done)

    def open_materials_log(self):
        if not self.cfg.receiving_sheet_id: return
        self.toggle_busy_state(True)
        self.status_var.set("Fetching Materials Log info...")
        def _open():
            gid = self.api.get_sheet_meta(self.cfg.receiving_sheet_id, self.cfg.tab_name_receiving)
            vals = self.api.get_values(self.cfg.receiving_sheet_id, f"'{self.cfg.tab_name_receiving}'!A:A")
            return gid, len(vals) + 1 if vals else 1
        def _done(res, err):
            self.toggle_busy_state(False)
            if err: webbrowser.open(f"https://docs.google.com/spreadsheets/d/{self.cfg.receiving_sheet_id}")
            else: webbrowser.open(f"https://docs.google.com/spreadsheets/d/{self.cfg.receiving_sheet_id}/edit#gid={res[0]}&range=A{res[1]}")
        self.run_async(_open, _done)

    def extract_document_ai(self, target_label, doc_type):
        src = target_label.target_file if hasattr(target_label, 'target_file') else None
        if not src:
            messagebox.showwarning("No Document", f"Please upload and select a {doc_type} file first.")
            return
            
        if not self.cfg.gemini_api_key:
            messagebox.showwarning("API Key Missing", "Please add 'gemini_api_key' to your config.json file.")
            return
            
        self.toggle_busy_state(True)
        self.status_var.set(f"AI is scanning {doc_type}...")

        def _get_image(filepath):
            if filepath.lower().endswith('.pdf'):
                if not PDF_PREVIEW_AVAILABLE: raise Exception("PyMuPDF required for PDF extraction.")
                pix = fitz.open(filepath).load_page(0).get_pixmap(alpha=False)
                return Image.frombytes("RGB", [pix.width, pix.height], pix.samples)
            return Image.open(filepath).convert("RGB")

        def _analyze():
            img = _get_image(src)
            parser = ReceiptParserLLM(self.cfg.gemini_api_key)
            return parser.parse_image(img, doc_type=doc_type)

        def _done(res, err):
            self.toggle_busy_state(False)
            if err: messagebox.showerror("AI Error", str(err))
            else: ReviewWindow(self.root, res, self.push_ai_items_to_po)
            
        self.run_async(_analyze, _done)

    def push_ai_items_to_po(self, items):
        if not self.current_po_file_id:
            return messagebox.showerror("Error", "No active PO file to write to.")
        
        self.toggle_busy_state(True)
        self.status_var.set("Inserting rows and pushing items...")
        
        def _format_and_push():
            font_family = 'Arimo'
            font_size = 12
            
            sheet_meta = self.api.sheets_service.spreadsheets().get(spreadsheetId=self.current_po_file_id).execute()
            target_sheet = sheet_meta.get('sheets', [])[0] 
            sheet_id = target_sheet['properties']['sheetId']
            sheet_name = target_sheet['properties']['title']

            num_items = len(items)
            # If the data exceeds the standard 10 rows (16 through 25), insert new rows.
            if num_items > 10:
                rows_to_add = num_items - 10
                insert_req = {
                    "requests": [{
                        "insertDimension": {
                            "range": {"sheetId": sheet_id, "dimension": "ROWS", "startIndex": 24, "endIndex": 24 + rows_to_add},
                            "inheritFromBefore": True
                        }
                    }]
                }
                self.api.sheets_service.spreadsheets().batchUpdate(spreadsheetId=self.current_po_file_id, body=insert_req).execute()

            value_updates = []
            format_updates = []
            start_row = 16 
            
            for i, item in enumerate(items):
                row_idx = start_row + i
                
                def clean(v):
                    s = str(v).strip()
                    if s.lower() in ['null', 'none', 'undefined', 'nan'] or not s: return ""
                    return s

                qty_raw = clean(item.get('qty', '1'))
                match = re.match(r"^(\d+)\s*(.*)$", qty_raw, re.IGNORECASE)
                qty_val, um_final = (int(match.group(1)), match.group(2).strip()) if match else (1, qty_raw)
                if not um_final or um_final.lower() == "each":
                    desc_text = clean(item.get('description', ''))
                    pm = re.search(r"Packs? of \d+", desc_text, re.IGNORECASE)
                    um_final = pm.group(0) if pm else "EACH"

                try:
                    price_f = float(clean(item.get('unit_price', '0')).replace('$','').replace(',',''))
                    price_str = f"{price_f:.2f}"
                except: price_str = ""

                row_data = [
                    i+1,                                   
                    qty_val,                               
                    um_final.upper(),                      
                    clean(item.get('revision','')),        
                    "",                                    
                    clean(item.get('description','')),     
                    clean(item.get('part_number','')),     
                    price_str,                             
                    "",                                    
                    "",                                    
                    ""                                     
                ]
                value_updates.append({'range': f"'{sheet_name}'!A{row_idx}:K{row_idx}", 'values': [row_data]})
                
                format_updates.append({
                    "repeatCell": {
                        "range": {"sheetId": sheet_id, "startRowIndex": row_idx - 1, "endRowIndex": row_idx, "startColumnIndex": 0, "endColumnIndex": 11},
                        "cell": {
                            "userEnteredFormat": {
                                "textFormat": {"fontFamily": font_family, "fontSize": font_size},
                                "wrapStrategy": "WRAP"
                            }
                        },
                        "fields": "userEnteredFormat.textFormat,userEnteredFormat.wrapStrategy"
                    }
                })

            extra_row_idx = start_row + num_items
            format_updates.append({
                "repeatCell": {
                    "range": {"sheetId": sheet_id, "startRowIndex": extra_row_idx - 1, "endRowIndex": extra_row_idx, "startColumnIndex": 0, "endColumnIndex": 11},
                    "cell": {
                        "userEnteredFormat": {
                            "textFormat": {"fontFamily": font_family, "fontSize": font_size},
                            "wrapStrategy": "WRAP"
                        }
                    },
                    "fields": "userEnteredFormat.textFormat,userEnteredFormat.wrapStrategy"
                }
            })

            # --- AUTOFIT & SIZING SECTION ---
            # Automatically scale the cell heights in the itemized zone (Row 16 to 25 + any newly inserted rows)
            end_row_index = max(25, 15 + num_items)
            format_updates.append({
                "autoResizeDimensions": {
                    "dimensions": {
                        "sheetId": sheet_id,
                        "dimension": "ROWS",
                        "startIndex": 15,    # 0-indexed for Row 16
                        "endIndex": end_row_index
                    }
                }
            })

            # Manually restrict Column A (index 0) to a width of 100 pixels
            format_updates.append({
                "updateDimensionProperties": {
                    "range": {
                        "sheetId": sheet_id,
                        "dimension": "COLUMNS",
                        "startIndex": 0,
                        "endIndex": 1
                    },
                    "properties": {
                        "pixelSize": 100
                    },
                    "fields": "pixelSize"
                }
            })

            # Automatically scale the column widths from B to K (Columns 1 to 11) for the rest of the itemized zone
            format_updates.append({
                "autoResizeDimensions": {
                    "dimensions": {
                        "sheetId": sheet_id,
                        "dimension": "COLUMNS",
                        "startIndex": 1,
                        "endIndex": 11
                    }
                }
            })

            self.api.batch_update(self.current_po_file_id, value_updates)
            self.api.sheets_service.spreadsheets().batchUpdate(spreadsheetId=self.current_po_file_id, body={"requests": format_updates}).execute()
            return 'success'
                
        def _done(res, err):
            self.toggle_busy_state(False)
            if err: messagebox.showerror("Push Error", str(err))
            else: self.status_var.set(f"Successfully updated '{self.active_po_number}' on Sheet1.")
        self.run_async(_format_and_push, _done)

    def get_current_state(self):
        s = {'code': self.box_code.get(), 'type': self.box_type.get(), 'supplier': self.box_supplier.get(), 'desc': self.box_desc.get(), 'cost': self.box_cost.get(), 'req': self.box_req.get(), 'pay': self.box_pay.get(), 'comment': self.box_comment.get()}
        for k, w in self.extra_inputs.items(): s[k] = w.get()
        return s

    def open_browser_link(self):
        if self.current_po_url: webbrowser.open(self.current_po_url)

    def open_local_folder(self, path):
        try:
            if sys.platform == 'win32': os.startfile(path)
            elif sys.platform == 'darwin': subprocess.call(('open', path))
            else: subprocess.call(('xdg-open', path))
        except Exception as e: messagebox.showerror("Error", str(e))

    def handle_drop(self, event, path_var):
        if not self.active_po_number: return messagebox.showwarning("Locked", "Load a PO first.")
        fp = event.data[1:-1] if event.data.startswith('{') and event.data.endswith('}') else event.data
        path_var.set(fp)

    def browse_file(self, path_var):
        fp = filedialog.askopenfilename(title="Select File")
        if fp: path_var.set(fp)

    def current_requestor(self):
        if self.log_requestor not in (None, ""):
            return self.log_requestor
        return self.box_req.get()

    def _apply_combo_values(self, widget, values):
        current = widget.get()
        merged = list(values)
        if current and current not in merged:
            merged = [current] + merged
        widget['values'] = merged
        widget.set(current)

    def _set_combo_value(self, widget, value):
        value = "" if value is None else str(value)
        values = list(widget['values'])
        if value and value not in values:
            widget['values'] = [value] + values
        widget.set(value)

    def sanitize_filename(self, fn): return "".join(c for c in fn if c not in r'\/:*?"<>|')

    def payment_for_filename(self, payment):
        if payment.strip().lower() == "credit card":
            return "CC"
        return payment.strip()

    def build_new_filename(self, prefix, ext, doc=None, document_type=None, extracted_data=None):
        extracted_data = extracted_data or {}
        save_date = datetime.now().strftime("%Y.%m.%d")
        po_id = self.box_search_id.get().strip()
        
        # CARRY OVER: Project Code, Requester (and PO number which is above)
        code = self.box_code.get().strip()
        requester = self.current_requestor()
        
        # RE-SCRAPED: Supplier, Cost prioritize extracted data, fallback to UI
        supplier = extracted_data.get('supplier', '') or self.box_supplier.get().strip()
        cost = extracted_data.get('cost', '') or self.box_cost.get().strip()
        
        if cost and not cost.startswith("$") and cost != "cost":
            cost = f"${cost}"
        doc_part = f", DOC {doc}" if doc else ""
        
        # CARRY OVER: Document Type (label uses AI classification if present, fallback to prefix)
        label = document_type.upper() if document_type else prefix.upper()
        
        # The requested format: YYYY.MM.DD, [TYPE], PO-[ID], [code], [supplier], [requester], $[cost]
        part_date = save_date or "date"
        part_type = label or "document type"
        part_po = f"PO-{po_id}" if po_id else "PO-number"
        part_code = code or "project code"
        part_supplier = supplier or "supplier"
        part_requester = requester or "requester"
        part_cost = cost or "cost"
        
        r = f"{part_date}, {part_type}, {part_po}, {part_code}, {part_supplier}, {part_requester}, {part_cost}{doc_part}{ext}"
        return self.sanitize_filename(r)

    def open_calendar(self, entry_widget):
        def set_date(d_str):
            entry_widget.config(state='normal')
            entry_widget.delete(0, tk.END); entry_widget.insert(0, d_str)
        CalendarPicker(self.root, set_date)

    def _get_cleaned_suggestions(self, raw_list):
        seen, cleaned = set(), []
        for i in raw_list:
            if not i or not str(i).strip() or not str(i).strip()[0].isupper(): continue
            n = " ".join(str(i).split()).lower()
            if n not in seen:
                seen.add(n); cleaned.append(str(i).strip())
        return sorted(cleaned)

    def safe_fill_entry(self, key, val):
        w = self.extra_inputs.get(key)
        if w:
            p = str(w.cget('state')); w.config(state='normal')
            w.delete(0, tk.END); w.insert(0, val)
            if p == 'disabled': w.config(state='disabled')

    def on_supplier_selected(self, event):
        supp = self.box_supplier.get()
        self.po_panel_supplier_var.set(supp)
        info = self.supplier_db.get(supp, {})
        for k, v in [('D9','contact'), ('D10','address'), ('D11','city'), ('D12','phone'), ('D13','email')]:
            self.safe_fill_entry(k, info.get(v, ''))

    def _row_po_id(self, row):
        if len(row) > 2 and str(row[2]).strip():
            return str(row[2]).strip()
        return ""

    def _cell_text(self, row, index):
        if index >= len(row) or row[index] is None:
            return ""
        return str(row[index]).strip()

    def _first_blank_desc_index(self, rows):
        """
        Finds the transition where used POs end and unused slots begin.
        Examines columns A, B, D, E, F, G, H, I, J (indices 0, 1, 3, 4, 5, 6, 7, 8, 9).
        A row is 'unfilled' if fewer than 50% (less than 5) of these columns have data.
        Returns the index of the first row in a streak of 10 consecutive unfilled rows.
        """
        target_cols = [0, 1, 3, 4, 5, 6, 7, 8, 9]
        consecutive_unfilled = 0
        first_unfilled_idx = -1
        
        for i, row in enumerate(rows):
            po_id = self._row_po_id(row)
            if not po_id or po_id.lower() == "no po":
                continue
                
            filled_count = sum(1 for col_idx in target_cols if self._cell_text(row, col_idx))
            
            if filled_count < 5:
                if consecutive_unfilled == 0:
                    first_unfilled_idx = i
                consecutive_unfilled += 1
                
                if consecutive_unfilled >= 10:
                    return first_unfilled_idx
            else:
                consecutive_unfilled = 0
                first_unfilled_idx = -1
                
        if consecutive_unfilled > 0:
            return first_unfilled_idx
            
        return None

    def update_recent_display(self, rows, center_pid=None):
        target_idx = self._first_blank_desc_index(rows)
        first_blank_po_id = self._row_po_id(rows[target_idx]) if target_idx is not None else None
        
        display_items = []
        
        for r in rows:
            po_id = self._row_po_id(r)
            if not po_id or po_id.lower() == "no po":
                continue
                
            d = r[6][:45]+"..." if len(r)>6 and len(r[6])>45 else (r[6] if len(r)>6 else "")
            
            # Pad the PO ID to a consistent width so the vertical pipes align perfectly
            entry_text = f"PO# {po_id:<10} | {d}"
            display_items.append(entry_text)
            
            if po_id and po_id == self.box_search_id.get().strip():
                logging.info(f"LISTBOX RENDER for {po_id}: Raw row length={len(r)}, Raw r[6]={'missing' if len(r)<=6 else repr(r[6])}, text='{entry_text}'")
            
        if not display_items:
            self.list_recent.delete(0, tk.END)
            self.list_recent.insert(tk.END, "No valid POs found.")
            return

        # Instead of deleting and re-inserting all items, which breaks scroll, 
        # we do a targeted refresh of the visible rows in the listbox.
        # If the list is empty, we must populate it entirely first.
        if self.list_recent.size() == 0 or "No valid POs" in self.list_recent.get(0):
            self.list_recent.delete(0, tk.END)
            for item in display_items:
                self.list_recent.insert(tk.END, item)
        else:
            # If a new item was added (e.g. newly created PO), append it
            current_size = self.list_recent.size()
            if len(display_items) > current_size:
                for i in range(current_size, len(display_items)):
                    self.list_recent.insert(tk.END, display_items[i])
            elif len(display_items) < current_size:
                # If items were removed, rebuild it all to be safe
                self.list_recent.delete(0, tk.END)
                for item in display_items:
                    self.list_recent.insert(tk.END, item)

            # Targeted refresh: safely update ANY row that changed text (description, supplier, etc)
            # We do this for the entire list, not just visible rows, because delete/insert 
            # in place does NOT jump the scroll position in Tkinter. 
            po_dict = {}
            for item in display_items:
                if "|" in item:
                    pid = item.split('|')[0].replace("PO#", "").strip()
                    po_dict[pid] = item
                    
            for i in range(self.list_recent.size()):
                curr = self.list_recent.get(i)
                if "|" in curr:
                    pid = curr.split('|')[0].replace("PO#", "").strip()
                    if pid in po_dict and curr != po_dict[pid]:
                        # Prevent Google Sheets read caching from reverting a newly pushed description to blank
                        curr_desc = curr.split('|')[1].strip() if '|' in curr else ""
                        new_desc = po_dict[pid].split('|')[1].strip() if '|' in po_dict[pid] else ""
                        
                        if curr_desc and not new_desc:
                            logging.info(f"Prevented caching downgrade for {pid}. Keeping: {curr}")
                        else:
                            logging.info(f"LISTBOX IN-PLACE UPDATE at idx {i}: {curr} -> {po_dict[pid]}")
                            self.list_recent.delete(i)
                            self.list_recent.insert(i, po_dict[pid])

        self.list_recent.update_idletasks()
        
        # Determine focus
        focus_index = None
        if center_pid:
            # Find the center_pid in the listbox
            for i in range(self.list_recent.size()):
                if str(center_pid) == self.list_recent.get(i).split('|')[0].replace("PO#", "").strip():
                    focus_index = i
                    break
        elif first_blank_po_id:
            # Fallback to the first blank PO if no specific pid was pushed
            for i in range(self.list_recent.size()):
                if first_blank_po_id == self.list_recent.get(i).split('|')[0].replace("PO#", "").strip():
                    focus_index = i
                    break

        if focus_index is not None:
            self.list_recent.selection_clear(0, tk.END)
            
            # Auto-scroll so the transition point is centered in the viewport
            # subtract 4 to show 4 used POs above the first unused PO
            view_index = max(0, focus_index - 4)
            self.list_recent.yview(view_index)
            
            self.list_recent.selection_set(focus_index)
            self.list_recent.activate(focus_index)
            
            po_id = self.list_recent.get(focus_index).split('|')[0].replace("PO#", "").strip()
            if po_id and not center_pid: # Only trigger a search if we aren't already working on a pushed PO
                self.box_search_id.delete(0, tk.END)
                self.box_search_id.insert(0, po_id)
                self.search_po(silent=True)
        else:
            if self.list_recent.size() > 0:
                self.list_recent.see(self.list_recent.size() - 1)

    def _move_recent_selection(self, event):
        size = self.list_recent.size()
        if size == 0:
            return "break"
        sel = self.list_recent.curselection()
        if sel:
            idx = max(0, sel[0] - 1) if event.keysym == "Up" else min(size - 1, sel[0] + 1)
        else:
            idx = 0
        self.list_recent.selection_clear(0, tk.END)
        self.list_recent.selection_set(idx)
        self.list_recent.activate(idx)
        self.list_recent.see(idx)
        self.list_recent.focus_set()
        self.on_recent_click(event)
        return "break"

    def on_recent_click(self, event):
            if str(self.root.cget('cursor')) == 'watch': return
            
            if getattr(self, 'staged_receipt', None):
                ans = messagebox.askyesnocancel("Unsaved Receipt", "You have an unsaved receipt staged in memory.\n\nDo you want to save it (Populate PO Log) before switching POs?")
                if ans is True:
                    self.upload_receipt()
                    return
                elif ans is None:
                    return
                else:
                    self.staged_receipt = None
                    self.receipt_path_var.set("")

            sel = self.list_recent.curselection()
            if not sel or "PO#" not in self.list_recent.get(sel[0]): return
            
            po_id = self.list_recent.get(sel[0]).split('|')[0].replace("PO#", "").strip()
            if not po_id:
                return
            self.box_search_id.delete(0, tk.END); self.box_search_id.insert(0, po_id)
            
            if self.debounce_timer: self.root.after_cancel(self.debounce_timer)
            self.debounce_timer = self.root.after(800, self.search_po)

    def check_input(self, event):
        if event.keysym in ['Up', 'Down', 'Return', 'Escape', 'Tab', 'Left', 'Right']: return
        w = event.widget
        k = 'suppliers' if w == self.box_supplier else self.widget_map.get(w)
        if not k: return
        t = w.get()
        w['values'] = self.history[k] if t == '' else [i for i in self.history[k] if t.lower() in i.lower()]

    def _filename_matches_po(self, filename, po_id):
        return bool(re.search(rf'(?i)(?:PO\s*-\s*|PO-){re.escape(str(po_id).strip())}(?!\d)', filename))

    def _find_po_files(self, folder, po_id, prefixes, recursive=False):
        if not folder or not os.path.isdir(folder):
            return []
        patterns = []
        for p_str in prefixes:
            patterns.append(f"{p_str}, PO - {po_id},*")
            patterns.append(f"*, {p_str}, *, PO - {po_id},*")
            patterns.append(f"*{p_str}*PO - {po_id}*page*")
            patterns.append(f"*{p_str}*PO - {po_id}*DOC*")
            
            # New format patterns
            patterns.append(f"*, {p_str}, PO-{po_id},*")
            patterns.append(f"*{p_str}*PO-{po_id}*DOC*")
            
        if recursive:
            patterns.extend([f"*PO - {po_id}*", f"*PO-{po_id}*"])
        found = []
        for pat in patterns:
            found.extend(glob.glob(os.path.join(folder, pat)))
            if recursive:
                found.extend(glob.glob(os.path.join(folder, "**", pat), recursive=True))
        return [p for p in dict.fromkeys(found) if os.path.isfile(p) and self._filename_matches_po(os.path.basename(p), po_id)]

    def check_for_existing_files(self, po_id):
        if not po_id: return
        for p_str, fldr, container, empty_lbl, k in [
            ("ESTIMATE", self.cm.estimate_folder, self.estimate_preview_container, self.estimate_preview_label, "estimate"),
            ("RECEIPT", self.cm.receipt_folder, self.receipt_preview_container, self.receipt_preview_label, "receipt"),
            ("PACKING SLIP", self.cm.packing_folder, self.packing_preview_container, self.packing_preview_label, "packing"),
        ]:
            found = self._find_po_files(fldr, po_id, [p_str], recursive=(k == "receipt"))
            found = self._sort_page_files(found)
            self.display_page_previews(found, container, empty_lbl, k, p_str)
            has_files = bool(found)
            if k == "estimate": self.btn_ai_extract_est.config(state='normal' if has_files else 'disabled')
            if k == "receipt": 
                self.btn_ai_extract_rec.config(state='normal' if has_files else 'disabled')
            if has_files:
                empty_lbl.target_file = found[0]
            elif hasattr(empty_lbl, 'target_file'):
                empty_lbl.target_file = None

    def _extra_doc_number(self, filepath):
        name = os.path.basename(filepath)
        doc = re.search(r'(?i),\s*DOC\s+(\d+)\b', name)
        if doc:
            return int(doc.group(1))
        page = re.search(r'(?i)\bpage\s+(\d+)\b', name)
        if page:
            return int(page.group(1))
        return None

    def _sort_page_files(self, files):
        def key(path):
            doc = self._extra_doc_number(path)
            try:
                ctime = os.path.getctime(path)
            except OSError:
                ctime = 0
            return (doc if doc is not None else 0, ctime, os.path.basename(path).lower())
        return sorted(files, key=key)

    def _auto_orient_image(self, filepath):
        """Content-based orientation correction for landscape images that should be portrait."""
        ext = os.path.splitext(filepath)[1].lower()
        if ext not in [".png", ".jpg", ".jpeg", ".bmp"]:
            return
            
        try:
            with Image.open(filepath) as img:
                if img.width <= img.height:
                    return # Already portrait or square, leave it alone
                
                # It is landscape. Check if it contains vertical text lines.
                arr = np.array(img.convert('L'))
                row_means = np.mean(arr, axis=1)
                col_means = np.mean(arr, axis=0)
                var_row = np.var(row_means)
                var_col = np.var(col_means)
                
                # If column variance is significantly higher than row variance, 
                # the text lines run vertically relative to the image borders.
                # This means it's a portrait document sideways. Rotate to portrait.
                if var_col > var_row * 1.15:
                    rotated = img.rotate(-90, expand=True)
                    rotated.save(filepath)
                    logging.info(f"Auto-rotated landscape image to portrait based on content: {filepath}")
        except Exception as e:
            logging.error(f"Failed to auto-orient image {filepath}: {e}")

    def _make_page_thumb(self, filepath, max_w, max_h):
        ext = os.path.splitext(filepath)[1].lower()
        img = None
        if ext == ".pdf" and PDF_PREVIEW_AVAILABLE:
            try:
                pix = fitz.open(filepath).load_page(0).get_pixmap(alpha=False)
                img = Image.frombytes("RGB", [pix.width, pix.height], pix.samples)
            except Exception:
                img = None
        elif ext in [".png", ".jpg", ".jpeg", ".bmp", ".gif", ".tiff"]:
            try:
                img = Image.open(filepath)
            except Exception:
                img = None
        if not img:
            return None
        img.thumbnail((max_w, max_h), Image.Resampling.LANCZOS)
        return ImageTk.PhotoImage(img)

    def _bind_open_file(self, widget, filepath):
        widget.target_file = filepath
        widget.config(cursor="hand2")
        widget.bind("<Button-1>", self.open_file_from_preview)
        ToolTip(widget, f"Click to open: {os.path.basename(filepath)}")

    def display_page_previews(self, files, container, empty_lbl, ref_key, prefix):
        for child in list(container.winfo_children()):
            if child is not empty_lbl:
                child.destroy()
        self.tk_preview_pages[ref_key] = []
        if not files:
            empty_lbl.pack(fill=tk.BOTH, expand=True)
            empty_lbl.config(image='', text=f"No {prefix.title()} on File", background="#e0e0e0", cursor="")
            empty_lbl.unbind("<Button-1>")
            return
        empty_lbl.pack_forget()
        grid = tk.Frame(container, bg="#e0e0e0")
        grid.pack(fill=tk.BOTH, expand=True)
        grid.columnconfigure(0, weight=1)
        grid.columnconfigure(1, weight=1)
        for i, path in enumerate(files):
            r, c = divmod(i, 2)
            grid.rowconfigure(r, weight=1)
            doc_num = self._extra_doc_number(path)
            label_num = doc_num or 1
            label = f"DOC {label_num}"
            tile = tk.Frame(grid, bg="white", highlightbackground="#888888", highlightthickness=1)
            tile.grid(row=r, column=c, sticky="nsew", padx=5, pady=5)
            thumb = self._make_page_thumb(path, 155, 160)
            if thumb:
                self.tk_preview_pages[ref_key].append(thumb)
                body = tk.Label(tile, image=thumb, bg="white")
            else:
                body = tk.Label(tile, text=str(label_num), bg="white", font=("Source Code Pro", 28, "bold"), fg="#444444")
            body.pack(fill=tk.BOTH, expand=True, padx=4, pady=(4, 0))
            cap = tk.Label(tile, text=label, bg="white", font=("Source Code Pro", 9, "bold"))
            cap.pack(side=tk.BOTTOM, pady=(0, 4))
            for w in (tile, body, cap):
                self._bind_open_file(w, path)

    def open_file_from_preview(self, event):
        w = event.widget
        if hasattr(w, 'target_file') and w.target_file:
            try:
                if sys.platform == 'win32': os.startfile(w.target_file)
                elif sys.platform == 'darwin': subprocess.call(('open', w.target_file))
                else: subprocess.call(('xdg-open', w.target_file))
            except: webbrowser.open(w.target_file)

    def toggle_right_panel(self, enable=True, po_id=None, url=None, file_id=None):
        st = 'normal' if enable else 'disabled'
        self.current_po_file_id, self.current_po_url = file_id, url
        
        for b in [self.btn_open_browser, self.btn_push_po, self.btn_pull_po, 
                  self.btn_browse_estimate, self.btn_upload_estimate,
                  self.btn_browse_receipt, self.btn_upload_receipt, 
                  self.btn_browse_packing, self.btn_upload_packing]: b.config(state=st)
        
        if self.date_button: self.date_button.config(state=st)
        for w in self.extra_inputs.values(): w.config(state='readonly' if isinstance(w, ttk.Combobox) and enable else st)
        if po_id: self.update_section_headers(po_id, True); self.check_for_existing_files(po_id)
        else:
            self.update_section_headers(None, False)
            self.estimate_path_var.set(""); self.receipt_path_var.set(""); self.packing_slip_path_var.set("")
            
            self.display_page_previews([], self.estimate_preview_container, self.estimate_preview_label, "estimate", "ESTIMATE")
            self.display_page_previews([], self.receipt_preview_container, self.receipt_preview_label, "receipt", "RECEIPT")
            self.display_page_previews([], self.packing_preview_container, self.packing_preview_label, "packing", "PACKING SLIP")
            self.estimate_preview_label.config(text="No Preview Available")
            self.receipt_preview_label.config(text="No Preview Available")
            self.packing_preview_label.config(text="No Preview Available")
                
            self.btn_ai_extract_est.config(state='disabled')
            self.btn_ai_extract_rec.config(state='disabled')

    def update_section_headers(self, po_id, active=True):
        txt = f" - {po_id}" if active else ""
        c = "green" if active else "black"
        
        # New Logic: PO Document header turns gray if no file exists in Drive
        po_header_color = "green" if (active and self.current_po_file_id) else "gray" if active else "black"
        
        self.active_po_number = po_id if active else None
        
        # Update the toggle buttons text instead of the removed PO LOG header label
        if hasattr(self, 'toggle_buttons') and self.toggle_buttons:
            self.toggle_buttons[0].config(text=f"PO LOG{txt}")
            # Ensure text colors are applied to the toggle buttons appropriately if desired,
            # though style configuring ttk Buttons per-instance text color requires custom styles.
            # We'll just update the text for now to reflect the active PO.
            
        self.lbl_head_po.config(text=f"PO{txt}", foreground=po_header_color)
        self.lbl_head_estimate.config(text=f"QUOTES RECEIVED{txt}", foreground=c)
        self.lbl_head_receipt.config(text=f"ORDER RECEIPT{txt}", foreground=c)
        self.lbl_head_packing.config(text=f"PACKING LIST{txt}", foreground=c)

    def clear_form(self):
        if getattr(self, 'staged_receipt', None):
            ans = messagebox.askyesnocancel("Unsaved Receipt", "You have an unsaved receipt staged in memory.\n\nDo you want to save it (Populate PO Log) before clearing?")
            if ans is True:
                self.upload_receipt()
                return
            elif ans is None:
                return
            else:
                self.staged_receipt = None
                self.receipt_path_var.set("")

        self.editing_row_index = None
        self.log_requestor = None
        self.box_search_id.delete(0, tk.END)
        self.btn_submit.config(text="PUSH TO PO LOG")
        for w, k in self.widget_map.items(): w.set(''); w['values'] = self.history[k]
        for w in [self.box_desc, self.box_cost, self.box_comment]: w.delete(0, tk.END)
        self.box_supplier.set(''); self.po_panel_supplier_var.set('')
        self.toggle_right_panel(enable=False)
        for w in self.extra_inputs.values():
            if isinstance(w, ttk.Entry): w.config(state='normal'); w.delete(0, tk.END); w.config(state='disabled')
            else: w.set('')
        self.status_var.set("Form cleared.")
        self.box_code.focus_set()
        self.update_section_headers(None, active=False)

if __name__ == "__main__":
    root = TkinterDnD.Tk() if DND_AVAILABLE else tk.Tk()
    app = PurchaseLoggerGUI(root)
    root.mainloop()