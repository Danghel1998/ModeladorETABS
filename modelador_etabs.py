# -*- coding: utf-8 -*-
"""
MODELADOR ETABS EN VIVO  v0.1
Dibuja en planta, mira el 3D y el modelo se va creando en ETABS 22 al mismo tiempo.

Requisitos: Windows, ETABS 22 instalado, Python 3.9+ y  pip install comtypes
Ejecutar:   python modelador_etabs.py
"""
import math
import tkinter as tk
from tkinter import ttk, messagebox, filedialog
from tkinter.scrolledtext import ScrolledText

import os
import vista3d
from nucleo import (Modelo, PuenteETABS, ErrorETABS, leer_lista, acumular,
                    etiqueta_x, etiqueta_y, parametros_e030, espectro_e030,
                    ZONAS, SUELO_T, CATEGORIAS, SISTEMAS, CARPETA_DEFECTO, Historial)

COL_FONDO = "#1e2229"
COL_GRILLA = "#4b5563"
COL_COL = "#3b82f6"
COL_VIGA = "#f59e0b"
COL_LOSA = "#94a3b8"
COL_SEL = "#22c55e"
COL_TXT = "#e5e7eb"


class App(tk.Tk):
    def __init__(self):
        super().__init__()
        self.title("Modelador ETABS en vivo  ·  v0.5.1  (E.030 / E.060)")
        self.geometry("1450x880")
        self.minsize(1100, 700)
        self._poner_icono()

        self.mod = Modelo()
        self.etabs = PuenteETABS(self.log)
        self.vivo = tk.BooleanVar(value=True)
        self.modo = tk.StringVar(value="Columna")
        self.piso = tk.IntVar(value=self.mod.n_pisos)
        self.todos = tk.BooleanVar(value=False)
        self.sec_actual = {"Columna": "C40x40", "Viga": "V25x50", "Losa": "LOSA20"}
        self.nodo_ini = None
        self.raton = None
        self.yaw, self.pitch, self.zoom3d = math.radians(-35), math.radians(28), 1.0
        self._arrastre = None
        self.ruta = None

        self._estilos()
        self._menu()
        self.hist = Historial(lambda: self.mod)
        self._ui()
        for tecla in ("<Control-z>", "<Control-Z>"):
            self.bind(tecla, self.deshacer)
        for tecla in ("<Control-y>", "<Control-Y>", "<Control-Shift-z>", "<Control-Shift-Z>"):
            self.bind(tecla, self.rehacer)
        self._estado_hist()
        self._cargar_geometria_en_campos()
        self._refrescar_listas()
        self.after(100, self.redibujar)
        self.log("Listo. 1) Define geometría, materiales y secciones.  "
                 "2) Pestaña ETABS → Conectar y Construir.  3) Dibuja: se crea en vivo.")

    # ===================================================================== UI
    def _poner_icono(self):
        import sys
        base = getattr(sys, "_MEIPASS", os.path.dirname(os.path.abspath(__file__)))
        ruta = os.path.join(base, "recursos", "icono.ico")
        try:
            if os.path.exists(ruta):
                self.iconbitmap(default=ruta)
        except tk.TclError:
            pass
        try:                                    # icono propio en la barra de tareas
            import ctypes
            ctypes.windll.shell32.SetCurrentProcessExplicitAppUserModelID("Oliden.ModeladorETABS")
        except Exception:
            pass

    def _estilos(self):
        st = ttk.Style(self)
        try:
            st.theme_use("clam")
        except tk.TclError:
            pass
        st.configure("Treeview", rowheight=22)
        st.configure("Titulo.TLabel", font=("Segoe UI", 10, "bold"))
        st.configure("Acento.TButton", font=("Segoe UI", 10, "bold"))

    def _menu(self):
        mb = tk.Menu(self)
        a = tk.Menu(mb, tearoff=0)
        a.add_command(label="Nuevo", command=self.nuevo)
        a.add_command(label="Abrir…", command=self.abrir)
        a.add_command(label="Guardar", command=self.guardar)
        a.add_command(label="Guardar como…", command=lambda: self.guardar(True))
        a.add_separator()
        a.add_command(label="Salir", command=self.destroy)
        mb.add_cascade(label="Archivo", menu=a)
        ed = tk.Menu(mb, tearoff=0)
        ed.add_command(label="Deshacer\tCtrl+Z", command=self.deshacer)
        ed.add_command(label="Rehacer\tCtrl+Y", command=self.rehacer)
        mb.add_cascade(label="Edición", menu=ed)
        e = tk.Menu(mb, tearoff=0)
        e.add_command(label="Conectar con ETABS", command=self.conectar)
        e.add_command(label="Construir / sincronizar todo", command=self.construir)
        e.add_checkbutton(label="Modo en vivo", variable=self.vivo)
        mb.add_cascade(label="ETABS", menu=e)
        self.config(menu=mb)

    def _ui(self):
        raiz = ttk.PanedWindow(self, orient="vertical")
        raiz.pack(fill="both", expand=True)
        arriba = ttk.PanedWindow(raiz, orient="horizontal")
        raiz.add(arriba, weight=5)

        # ---------- panel izquierdo (pestañas)
        nb = ttk.Notebook(arriba, width=340)
        arriba.add(nb, weight=0)
        self._tab_geometria(nb)
        self._tab_materiales(nb)
        self._tab_secciones(nb)
        self._tab_sismo(nb)
        self._tab_etabs(nb)

        # ---------- planta
        centro = ttk.Frame(arriba)
        arriba.add(centro, weight=3)
        self._barra_dibujo(centro)
        self.cv = tk.Canvas(centro, bg=COL_FONDO, highlightthickness=0, cursor="crosshair")
        self.cv.pack(fill="both", expand=True)
        self.cv.bind("<Configure>", lambda e: self.dibujar_planta())
        self.cv.bind("<Button-1>", self.clic_planta)
        self.cv.bind("<Motion>", self.mover_planta)
        self.bind("<Escape>", lambda e: self._cancelar())

        # ---------- 3D
        der = ttk.Frame(arriba)
        arriba.add(der, weight=2)
        b3 = ttk.Frame(der)
        b3.pack(fill="x", pady=2)
        ttk.Label(b3, text="Vista 3D", style="Titulo.TLabel").pack(side="left", padx=6)
        for txt, y, p in (("Iso", -35, 28), ("Frente", 0, 5), ("Lateral", -90, 5), ("Planta", 0, 89)):
            ttk.Button(b3, text=txt, width=7,
                       command=lambda y=y, p=p: self._vista(y, p)).pack(side="right", padx=1)
        self.v_estilo3d = tk.StringVar(value="ETABS" if vista3d.HAY_PIL else "Sólido")
        self.v_losas3d = tk.BooleanVar(value=True)
        if vista3d.HAY_PIL:
            cb3 = ttk.Combobox(b3, textvariable=self.v_estilo3d, width=12, state="readonly",
                               values=("ETABS", "Transparente", "Sólido"))
            cb3.pack(side="left", padx=4)
            cb3.bind("<<ComboboxSelected>>", lambda e: self.dibujar_3d())
        ttk.Checkbutton(b3, text="Losas", variable=self.v_losas3d,
                        command=self.dibujar_3d).pack(side="left", padx=4)
        self.cv3 = tk.Canvas(der, bg=COL_FONDO, highlightthickness=0, cursor="fleur")
        self.cv3.pack(fill="both", expand=True)
        self.cv3.bind("<Configure>", lambda e: self.dibujar_3d())
        self.cv3.bind("<ButtonPress-1>", lambda e: setattr(self, "_arrastre", (e.x, e.y)))
        self.cv3.bind("<B1-Motion>", self._rotar)
        self.cv3.bind("<MouseWheel>", self._zoom)
        self.cv3.bind("<Button-4>", lambda e: self._zoom(e, 1))
        self.cv3.bind("<Button-5>", lambda e: self._zoom(e, -1))

        # ---------- registro
        abajo = ttk.Frame(raiz)
        raiz.add(abajo, weight=1)
        self.txt_log = ScrolledText(abajo, height=6, font=("Consolas", 9), bg="#111318",
                                    fg="#d1d5db", insertbackground="white")
        self.txt_log.pack(fill="both", expand=True)

    def _barra_dibujo(self, padre):
        b = ttk.Frame(padre)
        b.pack(fill="x", pady=2)
        ttk.Label(b, text="Herramienta:", style="Titulo.TLabel").pack(side="left", padx=(6, 2))
        for m in ("Columna", "Viga", "Losa", "Borrar"):
            ttk.Radiobutton(b, text=m, value=m, variable=self.modo,
                            command=self._cambio_modo).pack(side="left", padx=2)
        ttk.Separator(b, orient="vertical").pack(side="left", fill="y", padx=6)
        ttk.Label(b, text="Sección:").pack(side="left")
        self.cb_sec = ttk.Combobox(b, width=11, state="readonly")
        self.cb_sec.pack(side="left", padx=2)
        self.cb_sec.bind("<<ComboboxSelected>>",
                         lambda e: self.sec_actual.__setitem__(self.modo.get(), self.cb_sec.get()))
        ttk.Label(b, text="  Piso:").pack(side="left")
        self.sp_piso = ttk.Spinbox(b, from_=1, to=self.mod.n_pisos, width=4,
                                   textvariable=self.piso, command=self.redibujar)
        self.sp_piso.pack(side="left")
        self.sp_piso.bind("<Return>", lambda e: self.redibujar())
        ttk.Checkbutton(b, text="Todos los pisos", variable=self.todos).pack(side="left", padx=6)
        ttk.Separator(b, orient="vertical").pack(side="left", fill="y", padx=6)
        self.btn_des = ttk.Button(b, text="↶ Deshacer", command=self.deshacer)
        self.btn_des.pack(side="left", padx=2)
        self.btn_reh = ttk.Button(b, text="↷ Rehacer", command=self.rehacer)
        self.btn_reh.pack(side="left", padx=2)

        b2 = ttk.Frame(padre)
        b2.pack(fill="x", pady=(0, 2))
        ttk.Label(b2, text="Relleno rápido:").pack(side="left", padx=(6, 2))
        ttk.Button(b2, text="Columnas en todas las intersecciones",
                   command=self.llenar_columnas).pack(side="left", padx=2)
        ttk.Button(b2, text="Vigas en todos los ejes",
                   command=self.llenar_vigas).pack(side="left", padx=2)
        ttk.Button(b2, text="Losas en todos los paños",
                   command=self.llenar_losas).pack(side="left", padx=2)
        ttk.Button(b2, text="Copiar piso actual → todos",
                   command=self.copiar_piso).pack(side="left", padx=8)
        self.lbl_info = ttk.Label(b2, text="")
        self.lbl_info.pack(side="right", padx=6)

    # ---------------------------------------------------------------- pestañas
    def _tab_geometria(self, nb):
        f = ttk.Frame(nb, padding=10)
        nb.add(f, text="Geometría")
        ttk.Label(f, text="Alturas de entrepiso (m)", style="Titulo.TLabel").pack(anchor="w")
        ttk.Label(f, text="del 1er piso hacia arriba · ej.: 3.5, 3*3",
                  foreground="#6b7280").pack(anchor="w")
        self.e_alt = ttk.Entry(f)
        self.e_alt.pack(fill="x", pady=(2, 10))
        ttk.Label(f, text="Separación de ejes en X (m)", style="Titulo.TLabel").pack(anchor="w")
        ttk.Label(f, text="ejes A, B, C… · ej.: 5, 4.5, 5", foreground="#6b7280").pack(anchor="w")
        self.e_x = ttk.Entry(f)
        self.e_x.pack(fill="x", pady=(2, 10))
        ttk.Label(f, text="Separación de ejes en Y (m)", style="Titulo.TLabel").pack(anchor="w")
        ttk.Label(f, text="ejes 1, 2, 3… · ej.: 4.5, 4.5", foreground="#6b7280").pack(anchor="w")
        self.e_y = ttk.Entry(f)
        self.e_y.pack(fill="x", pady=(2, 10))
        ttk.Button(f, text="Aplicar geometría", style="Acento.TButton",
                   command=self.aplicar_geometria).pack(fill="x", pady=6)
        self.lbl_geo = ttk.Label(f, text="", foreground="#374151", justify="left")
        self.lbl_geo.pack(anchor="w", pady=6)

    def _tab_materiales(self, nb):
        f = ttk.Frame(nb, padding=10)
        nb.add(f, text="Materiales")
        ttk.Label(f, text="Concretos", style="Titulo.TLabel").pack(anchor="w")
        self.tv_conc = ttk.Treeview(f, columns=("fc", "E"), height=5)
        self.tv_conc.heading("#0", text="Nombre")
        self.tv_conc.heading("fc", text="f'c (kg/cm²)")
        self.tv_conc.heading("E", text="E (kg/cm²)")
        self.tv_conc.column("#0", width=80)
        self.tv_conc.column("fc", width=90, anchor="center")
        self.tv_conc.column("E", width=100, anchor="center")
        self.tv_conc.pack(fill="x", pady=2)
        fila = ttk.Frame(f)
        fila.pack(fill="x", pady=4)
        ttk.Label(fila, text="f'c:").pack(side="left")
        self.e_fc = ttk.Entry(fila, width=8)
        self.e_fc.insert(0, "280")
        self.e_fc.pack(side="left", padx=4)
        ttk.Button(fila, text="Agregar", command=self.agregar_concreto).pack(side="left", padx=2)
        ttk.Button(fila, text="Quitar", command=self.quitar_concreto).pack(side="left", padx=2)
        ttk.Label(f, text="E = 15000·√f'c (E.060) · γ = 2.4 t/m³ · ν = 0.2",
                  foreground="#6b7280").pack(anchor="w", pady=(0, 12))
        ttk.Label(f, text="Acero de refuerzo", style="Titulo.TLabel").pack(anchor="w")
        fila = ttk.Frame(f)
        fila.pack(fill="x", pady=4)
        ttk.Label(fila, text="fy (kg/cm²):").pack(side="left")
        self.e_fy = ttk.Entry(fila, width=8)
        self.e_fy.insert(0, "%g" % self.mod.fy)
        self.e_fy.pack(side="left", padx=4)
        ttk.Button(fila, text="Aplicar", command=self.aplicar_fy).pack(side="left")
        ttk.Label(f, text="Es = 2 000 000 kg/cm²", foreground="#6b7280").pack(anchor="w")

    def _tab_secciones(self, nb):
        f = ttk.Frame(nb, padding=10)
        nb.add(f, text="Secciones")
        ttk.Label(f, text="Columnas y vigas (rectangulares)", style="Titulo.TLabel").pack(anchor="w")
        self.tv_fr = ttk.Treeview(f, columns=("tipo", "b", "h", "mat"), height=6)
        for c, t, w in (("#0", "Nombre", 70), ("tipo", "Tipo", 65), ("b", "b (m)", 50),
                        ("h", "h (m)", 50), ("mat", "Concreto", 65)):
            self.tv_fr.heading(c, text=t)
            self.tv_fr.column(c, width=w, anchor="center" if c != "#0" else "w")
        self.tv_fr.pack(fill="x", pady=2)
        self.tv_fr.bind("<<TreeviewSelect>>", self._sel_frame)
        g = ttk.Frame(f)
        g.pack(fill="x", pady=4)
        self.v_ftipo = tk.StringVar(value="Columna")
        ttk.Combobox(g, textvariable=self.v_ftipo, values=("Columna", "Viga"), width=8,
                     state="readonly").grid(row=0, column=0, columnspan=2, sticky="w")
        ttk.Label(g, text="b:").grid(row=0, column=2)
        self.e_fb = ttk.Entry(g, width=6)
        self.e_fb.grid(row=0, column=3)
        ttk.Label(g, text="h:").grid(row=0, column=4)
        self.e_fh = ttk.Entry(g, width=6)
        self.e_fh.grid(row=0, column=5)
        ttk.Label(g, text="Concreto:").grid(row=1, column=0, pady=3)
        self.cb_fmat = ttk.Combobox(g, width=8, state="readonly")
        self.cb_fmat.grid(row=1, column=1, columnspan=2, sticky="w")
        ttk.Label(g, text="Nombre:").grid(row=1, column=3, columnspan=2)
        self.e_fnom = ttk.Entry(g, width=9)
        self.e_fnom.grid(row=1, column=5)
        g2 = ttk.Frame(f)
        g2.pack(fill="x")
        ttk.Button(g2, text="Agregar / actualizar", command=self.guardar_frame).pack(side="left")
        ttk.Button(g2, text="Quitar", command=self.quitar_frame).pack(side="left", padx=4)
        ttk.Label(f, text="Si dejas el nombre vacío se genera (C40x40, V25x50…)",
                  foreground="#6b7280").pack(anchor="w", pady=(2, 14))

        ttk.Label(f, text="Losas", style="Titulo.TLabel").pack(anchor="w")
        self.tv_lo = ttk.Treeview(f, columns=("tipo", "e", "cm", "cv"), height=4)
        for c, t, w in (("#0", "Nombre", 70), ("tipo", "Modelo", 75), ("e", "e (m)", 50),
                        ("cm", "CM kg/m²", 65), ("cv", "CV kg/m²", 65)):
            self.tv_lo.heading(c, text=t)
            self.tv_lo.column(c, width=w, anchor="center" if c != "#0" else "w")
        self.tv_lo.pack(fill="x", pady=2)
        self.tv_lo.bind("<<TreeviewSelect>>", self._sel_losa)
        g = ttk.Frame(f)
        g.pack(fill="x", pady=4)
        self.v_ltipo = tk.StringVar(value="Membrana")
        ttk.Combobox(g, textvariable=self.v_ltipo, values=("Membrana", "Shell delgado"),
                     width=12, state="readonly").grid(row=0, column=0, columnspan=2, sticky="w")
        ttk.Label(g, text="e:").grid(row=0, column=2)
        self.e_le = ttk.Entry(g, width=6)
        self.e_le.grid(row=0, column=3)
        ttk.Label(g, text="Nombre:").grid(row=0, column=4)
        self.e_lnom = ttk.Entry(g, width=8)
        self.e_lnom.grid(row=0, column=5)
        ttk.Label(g, text="CM:").grid(row=1, column=0, pady=3)
        self.e_lcm = ttk.Entry(g, width=6)
        self.e_lcm.grid(row=1, column=1)
        ttk.Label(g, text="CV:").grid(row=1, column=2)
        self.e_lcv = ttk.Entry(g, width=6)
        self.e_lcv.grid(row=1, column=3)
        ttk.Label(g, text="Conc.:").grid(row=1, column=4)
        self.cb_lmat = ttk.Combobox(g, width=7, state="readonly")
        self.cb_lmat.grid(row=1, column=5)
        g2 = ttk.Frame(f)
        g2.pack(fill="x")
        ttk.Button(g2, text="Agregar / actualizar", command=self.guardar_losa).pack(side="left")
        ttk.Button(g2, text="Quitar", command=self.quitar_losa).pack(side="left", padx=4)
        ttk.Label(f, text="CM (acabados, tabiquería) y CV se asignan a cada paño\n"
                          "como carga uniforme en los patrones CM y CV.",
                  foreground="#6b7280", justify="left").pack(anchor="w", pady=4)

    def _tab_sismo(self, nb):
        f = ttk.Frame(nb, padding=10)
        nb.add(f, text="Cargas/E.030")
        s = self.mod.sismo
        self.v_s = {}
        g = ttk.Frame(f)
        g.pack(fill="x")
        filas = (("zona", "Zona sísmica", [str(z) for z in sorted(ZONAS, reverse=True)], 6),
                 ("suelo", "Perfil de suelo", list(SUELO_T), 6),
                 ("categoria", "Categoría", list(CATEGORIAS), 16),
                 ("sist_x", "Sistema en X", list(SISTEMAS), 24),
                 ("sist_y", "Sistema en Y", list(SISTEMAS), 24))
        for r, (k, txt, vals, w) in enumerate(filas):
            ttk.Label(g, text=txt + ":").grid(row=r, column=0, sticky="w", pady=1)
            v = tk.StringVar(value=str(s[k]))
            cb = ttk.Combobox(g, textvariable=v, values=vals, width=w, state="readonly")
            cb.grid(row=r, column=1, sticky="w", pady=1)
            cb.bind("<<ComboboxSelected>>", lambda e: self._leer_sismo())
            self.v_s[k] = v
        r = len(filas)
        for k, txt in (("ia", "Ia (irreg. altura)"), ("ip", "Ip (irreg. planta)"),
                       ("cm_techo", "CM azotea (kg/m²)"), ("cv_techo", "CV azotea (kg/m²)")):
            ttk.Label(g, text=txt + ":").grid(row=r, column=0, sticky="w", pady=1)
            v = tk.StringVar(value="%g" % s[k])
            e = ttk.Entry(g, textvariable=v, width=8)
            e.grid(row=r, column=1, sticky="w", pady=1)
            e.bind("<FocusOut>", lambda ev: self._leer_sismo())
            e.bind("<Return>", lambda ev: self._leer_sismo())
            self.v_s[k] = v
            r += 1
        self.v_irreg = tk.BooleanVar(value=bool(s["irregular"]))
        self.v_corto = tk.BooleanVar(value=bool(s["c_corto"]))
        ttk.Checkbutton(f, text="Estructura irregular (escala 90 %, derivas 0.85R)",
                        variable=self.v_irreg, command=self._leer_sismo).pack(anchor="w")
        ttk.Checkbutton(f, text="Espectro: C = 1+7.5T/TP para T < 0.2TP",
                        variable=self.v_corto, command=self._leer_sismo).pack(anchor="w")
        self.v_detectar = tk.BooleanVar(value=True)
        ttk.Checkbutton(f, text="Detectar irregularidades al analizar (ajusta Ia, Ip y R)",
                        variable=self.v_detectar).pack(anchor="w")
        # valores manuales
        self.v_manual = tk.BooleanVar(value=bool(s.get("manual")))
        ttk.Checkbutton(f, text="Valores manuales (estudio de suelos / criterio propio)",
                        variable=self.v_manual, command=self._toggle_manual).pack(anchor="w", pady=(6, 0))
        self.fr_manual = ttk.Frame(f)
        self.fr_manual.pack(fill="x", padx=(18, 0))
        self.e_man = {}
        for idx, (k, txt) in enumerate((("Z_m", "Z"), ("U_m", "U"), ("S_m", "S"),
                                        ("TP_m", "TP (s)"), ("TL_m", "TL (s)"),
                                        ("R0x_m", "R0 en X"), ("R0y_m", "R0 en Y"))):
            r, c = divmod(idx, 3)
            ttk.Label(self.fr_manual, text=txt + ":").grid(row=r, column=2 * c, sticky="e", padx=(0, 2))
            v = tk.StringVar(value="%g" % s[k])
            e = ttk.Entry(self.fr_manual, textvariable=v, width=6)
            e.grid(row=r, column=2 * c + 1, sticky="w", padx=(0, 8), pady=1)
            e.bind("<FocusOut>", lambda ev: self._leer_sismo())
            e.bind("<Return>", lambda ev: self._leer_sismo())
            self.e_man[k] = (v, e)
        self._toggle_manual(inicial=True)
        self.lbl_sis = ttk.Label(f, text="", font=("Consolas", 9), justify="left")
        self.lbl_sis.pack(anchor="w", pady=(6, 2))
        self.cv_esp = tk.Canvas(f, height=150, bg="white", highlightthickness=1,
                                highlightbackground="#d1d5db")
        self.cv_esp.pack(fill="x", pady=2)
        self.cv_esp.bind("<Configure>", lambda e: self._dibujar_espectro())
        ttk.Button(f, text="Aplicar cargas y sismo en ETABS",
                   command=self.aplicar_sismo).pack(fill="x", pady=(6, 2))
        ttk.Label(f, foreground="#6b7280", justify="left", wraplength=310, text=(
            "1.4CM+1.7CV · 1.25(CM+CV)±SDX/SDY · 0.9CM±SDX/SDY · "
            "ENVOLVENTE · SERVICIO CM+CV.  CM = Dead (peso propio) + CM.  "
            "Masa: CM + 50 % CV (cat. A/B) ó 25 % CV (cat. C) + 25 % CV azotea.")
                  ).pack(anchor="w")
        self._leer_sismo()

    def _toggle_manual(self, inicial=False):
        activo = bool(self.v_manual.get())
        if activo and not inicial:
            # al activar, se parte de los valores de la norma ya elegidos
            prev = self.mod.sismo.get("manual")
            self.mod.sismo["manual"] = False
            p = parametros_e030(self.mod)
            self.mod.sismo["manual"] = prev
            base = {"Z_m": p["Z"], "U_m": p["U"], "S_m": p["S"], "TP_m": p["TP"],
                    "TL_m": p["TL"], "R0x_m": p["X"]["R0"], "R0y_m": p["Y"]["R0"]}
            for k, (v, e) in self.e_man.items():
                v.set("%g" % base[k])
        for k, (v, e) in self.e_man.items():
            e.config(state="normal" if activo else "disabled")
        if not inicial:
            self._leer_sismo()

    def _leer_sismo(self):
        s = self.mod.sismo
        try:
            s["zona"] = int(self.v_s["zona"].get())
            for k in ("suelo", "categoria", "sist_x", "sist_y"):
                s[k] = self.v_s[k].get()
            for k in ("ia", "ip", "cm_techo", "cv_techo"):
                s[k] = float(self.v_s[k].get().replace(",", "."))
        except ValueError:
            pass
        s["irregular"] = bool(self.v_irreg.get())
        s["c_corto"] = bool(self.v_corto.get())
        if hasattr(self, "v_manual"):
            s["manual"] = bool(self.v_manual.get())
            for k, (v, e) in self.e_man.items():
                try:
                    val = float(v.get().replace(",", "."))
                    if val > 0:
                        s[k] = val
                except ValueError:
                    pass
        p = parametros_e030(self.mod)
        t = ("Z=%.2f  U=%.2f  S=%.2f  TP=%.2f  TL=%.2f%s\n" % (
            p["Z"], p["U"], p["S"], p["TP"], p["TL"], "  (manual)" if p.get("manual") else ""))
        for d in ("X", "Y"):
            q = p[d]
            t += ("%s: R=%-4g T≈%.3f s (hn/%d)  C=%.2f  k=%.2f\n   ZUCS/R = %.4f\n"
                  % (d, q["R"], q["T"], q["CT"], q["C"], q["k"], q["coef"]))
        self.lbl_sis.config(text=t.rstrip())
        self._dibujar_espectro()

    def _dibujar_espectro(self):
        c = self.cv_esp
        c.delete("all")
        W, H = max(c.winfo_width(), 100), max(c.winfo_height(), 80)
        mx, my = 34, 16
        Tx, Sx = espectro_e030(self.mod, "X")
        _, Sy = espectro_e030(self.mod, "Y")
        tmax, smax = 4.0, max(max(Sx), max(Sy)) * 1.15 or 1
        X = lambda t: mx + (W - mx - 8) * t / tmax
        Y = lambda v: H - my - (H - 2 * my) * v / smax
        c.create_line(mx, H - my, W - 6, H - my, fill="#9ca3af")
        c.create_line(mx, my - 6, mx, H - my, fill="#9ca3af")
        for t in range(0, 5):
            c.create_text(X(t), H - my + 8, text=str(t), font=("Segoe UI", 7), fill="#6b7280")
        c.create_text(mx - 4, Y(smax / 1.15), text="%.3f" % (smax / 1.15), anchor="e",
                      font=("Segoe UI", 7), fill="#6b7280")
        c.create_text(W - 8, H - my - 8, text="T (s)", anchor="e", font=("Segoe UI", 7))
        c.create_text(mx + 4, 6, text="Sa/g", anchor="w", font=("Segoe UI", 7))
        for S, col, txt, dy in ((Sx, "#2563eb", "X", 0), (Sy, "#dc2626", "Y", 12)):
            pts = [v for t, sa in zip(Tx, S) if t <= tmax for v in (X(t), Y(sa))]
            c.create_line(*pts, fill=col, width=2, dash=() if txt == "X" else (5, 3))
            c.create_text(W - 10, 10 + dy, text="E030_" + txt, fill=col, anchor="e",
                          font=("Segoe UI", 8, "bold"))

    def aplicar_sismo(self):
        self._leer_sismo()
        if not self.etabs.conectado:
            messagebox.showinfo("ETABS", "Datos guardados. Se aplicarán al Construir en ETABS.")
            return
        try:
            self.etabs.definir_cargas_y_sismo(self.mod)
            for k, s in self.mod.losas.items():          # cargas de azotea actualizadas
                self.etabs.poner_losa(self.mod, k, s, self.mod.sec_losa.get(s))
            self.etabs.refrescar()
            self.log("Cargas y sismo E.030 aplicados en ETABS")
        except Exception as e:
            messagebox.showerror("ETABS", str(e))

    def analizar(self):
        if not self.etabs.conectado:
            messagebox.showinfo("ETABS", "Primero conecta y construye el modelo en ETABS.")
            return
        if not self.mod.columnas:
            messagebox.showinfo("ETABS", "El modelo no tiene elementos todavía.")
            return
        self._leer_sismo()
        carpeta = CARPETA_DEFECTO
        self._actualizar_edb()
        self.config(cursor="watch")
        self.log("Iniciando análisis E.030…")
        self.update()
        try:
            rep = self.etabs.analizar_e030(self.mod, carpeta, self.v_detectar.get())
            self._cargar_sismo_en_campos()          # Ia, Ip e irregular detectados
            self._ventana_reporte("\n".join(rep))
        except Exception as e:
            import traceback
            self.log("  ✖ Error en el análisis: %s" % e)
            for linea in traceback.format_exc().strip().splitlines()[-6:]:
                self.log("     " + linea)
            messagebox.showerror("Análisis", "Error en el análisis:\n%s" % e)
        finally:
            self.config(cursor="")

    def _ventana_reporte(self, texto):
        w = tk.Toplevel(self)
        w.title("Verificación E.030")
        w.geometry("820x620")
        t = ScrolledText(w, font=("Consolas", 10))
        t.pack(fill="both", expand=True)
        t.insert("1.0", texto)
        t.config(state="disabled")
        ttk.Button(w, text="Cerrar", command=w.destroy).pack(pady=4)

    def _tab_etabs(self, nb):
        f = ttk.Frame(nb, padding=10)
        nb.add(f, text="ETABS")
        self.lbl_estado = ttk.Label(f, text="● Sin conexión", foreground="#dc2626",
                                    font=("Segoe UI", 11, "bold"))
        self.lbl_estado.pack(anchor="w", pady=(0, 10))
        ttk.Button(f, text="1. Conectar con ETABS", style="Acento.TButton",
                   command=self.conectar).pack(fill="x", pady=3)
        ttk.Button(f, text="2. Construir / sincronizar todo", style="Acento.TButton",
                   command=self.construir).pack(fill="x", pady=3)
        ttk.Button(f, text="3. Analizar · escalar sismo · derivas", style="Acento.TButton",
                   command=self.analizar).pack(fill="x", pady=3)
        ttk.Checkbutton(f, text="Modo en vivo (cada cambio va directo a ETABS)",
                        variable=self.vivo).pack(anchor="w", pady=(10, 4))
        g = ttk.LabelFrame(f, text="Archivo del modelo ETABS (.EDB)", padding=6)
        g.pack(fill="x", pady=(0, 8))
        self.lbl_edb = ttk.Label(g, text="", wraplength=290, justify="left")
        self.lbl_edb.pack(anchor="w")
        fb = ttk.Frame(g)
        fb.pack(fill="x", pady=3)
        ttk.Button(fb, text="Elegir dónde guardar…", command=self.elegir_edb).pack(side="left")
        ttk.Button(fb, text="Abrir carpeta", command=self.abrir_carpeta_edb).pack(side="left", padx=4)
        self.v_sobre = tk.BooleanVar(value=True)
        ttk.Checkbutton(g, text="Sobreescribir este mismo modelo al reconstruir / analizar",
                        variable=self.v_sobre, command=self._actualizar_edb).pack(anchor="w")
        self._actualizar_edb()
        ttk.Label(f, justify="left", foreground="#374151", wraplength=300, text=(
            "• Conectar usa el ETABS que tengas abierto; si no hay, lo abre.\n\n"
            "• Construir arma el modelo en ETABS (se pierde lo que haya sin guardar ahí) "
            "con pisos, ejes, materiales, secciones y todos los elementos. Al Analizar "
            "se guarda en el .EDB de arriba, sobreescribiendo el anterior: así cambias "
            "la geometría y reconstruyes sin llenar la carpeta de archivos.\n\n"
            "• Después, con Modo en vivo, cada columna, viga o losa que pongas o borres "
            "aquí se crea o borra en ETABS al instante.\n\n"
            "• Las columnas del 1er piso quedan empotradas. Las losas llevan diafragma "
            "rígido D1 y cargas CM/CV (CVT en azotea).\n\n"
            "• Construir también crea: sismo estático SEX/SEY, espectros E.030, casos "
            "SDX/SDY, fuente de masa, 9 combinaciones E.060 (con su fórmula como nombre), ENVOLVENTE y SERVICIO.\n\n"
            "• Analizar: corre ETABS, toma los periodos modales, recalcula el estático, "
            "detecta irregularidades (rigidez, masa, torsión, geometría, discontinuidades, "
            "esquinas, diafragma), ajusta Ia/Ip/R y reanaliza, escala el dinámico al "
            "80 %/90 % y lista las derivas por piso (≤ 0.007).\n\n"
            "• Si cambias pisos o ejes, vuelve a Construir.\n\n"
            "• Si ya corriste el análisis, desbloquea el modelo en ETABS (candado) "
            "antes de seguir dibujando.")).pack(anchor="w")

    # =========================================================== utilidades
    def log(self, msg):
        try:
            self.txt_log.insert("end", msg + "\n")
            self.txt_log.see("end")
            self.update_idletasks()
        except Exception:
            print(msg)

    def _en_vivo(self):
        return self.etabs.conectado and self.vivo.get()

    def _pisos_objetivo(self):
        if self.todos.get():
            return list(range(1, self.mod.n_pisos + 1))
        return [self._piso()]

    def _piso(self):
        try:
            p = int(self.piso.get())
        except (tk.TclError, ValueError):
            p = 1
        p = max(1, min(self.mod.n_pisos, p))
        if p != self.piso.get():
            self.piso.set(p)
        return p

    def _num(self, entry, nombre):
        try:
            v = float(entry.get().replace(",", "."))
            if v <= 0:
                raise ValueError
            return v
        except ValueError:
            raise ValueError("Valor inválido en %s" % nombre)

    def _api(self, fn, *args):
        """Llama al puente ETABS capturando errores para no cortar el dibujo."""
        try:
            fn(*args)
        except Exception as e:
            self.log("  ✖ Error ETABS: %s" % e)

    def redibujar(self):
        self._piso()
        self.dibujar_planta()
        self.dibujar_3d()
        m = self.mod
        self.lbl_info.config(text="Piso %d de %d · %d col · %d vig · %d losas" % (
            self._piso(), m.n_pisos, len(m.columnas), len(m.vigas), len(m.losas)))

    # ============================================================ geometría
    def _cargar_sismo_en_campos(self):
        s = self.mod.sismo
        for k, v in self.v_s.items():
            v.set(str(s[k]) if isinstance(s[k], str) or k == "zona" else "%g" % s[k])
        self.v_irreg.set(bool(s["irregular"]))
        self.v_corto.set(bool(s["c_corto"]))
        self.v_manual.set(bool(s.get("manual")))
        for k, (v, e) in self.e_man.items():
            v.set("%g" % s[k])
        self._toggle_manual(inicial=True)
        self._leer_sismo()

    def _cargar_geometria_en_campos(self):
        m = self.mod
        if hasattr(self, "v_s"):
            self._cargar_sismo_en_campos()
        for e, vals in ((self.e_alt, m.alturas),
                        (self.e_x, [b - a for a, b in zip(m.ejes_x, m.ejes_x[1:])]),
                        (self.e_y, [b - a for a, b in zip(m.ejes_y, m.ejes_y[1:])])):
            e.delete(0, "end")
            e.insert(0, ", ".join("%g" % round(v, 4) for v in vals))
        self._info_geo()

    def _info_geo(self):
        m = self.mod
        self.lbl_geo.config(text="Pisos: %d   ·   Altura total: %.2f m\n"
                                 "Ejes X: %d (%s…%s)   ·   Largo: %.2f m\n"
                                 "Ejes Y: %d (%s…%s)   ·   Ancho: %.2f m" % (
            m.n_pisos, m.elev(m.n_pisos),
            len(m.ejes_x), etiqueta_x(0), etiqueta_x(len(m.ejes_x) - 1), m.ejes_x[-1],
            len(m.ejes_y), etiqueta_y(0), etiqueta_y(len(m.ejes_y) - 1), m.ejes_y[-1]))
        self.sp_piso.config(to=m.n_pisos)

    def aplicar_geometria(self):
        try:
            alt = leer_lista(self.e_alt.get())
            sx = leer_lista(self.e_x.get())
            sy = leer_lista(self.e_y.get())
            if not alt or not sx or not sy:
                raise ValueError("Faltan datos")
        except ValueError as e:
            messagebox.showerror("Geometría", str(e))
            return
        m = self.mod
        m.alturas, m.ejes_x, m.ejes_y = alt, acumular(sx), acumular(sy)
        m.depurar()
        self.hist.reiniciar()
        self._estado_hist()
        self._info_geo()
        self._leer_sismo()
        self.redibujar()
        self.log("Geometría: %d pisos, %d×%d ejes" % (len(alt), len(m.ejes_x), len(m.ejes_y)))
        if self.etabs.conectado and messagebox.askyesno(
                "ETABS", "Cambiaste pisos/ejes. ¿Reconstruir el modelo en ETABS ahora?"):
            self.construir(preguntar=False)

    # =========================================================== materiales
    def _refrescar_listas(self):
        m = self.mod
        self.tv_conc.delete(*self.tv_conc.get_children())
        for n, fc in m.concretos.items():
            self.tv_conc.insert("", "end", text=n,
                                values=("%g" % fc, "%.0f" % (15000 * math.sqrt(fc))))
        mats = list(m.concretos)
        self.cb_fmat.config(values=mats)
        self.cb_lmat.config(values=mats)
        if self.cb_fmat.get() not in mats:
            self.cb_fmat.set(mats[0] if mats else "")
        if self.cb_lmat.get() not in mats:
            self.cb_lmat.set(mats[0] if mats else "")

        self.tv_fr.delete(*self.tv_fr.get_children())
        for n, d in m.sec_frame.items():
            self.tv_fr.insert("", "end", text=n,
                              values=(d["tipo"], "%g" % d["b"], "%g" % d["h"], d["mat"]))
        self.tv_lo.delete(*self.tv_lo.get_children())
        for n, d in m.sec_losa.items():
            self.tv_lo.insert("", "end", text=n, values=(
                d["tipo"], "%g" % d["e"], "%g" % d["cm"], "%g" % d["cv"]))
        self._cambio_modo()

    def agregar_concreto(self):
        try:
            fc = self._num(self.e_fc, "f'c")
        except ValueError as e:
            messagebox.showerror("Material", str(e))
            return
        nom = "fc%g" % fc
        self.mod.concretos[nom] = fc
        if self._en_vivo():
            self._api(self.etabs.definir_concreto, nom, fc)
        self.log("Concreto %s (f'c = %g kg/cm²)" % (nom, fc))
        self._refrescar_listas()

    def quitar_concreto(self):
        sel = self.tv_conc.selection()
        if not sel:
            return
        nom = self.tv_conc.item(sel[0], "text")
        usado = [s for s, d in list(self.mod.sec_frame.items()) + list(self.mod.sec_losa.items())
                 if d["mat"] == nom]
        if usado:
            messagebox.showwarning("Material", "%s lo usan: %s" % (nom, ", ".join(usado)))
            return
        if len(self.mod.concretos) == 1:
            return
        del self.mod.concretos[nom]
        self._refrescar_listas()

    def aplicar_fy(self):
        try:
            self.mod.fy = self._num(self.e_fy, "fy")
        except ValueError as e:
            messagebox.showerror("Material", str(e))
            return
        if self._en_vivo():
            self._api(self.etabs.definir_acero, self.mod.fy)
        self.log("Acero fy = %g kg/cm²" % self.mod.fy)

    # ============================================================ secciones
    def _sel_frame(self, _e=None):
        sel = self.tv_fr.selection()
        if not sel:
            return
        n = self.tv_fr.item(sel[0], "text")
        d = self.mod.sec_frame[n]
        self.v_ftipo.set(d["tipo"])
        for e, v in ((self.e_fb, d["b"]), (self.e_fh, d["h"]), (self.e_fnom, n)):
            e.delete(0, "end")
            e.insert(0, "%g" % v if not isinstance(v, str) else v)
        self.cb_fmat.set(d["mat"])

    def guardar_frame(self):
        try:
            b = self._num(self.e_fb, "b")
            h = self._num(self.e_fh, "h")
        except ValueError as e:
            messagebox.showerror("Sección", str(e))
            return
        tipo = self.v_ftipo.get()
        nom = self.e_fnom.get().strip() or ("%s%dx%d" % ("C" if tipo == "Columna" else "V",
                                                          round(b * 100), round(h * 100)))
        d = {"tipo": tipo, "b": b, "h": h, "mat": self.cb_fmat.get()}
        previo = self.mod.sec_frame.get(nom)
        if previo and previo["tipo"] != tipo:
            messagebox.showerror("Sección", "Ya existe %s como %s" % (nom, previo["tipo"]))
            return
        self.mod.sec_frame[nom] = d
        if self._en_vivo():
            self._api(self.etabs.definir_frame, nom, d, self.mod)
            self.etabs.refrescar()
        self.sec_actual[tipo] = nom
        self.log("Sección %s: %s %gx%g m (%s)" % (nom, tipo, b, h, d["mat"]))
        self._refrescar_listas()
        self.redibujar()

    def quitar_frame(self):
        sel = self.tv_fr.selection()
        if not sel:
            return
        nom = self.tv_fr.item(sel[0], "text")
        if nom in self.mod.columnas.values() or nom in self.mod.vigas.values():
            messagebox.showwarning("Sección", "%s está asignada a elementos. Bórralos primero." % nom)
            return
        del self.mod.sec_frame[nom]
        self._refrescar_listas()

    def _sel_losa(self, _e=None):
        sel = self.tv_lo.selection()
        if not sel:
            return
        n = self.tv_lo.item(sel[0], "text")
        d = self.mod.sec_losa[n]
        self.v_ltipo.set(d["tipo"])
        for e, v in ((self.e_le, d["e"]), (self.e_lcm, d["cm"]), (self.e_lcv, d["cv"])):
            e.delete(0, "end")
            e.insert(0, "%g" % v)
        self.e_lnom.delete(0, "end")
        self.e_lnom.insert(0, n)
        self.cb_lmat.set(d["mat"])

    def guardar_losa(self):
        try:
            e = self._num(self.e_le, "espesor")
            cm = float(self.e_lcm.get() or 0)
            cv = float(self.e_lcv.get() or 0)
        except ValueError:
            messagebox.showerror("Losa", "Revisa espesor y cargas")
            return
        nom = self.e_lnom.get().strip() or "LOSA%d" % round(e * 100)
        d = {"tipo": self.v_ltipo.get(), "e": e, "mat": self.cb_lmat.get(), "cm": cm, "cv": cv}
        self.mod.sec_losa[nom] = d
        if self._en_vivo():
            self._api(self.etabs.definir_losa, nom, d)
            for k, s in self.mod.losas.items():           # actualizar cargas
                if s == nom:
                    self._api(self.etabs.poner_losa, self.mod, k, s, d)
            self.etabs.refrescar()
        self.sec_actual["Losa"] = nom
        self.log("Losa %s: %s e=%g m, CM=%g, CV=%g kg/m²" % (nom, d["tipo"], e, cm, cv))
        self._refrescar_listas()

    def quitar_losa(self):
        sel = self.tv_lo.selection()
        if not sel:
            return
        nom = self.tv_lo.item(sel[0], "text")
        if nom in self.mod.losas.values():
            messagebox.showwarning("Losa", "%s está asignada a paños. Bórralos primero." % nom)
            return
        del self.mod.sec_losa[nom]
        self._refrescar_listas()

    def _cambio_modo(self):
        modo = self.modo.get()
        self.nodo_ini = None
        if modo == "Columna":
            vals = [n for n, d in self.mod.sec_frame.items() if d["tipo"] == "Columna"]
        elif modo == "Viga":
            vals = [n for n, d in self.mod.sec_frame.items() if d["tipo"] == "Viga"]
        elif modo == "Losa":
            vals = list(self.mod.sec_losa)
        else:
            vals = []
        self.cb_sec.config(values=vals, state="readonly" if vals else "disabled")
        actual = self.sec_actual.get(modo)
        if actual not in vals:
            actual = vals[0] if vals else ""
            if modo in self.sec_actual:
                self.sec_actual[modo] = actual
        self.cb_sec.set(actual)
        self.dibujar_planta()

    # ============================================================ elementos
    def _sec(self, modo):
        s = self.sec_actual.get(modo)
        if not s:
            messagebox.showinfo("Sección", "Primero crea una sección de tipo %s." % modo)
        return s

    def set_columna(self, key, sec):
        if self.mod.columnas.get(key) == sec:
            return
        self.mod.columnas[key] = sec
        if self._en_vivo():
            self._api(self.etabs.poner_columna, self.mod, key, sec)

    def set_viga(self, key, sec):
        if self.mod.vigas.get(key) == sec:
            return
        self.mod.vigas[key] = sec
        if self._en_vivo():
            self._api(self.etabs.poner_viga, self.mod, key, sec)

    def set_losa(self, key, sec):
        if self.mod.losas.get(key) == sec:
            return
        self.mod.losas[key] = sec
        if self._en_vivo():
            self._api(self.etabs.poner_losa, self.mod, key, sec, self.mod.sec_losa.get(sec))

    def borrar(self, tipo, key):
        dic = {"C": self.mod.columnas, "V": self.mod.vigas, "L": self.mod.losas}[tipo]
        if dic.pop(key, None) is not None and self._en_vivo():
            self._api(self.etabs.quitar, tipo, key)

    # -- deshacer / rehacer ---------------------------------------------------
    def _estado_hist(self):
        h = self.hist
        self.btn_des.config(state="normal" if h.puede_deshacer else "disabled")
        self.btn_reh.config(state="normal" if h.puede_rehacer else "disabled")

    def _foco_en_campo(self):
        try:
            return isinstance(self.focus_get(), (tk.Entry, ttk.Entry, ttk.Combobox, ttk.Spinbox))
        except Exception:
            return False

    def _paso_hist(self, rehacer, evento):
        if evento is not None and self._foco_en_campo():
            return
        h = self.hist
        poner = {"C": self.set_columna, "V": self.set_viga, "L": self.set_losa}
        self.nodo_ini = None
        hecho = (h.rehacer if rehacer else h.deshacer)(poner, self.borrar)
        nombre = "Rehacer" if rehacer else "Deshacer"
        if not hecho:
            self.log("Nada que %s" % nombre.lower())
        else:
            self._fin_lote(nombre)
        self._estado_hist()

    def deshacer(self, evento=None):
        self._paso_hist(False, evento)

    def rehacer(self, evento=None):
        self._paso_hist(True, evento)

    def _fin_lote(self, texto):
        self.hist.registrar()
        self._estado_hist()
        if self._en_vivo():
            self.etabs.refrescar()
        if texto:
            self.log(texto)
        self.redibujar()

    def llenar_columnas(self):
        sec = self._sec("Columna")
        if not sec:
            return
        m = self.mod
        for p in self._pisos_objetivo():
            for i in range(len(m.ejes_x)):
                for j in range(len(m.ejes_y)):
                    self.set_columna((p, i, j), sec)
        self._fin_lote("Columnas %s en todas las intersecciones" % sec)

    def llenar_vigas(self):
        sec = self._sec("Viga")
        if not sec:
            return
        m = self.mod
        nx, ny = len(m.ejes_x), len(m.ejes_y)
        for p in self._pisos_objetivo():
            for j in range(ny):
                for i in range(nx - 1):
                    self.set_viga(m.clave_viga(p, (i, j), (i + 1, j)), sec)
            for i in range(nx):
                for j in range(ny - 1):
                    self.set_viga(m.clave_viga(p, (i, j), (i, j + 1)), sec)
        self._fin_lote("Vigas %s en todos los ejes" % sec)

    def llenar_losas(self):
        sec = self._sec("Losa")
        if not sec:
            return
        m = self.mod
        for p in self._pisos_objetivo():
            for i in range(len(m.ejes_x) - 1):
                for j in range(len(m.ejes_y) - 1):
                    self.set_losa((p, i, j), sec)
        self._fin_lote("Losas %s en todos los paños" % sec)

    def copiar_piso(self):
        m, po = self.mod, self._piso()
        if not messagebox.askyesno("Copiar", "¿Copiar los elementos del piso %d a todos los "
                                             "demás pisos (reemplazando lo que tengan)?" % po):
            return
        for p in range(1, m.n_pisos + 1):
            if p == po:
                continue
            for dic, tipo in ((m.columnas, "C"), (m.vigas, "V"), (m.losas, "L")):
                for k in [k for k in dic if k[0] == p]:
                    self.borrar(tipo, k)
            for k, s in list(m.columnas.items()):
                if k[0] == po:
                    self.set_columna((p,) + k[1:], s)
            for k, s in list(m.vigas.items()):
                if k[0] == po:
                    self.set_viga((p,) + k[1:], s)
            for k, s in list(m.losas.items()):
                if k[0] == po:
                    self.set_losa((p,) + k[1:], s)
        self._fin_lote("Piso %d copiado a todos los pisos" % po)

    # =============================================================== planta
    def _escala_planta(self):
        W, H = max(self.cv.winfo_width(), 50), max(self.cv.winfo_height(), 50)
        m = self.mod
        dx, dy = max(m.ejes_x[-1], 1), max(m.ejes_y[-1], 1)
        mg, arriba = 60, 40                      # espacio extra para el título
        s = min((W - 2 * mg) / dx, (H - 2 * mg - arriba) / dy)
        ox = (W - s * dx) / 2
        oy = (H + arriba + s * dy) / 2
        return s, ox, oy

    def _w2c(self, x, y):
        s, ox, oy = self._esc
        return ox + s * x, oy - s * y

    def _c2w(self, cx, cy):
        s, ox, oy = self._esc
        return (cx - ox) / s, (oy - cy) / s

    def dibujar_planta(self):
        if not hasattr(self, "cv"):
            return
        c, m = self.cv, self.mod
        c.delete("all")
        self._esc = self._escala_planta()
        s = self._esc[0]
        p = self._piso()
        x0, x1, y0, y1 = 0, m.ejes_x[-1], 0, m.ejes_y[-1]
        ext = 0.6
        # losas
        for (pp, i, j), sec in m.losas.items():
            if pp != p:
                continue
            a = self._w2c(m.ejes_x[i], m.ejes_y[j])
            b = self._w2c(m.ejes_x[i + 1], m.ejes_y[j + 1])
            c.create_rectangle(*a, *b, fill=COL_LOSA, stipple="gray25", outline="")
            cx, cy = (a[0] + b[0]) / 2, (a[1] + b[1]) / 2
            c.create_text(cx, cy, text=sec, fill="#cbd5e1", font=("Segoe UI", 8))
        # grilla
        for i, x in enumerate(m.ejes_x):
            a, b = self._w2c(x, y0 - ext), self._w2c(x, y1 + ext)
            c.create_line(*a, *b, fill=COL_GRILLA, dash=(4, 3))
            self._burbuja(b[0], b[1] - 14, etiqueta_x(i))
        for j, y in enumerate(m.ejes_y):
            a, b = self._w2c(x0 - ext, y), self._w2c(x1 + ext, y)
            c.create_line(*a, *b, fill=COL_GRILLA, dash=(4, 3))
            self._burbuja(a[0] - 14, a[1], etiqueta_y(j))
        # cotas
        for k in range(len(m.ejes_x) - 1):
            xa, xb = m.ejes_x[k], m.ejes_x[k + 1]
            cx, cy = self._w2c((xa + xb) / 2, y0 - ext)
            c.create_text(cx, cy + 12, text="%g" % round(xb - xa, 3), fill="#9ca3af",
                          font=("Segoe UI", 8))
        for k in range(len(m.ejes_y) - 1):
            ya, yb = m.ejes_y[k], m.ejes_y[k + 1]
            cx, cy = self._w2c(x1 + ext, (ya + yb) / 2)
            c.create_text(cx + 16, cy, text="%g" % round(yb - ya, 3), fill="#9ca3af",
                          font=("Segoe UI", 8))
        # vigas
        for (pp, n1, n2), sec in m.vigas.items():
            if pp != p:
                continue
            a, b = self._w2c(*m.xy(n1)), self._w2c(*m.xy(n2))
            ancho = max(3, m.sec_frame.get(sec, {}).get("b", 0.25) * s)
            c.create_line(*a, *b, fill=COL_VIGA, width=ancho)
        # columnas
        for (pp, i, j), sec in m.columnas.items():
            if pp != p:
                continue
            d = m.sec_frame.get(sec, {"b": 0.4, "h": 0.4})
            cx, cy = self._w2c(m.ejes_x[i], m.ejes_y[j])
            hb, hh = max(5, d["b"] * s / 2), max(5, d["h"] * s / 2)
            c.create_rectangle(cx - hb, cy - hh, cx + hb, cy + hh, fill=COL_COL, outline="white")
        # vista previa de viga
        if self.nodo_ini is not None:
            a = self._w2c(*m.xy(self.nodo_ini))
            c.create_oval(a[0] - 8, a[1] - 8, a[0] + 8, a[1] + 8, outline=COL_SEL, width=2)
            if self.raton:
                c.create_line(*a, *self.raton, fill=COL_SEL, dash=(6, 3), width=2)
        W = c.winfo_width()
        c.create_text(10, 10, anchor="nw", fill=COL_TXT, font=("Segoe UI", 11, "bold"),
                      text="Planta · Piso %d  (z = %.2f m)" % (p, m.elev(p)))
        ayuda = {"Columna": "Clic en una intersección de ejes",
                 "Viga": "Clic en el nudo inicial y luego en el final  (Esc cancela)",
                 "Losa": "Clic dentro de un paño",
                 "Borrar": "Clic sobre el elemento a borrar"}[self.modo.get()]
        c.create_text(W - 10, 10, anchor="ne", fill="#9ca3af", text=ayuda, font=("Segoe UI", 9))
        estado = "EN VIVO → ETABS" if self._en_vivo() else (
            "ETABS conectado (vivo apagado)" if self.etabs.conectado else "Sin ETABS (solo local)")
        c.create_text(10, 32, anchor="nw", font=("Segoe UI", 9, "bold"), text=estado,
                      fill="#22c55e" if self._en_vivo() else "#f87171")

    def _burbuja(self, x, y, t):
        r = 11
        self.cv.create_oval(x - r, y - r, x + r, y + r, outline="#9ca3af", fill="#2b313b")
        self.cv.create_text(x, y, text=t, fill=COL_TXT, font=("Segoe UI", 9, "bold"))

    def _nodo_cercano(self, cx, cy, tol=16):
        m, mejor, dmin = self.mod, None, tol
        for i, x in enumerate(m.ejes_x):
            for j, y in enumerate(m.ejes_y):
                px, py = self._w2c(x, y)
                d = math.hypot(px - cx, py - cy)
                if d < dmin:
                    mejor, dmin = (i, j), d
        return mejor

    def _pano(self, cx, cy):
        x, y = self._c2w(cx, cy)
        m = self.mod
        for i in range(len(m.ejes_x) - 1):
            if m.ejes_x[i] < x < m.ejes_x[i + 1]:
                for j in range(len(m.ejes_y) - 1):
                    if m.ejes_y[j] < y < m.ejes_y[j + 1]:
                        return i, j
        return None

    def _viga_cercana(self, cx, cy, tol=8):
        m, p, mejor, dmin = self.mod, self._piso(), None, tol
        for k in m.vigas:
            if k[0] != p:
                continue
            a, b = self._w2c(*m.xy(k[1])), self._w2c(*m.xy(k[2]))
            vx, vy = b[0] - a[0], b[1] - a[1]
            L2 = vx * vx + vy * vy or 1
            t = max(0, min(1, ((cx - a[0]) * vx + (cy - a[1]) * vy) / L2))
            d = math.hypot(cx - a[0] - t * vx, cy - a[1] - t * vy)
            if d < dmin:
                mejor, dmin = k, d
        return mejor

    def mover_planta(self, e):
        if self.nodo_ini is not None:
            self.raton = (e.x, e.y)
            self.dibujar_planta()

    def _cancelar(self):
        self.nodo_ini = None
        self.dibujar_planta()

    def clic_planta(self, e):
        self.cv.focus_set()                 # para que Ctrl+Z funcione tras dibujar
        modo, m = self.modo.get(), self.mod
        pisos = self._pisos_objetivo()
        if modo == "Columna":
            n = self._nodo_cercano(e.x, e.y)
            sec = n and self._sec("Columna")
            if not n or not sec:
                return
            for p in pisos:
                self.set_columna((p,) + n, sec)
            self._fin_lote("Columna %s en %s-%s, piso(s) %s" % (
                sec, etiqueta_x(n[0]), etiqueta_y(n[1]), self._txt_pisos(pisos)))
        elif modo == "Viga":
            n = self._nodo_cercano(e.x, e.y)
            if not n:
                return
            if self.nodo_ini is None:
                self.nodo_ini = n
                self.raton = (e.x, e.y)
                self.dibujar_planta()
                return
            if n == self.nodo_ini:
                return
            sec = self._sec("Viga")
            if not sec:
                return
            n1 = self.nodo_ini
            for p in pisos:
                self.set_viga(m.clave_viga(p, n1, n), sec)
            self.nodo_ini = n                       # encadenar vigas
            self._fin_lote("Viga %s %s%s → %s%s, piso(s) %s" % (
                sec, etiqueta_x(n1[0]), etiqueta_y(n1[1]), etiqueta_x(n[0]), etiqueta_y(n[1]),
                self._txt_pisos(pisos)))
        elif modo == "Losa":
            pa = self._pano(e.x, e.y)
            sec = pa and self._sec("Losa")
            if not pa or not sec:
                return
            for p in pisos:
                self.set_losa((p,) + pa, sec)
            self._fin_lote("Losa %s en paño %s-%s / %s-%s" % (
                sec, etiqueta_x(pa[0]), etiqueta_x(pa[0] + 1),
                etiqueta_y(pa[1]), etiqueta_y(pa[1] + 1)))
        else:
            n = self._nodo_cercano(e.x, e.y, tol=10)
            if n and any((p,) + n in m.columnas for p in pisos):
                for p in pisos:
                    self.borrar("C", (p,) + n)
                return self._fin_lote("Columna borrada")
            k = self._viga_cercana(e.x, e.y)
            if k:
                for p in pisos:
                    self.borrar("V", (p,) + k[1:])
                return self._fin_lote("Viga borrada")
            pa = self._pano(e.x, e.y)
            if pa:
                for p in pisos:
                    self.borrar("L", (p,) + pa)
                return self._fin_lote("Losa borrada")

    @staticmethod
    def _txt_pisos(pisos):
        return "todos" if len(pisos) > 1 else str(pisos[0])

    # ================================================================== 3D
    def _vista(self, y, p):
        self.yaw, self.pitch, self.zoom3d = math.radians(y), math.radians(p), 1.0
        self.dibujar_3d()

    def _rotar(self, e):
        if not self._arrastre:
            return
        x0, y0 = self._arrastre
        self.yaw += (e.x - x0) * 0.01
        self.pitch = max(-0.1, min(math.pi / 2, self.pitch + (e.y - y0) * 0.01))
        self._arrastre = (e.x, e.y)
        self.dibujar_3d()

    def _zoom(self, e, signo=None):
        s = signo if signo is not None else (1 if e.delta > 0 else -1)
        self.zoom3d = max(0.2, min(6, self.zoom3d * (1.12 if s > 0 else 1 / 1.12)))
        self.dibujar_3d()

    def _burbujas_3d(self, c, pr, claro=False):
        m = self.mod
        for i, x in enumerate(m.ejes_x):
            q = pr(x, m.ejes_y[0] - 1.5, 0)
            self._burbuja3(c, q[0], q[1], etiqueta_x(i), claro)
        for j, y in enumerate(m.ejes_y):
            q = pr(m.ejes_x[0] - 1.5, y, 0)
            self._burbuja3(c, q[0], q[1], etiqueta_y(j), claro)

    @staticmethod
    def _burbuja3(c, x, y, txt, claro=False):
        if claro:      # estilo ETABS: elipse achatada sobre el terreno
            c.create_oval(x - 14, y - 8, x + 14, y + 8, fill="white", outline="#6b7280")
            c.create_text(x, y, text=txt, fill="#374151", font=("Segoe UI", 8))
            return
        c.create_oval(x - 9, y - 9, x + 9, y + 9, fill="#f1f5f9", outline="#94a3b8")
        c.create_text(x, y, text=txt, fill="#111827", font=("Segoe UI", 8, "bold"))

    def dibujar_3d(self):
        if not hasattr(self, "cv3"):
            return
        c = self.cv3
        c.delete("all")
        W, H = max(c.winfo_width(), 50), max(c.winfo_height(), 50)
        est = self.v_estilo3d.get()
        if vista3d.HAY_PIL and est in ("Transparente", "ETABS"):
            fn = vista3d.imagen_etabs if est == "ETABS" else vista3d.imagen_transparente
            im, pr = fn(self.mod, self.yaw, self.pitch, self.zoom3d,
                        W, H, self._piso(), self.v_losas3d.get())
            self._foto3d = tk.PhotoImage(
                data=b"P6 %d %d 255\n" % im.size + im.tobytes(), format="PPM")
            c.create_image(0, 0, anchor="nw", image=self._foto3d)
            self._burbujas_3d(c, pr, est == "ETABS")
        else:
            ops, pr = vista3d.escena(self.mod, self.yaw, self.pitch, self.zoom3d, W, H,
                                     self._piso(), not self.v_losas3d.get())
            for o in ops:
                if o[0] == "poly":
                    kw = {"stipple": o[4]} if o[4] else {}
                    c.create_polygon(o[1], fill=o[2], outline=o[3], **kw)
                else:
                    kw = {"dash": o[6]} if o[6] else {}
                    c.create_line(o[1], o[2], o[3], o[4], fill=o[5], **kw)
        # ejes de referencia
        o = pr(0, 0, 0)
        for (dx, dy, dz), col, t in (((1.5, 0, 0), "#ef4444", "X"), ((0, 1.5, 0), "#22c55e", "Y"),
                                     ((0, 0, 1.5), "#3b82f6", "Z")):
            q = pr(dx, dy, dz)
            c.create_line(o[0], o[1], q[0], q[1], fill=col, width=2, arrow="last")
            c.create_text(q[0] + 8, q[1], text=t, fill=col, font=("Segoe UI", 8, "bold"))
        c.create_text(10, H - 10, anchor="sw", fill="#6b7280", font=("Segoe UI", 8),
                      text="Arrastra para girar · rueda para zoom")

    # ================================================================ ETABS
    def _estado(self):
        if self.etabs.conectado:
            self.lbl_estado.config(text="● Conectado a ETABS", foreground="#16a34a")
        else:
            self.lbl_estado.config(text="● Sin conexión", foreground="#dc2626")
        self.dibujar_planta()

    def conectar(self):
        self.config(cursor="watch")
        self.update()
        try:
            self.etabs.conectar()
        except ErrorETABS as e:
            messagebox.showerror("ETABS", str(e))
        except Exception as e:
            messagebox.showerror("ETABS", "No se pudo conectar:\n%s" % e)
        finally:
            self.config(cursor="")
            self._estado()

    # -- archivo .EDB ---------------------------------------------------------
    def _ruta_edb_actual(self):
        return self.mod.ruta_edb or os.path.join(CARPETA_DEFECTO, "Modelo.EDB")

    def _actualizar_edb(self):
        elegida = self.mod.ruta_edb
        if elegida:
            txt = "Guardará siempre en:\n" + elegida
        elif self.v_sobre.get():
            txt = "Sin elegir: se sobreescribe\n" + self._ruta_edb_actual()
        else:
            txt = "Sin elegir: un archivo nuevo con fecha y hora en\n" + CARPETA_DEFECTO
        self.lbl_edb.config(text=txt)
        self.etabs.ruta_fija = elegida
        self.etabs.sobreescribir = self.v_sobre.get()

    def elegir_edb(self):
        act = self._ruta_edb_actual()
        r = filedialog.asksaveasfilename(
            title="Dónde guardar el modelo de ETABS",
            defaultextension=".EDB", filetypes=[("Modelo ETABS", "*.EDB"), ("Todos", "*.*")],
            initialdir=os.path.dirname(act) if os.path.isdir(os.path.dirname(act)) else None,
            initialfile=os.path.basename(act), confirmoverwrite=False)
        if not r:
            return
        self.mod.ruta_edb = os.path.normpath(r)
        self._actualizar_edb()
        self.log("Modelo ETABS se guardará en: %s (se sobreescribe en cada construcción)" % self.mod.ruta_edb)

    def abrir_carpeta_edb(self):
        carpeta = os.path.dirname(self._ruta_edb_actual())
        try:
            os.makedirs(carpeta, exist_ok=True)
            os.startfile(carpeta)
        except Exception as e:
            messagebox.showerror("Carpeta", str(e))

    def construir(self, preguntar=True):
        if not self.etabs.conectado:
            self.conectar()
            if not self.etabs.conectado:
                return
        if preguntar and not messagebox.askyesno(
                "Construir en ETABS",
                "Se armará el modelo en ETABS con todo lo de esta interfaz.\n"
                "Lo que tengas abierto en ETABS sin guardar se perderá.\n\n¿Continuar?"):
            return
        self.config(cursor="watch")
        self.update()
        try:
            self.log("Construyendo modelo en ETABS…")
            self._actualizar_edb()
            self.etabs.construir(self.mod)
        except Exception as e:
            import traceback
            self.log("  ✖ Error: %s" % e)
            for linea in traceback.format_exc().strip().splitlines()[-6:]:
                self.log("     " + linea)
            messagebox.showerror("ETABS", "Error al construir:\n%s" % e)
        finally:
            self.config(cursor="")
            self._estado()

    # ============================================================== archivo
    def nuevo(self):
        if not messagebox.askyesno("Nuevo", "¿Empezar un modelo nuevo? Se pierde lo no guardado."):
            return
        self.mod = Modelo()
        self.etabs.nombres.clear()
        self.ruta = None
        self._actualizar_edb()
        self.hist.reiniciar()
        self._estado_hist()
        self._cargar_geometria_en_campos()
        self._refrescar_listas()
        self.redibujar()

    def abrir(self):
        r = filedialog.askopenfilename(filetypes=[("Modelo", "*.json"), ("Todos", "*.*")])
        if not r:
            return
        try:
            self.mod.abrir(r)
        except Exception as e:
            messagebox.showerror("Abrir", str(e))
            return
        self.ruta = r
        self.etabs.nombres.clear()
        self._actualizar_edb()
        self.hist.reiniciar()
        self._estado_hist()
        self.piso.set(self.mod.n_pisos)
        self._cargar_geometria_en_campos()
        self._refrescar_listas()
        self.redibujar()
        self.log("Abierto: %s  (usa Construir para enviarlo a ETABS)" % r)

    def guardar(self, como=False):
        if como or not self.ruta:
            r = filedialog.asksaveasfilename(defaultextension=".json",
                                             filetypes=[("Modelo", "*.json")])
            if not r:
                return
            self.ruta = r
        self.mod.guardar(self.ruta)
        self.log("Guardado: %s" % self.ruta)


if __name__ == "__main__":
    App().mainloop()
