"""Genera icono.ico (multi-tamaño) e icono.png para Modelador ETABS."""
from PIL import Image, ImageDraw

S = 1024  # se dibuja grande y se reduce (antialias)


def dibujar():
    im = Image.new("RGBA", (S, S), (0, 0, 0, 0))
    d = ImageDraw.Draw(im)
    # fondo: cuadrado redondeado con degradado azul
    fondo = Image.new("RGBA", (S, S))
    fd = ImageDraw.Draw(fondo)
    for y in range(S):
        t = y / S
        c = (int(30 + 10 * t), int(64 + 20 * t), int(175 - 60 * t), 255)
        fd.line([(0, y), (S, y)], fill=c)
    mascara = Image.new("L", (S, S), 0)
    ImageDraw.Draw(mascara).rounded_rectangle([24, 24, S - 24, S - 24], radius=210, fill=255)
    im.paste(fondo, (0, 0), mascara)

    # pórtico en perspectiva (dos planos de columnas desplazados)
    pisos, vanos = 3, 2
    x0, x1, yb, yt = 190, 650, 800, 300
    dx, dy = 150, -120                       # desplazamiento del plano posterior
    ancho_v = (x1 - x0) / vanos
    alto_p = (yb - yt) / pisos
    col_atras = (148, 187, 255, 255)
    viga_atras = (253, 200, 120, 255)
    col = (255, 255, 255, 255)
    viga = (251, 146, 60, 255)

    def X(i, atras): return x0 + i * ancho_v + (dx if atras else 0)
    def Y(p, atras): return yb - p * alto_p + (dy if atras else 0)

    # plano posterior
    for i in range(vanos + 1):
        d.line([(X(i, 1), Y(0, 1)), (X(i, 1), Y(pisos, 1))], fill=col_atras, width=34)
    for p in range(1, pisos + 1):
        d.line([(X(0, 1), Y(p, 1)), (X(vanos, 1), Y(p, 1))], fill=viga_atras, width=38)
    # vigas transversales (unen planos) en los nudos extremos
    for p in range(1, pisos + 1):
        for i in (0, vanos):
            d.line([(X(i, 0), Y(p, 0)), (X(i, 1), Y(p, 1))], fill=viga_atras, width=30)
    # losa de azotea sugerida
    d.polygon([(X(0, 0), Y(pisos, 0)), (X(vanos, 0), Y(pisos, 0)),
               (X(vanos, 1), Y(pisos, 1)), (X(0, 1), Y(pisos, 1))], fill=(255, 255, 255, 70))
    # plano frontal
    for p in range(1, pisos + 1):
        d.line([(X(0, 0), Y(p, 0)), (X(vanos, 0), Y(p, 0))], fill=viga, width=52)
    for i in range(vanos + 1):
        d.line([(X(i, 0), Y(0, 0)), (X(i, 0), Y(pisos, 0))], fill=col, width=48)
    # terreno (plano de base) y apoyos empotrados
    d.polygon([(X(0, 0) - 60, yb + 30), (X(vanos, 0) + 60, yb + 30),
               (X(vanos, 1) + 60, Y(0, 1) + 30), (X(0, 1) - 60, Y(0, 1) + 30)],
              fill=(15, 23, 42, 110))
    for i in range(vanos + 1):
        d.line([(X(i, 1), Y(0, 1)), (X(i, 0), Y(0, 0))], fill=(148, 187, 255, 120), width=14)
    for i in range(vanos + 1):
        cx = X(i, 0)
        d.rectangle([cx - 50, yb, cx + 50, yb + 30], fill=col)
    # punto "en vivo"
    r = 78
    cx, cy = S - 205, S - 205
    d.ellipse([cx - r - 18, cy - r - 18, cx + r + 18, cy + r + 18], fill=(34, 197, 94, 90))
    d.ellipse([cx - r, cy - r, cx + r, cy + r], fill=(34, 197, 94, 255))
    d.ellipse([cx - r + 22, cy - r + 22, cx - 4, cy - 4], fill=(134, 239, 172, 255))
    return im


if __name__ == "__main__":
    import sys
    destino = sys.argv[1] if len(sys.argv) > 1 else "."
    img = dibujar()
    img.resize((512, 512), Image.LANCZOS).save(destino + "/icono.png")
    img.resize((256, 256), Image.LANCZOS).save(
        destino + "/icono.ico", sizes=[(16, 16), (24, 24), (32, 32), (48, 48), (64, 64),
                                       (128, 128), (256, 256)])
    print("ok")
