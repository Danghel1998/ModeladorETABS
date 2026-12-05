"""Ícono de Modelador ETABS: conector que envía el modelo a un edificio de pórticos.
Genera recursos/icono.ico (16–256 px) y recursos/icono.png."""
import math
from PIL import Image, ImageDraw, ImageFilter

S = 1024


def fondo():
    im = Image.new("RGBA", (S, S), (0, 0, 0, 0))
    grad = Image.new("RGBA", (S, S))
    g = ImageDraw.Draw(grad)
    for y in range(S):
        t = y / S
        g.line([(0, y), (S, y)], fill=(int(29 + 6 * t), int(78 - 30 * t), int(216 - 110 * t), 255))
    mask = Image.new("L", (S, S), 0)
    ImageDraw.Draw(mask).rounded_rectangle([20, 20, S - 20, S - 20], radius=220, fill=255)
    im.paste(grad, (0, 0), mask)
    # brillo superior suave
    brillo = Image.new("RGBA", (S, S), (0, 0, 0, 0))
    ImageDraw.Draw(brillo).ellipse([-200, -620, S + 200, 380], fill=(255, 255, 255, 34))
    im.alpha_composite(Image.composite(brillo, Image.new("RGBA", (S, S)), mask))
    return im, mask


def edificio(im):
    """Pórtico isométrico 2×2 vanos, 4 pisos."""
    d = ImageDraw.Draw(im)
    ox, oy, s, h = 650, 735, 100, 92
    c30, s30 = math.cos(math.radians(30)), math.sin(math.radians(30))
    P = lambda x, y, z: (ox + (x - y) * c30 * s, oy + (x + y) * s30 * s - z * h - 260)
    n, pisos = 2, 4
    blanco, naranja = (255, 255, 255, 255), (251, 146, 60, 255)
    atras_c, atras_v = (191, 219, 254, 255), (253, 186, 116, 255)
    # sombra en el suelo
    base = [P(-0.3, -0.3, 0), P(n + 0.3, -0.3, 0), P(n + 0.3, n + 0.3, 0), P(-0.3, n + 0.3, 0)]
    sombra = Image.new("RGBA", (S, S), (0, 0, 0, 0))
    ImageDraw.Draw(sombra).polygon([(x, y + 14) for x, y in base], fill=(8, 20, 60, 120))
    im.alpha_composite(sombra.filter(ImageFilter.GaussianBlur(10)))
    # losa de azotea translúcida
    capa = Image.new("RGBA", (S, S), (0, 0, 0, 0))
    ImageDraw.Draw(capa).polygon([P(0, 0, pisos), P(n, 0, pisos), P(n, n, pisos), P(0, n, pisos)],
                                 fill=(255, 255, 255, 60))
    im.alpha_composite(capa)
    # elementos ordenados de atrás hacia adelante (x + y creciente)
    elems = []
    for i in range(n + 1):
        for j in range(n + 1):
            elems.append((i + j, "C", (i, j)))
            for z in range(1, pisos + 1):
                if i < n:
                    elems.append((i + j + 0.5, "VX", (i, j, z)))
                if j < n:
                    elems.append((i + j + 0.5, "VY", (i, j, z)))
    for prof, t, a in sorted(elems, key=lambda e: (e[0], e[1] != "C")):
        frente = prof >= n            # mitad delantera más intensa
        if t == "C":
            i, j = a
            d.line([P(i, j, 0), P(i, j, pisos)], fill=blanco if frente else atras_c, width=34 if frente else 24)
        else:
            i, j, z = a
            q = P(i + 1, j, z) if t == "VX" else P(i, j + 1, z)
            d.line([P(i, j, z), q], fill=naranja if frente else atras_v, width=30 if frente else 20)
    # nudos
    for i in range(n + 1):
        for j in range(n + 1):
            if i + j >= n:
                for z in range(1, pisos + 1):
                    x, y = P(i, j, z)
                    d.ellipse([x - 17, y - 17, x + 17, y + 17], fill=blanco)
    return P


def conector(im, destino):
    """Enchufe con cable que apunta al edificio, con haz de energía cian."""
    ang = -32                               # grados (apunta arriba-derecha)
    capa = Image.new("RGBA", (S, S), (0, 0, 0, 0))
    d = ImageDraw.Draw(capa)
    cx, cy = S // 2, S // 2                 # se dibuja horizontal y centrado, luego se rota
    # cuerpo
    d.rounded_rectangle([cx - 210, cy - 78, cx + 40, cy + 78], radius=36, fill=(241, 245, 249, 255))
    d.rounded_rectangle([cx - 210, cy - 78, cx + 40, cy - 30], radius=30, fill=(255, 255, 255, 255))
    d.rectangle([cx - 30, cy - 78, cx + 2, cy + 78], fill=(250, 204, 21, 255))           # franja
    d.rounded_rectangle([cx - 170, cy - 40, cx - 70, cy + 40], radius=14, fill=(37, 99, 235, 255))
    for k in (-14, 0, 14):
        d.line([cx - 150, cy + k, cx - 90, cy + k], fill=(147, 197, 253, 255), width=6)
    # punta metálica
    d.rectangle([cx + 40, cy - 56, cx + 170, cy + 56], fill=(203, 213, 225, 255))
    d.rectangle([cx + 40, cy - 56, cx + 170, cy - 30], fill=(226, 232, 240, 255))
    for yy in (-30, 12):
        d.rectangle([cx + 92, cy + yy, cx + 124, cy + yy + 18], fill=(71, 85, 105, 255))
    # alivio de cable
    d.rounded_rectangle([cx - 290, cy - 46, cx - 200, cy + 46], radius=18, fill=(148, 163, 184, 255))
    for xx in range(-282, -205, 18):
        d.line([cx + xx, cy - 46, cx + xx, cy + 46], fill=(100, 116, 139, 255), width=6)
    k = 0.70
    capa = capa.resize((int(S * k), int(S * k)), Image.LANCZOS)
    cx, cy = int(cx * k), int(cy * k)
    capa = capa.rotate(-ang, resample=Image.BICUBIC, center=(cx, cy))
    # posicionar: punta cerca de la base del edificio
    px, py = 300, 765
    desplazada = Image.new("RGBA", (S, S), (0, 0, 0, 0))
    desplazada.alpha_composite(capa, (px - cx, py - cy))
    ux, uy = math.cos(math.radians(ang)), math.sin(math.radians(ang))
    punta = (px + 175 * k * ux, py + 175 * k * uy)
    cola = (px - 290 * k * ux, py - 290 * k * uy)
    # cable (curva) desde la esquina inferior izquierda
    cable = Image.new("RGBA", (S, S), (0, 0, 0, 0))
    cd = ImageDraw.Draw(cable)
    pts = []
    a0, a1, a2 = (40, 1010), (60, 880), cola
    for k in range(31):
        t = k / 30
        x = (1 - t) ** 2 * a0[0] + 2 * (1 - t) * t * a1[0] + t ** 2 * a2[0]
        y = (1 - t) ** 2 * a0[1] + 2 * (1 - t) * t * a1[1] + t ** 2 * a2[1]
        pts.append((x, y))
    cd.line(pts, fill=(30, 64, 175, 255), width=56, joint="curve")
    cd.line(pts, fill=(56, 189, 248, 255), width=36, joint="curve")
    cd.line([(x - 6, y - 8) for x, y in pts], fill=(186, 230, 253, 255), width=12, joint="curve")
    # haz de energía de la punta hacia el edificio
    haz = Image.new("RGBA", (S, S), (0, 0, 0, 0))
    hd = ImageDraw.Draw(haz)
    for off, w in ((-34, 10), (0, 16), (34, 10)):
        nx, ny = -uy * off, ux * off
        a = (punta[0] + 20 * ux + nx, punta[1] + 20 * uy + ny)
        b = (destino[0] + nx * 0.6, destino[1] + ny * 0.6)
        hd.line([a, b], fill=(103, 232, 249, 255), width=w)
    resplandor = haz.filter(ImageFilter.GaussianBlur(14))
    im.alpha_composite(resplandor)
    im.alpha_composite(resplandor)
    im.alpha_composite(haz)
    # flecha al final del haz
    bx, by = destino
    ah = [(bx + 44 * ux, by + 44 * uy),
          (bx - 30 * ux - 34 * uy, by - 30 * uy + 34 * ux),
          (bx - 30 * ux + 34 * uy, by - 30 * uy - 34 * ux)]
    ImageDraw.Draw(im).polygon(ah, fill=(165, 243, 252, 255))
    im.alpha_composite(cable)
    im.alpha_composite(desplazada)


def dibujar():
    im, mask = fondo()
    P = edificio(im)
    conector(im, destino=(500, 600))
    out = Image.new("RGBA", (S, S), (0, 0, 0, 0))
    out.paste(im, (0, 0), mask)
    return out


if __name__ == "__main__":
    import sys
    dest = sys.argv[1] if len(sys.argv) > 1 else "."
    img = dibujar()
    img.resize((512, 512), Image.LANCZOS).save(dest + "/icono.png")
    img.resize((256, 256), Image.LANCZOS).save(
        dest + "/icono.ico", sizes=[(16, 16), (24, 24), (32, 32), (48, 48), (64, 64), (128, 128), (256, 256)])
    print("ok")
