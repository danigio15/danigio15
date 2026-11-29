#!/usr/bin/env python3
"""Il logo dell'accensione di GdAHome, per la partizione «resource».

Il logo che si vede appena si accende il pannello — prima ancora di Android —
lo disegna il bootloader da una BMP a 256 colori nella partizione «resource»
dei Rockchip. Quella di serie dice SONOFF.

Qui si prepara il disegno GdAHome una volta sola, come un «timbro»: il marchio,
l'anello d'oro e la scritta, su fondo pieno, gia' ridotti a 256 colori. Sul
pannello lo stampa l'add-on (`ponte/src/il-logo-dell-accensione.js`): prende
come stampo la BMP originale (stessa misura, stessa intestazione), ci mette i
colori e i pixel del timbro, girati come lo schermo, e la scrive al suo posto.

Il timbro e' per un lato corto di 750 pixel (lo schermo del 120 e i loghi
750x750 nella stessa partizione); per un lato diverso l'add-on lo scala.

Formato di `logo-gdahome.bin` (gzip):
  «GDAL» · u16 larga · u16 alta · u16 lato · u16 cx · u16 cy · 256x(R,G,B) · indici
dove (cx, cy) e' il punto del timbro che va nel punto dello schermo dove sta
il centro del marchio nell'animazione d'avvio (meta' larghezza, 42% d'altezza):
cosi' logo e animazione combaciano.
"""
import gzip
import os
import struct

from PIL import Image

import make_bootanimation as mb

QUI = os.path.dirname(os.path.abspath(__file__))
LATO = 750


def disegno():
    W, H = 1334, LATO
    img = Image.new("RGBA", (W, H), mb.FONDO + (255,))
    lato = int(min(W, H) * 0.36)
    cx, cy = W // 2, int(H * 0.42)
    m = mb.MARCHIO.resize((lato, lato), Image.LANCZOS)
    img.alpha_composite(m, (cx - lato // 2, cy - lato // 2))
    r = int(lato * 0.74)
    img.alpha_composite(mb.anello(W, H, cx, cy, r, -90, 360, 0.9))
    mb.scritte(img, W, cy + int(lato * 0.95), 1.0, max(16, int(min(W, H) * 0.05)))
    return img.convert("RGB"), cx, cy


def timbro():
    img, cx, cy = disegno()
    # Solo il pezzo disegnato, con un margine: il resto e' fondo.
    box = Image.frombytes(
        "L",
        img.size,
        bytes(
            0 if p == mb.FONDO else 255
            for p in img.getdata()
        ),
    ).getbbox()
    m = 8
    x0, y0, x1, y1 = box[0] - m, box[1] - m, box[2] + m, box[3] + m
    pezzo = img.crop((x0, y0, x1, y1))
    # 255 colori per il disegno, e il fondo pieno all'indice 0.
    q = pezzo.quantize(colors=255, method=Image.Quantize.MEDIANCUT, dither=Image.Dither.NONE)
    tav = q.getpalette()[: 255 * 3]
    tav += [0] * (255 * 3 - len(tav))
    indici = bytes(
        0 if pezzo.getpixel((i % pezzo.width, i // pezzo.width)) == mb.FONDO else v + 1
        for i, v in enumerate(q.getdata())
    )
    tavolozza = bytes(mb.FONDO) + bytes(tav)
    testa = b"GDAL" + struct.pack("<5H", pezzo.width, pezzo.height, LATO, cx - x0, cy - y0)
    return testa + tavolozza + indici, (pezzo.width, pezzo.height)


if __name__ == "__main__":
    dati, misura = timbro()
    uscita = os.path.join(QUI, "logo-gdahome.bin")
    with open(uscita, "wb") as f:
        f.write(gzip.compress(dati, 9, mtime=0))
    print(uscita, misura, os.path.getsize(uscita), "byte")
