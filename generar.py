#!/usr/bin/env python3
"""Regenera index.html con las ofertas actuales de nolodejesescapar.com.

Recoge datos de oferta (producto, precio orientativo del título, tienda
y enlace a la tienda) y enlaza la foto destacada del producto. No copia
descripciones. Prueba, en orden: API REST de WordPress, RSS y portada.
"""
import html
import json
import re
import statistics
import sys
import urllib.error
import urllib.parse
import urllib.request
import xml.etree.ElementTree as ET
from datetime import date, datetime, timedelta
from pathlib import Path
from zoneinfo import ZoneInfo

BASE = "https://nolodejesescapar.com"
UA = {"User-Agent": "MerkeMerke/1.0 (+https://merkemerke.com/)"}
OUT = Path(__file__).with_name("index.html")
MAX_OFERTAS = 80


def get(url):
    req = urllib.request.Request(url, headers=UA)
    with urllib.request.urlopen(req, timeout=30) as r:
        return r.read().decode("utf-8", "replace")


def robots_permite(ruta):
    try:
        txt = get(BASE + "/robots.txt")
    except Exception:
        return True
    agente = None
    for linea in txt.splitlines():
        linea = linea.split("#", 1)[0].strip()
        if not linea:
            continue
        clave, _, valor = linea.partition(":")
        clave, valor = clave.strip().lower(), valor.strip()
        if clave == "user-agent":
            agente = valor
        elif clave == "disallow" and agente == "*" and valor and ruta.startswith(valor):
            return False
    return True


def limpia(titulo):
    t = html.unescape(re.sub(r"<[^>]+>", "", titulo or "")).strip()
    t = re.sub(r"^(¡)?(Ofertón|Chollo|Rebaja|Descuento|Preciazo|Gangazo|Chollazo)"
               r"(\s+(Amazon|AliExpress|MediaMarkt|PcComponentes|Xiaomi))?\s*!\s*", "", t, flags=re.I)
    return t


def precio(titulo):
    m = re.findall(r"(\d{1,3}(?:\.\d{3})*(?:,\d{1,2})?|\d+(?:,\d{1,2})?)\s*€", titulo)
    if not m:
        return None
    try:
        return float(m[0].replace(".", "").replace(",", "."))
    except ValueError:
        return None


TIENDAS_DOMINIO = [
    ("amazon.", "Amazon"), ("amzn.", "Amazon"),
    ("aliexpress.", "AliExpress"), ("s.click.aliexpress", "AliExpress"),
    ("pccomponentes.", "PcComponentes"), ("mediamarkt.", "MediaMarkt"),
    ("mi.com", "Xiaomi"), ("xiaomi.", "Xiaomi"), ("miravia.", "Miravia"),
    ("elcorteingles.", "El Corte Inglés"), ("carrefour.", "Carrefour"),
    ("lidl.", "Lidl"), ("fnac.", "Fnac"), ("worten.", "Worten"),
    ("ebay.", "eBay"), ("temu.", "Temu"), ("shein.", "SHEIN"),
    ("decathlon.", "Decathlon"), ("ikea.", "IKEA"),
    ("leroymerlin.", "Leroy Merlin"), ("alcampo.", "Alcampo"),
    ("eroski.", "Eroski"), ("phonehouse.", "Phone House"),
    ("samsung.", "Samsung"), ("apple.", "Apple"), ("lg.", "LG"),
    ("sony.", "Sony"), ("movistar.", "Movistar"), ("orange.", "Orange"),
    ("vodafone.", "Vodafone"), ("yoigo.", "Yoigo"), ("digi.", "Digi"),
    ("coolmod.", "Coolmod"), ("aussar.", "Aussar"), ("neobyte.", "Neobyte"),
    ("ldlc.", "LDLC"), ("alternate.", "Alternate"), ("caseking.", "Caseking"),
    ("cex.", "CeX"), ("game.", "GAME"), ("xtralife.", "Xtralife"),
    ("banggood.", "Banggood"), ("gearbest.", "Gearbest"),
    ("dhgate.", "DHgate"), ("wish.", "Wish"), ("etsy.", "Etsy"),
    ("alibaba.", "Alibaba"), ("taobao.", "Taobao"),
]


def tienda(enlace, titulo="", categorias=""):
    # Redirecciones de afiliación: la tienda va en la URL destino embebida.
    destino = urllib.parse.unquote(enlace or "")
    m = re.search(r"https?://[^\s\"'()]+", destino.split("url(", 1)[-1]) if "url(" in destino else None
    if m:
        destino = m.group(0)
    else:
        qs = urllib.parse.parse_qs(urllib.parse.urlparse(enlace or "").query)
        for clave in ("url", "u", "ued", "destination", "target"):
            if qs.get(clave):
                destino = qs[clave][0]
                break
    dominio = urllib.parse.urlparse(destino).netloc.lower()
    if any(x in dominio for x in ("tradedoubler", "tradetracker", "awin1", "admitad")):
        dominio = ""
    for clave, nombre in TIENDAS_DOMINIO:
        if clave in dominio:
            return nombre
    if dominio:
        etiqueta = dominio.removeprefix("www.").split(".")[0]
        if etiqueta:
            return etiqueta.capitalize()
    texto = (titulo + " " + categorias).lower()
    for nombre in ("AliExpress", "Amazon", "MediaMarkt", "PcComponentes",
                   "Xiaomi", "Miravia", "El Corte Inglés", "Carrefour", "Lidl"):
        if nombre.lower() in texto:
            return nombre
    return "Tienda"


def categoria(titulo):
    """Categorías de regalo: para quién o qué tipo de regalo es."""
    t = titulo.lower()
    reglas = [
        ("Niños", r"lego|juguete|peluche|muñeca|juego de mesa|puzzle|niños|niñas|bebé|infantil|calendario de adviento"),
        ("Para ella", r"mujer|para ella|vestido|falda|bikini|sujetador|bolso|maquillaje|crema|sérum|serum|plancha de pelo|secador|perfume|ramo|flores"),
        ("Para él", r"hombre|para él|afeitadora|maquinilla|colonia|cartera|monedero|gorra|bufanda|guantes"),
        ("Hogar", r"robot|aspirador|freidora|calefactor|hidrolimpiadora|enchuf|limpiacristales|cadenas de nieve|cama|colchón|sofá|silla|mesa|lámpara|taladro|herramienta|pistola de aire|cocina|cafetera|batidora|microondas|chocolate|vino|cerveza"),
        ("Deporte", r"cuerda para saltar|mancuernas|pesas|yoga|esterilla|balón|balon|raqueta|tienda de campaña|senderismo|camping|patinete|bicicleta|ebike|scooter|zapatillas"),
        ("Ropa", r"camiseta|pantalón|pantalon|zapatos|chaqueta|abrigo|sudadera|jersey|calcetines|ropa interior|bañador|mochila|gafas de sol"),
        ("Tech", r"redmi|iphone|pixel|galaxy|poco|smartphone|móvil|oneplus|nothing phone|smart tv|televisor|\btv\b|qled|oled|auricular|altavoz|barra de sonido|airpods|buds|portátil|monitor|ssd|teclado|ratón|mini pc|ordenador|tablet|ipad|nintendo|playstation|ps5|xbox|consola|videojuego|cockpit|smartwatch|reloj|pulsera|airtag|cepillo de dientes|masajeador"),
    ]
    for nombre, patron in reglas:
        if re.search(patron, t):
            return nombre
    return "Tech"


def etiquetas(titulo):
    """Etiquetas múltiples para el buscador inteligente local."""
    t = titulo.lower()
    tg = set()
    cats = {
        "ropa": r"camiseta|pantalón|pantalon|chaqueta|abrigo|sudadera|jersey|vestido|falda|zapatillas|zapatos|calcetines|gorra|bufanda|guantes|bañador|bikini|mochila|bolso|cartera",
        "tech": r"smartphone|móvil|iphone|galaxy|redmi|auricular|altavoz|smart tv|televisor|portátil|tablet|consola|nintendo|playstation|xbox|smartwatch|monitor|teclado|ratón|ssd|airpods|buds",
        "hogar": r"robot|aspirador|freidora|cafetera|batidora|lámpara|colchón|sofá|silla|mesa|cocina|enchuf|calefactor|taladro|herramienta",
        "deporte": r"mancuernas|pesas|yoga|esterilla|balón|raqueta|bicicleta|patinete|scooter|senderismo|camping|zapatillas",
        "belleza": r"maquillaje|crema|sérum|serum|perfume|colonia|plancha de pelo|secador|afeitadora|cepillo de dientes",
        "juguetes": r"lego|juguete|peluche|muñeca|juego de mesa|puzzle|calendario de adviento",
        "libros": r"libro|ebook|kindle|cómic|novela",
        "comida": r"chocolate|vino|cerveza|café|jamón|queso",
    }
    for nombre, patron in cats.items():
        if re.search(patron, t):
            tg.add("cat:" + nombre)
    # Destinatarios concretos por tipo de producto: cada oferta lleva al
    # menos uno plausible, no solo cuando el título lo dice expresamente.
    dest = set()

    def para(*quienes):
        dest.update(quienes)

    if re.search(r"niños|niñas|infantil|bebé|juguete|peluche|muñeca|"
                 r"coche teledirigido|kit de montaje.*robot|"
                 r"calendario de adviento", t):
        para("ninos")
    if re.search(r"\blego\b|juego de mesa|puzzle", t):
        para("ninos", "hermano", "hermana")
    if re.search(r"madre|mamá|para ella|mujer|vestido|falda|bikini|"
                 r"sujetador|bolso|maquillaje|plancha de pelo|secador|"
                 r"perfume|monedero de mujer", t):
        para("hermana", "madre", "pareja-mujer")
    if re.search(r"crema|sérum|serum|ramo|flores|masajeador", t):
        para("hermana", "madre", "abuela", "pareja-mujer")
    if re.search(r"padre|papá|para él|hombre|afeitadora|colonia", t):
        para("hermano", "padre", "pareja-hombre")
    if re.search(r"maquinilla|cartera|gorra|bufanda|guantes", t):
        para("hermano", "padre", "abuelo", "pareja-hombre")
    if re.search(r"hermana", t):
        para("hermana")
    if re.search(r"hermano", t):
        para("hermano")
    if re.search(r"abuela", t):
        para("abuela")
    if re.search(r"abuelo", t):
        para("abuelo")
    if re.search(r"novia|esposa", t):
        para("pareja-mujer")
    if re.search(r"novio|esposo|marido", t):
        para("pareja-hombre")
    # Por tipo de producto, aunque el título no nombre a nadie.
    if re.search(r"nintendo|playstation|ps5|xbox|videojuego|juegos|"
                 r"monitor gaming|ratón|cockpit|torre gamdias|procesador|"
                 r"disco duro|mini pc", t):
        para("hermano", "hermana", "pareja-hombre", "pareja-mujer")
    if re.search(r"auricular|altavoz|smartphone|móvil|iphone|galaxy|redmi|"
                 r"oneplus|pixel|portátil|tablet|ipad|smartwatch|reloj|"
                 r"pulsera|airtag|monitor|teclado", t):
        para("hermano", "hermana", "padre", "madre",
             "pareja-hombre", "pareja-mujer")
    if re.search(r"smart tv|televisor|\btv\b|qled|oled|barra de sonido|"
                 r"fire tv|ring intercom|cámara.*casa|enchuf", t):
        para("padre", "madre", "abuelo", "abuela",
             "pareja-hombre", "pareja-mujer")
    if re.search(r"robot aspirador|aspirador|freidora|cafetera|batidora|"
                 r"microondas|cocina|calefactor|lámpara|colchón|cama|sofá|"
                 r"silla|mesa|limpiacristales|hidrolimpiadora", t):
        para("madre", "padre", "abuela", "abuelo",
             "pareja-hombre", "pareja-mujer")
    if re.search(r"taladro|herramienta|pistola de aire|baliza|cadenas de nieve|"
                 r"cámara de coche", t):
        para("padre", "hermano", "abuelo", "pareja-hombre")
    if re.search(r"patinete|scooter|bicicleta|ebike|cuerda para saltar|"
                 r"mancuernas|pesas|yoga|esterilla|balón|raqueta|"
                 r"senderismo|camping|zapatillas", t):
        para("hermano", "hermana", "pareja-hombre", "pareja-mujer")
    if re.search(r"cepillo de dientes|cortaúñas|masajeador", t):
        para("madre", "padre", "abuela", "abuelo",
             "hermana", "hermano", "pareja-mujer", "pareja-hombre")
    if re.search(r"camiseta|pantalón|pantalon|chaqueta|abrigo|sudadera|"
                 r"jersey|zapatos|calcetines|bañador|mochila|gafas de sol", t):
        para("hermano", "hermana", "pareja-hombre", "pareja-mujer")
    if re.search(r"libro|ebook|kindle|cómic|novela|chocolate|vino|cerveza|"
                 r"café|jamón|queso", t):
        para("padre", "madre", "abuelo", "abuela",
             "pareja-hombre", "pareja-mujer")
    if not dest:
        # Respaldo por categoría: ninguna oferta queda sin destinatario.
        respaldo = {
            "Niños": ("ninos",),
            "Para ella": ("hermana", "madre", "pareja-mujer"),
            "Para él": ("hermano", "padre", "pareja-hombre"),
            "Hogar": ("madre", "padre", "pareja-mujer", "pareja-hombre"),
            "Deporte": ("hermano", "hermana", "pareja-hombre", "pareja-mujer"),
            "Ropa": ("hermano", "hermana", "pareja-hombre", "pareja-mujer"),
            "Tech": ("hermano", "hermana", "pareja-hombre", "pareja-mujer"),
        }
        para(*respaldo.get(categoria(titulo), respaldo["Tech"]))
    tg.update("dest:" + quien for quien in dest)
    femeninos = {"hermana", "madre", "abuela", "pareja-mujer"}
    masculinos = {"hermano", "padre", "abuelo", "pareja-hombre"}
    if dest & femeninos:
        tg.add("dest:ella")
    if dest & masculinos:
        tg.add("dest:el")
    if dest & femeninos and dest & masculinos:
        tg.add("dest:unisex")
    if "ninos" in dest:
        tg.add("edad:infantil")
    if dest - {"ninos"}:
        tg.add("edad:adulto")
    if not any(x.startswith("edad:") for x in tg):
        tg.add("edad:adulto")
    intereses = {
        "deportista": r"patinete|scooter|bicicleta|ebike|cuerda para saltar|mancuernas|pesas|yoga|esterilla|balón|raqueta|senderismo|camping|zapatillas|smartwatch|pulsera",
        "friki": r"lego|nintendo|playstation|ps5|xbox|videojuego|juegos|consola|cockpit|monitor gaming|torre gamdias|procesador|mini pc|disco duro|batmóvil|dc comics|super mario|zelda|cyberpunk|alan wake|resident evil|ea sports|puzzle|juego de mesa",
        "motor": r"coche|baliza|cadenas de nieve|patinete|scooter",
        "musica": r"auricular|altavoz|barra de sonido|guitarra|piano",
        "cocina": r"freidora|cafetera|batidora|cocina|microondas|chocolate|vino|cerveza|café|jamón|queso",
        "lectura": r"libro|kindle|ebook|cómic|novela",
        "gaming": r"nintendo|playstation|ps5|xbox|consola|videojuego|juegos|cockpit|teclado|ratón|monitor gaming|torre gamdias|procesador",
        "belleza": r"maquillaje|crema|sérum|serum|perfume|colonia|plancha de pelo|secador|afeitadora|maquinilla|cepillo de dientes|masajeador|cortaúñas",
        "hogar": r"robot aspirador|aspirador|enchuf|calefactor|lámpara|colchón|cama|sofá|silla|mesa|limpiacristales|hidrolimpiadora|taladro|herramienta|ring intercom|fire tv",
        "tech": r"smartphone|móvil|iphone|galaxy|redmi|oneplus|pixel|auricular|altavoz|smart tv|televisor|\btv\b|qled|oled|portátil|tablet|ipad|consola|nintendo|playstation|xbox|smartwatch|monitor|teclado|ratón|ssd|airpods|buds|mini pc|procesador|disco duro|airtag|enchuf|ring",
        "ropa": r"camiseta|pantalón|pantalon|chaqueta|abrigo|sudadera|jersey|vestido|falda|zapatillas|zapatos|calcetines|gorra|bufanda|guantes|bañador|bikini|mochila|bolso|cartera|monedero|gafas de sol",
        "fitness": r"mancuernas|pesas|yoga|esterilla|smartwatch|pulsera|cuerda para saltar",
    }
    for nombre, patron in intereses.items():
        if re.search(patron, t):
            tg.add("int:" + nombre)
    for palabra in re.findall(r"[a-záéíóúñ]{4,}", t):
        tg.add("kw:" + palabra)
    return sorted(tg)


def limpia_afiliacion(url):
    u = urllib.parse.urlparse(url)
    qs = {k: v for k, v in urllib.parse.parse_qs(u.query).items()
          if k not in ("tag", "linkCode", "awc", "origin")
          and not k.startswith(("utm_", "sv_", "sv1"))}
    return urllib.parse.urlunparse(u._replace(query=urllib.parse.urlencode(qs, doseq=True)))


_cache_redirecciones = {}


def resuelve_redireccion(url):
    if url in _cache_redirecciones:
        return _cache_redirecciones[url]

    class SinRedireccion(urllib.request.HTTPRedirectHandler):
        def redirect_request(self, *args, **kwargs):
            return None
    try:
        req = urllib.request.Request(url, headers=UA, method="GET")
        with urllib.request.build_opener(SinRedireccion).open(req, timeout=15) as r:
            destino = r.headers.get("Location", "") or url
    except urllib.error.HTTPError as e:
        destino = e.headers.get("Location", "") or url
    except Exception:
        destino = url
    _cache_redirecciones[url] = destino
    return destino


def enlace_tienda(contenido):
    """Primer enlace externo (a la tienda) del contenido, sin afiliación ajena."""
    for href in re.findall(r'href="([^"]+)"', contenido or ""):
        href = html.unescape(href).strip()
        if not href.startswith("http") or "nolodejesescapar.com" in href:
            continue
        u = urllib.parse.urlparse(href)
        qs = urllib.parse.parse_qs(u.query)
        for clave in ("ued", "url", "u"):
            if qs.get(clave) and qs[clave][0].startswith("http"):
                return limpia_afiliacion(qs[clave][0])
        if "url(" in href:
            m = re.search(r"url\((https?%3A[^)]+)\)", href)
            if m:
                return limpia_afiliacion(urllib.parse.unquote(m.group(1)))
        if any(x in u.netloc for x in ("awin1.com", "tradedoubler.com", "tradetracker.net", "admitad.com")):
            return limpia_afiliacion(resuelve_redireccion(href))
        return limpia_afiliacion(href)
    return ""


def imagen_en_contenido(contenido):
    """Primera foto de producto del contenido (src o data-src)."""
    for m in re.finditer(r'<img[^>]+(?:src|data-src)="([^"]+)"', contenido or ""):
        url = html.unescape(m.group(1)).strip()
        if url.startswith("http") and not re.search(r"logo|avatar|icon|sprite|emoji", url, re.I):
            return url
    return ""


def desde_rss():
    if not robots_permite("/feed/"):
        return []
    raiz = ET.fromstring(get(BASE + "/feed/"))
    ofertas = []
    for item in raiz.iter("item"):
        titulo = item.findtext("title", "")
        enlace = item.findtext("link", "")
        fecha = item.findtext("pubDate", "")
        cats = " ".join(c.text or "" for c in item.findall("category"))
        contenido = ""
        imagen = ""
        for hijo in item:
            if hijo.tag.endswith("}encoded"):
                contenido = hijo.text or ""
            elif hijo.tag.endswith("}content") and hijo.get("url"):
                imagen = hijo.get("url")
        ofertas.append((titulo, enlace_tienda(contenido), fecha, cats,
                        imagen or imagen_en_contenido(contenido)))
    return ofertas


def imagen_destacada(d):
    """Foto destacada del post vía _embed, en tamaño medio si existe."""
    medios = (d.get("_embedded") or {}).get("wp:featuredmedia") or []
    for medio in medios:
        if not isinstance(medio, dict):
            continue
        tamanos = (medio.get("media_details") or {}).get("sizes") or {}
        for clave in ("medium", "medium_large", "large", "thumbnail"):
            url = (tamanos.get(clave) or {}).get("source_url")
            if url:
                return url
        if medio.get("source_url"):
            return medio["source_url"]
    return ""


def desde_wp_api():
    if not robots_permite("/wp-json/"):
        return []
    datos = json.loads(get(BASE + "/wp-json/wp/v2/posts?per_page=100"
                           "&_embed=wp:featuredmedia"
                           "&_fields=title,link,date,content,featured_media,_links,_embedded"))
    ofertas = []
    for d in datos:
        contenido = d.get("content", {}).get("rendered", "")
        ofertas.append((d["title"]["rendered"], enlace_tienda(contenido),
                        d.get("date", ""), "",
                        imagen_destacada(d) or imagen_en_contenido(contenido)))
    return ofertas


def desde_portada():
    pagina = get(BASE + "/")
    vistos, ofertas = set(), []
    for enlace, titulo in re.findall(
            r'href="(https://nolodejesescapar\.com/[^"#]+/)"[^>]*>(?:<[^>]+>)*\s*([^<]{10,})', pagina):
        titulo = html.unescape(titulo).strip()
        if enlace in vistos or "€" not in titulo:
            continue
        vistos.add(enlace)
        ofertas.append((titulo, "", "", "", ""))
    return ofertas


def recoge():
    errores = []
    for nombre, fn in (("WP API", desde_wp_api), ("RSS", desde_rss), ("portada", desde_portada)):
        try:
            crudas = fn()
        except Exception as e:  # noqa: BLE001
            errores.append(f"{nombre}: {e}")
            continue
        ofertas = []
        for titulo, enlace, fecha, cats, imagen in crudas:
            p = precio(titulo)
            if p is None or not enlace:
                continue
            nombre_tienda = tienda(enlace, titulo, cats)
            clave, ambigua = clave_producto(enlace, nombre_tienda, titulo)
            ofertas.append({
                "n": limpia(titulo), "c": categoria(titulo),
                "t": nombre_tienda, "p": p, "u": enlace,
                "f": fecha[:10], "i": imagen, "tg": etiquetas(titulo),
                "_k": clave, "_amb": ambigua,
            })
        if ofertas:
            print(f"Fuente usada: {nombre} ({len(ofertas)} ofertas con precio)")
            return ofertas[:MAX_OFERTAS]
        errores.append(f"{nombre}: sin ofertas con precio")
    raise SystemExit("No se pudieron recoger ofertas. " + "; ".join(errores))


# --- Histórico de precios y distintivos -------------------------------------
# Una observación por producto y día (el precio más bajo del día) en
# historico_precios.json. Precio base y precio con cupón se guardan por
# separado y no se mezclan en el mismo mínimo. Los distintivos se calculan
# contra el histórico anterior a hoy: mínimo visto (≥3 días previos),
# habitual = mediana de 90 días excluyendo hoy (≥5 observaciones).

HISTORICO = Path(__file__).with_name("historico_precios.json")
CUPONES_PY = [(2, 19), (7, 59), (13, 109), (29, 239), (39, 329)]  # (dto, mínimo)
CUPONES_DESDE = date(2026, 12, 15)
CUPONES_HASTA = date(2026, 12, 18)


def precio_con_cupon(nombre_tienda, p, fecha):
    """Precio estimado con el mejor cupón AliExpress aplicable, o None."""
    if nombre_tienda != "AliExpress" or not (CUPONES_DESDE <= fecha <= CUPONES_HASTA):
        return None
    aplicables = [dto for dto, minimo in CUPONES_PY if p >= minimo]
    return round(p - aplicables[-1], 2) if aplicables else None


def variante_de(titulo):
    """Variante (capacidad/pack) y si la oferta es multivariante ambigua."""
    t = titulo.lower()
    capacidades = {float(c.replace(",", "."))
                   for c, u in re.findall(r"(\d+(?:[.,]\d+)?)\s*(gb|tb)\b", t)
                   if float(c.replace(",", ".")) >= 32}
    ambigua = (bool(re.search(r"\d+\s*/\s*\d+\s*(gb|tb)", t))
               or len(capacidades) > 1 or titulo.count("€") > 1)
    variante = ""
    if capacidades:
        mayor = max(capacidades)
        variante = f"{mayor:g}gb"
    m = re.search(r"\bpack\s*(?:de\s*)?(\d+)\b|\bx\s*(\d+)\b", t)
    if m:
        variante = (variante + "-" if variante else "") + "x" + (m.group(1) or m.group(2))
    return variante, ambigua


def clave_producto(enlace, nombre_tienda, titulo):
    """Clave estable tienda+ID (ASIN, ID AliExpress, slug) + variante."""
    u = urllib.parse.urlparse(enlace or "")
    host, path = u.netloc.lower(), u.path
    if "amazon." in host or "amzn." in host:
        m = (re.search(r"/(?:dp|gp/product|gp/aw/d)/([A-Z0-9]{10})", path)
             or re.search(r"/([A-Z0-9]{10})(?:/|$)", path))
        ident = m.group(1) if m else path.strip("/")
    elif "aliexpress" in host:
        m = re.search(r"/item/(\d+)", path) or re.search(r"(\d{10,})", path)
        ident = m.group(1) if m else path.strip("/")
    else:
        ident = path.strip("/").removesuffix(".html")
        ident = re.sub(r"^es/product/_?", "", ident)  # slug MediaMarkt/PcComponentes
    variante, ambigua = variante_de(titulo)
    clave = f"{nombre_tienda.lower()}:{ident}"
    # El ASIN ya distingue variante; en el resto la añade el título.
    if variante and nombre_tienda != "Amazon":
        clave += f"|{variante}"
    return clave, ambigua


def carga_historico():
    try:
        datos = json.loads(HISTORICO.read_text(encoding="utf-8"))
        if isinstance(datos.get("productos"), dict):
            return datos
    except Exception:
        pass
    return {"productos": {}}


def guarda_historico(historico):
    HISTORICO.write_text(
        json.dumps(historico, ensure_ascii=False, sort_keys=True,
                   separators=(",", ":")),
        encoding="utf-8")


def registra(historico, clave, nombre, nombre_tienda, fecha_iso, p, pc):
    prod = historico["productos"].setdefault(
        clave, {"n": nombre, "t": nombre_tienda, "obs": {}})
    prod["n"] = nombre
    obs = prod["obs"].get(fecha_iso)
    if obs is None or p < obs["p"]:
        prod["obs"][fecha_iso] = {"p": p, **({"pc": pc} if pc else {})}
    elif pc and (obs.get("pc") is None or pc < obs["pc"]):
        obs["pc"] = pc


def siembra(historico, hoy, paginas=20):
    """Siembra inicial con publicaciones antiguas de la fuente (~5 meses)."""
    if not robots_permite("/wp-json/"):
        return 0
    total = 0
    for pagina in range(1, paginas + 1):
        try:
            datos = json.loads(get(
                BASE + f"/wp-json/wp/v2/posts?per_page=100&page={pagina}"
                "&_fields=title,date,content"))
        except Exception as e:  # noqa: BLE001
            print(f"Siembra: página {pagina} falló ({e})")
            break
        if not datos:
            break
        for d in datos:
            titulo = d.get("title", {}).get("rendered", "")
            fecha_iso = (d.get("date") or "")[:10]
            p = precio(titulo)
            if p is None or not fecha_iso or fecha_iso >= hoy.isoformat():
                continue
            enlace = enlace_tienda(d.get("content", {}).get("rendered", ""))
            if not enlace:
                continue
            nombre_tienda = tienda(enlace, titulo)
            clave, _ = clave_producto(enlace, nombre_tienda, titulo)
            registra(historico, clave, limpia(titulo), nombre_tienda,
                     fecha_iso, p,
                     precio_con_cupon(nombre_tienda, p, date.fromisoformat(fecha_iso)))
            total += 1
        print(f"Siembra: página {pagina} ({total} observaciones)")
    return total


def distintivos(ofertas, historico, hoy):
    """Asigna distintivo único, métricas y orden por calidad y recencia."""
    for o in ofertas:
        o["b"] = ""
        o["_score"] = 0.0
        o["_bajada"] = 0.0
        if o["_amb"]:
            continue
        prod = historico["productos"].get(o["_k"]) or {}
        previas = sorted(
            (fecha, obs["p"]) for fecha, obs in (prod.get("obs") or {}).items()
            if fecha < hoy.isoformat())
        if not previas:
            continue
        p = o["p"]
        minimo = min(precio_prev for _, precio_prev in previas)
        fecha_minimo = next(f for f, precio_prev in previas if precio_prev == minimo)
        ultimos_90 = [precio_prev for f, precio_prev in previas
                      if f >= (hoy - timedelta(days=90)).isoformat()]
        habitual = statistics.median(ultimos_90) if len(ultimos_90) >= 5 else None
        descuento = (1 - p / habitual) * 100 if habitual else None
        ahorro = habitual - p if habitual else 0.0
        fecha_ultima, precio_ultimo = previas[-1]
        bajada = ((1 - p / precio_ultimo) * 100
                  if fecha_ultima >= (hoy - timedelta(days=30)).isoformat() else 0.0)
        o["_bajada"] = bajada
        if habitual:
            o["h"] = round(habitual, 2)
            o["d"] = round(descuento)
        if len(previas) >= 3:
            o["m"] = minimo
            o["mf"] = fecha_minimo
        distancia_minimo = (p / minimo - 1) * 100 if minimo else 999.0
        o["_score"] = ((descuento or 0) * 2 + max(ahorro, 0) * 0.2
                       + max(bajada, 0) + max(0.0, 10 - distancia_minimo))
        if len(previas) >= 3 and p < minimo:
            o["b"] = "minimo"
        elif len(previas) >= 3 and abs(p - minimo) < 0.01:
            o["b"] = "iguala"
        elif habitual and ((descuento >= 30 and ahorro >= 15)
                           or (descuento >= 40 and ahorro >= 8)):
            o["b"] = "chollazo"
        elif (len(previas) >= 3 and distancia_minimo <= 3
              and descuento is not None and descuento >= 15):
            o["b"] = "casi"
        elif bajada >= 10:
            o["b"] = "bajada"
            o["bd"] = round(bajada)
    # Distintivos fuertes solo en ~15 % de las tarjetas visibles.
    fuertes = sorted((o for o in ofertas if o["b"] in ("minimo", "iguala", "chollazo", "casi")),
                     key=lambda o: o["_score"], reverse=True)
    max_fuertes = max(1, round(len(ofertas) * 0.15))
    for o in fuertes[max_fuertes:]:
        if o["_bajada"] >= 10:
            o["b"] = "bajada"
            o["bd"] = round(o["_bajada"])
        else:
            o["b"] = ""
    ofertas.sort(key=lambda o: (o["_score"], o["f"]), reverse=True)
    from collections import Counter
    return Counter(o["b"] for o in ofertas if o["b"])


# --- Regalos del día por franja de precio -----------------------------------
# Cada día se destaca el mejor chollo de cada franja. La elección es
# automática al regenerar, salvo que regalo_del_dia.json guarde una elección
# manual para ese día y franja, que tiene prioridad si sigue entre las
# ofertas recogidas y dentro de su franja.

REGALO_DIA = Path(__file__).with_name("regalo_del_dia.json")
FRANJAS_DIA = (
    # clave, mínimo exclusivo, máximo inclusivo
    ("hasta20", None, 20.0),
    ("20-40", 20.0, 40.0),
    ("40-100", 40.0, 100.0),
    ("mas100", 100.0, None),
)


def precio_efectivo(o, hoy):
    """Precio que manda para la franja: con cupón AliExpress si aplica."""
    return precio_con_cupon(o["t"], o["p"], hoy) or o["p"]


def en_franja(precio_ef, minimo, maximo):
    return ((minimo is None or precio_ef > minimo)
            and (maximo is None or precio_ef <= maximo))


def elecciones_manuales(hoy):
    """IDs manuales de hoy por franja, desde regalo_del_dia.json."""
    try:
        datos = json.loads(REGALO_DIA.read_text(encoding="utf-8"))
    except Exception:
        return {}
    if not isinstance(datos, dict) or datos.get("fecha") != hoy.isoformat():
        return {}
    elecciones = datos.get("elecciones")
    if isinstance(elecciones, dict):
        return {str(k): str(v) for k, v in elecciones.items() if v}
    # Formato simple anterior: un solo ID, para la franja 20-40.
    if datos.get("id"):
        return {"20-40": str(datos["id"])}
    return {}


def calidad_dia(o, hoy):
    """Puntuación del regalo del día y desempates deterministas.

    Manda la calidad de la oferta: distintivo de mínimo/chollazo, descuento
    frente al habitual y ahorro (ya resumidos en _score por distintivos()),
    bajada reciente y recencia de la publicación.
    """
    puntos_distintivo = {"minimo": 50, "iguala": 45, "chollazo": 40,
                         "casi": 30, "bajada": 20}.get(o.get("b"), 0)
    try:
        edad = (hoy - date.fromisoformat(o["f"])).days if o.get("f") else 30
    except ValueError:
        edad = 30
    recencia = max(0.0, 14.0 - edad)
    puntuacion = puntos_distintivo + o.get("_score", 0.0) + recencia
    ahorro = (o["h"] - o["p"]) if o.get("h") else 0.0
    return (puntuacion, o.get("f") or "", ahorro, o.get("d") or 0,
            -o["p"], o["n"])


def elige_regalos_del_dia(ofertas, hoy):
    """Marca o["dia"] con la franja ganadora; devuelve [(franja, oferta, origen)]."""
    manuales = elecciones_manuales(hoy)
    elegidos = []
    for clave, minimo, maximo in FRANJAS_DIA:
        candidatas = [o for o in ofertas
                      if en_franja(precio_efectivo(o, hoy), minimo, maximo)]
        if not candidatas:
            continue
        elegida, origen = None, "automática"
        id_manual = manuales.get(clave)
        if id_manual:
            elegida = next((o for o in candidatas if o["_k"] == id_manual), None)
            if elegida is not None:
                origen = "manual"
            else:
                print(f"Regalo del día {clave}: la elección manual "
                      f"{id_manual!r} no está hoy en esa franja; "
                      "se elige automáticamente")
        if elegida is None:
            elegida = max(candidatas, key=lambda o: calidad_dia(o, hoy))
        elegida["dia"] = clave
        elegidos.append((clave, elegida, origen))
    return elegidos


PLANTILLA = r"""<!DOCTYPE html><html lang="es"><head><meta charset="utf-8"><meta name="viewport" content="width=device-width,initial-scale=1,viewport-fit=cover">
<meta name="theme-color" content="#ffffff">
<title>MerkeMerke — ideas de regalo al mejor precio</title>
<meta name="description" content="Ideas de regalo para él, para ella, niños, hogar y tech, con los mejores precios y códigos de descuento, actualizadas a diario.">
<style>
/* MerkeMerke: smartphone primero. La base es el móvil (390px);
   el escritorio es una mejora centrada, no al revés. */
*{box-sizing:border-box;-webkit-tap-highlight-color:transparent}
html{-webkit-text-size-adjust:100%}
body{margin:0;overflow-x:clip;font-family:-apple-system,BlinkMacSystemFont,"Segoe UI",Roboto,Helvetica,Arial,sans-serif;background:#f6f6f4;color:#171717;-webkit-font-smoothing:antialiased}
header{position:relative;padding:14px 16px 10px;background:#fff;border-bottom:1px solid #e5e5e0}
.bar{display:grid;grid-template-columns:1fr auto 1fr;align-items:center;min-height:44px}
.lang{display:flex;align-items:center;gap:2px;font-size:.78rem;justify-self:start}
.lang button{min-width:36px;min-height:44px;padding:2px 4px;border:0;background:none;color:#a3a3a3;cursor:pointer;font-weight:600;font-size:.78rem;letter-spacing:.04em}
.lang button.on{color:#171717;text-decoration:underline;text-underline-offset:3px}
.lang span{color:#d6d6d0}
.logo{display:flex;align-items:center;gap:8px}
.mark{width:30px;height:30px;border-radius:8px;background:#171717;color:#fff;display:flex;align-items:center;justify-content:center;font-size:1.05rem;font-weight:800;letter-spacing:-.05em}
h1{margin:0;font-size:1.45rem;font-weight:800;letter-spacing:-.045em;color:#171717;line-height:1}
h1 span{color:#c81e1e}
.espacio{}
.sub{color:#525252;margin:2px 0 4px;font-size:.9rem;text-align:center}
main{padding:12px 10px calc(28px + env(safe-area-inset-bottom))}
.cab{display:flex;align-items:baseline;gap:8px;margin:2px 2px 10px}
h2{margin:0;font-size:1.05rem;font-weight:750;letter-spacing:-.02em}
.cuenta{color:#8a8a8a;font-size:.8rem}
input{width:100%;min-height:52px;padding:12px 16px;border-radius:14px;border:1px solid #d6d6d0;background:#fff;color:#171717;font-size:16px;appearance:none}
input:focus{outline:2px solid #171717;outline-offset:1px;border-color:#171717}
/* Filtros: barra pegajosa deslizable con el pulgar, sin envolver */
.toolbar{position:sticky;top:0;z-index:20;margin:0;padding:8px 0;background:#f6f6f4}
.filtros{display:flex;gap:6px;flex-wrap:wrap}
.filtros::-webkit-scrollbar{display:none}
.filtros button{flex:none;min-height:42px;padding:9px 13px;border-radius:999px;border:1px solid #d6d6d0;background:#fff;color:#404040;cursor:pointer;font-size:.9rem;font-family:inherit}
.filtros button:active{transform:scale(.97)}
.filtros button.on{background:#171717;color:#fff;border-color:#171717;font-weight:650}
.filtros button.esp{border-color:#c81e1e;color:#c81e1e;font-weight:650}
.filtros button.esp.on{background:#c81e1e;color:#fff;border-color:#c81e1e}
.badge{position:absolute;top:6px;left:6px;z-index:1;padding:3px 7px;border-radius:999px;font-size:.64rem;font-weight:800;letter-spacing:.03em;color:#fff}
.badge.minimo,.badge.iguala{background:#15803d}
.badge.chollazo{background:#e11d48}
.badge.casi{background:#fde68a;color:#92400e}
.badge.bajada{background:#64748b}
.card.minimo,.card.iguala{border-color:#15803d;box-shadow:0 0 0 1px #15803d}
.card.chollazo{border-color:#e11d48;box-shadow:0 0 0 1px #e11d48}
.card.casi{border-color:#d97706}
.hist{overflow-wrap:break-word;color:#737373;font-size:.7rem;line-height:1.4;margin:-2px 0 8px}
/* Tarjetas: 2 columnas en el móvil, pensadas para escanear con el pulgar */
.grid{display:grid;grid-template-columns:repeat(2,minmax(0,1fr));gap:8px}
.card{background:#fff;border:1px solid #e5e5e0;border-radius:14px;padding:8px;display:flex;flex-direction:column;min-width:0;overflow:hidden}
.foto{position:relative;aspect-ratio:4/3;border-radius:10px;background:#fafafa;display:flex;align-items:center;justify-content:center;font-size:1.6rem;color:#bbb;margin-bottom:8px;overflow:hidden}
.foto img{position:absolute;inset:0;width:100%;height:100%;object-fit:contain;background:#fff;padding:5px}
.card h3{overflow-wrap:break-word;margin:0 0 4px;font-size:.84rem;font-weight:600;color:#262626;line-height:1.3;min-height:2.6em;display:-webkit-box;-webkit-line-clamp:2;-webkit-box-orient:vertical;overflow:hidden}
.tienda{color:#8a8a8a;font-size:.74rem;white-space:nowrap;overflow:hidden;text-overflow:ellipsis}
.card .fila{margin:4px 0 8px}
.precio{font-size:1.22rem;font-weight:800;letter-spacing:-.02em;color:#c81e1e}
a.ver{margin-top:auto;display:flex;align-items:center;justify-content:center;min-height:46px;text-align:center;background:#171717;color:#fff;font-weight:650;font-size:.88rem;padding:10px;border-radius:12px;text-decoration:none}
a.ver:active{background:#404040;transform:scale(.98)}
.cupon-card{min-width:0;display:flex;align-items:center;gap:4px;background:#fffbeb;border:1px dashed #d97706;border-radius:8px;padding:2px 4px 2px 6px;margin:0 0 8px;font-size:.68rem;color:#78350f;white-space:nowrap;overflow:hidden}
.cupon-card .dto{font-weight:800;color:#c81e1e}
.cupon-card .codigo{font-family:ui-monospace,Menlo,monospace;font-size:.64rem;letter-spacing:-.02em;font-weight:700;color:#92400e}
.cupon-card .final{color:#15803d;font-weight:750}
.copiar{margin-left:auto;background:#fff;border:1px solid #d97706;color:#92400e;font-weight:650;min-height:36px;padding:6px 7px;border-radius:999px;cursor:pointer;font-size:.72rem;flex:none;font-family:inherit}
.copiar:active{transform:scale(.96)}
.copiar.copiado{background:#15803d;border-color:#15803d;color:#fff}
footer{color:#8a8a8a;text-align:center;padding:20px 16px calc(20px + env(safe-area-inset-bottom));font-size:.8rem}
/* Pantallas algo mayores: 3 columnas */
@media(min-width:600px){.grid{grid-template-columns:repeat(3,minmax(0,1fr));gap:10px}main{padding-left:16px;padding-right:16px}}
/* Escritorio: centrado y digno, sin mandar */
@media(min-width:900px){
 header{padding:26px 16px 18px;text-align:center}
 .bar{justify-content:center}
 .lang{position:absolute;top:18px;left:20px;flex:none}
 .espacio{display:none}
 .mark{width:34px;height:34px}
 h1{font-size:1.7rem}
 .sub{font-size:.95rem}
 main{max-width:1080px;margin:auto;padding:16px 16px 44px}
 .toolbar{position:static;background:none;backdrop-filter:none;-webkit-backdrop-filter:none;margin:0;padding:10px 0 12px}
 .filtros{flex-wrap:wrap;justify-content:center;overflow:visible;padding-right:0}
 .grid{grid-template-columns:repeat(auto-fill,minmax(210px,1fr));gap:12px}
 .card{padding:10px}
 .card h3{font-size:.88rem}
}

/* Regalo del día: dentro del random, señalado con distintivo */
.badge.dia-badge{background:#c81e1e;max-width:calc(100% - 12px);white-space:nowrap;overflow:hidden;text-overflow:ellipsis}
.dia-franja{align-self:flex-start;background:#fef2f2;color:#c81e1e;border:1px solid #fecaca;border-radius:999px;padding:2px 8px;font-size:.72rem;font-weight:800;margin:0 0 6px}
/* Intereses: chips pequeños multiselección */
.intereses-wrap{margin:2px 2px 10px}
.intereses-wrap .tit{color:#8a8a8a;font-size:.78rem;font-weight:700;letter-spacing:.03em;text-transform:uppercase}
.intereses{display:flex;flex-wrap:wrap;gap:5px;margin-top:6px}
.intereses button{min-height:36px;padding:6px 10px;border-radius:999px;border:1px solid #d6d6d0;background:#fff;color:#404040;cursor:pointer;font-size:.8rem;font-family:inherit}
.intereses button:active{transform:scale(.96)}
.intereses button.on{background:#c81e1e;border-color:#c81e1e;color:#fff;font-weight:700}
.smart{margin:18px 0 4px}.smart h2{margin:2px 2px 8px}
.chips{display:flex;flex-wrap:wrap;gap:6px;margin-top:8px}.chips:empty{margin:0}
.chip{min-height:36px;padding:7px 11px;border-radius:999px;border:1px solid #171717;background:#171717;color:#fff;font-size:.82rem;font-weight:650;cursor:pointer;font-family:inherit}
.chip:active{transform:scale(.96)}
.aviso{color:#92400e;font-size:.85rem;margin:8px 2px 0}.aviso:empty{margin:0}
/* Regalo random */
.random{background:#fff;border:1px solid #e5e5e0;border-radius:16px;padding:14px;margin:0 0 4px}
.random h2{font-size:1.05rem}
.random .rsub{color:#525252;font-size:.88rem;margin:4px 0 12px}
.presus{display:flex;gap:8px}
.presus button{flex:1;min-width:0;padding:6px 2px;min-height:48px;border-radius:12px;border:1px solid #d6d6d0;background:#fff;color:#404040;font-size:.95rem;font-weight:650;cursor:pointer;font-family:inherit}
.presus button:active{transform:scale(.97)}
.presus button.on{background:#c81e1e;border-color:#c81e1e;color:#fff}
.rango{display:flex;align-items:center;gap:10px;margin-top:6px}
.rango output{font-weight:800;color:#c81e1e;min-width:52px;text-align:right;font-size:1rem}
.rango input[type=range]{flex:1;min-width:0;width:auto;height:44px;min-height:44px;margin:0;padding:0;border:0;background:transparent;accent-color:#c81e1e;-webkit-appearance:none;appearance:none;cursor:pointer;vertical-align:middle}
.rango input[type=range]::-webkit-slider-runnable-track{height:8px;border-radius:999px;background:#fecaca}
.rango input[type=range]::-webkit-slider-thumb{-webkit-appearance:none;appearance:none;box-sizing:border-box;width:30px;height:30px;margin-top:-11px;border-radius:50%;background:#c81e1e;border:3px solid #fff;box-shadow:0 1px 5px rgba(0,0,0,.35)}
.rango input[type=range]::-moz-range-track{height:8px;border-radius:999px;background:#fecaca}
.rango input[type=range]::-moz-range-thumb{box-sizing:border-box;width:30px;height:30px;border-radius:50%;background:#c81e1e;border:3px solid #fff;box-shadow:0 1px 5px rgba(0,0,0,.35)}
.rdisp{color:#8a8a8a;font-size:.78rem;margin:2px 0 10px}
.sorpresa{width:100%;min-height:54px;border:0;border-radius:14px;background:#c81e1e;color:#fff;font-size:1.02rem;font-weight:750;cursor:pointer;font-family:inherit}
.sorpresa:active{transform:scale(.98);background:#a81616}
/* Resultado justo encima del botón, con altura reservada: al tocar
   «Otro» el regalo se ve entero sobre el dedo y el botón no se mueve. */
.rres{margin:2px 0 10px;min-height:204px;padding:10px;border:1px dashed #d6d6d0;border-radius:14px;background:#fafaf9;display:flex;align-items:stretch}
.rres:has(.rcard){border-style:solid;border-color:#e5e5e0;background:#fff}
.rvacio{flex:1;display:flex;flex-direction:column;align-items:center;justify-content:center;gap:6px;color:#8a8a8a;font-size:.9rem;text-align:center}
.rvacio .dado{font-size:1.9rem;line-height:1}
.rcard{flex:1;display:flex;gap:12px;min-width:0;height:184px;align-items:stretch;animation:entra .25s ease}
@keyframes entra{from{opacity:0;transform:scale(.985)}to{opacity:1;transform:none}}
@media(prefers-reduced-motion:reduce){.rcard{animation:none}}
.rfoto{position:relative;flex:none;width:104px;border-radius:12px;background:#fafafa;display:flex;align-items:center;justify-content:center;font-size:1.8rem;color:#bbb;overflow:hidden}
.rfoto img{position:absolute;inset:0;width:100%;height:100%;object-fit:contain;background:#fff;padding:5px}
.rinfo{flex:1;min-width:0;display:flex;flex-direction:column}
.rinfo{overflow:hidden}
.rinfo h3{margin:0 0 4px;font-size:.92rem;font-weight:650;line-height:1.3;display:-webkit-box;-webkit-line-clamp:2;-webkit-box-orient:vertical;overflow:hidden}
.rinfo .hist{white-space:nowrap;overflow:hidden;text-overflow:ellipsis}
.rinfo .precio{font-size:1.3rem}
.racciones{display:flex;gap:8px;margin-top:auto;padding-top:8px}
.racciones a.ver{flex:1;margin-top:0}
.rsin{color:#525252;font-size:.9rem;margin:4px 0}
@media(min-width:900px){.random{padding:20px}.rfoto{width:150px}.sorpresa{max-width:360px}}
</style></head><body>
<header><div class="bar"><div class="lang"><button id="btn-eu" onclick="ponLang('eu')">EU</button><span>|</span><button id="btn-es" onclick="ponLang('es')">ES</button></div><div class="logo"><div class="mark">m</div><h1>merke<span>merke</span></h1></div><div class="espacio"></div></div>
<p class="sub" id="sub"></p>
</header>
<main>
<section class="random" aria-labelledby="tit-random">
<h2 id="tit-random"></h2>
<p class="rsub" id="sub-random"></p>
<div class="presus" id="presus"></div>
<div class="rango"><input type="range" id="rango" min="5" max="500" step="5" value="20" aria-label="Presupuesto"><output id="rango-val">20 €</output></div>
<p class="rdisp" id="rdisp"></p>
<div class="rres" id="rres" aria-live="polite"></div>
<button class="sorpresa" id="sorpresa" onclick="eligeRandom()"></button>
</section>
<section class="smart" aria-labelledby="tit-smart"><h2 id="tit-smart"></h2>
<input id="busca" type="search" enterkeyhint="search" autocomplete="off">
<div class="chips" id="chips"></div><p class="aviso" id="aviso" aria-live="polite"></p></section>
<div class="toolbar"><nav class="filtros" id="filtros" aria-label="Categorías"></nav></div>
<div class="intereses-wrap"><span class="tit" id="tit-intereses"></span><div class="intereses" id="intereses"></div></div>
<div class="cab"><h2 id="tit-ofertas"></h2><span class="cuenta" id="cuenta"></span></div>
<div class="grid" id="grid"></div>
</main>
<footer id="pie"></footer>
<script>
const ofertas=__OFERTAS__;
const cupones=[["SNNES02","SNES02",2,19],["SNNES07","SNES07",7,59],["SNNES13","SNES13",13,109],["SNNES29","SNES29",29,239],["SNNES39","SNES39",39,329]];
let cat="Todo";
let lang=localStorage.getItem('lang_merkemerke')||'es';
const T={
es:{sub:'Ideas de regalo al mejor precio',cupon:(dto,min)=>'Cupón AliExpress: <span class="dto">−'+dto+' €</span> desde '+min+' €',final:'Con cupón:',estimado:'estimado, solo productos Promo hasta el 18 dic',falta:(falta,dto)=>'Añade '+falta+' y usa el cupón de −'+dto+' €',titOfertas:'Regalos de hoy',diaBadge:'REGALO DEL DÍA',franjas:{'hasta20':'Hasta 20 €','20-40':'20–40 €','40-100':'40–100 €','mas100':'Más de 100 €'},randomTit:'🎲 Regalo random',randomSub:'Elige franja de precio: primero te proponemos el regalo del día y luego alternativas.',hasta:x=>'Hasta '+x+' €',sorprendeme:'Sorpréndeme',otro:'🎲 Otro',rdisp:n=>n+' regalos en esta franja',sinRandom:'Ningún regalo en esta franja. Cambia el presupuesto.',randomVacio:'Tu regalo aparecerá aquí',busca:'Ej.: regalo de 30 €, ropa para una chica de 17 años',titSmart:'Dime para quién es',sin:'Sin resultados.',pie:'MerkeMerke.com · Los precios y cupones pueden caducar o agotarse sin aviso.',ver:t=>'Ver en '+t,desde:min=>'en compras desde '+min+' €',siNo:alt=>'Si no entra, prueba '+alt,copiar:'Copiar',copiado:'¡Copiado! ✓',badge:{minimo:'MÍNIMO VISTO',iguala:'IGUALA SU MÍNIMO',chollazo:'CHOLLAZO',casi:'CASI MÍNIMO',bajada:x=>'BAJADA −'+x+'%'},habitual:'Habitual',minimoVisto:'Mínimo visto',meses:['ene','feb','mar','abr','may','jun','jul','ago','sep','oct','nov','dic'],titIntereses:'Intereses',intereses:{deportista:'Deportista',friki:'Friki',motor:'Motor',musica:'Música',cocina:'Cocina',lectura:'Lectura',gaming:'Gaming',belleza:'Belleza',hogar:'Hogar',tech:'Tech',ropa:'Ropa'},cats:{Todo:'Todo',Chollazos:'Chollazos',Minimos:'Mínimos',Novedades:'Novedades',hermano:'Hermano',hermana:'Hermana',abuelo:'Abuelo',abuela:'Abuela',padre:'Padre',madre:'Madre','pareja-hombre':'Pareja hombre','pareja-mujer':'Pareja mujer',ninos:'Niños','Para él':'Para él','Para ella':'Para ella',Niños:'Niños',Hogar:'Hogar',Tech:'Tech',Ropa:'Ropa',Deporte:'Deporte'},dest:{ella:'Para ella',el:'Para él',hermano:'Hermano',hermana:'Hermana',abuelo:'Abuelo',abuela:'Abuela',padre:'Padre',madre:'Madre','pareja-hombre':'Pareja hombre','pareja-mujer':'Pareja mujer',pareja:'Pareja',ninos:'Niños'}},
eu:{sub:'Opari ideiak preziorik onenean',cupon:(dto,min)=>'AliExpress kupoia: <span class="dto">−'+dto+' €</span> '+min+' €-tik gora',final:'Kupoiarekin:',estimado:'gutxi gorabehera, Promo produktuak bakarrik abenduaren 18ra arte',falta:(falta,dto)=>'Gehitu '+falta+' eta erabili −'+dto+' €-ko kupoia',titOfertas:'Gaurko opariak',diaBadge:'EGUNEKO OPARIA',franjas:{'hasta20':'20 € arte','20-40':'20–40 €','40-100':'40–100 €','mas100':'100 € baino gehiago'},randomTit:'🎲 Ausazko oparia',randomSub:'Aukeratu prezio-tartea: lehenik eguneko oparia proposatuko dizugu, gero alternatibak.',hasta:x=>x+' € arte',sorprendeme:'Harritu nazazu',otro:'🎲 Beste bat',rdisp:n=>n+' opari tarte honetan',sinRandom:'Oparirik ez tarte honetan. Aldatu aurrekontua.',randomVacio:'Zure oparia hemen agertuko da',busca:'Adib.: 30 €-ko oparia, arropa 17 urteko neska batentzat',titSmart:'Esan norentzat den',sin:'Emaitzarik ez.',pie:'MerkeMerke.com · Prezioak eta kupoiak abisurik gabe iraungi edo agortu daitezke.',ver:t=>'Ikusi '+t+'(e)n',desde:min=>min+' €-tik gorako erosketetan',siNo:alt=>'Sartzen ez bada, probatu '+alt,copiar:'Kopiatu',copiado:'Kopiatuta! ✓',badge:{minimo:'IKUSITAKO MINIMOA',iguala:'MINIMOA BERDINTZEN DU',chollazo:'ESKAINTZA HANDIA',casi:'IA MINIMOA',bajada:x=>'JAITSIERA −'+x+'%'},habitual:'Ohikoa',minimoVisto:'Ikusitako minimoa',meses:['urt','ots','mar','api','mai','eka','uzt','abu','ira','urr','aza','abe'],titIntereses:'Interesak',intereses:{deportista:'Kirolaria',friki:'Friki',motor:'Motorra',musica:'Musika',cocina:'Sukaldea',lectura:'Irakurketa',gaming:'Gaming',belleza:'Edertasuna',hogar:'Etxea',tech:'Tech',ropa:'Arropa'},cats:{Todo:'Guztiak',Chollazos:'Eskaintza handiak',Minimos:'Minimoak',Novedades:'Berriak',hermano:'Anaia',hermana:'Arreba',abuelo:'Aitona',abuela:'Amona',padre:'Aita',madre:'Ama','pareja-hombre':'Bikotekidea (gizona)','pareja-mujer':'Bikotekidea (emakumea)',ninos:'Haurrak','Para él':'Gizonentzat','Para ella':'Emakumeentzat',Niños:'Haurrak',Hogar:'Etxea',Tech:'Tech',Ropa:'Arropa',Deporte:'Kirola'},dest:{ella:'Emakumeentzat',el:'Gizonentzat',hermano:'Anaia',hermana:'Arreba',abuelo:'Aitona',abuela:'Amona',padre:'Aita',madre:'Ama','pareja-hombre':'Bikotekidea (gizona)','pareja-mujer':'Bikotekidea (emakumea)',pareja:'Bikotekidea',ninos:'Haurrak'}}
};
const especiales=["Chollazos","Minimos","Novedades"];
const destinatarios=["hermano","hermana","abuelo","abuela","padre","madre","pareja-hombre","pareja-mujer","ninos"];
const cats=["Todo",...especiales,...destinatarios,...new Set(ofertas.map(o=>o.c).filter(c=>!['Para él','Para ella','Niños'].includes(c)))];
const interesesLista=["deportista","friki","motor","musica","cocina","lectura","gaming","belleza","hogar","tech","ropa"];
const interesesSel=new Set();
function pintaIntereses(){const c=document.getElementById('intereses');c.innerHTML='';interesesLista.filter(i=>ofertas.some(o=>(o.tg||[]).includes('int:'+i))).forEach(i=>{const b=document.createElement('button');b.textContent=T[lang].intereses[i]||i;b.setAttribute('aria-pressed',interesesSel.has(i));if(interesesSel.has(i))b.className='on';b.onclick=()=>{interesesSel.has(i)?interesesSel.delete(i):interesesSel.add(i);pintaIntereses();pinta()};c.appendChild(b)})}
const f=document.getElementById('filtros');
const fmt=n=>n.toLocaleString(lang==='eu'?'eu-ES':'es-ES',{style:'currency',currency:'EUR'});
const esc=s=>s.replace(/[&<>"']/g,m=>({'&':'&amp;','<':'&lt;','>':'&gt;','"':'&quot;',"'":'&#39;'}[m]));
function pintaFiltros(){f.innerHTML='';cats.forEach(c=>{const b=document.createElement('button');b.textContent=T[lang].cats[c]||c;if(especiales.includes(c))b.className='esp';if(c===cat)b.classList.add('on');b.onclick=()=>{cat=c;pintaFiltros();pinta();const g=document.getElementById('grid');if(window.scrollY>g.offsetTop-140)window.scrollTo({top:g.offsetTop-76,behavior:'smooth'})};f.appendChild(b)})}
function badgeHtml(o){if(!o.b)return'';const txt=o.b==='bajada'?T[lang].badge.bajada(o.bd||0):T[lang].badge[o.b];return `<span class="badge ${o.b}">${esc(txt)}</span>`}
function fechaCorta(iso){if(!iso)return'';const[a,m,d]=iso.split('-');return (+d)+' '+T[lang].meses[+m-1]}
function histHtml(o){const partes=[];if(o.h)partes.push(T[lang].habitual+' '+fmt(o.h)+(o.d>0?' · −'+o.d+'%':''));if(o.m)partes.push(T[lang].minimoVisto+': '+fmt(o.m)+' · '+fechaCorta(o.mf));return partes.length?`<div class="hist">${esc(partes.join(' · '))}</div>`:''}
const cuponesVigentes=new Date()<=new Date('2026-12-18T23:59:59');
function cuponHtml(o){if(!cuponesVigentes||o.t!=='AliExpress')return'';
const aplicables=cupones.filter(c=>o.p>=c[3]);
if(!aplicables.length){const [c,alt,dto,min]=cupones[0];return `<div class="cupon-card" title="${esc(T[lang].falta(fmt(min-o.p),dto)+' · '+T[lang].siNo(alt))}"><span class="dto">−${dto}€</span> <span class="codigo">${c}</span><button class="copiar" onclick="copiar(this,'${c}')">${T[lang].copiar}</button></div>`}
const [c,alt,dto,min]=aplicables[aplicables.length-1];
return `<div class="cupon-card" title="${esc(T[lang].estimado+' · '+T[lang].siNo(alt))}"><span class="dto">−${dto}€</span> <span class="codigo">${c}</span> <span class="final">→${Math.round(Math.max(o.p-dto,0))}€</span><button class="copiar" onclick="copiar(this,'${c}')">${T[lang].copiar}</button></div>`}
/*PARSER-INICIO*/
const normS=s=>s.toLowerCase().normalize('NFD').replace(/[\u0300-\u036f]/g,'');
const NUM={cinco:5,diez:10,quince:15,veinte:20,veinticinco:25,treinta:30,cuarenta:40,cincuenta:50,sesenta:60,setenta:70,ochenta:80,noventa:90,cien:100,hamar:10,hogei:20,hogeita:20,berrogei:40,berrogeita:40,hirurogei:60,laurogei:80,ehun:100};
const SIN={ropa:['ropa','arropa','camiseta','vestido','zapatillas','chaqueta'],tech:['tech','tecnologia','movil','auriculares','aurikularrak','ordenador','tablet','consola'],hogar:['hogar','etxea','cocina','sukaldea','lampara'],deporte:['deporte','kirola','fitness','yoga','bicicleta'],belleza:['belleza','edertasuna','perfume','maquillaje','crema'],juguetes:['juguete','juguetes','jostailu','jostailua','lego','peluche'],libros:['libro','libros','liburu','liburua','lectura'],comida:['comida','janaria','chocolate','vino']};
const INT_SIN={deportista:['deportista','kirolaria','deporte','kirola','fitness'],friki:['friki','geek','otaku'],motor:['motor','motorra','coche','kotxea','moto'],musica:['musica','musika','melomano'],cocina:['cocina','sukaldea','cocinillas','chef'],lectura:['lectura','irakurketa','lector','irakurlea','libros','liburuak'],gaming:['gaming','gamer','videojuegos','bideojokoak'],belleza:['belleza','edertasuna','skincare'],hogar:['hogar','etxea','casa'],tech:['tech','tecnologia','teknologia','gadgets'],ropa:['ropa','arropa','moda']};
function parseSmart(txt){
 const q=' '+normS(txt)+' ';const f={};
 const numDe=s=>{const m=s.match(/\d+(?:[.,]\d+)?/);if(m)return parseFloat(m[0].replace(',','.'));for(const k in NUM)if(new RegExp('\\b'+k+'\\b').test(s))return NUM[k];return null};
 let m=q.match(/entre\s+(\S+(?:\s+\S+)?)\s+y\s+(\S+)/);
 if(m){f.min=numDe(m[1]);f.max=numDe(m[2])}
 else{m=q.match(/(?:hasta|maximo|menos de|por|de|arte|gehienez)\s+([a-z0-9.,]+)(?:\s*(?:€|euros?|euro))?/);
  if(m&&numDe(m[1])!==null&&(q.includes('€')||q.includes('euro')||/hasta|maximo|menos/.test(q)))f.max=numDe(m[1]);
  else{const mm=q.match(/(\d+(?:[.,]\d+)?)\s*(?:€|euros?)/);if(mm)f.max=parseFloat(mm[1].replace(',','.'))}}
 const edad=q.match(/(\d{1,2})\s*(?:anos|urte)/);if(edad){const e=+edad[1];f.edad=e<3?'bebe':e<13?'infantil':e<18?'adolescente':'adulto';f.edadNum=e}
 /* Destinatario concreto primero (ES/EU, con formas declinadas en euskera) */
 if(/\b(pareja mujer|novia|esposa|mi mujer|emaztea)\b/.test(q)||/\bneska-lagun\w*/.test(q)||/\bbikotekide\w*\s+emakume/.test(q))f.dest='pareja-mujer';
 else if(/\b(pareja hombre|novio|esposo|marido|senarra)\b/.test(q)||/\bmutil-lagun\w*/.test(q)||/\bbikotekide\w*\s+gizon/.test(q))f.dest='pareja-hombre';
 else if(/\bhermana\b|\b(arreba|ahizpa)(rentzat|ri|k|ren)?\b/.test(q))f.dest='hermana';
 else if(/\bhermano\b|\banaia(rentzat|ri|k|ren)?\b|\banaiarentzat\b/.test(q))f.dest='hermano';
 else if(/\babuela\b|\bamona(rentzat|ri|k|ren)?\b/.test(q))f.dest='abuela';
 else if(/\babuelo\b|\baitona(rentzat|ri|k|ren)?\b/.test(q))f.dest='abuelo';
 else if(/\b(madre|mama)\b|\bama(rentzat|ri|k|ren)?\b/.test(q))f.dest='madre';
 else if(/\b(padre|papa)\b|\baita(rentzat|ri|k|ren)?\b/.test(q))f.dest='padre';
 else if(/\b(pareja|bikotekide\w*)\b/.test(q))f.dest='pareja';
 else if(/\b(chica|mujer|ella|neska|emakumea)\b/.test(q))f.dest='ella';
 else if(/\b(chico|hombre|mutila|gizona)\b/.test(q))f.dest='el';
 if(/\b(nino|nina|ninos|bebes?)\b/.test(q)||/\bhaur\w*/.test(q)||/\bume\w*/.test(q)){f.dest='ninos';if(!f.edad)f.edad='infantil'}
 if(['padre','madre','abuelo','abuela','pareja-hombre','pareja-mujer','pareja'].includes(f.dest)&&!f.edad)f.edad='adulto';
 f.cats=[];f.noCats=[];
 for(const c in SIN){for(const s of SIN[c]){if(q.includes(' '+s)){if(new RegExp('(no|nada de|sin|ez)\\s+(?:quiero\\s+)?'+s).test(q))f.noCats.push(c);else if(!f.cats.includes(c))f.cats.push(c);break}}}
 f.intereses=[];
 for(const i in INT_SIN){for(const s of INT_SIN[i]){if(q.includes(' '+s)){if(!f.intereses.includes(i))f.intereses.push(i);break}}}
 for(const t of['amazon','aliexpress','mediamarkt','pccomponentes','fnac','lidl'])if(q.includes(t))f.tienda=t;
 if(/olentzero/.test(q))f.ocasion='Olentzero';else if(/cumpleanos|urtebetetzea/.test(q))f.ocasion='cumpleaños';else if(/navidad|gabonak|reyes|erregeak/.test(q))f.ocasion='Navidad';
 f.kws=normS(txt).split(/[^a-z0-9]+/).filter(w=>w.length>3&&!['quiero','regalo','para','hasta','euros','euro','anos','opari','oparitu'].includes(w));
 return f}
function smartActivo(f){return f&&(f.max||f.min||f.dest||f.edad||f.cats.length||f.noCats.length||(f.intereses&&f.intereses.length)||f.tienda)}
function puntua(o,f,relajar){
 const pe=precioEfectivo(o);let s=0;const tg=o.tg||[];
 if(f.max&&pe>f.max*(relajar>=3?1.2:1))return -1;
 if(f.min&&pe<f.min)return -1;
 if(f.max)s+=30*(1-pe/f.max);
 if(f.cats.length){if(f.cats.some(c=>tg.includes('cat:'+c)))s+=40;else if(relajar<2)return -1}
 if(f.noCats.some(c=>tg.includes('cat:'+c)))return -1;
 if(f.intereses&&f.intereses.length){if(f.intereses.every(i=>tg.includes('int:'+i)))s+=25*f.intereses.length;else if(relajar<2)return -1}
 if(f.dest){
  const fem=['hermana','madre','abuela','pareja-mujer'],masc=['hermano','padre','abuelo','pareja-hombre'];
  if(tg.includes('dest:'+f.dest))s+=35;
  else if(f.dest==='pareja'&&(tg.includes('dest:pareja-hombre')||tg.includes('dest:pareja-mujer')))s+=35;
  else if(f.dest==='ella'&&fem.some(x=>tg.includes('dest:'+x)))s+=30;
  else if(f.dest==='el'&&masc.some(x=>tg.includes('dest:'+x)))s+=30;
  else if(fem.includes(f.dest)&&tg.includes('dest:ella')){if(relajar<1)return -1;s+=12}
  else if(masc.includes(f.dest)&&tg.includes('dest:el')){if(relajar<1)return -1;s+=12}
  else if(tg.includes('dest:unisex')){if(relajar<1)return -1;s+=8}
  else if(relajar<1)return -1}
 if(f.edad){if(tg.includes('edad:'+f.edad))s+=25;else if(f.edad==='adolescente'&&tg.includes('edad:adulto'))s+=10;else if(relajar<1)return -1}
 if(f.tienda){if(normS(o.t).includes(f.tienda))s+=20;else return -1}
 for(const k of f.kws)if(tg.includes('kw:'+k)||normS(o.n).includes(k))s+=6;
 if(o.b==='minimo'||o.b==='chollazo')s+=15;else if(o.b)s+=7;
 return s}
function buscaSmart(f){
 for(let r=0;r<=3;r++){
  const res=ofertas.map(o=>[puntua(o,f,r),o]).filter(x=>x[0]>=0).sort((a,b)=>b[0]-a[0]);
  const vistos={};const lista=[];
  for(const[,o] of res){vistos[o.t]=(vistos[o.t]||0)+1;if(vistos[o.t]<=8)lista.push(o)}
  if(lista.length)return{lista,relajado:r}}
 return{lista:[],relajado:3}}
/*PARSER-FIN*/
let filtrosSmart=null;
function chipsHtml(){
 const c=document.getElementById('chips');const f=filtrosSmart;
 if(!smartActivo(f)){c.innerHTML='';return}
 const chips=[];
 if(f.max)chips.push(['max','≤ '+f.max+' €']);
 if(f.min)chips.push(['min','≥ '+f.min+' €']);
 if(f.dest)chips.push(['dest',T[lang].dest[f.dest]||f.dest]);
 if(f.edad)chips.push(['edad',f.edadNum?f.edadNum+' años':f.edad]);
 f.cats.forEach(x=>chips.push(['cat:'+x,x]));
 f.noCats.forEach(x=>chips.push(['noCat:'+x,'sin '+x]));
 (f.intereses||[]).forEach(x=>chips.push(['int:'+x,T[lang].intereses[x]||x]));
 if(f.tienda)chips.push(['tienda',f.tienda]);
 if(f.ocasion)chips.push(['ocasion',f.ocasion]);
 c.innerHTML=chips.map(([k,v])=>`<button class="chip" onclick="quitaChip('${k}')" title="Quitar">${esc(v)} ✕</button>`).join('')}
function quitaChip(k){const f=filtrosSmart;if(!f)return;
 if(k.startsWith('cat:'))f.cats=f.cats.filter(x=>x!==k.slice(4));
 else if(k.startsWith('noCat:'))f.noCats=f.noCats.filter(x=>x!==k.slice(6));
 else if(k.startsWith('int:'))f.intereses=(f.intereses||[]).filter(x=>x!==k.slice(4));
 else delete f[k];
 chipsHtml();pinta()}
function pinta(){const q=document.getElementById('busca').value.toLowerCase();
let lista;
if(smartActivo(filtrosSmart)){
 const r=buscaSmart(filtrosSmart);lista=r.lista;
 document.getElementById('aviso').textContent=r.relajado===0?'':(lang==='eu'?'Ez dago zehatzik; antzekoak erakusten ditugu.':'Sin resultados exactos; te mostramos alternativas cercanas.');
}else{document.getElementById('aviso').textContent='';lista=ofertas.filter(o=>o.n.toLowerCase().includes(q))}
if(cat==='Chollazos')lista=lista.filter(o=>['chollazo','minimo','iguala'].includes(o.b));
else if(cat==='Minimos')lista=lista.filter(o=>['minimo','iguala','casi'].includes(o.b));
else if(cat==='Novedades')lista=[...lista].sort((a,b)=>b.f.localeCompare(a.f));
else if(destinatarios.includes(cat))lista=lista.filter(o=>(o.tg||[]).includes('dest:'+cat));
else if(cat!=='Todo')lista=lista.filter(o=>o.c===cat);
if(interesesSel.size)lista=lista.filter(o=>[...interesesSel].every(i=>(o.tg||[]).includes('int:'+i)));
document.getElementById('cuenta').textContent=lista.length;document.getElementById('grid').innerHTML=lista
.map(o=>`<article class="card ${o.b||''}"><div class="foto">${badgeHtml(o)}📦${o.i?`<img src="${esc(o.i)}" alt="${esc(o.n)}" loading="lazy" decoding="async" referrerpolicy="no-referrer" onerror="this.remove()">`:''}</div><h3>${esc(o.n)}</h3><div class="tienda">${esc(o.t)} · ${esc(T[lang].cats[o.c]||o.c)}</div><div class="fila"><span class="precio">${fmt(o.p)}</span></div>${histHtml(o)}${cuponHtml(o)}<a class="ver" href="${esc(o.u)}" target="_blank" rel="noopener nofollow">${esc(T[lang].ver(o.t))}</a></article>`).join('')||'<p>'+T[lang].sin+'</p>'}

/* Regalo random, con el regalo del día dentro: la primera propuesta de
   cada franja es el regalo del día de esa franja, señalado como tal;
   «Otro» da alternativas de la misma franja. */
let presupuesto=20,regaloRandom=null;
const diaPropuestoEn=new Set();
const precioEfectivo=o=>{if(!cuponesVigentes||o.t!=='AliExpress')return o.p;const a=cupones.filter(c=>o.p>=c[3]);return a.length?Math.max(o.p-a[a.length-1][2],0):o.p};
const franjaDe=x=>x<=20?'hasta20':x<=40?'20-40':x<=100?'40-100':'mas100';
const enFranjaRandom=o=>{const p=precioEfectivo(o),fr=franjaDe(presupuesto);
 return fr==='hasta20'?p<=presupuesto:fr==='20-40'?(p>20&&p<=presupuesto):fr==='40-100'?(p>40&&p<=presupuesto):(p>100&&p<=presupuesto)};
const poolRandom=()=>ofertas.filter(enFranjaRandom);
function pintaBotonRandom(){document.getElementById('sorpresa').textContent=regaloRandom?T[lang].otro:T[lang].sorprendeme}
function pintaPresus(){const c=document.getElementById('presus');c.innerHTML='';[[20,'hasta20'],[40,'20-40'],[100,'40-100'],[500,'mas100']].forEach(([x,fr])=>{const b=document.createElement('button');b.textContent=T[lang].franjas[fr];if(franjaDe(presupuesto)===fr)b.className='on';b.onclick=()=>ponPresupuesto(x);c.appendChild(b)});
document.getElementById('rango').value=presupuesto;document.getElementById('rango-val').textContent=presupuesto+' €';
document.getElementById('rdisp').textContent=T[lang].rdisp(poolRandom().length)}
function ponPresupuesto(x){presupuesto=x;pintaPresus()}
document.getElementById('rango').oninput=e=>ponPresupuesto(+e.target.value);
function pintaVacioRandom(){document.getElementById('rres').innerHTML='<div class="rvacio"><span class="dado">🎲</span><span>'+esc(T[lang].randomVacio)+'</span></div>'}
function aseguraResultadoVisible(){requestAnimationFrame(()=>{const r=document.getElementById('rres').getBoundingClientRect();if(r.top<12)window.scrollBy({top:r.top-12,behavior:'smooth'})})}
function eligeRandom(){const pool=poolRandom();const r=document.getElementById('rres');const fr=franjaDe(presupuesto);
if(!pool.length){regaloRandom=null;pintaBotonRandom();r.innerHTML='<div class="rvacio"><span class="dado">🎲</span><span>'+esc(T[lang].sinRandom)+'</span></div>';aseguraResultadoVisible();return}
if(!diaPropuestoEn.has(fr)){
 const dia=pool.find(o=>o.dia===fr);
 if(dia){diaPropuestoEn.add(fr);regaloRandom=dia;pintaRandom();aseguraResultadoVisible();return}}
let alternativas=pool.filter(o=>!o.dia);
if(!alternativas.length)alternativas=pool;
let o;do{o=alternativas[Math.floor(Math.random()*alternativas.length)]}while(alternativas.length>1&&regaloRandom&&o.u===regaloRandom.u);
regaloRandom=o;pintaRandom();aseguraResultadoVisible()}
function pintaRandom(){const o=regaloRandom;if(!o)return;pintaBotonRandom();
const distintivo=o.dia?`<span class="badge dia-badge">${esc(T[lang].diaBadge)}</span>`:badgeHtml(o);
const franja=o.dia?`<span class="dia-franja">${esc(T[lang].franjas[o.dia]||o.dia)}</span>`:'';
document.getElementById('rres').innerHTML=`<article class="rcard"><div class="rfoto">${distintivo}📦${o.i?`<img src="${esc(o.i)}" alt="${esc(o.n)}" loading="lazy" decoding="async" referrerpolicy="no-referrer" onerror="this.remove()">`:''}</div><div class="rinfo">${franja}<h3>${esc(o.n)}</h3><div class="tienda">${esc(o.t)} · ${esc(T[lang].cats[o.c]||o.c)}</div><div class="fila"><span class="precio">${fmt(o.p)}</span></div>${histHtml(o)}${cuponHtml(o)}<div class="racciones"><a class="ver" href="${esc(o.u)}" target="_blank" rel="noopener nofollow">${esc(T[lang].ver(o.t))}</a></div></div></article>`}
function ponLang(l){lang=l;localStorage.setItem('lang_merkemerke',l);document.documentElement.lang=l;const t=T[l];
document.getElementById('btn-eu').classList.toggle('on',l==='eu');document.getElementById('btn-es').classList.toggle('on',l==='es');
document.getElementById('sub').textContent=t.sub;
document.getElementById('tit-ofertas').textContent=t.titOfertas;document.getElementById('tit-random').textContent=t.randomTit;document.getElementById('sub-random').textContent=t.randomSub;pintaBotonRandom();pintaPresus();if(regaloRandom)pintaRandom();else pintaVacioRandom();document.getElementById('busca').placeholder=t.busca;document.getElementById('tit-smart').textContent=t.titSmart;document.getElementById('pie').textContent=t.pie;
document.getElementById('tit-intereses').textContent=t.titIntereses;pintaIntereses();pintaFiltros();pinta()}
document.getElementById('busca').oninput=e=>{filtrosSmart=parseSmart(e.target.value);chipsHtml();pinta()};
async function copiar(btn,codigo){try{await navigator.clipboard.writeText(codigo)}catch(e){const t=document.createElement('textarea');t.value=codigo;document.body.appendChild(t);t.select();document.execCommand('copy');t.remove()}btn.textContent=T[lang].copiado;btn.classList.add('copiado');setTimeout(()=>{btn.textContent=T[lang].copiar;btn.classList.remove('copiado')},1800)}
ponLang(lang);
</script></body></html>
"""


def main():
    ofertas = recoge()
    ahora = datetime.now(ZoneInfo("Europe/Madrid"))
    hoy = ahora.date()
    historico = carga_historico()
    if not historico["productos"] or "--sembrar" in sys.argv:
        print(f"Siembra inicial: {siembra(historico, hoy)} observaciones antiguas")
    conteo = distintivos(ofertas, historico, hoy)
    for franja, elegida, origen in elige_regalos_del_dia(ofertas, hoy):
        print(f"Regalo del día {franja} ({origen}): {elegida['n']} — "
              f"{precio_efectivo(elegida, hoy):.2f} € en {elegida['t']} "
              f"[id: {elegida['_k']}]")
    for o in ofertas:
        registra(historico, o["_k"], o["n"], o["t"], hoy.isoformat(), o["p"],
                 precio_con_cupon(o["t"], o["p"], hoy))
        o["id"] = o["_k"]  # ID estable, para la elección manual en JSON
        for interno in ("_k", "_amb", "_score", "_bajada"):
            o.pop(interno, None)
    guarda_historico(historico)
    print(f"Histórico: {len(historico['productos'])} productos; "
          f"distintivos hoy: {dict(conteo) or 'ninguno'}")
    meses = ["enero", "febrero", "marzo", "abril", "mayo", "junio", "julio",
             "agosto", "septiembre", "octubre", "noviembre", "diciembre"]
    fecha = f"{ahora.day} de {meses[ahora.month - 1]} de {ahora.year}, {ahora:%H:%M}"
    pagina = (PLANTILLA
              .replace("__FECHA__", fecha)
              .replace("__OFERTAS__", json.dumps(ofertas, ensure_ascii=False)))
    OUT.write_text(pagina, encoding="utf-8")
    print(f"{OUT}: {len(ofertas)} ofertas, {fecha}")


if __name__ == "__main__":
    sys.exit(main())
