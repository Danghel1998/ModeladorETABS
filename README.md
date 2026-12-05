# Modelador ETABS en vivo

Programa de escritorio para Windows: defines pisos, ejes, materiales y secciones, dibujas columnas, vigas y losas en planta, ves el modelo en 3D y **ETABS 22 lo va creando al mismo tiempo** mediante su API.

## Instalar

1. Entra a **Releases** (columna derecha de este repositorio).
2. Descarga `ModeladorETABS-Setup.exe` y ejecútalo. Crea el acceso en el menú Inicio y, si quieres, en el escritorio.
   - También está `ModeladorETABS.exe`, versión portable que no necesita instalarse.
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
6. **Cargas/E.030**: zona, suelo, categoría, sistema estructural en X e Y, Ia, Ip, irregularidad y cargas de azotea. Se ven los parámetros y el espectro al instante.
7. **Analizar · escalar sismo · derivas** (pestaña ETABS): guarda el modelo en `Documentos\ModeladorETABS`, corre el análisis, toma los periodos modales, recalcula el sismo estático, escala el dinámico al 80 % (regular) o 90 % (irregular) del estático y revisa la deriva inelástica (0.75R regular, 0.85R irregular) contra 0.007.
8. Guarda tu modelo en *Archivo → Guardar* (`.json`).

### Cargas y combinaciones que crea en ETABS

| Elemento | Detalle |
|---|---|
| Patrones | Dead (peso propio), CM, CV, CVT (viva de azotea), SEX, SEY |
| Sismo estático | Coeficiente ZUCS/R (con C/R ≥ 0.11), exponente k, excentricidad 5 % |
| Espectros | `E030_X`, `E030_Y` con Sa/g = ZUCS/R |
| Sismo dinámico | SDX, SDY: modal (3 modos por piso, mínimo 12), CQC, 5 % de amortiguamiento y excentricidad |
| Masa | CM + 50 % CV (categoría A/B) o 25 % CV (C) + 25 % CV azotea |
| COMB1 | 1.4CM + 1.7CV |
| COMB2–COMB5 | 1.25(CM + CV) ± SDX / SDY |
| COMB6–COMB9 | 0.9CM ± SDX / SDY |
| ENVOLVENTE | Envolvente de COMB1–COMB9 (marcada para diseño de concreto) |
| SERVICIO | CM + CV (para cimentaciones) |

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
