#!/usr/bin/env python3
"""
L'animazione d'avvio di GdAHome OS, nello stile dell'avvio dell'app GdAHome
(app/lib/schermate/caricamento.dart): il logo dell'accensione (make_logo.py)
fermo, e l'anello d'oro che gli gira attorno.

    python3 make_bootanimation.py            → bootanimation-86.zip e bootanimation-120.zip

Formato Android: desc.txt + cartelle di PNG, zip SENZA compressione.
"""
import io, math, os, zipfile
from PIL import Image, ImageChops, ImageDraw, ImageFont

QUI = os.path.dirname(os.path.abspath(__file__))
MARCHIO = Image.open(os.path.join(QUI, "gda-marchio.png")).convert("RGBA")

FONDO = (11, 18, 32)  # #0B1220, il fondo_scuro dell'app e del logo
ORO, NOME = (246, 184, 92), (230, 236, 245)
# 15 fotogrammi al secondo, e un giro di 24: l'animazione gira mentre Android
# si accende, e ogni fotogramma e' un PNG da decodificare (e da tenere in
# memoria come immagine) sul processore del pannello. Per questo il
# fotogramma e' solo il riquadro col disegno, non lo schermo intero: il resto
# lo riempie Android col colore del fondo.
FPS = 15

MODELLI = {
    "86": (480, 480),     # NSPanel Pro 86: 3,95" 480x480
    # NSPanel Pro 120: 4,7". Lo schermo e' 750x1334 di suo, ma il pannello sta
    # in orizzontale e Android lo mostra cosi' anche all'avvio: in verticale
    # l'animazione restava una fascia stretta al centro, tagliata sopra e sotto.
    "120": (1334, 750),
}

def font(size):
    # Inter, il carattere dell'app GdAHome (licenza SIL OFL, OFL-Inter.txt).
    for n in (os.path.join(QUI, "Inter-800.ttf"), "DejaVuSans-Bold.ttf", "/usr/share/fonts/truetype/dejavu/DejaVuSans-Bold.ttf"):
        try: return ImageFont.truetype(n, size)
        except OSError: pass
    return ImageFont.load_default()

def anello(W, H, cx, cy, r, inizio, lunghezza, alfa):
    a = Image.new("RGBA", (W, H), (0, 0, 0, 0))
    d = ImageDraw.Draw(a)
    passi = 24
    for k in range(passi):
        t = k / passi
        col = ORO + (int(255 * alfa * t),)
        s = inizio + lunghezza * t
        d.arc([cx - r, cy - r, cx + r, cy + r], s, s + lunghezza / passi + 1, fill=col, width=max(2, r // 45))
    return a

def scritte(img, W, cy_testo, alfa, sz):
    d = ImageDraw.Draw(img)
    f = font(sz)
    # Il nome si scrive GdAHome: con le sue maiuscole, non tutto maiuscolo.
    testo = "GdAHome"
    w = d.textlength(testo, font=f)
    col = tuple(int(FONDO[i] + (NOME[i] - FONDO[i]) * alfa) for i in range(3))
    d.text(((W - w) / 2, cy_testo), testo, font=f, fill=col)
    oro = tuple(int(FONDO[i] + (ORO[i] - FONDO[i]) * alfa) for i in range(3))
    lw = sz * 2
    d.rectangle([(W - lw) / 2, cy_testo + sz * 1.9, (W + lw) / 2, cy_testo + sz * 1.9 + max(2, sz // 8)], fill=oro)

def disegno(W, H, giro):
    """Il fotogramma intero: lo stesso disegno del logo dell'accensione
    (make_logo.py) su fondo pieno, con l'anello d'oro girato di `giro`
    (0..1). Niente bagliore, niente raggi, niente entrata: dal logo del
    bootloader all'animazione cambia solo l'anello che si mette a girare."""
    img = Image.new("RGBA", (W, H), FONDO + (255,))
    lato = int(min(W, H) * 0.36)
    cx, cy = W // 2, int(H * (0.44 if H > W else 0.42))
    m = MARCHIO.resize((lato, lato), Image.LANCZOS)
    img.alpha_composite(m, (cx - lato // 2, cy - lato // 2))
    r = int(lato * 0.74)
    img.alpha_composite(anello(W, H, cx, cy, r, -90 + 360 * giro, 300, 0.9))
    scritte(img, W, cy + int(lato * 0.95), 1.0, max(16, int(min(W, H) * 0.05)))
    return img.convert("RGB")

def riquadro(W, H):
    """Il pezzo dello schermo dove c'e' qualcosa, centrato sullo schermo
    (Android mette l'animazione al centro e il resto lo riempie col colore
    del fondo scritto in desc.txt). Pari come lo schermo, cosi' combacia al
    pixel con il logo di prima."""
    pieno = disegno(W, H, 0)
    vuoto = Image.new("RGB", (W, H), FONDO)
    x0, y0, x1, y1 = ImageChops.difference(pieno, vuoto).getbbox()
    # Con l'anello pieno (il giro copre tutto il cerchio nei fotogrammi)
    ring = Image.new("RGBA", (W, H), FONDO + (255,))
    lato = int(min(W, H) * 0.36)
    cx, cy = W // 2, int(H * (0.44 if H > W else 0.42))
    ring.alpha_composite(anello(W, H, cx, cy, int(lato * 0.74), -90, 360, 0.9))
    a0, b0, a1, b1 = ImageChops.difference(ring.convert("RGB"), vuoto).getbbox()
    x0, y0, x1, y1 = min(x0, a0), min(y0, b0), max(x1, a1), max(y1, b1)
    m = 8
    mx = max(W // 2 - x0, x1 - W // 2) + m
    my = max(H // 2 - y0, y1 - H // 2) + m
    mx, my = min(mx, W // 2), min(my, H // 2)
    return W // 2 - mx, H // 2 - my, W // 2 + mx, H // 2 + my

def crea(modello, uscita):
    W, H = MODELLI[modello]
    box = riquadro(W, H)
    w, h = box[2] - box[0], box[3] - box[1]
    colore = "#%02X%02X%02X" % FONDO
    n = 24
    with zipfile.ZipFile(uscita, "w", zipfile.ZIP_STORED) as z:
        # Una parte sola, che gira finche' Android e' pronto e si ferma al
        # fotogramma in cui lo e': niente parte d'entrata da finire prima.
        z.writestr("desc.txt", f"{w} {h} {FPS}\np 0 0 part0 {colore}\n")
        for i in range(n):
            buf = io.BytesIO()
            disegno(W, H, i / n).crop(box).save(buf, "PNG", optimize=True)
            z.writestr(f"part0/{i:03d}.png", buf.getvalue())
    print("scritto", uscita, f"{w}x{h} su {W}x{H},", os.path.getsize(uscita) // 1024, "KB")

if __name__ == "__main__":
    for m in MODELLI:
        crea(m, os.path.join(QUI, f"bootanimation-{m}.zip"))
