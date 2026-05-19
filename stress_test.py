import tkinter as tk
from tkinter import ttk, scrolledtext
import threading
import requests
import time
import json
from concurrent.futures import ThreadPoolExecutor, as_completed
from collections import defaultdict
from datetime import datetime

# ── Constants ──────────────────────────────────────────────────────────────────
DEFAULT_URL    = "http://localhost:3000"
DEFAULT_APIKEY = "sk-8f802afdc7cf9f2a0dc78296db47825e"
MODELS = [
    "gemini-2.5-flash",
    "gemini-2.5-flash-lite",
    "gemini-2.5-pro",
    "gemini-3-flash-preview",
    "gemini-3-pro-preview",
    "gemini-3.1-flash-lite-preview",
    "gemini-3.1-pro-preview",
]

# ── Styles ─────────────────────────────────────────────────────────────────────
BG       = "#1e1e2e"
BG2      = "#2a2a3e"
FG       = "#cdd6f4"
ACCENT   = "#89b4fa"
GREEN    = "#a6e3a1"
RED      = "#f38ba8"
YELLOW   = "#f9e2af"
GRAY     = "#585b70"
FONT     = ("Segoe UI", 10)
FONT_B   = ("Segoe UI", 10, "bold")
FONT_MONO= ("Consolas", 9)

# ── Helper ─────────────────────────────────────────────────────────────────────
def make_request(url, api_key, model, messages, timeout=30):
    endpoint = f"{url.rstrip('/')}/v1/chat/completions"
    headers  = {"Authorization": f"Bearer {api_key}", "Content-Type": "application/json"}
    payload  = {"model": model, "messages": messages, "stream": False}
    t0 = time.time()
    try:
        r = requests.post(endpoint, headers=headers, json=payload, timeout=timeout)
        elapsed = round((time.time() - t0) * 1000)
        content = ""
        try:
            data = r.json()
            content = data.get("choices", [{}])[0].get("message", {}).get("content", "")
        except Exception:
            content = r.text[:200]
        return {"status": r.status_code, "ms": elapsed, "content": content, "error": None}
    except requests.exceptions.Timeout:
        return {"status": 0, "ms": round((time.time()-t0)*1000), "content": "", "error": "Timeout"}
    except Exception as e:
        return {"status": 0, "ms": round((time.time()-t0)*1000), "content": "", "error": str(e)}


# ══════════════════════════════════════════════════════════════════════════════
class App(tk.Tk):
    def __init__(self):
        super().__init__()
        self.title("AIClient2API Stress Tester")
        self.geometry("900x700")
        self.configure(bg=BG)
        self.resizable(True, True)
        self._stop_flag = False
        self._build_ui()

    # ── Common header ──────────────────────────────────────────────────────────
    def _build_ui(self):
        # Header
        hdr = tk.Frame(self, bg=BG, pady=8)
        hdr.pack(fill="x", padx=16)
        tk.Label(hdr, text="AIClient2API  Stress Tester", font=("Segoe UI", 14, "bold"),
                 bg=BG, fg=ACCENT).pack(side="left")

        # Server / Key row
        cfg = tk.Frame(self, bg=BG2, padx=12, pady=8)
        cfg.pack(fill="x", padx=16, pady=(0, 8))

        tk.Label(cfg, text="Server URL", bg=BG2, fg=FG, font=FONT_B).grid(row=0, column=0, sticky="w", padx=(0,6))
        self.var_url = tk.StringVar(value=DEFAULT_URL)
        tk.Entry(cfg, textvariable=self.var_url, bg=BG, fg=FG, insertbackground=FG,
                 relief="flat", font=FONT, width=30).grid(row=0, column=1, sticky="ew", padx=(0,16))

        tk.Label(cfg, text="API Key", bg=BG2, fg=FG, font=FONT_B).grid(row=0, column=2, sticky="w", padx=(0,6))
        self.var_key = tk.StringVar(value=DEFAULT_APIKEY)
        tk.Entry(cfg, textvariable=self.var_key, bg=BG, fg=FG, insertbackground=FG,
                 relief="flat", font=FONT, width=38).grid(row=0, column=3, sticky="ew")
        cfg.columnconfigure(1, weight=1)
        cfg.columnconfigure(3, weight=2)

        # Tabs
        style = ttk.Style(self)
        style.theme_use("clam")
        style.configure("TNotebook",           background=BG,  borderwidth=0)
        style.configure("TNotebook.Tab",       background=BG2, foreground=FG,
                        padding=[14, 6], font=FONT_B)
        style.map("TNotebook.Tab",
                  background=[("selected", BG), ("active", BG)],
                  foreground=[("selected", ACCENT)])
        style.configure("TProgressbar", troughcolor=BG2, background=ACCENT, thickness=8)

        nb = ttk.Notebook(self)
        nb.pack(fill="both", expand=True, padx=16, pady=(0, 12))

        tab1 = tk.Frame(nb, bg=BG)
        tab2 = tk.Frame(nb, bg=BG)
        nb.add(tab1, text="Batch Stress Test")
        nb.add(tab2, text="Chat / Translation Test")

        self._build_batch(tab1)
        self._build_chat(tab2)

    # ══════════════════════════════════════════════════════════════════════════
    # TAB 1 – Batch
    # ══════════════════════════════════════════════════════════════════════════
    def _build_batch(self, parent):
        # ── Config row ──
        cfg = tk.Frame(parent, bg=BG2, padx=12, pady=10)
        cfg.pack(fill="x", padx=12, pady=(12, 6))

        def lbl(master, text, col):
            tk.Label(master, text=text, bg=BG2, fg=FG, font=FONT_B).grid(
                row=0, column=col, sticky="w", padx=(0, 4))

        lbl(cfg, "Model", 0)
        self.b_model = ttk.Combobox(cfg, values=MODELS, state="readonly",
                                    font=FONT, width=26)
        self.b_model.current(0)
        self.b_model.grid(row=0, column=1, padx=(0, 16))

        lbl(cfg, "Total Requests", 2)
        self.b_total = tk.StringVar(value="20")
        tk.Entry(cfg, textvariable=self.b_total, bg=BG, fg=FG, insertbackground=FG,
                 relief="flat", font=FONT, width=6).grid(row=0, column=3, padx=(0, 16))

        lbl(cfg, "Concurrent", 4)
        self.b_conc = tk.StringVar(value="5")
        tk.Entry(cfg, textvariable=self.b_conc, bg=BG, fg=FG, insertbackground=FG,
                 relief="flat", font=FONT, width=6).grid(row=0, column=5, padx=(0, 16))

        lbl(cfg, "Timeout (s)", 6)
        self.b_timeout = tk.StringVar(value="30")
        tk.Entry(cfg, textvariable=self.b_timeout, bg=BG, fg=FG, insertbackground=FG,
                 relief="flat", font=FONT, width=6).grid(row=0, column=7)

        # ── Prompt ──
        pf = tk.Frame(parent, bg=BG)
        pf.pack(fill="x", padx=12, pady=(4, 4))
        tk.Label(pf, text="Prompt  (sent for every request)", bg=BG, fg=GRAY, font=FONT).pack(anchor="w")
        self.b_prompt = tk.Text(pf, height=3, bg=BG2, fg=FG, insertbackground=FG,
                                relief="flat", font=FONT, wrap="word")
        self.b_prompt.insert("1.0", "Say hello in one sentence.")
        self.b_prompt.pack(fill="x")

        # ── Buttons ──
        bf = tk.Frame(parent, bg=BG)
        bf.pack(fill="x", padx=12, pady=4)
        self.btn_start = tk.Button(bf, text="Start Test", command=self._start_batch,
                                   bg=ACCENT, fg="#1e1e2e", relief="flat",
                                   font=FONT_B, padx=18, pady=5, cursor="hand2")
        self.btn_start.pack(side="left", padx=(0, 8))
        self.btn_stop = tk.Button(bf, text="Stop", command=self._stop_batch,
                                  bg=GRAY, fg=FG, relief="flat",
                                  font=FONT_B, padx=18, pady=5, cursor="hand2",
                                  state="disabled")
        self.btn_stop.pack(side="left")
        self.btn_clear_b = tk.Button(bf, text="Clear", command=self._clear_batch,
                                     bg=BG2, fg=FG, relief="flat",
                                     font=FONT, padx=14, pady=5, cursor="hand2")
        self.btn_clear_b.pack(side="left", padx=8)

        # ── Progress ──
        pbar_f = tk.Frame(parent, bg=BG)
        pbar_f.pack(fill="x", padx=12, pady=(2, 2))
        self.b_progress = ttk.Progressbar(pbar_f, orient="horizontal", mode="determinate")
        self.b_progress.pack(fill="x")
        self.b_prog_lbl = tk.Label(pbar_f, text="", bg=BG, fg=GRAY, font=FONT)
        self.b_prog_lbl.pack(anchor="e")

        # ── Stats bar ──
        sf = tk.Frame(parent, bg=BG2, padx=10, pady=6)
        sf.pack(fill="x", padx=12, pady=(2, 4))
        self.stat_vars = {}
        for i, (key, label, color) in enumerate([
            ("ok",    "2xx OK",   GREEN),
            ("e429",  "429",      YELLOW),
            ("e500",  "5xx",      RED),
            ("other", "Other",    GRAY),
            ("err",   "Net Err",  RED),
            ("avg",   "Avg ms",   ACCENT),
            ("total", "Done",     FG),
        ]):
            tk.Label(sf, text=label, bg=BG2, fg=GRAY, font=FONT).grid(row=0, column=i*2, sticky="w", padx=(8,2))
            v = tk.StringVar(value="0")
            self.stat_vars[key] = v
            tk.Label(sf, textvariable=v, bg=BG2, fg=color, font=FONT_B, width=6).grid(row=0, column=i*2+1, sticky="w")

        # ── Log ──
        tk.Label(parent, text="Request Log", bg=BG, fg=GRAY, font=FONT).pack(anchor="w", padx=12)
        self.b_log = scrolledtext.ScrolledText(parent, bg=BG2, fg=FG, relief="flat",
                                               font=FONT_MONO, wrap="none")
        self.b_log.pack(fill="both", expand=True, padx=12, pady=(2, 12))
        self.b_log.tag_config("ok",   foreground=GREEN)
        self.b_log.tag_config("err",  foreground=RED)
        self.b_log.tag_config("warn", foreground=YELLOW)
        self.b_log.tag_config("info", foreground=ACCENT)

    def _start_batch(self):
        self._stop_flag = False
        self.btn_start.config(state="disabled")
        self.btn_stop.config(state="normal")
        threading.Thread(target=self._run_batch, daemon=True).start()

    def _stop_batch(self):
        self._stop_flag = True
        self.btn_stop.config(state="disabled")

    def _clear_batch(self):
        self.b_log.delete("1.0", "end")
        for k in self.stat_vars:
            self.stat_vars[k].set("0")
        self.b_progress["value"] = 0
        self.b_prog_lbl.config(text="")

    def _run_batch(self):
        url     = self.var_url.get().strip()
        key     = self.var_key.get().strip()
        model   = self.b_model.get()
        prompt  = self.b_prompt.get("1.0", "end").strip()
        try:
            total   = int(self.b_total.get())
            conc    = int(self.b_conc.get())
            timeout = int(self.b_timeout.get())
        except ValueError:
            self._blog("Invalid numeric input\n", "err")
            self._reset_buttons()
            return

        messages = [{"role": "user", "content": prompt}]
        counters = defaultdict(int)
        times    = []
        done     = 0

        self.b_progress["maximum"] = total
        self._blog(f"[{datetime.now().strftime('%H:%M:%S')}] Starting {total} requests, concurrency={conc}, model={model}\n", "info")

        def task(idx):
            if self._stop_flag:
                return idx, None
            return idx, make_request(url, key, model, messages, timeout)

        with ThreadPoolExecutor(max_workers=conc) as ex:
            futures = {ex.submit(task, i+1): i+1 for i in range(total)}
            for fut in as_completed(futures):
                if self._stop_flag:
                    break
                idx, res = fut.result()
                done += 1
                self.b_progress["value"] = done
                self.b_prog_lbl.config(text=f"{done}/{total}")

                if res is None:
                    continue
                st = res["status"]
                ms = res["ms"]
                times.append(ms)

                if res["error"]:
                    counters["err"] += 1
                    tag = "err"
                    line = f"  #{idx:>3}  NET ERR  {res['error']}  ({ms}ms)\n"
                elif 200 <= st < 300:
                    counters["ok"] += 1
                    tag = "ok"
                    preview = res["content"][:60].replace("\n", " ")
                    line = f"  #{idx:>3}  {st}  {ms:>6}ms  {preview}\n"
                elif st == 429:
                    counters["e429"] += 1
                    tag = "warn"
                    line = f"  #{idx:>3}  {st} Too Many Requests  ({ms}ms)\n"
                elif st >= 500:
                    counters["e500"] += 1
                    tag = "err"
                    line = f"  #{idx:>3}  {st} Server Error  ({ms}ms)\n"
                else:
                    counters["other"] += 1
                    tag = "warn"
                    line = f"  #{idx:>3}  {st}  ({ms}ms)\n"

                self._blog(line, tag)
                self._update_stats(counters, times, done)

        avg = round(sum(times)/len(times)) if times else 0
        self._blog(f"\n[{datetime.now().strftime('%H:%M:%S')}] Done. {done} requests | avg {avg}ms\n", "info")
        self._update_stats(counters, times, done)
        self._reset_buttons()

    def _blog(self, text, tag=""):
        def _do():
            self.b_log.insert("end", text, tag)
            self.b_log.see("end")
        self.after(0, _do)

    def _update_stats(self, counters, times, done):
        avg = round(sum(times)/len(times)) if times else 0
        def _do():
            self.stat_vars["ok"].set(str(counters["ok"]))
            self.stat_vars["e429"].set(str(counters["e429"]))
            self.stat_vars["e500"].set(str(counters["e500"]))
            self.stat_vars["other"].set(str(counters["other"]))
            self.stat_vars["err"].set(str(counters["err"]))
            self.stat_vars["avg"].set(str(avg))
            self.stat_vars["total"].set(str(done))
        self.after(0, _do)

    def _reset_buttons(self):
        self.after(0, lambda: (
            self.btn_start.config(state="normal"),
            self.btn_stop.config(state="disabled"),
        ))

    # ══════════════════════════════════════════════════════════════════════════
    # TAB 2 – Chat / Translation
    # ══════════════════════════════════════════════════════════════════════════
    def _build_chat(self, parent):
        # ── Config row ──
        cfg = tk.Frame(parent, bg=BG2, padx=12, pady=10)
        cfg.pack(fill="x", padx=12, pady=(12, 6))

        tk.Label(cfg, text="Model", bg=BG2, fg=FG, font=FONT_B).grid(row=0, column=0, sticky="w", padx=(0,4))
        self.c_model = ttk.Combobox(cfg, values=MODELS, state="readonly", font=FONT, width=28)
        self.c_model.current(0)
        self.c_model.grid(row=0, column=1, padx=(0,16))

        tk.Label(cfg, text="Timeout (s)", bg=BG2, fg=FG, font=FONT_B).grid(row=0, column=2, sticky="w", padx=(0,4))
        self.c_timeout = tk.StringVar(value="60")
        tk.Entry(cfg, textvariable=self.c_timeout, bg=BG, fg=FG, insertbackground=FG,
                 relief="flat", font=FONT, width=6).grid(row=0, column=3)

        # ── System instruction ──
        sf = tk.Frame(parent, bg=BG)
        sf.pack(fill="x", padx=12, pady=(4, 2))
        tk.Label(sf, text="System Instruction", bg=BG, fg=GRAY, font=FONT).pack(anchor="w")
        self.c_system = tk.Text(sf, height=3, bg=BG2, fg=FG, insertbackground=FG,
                                relief="flat", font=FONT, wrap="word")
        self.c_system.insert("1.0", "You are a professional translator. Translate the user's text to Vietnamese accurately and naturally.")
        self.c_system.pack(fill="x")

        # ── Chat history ──
        tk.Label(parent, text="Conversation", bg=BG, fg=GRAY, font=FONT).pack(anchor="w", padx=12, pady=(8, 2))
        self.c_history = scrolledtext.ScrolledText(parent, bg=BG2, fg=FG, relief="flat",
                                                   font=FONT_MONO, wrap="word", state="disabled")
        self.c_history.pack(fill="both", expand=True, padx=12)
        self.c_history.tag_config("user",      foreground=ACCENT,  font=("Consolas", 9, "bold"))
        self.c_history.tag_config("assistant", foreground=GREEN)
        self.c_history.tag_config("meta",      foreground=GRAY)
        self.c_history.tag_config("error",     foreground=RED)

        # ── Input row ──
        inp = tk.Frame(parent, bg=BG, pady=6)
        inp.pack(fill="x", padx=12, pady=(4, 12))
        self.c_input = tk.Text(inp, height=3, bg=BG2, fg=FG, insertbackground=FG,
                               relief="flat", font=FONT, wrap="word")
        self.c_input.pack(side="left", fill="both", expand=True, padx=(0, 8))
        self.c_input.bind("<Control-Return>", lambda e: self._send_chat())

        btn_f = tk.Frame(inp, bg=BG)
        btn_f.pack(side="right")
        self.btn_send = tk.Button(btn_f, text="Send  (Ctrl+Enter)",
                                  command=self._send_chat,
                                  bg=ACCENT, fg="#1e1e2e", relief="flat",
                                  font=FONT_B, padx=14, pady=6, cursor="hand2")
        self.btn_send.pack(pady=(0, 4))
        tk.Button(btn_f, text="Clear Chat", command=self._clear_chat,
                  bg=BG2, fg=FG, relief="flat", font=FONT,
                  padx=14, pady=4, cursor="hand2").pack()

        self._chat_messages = []  # persistent history

    def _send_chat(self):
        text = self.c_input.get("1.0", "end").strip()
        if not text:
            return
        self.c_input.delete("1.0", "end")
        self.btn_send.config(state="disabled", text="Sending...")

        system_txt = self.c_system.get("1.0", "end").strip()
        self._chat_messages.append({"role": "user", "content": text})
        self._chat_append(f"You:  {text}\n", "user")

        def _run():
            url     = self.var_url.get().strip()
            key     = self.var_key.get().strip()
            model   = self.c_model.get()
            try:
                timeout = int(self.c_timeout.get())
            except ValueError:
                timeout = 60

            messages = []
            if system_txt:
                messages.append({"role": "system", "content": system_txt})
            messages.extend(self._chat_messages)

            res = make_request(url, key, model, messages, timeout)
            if res["error"]:
                self._chat_append(f"Error: {res['error']}\n\n", "error")
                self._chat_messages.pop()  # remove failed user msg
            elif res["status"] not in range(200, 300):
                msg = f"HTTP {res['status']}: {res['content'][:200]}\n\n"
                self._chat_append(msg, "error")
                self._chat_messages.pop()
            else:
                reply = res["content"]
                self._chat_messages.append({"role": "assistant", "content": reply})
                self._chat_append(f"AI ({model}):\n{reply}\n", "assistant")
                self._chat_append(f"[{res['ms']}ms]\n\n", "meta")

            self.after(0, lambda: self.btn_send.config(state="normal", text="Send  (Ctrl+Enter)"))

        threading.Thread(target=_run, daemon=True).start()

    def _chat_append(self, text, tag=""):
        def _do():
            self.c_history.config(state="normal")
            self.c_history.insert("end", text, tag)
            self.c_history.see("end")
            self.c_history.config(state="disabled")
        self.after(0, _do)

    def _clear_chat(self):
        self._chat_messages = []
        self.c_history.config(state="normal")
        self.c_history.delete("1.0", "end")
        self.c_history.config(state="disabled")


# ── Entry ──────────────────────────────────────────────────────────────────────
if __name__ == "__main__":
    app = App()
    app.mainloop()
