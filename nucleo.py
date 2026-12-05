# -*- coding: utf-8 -*-
"""
Núcleo del Modelador ETABS en vivo
- Modelo: datos del edificio (pisos, ejes, materiales, secciones, elementos)
- PuenteETABS: crea/edita el modelo en ETABS 22 mediante la API (comtypes)

Unidades de trabajo en ETABS: Tonf, m, °C  (eUnits = 12)
Entradas de usuario: dimensiones en m, f'c y fy en kg/cm², cargas en kgf/m².
"""
import json
import math

UNIDADES_TON_M = 12          # eUnits.Ton_m_C
KGCM2_A_TM2 = 10.0           # 1 kg/cm² = 10 tonf/m²
LETRAS = "ABCDEFGHIJKLMNOPQRSTUVWXYZ"


def etiqueta_x(i):
    """Ejes X como en ETABS: A, B, C ... (líneas paralelas a Y)."""
    s = ""
    i += 1
    while i > 0:
        i, r = divmod(i - 1, 26)
        s = LETRAS[r] + s
    return s


def etiqueta_y(j):
    """Ejes Y como en ETABS: 1, 2, 3 ..."""
    return str(j + 1)


def leer_lista(texto):
    """'5, 4.5, 3*4' -> [5, 4.5, 4, 4, 4]"""
    vals = []
    for tok in texto.replace(";", ",").replace(" ", ",").split(","):
        tok = tok.strip()
        if not tok:
            continue
        if "*" in tok:
            n, v = tok.split("*", 1)
            vals += [float(v)] * int(float(n))
        else:
            vals.append(float(tok))
    if any(v <= 0 for v in vals):
        raise ValueError("Todos los valores deben ser mayores que cero")
    return vals


def acumular(seps):
    ords = [0.0]
    for s in seps:
        ords.append(round(ords[-1] + s, 6))
    return ords


# ---------------------------------------------------------------------------
class Modelo:
    def __init__(self):
        self.alturas = [3.5, 3.0, 3.0]          # piso 1 primero (m)
        self.ejes_x = [0.0, 5.0, 10.0, 15.0]    # ordenadas (m)
        self.ejes_y = [0.0, 4.5, 9.0]
        self.concretos = {"fc210": 210.0}       # kg/cm²
        self.fy = 4200.0                        # kg/cm²
        self.sec_frame = {
            "C40x40": {"tipo": "Columna", "b": 0.40, "h": 0.40, "mat": "fc210"},
            "V25x50": {"tipo": "Viga", "b": 0.25, "h": 0.50, "mat": "fc210"},
        }
        self.sec_losa = {
            "LOSA20": {"tipo": "Membrana", "e": 0.20, "mat": "fc210",
                        "cm": 100.0, "cv": 200.0},
        }
        self.columnas = {}   # (p, i, j) -> sección
        self.vigas = {}      # (p, (i1,j1), (i2,j2)) -> sección   (nodos ordenados)
        self.losas = {}      # (p, i, j) paño entre ejes i..i+1 / j..j+1 -> sección

    # -- geometría -----------------------------------------------------------
    @property
    def n_pisos(self):
        return len(self.alturas)

    def elev(self, p):
        """Elevación del piso p (0 = base)."""
        return round(sum(self.alturas[:p]), 6)

    def xy(self, nodo):
        i, j = nodo
        return self.ejes_x[i], self.ejes_y[j]

    def coords_columna(self, key):
        p, i, j = key
        x, y = self.xy((i, j))
        return (x, y, self.elev(p - 1), x, y, self.elev(p))

    def coords_viga(self, key):
        p, n1, n2 = key
        (x1, y1), (x2, y2) = self.xy(n1), self.xy(n2)
        z = self.elev(p)
        return (x1, y1, z, x2, y2, z)

    def coords_losa(self, key):
        p, i, j = key
        xa, xb = self.ejes_x[i], self.ejes_x[i + 1]
        ya, yb = self.ejes_y[j], self.ejes_y[j + 1]
        z = self.elev(p)
        return [xa, xb, xb, xa], [ya, ya, yb, yb], [z] * 4

    @staticmethod
    def clave_viga(p, n1, n2):
        n1, n2 = tuple(n1), tuple(n2)
        return (p, min(n1, n2), max(n1, n2))

    def depurar(self):
        """Elimina elementos que quedaron fuera tras cambiar pisos/ejes."""
        nx, ny, np_ = len(self.ejes_x), len(self.ejes_y), self.n_pisos
        ok_n = lambda n: 0 <= n[0] < nx and 0 <= n[1] < ny
        self.columnas = {k: v for k, v in self.columnas.items()
                         if 1 <= k[0] <= np_ and ok_n(k[1:])}
        self.vigas = {k: v for k, v in self.vigas.items()
                      if 1 <= k[0] <= np_ and ok_n(k[1]) and ok_n(k[2])}
        self.losas = {k: v for k, v in self.losas.items()
                      if 1 <= k[0] <= np_ and 0 <= k[1] < nx - 1 and 0 <= k[2] < ny - 1}
        cols = [n for n, d in self.sec_frame.items() if d["tipo"] == "Columna"]
        vigs = [n for n, d in self.sec_frame.items() if d["tipo"] == "Viga"]
        self.columnas = {k: v for k, v in self.columnas.items() if v in cols}
        self.vigas = {k: v for k, v in self.vigas.items() if v in vigs}
        self.losas = {k: v for k, v in self.losas.items() if v in self.sec_losa}

    # -- archivo -------------------------------------------------------------
    def a_dict(self):
        return {
            "version": 1,
            "alturas": self.alturas, "ejes_x": self.ejes_x, "ejes_y": self.ejes_y,
            "concretos": self.concretos, "fy": self.fy,
            "sec_frame": self.sec_frame, "sec_losa": self.sec_losa,
            "columnas": [[list(k), v] for k, v in self.columnas.items()],
            "vigas": [[[k[0], list(k[1]), list(k[2])], v] for k, v in self.vigas.items()],
            "losas": [[list(k), v] for k, v in self.losas.items()],
        }

    def desde_dict(self, d):
        self.alturas = d["alturas"]
        self.ejes_x, self.ejes_y = d["ejes_x"], d["ejes_y"]
        self.concretos, self.fy = d["concretos"], d["fy"]
        self.sec_frame, self.sec_losa = d["sec_frame"], d["sec_losa"]
        self.columnas = {tuple(k): v for k, v in d["columnas"]}
        self.vigas = {(k[0], tuple(k[1]), tuple(k[2])): v for k, v in d["vigas"]}
        self.losas = {tuple(k): v for k, v in d["losas"]}

    def guardar(self, ruta):
        with open(ruta, "w", encoding="utf-8") as f:
            json.dump(self.a_dict(), f, indent=1, ensure_ascii=False)

    def abrir(self, ruta):
        with open(ruta, encoding="utf-8") as f:
            self.desde_dict(json.load(f))


# ---------------------------------------------------------------------------
def _ret(r):
    """Código de retorno de una llamada de la API (0 = OK)."""
    if isinstance(r, (list, tuple)):
        return r[-1] if r else 0
    return r if isinstance(r, int) else 0


def _nombre(r):
    """Primer texto devuelto (nombre asignado por ETABS)."""
    if isinstance(r, (list, tuple)):
        for v in r:
            if isinstance(v, str):
                return v
    return None


class ErrorETABS(Exception):
    pass


class PuenteETABS:
    """Envía el modelo a ETABS 22 vía API. Si sap_model se pasa, se usa directo (pruebas)."""

    def __init__(self, log=print, sap_model=None):
        self.log = log
        self.etabs = None
        self.m = sap_model
        self.nombres = {}        # ('C'|'V'|'L', key) -> nombre en ETABS
        self.mat_acero = "fy4200"

    @property
    def conectado(self):
        return self.m is not None

    # -- conexión ------------------------------------------------------------
    def conectar(self, abrir_si_no_hay=True):
        try:
            import comtypes.client
        except ImportError:
            raise ErrorETABS("Falta la librería 'comtypes'. Instálala con:  pip install comtypes")
        try:
            helper = comtypes.client.CreateObject("ETABSv1.Helper")
        except Exception as e:
            raise ErrorETABS(
                "No se encontró la API de ETABS registrada.\n"
                "Ejecuta una vez como administrador 'RegisterETABS.exe' (carpeta de\n"
                "instalación de ETABS 22) y vuelve a intentar.\n\nDetalle: %s" % e)
        import comtypes.gen.ETABSv1 as ETABSv1
        helper = helper.QueryInterface(ETABSv1.cHelper)
        etabs = None
        try:
            etabs = helper.GetObject("CSI.ETABS.API.ETABSObject")
        except Exception:
            etabs = None
        if etabs is None:
            if not abrir_si_no_hay:
                raise ErrorETABS("No hay un ETABS abierto.")
            self.log("No hay ETABS abierto: iniciando ETABS…")
            etabs = helper.CreateObjectProgID("CSI.ETABS.API.ETABSObject")
            etabs.ApplicationStart()
        self.etabs = etabs
        self.m = etabs.SapModel
        try:
            ver = self.m.GetVersion("", 0.0)
            self.log("Conectado a ETABS %s" % (ver[0] if isinstance(ver, (list, tuple)) else ver))
        except Exception:
            self.log("Conectado a ETABS")

    def _chk(self, r, que):
        if _ret(r) != 0:
            self.log("  ⚠ ETABS devolvió error en: %s" % que)
            return False
        return True

    def refrescar(self):
        if self.m is None:
            return
        try:
            self.m.View.RefreshView(0, False)
        except Exception:
            pass

    # -- construcción completa ------------------------------------------------
    def construir(self, mod):
        """Crea un modelo nuevo en ETABS con todo lo definido en la interfaz."""
        m = self.m
        self.nombres.clear()
        self._chk(m.InitializeNewModel(UNIDADES_TON_M), "InitializeNewModel")
        alt, xs, ys = mod.alturas, mod.ejes_x, mod.ejes_y
        n = len(alt)
        h1 = alt[0]
        ht = alt[1] if n > 1 else alt[0]
        sx, sy = xs[1] - xs[0], ys[1] - ys[0]
        self._chk(m.File.NewGridOnly(n, ht, h1, len(xs), len(ys), sx, sy), "NewGridOnly")
        try:
            m.SetPresentUnits(UNIDADES_TON_M)
        except Exception:
            pass
        if any(abs(a - ht) > 1e-6 for a in alt[1:]):
            self._ajustar_pisos(alt)
        if not self._uniforme(xs) or not self._uniforme(ys):
            self._ajustar_grilla(xs, ys)

        self.definir_materiales(mod)
        for nom, d in mod.sec_frame.items():
            self.definir_frame(nom, d, mod)
        for nom, d in mod.sec_losa.items():
            self.definir_losa(nom, d)
        self._patrones_y_diafragma()

        for k, s in mod.columnas.items():
            self.poner_columna(mod, k, s)
        for k, s in mod.vigas.items():
            self.poner_viga(mod, k, s)
        for k, s in mod.losas.items():
            self.poner_losa(mod, k, s, mod.sec_losa.get(s))
        self.refrescar()
        self.log("Modelo construido: %d columnas, %d vigas, %d losas"
                 % (len(mod.columnas), len(mod.vigas), len(mod.losas)))

    @staticmethod
    def _uniforme(ords):
        d = [b - a for a, b in zip(ords, ords[1:])]
        return all(abs(x - d[0]) < 1e-6 for x in d)

    def _ajustar_pisos(self, alt):
        n = len(alt)
        nombres = ["Story%d" % (k + 1) for k in range(n)]
        maestro = [False] * (n - 1) + [True]
        for similar in ([""] * n, ["None"] * n):
            try:
                r = self.m.Story.SetStories_2(0.0, n, nombres, list(alt), maestro,
                                               similar, [False] * n, [0.0] * n, [0] * n)
                if _ret(r) == 0:
                    self.log("  Alturas de piso variables aplicadas")
                    return
            except Exception:
                pass
        self.log("  ⚠ No se pudieron asignar alturas distintas por piso; revisa "
                 "Edit > Edit Stories en ETABS (los elementos sí van a su cota correcta).")

    def _ajustar_grilla(self, xs, ys):
        """Cambia las ordenadas de la grilla editando la tabla de ETABS."""
        try:
            db = self.m.DatabaseTables
            clave = "Grid Definitions - Grid Lines"
            r = db.GetTableForEditingArray(clave, "", 0, [], 0, [])
            ver, campos, nreg, datos = r[0], list(r[1]), r[2], list(r[3])
            nc = len(campos)
            i_tipo = next(k for k, c in enumerate(campos) if "type" in c.lower())
            i_ord = next(k for k, c in enumerate(campos) if "ordinate" in c.lower())
            cx = cy = 0
            for f in range(nreg):
                t = str(datos[f * nc + i_tipo]).strip().upper()
                if t.startswith("X") and cx < len(xs):
                    datos[f * nc + i_ord] = "%g" % xs[cx]; cx += 1
                elif t.startswith("Y") and cy < len(ys):
                    datos[f * nc + i_ord] = "%g" % ys[cy]; cy += 1
            db.SetTableForEditingArray(clave, ver, campos, nreg, datos)
            r = db.ApplyEditedTables(True, 0, 0, 0, 0, "")
            if _ret(r) == 0:
                self.log("  Ejes con separaciones variables aplicados")
                return
        except Exception as e:
            self.log("  (detalle grilla: %s)" % e)
        self.log("  ⚠ No se pudo ajustar la grilla; los ejes de ETABS pueden no coincidir, "
                 "pero los elementos están en sus coordenadas correctas.")

    # -- definiciones ---------------------------------------------------------
    def definir_concreto(self, nom, fc):
        m = self.m
        m.PropMaterial.SetMaterial(nom, 2)                         # 2 = Concrete
        E = 15000.0 * math.sqrt(fc) * KGCM2_A_TM2                 # E.060
        self._chk(m.PropMaterial.SetMPIsotropic(nom, E, 0.2, 9.9e-6), "material " + nom)
        m.PropMaterial.SetWeightAndMass(nom, 1, 2.4)               # tonf/m³
        try:
            m.PropMaterial.SetOConcrete_1(nom, fc * KGCM2_A_TM2, False, 1.0, 1, 2,
                                          0.002, 0.003, -0.1, 0.0, 0.0)
        except Exception:
            pass

    def definir_acero(self, fy):
        m, nom = self.m, "fy%d" % round(fy)
        self.mat_acero = nom
        m.PropMaterial.SetMaterial(nom, 6)                         # 6 = Rebar
        self._chk(m.PropMaterial.SetMPUniaxial(nom, 2.0e7, 1.17e-5), "material " + nom)
        m.PropMaterial.SetWeightAndMass(nom, 1, 7.85)
        f = fy * KGCM2_A_TM2
        try:
            m.PropMaterial.SetORebar_1(nom, f, 1.5 * f, 1.1 * f, 1.65 * f, 1, 1,
                                       0.01, 0.09, -0.1, False)
        except Exception:
            pass

    def definir_materiales(self, mod):
        for nom, fc in mod.concretos.items():
            self.definir_concreto(nom, fc)
        self.definir_acero(mod.fy)

    def definir_frame(self, nom, d, mod=None):
        m = self.m
        self._chk(m.PropFrame.SetRectangle(nom, d["mat"], d["h"], d["b"]), "sección " + nom)
        if d["tipo"] == "Columna":
            ok = False
            for barra, estribo in (("#6", "#3"), ("#5", "#3"), ("19", "10"), ("16", "10"),
                                   ("20", "10"), ('3/4"', '3/8"'), ('5/8"', '3/8"')):
                try:
                    r = m.PropFrame.SetRebarColumn(nom, self.mat_acero, self.mat_acero,
                                                   1, 1, 0.04, 4, 3, 3, barra, estribo,
                                                   0.15, 3, 3, True)
                    if _ret(r) == 0:
                        ok = True
                        break
                except Exception:
                    pass
            if not ok:
                self.log("  ⚠ %s: no se asignó refuerzo de columna (revisa Rebar Sizes)" % nom)
        else:
            try:
                m.PropFrame.SetRebarBeam(nom, self.mat_acero, self.mat_acero,
                                         0.06, 0.06, 0.0, 0.0, 0.0, 0.0)
            except Exception:
                pass

    def definir_losa(self, nom, d):
        tipo_shell = 3 if d["tipo"] == "Membrana" else 1          # 3 Membrane, 1 ShellThin
        self._chk(self.m.PropArea.SetSlab(nom, 0, tipo_shell, d["mat"], d["e"]),
                  "losa " + nom)

    def _patrones_y_diafragma(self):
        m = self.m
        try:
            m.LoadPatterns.Add("CM", 2, 0.0, True)                 # Super Dead
            m.LoadPatterns.Add("CV", 3, 0.0, True)                 # Live
        except Exception:
            pass
        try:
            m.Diaphragm.SetDiaphragm("D1", False)
        except Exception:
            pass

    # -- elementos ------------------------------------------------------------
    def _frame(self, tipo, key, coords, sec):
        k = (tipo, key)
        m = self.m
        if k in self.nombres:
            self._chk(m.FrameObj.SetSection(self.nombres[k], sec), "cambiar sección")
            return self.nombres[k]
        r = m.FrameObj.AddByCoord(*coords, "", sec, "", "Global")
        if not self._chk(r, "crear elemento"):
            return None
        nom = _nombre(r)
        self.nombres[k] = nom
        return nom

    def poner_columna(self, mod, key, sec):
        nuevo = ("C", key) not in self.nombres
        nom = self._frame("C", key, mod.coords_columna(key), sec)
        if nom and nuevo and key[0] == 1:                          # empotrar en la base
            try:
                r = self.m.FrameObj.GetPoints(nom, "", "")
                self.m.PointObj.SetRestraint(r[0], [True] * 6)
            except Exception as e:
                self.log("  ⚠ apoyo no asignado: %s" % e)

    def poner_viga(self, mod, key, sec):
        self._frame("V", key, mod.coords_viga(key), sec)

    def poner_losa(self, mod, key, sec, d):
        k = ("L", key)
        m = self.m
        if k in self.nombres:
            self._chk(m.AreaObj.SetProperty(self.nombres[k], sec), "cambiar losa")
            nom = self.nombres[k]
        else:
            X, Y, Z = mod.coords_losa(key)
            r = m.AreaObj.AddByCoord(4, X, Y, Z, "", sec, "", "Global")
            if not self._chk(r, "crear losa"):
                return
            nom = _nombre(r)
            self.nombres[k] = nom
            try:
                m.AreaObj.SetDiaphragm(nom, "D1")
            except Exception:
                pass
        if d:
            try:
                m.AreaObj.SetLoadUniform(nom, "CM", d["cm"] / 1000.0, 10, True, "Global")
                m.AreaObj.SetLoadUniform(nom, "CV", d["cv"] / 1000.0, 10, True, "Global")
            except Exception:
                pass

    def quitar(self, tipo, key):
        nom = self.nombres.pop((tipo, key), None)
        if not nom:
            return
        obj = self.m.AreaObj if tipo == "L" else self.m.FrameObj
        self._chk(obj.Delete(nom, 0), "borrar elemento")
