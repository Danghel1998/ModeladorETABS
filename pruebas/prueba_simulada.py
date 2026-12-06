import sys; import os; sys.path.insert(0, os.path.join(os.path.dirname(os.path.abspath(__file__)), ".."))
from nucleo import *
class Obj:
    def __init__(s, nombre, log): s.n=nombre; s.log=log; s.c=0
    def __getattr__(s, a):
        if a in ("AutoSeismic","FuncRS","ModalEigen","ModalRitz","ResponseSpectrum","Setup"):
            return Obj(s.n+"."+a, s.log)
        def f(*args):
            s.log.append((s.n+"."+a, args))
            if a=="AddByCoord":
                s.c+=1
                return [args[6] or "F%d"%s.c, 0] if s.n=="FrameObj" else [args[1],args[2],args[3],"A%d"%s.c,0]
            if a=="GetPoints": return ["P1","P2",0]
            if a=="GetTableForEditingArray": return [1,("Name","LineType","ID","Ordinate"),0,(),0]
            if a=="ModalParticipatingMassRatios":
                return [3,["Modal"]*3,["Mode"]*3,[1,2,3],[0.62,0.55,0.40],[0.85,0.0,0.05],[0.0,0.83,0.06],[0]*3,[0.85,0.85,0.92],[0.0,0.83,0.95],[0]*3,0,0,0,0,0,0,0]
            if a=="BaseReact":
                caso=CASO[0]
                v={"SEX":(120,0),"SEY":(0,120),"SDX":(80,10),"SDY":(10,100)}[caso]
                return [1,[caso],[""],[0],[v[0]],[v[1]],[300],[0],[0],[0],0,0,0,0]
            if a=="StoryDrifts":
                return [2,["Story1","Story2"],[CASO[0]]*2,["Max"]*2,[0,0],["X","Y"],[0.0011,0.0012],["","" ],[0,0],[0,0],[0,0],0]
            if a=="SetCaseSelectedForOutput": CASO[0]=args[0]
            if a=="GetModelFilename": return ""
            return 0
        return f
CASO=["x"]
class Sap:
    def __init__(s): s.log=[]; s._o={}
    def __getattr__(s,a):
        if a[0].isupper() and a not in ("InitializeNewModel","SetPresentUnits","SetModelIsLocked","GetModelFilename"):
            return s._o.setdefault(a, Obj(a, s.log))
        def f(*args):
            s.log.append((a,args)); return "" if a=="GetModelFilename" else 0
        return f

import tempfile

class FuncRS:
    def __getattr__(s, a): raise AttributeError(a)
class Func: FuncRS = FuncRS()
class Tbl:
    def __init__(s): s.sets = []
    def GetAllFieldsInTable(s, k, *a): return [1, 4, ("Name", "Period", "Value", "DampRatio"), ("Name", "Period", "Value", "Damping Ratio"), (), (), (), 0]
    def GetTableForEditingArray(s, *a): return [1, (), 0, (), 0]
    def SetTableForEditingArray(s, *a): s.sets.append(a); return 0
    def ApplyEditedTables(s, *a): return [0, 0, 0, 0, "", 0]
    def SetLoadCasesSelectedForDisplay(s, *a): return 0
    def GetTableForDisplayArray(s, clave, *a):
        if clave == "Story Stiffness":
            f = ("Story", "OutputCase", "Stiff X", "Stiff Y")
            rows = [("Story1", "SEX", 5000, 0), ("Story2", "SEX", 9000, 0), ("Story3", "SEX", 9500, 0)]
        else:
            return [[], 1, (), 0, (), 0]
        return [[], 1, f, len(rows), [str(v) for r in rows for v in r], 0]

def modelo():
    m = Modelo()
    m.columnas = {(p, i, j): "C40x40" for p in (1, 2, 3) for i in range(4) for j in range(3)}
    m.vigas = {m.clave_viga(p, (i, j), (i + 1, j)): "V25x50" for p in (1, 2, 3) for i in range(3) for j in range(3)}
    m.losas = {(p, i, j): "LOSA20" for p in (1, 2, 3) for i in range(3) for j in range(2)}
    return m

errores = []
def chk(cond, msg):
    print(("OK  " if cond else "FALLA ") + msg)
    if not cond: errores.append(msg)

# 1. parámetros E.030
p = parametros_e030(Modelo())
chk(abs(p["X"]["coef"] - 0.140625) < 1e-6, "ZUCS/R zona 4, S1, C, R=8")
# 1b. valores manuales
mm = Modelo(); mm.sismo.update({"manual": True, "Z_m": 0.45, "U_m": 1.0, "S_m": 1.10,
                                "TP_m": 0.70, "TL_m": 2.2, "R0x_m": 7, "R0y_m": 6})
pm = parametros_e030(mm)
chk(pm["S"] == 1.10 and pm["TP"] == 0.70 and pm["X"]["R"] == 7 and pm["Y"]["R"] == 6, "valores manuales usados")
chk(abs(pm["Y"]["coef"] - 0.45 * 1.0 * 1.10 * pm["Y"]["C"] / 6) < 1e-9, "ZUCS/R con valores manuales")
T, Sa = espectro_e030(mm, "X")
chk(abs(max(Sa) - 0.45 * 1.10 * 2.5 / 7) < 1e-6, "espectro con valores manuales")

# 2. construir
mod = modelo()
sap = Sap(); sap._o["Func"] = Func(); t = Tbl(); sap._o["DatabaseTables"] = t
log = []
b = PuenteETABS(log=log.append, sap_model=sap)
carp_t = tempfile.mkdtemp()
b.ruta_fija = os.path.join(carp_t, "sub", "Mi_Modelo.EDB")
b.construir(mod)
L = [c[0] for c in sap.log]
chk("✖" not in "\n".join(log), "construir sin pasos fallidos")
chk(L.count("FrameObj.AddByCoord") == 36 + 27, "columnas y vigas creadas")
chk(L.count("AreaObj.AddByCoord") == 18, "losas creadas")
chk(L.index("LoadPatterns.Add") < L.index("AreaObj.AddByCoord"), "patrones antes de losas")
chk(len(t.sets) == 1 and t.sets[0][3] == 170, "espectros por tabla")
chk(L.count("PointObj.SetLoadForce") == 6, "fuerzas estáticas por piso")
chk(L.count("RespCombo.Add") == 11, "11 combinaciones")
chk("PropMaterial.SetMassSource_1" in L, "fuente de masa")
fe = fuerzas_estaticas(mod, parametros_e030(mod), "X")
chk(abs(sum(v["F"] for v in fe["pisos"].values()) - fe["V"]) < 1e-6, "suma de fuerzas = V")
# 3. analizar
rep = b.analizar_e030(mod, tempfile.mkdtemp(), True)
txt = "\n".join(rep)
chk("IRREGULARIDADES" in txt and "DIRECCIÓN X" in txt, "reporte completo")
chk("piso blando" in txt, "detecta piso blando")
chk(mod.sismo["ia"] == 0.5, "Ia actualizado")
# 4. geometría
m2 = modelo(); del m2.losas[(2, 2, 1)]
chk(any(x[1] == "Esquinas entrantes" for x in irregularidades_geometricas(m2)), "esquina entrante")
m3 = modelo(); del m3.columnas[(1, 1, 1)]
chk(any("Discontinuidad" in x[1] for x in irregularidades_geometricas(m3)), "discontinuidad de columnas")
# 4b. .EDB: ruta elegida y sobreescritura (no crea archivos nuevos en cada corrida)
chk("File.Save" not in L, "construir no guarda (solo al analizar)")
rutas = [a[0] for (n, a) in sap.log if n == "File.Save"]
chk(rutas and all(r == b.ruta_fija for r in rutas), "analizar guarda en la ruta elegida")
chk(os.path.isdir(os.path.dirname(b.ruta_fija)), "crea la carpeta elegida")
sap2 = Sap(); sap2._o["Func"] = Func(); sap2._o["DatabaseTables"] = Tbl()
b2 = PuenteETABS(log=lambda x: None, sap_model=sap2)
carp = tempfile.mkdtemp()
r1 = b2.guardar_si_hace_falta(carp); b2.ruta_edb = None; r2 = b2.guardar_si_hace_falta(carp)
chk(r1 == r2 == os.path.join(carp, "Modelo.EDB"), "sin ruta elegida sobreescribe Modelo.EDB")
b2.ruta_edb = None; b2.sobreescribir = False
r3 = b2.guardar_si_hace_falta(carp)
chk(os.path.basename(r3) != "Modelo.EDB", "sin sobreescribir usa nombre con fecha")
# 5. archivo
f = os.path.join(tempfile.mkdtemp(), "m.json"); mod.guardar(f); m4 = Modelo(); m4.abrir(f)
chk(m4.vigas == mod.vigas and m4.sismo == mod.sismo, "guardar/abrir proyecto")
mod.ruta_edb = r"C:\\Obra\\Modelo.EDB"; mod.guardar(f); m5 = Modelo(); m5.abrir(f)
chk(m5.ruta_edb == mod.ruta_edb, "el proyecto recuerda la ruta del .EDB")

# 5b. orientación de columnas: b en X, h en Y (t3 = b); vigas: t3 = h
rects = {a[0]: a[2:] for (n, a) in sap.log if n == "PropFrame.SetRectangle"}
chk(rects["C40x40"] == (0.4, 0.4), "columna cuadrada")
sap3 = Sap(); b3 = PuenteETABS(log=lambda x: None, sap_model=sap3)
b3.definir_frame("C30x70", {"tipo": "Columna", "b": 0.3, "h": 0.7, "mat": "fc210"})
b3.definir_frame("V25x50", {"tipo": "Viga", "b": 0.25, "h": 0.5, "mat": "fc210"})
r3 = {a[0]: a[2:] for (n, a) in sap3.log if n == "PropFrame.SetRectangle"}
chk(r3["C30x70"] == (0.3, 0.7), "columna: t3 = b (X), t2 = h (Y)")
chk(r3["V25x50"] == (0.5, 0.25), "viga: t3 = h, t2 = b")

# 6. deshacer / rehacer
mh = modelo(); hh = Historial(lambda: mh)
enviados = []
def _set(dic):
    def f(k, s): dic[k] = s; enviados.append(("set", k, s))
    return f
poner = {"C": _set(mh.columnas), "V": _set(mh.vigas), "L": _set(mh.losas)}
def _borrar(tipo, k):
    {"C": mh.columnas, "V": mh.vigas, "L": mh.losas}[tipo].pop(k, None); enviados.append(("del", tipo, k))
n0 = len(mh.columnas)
mh.columnas[(1, 0, 0)] = "C30x70"; hh.registrar()           # cambiar sección
del mh.columnas[(2, 1, 1)]; hh.registrar()                    # borrar una columna
mh.sec_frame["C30x70"] = {"tipo": "Columna", "b": .3, "h": .7, "mat": "fc210"}
chk(hh.puede_deshacer and not hh.puede_rehacer, "historial registra acciones")
chk(hh.deshacer(poner, _borrar) and mh.columnas.get((2, 1, 1)) == "C40x40", "deshacer restaura columna borrada")
chk(("set", (2, 1, 1), "C40x40") in enviados, "deshacer avisa a ETABS (set)")
chk(hh.deshacer(poner, _borrar) and mh.columnas[(1, 0, 0)] == "C40x40", "deshacer revierte el cambio de sección")
chk(not hh.puede_deshacer, "sin más que deshacer")
chk(hh.rehacer(poner, _borrar) and mh.columnas[(1, 0, 0)] == "C30x70", "rehacer reaplica")
del mh.vigas[mh.clave_viga(1, (0, 0), (1, 0))]; del mh.losas[(3, 0, 0)]; hh.registrar()
chk(not hh.puede_rehacer, "una acción nueva borra el rehacer")
chk(hh.registrar() is False, "registrar sin cambios no agrega pasos")
mh.columnas.pop((1, 1, 1)); hh.registrar()
enviados.clear()
hh.deshacer(poner, _borrar)
chk(enviados == [("set", (1, 1, 1), "C40x40")], "solo se envía la diferencia a ETABS")
mh.columnas[(4, 2, 2)] = "C40x40"; hh.registrar(); enviados.clear()
hh.deshacer(poner, _borrar)
chk(enviados == [("del", "C", (4, 2, 2))], "deshacer una columna nueva la borra en ETABS")
hh.reiniciar(); chk(not hh.puede_deshacer, "reiniciar limpia el historial")


# ---- vista 3D con volúmenes
import vista3d, math as _m
mv = Modelo(); mv.alturas = [3.5, 3, 3]; mv.ejes_x = [0, 5, 10]; mv.ejes_y = [0, 4.5, 9]
for p in (1, 2, 3):
    for i in range(3):
        for j in range(3): mv.columnas[(p, i, j)] = "C40x40"
    for i in range(2):
        for j in range(3): mv.vigas[mv.clave_viga(p, (i, j), (i + 1, j))] = "V25x50"
    for i in range(2):
        for j in range(2): mv.losas[(p, i, j)] = "LOSA20"
ops, pr = vista3d.escena(mv, _m.radians(-35), _m.radians(28), 1.0, 600, 500, 2, False)
polis = [o for o in ops if o[0] == "poly"]
chk(len(polis) > 100 and all(len(o[1]) % 2 == 0 for o in polis), "3D genera polígonos sombreados (%d)" % len(polis))
chk(len({o[2] for o in polis}) > 6, "3D usa varios tonos (sombreado por cara)")
ops2, _ = vista3d.escena(mv, 0, _m.radians(89), 1.0, 600, 500, 1, True)
chk(any(o[0] == "poly" and o[4] == "gray50" for o in ops2), "3D losas transparentes usa stipple")
ops3, _ = vista3d.escena(Modelo(), 0.3, 0.4, 1.0, 400, 300, 1, False)
chk(isinstance(ops3, list), "3D sin elementos no falla")

if vista3d.HAY_PIL:
    im_t, pr_t = vista3d.imagen_transparente(mv, _m.radians(-35), _m.radians(28), 1.0, 400, 300, 2, True)
    chk(im_t.size == (400, 300) and len(im_t.tobytes()) == 400 * 300 * 3, "3D transparente: imagen del tamaño pedido")
    chk(len(im_t.getcolors(1 << 20)) > 20, "3D transparente: dibuja contenido")
    im_e, pr_e = vista3d.imagen_etabs(mv, _m.radians(-35), _m.radians(25), 1.0, 400, 300, 2, True)
    chk(im_e.size == (400, 300) and im_e.getpixel((2, 2)) == (255, 255, 255), "3D estilo ETABS: fondo blanco y tamaño")
    chk(len(im_e.getcolors(1 << 20)) > 20, "3D estilo ETABS: dibuja contenido")
    im_e0, _ = vista3d.imagen_etabs(Modelo(), 0.3, 0.1, 1.0, 200, 150, 1, False)
    chk(im_e0.size == (200, 150), "3D estilo ETABS sin elementos ni pitch alto no falla")
    im_v, _ = vista3d.imagen_transparente(Modelo(), 0, 0.5, 1.0, 200, 150, 1, False)
    chk(im_v.size == (200, 150), "3D transparente sin elementos no falla")

print("\n%d fallas" % len(errores))
sys.exit(1 if errores else 0)
