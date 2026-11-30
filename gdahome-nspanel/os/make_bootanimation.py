#!/usr/bin/env python3
"""
L'animazione d'avvio di GdAHome OS: il logo dell'accensione (make_logo.py)
fermo, e sotto la barra che dice a che punto e' l'accensione.

    python3 make_bootanimation.py                  → bootanimation-86.zip e bootanimation-120.zip
    python3 make_bootanimation.py --app ../../gdahomeapp/app
                                                   → in piu' i disegni per l'app GdAHome Muro

«Metti qualcosa che quando si riavvia fa capire quando si e' riavviato»: una
barra sola, dall'accensione fino alla plancia. La disegnano due programmi —
prima questa animazione, poi l'app GdAHome Muro — e deve sembrare una barra
sola: stesso disegno, stesse misure, stessa curva. Per questo:

  - Il logo e' quello del bootloader, fermo, con l'anello pieno: dal logo
    dell'accensione all'animazione non cambia niente, se non la lineetta
    d'oro sotto il nome che diventa la barra. Niente bagliori, raggi o
    scritte nuove: all'accensione i cambi grafici erano gia' troppi.
  - L'avanzamento segue i secondi dall'accensione, con la stessa curva
    dell'app (`lib/muro/barra_d_avvio.dart`, `avanzamentoDellAccensione`):
        p(t) = 0.9 * (1 - exp(-t / 22))
    L'animazione parte a ~5 s, Android e' pronto a ~22 s (p = 57%), la
    plancia si vede a ~45-48 s (79%). Al 100% ci arriva solo l'app, quando
    la plancia c'e'.
  - Parte 0, suonata una volta: la barra che cresce da t = 5 s a t = 30 s.
    Parte 1, in giro finche' Android non e' pronto (un avvio lento): la barra
    ferma a p(30) e un luccichio leggero che le scorre sopra, per far vedere
    che e' viva. Sono parti «p»: appena Android e' pronto si interrompono.
  - L'app riparte dallo stesso punto e con lo stesso disegno: con `--app`
    questo script le scrive il logo senza la barra (che la barra la disegna
    lei) e la schermata d'avvio di Android (logo e barra a p(22), dove
    l'animazione si e' fermata), e stampa le misure da copiare in
    `barra_d_avvio.dart`.

Formato Android: desc.txt + cartelle di PNG, zip SENZA compressione.

## Il peso
Ogni fotogramma e' il riquadro col disegno, non lo schermo intero: il resto
lo riempie Android col colore del fondo scritto in desc.txt. Ma Android 8.1
a ogni fotogramma ripulisce col fondo TUTTO quello che sta fuori dal
fotogramma (BootAnimation.cpp, `clearReg`): ogni fotogramma deve contenere
tutto il disegno, non solo la barra che cambia. Per stare leggeri:

  - 5 fotogrammi al secondo: la barra si muove di meno di un pixel per
    fotogramma, di piu' non si vedrebbe.
  - PNG a tavolozza (256 colori). Android 8.1 li legge come gli altri: Skia
    li apre in kN32 (SkEncodedInfo::makeImageInfo, kPalette_Color), che e'
    il caso che BootAnimation::initTexture sa caricare. Android 7 li apre
    chiedendo kN32 (SkImageDecoder). Non in scala di grigi: Skia li
    aprirebbe in kGray_8, e initTexture non li caricherebbe.
  - Una tavolozza SOLA per tutti i fotogrammi di un modello, fatta col logo
    e con le sfumature della barra. Con una tavolozza per fotogramma il
    marchio cambierebbe un po' di colore a ogni fotogramma (sfarfallerebbe);
    con la stessa, i pixel del logo sono identici in tutti, e nell'app.
  - Il logo retinato una volta sola (Floyd-Steinberg, `retina`): senza, a
    191 colori i nastri del marchio venivano a chiazze. La barra invece no:
    sta sul fondo pieno, e ogni pixel prende il colore piu' vicino.
  - JPEG no, anche se Skia li aprirebbe: il fondo non uscirebbe esatto, e
    attorno al fotogramma si vedrebbe il riquadro.
Cosi' lo zip del 120 pesa ~5,9 MB (prima, col solo anello che girava, 2,6;
in /system ce ne sono 48 liberi), quello dell'86 ~2,9.
"""
import io, math, os, sys, zipfile
import numpy as np
from PIL import Image, ImageChops, ImageDraw, ImageFont

QUI = os.path.dirname(os.path.abspath(__file__))
MARCHIO = Image.open(os.path.join(QUI, "gda-marchio.png")).convert("RGBA")

FONDO = (11, 18, 32)  # #0B1220, il fondo_scuro dell'app e del logo
ORO, NOME = (246, 184, 92), (230, 236, 245)
ORO_CHIARO = (255, 221, 166)  # #FFDDA6, l'oro chiaro dell'app: il luccichio

FPS = 5
# Secondi dall'accensione: quando parte l'animazione (misurato sul 120) e
# fin dove arriva la parte che cresce.
INIZIO, FINE_CRESCITA = 5.0, 30.0
# Il luccichio della parte 1: attraversa la barra in 12 fotogrammi (2,4 s),
# poi 4 fotogrammi fermi. Gli stessi tempi nell'app.
LUCCICHIO_PASSA, LUCCICHIO_FERMO = 12, 4
# La traccia della barra: l'oro al 20% sul fondo.
TRACCIA = 0.2

MODELLI = {
    "86": (480, 480),     # NSPanel Pro 86: 3,95" 480x480
    # NSPanel Pro 120: 4,7". Lo schermo e' 750x1334 di suo, ma il pannello sta
    # in orizzontale e Android lo mostra cosi' anche all'avvio: in verticale
    # l'animazione restava una fascia stretta al centro, tagliata sopra e sotto.
    "120": (1334, 750),
}


def avanzamento(t):
    """Quanto e' piena la barra a `t` secondi dall'accensione (0..0.9)."""
    return 0.9 * (1 - math.exp(-t / 22))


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

def scritte(img, W, cy_testo, alfa, sz, lineetta=True):
    d = ImageDraw.Draw(img)
    f = font(sz)
    # Il nome si scrive GdAHome: con le sue maiuscole, non tutto maiuscolo.
    testo = "GdAHome"
    w = d.textlength(testo, font=f)
    col = tuple(int(FONDO[i] + (NOME[i] - FONDO[i]) * alfa) for i in range(3))
    d.text(((W - w) / 2, cy_testo), testo, font=f, fill=col)
    # La lineetta d'oro e' del logo del bootloader (make_logo.py); nell'animazione
    # al suo posto c'e' la barra.
    if not lineetta: return
    oro = tuple(int(FONDO[i] + (ORO[i] - FONDO[i]) * alfa) for i in range(3))
    lw = sz * 2
    d.rectangle([(W - lw) / 2, cy_testo + sz * 1.9, (W + lw) / 2, cy_testo + sz * 1.9 + max(2, sz // 8)], fill=oro)


def misure(W, H):
    """Dove sta il disegno: le stesse misure del logo del bootloader."""
    s = min(W, H)
    lato = int(s * 0.36)
    cx, cy = W // 2, int(H * (0.44 if H > W else 0.42))
    sz = max(16, int(s * 0.05))
    return dict(lato=lato, cx=cx, cy=cy, r=int(lato * 0.74), sz=sz, testo=cy + int(lato * 0.95))


def barra(W, H):
    """La barra in pixel interi (x0, y0, x1, y1), dove nel logo c'era la
    lineetta d'oro: larga il 24% del lato corto (poco meno del nome, 4,8 volte
    il carattere), alta l'1,8% con le punte tonde. Larga e alta pari, cosi'
    sta al centro al pixel. Sul 120 180x14, sull'86 116x8: da un paio di
    metri, oro sul blu notte, si legge."""
    m = misure(W, H)
    s = min(W, H)
    larga, alta = 2 * round(s * 0.12), 2 * round(s * 0.009)
    yc = m["testo"] + 2 * m["sz"]
    return m["cx"] - larga // 2, yc - alta // 2, m["cx"] + larga // 2, yc + alta // 2


def logo(W, H, lineetta=False):
    """Il logo dell'accensione su fondo pieno: marchio, anello pieno, nome.
    Lo stesso di make_logo.py (che ha anche la lineetta)."""
    m = misure(W, H)
    img = Image.new("RGBA", (W, H), FONDO + (255,))
    lato, cx, cy = m["lato"], m["cx"], m["cy"]
    mm = MARCHIO.resize((lato, lato), Image.LANCZOS)
    img.alpha_composite(mm, (cx - lato // 2, cy - lato // 2))
    img.alpha_composite(anello(W, H, cx, cy, m["r"], -90, 360, 0.9))
    scritte(img, W, m["testo"], 1.0, m["sz"], lineetta=lineetta)
    return img.convert("RGB")


def luce(x, centro, mezza):
    """Il luccichio: una gobba morbida (coseno rialzato) larga 2*mezza."""
    d = abs(x - centro)
    return 0.0 if d >= mezza else 0.5 * (1 + math.cos(math.pi * d / mezza))


def luccichio_al(fase, x0, piena, mezza):
    """Dove sta il centro del luccichio a `fase` (0..1 della passata): entra
    da sinistra fuori dalla parte piena ed esce a destra."""
    return x0 - mezza + fase * (piena + 2 * mezza)


SOPRA = 8  # quante volte piu' fine si calcola la copertura dei bordi

def copertura(w, h, rett, raggio):
    """Quanto di ogni pixel copre un rettangolo dai bordi tondi (0..1),
    calcolato 8x8 volte piu' fine: come l'antialiasing di Skia nell'app."""
    big = Image.new("L", (w * SOPRA, h * SOPRA), 0)
    x0, y0, x1, y1 = (v * SOPRA for v in rett)
    if x1 > x0:
        ImageDraw.Draw(big).rounded_rectangle([x0, y0, x1 - 1, y1 - 1], radius=raggio * SOPRA, fill=255)
    return big.reduce(SOPRA)


def disegna_barra(img, W, H, p, fase=None):
    """La barra piena a `p` (0..1) sopra `img`; con `fase` (0..1) anche il
    luccichio a quel punto della sua passata. Come la disegna l'app: la
    traccia, l'oro al 20% sul fondo; sopra la parte piena, d'oro, con le
    punte tonde anche lei (mai piu' corta di quanto e' alta)."""
    x0, y0, x1, y1 = barra(W, H)
    larga, alta = x1 - x0, y1 - y0
    piena = max(alta, p * larga)
    # Un pixel di margine attorno: la copertura dei bordi.
    bx0, by0 = x0 - 1, y0 - 1
    w, h = larga + 2, alta + 2
    tr = copertura(w, h, (1, 1, 1 + larga, 1 + alta), alta / 2)
    pi = copertura(w, h, (1, 1, 1 + piena, 1 + alta), alta / 2)
    mezza = larga * 0.12
    pezzo = img.crop((bx0, by0, bx0 + w, by0 + h))
    px, ptr, ppi = pezzo.load(), tr.load(), pi.load()
    for j in range(h):
        for i in range(w):
            c = px[i, j]
            a = ptr[i, j] / 255 * TRACCIA
            c = tuple(c[k] + (ORO[k] - c[k]) * a for k in range(3))
            b = ppi[i, j] / 255
            if b > 0:
                oro = ORO
                if fase is not None:
                    # Al centro del pixel, come un gradiente di Skia.
                    l = luce(bx0 + i + 0.5, luccichio_al(fase, x0, piena, mezza), mezza)
                    oro = tuple(ORO[k] + (ORO_CHIARO[k] - ORO[k]) * l for k in range(3))
                c = tuple(c[k] + (oro[k] - c[k]) * b for k in range(3))
            px[i, j] = tuple(int(round(v)) for v in c)
    img.paste(pezzo, (bx0, by0))
    return img


def disegno(W, H, p, fase=None):
    """Lo schermo intero: il logo fermo e la barra a `p`."""
    return disegna_barra(logo(W, H), W, H, p, fase)


def riquadro(W, H):
    """Il pezzo dello schermo dove c'e' qualcosa, centrato sullo schermo
    (Android mette l'animazione al centro e il resto lo riempie col colore
    del fondo scritto in desc.txt). Pari come lo schermo, cosi' combacia al
    pixel con il logo di prima."""
    pieno = disegno(W, H, 1.0)
    vuoto = Image.new("RGB", (W, H), FONDO)
    x0, y0, x1, y1 = ImageChops.difference(pieno, vuoto).getbbox()
    m = 8
    mx = max(W // 2 - x0, x1 - W // 2) + m
    my = max(H // 2 - y0, y1 - H // 2) + m
    mx, my = min(mx, W // 2), min(my, H // 2)
    return W // 2 - mx, H // 2 - my, W // 2 + mx, H // 2 + my


def tavolozza(W, H, box):
    """La tavolozza di un modello: il fondo esatto, 191 colori per il logo e
    64 per le sfumature della barra (fondo, traccia, oro, oro chiaro)."""
    base = logo(W, H).crop(box)
    q = base.quantize(colors=191, method=Image.Quantize.MEDIANCUT, kmeans=3, dither=Image.Dither.NONE)
    colori = [FONDO]
    tav = q.getpalette()[: 191 * 3]
    colori += [tuple(tav[i:i + 3]) for i in range(0, len(tav), 3)]
    traccia = tuple(int(round(FONDO[k] + (ORO[k] - FONDO[k]) * TRACCIA)) for k in range(3))
    def rampa(a, b, n):
        return [tuple(int(round(a[k] + (b[k] - a[k]) * i / n)) for k in range(3)) for i in range(1, n)]
    colori += rampa(FONDO, traccia, 10) + rampa(traccia, ORO, 20) + rampa(FONDO, ORO, 12)
    colori += rampa(ORO, ORO_CHIARO, 10) + rampa(traccia, ORO_CHIARO, 8) + [traccia, ORO, ORO_CHIARO]
    colori = colori[:256]
    colori += [FONDO] * (256 - len(colori))
    t = Image.new("P", (1, 1))
    t.putpalette([v for c in colori for v in c])
    return t


def retina(img, tav):
    """Il logo coi colori della tavolozza, con la retinatura di
    Floyd-Steinberg: senza, le sfumature del marchio (i nastri d'argento,
    l'alone) a 191 colori venivano a chiazze. Si fa una volta per modello, e
    il logo e' lo stesso in tutti i fotogrammi (e nell'app): la retinatura
    non si muove. Il fondo resta fondo pieno, senza puntini: l'errore non ci
    passa sopra."""
    a = np.asarray(img, dtype=np.float64).copy()
    h, w, _ = a.shape
    colori = np.array(tav.getpalette()[: 256 * 3], dtype=np.float64).reshape(-1, 3)
    fondo = np.all(np.asarray(img) == FONDO, axis=2)
    indici = np.zeros((h, w), dtype=np.uint8)
    for y in range(h):
        for x in range(w):
            if fondo[y, x]:
                continue
            v = np.clip(a[y, x], 0, 255)
            i = int(((colori - v) ** 2).sum(axis=1).argmin())
            indici[y, x] = i
            e = v - colori[i]
            if x + 1 < w and not fondo[y, x + 1]: a[y, x + 1] += e * 7 / 16
            if y + 1 < h:
                if x > 0 and not fondo[y + 1, x - 1]: a[y + 1, x - 1] += e * 3 / 16
                if not fondo[y + 1, x]: a[y + 1, x] += e * 5 / 16
                if x + 1 < w and not fondo[y + 1, x + 1]: a[y + 1, x + 1] += e * 1 / 16
    out = Image.fromarray(indici, "P")
    out.putpalette(tav.getpalette()[: 256 * 3])
    return out


def mappa(img, tav):
    """L'immagine coi colori della tavolozza: a ogni pixel il colore piu'
    vicino, quello vero. Non `quantize(palette=...)` di PIL, che cerca il
    vicino in una tabella approssimata: il fondo #0B1220 finiva su un altro
    blu, e attorno al fotogramma si vedeva il riquadro."""
    pezzo = np.asarray(img, dtype=np.int32)
    colori = np.array(tav.getpalette()[: 256 * 3], dtype=np.int32).reshape(-1, 3)
    chiavi = (pezzo[..., 0] << 16) | (pezzo[..., 1] << 8) | pezzo[..., 2]
    uniche, dove = np.unique(chiavi, return_inverse=True)
    rgb = np.stack([(uniche >> 16) & 255, (uniche >> 8) & 255, uniche & 255], axis=1)
    # A pari distanza vince il primo: il fondo e' il primo.
    distanze = ((rgb[:, None, :] - colori[None, :, :]) ** 2).sum(axis=2)
    indici = distanze.argmin(axis=1).astype(np.uint8)[dove.reshape(-1)].reshape(chiavi.shape)
    out = Image.fromarray(indici, "P")
    out.putpalette(tav.getpalette()[: 256 * 3])
    return out


def fotogramma(img, box, tav, logo_q, W, H):
    """Il riquadro, coi colori della tavolozza del modello: il logo gia'
    retinato (`logo_q`, lo stesso in tutti i fotogrammi) e sopra il pezzo
    della barra, che sta sul fondo pieno, sotto il nome, e si passa alla
    tavolozza senza retinatura."""
    x0, y0, x1, y1 = barra(W, H)
    pezzo = (x0 - 2, y0 - 2, x1 + 2, y1 + 2)
    out = logo_q.copy()
    out.paste(mappa(img.crop(pezzo), tav), (pezzo[0] - box[0], pezzo[1] - box[1]))
    return out


def metti(z, nome, dati):
    """Un file nello zip, SENZA compressione e con una data fissa: lo stesso
    disegno fa lo stesso zip, e l'add-on (che confronta l'impronta con quello
    sul pannello) non lo ricopia per niente."""
    info = zipfile.ZipInfo(nome, date_time=(1980, 1, 1, 0, 0, 0))
    info.compress_type = zipfile.ZIP_STORED
    z.writestr(info, dati)


def png(img):
    buf = io.BytesIO()
    img.save(buf, "PNG", optimize=True)
    return buf.getvalue()


def parti(W, H):
    """I fotogrammi: (cartella, [(p, fase)])."""
    n0 = round((FINE_CRESCITA - INIZIO) * FPS)
    cresce = [(avanzamento(INIZIO + i / FPS), None) for i in range(n0)]
    ferma = avanzamento(FINE_CRESCITA)
    giro = [(ferma, i / LUCCICHIO_PASSA if i < LUCCICHIO_PASSA else None)
            for i in range(LUCCICHIO_PASSA + LUCCICHIO_FERMO)]
    return [("part0", cresce), ("part1", giro)]


def crea(modello, uscita):
    W, H = MODELLI[modello]
    box = riquadro(W, H)
    tav = tavolozza(W, H, box)
    w, h = box[2] - box[0], box[3] - box[1]
    colore = "#%02X%02X%02X" % FONDO
    base = logo(W, H)
    logo_q = retina(base.crop(box), tav)
    with zipfile.ZipFile(uscita, "w", zipfile.ZIP_STORED) as z:
        # Parte 0 una volta (la barra che cresce), poi la parte 1 in giro (la
        # barra ferma che luccica). «p»: tutte e due si fermano appena
        # Android e' pronto, al fotogramma in cui lo e'.
        metti(z, "desc.txt", f"{w} {h} {FPS}\np 1 0 part0 {colore}\np 0 0 part1 {colore}\n")
        for cartella, quadri in parti(W, H):
            for i, (p, fase) in enumerate(quadri):
                img = disegna_barra(base.copy(), W, H, p, fase)
                metti(z, f"{cartella}/{i:03d}.png", png(fotogramma(img, box, tav, logo_q, W, H)))
    print("scritto", uscita, f"{w}x{h} su {W}x{H},", os.path.getsize(uscita) // 1024, "KB")
    return box, tav, logo_q


# Dove l'animazione si e' fermata, di solito: Android e' pronto a ~22 s. La
# schermata d'avvio di Android dell'app (prima del primo fotogramma di
# Flutter) mostra la barra li'.
PRONTO = 22.0

def per_l_app(modello, box, tav, logo_q, app):
    """I disegni per GdAHome Muro: il logo senza barra (`assets/caricamento/`) e la
    schermata d'avvio di Android (`res/drawable-*-nodpi/avvio_muro.png`).
    Stessa tavolozza dell'animazione: i pixel del logo sono gli stessi."""
    W, H = MODELLI[modello]
    senza = logo_q
    # Nella cartella delle immagini dell'attesa, che l'app ha gia' fra le sue.
    senza.save(os.path.join(app, "assets", "caricamento", f"muro-{modello}.png"), "PNG", optimize=True)
    # La schermata d'avvio: il 120 e' «long» (largo), l'86 no; quella senza
    # qualificatore e' dell'86, che va bene anche per uno schermo sconosciuto.
    res = "drawable-long-nodpi" if modello == "120" else "drawable-nodpi"
    os.makedirs(os.path.join(app, "android", "app", "src", "muro", "res", res), exist_ok=True)
    avvio = fotogramma(disegno(W, H, avanzamento(PRONTO)), box, tav, logo_q, W, H)
    avvio.save(os.path.join(app, "android", "app", "src", "muro", "res", res, "avvio_muro.png"), "PNG", optimize=True)
    x0, y0, x1, y1 = barra(W, H)
    print(f"  {modello}: schermo {W}x{H}, riquadro {box}, barra {(x0, y0, x1, y1)} -> nel riquadro "
          f"Rect.fromLTRB({x0 - box[0]}, {y0 - box[1]}, {x1 - box[0]}, {y1 - box[1]})")


if __name__ == "__main__":
    app = sys.argv[sys.argv.index("--app") + 1] if "--app" in sys.argv else None
    for m in MODELLI:
        box, tav, logo_q = crea(m, os.path.join(QUI, f"bootanimation-{m}.zip"))
        if app: per_l_app(m, box, tav, logo_q, app)
