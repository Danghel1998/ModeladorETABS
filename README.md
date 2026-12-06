# Modelador ETABS en vivo

Programa de escritorio para Windows: defines pisos, ejes, materiales y secciones, dibujas columnas, vigas y losas en planta, ves el modelo en 3D y **ETABS 22 lo va creando al mismo tiempo** mediante su API.

## Instalar

1. Entra a **Releases** (columna derecha de este repositorio).
2. Descarga `ModeladorETABS-Setup.exe` y ejecútalo. Crea el acceso en el menú Inicio y, si quieres, en el escritorio.
   - También está `Modelador.ETABS.exe`, versión portable que no necesita instalarse.
   - Windows puede mostrar "Windows protegió su PC" porque el programa no está firmado: **Más información → Ejecutar de todas formas**.

Requisito: ETABS 22 instalado en la misma computadora.

## Uso

1. **Geometría**: alturas de entrepiso (`3.5, 3*3` = 3.5 m y tres pisos de 3 m) y separaciones de ejes en X e Y. Clic en *Aplicar geometría*.
2. **Materiales**: concretos por f'c (E = 15000·√f'c) y fy del acero.
3. **Secciones**: columnas y vigas rectangulares; losas (membrana o shell delgado) con CM y CV en kg/m².
4. **ETABS**: *Conectar* (usa el ETABS abierto o lo inicia) y *Construir / sincronizar todo*.
5. **Dibujar** con *Modo en vivo* activo:
   - Columna: clic en una intersección.
   - Viga: clic en el nudo inicial y en el final (se encadenan; `Esc` corta).
   - Losa: clic dentro de un paño.
   - Borrar: clic sobre el elemento.
   - *Todos los pisos* aplica la acción a todos los niveles. Hay botones de relleno rápido y *Copiar piso actual → todos*.
6. **Cargas/E.030**: zona, suelo, categoría, sistema estructural en X e Y, Ia, Ip, irregularidad y cargas de azotea. Se ven los parámetros y el espectro al instante. Con *Valores manuales* puedes escribir tus propios Z, U, S, TP, TL y R0 (por ejemplo, del estudio de suelos); C se sigue calculando con el periodo.
7. **Analizar · escalar sismo · derivas** (pestaña ETABS): guarda el modelo en `C:\Users\<usuario>\ModeladorETABS`, corre el análisis, toma los periodos modales, recalcula el sismo estático, escala el dinámico al 80 % (regular) o 90 % (irregular) del estático y revisa la deriva inelástica (0.75R regular, 0.85R irregular) contra 0.007.
8. Guarda tu modelo en *Archivo → Guardar* (`.json`).

### Detección de irregularidades (E.030, Tablas 8 y 9)

Al analizar, el programa lee las tablas de ETABS y el modelo dibujado:

| Irregularidad | Factor | Cómo se detecta |
|---|---|---|
| Rigidez – piso blando / extremo | Ia 0.75 / 0.50 | Tabla *Story Stiffness* (SEX, SEY): K < 70 % (60 %) del piso superior o < 80 % (70 %) del promedio de los 3 superiores |
| Masa o peso | Ia 0.90 | Tabla *Mass Summary by Story*: masa > 1.5 del piso adyacente (sin azotea) |
| Geometría vertical | Ia 0.90 | Modelo: dimensión en planta > 1.3 la del piso adyacente |
| Discontinuidad en sistemas resistentes | Ia 0.80 | Modelo: columnas sin columna debajo |
| Torsional / extrema | Ip 0.75 / 0.60 | Tabla *Story Max Over Avg Drifts* (SEX, SEY con 5 % de excentricidad): Δmax/Δprom > 1.3 (1.5), si la deriva supera el 50 % de 0.007 |
| Esquinas entrantes | Ip 0.90 | Losas: entrante > 20 % en ambas direcciones |
| Discontinuidad del diafragma | Ip 0.85 | Losas: aberturas interiores > 50 % del área |
| Sistemas no paralelos | Ip 0.90 | Vigas a 30°–60° de los ejes |

Con los Ia e Ip detectados recalcula R, redefine el sismo y vuelve a analizar (hasta 3 iteraciones). Una irregularidad detectada en una iteración se conserva. También avisa las restricciones de la Tabla 10. La irregularidad de resistencia (piso débil) no se evalúa automáticamente. El reporte muestra las derivas de cada piso en X e Y.

### Cargas y combinaciones que crea en ETABS

| Elemento | Detalle |
|---|---|
| Patrones | Dead (peso propio), CM, CV, CVT (viva de azotea), SEX, SEY |
| Sismo estático | Fuerzas por piso en el centro de masa: V = ZUCS/R·P (C/R ≥ 0.11), Fi = Pi·hi^k/ΣPj·hj^k·V, momento por excentricidad 5 %. P se calcula del modelo (peso propio + CM + % de CV) |
| Espectros | `E030_X`, `E030_Y` con Sa/g = ZUCS/R (vía API o tabla *Functions - Response Spectrum - User Defined*) |
| Sismo dinámico | SDX, SDY: modal (3 modos por piso, mínimo 12), CQC, 5 % de amortiguamiento y excentricidad |
| Masa | CM + 50 % CV (categoría A/B) o 25 % CV (C) + 25 % CV azotea |
| 1.4CM+1.7CV | 1.4CM + 1.7CV |
| 1.25(CM+CV)+SDX, −SDX, +SDY, −SDY | 1.25(CM + CV) ± SDX / SDY |
| 0.9CM+SDX, −SDX, +SDY, −SDY | 0.9CM ± SDX / SDY |
| ENVOLVENTE | Envolvente de las 9 combinaciones (marcada para diseño de concreto) |
| SERVICIO CM+CV | CM + CV (para cimentaciones) |

En las combinaciones, CM = Dead + CM y CV = CV + CVT.

En ETABS se crean: pisos y grilla, materiales, secciones con refuerzo (columnas para diseño), columnas empotradas en la base, vigas, losas con diafragma rígido D1 y todo el sistema de cargas, sismo E.030 y combinaciones E.060 descrito arriba. Unidades del modelo: tonf, m.

## Problemas frecuentes

- **"No se encontró la API de ETABS registrada"**: ejecuta una vez como administrador `RegisterETABS.exe`, en la carpeta de instalación de ETABS 22.
- **ETABS no acepta cambios**: si corriste el análisis, desbloquea el modelo (candado) y sigue dibujando.
- **Cambiaste pisos o ejes**: vuelve a *Construir* para regenerar el modelo en ETABS.

## Ejecutar desde el código

```
pip install comtypes
python modelador_etabs.py
```

O doble clic en `ejecutar.bat`.

## Dónde se guarda el modelo de ETABS

En la pestaña **ETABS** puedes elegir con *Elegir dónde guardar…* la ruta del `.EDB`. Cada vez que
reconstruyes (por ejemplo tras cambiar la geometría) o analizas, el modelo se guarda **encima del mismo
archivo**, así no se llena la carpeta de copias. Si no eliges ruta, se usa `~/ModeladorETABS/Modelo.EDB`
(se sobreescribe también); desmarcando la casilla se vuelven a crear archivos con fecha y hora.
La ruta se guarda dentro del proyecto `.json`.

## Deshacer / Rehacer

Botones **↶ Deshacer** y **↷ Rehacer** en la barra de dibujo, menú **Edición**, o **Ctrl+Z** / **Ctrl+Y**.
Cubren columnas, vigas y losas (también el relleno rápido y copiar piso). Con el modo en vivo,
ETABS recibe solo las diferencias. El historial se reinicia al abrir, crear nuevo o cambiar la geometría.

## Vista 3D con volúmenes

El 3D dibuja columnas y vigas con su sección real (b × h), las losas con su espesor, sombreado suave según una luz fija, aristas finas (estilo extruido de ETABS) y la sombra de los pisos sobre el terreno. El piso activo se ve un poco más claro. El 3D tiene tres estilos: **ETABS** (por defecto: fondo blanco, terreno con grilla celeste, perspectiva, elementos azul-grisáceos, losas grises y apoyos en la base), **Transparente** (cuerpos casi transparentes con aristas marcadas y burbujas de ejes, como la vista 3D de EstructuraPro); el piso activo se ve más marcado. El selector permite pasar a **Sólido**, y la casilla «Losas» las muestra u oculta.
