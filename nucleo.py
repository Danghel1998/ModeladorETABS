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
import os

UNIDADES_TON_M = 12          # eUnits.Ton_m_C
KGCM2_A_TM2 = 10.0           # 1 kg/cm² = 10 tonf/m²
G = 9.80665                  # m/s²
LETRAS = "ABCDEFGHIJKLMNOPQRSTUVWXYZ"

# ----------------------------------------------------------------- E.030-2018
ZONAS = {4: 0.45, 3: 0.35, 2: 0.25, 1: 0.10}                       # Tabla 1
SUELO_S = {                                                          # Tabla 3
    4: {"S0": 0.80, "S1": 1.00, "S2": 1.05, "S3": 1.10},
    3: {"S0": 0.80, "S1": 1.00, "S2": 1.15, "S3": 1.20},
    2: {"S0": 0.80, "S1": 1.00, "S2": 1.20, "S3": 1.40},
    1: {"S0": 0.80, "S1": 1.00, "S2": 1.60, "S3": 2.00},
}
SUELO_T = {"S0": (0.3, 3.0), "S1": (0.4, 2.5), "S2": (0.6, 2.0), "S3": (1.0, 1.6)}  # Tabla 4
CATEGORIAS = {"A - Esencial": 1.5, "B - Importante": 1.3, "C - Común": 1.0}         # Tabla 5
SISTEMAS = {                                     # R0 (Tabla 7) y CT (Art. 28.4.1)
    "Pórticos": (8, 35),
    "Dual": (7, 60),
    "Muros estructurales": (6, 60),
    "Muros de ductilidad limitada": (4, 60),
}
DERIVA_MAX_CONCRETO = 0.007                                          # Tabla 11

SISMO_DEFECTO = {
    "zona": 4, "suelo": "S1", "categoria": "C - Común",
    "sist_x": "Pórticos", "sist_y": "Pórticos",
    "ia": 1.0, "ip": 1.0, "irregular": False, "c_corto": True,
    "cm_techo": 100.0, "cv_techo": 100.0,
    # valores manuales (estudio de suelos, criterio del proyectista)
    "manual": False, "Z_m": 0.45, "U_m": 1.0, "S_m": 1.0, "TP_m": 0.4, "TL_m": 2.5,
    "R0x_m": 8.0, "R0y_m": 8.0,
}


def factor_C(T, TP, TL, corto=False):
    """Factor de amplificación sísmica (Art. 14). corto: 1+7.5T/TP para T<0.2TP (Art. 29.2)."""
    if corto and T < 0.2 * TP:
        return 1.0 + 7.5 * T / TP
    if T < TP:
        return 2.5
    if T < TL:
        return 2.5 * TP / T
    return 2.5 * TP * TL / T ** 2


def parametros_e030(mod, Tx=None, Ty=None):
    """Parámetros sísmicos por dirección. Tx/Ty: periodos modales (si no, T = hn/CT)."""
    s = mod.sismo
    manual = bool(s.get("manual"))
    if manual:
        Z, U, S = float(s["Z_m"]), float(s["U_m"]), float(s["S_m"])
        TP, TL = float(s["TP_m"]), float(s["TL_m"])
    else:
        Z = ZONAS[int(s["zona"])]
        U = CATEGORIAS[s["categoria"]]
        S = SUELO_S[int(s["zona"])][s["suelo"]]
        TP, TL = SUELO_T[s["suelo"]]
    hn = mod.elev(mod.n_pisos)
    out = {"Z": Z, "U": U, "S": S, "TP": TP, "TL": TL, "hn": hn, "manual": manual,
           "masa_cv": 0.5 if s["categoria"][0] in "AB" else 0.25}
    for d, sist, T in (("X", s["sist_x"], Tx), ("Y", s["sist_y"], Ty)):
        R0, CT = SISTEMAS[sist]
        if manual:
            R0 = float(s["R0x_m"] if d == "X" else s["R0y_m"])
        R = R0 * float(s["ia"]) * float(s["ip"])
        estimado = T is None
        if estimado:
            T = hn / CT
        C = factor_C(T, TP, TL)
        C_R = max(C / R, 0.11)                                     # Art. 28.2.2
        k = 1.0 if T <= 0.5 else min(0.75 + 0.5 * T, 2.0)          # Art. 28.3.2
        out[d] = {"sistema": sist, "R0": R0, "R": R, "CT": CT, "T": T,
                  "T_estimado": estimado, "C": C, "C_R": C_R,
                  "coef": Z * U * S * C_R, "k": k}
    return out


def espectro_e030(mod, d):
    """Pseudo-aceleración Sa/g = ZUCS/R para la dirección d ('X' o 'Y')."""
    p = parametros_e030(mod)
    T = [round(0.02 * i, 3) for i in range(0, 50)]                 # 0 – 0.98
    T += [round(1.0 + 0.1 * i, 2) for i in range(0, 20)]           # 1 – 2.9
    T += [round(3.0 + 0.5 * i, 2) for i in range(0, 15)]           # 3 – 10
    f = p["Z"] * p["U"] * p["S"] / p[d]["R"]
    corto = bool(mod.sismo.get("c_corto", True))
    return T, [round(f * factor_C(t, p["TP"], p["TL"], corto), 6) for t in T]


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


# ------------------------------------------------- irregularidades geométricas
def _num_piso(nombre):
    dig = "".join(ch for ch in str(nombre) if ch.isdigit())
    return int(dig) if dig else 0


def irregularidades_geometricas(mod):
    """Irregularidades E.030 que se deducen del modelo dibujado (Tablas 8 y 9)."""
    res = []          # (tipo 'Ia'|'Ip', nombre, factor, detalle)
    n = mod.n_pisos
    ejes_x, ejes_y = mod.ejes_x, mod.ejes_y

    # Discontinuidad en los sistemas resistentes: columna sin columna debajo (Ia = 0.80)
    sin_apoyo = sorted({(p, i, j) for (p, i, j) in mod.columnas
                        if p > 1 and (p - 1, i, j) not in mod.columnas})
    if sin_apoyo:
        ej = ", ".join("%s-%s (piso %d)" % (etiqueta_x(i), etiqueta_y(j), p)
                       for p, i, j in sin_apoyo[:4])
        res.append(("Ia", "Discontinuidad en los sistemas resistentes", 0.80,
                    "%d columna(s) sin continuidad hacia abajo: %s%s"
                    % (len(sin_apoyo), ej, "…" if len(sin_apoyo) > 4 else "")))

    # Geometría vertical: dimensión en planta > 1.3 la del piso adyacente (Ia = 0.90)
    def dims(p):
        xs = [ejes_x[i] for (pp, i, j) in mod.columnas if pp == p]
        ys = [ejes_y[j] for (pp, i, j) in mod.columnas if pp == p]
        return (max(xs) - min(xs), max(ys) - min(ys)) if xs else None
    for p in range(1, n):                     # no aplica en azotea
        a, b = dims(p), dims(p + 1)
        if not a or not b:
            continue
        for k, eje in ((0, "X"), (1, "Y")):
            lo, hi = sorted((a[k], b[k]))
            if lo > 0 and hi / lo > 1.3:
                res.append(("Ia", "Irregularidad geométrica vertical", 0.90,
                            "Pisos %d-%d en %s: %.2f m vs %.2f m (%.2f > 1.3)"
                            % (p, p + 1, eje, a[k], b[k], hi / lo)))
                break

    # Planta: esquinas entrantes (Ip = 0.90) y discontinuidad del diafragma (Ip = 0.85)
    for p in range(1, n + 1):
        panos = {(i, j) for (pp, i, j) in mod.losas if pp == p}
        if len(panos) < 2:
            continue
        i0, i1 = min(i for i, _ in panos), max(i for i, _ in panos)
        j0, j1 = min(j for _, j in panos), max(j for _, j in panos)
        Lx, Ly = ejes_x[i1 + 1] - ejes_x[i0], ejes_y[j1 + 1] - ejes_y[j0]
        area = lambda i, j: (ejes_x[i + 1] - ejes_x[i]) * (ejes_y[j + 1] - ejes_y[j])
        # esquinas: rectángulos vacíos anclados en cada esquina del contorno
        encontrada = None
        for ci, si in ((i0, 1), (i1, -1)):
            for cj, sj in ((j0, 1), (j1, -1)):
                for nw in range(1, i1 - i0 + 1):
                    cols = [ci + si * a for a in range(nw)]
                    for nh in range(1, j1 - j0 + 1):
                        rows = [cj + sj * b for b in range(nh)]
                        if any((i, j) in panos for i in cols for j in rows):
                            break
                        a = ejes_x[max(cols) + 1] - ejes_x[min(cols)]
                        b = ejes_y[max(rows) + 1] - ejes_y[min(rows)]
                        if a > 0.2 * Lx and b > 0.2 * Ly and not encontrada:
                            encontrada = (a, b)
        if encontrada:
            res.append(("Ip", "Esquinas entrantes", 0.90,
                        "Piso %d: entrante de %.2f × %.2f m (> 20 %% de %.2f × %.2f m)"
                        % (p, encontrada[0], encontrada[1], Lx, Ly)))
        # aberturas interiores (paños faltantes que no tocan el borde)
        huecos = sum(area(i, j) for i in range(i0 + 1, i1) for j in range(j0 + 1, j1)
                     if (i, j) not in panos)
        if huecos > 0.5 * Lx * Ly:
            res.append(("Ip", "Discontinuidad del diafragma", 0.85,
                        "Piso %d: aberturas %.1f m² > 50 %% de %.1f m²"
                        % (p, huecos, Lx * Ly)))

    # Sistemas no paralelos: vigas a ≥ 30° de los ejes (Ip = 0.90)
    for (p, n1, n2) in mod.vigas:
        (x1, y1), (x2, y2) = mod.xy(n1), mod.xy(n2)
        ang = abs(math.degrees(math.atan2(y2 - y1, x2 - x1))) % 90
        if 30 <= ang <= 60:
            res.append(("Ip", "Sistemas no paralelos", 0.90,
                        "Viga diagonal a %.0f° en el piso %d" % (ang, p)))
            break
    return res


def restricciones_tabla10(mod, extrema, alguna):
    """Advertencias de la Tabla 10 (categoría / zona / irregularidad)."""
    z, cat = int(mod.sismo["zona"]), mod.sismo["categoria"][0]
    if cat == "A" and alguna and z >= 2:
        return "✖ Tabla 10: categoría A en zona %d no admite irregularidades" % z
    if cat in "BC" and extrema and z >= 3:
        return "✖ Tabla 10: categoría %s en zona %d no admite irregularidades extremas" % (cat, z)
    if cat == "B" and extrema and z == 2:
        return "✖ Tabla 10: categoría B en zona 2 no admite irregularidades extremas"
    return ""


# ---------------------------------------------- pesos y fuerzas estáticas E.030
def pesos_por_piso(mod):
    """Peso sísmico por piso (Art. 26) y centro de masa, desde el modelo dibujado.
    Peso propio (γ = 2.4 t/m³) de losas, vigas y media columna arriba/abajo, más
    CM y 50 %/25 % de CV (25 % de la CV de azotea)."""
    p_e = parametros_e030(mod)
    fcv = p_e["masa_cv"]
    n = mod.n_pisos
    out = {}
    for p in range(1, n + 1):
        techo = p == n and n > 1
        items = []                                   # (peso t, x, y)
        for (pp, i, j), sec in mod.losas.items():
            if pp != p:
                continue
            d = mod.sec_losa.get(sec, {"e": 0.2, "cm": 100, "cv": 200})
            X, Y, _ = mod.coords_losa((pp, i, j))
            A = (X[1] - X[0]) * (Y[2] - Y[1])
            cm = mod.sismo.get("cm_techo", d["cm"]) if techo else d["cm"]
            cv = mod.sismo.get("cv_techo", d["cv"]) if techo else d["cv"]
            w = A * (d["e"] * 2.4 + cm / 1000.0 + (0.25 if techo else fcv) * cv / 1000.0)
            items.append((w, (X[0] + X[1]) / 2, (Y[1] + Y[2]) / 2))
        for (pp, n1, n2), sec in mod.vigas.items():
            if pp != p:
                continue
            d = mod.sec_frame.get(sec, {"b": 0.25, "h": 0.5})
            (x1, y1), (x2, y2) = mod.xy(n1), mod.xy(n2)
            L = math.hypot(x2 - x1, y2 - y1)
            items.append((L * d["b"] * d["h"] * 2.4, (x1 + x2) / 2, (y1 + y2) / 2))
        for (pp, i, j), sec in mod.columnas.items():
            if pp in (p, p + 1):
                d = mod.sec_frame.get(sec, {"b": 0.4, "h": 0.4})
                x, y = mod.xy((i, j))
                items.append((0.5 * mod.alturas[pp - 1] * d["b"] * d["h"] * 2.4, x, y))
        W = sum(w for w, _, _ in items)
        if W <= 0:
            continue
        xs = [x for _, x, _ in items]
        ys = [y for _, _, y in items]
        out[p] = {"W": W, "x": sum(w * x for w, x, _ in items) / W,
                  "y": sum(w * y for w, _, y in items) / W,
                  "Lx": max(xs) - min(xs) or 1.0, "Ly": max(ys) - min(ys) or 1.0,
                  "z": mod.elev(p)}
    return out


def fuerzas_estaticas(mod, p_e, d):
    """Fuerzas por piso (Art. 28.3): V = ZUCS/R·P, Fi = αi·V, αi = Pi·hi^k/Σ Pj·hj^k."""
    pesos = pesos_por_piso(mod)
    P = sum(v["W"] for v in pesos.values())
    V = p_e[d]["coef"] * P
    k = p_e[d]["k"]
    suma = sum(v["W"] * v["z"] ** k for v in pesos.values()) or 1.0
    fz = {}
    for piso, v in pesos.items():
        F = V * v["W"] * v["z"] ** k / suma
        e = 0.05 * (v["Ly"] if d == "X" else v["Lx"])               # Art. 28.5
        fz[piso] = {"F": F, "M": F * e, "x": v["x"], "y": v["y"], "z": v["z"]}
    return {"P": P, "V": V, "pisos": fz}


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
        self.sismo = dict(SISMO_DEFECTO)
        self.ruta_edb = None   # dónde guardar el .EDB de ETABS (opcional)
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
            "sismo": self.sismo, "ruta_edb": self.ruta_edb,
            "columnas": [[list(k), v] for k, v in self.columnas.items()],
            "vigas": [[[k[0], list(k[1]), list(k[2])], v] for k, v in self.vigas.items()],
            "losas": [[list(k), v] for k, v in self.losas.items()],
        }

    def desde_dict(self, d):
        self.alturas = d["alturas"]
        self.ejes_x, self.ejes_y = d["ejes_x"], d["ejes_y"]
        self.concretos, self.fy = d["concretos"], d["fy"]
        self.sec_frame, self.sec_losa = d["sec_frame"], d["sec_losa"]
        self.sismo = dict(SISMO_DEFECTO)
        self.sismo.update(d.get("sismo", {}))
        self.ruta_edb = d.get("ruta_edb")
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


class Historial:
    """Deshacer / rehacer de columnas, vigas y losas (instantáneas del modelo)."""

    def __init__(self, obtener_modelo, limite=200):
        self.mod = obtener_modelo       # función que devuelve el Modelo actual
        self.limite = limite
        self.reiniciar()

    def instantanea(self):
        m = self.mod()
        return (dict(m.columnas), dict(m.vigas), dict(m.losas))

    def reiniciar(self):
        self.pasado, self.futuro = [], []
        self.previo = self.instantanea()

    def registrar(self):
        """Llamar al terminar cada acción del usuario."""
        act = self.instantanea()
        if act == self.previo:
            return False
        self.pasado.append(self.previo)
        del self.pasado[:-self.limite]
        self.futuro.clear()
        self.previo = act
        return True

    @property
    def puede_deshacer(self):
        return bool(self.pasado)

    @property
    def puede_rehacer(self):
        return bool(self.futuro)

    def _ir_a(self, destino, poner, borrar):
        m = self.mod()
        sf, sl = m.sec_frame, m.sec_losa
        for tipo, dic, d, existe in (("C", m.columnas, destino[0], sf),
                                     ("V", m.vigas, destino[1], sf),
                                     ("L", m.losas, destino[2], sl)):
            for k in [k for k in dic if k not in d]:
                borrar(tipo, k)
            for k, sec in d.items():
                if dic.get(k) != sec and sec in existe:
                    poner[tipo](k, sec)
        self.previo = self.instantanea()

    def deshacer(self, poner, borrar):
        """poner = {'C': fn(key, sec), 'V': ..., 'L': ...}; borrar = fn(tipo, key)."""
        if not self.pasado:
            return False
        self.futuro.append(self.instantanea())
        self._ir_a(self.pasado.pop(), poner, borrar)
        return True

    def rehacer(self, poner, borrar):
        if not self.futuro:
            return False
        self.pasado.append(self.instantanea())
        self._ir_a(self.futuro.pop(), poner, borrar)
        return True


CARPETA_DEFECTO = os.path.join(os.path.expanduser("~"), "ModeladorETABS")


class PuenteETABS:
    """Envía el modelo a ETABS 22 vía API. Si sap_model se pasa, se usa directo (pruebas)."""

    def __init__(self, log=print, sap_model=None):
        self.log = log
        self.etabs = None
        self.m = sap_model
        self.nombres = {}        # ('C'|'V'|'L', key) -> nombre en ETABS
        self.mat_acero = "fy4200"
        self.ruta_fija = None    # .EDB elegido por el usuario (se sobreescribe)
        self.sobreescribir = True  # sin ruta elegida: siempre el mismo Modelo.EDB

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
        self.ruta_edb = None
        alt, xs, ys = mod.alturas, mod.ejes_x, mod.ejes_y
        n = len(alt)
        h1 = alt[0]
        ht = alt[1] if n > 1 else alt[0]
        sx, sy = xs[1] - xs[0], ys[1] - ys[0]

        def paso(nombre, fn):
            try:
                r = fn()
                ok = _ret(r) == 0
                self.log("  %s %s" % ("✔" if ok else "⚠", nombre))
                return ok
            except Exception as e:
                self.log("  ✖ %s: %s" % (nombre, e))
                return False

        grilla = False
        for intento in range(2):
            paso("Nuevo modelo (tonf, m)", lambda: m.InitializeNewModel(UNIDADES_TON_M))
            if paso("Pisos y ejes (NewGridOnly)",
                    lambda: m.File.NewGridOnly(n, ht, h1, len(xs), len(ys), sx, sy)):
                grilla = True
                break
            paso("Modelo en blanco", lambda: m.File.NewBlank())
        try:
            m.SetPresentUnits(UNIDADES_TON_M)
        except Exception:
            pass
        if not grilla:
            self.log("  ⚠ Se crearán los pisos por otra vía")
            self._ajustar_pisos(alt)
        elif any(abs(a - ht) > 1e-6 for a in alt[1:]):
            self._ajustar_pisos(alt)
        if grilla and (not self._uniforme(xs) or not self._uniforme(ys)):
            self._ajustar_grilla(xs, ys)

        pasos = [("materiales", lambda: self.definir_materiales(mod))]
        pasos += [("sección " + n, (lambda n=n, d=d: self.definir_frame(n, d, mod)))
                  for n, d in mod.sec_frame.items()]
        pasos += [("losa " + n, (lambda n=n, d=d: self.definir_losa(n, d)))
                  for n, d in mod.sec_losa.items()]
        pasos += [("diafragma", self._patrones_y_diafragma)]
        self.escala = {"X": 1.0, "Y": 1.0}
        self.puntos_cm = {}
        pasos += [("cargas y sismo E.030", lambda: self.definir_cargas_y_sismo(mod))]
        pasos += [("columnas", lambda: [self.poner_columna(mod, k, s) for k, s in mod.columnas.items()]),
                  ("vigas", lambda: [self.poner_viga(mod, k, s) for k, s in mod.vigas.items()]),
                  ("losas", lambda: [self.poner_losa(mod, k, s, mod.sec_losa.get(s))
                                     for k, s in mod.losas.items()])]
        fallas = []
        for nombre, fn in pasos:
            try:
                fn()
            except Exception as e:
                fallas.append(nombre)
                self.log("  ✖ %s: %s" % (nombre, e))
        if fallas:
            self.log("  ⚠ Pasos con error: %s" % ", ".join(fallas))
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
        if d["tipo"] == "Columna":
            # En ETABS el peralte (t3) de una columna vertical va a lo largo de X y el
            # ancho (t2) a lo largo de Y; la planta del Modelador dibuja b en X y h en Y.
            self._chk(m.PropFrame.SetRectangle(nom, d["mat"], d["b"], d["h"]), "sección " + nom)
        else:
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
        try:
            self.m.Diaphragm.SetDiaphragm("D1", False)
        except Exception:
            pass

    # -- cargas, sismo E.030 y combinaciones E.060 ----------------------------

    def definir_cargas_y_sismo(self, mod, Tx=None, Ty=None):
        """Patrones, sismo estático y dinámico (E.030), masa y combinaciones (E.060)."""
        m = self.m
        p = parametros_e030(mod, Tx, Ty)
        if not hasattr(self, "escala"):
            self.escala = {"X": 1.0, "Y": 1.0}

        # 1) Patrones de carga  (Dead = peso propio, ya existe)
        for nom, tipo, alterno in (("CM", 2, 1), ("CV", 3, 3), ("CVT", 11, 3),
                                   ("SEX", 5, 5), ("SEY", 5, 5)):
            for t in (tipo, alterno):
                try:
                    if _ret(m.LoadPatterns.Add(nom, t, 0.0, True)) == 0:
                        break
                except Exception:
                    pass

        # 2) Sismo estático: coeficiente ZUCS/R y exponente k, excentricidad 5 %
        self.actualizar_estatico(p, mod)

        # 3) Espectros E.030 por dirección (Sa/g)
        self.definir_espectros(mod)

        # 4) Caso modal: 3 modos por piso (mínimo 12)
        nmod = max(12, 3 * mod.n_pisos)
        ok = False
        for intento in range(2):
            try:
                me = m.LoadCases.ModalEigen
                if _ret(me.SetCase("Modal")) == 0:
                    me.SetNumberModes("Modal", nmod, 1)
                    ok = True
                    break
            except Exception:
                pass
            try:
                m.LoadCases.Delete("Modal")
            except Exception:
                pass
        if not ok:
            try:
                m.LoadCases.ModalRitz.SetCase("Modal")
                m.LoadCases.ModalRitz.SetNumberModes("Modal", nmod, 1)
            except Exception:
                self.log("  ⚠ Revisa el caso Modal en ETABS (número de modos)")

        # 5) Sismo dinámico: SDX y SDY, CQC, 5 % de amortiguamiento y excentricidad
        for d, u in (("X", "U1"), ("Y", "U2")):
            self._caso_espectral("SD" + d, u, "E030_" + d, self.escala[d])

        # 6) Fuente de masa (Art. 26): CM + 50 % ó 25 % CV + 25 % CV de azotea
        pats, sfs = ["CM", "CV", "CVT"], [1.0, p["masa_cv"], 0.25]
        hecho = False
        for intento in (lambda: m.PropMaterial.SetMassSource_1(True, False, True, 3, pats, sfs),
                        lambda: m.SourceMass.SetMassSource("MASA_E030", True, False, True, True,
                                                           3, pats, sfs)):
            try:
                if _ret(intento()) == 0:
                    hecho = True
                    break
            except Exception:
                pass
        self.log("  %s Fuente de masa: elementos + CM + %d %% CV + 25 %% CVT" % (
            "✔" if hecho else "⚠ (no asignada)", round(p["masa_cv"] * 100)))

        # 7) Combinaciones E.060 (Art. 9.2)
        CM = [("Dead", 1.0), ("CM", 1.0)]
        CV = [("CV", 1.0), ("CVT", 1.0)]
        f = lambda lst, k: [(c, k * v) for c, v in lst]
        combos = [("1.4CM+1.7CV", f(CM, 1.4) + f(CV, 1.7))]
        for sx in ("SDX", "SDY"):
            for sg in (1.0, -1.0):
                combos.append(("1.25(CM+CV)%s%s" % ("+" if sg > 0 else "-", sx),
                               f(CM, 1.25) + f(CV, 1.25) + [(sx, sg)]))
        for sx in ("SDX", "SDY"):
            for sg in (1.0, -1.0):
                combos.append(("0.9CM%s%s" % ("+" if sg > 0 else "-", sx),
                               f(CM, 0.9) + [(sx, sg)]))
        for nom, items in combos:
            self._combo(nom, 0, items)
        self._combo("ENVOLVENTE", 1, [(c, 1.0) for c, _ in combos], tipo_caso=1)
        self._combo("SERVICIO CM+CV", 0, CM + CV)
        for nom, _ in combos + [("ENVOLVENTE", None)]:
            try:
                m.DesignConcrete.SetComboStrength(nom, True)
            except Exception:
                pass
        self.log("  Cargas: CM, CV, CVT (azotea), SEX, SEY, SDX, SDY · "
                 "9 combinaciones E.060 (1.4CM+1.7CV, 1.25(CM+CV)±S, 0.9CM±S), ENVOLVENTE, SERVICIO CM+CV")
        return p

    def actualizar_estatico(self, p, mod):
        """Sismo estático E.030 como fuerzas en el centro de masa de cada piso
        (la API de ETABS no expone el coeficiente de usuario)."""
        m = self.m
        if not hasattr(self, "puntos_cm"):
            self.puntos_cm = {}
        for d, nom in (("X", "SEX"), ("Y", "SEY")):
            try:
                fe = fuerzas_estaticas(mod, p, d)
            except Exception as e:
                self.log("  ⚠ %s: no se calcularon fuerzas (%s)" % (nom, e))
                continue
            self.estatico = getattr(self, "estatico", {})
            self.estatico[d] = fe
            for piso, f in fe["pisos"].items():
                try:
                    pt = self._punto_cm(piso, f)
                    val = [f["F"], 0, 0, 0, 0, -f["M"]] if d == "X" else [0, f["F"], 0, 0, 0, f["M"]]
                    self._chk(m.PointObj.SetLoadForce(pt, nom, val, True, "Global"),
                              "fuerza %s piso %d" % (nom, piso))
                except Exception as e:
                    self.log("  ⚠ %s piso %d: %s" % (nom, piso, e))
        if getattr(self, "estatico", None):
            fx = self.estatico.get("X")
            if fx:
                self.log("  Sismo estático: P = %.1f t · Vx = %.2f t · Vy = %.2f t" % (
                    fx["P"], fx["V"], self.estatico.get("Y", fx)["V"]))

    def _punto_cm(self, piso, f):
        """Punto en el centro de masa del piso, unido al diafragma D1."""
        m = self.m
        clave = (piso, round(f["x"], 3), round(f["y"], 3), round(f["z"], 3))
        viejo = self.puntos_cm.get(piso)
        if viejo and viejo[0] == clave:
            return viejo[1]
        if viejo:                                    # el centro de masa cambió
            try:
                m.PointObj.DeleteLoadForce(viejo[1], "SEX")
                m.PointObj.DeleteLoadForce(viejo[1], "SEY")
            except Exception:
                pass
        r = m.PointObj.AddCartesian(f["x"], f["y"], f["z"], "", "CM%d" % piso, "Global")
        nom = _nombre(r) or "CM%d" % piso
        try:
            m.PointObj.SetDiaphragm(nom, 3, "D1")
        except Exception as e:
            self.log("  ⚠ diafragma en CM%d: %s" % (piso, e))
        try:                                         # estabilidad fuera del plano
            m.PointObj.SetRestraint(nom, [False, False, True, True, True, False])
        except Exception:
            pass
        self.puntos_cm[piso] = (clave, nom)
        return nom

    def definir_espectros(self, mod):
        """Funciones E030_X / E030_Y. Primero la API; si no existe, por tabla editable."""
        datos = {d: espectro_e030(mod, d) for d in ("X", "Y")}
        pendientes = []
        for d, (T, Sa) in datos.items():
            try:
                if _ret(self.m.Func.FuncRS.SetUser("E030_" + d, len(T), T, Sa, 0.05)) == 0:
                    continue
            except Exception:
                pass
            pendientes.append(d)
        if not pendientes:
            return
        try:
            filas = []
            for d in pendientes:
                T, Sa = datos[d]
                for t, v in zip(T, Sa):
                    filas.append({"name": "E030_" + d, "period": t, "value": v, "damp": 0.05})
            self._editar_tabla("Functions - Response Spectrum - User Defined", filas,
                               ("E030_%s" % d for d in pendientes))
            self.log("  Espectros E030 definidos por tabla")
        except Exception as e:
            self.log("  ⚠ espectros E.030 no definidos: %s" % e)

    def _editar_tabla(self, clave, filas, reemplazar=()):
        """Agrega filas a una tabla editable de ETABS (por nombre de campo aproximado)."""
        db = self.m.DatabaseTables
        reemplazar = set(reemplazar)
        r = db.GetAllFieldsInTable(clave, 0, 0, [], [], [], [], [])
        ver, claves, nombres = r[0], list(r[2]), list(r[3])
        if not claves:
            raise ErrorETABS("la tabla '%s' no existe en esta versión" % clave)
        # filas existentes (se conservan, salvo las que se reemplazan)
        actuales, ncampos = [], claves
        try:
            g = db.GetTableForEditingArray(clave, "", 0, [], 0, [])
            if _ret(g) == 0 and g[2]:
                ncampos, n, dat = list(g[1]), int(g[2]), list(g[3])
                nc = len(ncampos)
                for i in range(n):
                    fila = dict(zip(ncampos, dat[i * nc:(i + 1) * nc]))
                    if str(fila.get(ncampos[0], "")) not in reemplazar:
                        actuales.append(fila)
        except Exception:
            pass
        campos = list(ncampos) if actuales else claves
        etiqueta = {k: (k + " " + (nombres[i] if i < len(nombres) else "")).lower()
                    for i, k in enumerate(claves)}

        def valor(campo, fila):
            et = etiqueta.get(campo, campo.lower())
            for pal, v in fila.items():
                if pal in et.replace(" ", ""):
                    return "%g" % v if isinstance(v, float) else str(v)
            return ""
        datos = []
        for f in actuales:
            datos += [str(f.get(c, "")) for c in campos]
        for f in filas:
            datos += [valor(c, f) for c in campos]
        n = len(actuales) + len(filas)
        self._chk(db.SetTableForEditingArray(clave, ver, campos, n, datos), "tabla " + clave)
        res = db.ApplyEditedTables(True, 0, 0, 0, 0, "")
        if _ret(res) != 0 or (len(res) > 2 and res[0]):
            log = next((x for x in res if isinstance(x, str) and x.strip()), "")
            raise ErrorETABS("ETABS rechazó la tabla '%s': %s" % (clave, log[:300]))

    def _caso_espectral(self, nom, u, func, escala):
        rs = self.m.LoadCases.ResponseSpectrum
        try:
            rs.SetCase(nom)
            self._chk(rs.SetLoads(nom, 1, [u], [func], [G * escala], ["Global"], [0.0]),
                      "caso " + nom)
            rs.SetModalCase(nom, "Modal")
            try:
                rs.SetEccentricity(nom, 0.05)
            except Exception:
                pass
            try:
                rs.SetDampConstant(nom, 0.05)
            except Exception:
                pass
        except Exception as e:
            self.log("  ⚠ caso %s: %s" % (nom, e))

    def _combo(self, nom, tipo, items, tipo_caso=0):
        m = self.m
        try:
            m.RespCombo.Delete(nom)
        except Exception:
            pass
        if not self._chk(m.RespCombo.Add(nom, tipo), "combinación " + nom):
            return
        for caso, sf in items:
            try:
                m.RespCombo.SetCaseList(nom, tipo_caso, caso, sf)
            except Exception as e:
                self.log("  ⚠ %s ← %s: %s" % (nom, caso, e))

    # -- análisis: periodos, escalado del cortante dinámico y derivas ---------
    def _sel(self, caso):
        st = self.m.Results.Setup
        st.DeselectAllCasesAndCombosForOutput()
        st.SetCaseSelectedForOutput(caso)

    def _cortante(self, caso, d):
        self._sel(caso)
        r = self.m.Results.BaseReact(0, [], [], [], [], [], [], [], [], [], 0.0, 0.0, 0.0)
        F = r[4] if d == "X" else r[5]
        return max((abs(v) for v in F), default=0.0)

    def _modal(self):
        self._sel("Modal")
        r = self.m.Results.ModalParticipatingMassRatios(
            0, [], [], [], [], [], [], [], [], [], [], [], [], [], [], [], [])
        per, ux, uy, sux, suy = r[4], r[5], r[6], r[8], r[9]
        if not per:
            raise ErrorETABS("No hay resultados modales")
        ix = max(range(len(per)), key=lambda i: ux[i])
        iy = max(range(len(per)), key=lambda i: uy[i])
        return {"X": per[ix], "Y": per[iy], "masaX": sux[-1], "masaY": suy[-1],
                "T1": per[0], "n": len(per)}

    def _deriva(self, caso, d):
        self._sel(caso)
        r = self.m.Results.StoryDrifts(0, [], [], [], [], [], [], [], [], [], [])
        pisos, dirs, der = r[1], r[5], r[6]
        mejor, piso = 0.0, "-"
        for st, di, v in zip(pisos, dirs, der):
            if str(di).upper().startswith(d) and abs(v) > mejor:
                mejor, piso = abs(v), st
        return mejor, piso

    def _correr(self):
        self.log("  Ejecutando análisis en ETABS…")
        if not self._chk(self.m.Analyze.RunAnalysis(), "RunAnalysis"):
            raise ErrorETABS("ETABS no pudo ejecutar el análisis (revisa advertencias en ETABS)")

    def _desbloquear(self):
        try:
            self.m.SetModelIsLocked(False)
        except Exception:
            pass

    def guardar_si_hace_falta(self, carpeta):
        """Guarda el modelo (ETABS necesita un .EDB guardado para analizar)."""
        import os, time
        ruta = self.ruta_fija or getattr(self, "ruta_edb", None)
        if not ruta:
            os.makedirs(carpeta, exist_ok=True)
            nombre = "Modelo.EDB" if self.sobreescribir else \
                "Modelo_%s.EDB" % time.strftime("%Y%m%d_%H%M%S")
            ruta = os.path.join(carpeta, nombre)
        else:
            os.makedirs(os.path.dirname(os.path.abspath(ruta)), exist_ok=True)
        self.log("  Guardando modelo en %s…" % ruta)
        r = self.m.File.Save(ruta)
        if _ret(r) != 0:
            raise ErrorETABS("ETABS no pudo guardar el modelo en %s" % ruta)
        self.ruta_edb = ruta
        return ruta

    # -- tablas de ETABS --------------------------------------------------------
    def _tabla(self, clave, casos):
        db = self.m.DatabaseTables
        for args in ((list(casos),), (len(casos), list(casos))):
            try:
                if _ret(db.SetLoadCasesSelectedForDisplay(*args)) == 0:
                    break
            except Exception:
                pass
        r = db.GetTableForDisplayArray(clave, [], "", 0, [], 0, [])
        campos, n, datos = list(r[-4]), int(r[-3]), list(r[-2])
        nc = len(campos)
        return [dict(zip(campos, datos[i * nc:(i + 1) * nc])) for i in range(n)]

    @staticmethod
    def _campo(fila, *palabras, excluir=()):
        for k, v in fila.items():
            kl = k.lower().replace(" ", "")
            if all(w in kl for w in palabras) and not any(e in kl for e in excluir):
                return v
        return None

    @staticmethod
    def _f(v):
        try:
            return float(v)
        except (TypeError, ValueError):
            return None

    def _por_piso(self, filas, caso, *palabras, direccion=None, excluir=()):
        """{n° piso: valor} de una tabla filtrada por caso (y dirección)."""
        out = {}
        for fl in filas:
            if caso and str(self._campo(fl, "case") or "").upper() != caso:
                continue
            if direccion and str(self._campo(fl, "direction") or direccion).upper()[:1] != direccion:
                continue
            piso = _num_piso(self._campo(fl, "story") or "")
            v = self._f(self._campo(fl, *palabras, excluir=excluir))
            if piso and v is not None:
                out[piso] = max(out.get(piso, 0.0), abs(v))
        return out

    def irregularidades(self, mod, deriva_max_inel):
        """Irregularidades E.030 a partir del modelo y de las tablas de ETABS."""
        items = list(irregularidades_geometricas(mod))
        notas = []
        n = mod.n_pisos

        # Rigidez – piso blando (Tabla 8)
        try:
            filas = self._tabla("Story Stiffness", ["SEX", "SEY"])
            for d in ("X", "Y"):
                K = self._por_piso(filas, "SE" + d, "stiff", d.lower())
                peor = None
                for p in range(1, n):
                    if p not in K or p + 1 not in K:
                        continue
                    sup = [K[q] for q in range(p + 1, min(p + 4, n + 1)) if q in K]
                    r1 = K[p] / K[p + 1]
                    r3 = K[p] / (sum(sup) / len(sup)) if len(sup) == 3 else 9
                    if r1 < 0.6 or r3 < 0.7:
                        peor = ("Rigidez – piso blando extremo", 0.50, p, r1, r3)
                        break
                    if (r1 < 0.7 or r3 < 0.8) and not peor:
                        peor = ("Rigidez – piso blando", 0.75, p, r1, r3)
                if peor:
                    items.append(("Ia", peor[0], peor[1],
                                  "Dir. %s, piso %d: K/Ksup = %.2f, K/Kprom3 = %s"
                                  % (d, peor[2], peor[3], "%.2f" % peor[4] if peor[4] < 9 else "-")))
                if not K:
                    notas.append("Rigidez %s: la tabla Story Stiffness no devolvió datos" % d)
        except Exception as e:
            notas.append("Rigidez: no evaluada (%s)" % e)

        # Masa o peso (Tabla 8): > 1.5 del adyacente, sin azotea
        try:
            filas = self._tabla("Mass Summary by Story", [])
            M = self._por_piso(filas, None, "ux") or self._por_piso(filas, None, "mass")
            for p in range(1, n):                       # sin azotea
                for q in (p - 1, p + 1):
                    if 1 <= q < n and q in M and p in M and M[q] > 0 and M[p] / M[q] > 1.5:
                        items.append(("Ia", "Irregularidad de masa o peso", 0.90,
                                      "Piso %d: masa %.2f vs piso %d: %.2f (%.2f > 1.5)"
                                      % (p, M[p], q, M[q], M[p] / M[q])))
                        break
                else:
                    continue
                break
            if not M:
                notas.append("Masa: la tabla Mass Summary by Story no devolvió datos")
        except Exception as e:
            notas.append("Masa: no evaluada (%s)" % e)

        # Torsional (Tabla 9): Δmax/Δprom con sismo estático excéntrico
        try:
            aplica = deriva_max_inel > 0.5 * DERIVA_MAX_CONCRETO
            filas = self._tabla("Story Max Over Avg Drifts", ["SEX", "SEY"])
            for d in ("X", "Y"):
                R = self._por_piso(filas, "SE" + d, "ratio", direccion=d)
                if not R:
                    notas.append("Torsión %s: la tabla Story Max Over Avg Drifts no devolvió datos" % d)
                    continue
                p, rmax = max(R.items(), key=lambda kv: kv[1])
                if not aplica:
                    notas.append("Torsión %s: Δmax/Δprom = %.2f (no aplica: deriva < 50 %% de 0.007)"
                                 % (d, rmax))
                elif rmax > 1.5:
                    items.append(("Ip", "Torsional extrema", 0.60,
                                  "Dir. %s, piso %d: Δmax/Δprom = %.2f > 1.5" % (d, p, rmax)))
                elif rmax > 1.3:
                    items.append(("Ip", "Torsional", 0.75,
                                  "Dir. %s, piso %d: Δmax/Δprom = %.2f > 1.3" % (d, p, rmax)))
                else:
                    notas.append("Torsión %s: Δmax/Δprom = %.2f ≤ 1.3 ✔" % (d, rmax))
        except Exception as e:
            notas.append("Torsión: no evaluada (%s)" % e)

        notas.append("Resistencia (piso débil): no evaluada automáticamente; requiere la "
                     "resistencia de los elementos")
        Ia = min([f for t, _, f, _ in items if t == "Ia"], default=1.0)
        Ip = min([f for t, _, f, _ in items if t == "Ip"], default=1.0)
        extrema = any("extrem" in nom.lower() for _, nom, _, _ in items)
        return {"items": items, "notas": notas, "Ia": Ia, "Ip": Ip, "extrema": extrema,
                "aviso": restricciones_tabla10(mod, extrema, bool(items))}

    # -- ciclo de análisis -------------------------------------------------------
    def _derivas_por_piso(self, caso, d):
        self._sel(caso)
        r = self.m.Results.StoryDrifts(0, [], [], [], [], [], [], [], [], [], [])
        out = {}
        for st, di, v in zip(r[1], r[5], r[6]):
            if str(di).upper().startswith(d):
                k = _num_piso(st)
                out[k] = max(out.get(k, 0.0), abs(v))
        return out

    def _ciclo(self, mod, etiqueta=""):
        self.log("Analizando%s (1/3)…" % etiqueta)
        self._correr()
        md = self._modal()
        p = parametros_e030(mod, md["X"], md["Y"])
        self._desbloquear()
        self.actualizar_estatico(p, mod)
        self.log("Analizando%s (2/3) con periodos modales…" % etiqueta)
        self._correr()
        pct = 0.90 if mod.sismo.get("irregular") else 0.80             # Art. 29.4
        filas = {}
        for d in ("X", "Y"):
            ve = self._cortante("SE" + d, d)
            vd = self._cortante("SD" + d, d) / max(self.escala[d], 1e-9)
            f = max(1.0, pct * ve / vd) if vd > 0 else 1.0
            self.escala[d] = f
            filas[d] = (ve, vd, f)
        self._desbloquear()
        for d, u in (("X", "U1"), ("Y", "U2")):
            self._caso_espectral("SD" + d, u, "E030_" + d, self.escala[d])
        self.log("Analizando%s (3/3) con sismo dinámico escalado…" % etiqueta)
        self._correr()
        fac = 0.85 if mod.sismo.get("irregular") else 0.75             # Art. 31.1
        derivas = {}
        for d in ("X", "Y"):
            el = self._derivas_por_piso("SD" + d, d)
            f = self.escala[d]
            derivas[d] = {k: (v / f, v / f * fac * p[d]["R"]) for k, v in el.items()}
        return {"p": p, "md": md, "filas": filas, "pct": pct, "fac": fac, "derivas": derivas}

    def analizar_e030(self, mod, carpeta, detectar=True):
        """Analiza, detecta irregularidades (itera Ia/Ip), escala el dinámico y revisa derivas."""
        rep = []
        ruta = self.guardar_si_hace_falta(carpeta)
        rep.append("Modelo guardado en: %s" % ruta)
        historial = []
        acumulado = {}                  # una irregularidad detectada se conserva
        for it in range(1, 4):
            res = self._ciclo(mod, "" if it == 1 else " · iteración %d" % it)
            dmax = max([v[1] for d in res["derivas"].values() for v in d.values()], default=0)
            irr = self.irregularidades(mod, dmax)
            for item in irr["items"]:
                acumulado.setdefault(item[1], item)
            irr["items"] = list(acumulado.values())
            irr["Ia"] = min([f for t, _, f, _ in irr["items"] if t == "Ia"], default=1.0)
            irr["Ip"] = min([f for t, _, f, _ in irr["items"] if t == "Ip"], default=1.0)
            irr["extrema"] = any("extrem" in x[1].lower() for x in irr["items"])
            irr["aviso"] = restricciones_tabla10(mod, irr["extrema"], bool(irr["items"]))
            tors = {x[3][5] for x in irr["items"] if x[1].startswith("Torsional")}
            irr["notas"] = [nt for nt in irr["notas"]
                            if not (nt.startswith("Torsión") and nt[8] in tors)]
            ia0, ip0 = float(mod.sismo["ia"]), float(mod.sismo["ip"])
            historial.append((it, ia0, ip0, irr["Ia"], irr["Ip"]))
            if not detectar or (abs(irr["Ia"] - ia0) < 1e-9 and abs(irr["Ip"] - ip0) < 1e-9):
                break
            self.log("  Irregularidades: Ia %.2f→%.2f, Ip %.2f→%.2f · se reanaliza con el nuevo R"
                     % (ia0, irr["Ia"], ip0, irr["Ip"]))
            mod.sismo["ia"], mod.sismo["ip"] = irr["Ia"], irr["Ip"]
            mod.sismo["irregular"] = irr["Ia"] < 1 or irr["Ip"] < 1
            self._desbloquear()
            self.definir_cargas_y_sismo(mod)
        p, md, filas, pct, fac = res["p"], res["md"], res["filas"], res["pct"], res["fac"]

        rep.append("")
        rep.append("Z=%.2f  U=%.2f  S=%.2f  TP=%.2f s  TL=%.2f s  ·  %d modos%s"
                   % (p["Z"], p["U"], p["S"], p["TP"], p["TL"], md["n"],
                      "  (valores manuales)" if p.get("manual") else ""))
        rep.append("Masa participativa acumulada: X = %.1f %%   Y = %.1f %%%s" % (
            md["masaX"] * 100, md["masaY"] * 100,
            "" if min(md["masaX"], md["masaY"]) >= 0.9 else "   ⚠ < 90 %: aumenta modos"))

        rep.append("")
        rep.append("══ IRREGULARIDADES (E.030 Tablas 8 y 9)")
        if irr["items"]:
            for t, nom, f, det in irr["items"]:
                rep.append("  ✖ %s = %.2f  %s" % (t, f, nom))
                rep.append("      %s" % det)
        else:
            rep.append("  ✔ No se detectaron irregularidades")
        for nt in irr["notas"]:
            rep.append("  · " + nt)
        rep.append("  Ia = %.2f   Ip = %.2f   →  estructura %s" % (
            irr["Ia"], irr["Ip"], "IRREGULAR" if irr["Ia"] < 1 or irr["Ip"] < 1 else "REGULAR"))
        if irr["aviso"]:
            rep.append("  " + irr["aviso"])
        if len(historial) > 1:
            rep.append("  Iteraciones: " + " → ".join(
                "(Ia %.2f, Ip %.2f)" % (h[1], h[2]) for h in historial)
                + " → (Ia %.2f, Ip %.2f)" % (historial[-1][3], historial[-1][4]))
        if not detectar and (irr["Ia"] != float(mod.sismo["ia"]) or irr["Ip"] != float(mod.sismo["ip"])):
            rep.append("  ⚠ Los Ia/Ip usados no coinciden con los detectados (detección automática apagada)")

        for d in ("X", "Y"):
            q = p[d]
            ve, vd, f = filas[d]
            rep.append("")
            rep.append("══ DIRECCIÓN %s  (%s, R0 = %g, R = %g)" % (d, q["sistema"], q["R0"], q["R"]))
            rep.append("  T = %.3f s   C = %.3f   k = %.2f   ZUCS/R = %.4f"
                       % (q["T"], q["C"], q["k"], q["coef"]))
            rep.append("  V estático = %.2f t   V dinámico = %.2f t   (%.0f %%)"
                       % (ve, vd, 100 * vd / ve if ve else 0))
            rep.append("  Factor de escala dinámico = %.3f  (mínimo %d %% del estático)"
                       % (f, pct * 100))
            rep.append("  Derivas SD%s (sin escalar, inelástica = elástica × %.2f·R):" % (d, fac))
            rep.append("    Piso   Elástica   Inelástica   Límite 0.007")
            for k in sorted(res["derivas"][d], reverse=True):
                el, ine = res["derivas"][d][k]
                rep.append("    %4d   %.5f    %.5f      %s"
                           % (k, el, ine, "✔" if ine <= DERIVA_MAX_CONCRETO else "✖ NO CUMPLE"))
        for linea in rep:
            self.log(linea)
        return rep

    # -- elementos ------------------------------------------------------------
    def _editable(self):
        """Tras un análisis ETABS bloquea el modelo: se desbloquea antes de editar."""
        try:
            if self.m.GetModelIsLocked():
                self.m.SetModelIsLocked(False)
                self.log("  Modelo desbloqueado para editar (habrá que volver a analizar)")
        except Exception:
            pass

    def _frame(self, tipo, key, coords, sec):
        k = (tipo, key)
        m = self.m
        self._editable()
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
        self._editable()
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
            techo = key[0] == mod.n_pisos and mod.n_pisos > 1
            cm = mod.sismo.get("cm_techo", d["cm"]) if techo else d["cm"]
            cv = mod.sismo.get("cv_techo", d["cv"]) if techo else d["cv"]
            try:
                m.AreaObj.SetLoadUniform(nom, "CM", cm / 1000.0, 10, True, "Global")
                m.AreaObj.SetLoadUniform(nom, "CVT" if techo else "CV", cv / 1000.0,
                                         10, True, "Global")
            except Exception:
                pass

    def quitar(self, tipo, key):
        nom = self.nombres.pop((tipo, key), None)
        if not nom:
            return
        self._editable()
        obj = self.m.AreaObj if tipo == "L" else self.m.FrameObj
        self._chk(obj.Delete(nom, 0), "borrar elemento")
