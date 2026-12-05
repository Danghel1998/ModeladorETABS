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
6. Guarda tu modelo en *Archivo → Guardar* (`.json`).

En ETABS se crean: pisos y grilla, materiales, secciones con refuerzo (columnas para diseño), columnas empotradas en la base, vigas, losas con diafragma rígido D1 y patrones de carga **CM** (sobrecarga muerta) y **CV** (viva) con sus cargas en las losas. Unidades del modelo: tonf, m.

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
