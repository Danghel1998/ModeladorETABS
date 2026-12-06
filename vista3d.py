"""Vista 3D con volúmenes (columnas y vigas con su b×h, losas con espesor).

Módulo sin dependencias de Tk: `escena()` devuelve una lista de polígonos ya
ordenados de atrás hacia adelante y sombreados; la interfaz solo los pinta.
Así también se puede probar fuera de Windows.
"""
import math

# color base por tipo de elemento
BASE = {"C": (126, 156, 204), "V": (214, 176, 108), "L": (196, 203, 214)}
FONDO_SUELO = (23, 28, 36)
SOMBRA_SUELO = (11, 14, 19)
# dirección HACIA la luz (mundo: X derecha, Y profundo, Z arriba)
_L = (-0.45, -0.55, 0.70)
_n = math.sqrt(sum(c * c for c in _L))
LUZ = tuple(c / _n for c in _L)
AMBIENTE, DIFUSA = 0.74, 0.30
CONTORNO = 0.52     # el trazo de las aristas = color de la cara × esto


def _hex(rgb):
    return "#%02x%02x%02x" % tuple(max(0, min(255, int(round(v)))) for v in rgb)


def _mezcla(rgb, k, hacia=(255, 255, 255)):
    return tuple(a + (b - a) * k for a, b in zip(rgb, hacia))


def _caja(cx, cy, cz, u, v, w, lu, lv, lw):
    """Caja orientada: centro, ejes unitarios u,v,w y dimensiones completas.
    Devuelve 6 caras (normal, [4 vértices])."""
    def p(su, sv, sw):
        return (cx + u[0] * su * lu / 2 + v[0] * sv * lv / 2 + w[0] * sw * lw / 2,
                cy + u[1] * su * lu / 2 + v[1] * sv * lv / 2 + w[1] * sw * lw / 2,
                cz + u[2] * su * lu / 2 + v[2] * sv * lv / 2 + w[2] * sw * lw / 2)
    caras = []
    for eje, (a, b) in ((0, (1, 2)), (1, (0, 2)), (2, (0, 1))):
        nor = (u, v, w)[eje]
        for s in (1, -1):
            pts = []
            # normal de la cara vecina de cada arista (arista k = pts[k]→pts[k+1])
            vec = []
            for (ea, sg_) in ((b, -1), (a, 1), (b, 1), (a, -1)):
                nv = (u, v, w)[ea]
                vec.append(tuple(sg_ * c for c in nv))
            for sa, sb in ((-1, -1), (1, -1), (1, 1), (-1, 1)):
                s3 = [0, 0, 0]
                s3[eje], s3[a], s3[b] = s, sa, sb
                pts.append(p(*s3))
            caras.append((tuple(s * c for c in nor), pts, vec))
    return caras


def _trozos(longitud, maximo):
    n = max(1, int(math.ceil(longitud / maximo - 1e-9)))
    return n, longitud / n


def escena(m, yaw, pitch, zoom, W, H, piso_activo=None, losas_transparentes=False):
    """Devuelve (ops, proyectar). ops = [(tipo, datos...)] en orden de pintado:
       ("poly", [x1,y1,...], relleno, contorno, stipple)
       ("line", x1, y1, x2, y2, color, dash)"""
    cx0, cy0, cz0 = m.ejes_x[-1] / 2, m.ejes_y[-1] / 2, m.elev(m.n_pisos) / 2
    cy_, sy_ = math.cos(yaw), math.sin(yaw)
    cp, sp = math.cos(pitch), math.sin(pitch)
    diag = math.sqrt(m.ejes_x[-1] ** 2 + m.ejes_y[-1] ** 2 + m.elev(m.n_pisos) ** 2) or 1
    esc = 0.85 * min(W, H) / diag * zoom
    # gradiente de profundidad en mundo: crece alejándose del observador
    g = (sy_ * cp, cy_ * cp, -sp)

    def pr(x, y, z):
        x, y, z = x - cx0, y - cy0, z - cz0
        X1 = x * cy_ - y * sy_
        Y1 = x * sy_ + y * cy_
        return W / 2 + esc * X1, H / 2 - esc * (z * cp + Y1 * sp), Y1 * cp - z * sp

    ops = []
    # ---- suelo y sombras
    alto_total = m.elev(m.n_pisos)
    ex0, ex1 = m.ejes_x[0] - 2.0, m.ejes_x[-1] + 2.0 + max(0.0, -LUZ[0]) / LUZ[2] * alto_total
    ey0, ey1 = m.ejes_y[0] - 2.0, m.ejes_y[-1] + 2.0 + max(0.0, -LUZ[1]) / LUZ[2] * alto_total
    suelo = [pr(ex0, ey0, 0), pr(ex1, ey0, 0), pr(ex1, ey1, 0), pr(ex0, ey1, 0)]
    if abs(sp) > 0.02:     # de canto el suelo no se ve
        ops.append(("poly", [v for q in suelo for v in q[:2]], _hex(FONDO_SUELO), "#2a313c", ""))
        k = 1.0 / LUZ[2]

        def al_suelo(x, y, z):
            return pr(x - LUZ[0] * z * k, y - LUZ[1] * z * k, 0)
        sombras = {}
        for (p, i, j) in m.losas:
            X, Y, Z = m.coords_losa((p, i, j))
            sombras[(p, i, j)] = [al_suelo(a, b, z) for a, b, z in zip(X, Y, Z)]
        for pts in sombras.values():
            ops.append(("poly", [v for q in pts for v in q[:2]], _hex(SOMBRA_SUELO),
                        _hex(SOMBRA_SUELO), ""))
        for x in m.ejes_x:
            a, b = pr(x, m.ejes_y[0], 0), pr(x, m.ejes_y[-1], 0)
            ops.append(("line", a[0], a[1], b[0], b[1], "#3b4452", (3, 3)))
        for y in m.ejes_y:
            a, b = pr(m.ejes_x[0], y, 0), pr(m.ejes_x[-1], y, 0)
            ops.append(("line", a[0], a[1], b[0], b[1], "#3b4452", (3, 3)))

    # ---- cuerpos
    caras = []   # (profundidad, relleno, contorno, stipple, puntos)

    def agregar(cajas, tipo, resaltado, sesgo=0.0, stipple="", techo="normal", sin_extremos=None, ocultas=(), internos=()):
        base = BASE[tipo]
        if resaltado:
            base = _mezcla(base, 0.22)
        for nor, pts, vec in cajas:
            if sum(a * b for a, b in zip(nor, g)) >= -1e-9:     # cara de espaldas
                continue
            sb = sesgo
            if any(sum(a * b for a, b in zip(nor, o)) > 0.9 for o in ocultas):
                continue                                        # cara tapada por la losa
            if sin_extremos is not None and abs(sum(a * b for a, b in zip(nor, sin_extremos))) > 0.9:
                continue                                        # tapas de viga: quedan dentro de columnas
            if nor[2] > 0.5:                                    # cara superior
                if techo == "omitir":
                    continue
                if techo == "encima":
                    sb = -1e3                                   # se pinta al final
            luz = max(0.0, sum(a * b for a, b in zip(nor, LUZ)))
            col = tuple(c * (AMBIENTE + DIFUSA * luz) for c in base)
            pp = [pr(*q) for q in pts]
            prof = sum(q[2] for q in pp) / 4 + sb
            hexc = _hex(col)
            trazo = _hex(tuple(c * CONTORNO for c in col))
            aristas = []
            for k in range(4):
                if any(sum(x * y for x, y in zip(vec[k], o)) > 0.9 for o in internos):
                    continue                                    # arista interna de un trozo
                q1, q2 = pp[k], pp[(k + 1) % 4]
                aristas.append((q1[0], q1[1], q2[0], q2[1]))
            caras.append((prof, hexc, hexc, stipple, [v for q in pp for v in q[:2]],
                          trazo, aristas))

    ux, uy, uz = (1, 0, 0), (0, 1, 0), (0, 0, 1)

    def hay_losa(p, x, y):
        for (pp, i, j) in m.losas:
            if pp == p and m.ejes_x[i] - 1e-6 <= x <= m.ejes_x[i + 1] + 1e-6 \
                    and m.ejes_y[j] - 1e-6 <= y <= m.ejes_y[j + 1] + 1e-6:
                return True
        return False
    desde_arriba = pitch > 0.12
    for k, sec in m.losas.items():
        p, i, j = k
        e = m.sec_losa.get(sec, {}).get("e", 0.20)
        xa, xb = m.ejes_x[i], m.ejes_x[i + 1]
        ya, yb = m.ejes_y[j], m.ejes_y[j + 1]
        z = m.elev(p)
        nx, dx = _trozos(xb - xa, 1e9)
        ny, dy = _trozos(yb - ya, 1e9)
        for a in range(nx):
            for b in range(ny):
                inte = ([(-1, 0, 0)] if a > 0 else []) + ([(1, 0, 0)] if a < nx - 1 else []) + \
                       ([(0, -1, 0)] if b > 0 else []) + ([(0, 1, 0)] if b < ny - 1 else [])
                agregar(_caja(xa + dx * (a + .5), ya + dy * (b + .5), z - e / 2,
                              ux, uy, uz, dx, dy, e),
                        "L", p == piso_activo, stipple="gray50" if losas_transparentes else "",
                        internos=inte)
    for k, sec in m.vigas.items():
        p, n1, n2 = k
        d = m.sec_frame.get(sec, {"b": 0.25, "h": 0.5})
        e = max((m.sec_losa.get(s2, {}).get("e", 0.20)
                 for kk, s2 in m.losas.items() if kk[0] == p), default=0.0)
        (x1, y1), (x2, y2) = m.xy(n1), m.xy(n2)
        L = math.hypot(x2 - x1, y2 - y1)
        if L < 1e-6:
            continue
        u = ((x2 - x1) / L, (y2 - y1) / L, 0)
        v = (-u[1], u[0], 0)
        z = m.elev(p)
        alto = max(d["h"] - e, 0.05)          # la parte que cuelga bajo la losa
        n, dl = _trozos(L, 2.0)
        for a in range(n):
            t = (a + .5) * dl
            mx, my = x1 + u[0] * t, y1 + u[1] * t
            ocultas = []
            if desde_arriba:
                for sg in (1, -1):
                    off = d["b"] / 2 + 0.3
                    if hay_losa(p, mx + sg * v[0] * off, my + sg * v[1] * off):
                        ocultas.append((sg * v[0], sg * v[1], 0))
            agregar(_caja(mx, my, z - e - alto / 2, u, v, uz, dl, d["b"], alto),
                    "V", p == piso_activo, techo="omitir" if e > 0 else "normal",
                    sin_extremos=u, ocultas=ocultas,
                    internos=([tuple(-c for c in u)] if a > 0 else []) + ([u] if a < n - 1 else []))
    for k, sec in m.columnas.items():
        p, i, j = k
        d = m.sec_frame.get(sec, {"b": 0.4, "h": 0.4})
        x, y = m.xy((i, j))
        z0, z1 = m.elev(p - 1), m.elev(p)
        n, dz = _trozos(z1 - z0, 1.5)
        for a in range(n):
            agregar(_caja(x, y, z0 + dz * (a + .5), ux, uy, uz, d["b"], d["h"], dz),
                    "C", p == piso_activo,
                    techo=("omitir" if (a < n - 1 or (p + 1, i, j) in m.columnas) else "encima"),
                    internos=([(0, 0, -1)] if a > 0 else []) + ([(0, 0, 1)] if a < n - 1 else []))

    caras.sort(key=lambda q: -q[0])          # lo más lejano primero
    for _, relleno, contorno, stip, pts, trazo, aristas in caras:
        ops.append(("poly", pts, relleno, contorno, stip))
        for x1_, y1_, x2_, y2_ in aristas:
            ops.append(("line", x1_, y1_, x2_, y2_, trazo, None))
    return ops, pr


# ======================================================================
# Estilo transparente (como la vista 3D de EstructuraPro): cuerpos casi
# transparentes con aristas que se notan. Necesita Pillow; sin él la
# interfaz usa `escena()` (sólido).
# ======================================================================
try:
    from PIL import Image, ImageDraw
    HAY_PIL = True
except Exception:          # pragma: no cover
    HAY_PIL = False

ARISTA = {"C": (86, 148, 255), "V": (255, 170, 48), "L": (150, 170, 200)}
BASE_T = {"C": (96, 150, 255), "V": (255, 176, 64), "L": (170, 185, 210)}
ALFA = {"C": 0.30, "V": 0.30, "L": 0.10}


def imagen_transparente(m, yaw, pitch, zoom, W, H, piso_activo=None, ver_losas=True,
                        fondo=(31, 36, 44), ss=2):
    """Devuelve (imagen RGB de W×H, función de proyección a pantalla)."""
    cx0, cy0, cz0 = m.ejes_x[-1] / 2, m.ejes_y[-1] / 2, m.elev(m.n_pisos) / 2
    cy_, sy_ = math.cos(yaw), math.sin(yaw)
    cp, sp = math.cos(pitch), math.sin(pitch)
    diag = math.sqrt(m.ejes_x[-1] ** 2 + m.ejes_y[-1] ** 2 + m.elev(m.n_pisos) ** 2) or 1
    esc = 0.85 * min(W, H) / diag * zoom

    def prof3(x, y, z):
        x, y, z = x - cx0, y - cy0, z - cz0
        X1 = x * cy_ - y * sy_
        Y1 = x * sy_ + y * cy_
        return W / 2 + esc * X1, H / 2 - esc * (z * cp + Y1 * sp), Y1 * cp - z * sp

    im = Image.new("RGB", (W * ss, H * ss), fondo)
    d = ImageDraw.Draw(im, "RGBA")

    def S(q):
        return (q[0] * ss, q[1] * ss)

    for x in m.ejes_x:
        a, b = prof3(x, m.ejes_y[0] - 1.5, 0), prof3(x, m.ejes_y[-1] + 1.5, 0)
        d.line([S(a), S(b)], fill=(150, 160, 175, 90), width=ss)
    for y in m.ejes_y:
        a, b = prof3(m.ejes_x[0] - 1.5, y, 0), prof3(m.ejes_x[-1] + 1.5, y, 0)
        d.line([S(a), S(b)], fill=(150, 160, 175, 90), width=ss)

    cuerpos = []   # (profundidad, caras[(prof, pts, sombra)], aristas, tipo, activo)

    def cuerpo(cx, cy, cz, u, v, w, lu, lv, lw, tipo, activo):
        caras_, prs = [], []
        for nor, pts, _vec in _caja(cx, cy, cz, u, v, w, lu, lv, lw):
            pp = [prof3(*q) for q in pts]
            luz = max(0.0, sum(a * b for a, b in zip(nor, LUZ)))
            caras_.append((sum(q[2] for q in pp) / 4, [S(q) for q in pp], 0.80 + 0.35 * luz))
            prs += [q[2] for q in pp]
        pos = {}
        for sa in (-1, 1):
            for sb in (-1, 1):
                for sc in (-1, 1):
                    pos[(sa, sb, sc)] = prof3(
                        cx + u[0] * sa * lu / 2 + v[0] * sb * lv / 2 + w[0] * sc * lw / 2,
                        cy + u[1] * sa * lu / 2 + v[1] * sb * lv / 2 + w[1] * sc * lw / 2,
                        cz + u[2] * sa * lu / 2 + v[2] * sb * lv / 2 + w[2] * sc * lw / 2)
        aristas = []
        for k in pos:
            for eje in range(3):
                if k[eje] == -1:
                    k2 = list(k)
                    k2[eje] = 1
                    aristas.append((pos[k], pos[tuple(k2)]))
        cuerpos.append((sum(prs) / len(prs), caras_, aristas, tipo, activo))

    ux, uy, uz = (1, 0, 0), (0, 1, 0), (0, 0, 1)
    if ver_losas:
        for (p, i, j), sec in m.losas.items():
            e = m.sec_losa.get(sec, {}).get("e", 0.20)
            xa, xb = m.ejes_x[i], m.ejes_x[i + 1]
            ya, yb = m.ejes_y[j], m.ejes_y[j + 1]
            cuerpo((xa + xb) / 2, (ya + yb) / 2, m.elev(p) - e / 2, ux, uy, uz,
                   xb - xa, yb - ya, e, "L", p == piso_activo)
    for (p, n1, n2), sec in m.vigas.items():
        dd = m.sec_frame.get(sec, {"b": 0.25, "h": 0.5})
        (x1, y1), (x2, y2) = m.xy(n1), m.xy(n2)
        L = math.hypot(x2 - x1, y2 - y1)
        if L < 1e-6:
            continue
        u = ((x2 - x1) / L, (y2 - y1) / L, 0)
        v = (-u[1], u[0], 0)
        cuerpo((x1 + x2) / 2, (y1 + y2) / 2, m.elev(p) - dd["h"] / 2, u, v, uz, L, dd["b"],
               dd["h"], "V", p == piso_activo)
    for (p, i, j), sec in m.columnas.items():
        dd = m.sec_frame.get(sec, {"b": 0.4, "h": 0.4})
        x, y = m.xy((i, j))
        z0, z1 = m.elev(p - 1), m.elev(p)
        cuerpo(x, y, (z0 + z1) / 2, ux, uy, uz, dd["b"], dd["h"], z1 - z0, "C", p == piso_activo)

    pmin = min((c[0] for c in cuerpos), default=0.0)
    pmax = max((c[0] for c in cuerpos), default=1.0)
    rango = (pmax - pmin) or 1.0
    todas = []
    for _prof, caras_, _ar, tipo, activo in cuerpos:
        for cp_, pts, sombra in caras_:
            todas.append((cp_, pts, sombra, tipo, activo))
    todas.sort(key=lambda q: -q[0])
    for _, pts, sombra, tipo, activo in todas:
        col = tuple(min(255, int(c * sombra)) for c in BASE_T[tipo])
        a = min(ALFA[tipo] * (1.45 if activo else 1.0), 0.9)
        d.polygon(pts, fill=col + (int(255 * a),))
    lin = []
    for prof, _c, aristas, tipo, activo in cuerpos:
        cerca = 1.0 - (prof - pmin) / rango            # 1 = cerca, 0 = lejos
        alfa = 0.30 + 0.38 * cerca
        if activo:
            alfa = min(1.0, alfa + 0.15)
        col = ARISTA[tipo] + (int(255 * alfa),)
        for a_, b_ in aristas:
            lin.append((prof, S(a_), S(b_), col))
    lin.sort(key=lambda q: -q[0])
    for _, a_, b_, col in lin:
        d.line([a_, b_], fill=col, width=max(1, ss))
    if ss > 1:
        im = im.resize((W, H), Image.LANCZOS)
    return im, prof3


# ======================================================================
# Estilo ETABS: fondo blanco, terreno con grilla celeste, perspectiva,
# elementos azul-grisáceos, losas grises, apoyos y ejes en la base.
# ======================================================================
def imagen_etabs(m, yaw, pitch, zoom, W, H, piso_activo=None, ver_losas=True, ss=2):
    """Devuelve (imagen RGB, función de proyección (x,y,z)->(sx,sy,prof))."""
    cx0, cy0, cz0 = m.ejes_x[-1] / 2, m.ejes_y[-1] / 2, m.elev(m.n_pisos) / 2
    cy_, sy_ = math.cos(yaw), math.sin(yaw)
    cp, sp = math.cos(pitch), math.sin(pitch)
    diag = math.sqrt(m.ejes_x[-1] ** 2 + m.ejes_y[-1] ** 2 + m.elev(m.n_pisos) ** 2) or 1
    esc = 0.80 * min(W, H) / diag * zoom
    dcam = diag * 2.4

    def cam(x, y, z):
        x, y, z = x - cx0, y - cy0, z - cz0
        X1 = x * cy_ - y * sy_
        Y1 = x * sy_ + y * cy_
        return X1, z * cp + Y1 * sp, Y1 * cp - z * sp      # derecha, arriba, profundidad

    def pr(x, y, z):
        X1, U, D = cam(x, y, z)
        f = dcam / max(dcam + D, 1e-3)
        return W / 2 + esc * X1 * f, H / 2 - esc * U * f, D

    im = Image.new("RGB", (W * ss, H * ss), (255, 255, 255))
    d = ImageDraw.Draw(im, "RGBA")

    def S(q):
        return (q[0] * ss, q[1] * ss)

    def linea3(a, b, col, ancho=1):
        """Segmento 3D recortado contra el plano de la cámara."""
        A, B = cam(*a), cam(*b)
        lim = 0.15 * dcam - dcam                         # D mínimo visible
        if A[2] < lim and B[2] < lim:
            return
        if A[2] < lim or B[2] < lim:
            t = (lim - A[2]) / (B[2] - A[2])
            P = tuple(a[i] + (b[i] - a[i]) * t for i in range(3))
            a, b = (P, b) if A[2] < lim else (a, P)
        d.line([S(pr(*a)), S(pr(*b))], fill=col, width=max(1, int(ancho * ss)))

    # ---- terreno: grilla celeste
    paso = 1.0 if diag < 40 else (2.0 if diag < 90 else 5.0)
    R = diag * 1.6
    gx0, gx1 = cx0 - R, cx0 + R
    gy0, gy1 = cy0 - R, cy0 + R
    n = int(2 * R / paso)
    for k in range(n + 1):
        t = gx0 + k * paso
        linea3((t, gy0, 0), (t, gy1, 0), (140, 195, 240, 150))
        t = gy0 + k * paso
        linea3((gx0, t, 0), (gx1, t, 0), (140, 195, 240, 150))

    # ---- apoyos empotrados bajo las columnas de planta baja
    for (p, i, j) in m.columnas:
        if p != 1:
            continue
        x, y = m.xy((i, j))
        s_ = 0.30
        esq = [(x - s_, y - s_, -0.55), (x + s_, y - s_, -0.55), (x + s_, y + s_, -0.55), (x - s_, y + s_, -0.55)]
        for q in esq:
            linea3((x, y, 0), q, (90, 90, 100, 230))
        for k in range(4):
            linea3(esq[k], esq[(k + 1) % 4], (90, 90, 100, 230))

    # ---- cuerpos
    cuerpos = []

    def cuerpo(cx, cy, cz, u, v, w, lu, lv, lw, tipo, activo):
        caras_ = []
        for nor, pts, _vec in _caja(cx, cy, cz, u, v, w, lu, lv, lw):
            pp = [pr(*q) for q in pts]
            luz = max(0.0, sum(a * b for a, b in zip(nor, LUZ)))
            caras_.append((sum(q[2] for q in pp) / 4, [S(q) for q in pp], 0.82 + 0.30 * luz))
        pos = {}
        for sa in (-1, 1):
            for sb in (-1, 1):
                for sc in (-1, 1):
                    pos[(sa, sb, sc)] = S(pr(
                        cx + u[0] * sa * lu / 2 + v[0] * sb * lv / 2 + w[0] * sc * lw / 2,
                        cy + u[1] * sa * lu / 2 + v[1] * sb * lv / 2 + w[1] * sc * lw / 2,
                        cz + u[2] * sa * lu / 2 + v[2] * sb * lv / 2 + w[2] * sc * lw / 2))
        ar = []
        for k in pos:
            for eje in range(3):
                if k[eje] == -1:
                    k2 = list(k)
                    k2[eje] = 1
                    ar.append((pos[k], pos[tuple(k2)]))
        cuerpos.append((cam(cx, cy, cz)[2], caras_, ar, tipo, activo))

    ux, uy, uz = (1, 0, 0), (0, 1, 0), (0, 0, 1)
    if ver_losas:
        for (p, i, j), sec in m.losas.items():
            e = m.sec_losa.get(sec, {}).get("e", 0.20)
            xa, xb = m.ejes_x[i], m.ejes_x[i + 1]
            ya, yb = m.ejes_y[j], m.ejes_y[j + 1]
            cuerpo((xa + xb) / 2, (ya + yb) / 2, m.elev(p) - e / 2, ux, uy, uz,
                   xb - xa, yb - ya, e, "L", p == piso_activo)
    for (p, n1, n2), sec in m.vigas.items():
        dd = m.sec_frame.get(sec, {"b": 0.25, "h": 0.5})
        (x1, y1), (x2, y2) = m.xy(n1), m.xy(n2)
        L = math.hypot(x2 - x1, y2 - y1)
        if L < 1e-6:
            continue
        u = ((x2 - x1) / L, (y2 - y1) / L, 0)
        v = (-u[1], u[0], 0)
        cuerpo((x1 + x2) / 2, (y1 + y2) / 2, m.elev(p) - dd["h"] / 2, u, v, uz, L, dd["b"],
               dd["h"], "V", p == piso_activo)
    for (p, i, j), sec in m.columnas.items():
        dd = m.sec_frame.get(sec, {"b": 0.4, "h": 0.4})
        x, y = m.xy((i, j))
        z0, z1 = m.elev(p - 1), m.elev(p)
        cuerpo(x, y, (z0 + z1) / 2, ux, uy, uz, dd["b"], dd["h"], z1 - z0, "C", p == piso_activo)

    COLOR = {"C": (96, 104, 186), "V": (96, 104, 186), "L": (150, 150, 150)}
    ALF = {"C": 0.74, "V": 0.74, "L": 0.55}
    TRAZO = {"C": (38, 46, 140), "V": (38, 46, 140), "L": (110, 110, 110)}
    todas = []
    for _prof, caras_, _ar, tipo, activo in cuerpos:
        for cp_, pts, sombra in caras_:
            todas.append((cp_, pts, sombra, tipo, activo))
    todas.sort(key=lambda q: -q[0])
    for _, pts, sombra, tipo, activo in todas:
        col = tuple(min(255, int(c * sombra)) for c in COLOR[tipo])
        d.polygon(pts, fill=col + (int(255 * ALF[tipo]),))
    lin = []
    for prof, _c, aristas, tipo, _a in cuerpos:
        for a_, b_ in aristas:
            lin.append((prof, a_, b_, TRAZO[tipo] + (200,)))
    lin.sort(key=lambda q: -q[0])
    for _, a_, b_, col in lin:
        d.line([a_, b_], fill=col, width=max(1, ss // 2 + 1))
    if ss > 1:
        im = im.resize((W, H), Image.LANCZOS)
    return im, pr
