# -*- coding: utf-8 -*-
"""
Servidor local de la interfaz del Modelador ETABS.

- Sirve la carpeta ui/ (HTML, CSS, JS) en http://127.0.0.1:<puerto>/
- POST /api/<metodo> con un JSON de argumentos llama a Api.<metodo>(**args)
- Todas las operaciones del modelo y de ETABS corren en UN solo hilo (el dueño
  de los objetos COM de ETABS), así la API no se rompe al venir de varios hilos.
"""
import json
import math
import os
import sys
import threading
import traceback
from concurrent.futures import ThreadPoolExecutor
from http.server import SimpleHTTPRequestHandler, ThreadingHTTPServer

from nucleo import (Modelo, PuenteETABS, ErrorETABS, leer_lista, acumular,
                    etiqueta_x, etiqueta_y, parametros_e030, espectro_e030,
                    ZONAS, SUELO_T, CATEGORIAS, SISTEMAS)

VERSION = "0.4.0"
BASE = getattr(sys, "_MEIPASS", os.path.dirname(os.path.abspath(__file__)))
UI = os.path.join(BASE, "ui")
CARPETA = os.path.join(os.path.expanduser("~"), "Documents", "ModeladorETABS")


def _com_init():
    try:
        import comtypes
        comtypes.CoInitialize()
    except Exception:
        pass


class Api:
    """Lógica de la interfaz (antes en la ventana Tkinter), sin dependencias gráficas."""

    def __init__(self):
        self.mod = Modelo()
        self.lineas = []
        self.lock = threading.Lock()
        self.etabs = PuenteETABS(self.log)
        self.vivo = True
        self.ruta = None
        self.ocupado = ""
        self.ventana = None            # ventana de pywebview (para los diálogos de archivo)
        self.hilo = ThreadPoolExecutor(max_workers=1, initializer=_com_init)
        self.log("Listo. 1) Define geometría, materiales y secciones.  2) Conecta y construye en "
                 "ETABS.  3) Dibuja en la planta: con «En vivo» se crea al mismo tiempo en ETABS.")

    # ------------------------------------------------------------ utilidades
    def log(self, msg):
        with self.lock:
            for linea in str(msg).splitlines() or [""]:
                self.lineas.append(linea)
            if len(self.lineas) > 4000:
                del self.lineas[:1000]
                self.lineas.append("…")

    def _en_vivo(self):
        return self.etabs.conectado and self.vivo

    def _api(self, fn, *args):
        try:
            fn(*args)
        except Exception as e:
            self.log("  ✖ Error ETABS: %s" % e)

    def _refrescar(self):
        if self._en_vivo():
            self.etabs.refrescar()

    # ------------------------------------------------------------- estado
    def estado(self):
        m = self.mod
        p = parametros_e030(m)
        Tx, Sx = espectro_e030(m, "X")
        _, Sy = espectro_e030(m, "Y")
        d = m.a_dict()
        d.update({
            "version_app": VERSION,
            "n_pisos": m.n_pisos,
            "elev": [m.elev(i) for i in range(m.n_pisos + 1)],
            "lab_x": [etiqueta_x(i) for i in range(len(m.ejes_x))],
            "lab_y": [etiqueta_y(j) for j in range(len(m.ejes_y))],
            "params": p, "espectro": {"T": Tx, "X": Sx, "Y": Sy},
            "conectado": self.etabs.conectado, "vivo": self.vivo, "ruta": self.ruta,
            "opciones": {"zona": [str(z) for z in sorted(ZONAS, reverse=True)],
                         "suelo": list(SUELO_T), "categoria": list(CATEGORIAS),
                         "sistema": list(SISTEMAS)},
        })
        return d

    def log_desde(self, i=0):
        with self.lock:
            return {"i": len(self.lineas), "lineas": self.lineas[int(i):], "ocupado": self.ocupado}

    # ----------------------------------------------------------- geometría
    def geometria(self, alturas, sx, sy):
        alt, sx, sy = leer_lista(alturas), leer_lista(sx), leer_lista(sy)
        if not alt or not sx or not sy:
            raise ValueError("Faltan datos de pisos o ejes")
        m = self.mod
        m.alturas, m.ejes_x, m.ejes_y = alt, acumular(sx), acumular(sy)
        m.depurar()
        self.log("Geometría: %d pisos, %d×%d ejes" % (len(alt), len(m.ejes_x), len(m.ejes_y)))
        return {"reconstruir": self.etabs.conectado}

    # ---------------------------------------------------------- materiales
    def concreto_agregar(self, fc):
        fc = float(fc)
        if fc <= 0:
            raise ValueError("f'c inválido")
        nom = "fc%g" % fc
        self.mod.concretos[nom] = fc
        if self._en_vivo():
            self._api(self.etabs.definir_concreto, nom, fc)
        self.log("Concreto %s (f'c = %g kg/cm²)" % (nom, fc))

    def concreto_quitar(self, nom):
        m = self.mod
        usado = [s for s, d in list(m.sec_frame.items()) + list(m.sec_losa.items()) if d["mat"] == nom]
        if usado:
            raise ValueError("%s lo usan: %s" % (nom, ", ".join(usado)))
        if len(m.concretos) <= 1:
            raise ValueError("Debe quedar al menos un concreto")
        m.concretos.pop(nom, None)

    def acero(self, fy):
        fy = float(fy)
        if fy <= 0:
            raise ValueError("fy inválido")
        self.mod.fy = fy
        if self._en_vivo():
            self._api(self.etabs.definir_acero, fy)
        self.log("Acero fy = %g kg/cm²" % fy)

    # ----------------------------------------------------------- secciones
    def frame_guardar(self, tipo, b, h, mat, nom=""):
        b, h = float(b), float(h)
        if b <= 0 or h <= 0:
            raise ValueError("b y h deben ser mayores que cero")
        nom = (nom or "").strip() or ("%s%dx%d" % ("C" if tipo == "Columna" else "V",
                                                   round(b * 100), round(h * 100)))
        previo = self.mod.sec_frame.get(nom)
        if previo and previo["tipo"] != tipo:
            raise ValueError("Ya existe %s como %s" % (nom, previo["tipo"]))
        d = {"tipo": tipo, "b": b, "h": h, "mat": mat}
        self.mod.sec_frame[nom] = d
        if self._en_vivo():
            self._api(self.etabs.definir_frame, nom, d, self.mod)
            self.etabs.refrescar()
        self.log("Sección %s: %s %gx%g m (%s)" % (nom, tipo, b, h, mat))
        return {"nombre": nom}

    def frame_quitar(self, nom):
        m = self.mod
        if nom in m.columnas.values() or nom in m.vigas.values():
            raise ValueError("%s está asignada a elementos. Bórralos primero." % nom)
        m.sec_frame.pop(nom, None)

    def losa_guardar(self, tipo, e, mat, cm, cv, nom=""):
        e, cm, cv = float(e), float(cm or 0), float(cv or 0)
        if e <= 0:
            raise ValueError("Espesor inválido")
        nom = (nom or "").strip() or "LOSA%d" % round(e * 100)
        d = {"tipo": tipo, "e": e, "mat": mat, "cm": cm, "cv": cv}
        self.mod.sec_losa[nom] = d
        if self._en_vivo():
            self._api(self.etabs.definir_losa, nom, d)
            for k, s in self.mod.losas.items():
                if s == nom:
                    self._api(self.etabs.poner_losa, self.mod, k, s, d)
            self.etabs.refrescar()
        self.log("Losa %s: %s e=%g m, CM=%g, CV=%g kg/m²" % (nom, tipo, e, cm, cv))
        return {"nombre": nom}

    def losa_quitar(self, nom):
        if nom in self.mod.losas.values():
            raise ValueError("%s está asignada a paños. Bórralos primero." % nom)
        self.mod.sec_losa.pop(nom, None)

    # --------------------------------------------------------------- sismo
    MANUALES = ("Z_m", "U_m", "S_m", "TP_m", "TL_m", "R0x_m", "R0y_m")

    def sismo(self, datos):
        s = self.mod.sismo
        activar = bool(datos.get("manual")) and not s.get("manual")
        for k, v in datos.items():
            if k not in s or (activar and k in self.MANUALES):
                continue
            if k == "zona":
                s[k] = int(v)
            elif k in ("ia", "ip", "cm_techo", "cv_techo") + self.MANUALES:
                try:
                    val = float(str(v).replace(",", "."))
                except ValueError:
                    continue
                if val > 0 or k in ("ia", "ip", "cm_techo", "cv_techo"):
                    s[k] = val
            elif k in ("irregular", "c_corto", "manual"):
                s[k] = bool(v)
            else:
                s[k] = str(v)
        if activar:                 # se parte de los valores de la norma ya elegidos
            s["manual"] = False
            p = parametros_e030(self.mod)
            s.update({"Z_m": p["Z"], "U_m": p["U"], "S_m": p["S"], "TP_m": p["TP"],
                      "TL_m": p["TL"], "R0x_m": p["X"]["R0"], "R0y_m": p["Y"]["R0"]})
            s["manual"] = True

    def aplicar_sismo(self):
        if not self.etabs.conectado:
            return {"msg": "Datos guardados. Se aplicarán al construir en ETABS."}
        self.etabs.definir_cargas_y_sismo(self.mod)
        for k, s in self.mod.losas.items():
            self.etabs.poner_losa(self.mod, k, s, self.mod.sec_losa.get(s))
        self.etabs.refrescar()
        self.log("Cargas y sismo E.030 aplicados en ETABS")
        return {"msg": "Cargas y sismo E.030 aplicados en ETABS."}

    # ------------------------------------------------------------ elementos
    @staticmethod
    def _clave(tipo, k):
        if tipo == "V":
            return (int(k[0]), tuple(int(x) for x in k[1]), tuple(int(x) for x in k[2]))
        return tuple(int(x) for x in k)

    def _set(self, tipo, key, sec):
        m = self.mod
        dic = {"C": m.columnas, "V": m.vigas, "L": m.losas}[tipo]
        if dic.get(key) == sec:
            return
        dic[key] = sec
        if self._en_vivo():
            if tipo == "C":
                self._api(self.etabs.poner_columna, m, key, sec)
            elif tipo == "V":
                self._api(self.etabs.poner_viga, m, key, sec)
            else:
                self._api(self.etabs.poner_losa, m, key, sec, m.sec_losa.get(sec))

    def _borrar(self, tipo, key):
        dic = {"C": self.mod.columnas, "V": self.mod.vigas, "L": self.mod.losas}[tipo]
        if dic.pop(key, None) is not None and self._en_vivo():
            self._api(self.etabs.quitar, tipo, key)

    def colocar(self, tipo, claves, sec, texto=""):
        """tipo C/V/L; claves: lista de claves en formato JSON del modelo."""
        if tipo == "C" and self.mod.sec_frame.get(sec, {}).get("tipo") != "Columna":
            raise ValueError("Elige una sección de columna")
        if tipo == "V" and self.mod.sec_frame.get(sec, {}).get("tipo") != "Viga":
            raise ValueError("Elige una sección de viga")
        if tipo == "L" and sec not in self.mod.sec_losa:
            raise ValueError("Elige una sección de losa")
        for k in claves:
            key = self._clave(tipo, k)
            if tipo == "V":
                key = self.mod.clave_viga(*key)
            self._set(tipo, key, sec)
        self._refrescar()
        if texto:
            self.log(texto)

    def borrar(self, tipo, claves, texto=""):
        for k in claves:
            self._borrar(tipo, self._clave(tipo, k))
        self._refrescar()
        if texto:
            self.log(texto)

    def llenar(self, tipo, pisos, sec):
        m = self.mod
        nx, ny = len(m.ejes_x), len(m.ejes_y)
        claves = []
        for p in pisos:
            if tipo == "C":
                claves += [[p, i, j] for i in range(nx) for j in range(ny)]
            elif tipo == "V":
                claves += [[p, [i, j], [i + 1, j]] for j in range(ny) for i in range(nx - 1)]
                claves += [[p, [i, j], [i, j + 1]] for i in range(nx) for j in range(ny - 1)]
            else:
                claves += [[p, i, j] for i in range(nx - 1) for j in range(ny - 1)]
        nombre = {"C": "Columnas %s en todas las intersecciones", "V": "Vigas %s en todos los ejes",
                  "L": "Losas %s en todos los paños"}[tipo]
        self.colocar(tipo, claves, sec, nombre % sec)

    def copiar_piso(self, piso):
        m, po = self.mod, int(piso)
        for p in range(1, m.n_pisos + 1):
            if p == po:
                continue
            for dic, tipo in ((m.columnas, "C"), (m.vigas, "V"), (m.losas, "L")):
                for k in [k for k in dic if k[0] == p]:
                    self._borrar(tipo, k)
            for dic, tipo in ((m.columnas, "C"), (m.vigas, "V"), (m.losas, "L")):
                for k, s in list(dic.items()):
                    if k[0] == po:
                        self._set(tipo, (p,) + k[1:], s)
        self._refrescar()
        self.log("Piso %d copiado a todos los pisos" % po)

    # ---------------------------------------------------------------- ETABS
    def poner_vivo(self, vivo):
        self.vivo = bool(vivo)

    def conectar(self):
        self.etabs.conectar()
        return {"conectado": self.etabs.conectado}

    def construir(self):
        if not self.etabs.conectado:
            self.etabs.conectar()
        self.log("Construyendo modelo en ETABS…")
        try:
            self.etabs.construir(self.mod)
        except Exception as e:
            self.log("  ✖ Error: %s" % e)
            for linea in traceback.format_exc().strip().splitlines()[-6:]:
                self.log("     " + linea)
            raise

    def analizar(self, detectar=True):
        if not self.etabs.conectado:
            raise ErrorETABS("Primero conecta y construye el modelo en ETABS.")
        if not self.mod.columnas:
            raise ErrorETABS("El modelo no tiene elementos todavía.")
        self.log("Iniciando análisis E.030…")
        try:
            rep = self.etabs.analizar_e030(self.mod, CARPETA, bool(detectar))
        except Exception as e:
            self.log("  ✖ Error en el análisis: %s" % e)
            for linea in traceback.format_exc().strip().splitlines()[-6:]:
                self.log("     " + linea)
            raise
        return {"reporte": rep}

    # -------------------------------------------------------------- archivo
    def _dialogo(self, guardar):
        if self.ventana is not None:
            import webview
            tipo = webview.SAVE_DIALOG if guardar else webview.OPEN_DIALOG
            kw = {"file_types": ("Modelo (*.json)", "Todos (*.*)")}
            if guardar:
                kw["save_filename"] = os.path.basename(self.ruta or "modelo.json")
            r = self.ventana.create_file_dialog(tipo, **kw)
            if not r:
                return None
            return r if isinstance(r, str) else r[0]
        import tkinter as tk
        from tkinter import filedialog
        raiz = tk.Tk()
        raiz.withdraw()
        raiz.attributes("-topmost", True)
        if guardar:
            r = filedialog.asksaveasfilename(defaultextension=".json", filetypes=[("Modelo", "*.json")])
        else:
            r = filedialog.askopenfilename(filetypes=[("Modelo", "*.json"), ("Todos", "*.*")])
        raiz.destroy()
        return r or None

    def nuevo(self):
        self.mod = Modelo()
        self.etabs.nombres.clear()
        self.ruta = None
        self.log("Modelo nuevo")

    def abrir(self, ruta=None):
        r = ruta or self._dialogo(False)
        if not r:
            return {"cancelado": True}
        self.mod.abrir(r)
        self.ruta = r
        self.etabs.nombres.clear()
        self.log("Abierto: %s  (usa Construir para enviarlo a ETABS)" % r)

    def guardar(self, como=False, ruta=None):
        r = ruta or (self.ruta if not como else None) or self._dialogo(True)
        if not r:
            return {"cancelado": True}
        if not r.lower().endswith(".json"):
            r += ".json"
        self.mod.guardar(r)
        self.ruta = r
        self.log("Guardado: %s" % r)

    # ------------------------------------------------------------ despacho
    PESADAS = {"conectar": "Conectando con ETABS…", "construir": "Construyendo en ETABS…",
               "analizar": "Analizando en ETABS…", "aplicar_sismo": "Aplicando cargas y sismo…",
               "llenar": "Colocando elementos…", "copiar_piso": "Copiando piso…"}

    def llamar(self, metodo, args):
        if metodo == "log_desde":                       # no espera al hilo de ETABS
            return {"ok": True, "res": self.log_desde(**args)}
        if metodo.startswith("_") or not hasattr(self, metodo) or metodo in ("llamar", "log"):
            return {"ok": False, "error": "Método desconocido: %s" % metodo}

        def tarea():
            self.ocupado = self.PESADAS.get(metodo, "")
            try:
                res = getattr(self, metodo)(**args)
                return {"ok": True, "res": res, "estado": self.estado()}
            except Exception as e:
                return {"ok": False, "error": str(e), "estado": self.estado()}
            finally:
                self.ocupado = ""
        return self.hilo.submit(tarea).result()


def crear_servidor(api, puerto=0):
    class Manejador(SimpleHTTPRequestHandler):
        def __init__(self, *a, **kw):
            super().__init__(*a, directory=UI, **kw)

        def log_message(self, *a):
            pass

        def end_headers(self):
            self.send_header("Cache-Control", "no-store")
            super().end_headers()

        def do_POST(self):
            if not self.path.startswith("/api/"):
                self.send_error(404)
                return
            n = int(self.headers.get("Content-Length") or 0)
            try:
                args = json.loads(self.rfile.read(n) or b"{}")
            except ValueError:
                args = {}
            r = api.llamar(self.path[5:], args if isinstance(args, dict) else {})
            datos = json.dumps(r, ensure_ascii=False, default=_json).encode("utf-8")
            self.send_response(200)
            self.send_header("Content-Type", "application/json; charset=utf-8")
            self.send_header("Content-Length", str(len(datos)))
            self.end_headers()
            self.wfile.write(datos)

    srv = ThreadingHTTPServer(("127.0.0.1", puerto), Manejador)
    srv.daemon_threads = True
    return srv


def _json(o):
    if isinstance(o, float) and (math.isnan(o) or math.isinf(o)):
        return None
    if isinstance(o, (set, tuple)):
        return list(o)
    return str(o)
