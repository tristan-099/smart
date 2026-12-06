"""SMART - Login/Sign-up + Dashboard (Grade Calculator, Predictor, Analyzer). Run: python smart_app.py"""
import hashlib, hmac, json, math, os, sqlite3, tkinter as tk
from datetime import datetime
from tkinter import messagebox as mb
BG, CARD, PILL, BLUE, NAVY, BTN, STAT, LINE, TOOL, TILE, GOLD, RED, NAVBG, YEL, OL = "#E8F1FA", "#D5DDE2", "#9FC5E0", "#2B6CD4", "#0B1F7A", "#2F566F", "#F5F3F6", "#2A2F9E", "#BFD0F5", "#FFF59A", "#E0A800", "#E02020", "#EAF0FB", "#F7C531", "#1F2A44"
SUB, COMP = "COMPUTER FUNDAMENTALS AND PROGRAMMING", [("Attendance", 10), ("Quiz / Seatworks / Acts.", 20), ("Major Exam", 30), ("Projects", 40)]   # grading weights in %
TOOLS = [("calc", "GRADE CALCULATOR", "Enter your scores and performance and it automatically calculates your grade based on the subject grading system.", "▦"),
         ("pred", "GRADE PREDICTOR", "Calculates the needed grade for final term based on the computed and target grade.", "%"),
         ("ana", "PERFORMANCE ANALYZER", "Analyzes your academic performance based on computed grades for each requirement.", "★")]
# ---------------- database + grade logic
DB = sqlite3.connect(os.path.join(os.path.dirname(os.path.abspath(__file__)), "smart_users.db"))
for _t, _need in (("users", {"full_name", "username", "password_hash", "salt", "created_at", "last_login"}), ("grades", {"username", "data"})):
    _have = {r[1] for r in DB.execute(f"PRAGMA table_info({_t})")}
    if _have and not _need <= _have:            # table left over from an older version of the app -> set it aside
        DB.execute(f"ALTER TABLE {_t} RENAME TO {_t}_old_{int(datetime.now().timestamp())}"); DB.commit()
DB.executescript("""CREATE TABLE IF NOT EXISTS users(id INTEGER PRIMARY KEY AUTOINCREMENT, full_name TEXT NOT NULL, username TEXT NOT NULL UNIQUE COLLATE NOCASE,
 password_hash BLOB NOT NULL, salt BLOB NOT NULL, created_at TEXT NOT NULL, last_login TEXT);
CREATE TABLE IF NOT EXISTS grades(username TEXT PRIMARY KEY COLLATE NOCASE, data TEXT NOT NULL);""")
hp, now = (lambda p, s: hashlib.pbkdf2_hmac("sha256", p.encode(), s, 200000)), (lambda: datetime.now().isoformat(timespec="seconds"))
def reg(n, u, p):
    s = os.urandom(16)
    try: DB.execute("INSERT INTO users(full_name,username,password_hash,salt,created_at) VALUES(?,?,?,?,?)", (n, u, hp(p, s), s, now())); DB.commit(); return True
    except sqlite3.IntegrityError: return False
def auth(u, p):
    r = DB.execute("SELECT full_name,username,password_hash,salt FROM users WHERE username=?", (u,)).fetchone()
    if r and hmac.compare_digest(r[2], hp(p, r[3])): DB.execute("UPDATE users SET last_login=? WHERE username=?", (now(), r[1])); DB.commit(); return {"name": r[0], "user": r[1]}
def load(u):
    r = DB.execute("SELECT data FROM grades WHERE username=?", (u,)).fetchone()
    d = json.loads(r[0]) if r else {"rows": [], "target": 85, "wf": 50}
    if len(d["rows"]) != len(COMP): d["rows"] = [[0, 100] for _ in COMP]      # older save with different components -> reset
    return d
def save(u, d): DB.execute("INSERT OR REPLACE INTO grades VALUES(?,?)", (u, json.dumps(d))); DB.commit()
pct = lambda r: min(100, r[0] / r[1] * 100) if r[1] > 0 else 0
avg = lambda d: sum(pct(r) * w / 100 for r, (_, w) in zip(d["rows"], COMP))
need = lambda d: (d["target"] - avg(d) * (1 - d["wf"] / 100)) / (d["wf"] / 100)
fmt = lambda n: f"{n:.2f}%"
ntxt = lambda d: (lambda n: "> 100%" if n > 100 else "0.00%" if n <= 0 else fmt(n))(need(d))
rem = lambda a: "Excellent" if a >= 90 else "Very Good" if a >= 85 else "Satisfactory" if a >= 75 else "Needs Improvement"
# ---------------- UI helpers
L = lambda m, t, sz=12, st="normal", fg="#111", fam="Georgia", **k: tk.Label(m, text=t, font=(fam, sz, st), fg=fg, bg=m["bg"], **k)
class Round(tk.Canvas):                       # rounded box; put children in .f (fit=True shrinks to content)
    def __init__(s, m, fill, line="", r=18, pad=12, fit=False):
        super().__init__(m, bg=m["bg"], highlightthickness=0, width=10, height=10); s.a = (fill, line, r, pad, fit)
        s.f = tk.Frame(s, bg=fill); s.w = s.create_window(pad, pad, window=s.f, anchor="nw"); s.bind("<Configure>", s.draw); s.f.bind("<Configure>", s.draw)
    def draw(s, _=None):
        fill, line, r, pad, fit = s.a; H = s.f.winfo_reqheight() + 2 * pad; W = s.f.winfo_reqwidth() + 2 * pad if fit else s.winfo_width()
        if W < 8: return
        s.config(height=H, **({"width": W} if fit else {})); r = min(r, H // 2, W // 2); x, y = W - 1, H - 1; s.delete("bg")
        s.create_polygon(r, 1, x - r, 1, x, 1, x, r, x, y - r, x, y, x - r, y, r, y, 1, y, 1, y - r, 1, r, 1, 1, smooth=True, fill=fill, outline=line, width=1.5, tags="bg"); s.tag_lower("bg"); s.itemconfig(s.w, width=W - 2 * pad)
    def click(s, cmd):
        for w in (s, s.f, *s.f.winfo_children()): w.bind("<Button-1>", lambda e: cmd()); w.config(cursor="hand2")
def pill(m, t, cmd, fill=BTN, fg="#0D1B26", sz=16, fit=False):
    r = Round(m, fill, "black", r=40, pad=8, fit=fit); L(r.f, t, sz, "bold", fg, "Courier New").pack(padx=14 if fit else 0); r.click(cmd); return r
class PEntry(tk.Entry):                       # entry with placeholder (optionally masked)
    def __init__(s, m, ph, pw=False):
        super().__init__(m, bg=PILL, fg="#1F2D3A", relief="flat", bd=0, highlightthickness=0, font=("Courier New", 13)); s.ph, s.pw, s.on = ph, pw, False
        s.bind("<FocusIn>", s.i); s.bind("<FocusOut>", s.o); s.o()
    def i(s, _=None):
        if s.on: s.delete(0, "end"); s.config(fg="#1F2D3A", show="*" if s.pw else ""); s.on = False
    def o(s, _=None):
        if not s.get(): s.config(fg="#3C4C5A", show=""); s.insert(0, s.ph); s.on = True
    val = lambda s: "" if s.on else s.get()
def num(m, get, put, cb, w=8):                     # number box: put(value) on every edit, then cb()
    v = tk.StringVar(value=f"{get():g}"); e = tk.Entry(m, textvariable=v, width=w, font=("Helvetica", 13), relief="solid", bd=1, justify="center")
    def ch(*_):
        try: put(max(0.0, float(v.get())))
        except ValueError: put(0.0)
        cb()
    v.trace_add("write", ch); return e
def scroll(m):
    c = tk.Canvas(m, bg=BG, highlightthickness=0); c.pack(fill="both", expand=True); f = tk.Frame(c, bg=BG); w = c.create_window(0, 0, window=f, anchor="n")
    c.bind("<Configure>", lambda e: (c.coords(w, e.width // 2, 0), c.itemconfig(w, width=min(e.width, 800)))); f.bind("<Configure>", lambda e: c.config(scrollregion=c.bbox("all")))
    for ev, n in (("<MouseWheel>", 0), ("<Button-4>", -1), ("<Button-5>", 1)): m.bind_all(ev, lambda e, n=n: c.yview_scroll(n or (-1 if e.delta > 0 else 1), "units"))
    return f
def art(c, ill):                              # logo + title (+ books/calculator/star illustration)
    rr = lambda x1, y1, x2, y2, r, **k: c.create_polygon(x1 + r, y1, x2 - r, y1, x2, y1, x2, y1 + r, x2, y2 - r, x2, y2, x2 - r, y2, x1 + r, y2, x1, y2, x1, y2 - r, x1, y1 + r, x1, y1, smooth=True, **k)
    st = lambda cx, cy, R, r: [v for i in range(10) for v in (cx + (R if i % 2 == 0 else r) * math.cos(math.radians(-90 + 36 * i)), cy + (R if i % 2 == 0 else r) * math.sin(math.radians(-90 + 36 * i)))]
    c.create_polygon(153, 68, 153, 84, 168, 92, 183, 84, 183, 68, fill="#2757B5", outline=OL, width=2); c.create_polygon(138, 58, 168, 44, 200, 58, 168, 72, fill="#2F6FD8", outline=OL, width=2); c.create_polygon(st(168, 58, 9, 4), fill=YEL, outline=OL)
    c.create_text(168, 118, text="SMART", font=("Helvetica", 32, "bold"), fill=BLUE); c.create_text(168, 160, text="Student Monitoring, Analysis, &\nResult Tracking System", font=("Helvetica", 11), fill="#555B61", justify="center")
    if ill:
        c.create_oval(80, 276, 260, 292, fill="#D3E3F5", outline="")
        for y, col in ((212, "#9CC3EA"), (236, "#4C84D6"), (260, "#F29D1F")): rr(125, y, 216, y + 22, 8, fill=col, outline=OL, width=2); rr(150, y + 4, 214, y + 18, 4, fill="#F3F7FB", outline=OL)
        c.create_polygon(172, 205, 200, 190, 232, 205, 200, 218, fill="#2F6FD8", outline=OL, width=2); rr(90, 222, 140, 282, 8, fill="#3B73C6", outline=OL, width=2); rr(95, 228, 135, 246, 4, fill="#DCE9F7", outline=OL)
        for r in range(4):
            for k in range(3): rr(97 + 13 * k, 251 + 7.5 * r, 106 + 13 * k, 256.5 + 7.5 * r, 2, fill=YEL if k == 2 and r < 2 else "white", outline=OL)
        c.create_polygon(st(228, 250, 27, 14), fill=YEL, outline=OL, width=2); [c.create_oval(x, 246, x + 3, 250, fill=OL) for x in (219, 234)]; c.create_arc(222, 248, 234, 260, start=200, extent=140, style="arc", outline=OL, width=2)
    c.move("all", 0, -40)
# ---------------- app
class App(tk.Tk):
    def __init__(s):
        super().__init__(); s.title("SMART"); s.geometry("480x820"); s.minsize(440, 700); s.config(bg=BG)
        try: s.state("zoomed")
        except tk.TclError: pass
        s.login()
    def report_callback_exception(s, exc, val, tb):          # Tk normally hides errors from button clicks; show them
        import traceback; traceback.print_exception(exc, val, tb); mb.showerror("SMART - error", f"{exc.__name__}: {val}")
    def clear(s):
        for ev in ("<MouseWheel>", "<Button-4>", "<Button-5>"): s.unbind_all(ev)
        for w in s.winfo_children(): w.destroy()
    def login(s, su=False):
        s.clear(); w = tk.Frame(s, bg=BG); w.place(relx=.5, rely=.5, anchor="center", width=420); E = {}
        c = tk.Canvas(w, width=336, height=140 if su else 260, bg=BG, highlightthickness=0); art(c, not su); c.pack()
        card = Round(w, CARD, r=16, pad=24); card.pack(fill="x", padx=16, pady=16); f = card.f
        L(f, "CREATE ACCOUNT" if su else "WELCOME BACK!", 18, "bold italic", NAVY).pack(pady=(0, 8))
        L(f, "Fill in the details below to join." if su else "Please enter your username\nand password to proceed.", 13).pack(pady=(0, 10))
        for k, ph, pw in (("name", "FULL NAME", 0), ("user", "USERNAME", 0), ("pw", "PASSWORD", 1), ("pw2", "CONFIRM PASSWORD", 1)):
            if su or k in ("user", "pw"): r = Round(f, PILL, r=40, pad=9); E[k] = PEntry(r.f, ph, pw); E[k].pack(fill="x", padx=14); r.pack(fill="x", pady=6); E[k].bind("<Return>", lambda e: go())
        msg = L(f, "", 11, fg=RED, fam="Helvetica", wraplength=300); msg.pack()
        def bad(t): msg.config(text=t); mb.showerror("SMART", t)       # inline red message + popup
        def go():
            msg.config(text=""); n, u, p, p2 = (E[k].val() if k in E else "" for k in ("name", "user", "pw", "pw2")); n, u = n.strip(), u.strip()
            if not su:
                if not (u and p): return bad("Please enter your username and password.")
                r = auth(u, p)
                if r: s.user, s.d = r, load(r["user"]); s.home()
                else: bad("Incorrect username or password.")
                return
            err = ("Please fill in every field." if not (n and u and p and p2) else "Username must be 3+ characters with no spaces." if len(u) < 3 or " " in u else "Password must be at least 6 characters."
                   if len(p) < 6 else "Passwords do not match." if p != p2 else "That username is already taken." if not reg(n, u, p) else "")
            if err: bad(err)
            else: mb.showinfo("Success", "Account created! You can now log in."); s.login()
        pill(f, "SIGN UP" if su else "LOG IN", go).pack(fill="x", pady=(18, 10)); lk = tk.Frame(f, bg=CARD); lk.pack()
        L(lk, "Already have an account? " if su else "Don’t have an account? ").pack(side="left"); t = L(lk, "Log in." if su else "Sign up here.", fg="#1F5FBF", cursor="hand2"); t.pack(side="left"); t.bind("<Button-1>", lambda e: s.login(not su))
    def home(s, tab="dash"):
        s.clear(); u, d = s.user, s.d; top = tk.Frame(s, bg=BG); top.pack(fill="x", padx=20, pady=12)
        so = L(top, "⎋ Sign Out", 14, fg=RED, cursor="hand2"); so.pack(side="left"); so.bind("<Button-1>", lambda e: s.login()); L(top, "SMART", 20, "bold", BLUE, "Helvetica").pack(side="right")
        nav = Round(s, NAVBG, r=24, pad=6); nav.pack(side="bottom", fill="x")
        for i, (k, t, g) in enumerate((("dash", "Dashboard", "⌂"), ("calc", "Grade calculator", "▦"), ("pred", "Grade predictor", "%"), ("ana", "Performance analyzer", "★"))):
            b = tk.Frame(nav.f, bg=TOOL if k == tab else NAVBG); b.grid(row=0, column=i, sticky="nsew", padx=3); nav.f.columnconfigure(i, weight=1, uniform="n")
            L(b, g, 20, "bold", GOLD, "Arial").pack(); L(b, t, 9, fam="Helvetica", wraplength=80).pack()
            for w in (b, *b.winfo_children()): w.config(cursor="hand2"); w.bind("<Button-1>", lambda e, k=k: s.home(k))
        f = scroll(s); P = lambda w, **k: w.pack(fill="x", padx=20, **k)
        def save_(): save(u["user"], d)
        def head(t): P(L(f, t, 20, "bold italic", NAVY, anchor="w"), pady=(6, 0)); P(L(f, SUB, 12, "bold italic", anchor="w"), pady=(2, 12))
        def box(): b = Round(f, STAT, LINE, r=16, pad=12); P(b, pady=7); return b.f
        def res(t):
            b = Round(f, TOOL, r=18, pad=16); P(b, pady=10); L(b.f, t, 12).pack(); big = L(b.f, "", 30, "bold", NAVY, "Helvetica"); big.pack(); sm = L(b.f, "", 11, wraplength=300); sm.pack(); return big, sm
        if tab == "dash":
            P(L(f, f"Good day, {u['name'].split()[0]}!", 24, "bold", anchor="w"), pady=(6, 4)); P(L(f, "Here is the overview of your last activity.", 14, anchor="w"), pady=(0, 14))
            row = tk.Frame(f, bg=BG); P(row)
            for i, (t, v) in enumerate((("Computed General Average", fmt(avg(d))), ("Target grade for 1st term", fmt(d["target"])), ("Predicted needed grade for the final term", ntxt(d)))):
                c = Round(row, STAT, LINE, pad=10); c.grid(row=0, column=i, sticky="nsew", padx=5); row.columnconfigure(i, weight=1, uniform="s")
                L(c.f, t, 10, fg="#555B61", justify="left", anchor="w", wraplength=110).pack(fill="x"); L(c.f, v, 18, "bold", NAVY, "Helvetica").pack(pady=(18, 10))
            P(L(f, SUB, 13, "bold italic", anchor="w"), pady=(20, 6))
            for k, t, desc, g in TOOLS:
                c = Round(f, TOOL, pad=12); P(c, pady=8); c.f.columnconfigure(1, weight=1); tile = Round(c.f, TILE, pad=14, fit=True); tile.grid(row=0, column=0, padx=(0, 10)); L(tile.f, g, 26, "bold", GOLD, "Arial", width=2).pack()
                tx = tk.Frame(c.f, bg=TOOL); tx.grid(row=0, column=1, sticky="w"); L(tx, t, 14, "bold", NAVY, "Helvetica", anchor="w").pack(fill="x"); L(tx, desc, 10, anchor="w", justify="left", wraplength=170).pack(fill="x")
                pill(c.f, "GO", lambda k=k: s.home(k), "#0F1B7A", "white", 16, True).grid(row=0, column=2, padx=(10, 0))
        elif tab == "calc":
            head("GRADE CALCULATOR"); outs = []; b = box(); b.columnconfigure(0, weight=1)
            def upd():
                save_(); [o.config(text=fmt(pct(r)) + (" ⚠" if r[0] > r[1] else "")) for r, o in zip(d["rows"], outs)]; gav.config(text=fmt(avg(d))); gst.config(text=rem(avg(d)))
            for c, t in enumerate(("Component", "", "Weight", "Score", "Total", "Grade")): L(b, t, 10, "bold", "#555B61").grid(row=0, column=c, padx=3, pady=(0, 4), sticky="w" if c == 0 else "")
            for i, (n, w) in enumerate(COMP):
                L(b, n, 12, "bold", anchor="w", justify="left", wraplength=120).grid(row=i + 1, column=0, sticky="w", pady=7); L(b, "–", 12).grid(row=i + 1, column=1); L(b, f"{w}%", 12, "bold", NAVY).grid(row=i + 1, column=2, padx=3)
                for k in (0, 1): num(b, lambda i=i, k=k: d["rows"][i][k], lambda x, i=i, k=k: d["rows"][i].__setitem__(k, x), upd, 6).grid(row=i + 1, column=3 + k, padx=3)
                outs.append(L(b, "", 12, "bold", NAVY, "Helvetica")); outs[-1].grid(row=i + 1, column=5, padx=3)
            L(b, "TOTAL", 12, "bold", anchor="w").grid(row=len(COMP) + 1, column=0, sticky="w", pady=(8, 0)); L(b, f"{sum(w for _, w in COMP)}%", 12, "bold", NAVY).grid(row=len(COMP) + 1, column=2, pady=(8, 0))
            gav, gst = res("Computed General Average")
            def clr(): d["rows"] = [[0, 100] for _ in COMP]; save_(); s.home("calc")
            pill(f, "CLEAR ALL", clr, TOOL, NAVY, 12, True).pack(pady=8); upd()
        elif tab == "pred":
            head("GRADE PREDICTOR"); b = box(); L(b, "Computed General Average", 13, "bold", anchor="w").pack(fill="x"); av = L(b, "", 22, "bold", NAVY, "Helvetica", anchor="w"); av.pack(fill="x"); b = box()
            def upd():
                save_(); n = need(d); av.config(text=fmt(avg(d))); big.config(text=ntxt(d))
                sm.config(text="Not reachable even with a perfect final score. Try a lower target." if n > 100 else "Your target is already secured." if n <= 0 else f"You need at least {fmt(n)} in the final term to reach {fmt(d['target'])} overall.")
            for lab, key, fn in (("Target grade for 1st term (%)", "target", lambda x: min(100, x)), ("Weight of the final term (%)", "wf", lambda x: min(99, max(1, x or 50)))):
                r = tk.Frame(b, bg=STAT); r.pack(fill="x", pady=4); L(r, lab + "  ", 12).pack(side="left"); num(r, lambda key=key: d[key], lambda x, key=key, fn=fn: d.__setitem__(key, fn(x)), upd).pack(side="right")
            big, sm = res("Predicted needed grade for the final term"); P(L(f, "needed = (target − average × (100 − weight)%) ÷ weight%", 10, fg="#555B61", wraplength=360)); upd()
        else:
            head("PERFORMANCE ANALYZER"); p = [pct(r) for r in d["rows"]]; a = avg(d)
            for (n, _), v in zip(COMP, p):
                b = box(); r = tk.Frame(b, bg=STAT); r.pack(fill="x"); L(r, n, 13, "bold").pack(side="left"); L(r, f"{fmt(v)} · {rem(v)}", 11, fam="Helvetica").pack(side="right")
                tr = tk.Frame(b, bg=BG, height=14); tr.pack(fill="x", pady=(8, 0)); tk.Frame(tr, bg="#1E8E3E" if v >= 85 else "#C77700" if v >= 75 else "#C62828").place(relx=0, rely=0, relheight=1, relwidth=max(v, 1) / 100)
            big, sm = res("Overall standing"); big.config(text=fmt(a)); sm.config(text=rem(a) + (" – passing" if a >= 75 else " – below the 75% passing mark")); hi, lo = p.index(max(p)), p.index(min(p))
            P(L(f, f"Strongest: {COMP[hi][0]} ({fmt(p[hi])}). Weakest: {COMP[lo][0]} ({fmt(p[lo])}). " + (f"Focus on improving {COMP[lo][0]}." if a < 75 or p[lo] < 75 else "Keep up the consistent work."), 11, wraplength=360, justify="left", anchor="w"))
        L(f, "", 4).pack(pady=6)
if __name__ == "__main__":
    App().mainloop()

