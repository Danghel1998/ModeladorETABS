# -*- coding: utf-8 -*-
"""
MODELADOR ETABS EN VIVO
Dibuja en planta, mira el 3D y el modelo se va creando en ETABS 22 al mismo tiempo.

Ejecutar:   python modelador_etabs.py              (ventana de escritorio)
            python modelador_etabs.py --navegador  (abre la interfaz en el navegador)
            python modelador_etabs.py --clasico    (interfaz Tkinter anterior)
Requisitos: Windows, ETABS 22, Python 3.9+, pip install comtypes pywebview
"""
import os
import sys
import threading
import webbrowser

from servidor import Api, crear_servidor, BASE, VERSION


def _icono():
    ruta = os.path.join(BASE, "recursos", "icono.ico")
    return ruta if os.path.exists(ruta) else None


def main():
    if "--clasico" in sys.argv:
        from modelador_clasico import App
        App().mainloop()
        return
    try:                                    # icono propio en la barra de tareas
        import ctypes
        ctypes.windll.shell32.SetCurrentProcessExplicitAppUserModelID("Oliden.ModeladorETABS")
    except Exception:
        pass
    # La interfaz usa WebGL para el 3D: que funcione aunque la GPU esté en la lista negra
    os.environ.setdefault("WEBVIEW2_ADDITIONAL_BROWSER_ARGUMENTS",
                          "--ignore-gpu-blocklist --enable-unsafe-swiftshader")
    api = Api()
    srv = None
    for puerto in (8770, 8771, 8772, 0):
        try:
            srv = crear_servidor(api, puerto)
            break
        except OSError:
            continue
    url = "http://127.0.0.1:%d/" % srv.server_address[1]
    threading.Thread(target=srv.serve_forever, daemon=True).start()

    if "--navegador" not in sys.argv:
        try:
            import webview
            api.ventana = webview.create_window(
                "Modelador ETABS · v%s" % VERSION, url, width=1500, height=920,
                min_size=(1100, 700), background_color="#111316")
            webview.start(private_mode=False, icon=_icono())
            os._exit(0)                             # cerrar aunque quede una tarea de ETABS en curso
        except Exception as e:                      # sin WebView2: usar el navegador
            print("No se pudo abrir la ventana (%s); se abre el navegador." % e)
    print("Modelador ETABS en %s  (Ctrl+C para salir)" % url)
    webbrowser.open(url)
    try:
        threading.Event().wait()
    except KeyboardInterrupt:
        pass


if __name__ == "__main__":
    main()
