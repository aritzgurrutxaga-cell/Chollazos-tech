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
# Fondo de armario: varias páginas de la fuente habitual (solo las
# tiendas permitidas, enlaces directos a tienda y sin nombrarla
# en la web), para que random/buscar tengan catálogo de sobra.
MAX_OFERTAS = 420
PAGINAS_FONDO = 8
# La web presenta estas tiendas, integradas en una misma lista,
# sin apartados por tienda ni comparadores. Zalando entra solo si
# la fuente publica ofertas suyas (a 16-12-2026, ninguna en las
# 800 recientes) y es la única tienda de ropa: ver filtra_ropa().
TIENDAS_PERMITIDAS = {"AliExpress", "Amazon", "PcComponentes",
                      "MediaMarkt", "Zalando"}
# Ninguna oferta vive más de una semana en el catálogo: al pasar,
# se borra de catalogo.json en el siguiente refresco, no solo se
# oculta en la web. La fecha que manda es fh (publicación en la
# fuente habitual) o, si no hay, f (día en que se recogió de la
# API de AliExpress por última vez). Sin fecha comprobable, fuera.
DIAS_MAX_OFERTA = 7


def oferta_reciente(o, ahora=None):
    ahora = ahora or datetime.now(ZoneInfo("Europe/Madrid"))
    cruda = str(o.get("fh") or o.get("f") or "").strip()
    if not cruda:
        return False
    try:
        if len(cruda) <= 10:
            return (date.fromisoformat(cruda[:10])
                    >= ahora.date() - timedelta(days=DIAS_MAX_OFERTA))
        dt = datetime.fromisoformat(cruda.replace("Z", "+00:00"))
        if dt.tzinfo is not None:
            dt = dt.astimezone(ZoneInfo("Europe/Madrid")).replace(tzinfo=None)
        return dt >= ahora.replace(tzinfo=None) - timedelta(
            days=DIAS_MAX_OFERTA)
    except ValueError:
        return False


def filtra_antiguas(ofertas, ahora=None):
    return [o for o in ofertas if oferta_reciente(o, ahora)]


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
               r"(\s+(Amazon|AliExpress|MediaMarkt|PcComponentes|Zalando|Xiaomi))?\s*!\s*", "", t, flags=re.I)
    # Precio pegado al final del título («... a 38,9€»): el precio ya
    # va en su sitio; en el título solo duplica y confunde.
    t = re.sub(r"\s+(?:a|por|solo|desde)?\s*\d{1,3}(?:\.\d{3})*(?:[.,]\d{1,2})?\s*€\s*$",
               "", t, flags=re.I)
    t = re.sub(r"\(?\s*c[oó]digo[^)]*\)", "", t, flags=re.I)
    t = re.sub(r"\s+", " ", t).strip(" ·—-")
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
    ("zalando.", "Zalando"),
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
                   "Zalando", "Xiaomi", "Miravia", "El Corte Inglés",
                   "Carrefour", "Lidl"):
        if nombre.lower() in texto:
            return nombre
    return "Tienda"


def categoria(titulo):
    """Categoría del producto (sin destinatarios)."""
    t = titulo.lower()
    reglas = [
        ("Juguetes", r"lego|juguete|peluche|muñeca|juego de mesa|puzzle|calendario de adviento"),
        ("Motor", r"casco[^.]{0,30}(moto|integral)|integral[^.]{0,30}casco|axxis|\bmotos?\b|motocicleta|motorista|soporte (de )?móvil coche|baliza v16|arrancador de coche|inflador de neumáticos"),
        ("Deporte", r"pistola de fascia|pistola de masaje|masajeador de percusi[oó]n"),
        ("Belleza", r"maquillaje|crema|sérum|serum|plancha de pelo|secador|perfume|colonia|afeitadora|maquinilla|cepillo de dientes|masajeador"),
        ("Cocina", r"molinillo|cepillo de limpieza|cepillo para polvo|café|cafe|espresso|cafetera|freidora|batidora|microondas|portafiltro|cocina|chocolate|vino|cerveza|jamón|queso"),
        ("Hogar", r"robot|aspirador|freidora|calefactor|hidrolimpiadora|enchuf|limpiacristales|cadenas de nieve|cama|colchón|sofá|silla|mesa|lámpara|taladro|herramienta|pistola de aire|cocina|cafetera|batidora|microondas|chocolate|vino|cerveza"),
        ("Deporte", r"cuerda para saltar|mancuernas|pesas|yoga|esterilla|balón|balon|raqueta|tienda de campaña|senderismo|camping|patinete|bicicleta|ebike|scooter|zapatillas"),
        ("Ropa", r"camiseta|pantalón|pantalon|zapatos|chaqueta|abrigo|sudadera|jersey|calcetines|ropa interior|bañador|mochila|gafas de sol|vestido|falda|bikini|bolso|cartera|monedero|gorra|bufanda|guantes"),
        ("Tech", r"redmi|iphone|pixel|galaxy|poco|smartphone|móvil|oneplus|nothing phone|smart tv|televisor|\btv\b|qled|oled|auricular|altavoz|barra de sonido|airpods|buds|portátil|monitor|ssd|teclado|ratón|mini pc|ordenador|tablet|ipad|nintendo|playstation|ps5|xbox|consola|videojuego|cockpit|smartwatch|reloj|pulsera|airtag"),
    ]
    for nombre, patron in reglas:
        if re.search(patron, t):
            return nombre
    return "Tech"


def etiquetas(titulo):
    """Etiquetas de interés para los filtros (excluyentes: solo uno activo)."""
    t = titulo.lower()
    tg = set()
    intereses = {
        "deportista": r"pistola de fascia|pistola de masaje|masajeador de percusi[oó]n|patinete|scooter|bicicleta|ebike|cuerda para saltar|mancuernas|pesas|yoga|esterilla|balón|raqueta|senderismo|camping|zapatillas|smartwatch|pulsera",
        "friki": r"lego|nintendo|playstation|ps5|xbox|videojuego|juegos|consola|cockpit|monitor gaming|torre gamdias|procesador|mini pc|disco duro|batmóvil|dc comics|super mario|zelda|cyberpunk|alan wake|resident evil|ea sports|puzzle|juego de mesa",
        "motor": r"casco[^.]{0,30}(moto|integral)|axxis|\bmotos?\b|motocicleta|motorista|coche|baliza|cadenas de nieve",
        "musica": r"auricular|altavoz|barra de sonido|guitarra|piano",
        "cocina": r"freidora|cafetera|batidora|cocina|microondas|chocolate|vino|cerveza|café|jamón|queso|molinillo|cepillo de limpieza|cepillo para polvo|espresso|portafiltro",
        "lectura": r"libro|kindle|ebook|cómic|novela",
        "gaming": r"nintendo|playstation|ps5|xbox|consola|videojuego|juegos|cockpit|teclado|ratón|monitor gaming|torre gamdias|procesador",
        "belleza": r"maquillaje|crema|sérum|serum|perfume|colonia|plancha de pelo|secador|afeitadora|maquinilla|cepillo de dientes|masajeador|cortaúñas",
        "hogar": r"robot aspirador|aspirador|enchuf|calefactor|lámpara|colchón|cama|sofá|silla|mesa|limpiacristales|hidrolimpiadora|taladro|herramienta|ring intercom|fire tv",
        "tech": r"smartphone|móvil|iphone|galaxy|redmi|oneplus|pixel|auricular|altavoz|smart tv|televisor|\btv\b|qled|oled|portátil|tablet|ipad|consola|nintendo|playstation|xbox|smartwatch|monitor|teclado|ratón|ssd|airpods|buds|mini pc|procesador|disco duro|airtag|enchuf|ring",
        "ropa": r"camiseta|pantalón|pantalon|chaqueta|abrigo|sudadera|jersey|vestido|falda|zapatillas|zapatos|calcetines|gorra|bufanda|guantes|bañador|bikini|mochila|bolso|cartera|monedero|gafas de sol",
    }
    for nombre, patron in intereses.items():
        if re.search(patron, t):
            tg.add("int:" + nombre)
    if re.search(r"lego|bloques|juguete|figura|peluche|muñeca", t):
        tg.discard("int:motor")
    if re.search(r"pistola de fascia|pistola de masaje", t):
        tg.discard("int:belleza")
    return sorted(tg)


# Ropa solo de Zalando, nunca de AliExpress (ni de otra tienda):
# un producto de ropa de otra tienda no entra en el catálogo, ni
# en Chollos, ni en regalos, ni en Buscar. Si la fuente publica
# ofertas de Zalando, esas sí entran como categoría Ropa.
ROPA_RE = re.compile(
    r"\b(camisetas?|camisas?|pantalones|pantalón|vaqueros|chaquetas?|"
    r"abrigos?|sudaderas?|jerseys?|vestidos?|faldas?|bikinis?|"
    r"bañadores?|calcetines|pijamas?|leggings|bermudas|zapatillas|"
    r"zapatos|botas|sandalias|gorras?|gorros?|sombreros?|boinas?|"
    r"pasamontañas|bufandas?|guantes|bolsos?|carteras?|billeteras?|"
    r"monederos?|mochilas?|riñoneras?|corbatas?)\b|gafas de sol|"
    r"chándal|chandal|sujetador|ropa interior|ropa (de hombre|de mujer|deportiva)|"
    r"traje de baño|cinturón|cinturon", re.I)


def es_ropa(oferta):
    # Por el título, no por la etiqueta: «reembolso» no es un bolso
    # y una secadora de ropa no es ropa.
    return bool(ROPA_RE.search(oferta.get("n") or ""))


def filtra_ropa(ofertas):
    quedan = []
    for o in ofertas:
        if o.get("t") == "Zalando":
            o["c"] = "Ropa"
            o["tg"] = sorted(set(o.get("tg") or []) | {"int:ropa"})
        elif es_ropa(o):
            continue
        elif "int:ropa" in (o.get("tg") or []):
            o["tg"] = [t for t in o["tg"] if t != "int:ropa"]
        quedan.append(o)
    return quedan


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


def precio_anterior(contenido, p):
    """Precio anterior tachado del bloque de oferta de la fuente.

    Solo vale si la fila de precio (precio actual + anterior tachado)
    casa con el precio del título: así la rebaja es verificable y no
    se mezcla con variantes ni con otras tiendas del mismo post.
    """
    if p is None:
        return None
    texto = html.unescape(contenido or "")
    filas = []
    for bloque in re.split(r"cegg-price-row", texto)[1:]:
        bloque = bloque[:900]
        m = re.search(r"cegg-price[^>]*>\s*([\d.,]+)\s*€", bloque)
        tachado = re.search(r"<s>\s*([\d.,]+)\s*€\s*</s>", bloque)
        if m and tachado:
            try:
                actual = float(m.group(1).replace(".", "").replace(",", "."))
                anterior = float(tachado.group(1).replace(".", "").replace(",", "."))
            except ValueError:
                continue
            if anterior > p and abs(actual - p) <= max(1.0, p * 0.10):
                filas.append((abs(actual - p), anterior))
    if not filas:
        return None
    filas.sort(key=lambda f: (f[0], -f[1]))
    return filas[0][1]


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
                        imagen or imagen_en_contenido(contenido),
                        precio_anterior(contenido, precio(titulo))))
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
    datos = []
    for pagina in range(1, PAGINAS_FONDO + 1):
        try:
            lote = json.loads(get(
                BASE + f"/wp-json/wp/v2/posts?per_page=100&page={pagina}"
                "&_embed=wp:featuredmedia"
                "&_fields=title,link,date,content,featured_media,_links,_embedded"))
        except Exception:
            if pagina == 1:
                raise
            break  # con lo ya traído basta como fondo
        if not lote:
            break
        datos.extend(lote)
    ofertas = []
    for d in datos:
        contenido = d.get("content", {}).get("rendered", "")
        ofertas.append((d["title"]["rendered"], enlace_tienda(contenido),
                        d.get("date", ""), "",
                        imagen_destacada(d) or imagen_en_contenido(contenido),
                        precio_anterior(contenido, precio(d["title"]["rendered"]))))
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
        ofertas.append((titulo, "", "", "", "", None))
    return ofertas

# Modelo normalizado interno de cada producto del catálogo: la
# secuencia marca/línea/número/sufijos sin descriptores ni
# especificaciones («Xiaomi Redmi Note 17 Pro 5G, Versión EEA» →
# «redmi note 17 pro»; «Xiaomi Redmi 17 4G» → «redmi 17»). Buscar
# compara modelos normalizados iguales: «redmi 18 pro» solo da ese,
# nada de Note ni Note Pro. Espejo de modeloNormalizado() en el JS.
_MODELO_IGNORA = {
    "5g", "4g", "3g", "lte", "wifi", "wi", "fi", "global", "version",
    "europea", "europeo", "eea", "eu", "original", "nuevo", "nueva",
    "smartphone", "movil", "telefono", "phone", "dual", "sim", "nfc",
    "gb", "tb", "mb", "ram", "rom", "memoria", "almacenamiento",
    "negro", "blanco", "gris", "azul", "rojo", "verde", "rosa",
    "plata", "dorado", "amarillo", "morado", "naranja", "black",
    "white", "grey", "gray", "blue", "red", "green", "pink",
    "silver", "gold", "de", "del", "la", "el", "los", "las", "con",
    "sin", "para", "por", "en", "y", "a", "al", "un", "una", "the",
    "with", "for", "and", "pack", "oferta", "envio", "gratis",
    "robot", "aspirador", "aspiradora", "auriculares", "audifonos",
    "headphones", "smartwatch", "reloj", "tablet", "tableta",
    "consola", "portatil", "laptop", "televisor", "tv", "monitor",
    "altavoz", "camara", "inalambrico", "inalambrica", "inalambricos",
    "inalambricas", "bluetooth", "ldac", "anc", "gaming",
    "ergonomica", "ergonomico", "transparente", "magnetica",
    "magnetico", "silicona", "cuero", "piel", "antichoque",
    "protectora", "protector", "series", "serie", "pulgadas",
    "inch", "inches", "pantalla", "screen", "display",
    "amoled", "lcd", "retina", "4k", "8k", "uhd", "hibiscus",
    "obsidian", "porcelain", "mint", "lavanda", "coral",
    "turquesa", "beige", "marfil", "fregasuelos", "fregona",
    "blanca","blancas","blancos","negra","negras","negros","roja","rojas","rojos","azules","verdes","rosas","grises","dorada","plateada","plateado","marron","violeta","lila","algodon","lana","poliester","nylon","metal","madera","plastico","cristal","acero","oro","women","men","woman","man","mujer","hombre","femenino","femenina","masculino","masculina","unisex","nino","nina","ninos","ninas","infantil","juvenil","talla","size","facial","hidratante","antiedad","eau","toilette","parfum","suave","ligera","ligero","comoda","comodo","ajustable","grande","pequena","pequeno",
}
_MODELO_ALIAS = {
    "xiaomi redmi": "redmi", "xiaomi poco": "poco",
    "samsung galaxy": "galaxy", "apple iphone": "iphone",
    "apple airpods": "airpods", "apple watch": "watch",
    "apple ipad": "ipad", "apple macbook": "macbook",
    "google pixel": "pixel",
}


def modelo_normalizado(nombre):
    import unicodedata
    segmento = re.split(r"[,|]", str(nombre or ""))[0]
    plano = unicodedata.normalize("NFD", segmento.lower())
    plano = "".join(c for c in plano if not unicodedata.combining(c))
    sinonimos = {"carcasa": "funda", "carcasas": "funda",
                 "colonia": "perfume", "cascos": "auriculares"}
    nt = []
    for t in re.split(r"[^a-z0-9+]+", plano):
        if not t:
            continue
        if t == "airfryer":
            nt += ["freidora", "aire"]
        else:
            nt.append(sinonimos.get(t, t))
    if nt and nt[0] == "lego":
        cod = next((t for t in nt if re.fullmatch(r"\d{4,}", t)), None)
        if cod:
            return "lego " + cod
    marcas = {
        "iphone", "galaxy", "pixel", "redmi", "xiaomi", "poco", "honor",
        "oneplus", "oppo", "vivo", "realme", "motorola", "huawei",
        "nothing", "airpods", "ipad", "macbook", "ps5", "playstation",
        "xbox", "switch", "roborock", "dreame", "ecovacs", "dyson",
        "lego", "sony", "samsung", "apple", "garmin", "amazfit",
        "buds", "watch", "lenovo", "asus", "acer", "hp", "dell",
        "msi", "nintendo", "google", "philips", "bosch", "makita",
        "anker", "jbl", "bose", "sennheiser", "lg", "tcl", "hisense",
        "lacoste","dior","chanel","nike","adidas","puma","eastpak","casio","nivea","cecotec","rowenta","braun","ikea","zara","mango","bershka","stradivarius","levis","tommy","hilfiger","calvin","klein","ralph","lauren","armani","versace","gucci","prada","burberry","hugo","boss","carolina","herrera","rabanne","givenchy","kenzo","azzaro","montblanc","bvlgari","dolce","gabbana","converse","vans","skechers","asics","reebok","fila",
    }
    accesorios = {
        "funda", "fundas", "carcasa", "carcasas", "correa", "correas",
        "cargador", "cargadores", "cable", "cables", "base",
        "protector", "protectora", "soporte", "adaptador", "estuche",
        "bolsa", "mochila",
    }
    categorias = {
        "perfume", "colonia", "zapatillas", "mochila", "camiseta",
        "vestido", "pantalon", "chaqueta", "gafas", "bolso",
        "cartera", "gorra", "sudadera", "jersey", "falda", "botas",
        "fundas", "carcasas", "correas", "cargadores", "cables",
        "sandalias", "crema", "champu", "gel", "maquillaje",
        "pintalabios", "mascara", "silla", "mesa", "lampara", "sofa",
        "cama", "armario", "escritorio", "teclado", "raton",
    }
    fabricantes = {
        "apple", "samsung", "xiaomi", "google", "sony", "nintendo",
        "microsoft", "huawei", "honor", "oneplus", "oppo", "vivo",
        "realme", "motorola", "nothing", "lenovo", "asus", "acer",
        "hp", "dell", "msi", "lg", "tcl", "hisense", "philips",
        "bosch", "makita", "anker", "jbl", "bose", "sennheiser",
        "garmin", "amazfit", "dyson", "lego", "cecotec", "rowenta",
        "braun", "ikea",
    }
    generico_cabeza = {"ordenador", "set", "kit", "edicion", "coleccion",
                       "mas", "smart", "pc"}
    linea_categoria = {
        "ipad": {"tablet", "tableta"},
        "iphone": {"smartphone", "movil", "telefono"},
        "galaxy": {"smartphone", "movil", "telefono"},
        "pixel": {"smartphone", "movil", "telefono"},
        "redmi": {"smartphone", "movil", "telefono"},
        "poco": {"smartphone", "movil", "telefono"},
        "macbook": {"portatil", "laptop", "ordenador"},
        "airpods": {"auriculares", "audifonos", "cascos"},
        "buds": {"auriculares", "audifonos", "cascos"},
        "watch": {"reloj", "smartwatch"},
        "ps5": {"consola"}, "xbox": {"consola"}, "switch": {"consola"},
        "roborock": {"robot", "aspirador", "aspiradora", "fregasuelos",
                     "fregona"},
        "ecovacs": {"robot", "aspirador", "aspiradora", "fregasuelos",
                    "fregona"},
    }
    bi = next((i for i, t in enumerate(nt) if t in marcas), -1)
    li = next((i for i, t in enumerate(nt) if t in linea_categoria), -1)
    # El sustantivo inicial manda: «Cabina de fotos… iPad» es una
    # cabina compatible, no un iPad. Solo se descarta el prefijo
    # genérico («Tablet Apple iPad») o el fabricante.
    cabeza_ajena = (
        li > 0 and nt[0] not in _MODELO_IGNORA
        and nt[0] not in fabricantes and nt[0] not in generico_cabeza
        and nt[0] not in linea_categoria[nt[li]]
        and not nt[0][0].isdigit())
    if bi > 0:
        nt = ([nt[0]] + nt[bi:]
              if nt[0] in accesorios or nt[0] in categorias
              or cabeza_ajena else nt[bi:])
    out = []
    for i, t in enumerate(nt):
        if t.isdigit() and i + 1 < len(nt) and nt[i + 1] in ("gb", "tb", "mb"):
            break
        if t.isdigit() and i + 1 < len(nt) and re.fullmatch(
                r"\d+(gb|tb|mb)", nt[i + 1]):
            break
        if re.fullmatch(r"20\d\d", t) and any(
                any(c.isdigit() for c in x) for x in out):
            break
        if t in _MODELO_IGNORA or re.fullmatch(r"\d+(gb|tb|mb|mm|hz|w|mah|mp)", t):
            if any(any(c.isdigit() for c in x) for x in out) or len(out) >= 2:
                break
            continue
        out.append(t)
        if re.fullmatch(r"\d{4,}", t) or len(out) >= 6:
            break
    if not out and nt:
        out.append(nt[0])
    modelo = " ".join(out)
    for de, a in _MODELO_ALIAS.items():
        nuevo = re.sub(r"(^| )" + re.escape(de) + r"(?= |$)",
                       r"\g<1>" + a, modelo)
        if nuevo != modelo:
            modelo = nuevo
            break
    return modelo


def busquedas_de(nombre, modelo=None):
    """Índice de búsqueda interno: cómo buscaría el usuario el
    producto (categoría, marca madre y sinónimos), además del modelo
    normalizado. Espejo de busquedasDe() en el JS."""
    m = modelo or modelo_normalizado(nombre)
    if not m:
        return ""
    n = re.sub(r"[^a-z0-9 ]", " ", modelo_normalizado(nombre + " " + m))
    import unicodedata
    plano = unicodedata.normalize("NFD", str(nombre or "").lower())
    plano = "".join(c for c in plano if not unicodedata.combining(c))
    titulo = " " + re.sub(r"[^a-z0-9]+", " ", plano) + " "
    mt = m.split()
    out = []

    def add(x):
        x = re.sub(r"\s+", " ", x or "").strip()
        if x and len(x) <= 64 and x not in out:
            out.append(x)

    add(m)
    if re.match(r"(redmi|poco)\b", m):
        add("xiaomi " + m)
    if m.startswith("galaxy "):
        add("samsung " + m)
    if re.match(r"(iphone|airpods|ipad|macbook|watch)\b", m):
        add("apple " + m)
    if m.startswith("pixel "):
        add("google " + m)
    categorias = {
        "perfume", "colonia", "zapatillas", "mochila", "camiseta",
        "vestido", "pantalon", "chaqueta", "gafas", "bolso",
        "cartera", "gorra", "sudadera", "jersey", "falda", "botas",
        "fundas", "carcasas", "correas", "cargadores", "cables",
        "sandalias", "crema", "champu", "gel", "maquillaje",
        "pintalabios", "mascara", "silla", "mesa", "lampara", "sofa",
        "cama", "armario", "escritorio", "teclado", "raton", "funda",
        "carcasa", "correa", "cargador", "cable", "base", "protector",
        "soporte", "adaptador", "estuche", "bolsa",
    }
    sin_cat = " ".join(mt[1:]) if mt and mt[0] in categorias else m
    if mt and mt[0] in categorias:
        add(sin_cat)
        if len(mt) > 1:
            add(mt[0] + " " + mt[1])
    if re.search(r"\b(iphone|galaxy|redmi|poco|pixel)\b", m) and not re.match(
            r"(funda|fundas|carcasa|carcasas|correa|correas|cargador|cargadores|cable|cables)\b", m):
        add("movil " + m)
        add("smartphone " + m)
    if re.search(r"\b(auriculares|buds|airpods|headphones|cascos)\b", titulo) \
            or re.search(r"\b(buds|airpods)\b", m):
        add("auriculares " + sin_cat)
        add("cascos " + sin_cat)
    if re.match(r"perfume\b", m):
        add("colonia " + sin_cat)
    if re.match(r"funda\b", m):
        add("carcasa " + sin_cat)
    if re.match(r"zapatillas\b", m):
        add("deportivas " + sin_cat)
    if re.search(r"\b(roborock|dreame|ecovacs)\b", m) or " aspirador" in titulo:
        add("robot aspirador " + sin_cat)
        add("aspiradora " + sin_cat)
    if " freidora" in titulo or " airfryer" in titulo:
        resto = re.sub(r"^freidora( de)? aire ?", "", sin_cat)
        add("airfryer " + resto)
        add("freidora de aire " + resto)
    if re.search(r"\b(reloj|smartwatch|watch)\b", titulo) or re.match(r"watch\b", m):
        add("reloj " + sin_cat)
        add("smartwatch " + sin_cat)
    if re.search(r"\bps5\b", m):
        add(re.sub(r"\bps5\b", "playstation 5", m))
    if "playstation 5" in m:
        add(m.replace("playstation 5", "ps5"))
    cap = re.search(r"\b(64|128|256|512|1024)\s?gb\b",
                    str(nombre or "").lower())
    if cap:
        add(m + " " + cap.group(1) + " gb")
    return "|".join(out[:8])


def fecha_hora(fecha):
    """Fecha/hora de publicación comparable (ISO local, sin zona).

    La API de WordPress da «2026-12-16T21:21:51» y el RSS una fecha
    RFC 822; sin la hora, las ofertas del mismo día no se pueden
    ordenar como en la fuente (la más reciente primero) y el orden
    por puntuación enterraba la última publicada.
    """
    fecha = str(fecha or "").strip()
    if "T" in fecha:
        return fecha[:19]
    try:
        from email.utils import parsedate_to_datetime
        dt = parsedate_to_datetime(fecha)
        if dt is not None:
            if dt.tzinfo is not None:
                dt = dt.astimezone(ZoneInfo("Europe/Madrid")).replace(tzinfo=None)
            return dt.isoformat(timespec="seconds")
    except Exception:  # noqa: BLE001
        pass
    return fecha[:10] if fecha[:4].isdigit() else ""


def recoge():
    errores = []
    for nombre, fn in (("WP API", desde_wp_api), ("RSS", desde_rss), ("portada", desde_portada)):
        try:
            crudas = fn()
        except Exception as e:  # noqa: BLE001
            errores.append(f"{nombre}: {e}")
            continue
        ofertas, vistos = [], set()
        for posicion, (titulo, enlace, fecha, cats, imagen, anterior) in enumerate(crudas):
            p = precio(titulo)
            if p is None or not enlace or "nolodejesescapar.com" in enlace:
                continue
            nombre_tienda = tienda(enlace, titulo, cats)
            if nombre_tienda not in TIENDAS_PERMITIDAS:
                continue
            if nombre_tienda != "Zalando" and ROPA_RE.search(titulo):
                continue  # ropa solo de Zalando
            clave, ambigua = clave_producto(enlace, nombre_tienda, titulo)
            marca = (clave, nombre_tienda, limpia(titulo).lower())
            if clave in vistos or marca in vistos:
                continue  # repetida en páginas del fondo: manda la nueva
            vistos.add(clave); vistos.add(marca)
            fh = fecha_hora(fecha)
            if not oferta_reciente({"fh": fh, "f": fecha[:10]}):
                continue  # publicada hace más de una semana: fuera
            oferta = {
                "n": limpia(titulo), "c": categoria(titulo),
                "t": nombre_tienda, "p": p, "u": enlace,
                "f": fh[:10] or fecha[:10], "i": imagen,
                "tg": etiquetas(titulo),
                # Prioridad interna en Chollos: las ofertas habituales
                # van siempre primero, en el orden reciente de la
                # fuente (fh = fecha/hora de publicación, po = posición
                # en la recogida, la más nueva primero), y el resto del
                # catálogo después. Marca opaca, sin nombrar la fuente.
                "pr": 1, "fh": fh, "po": posicion,
                "_k": clave, "_amb": ambigua,
            }
            if anterior and anterior > p:
                oferta["pa"] = round(anterior, 2)          # precio anterior
                oferta["rp"] = round((1 - p / anterior) * 100)  # % rebaja
                oferta["ra"] = round(anterior - p, 2)      # ahorro en €
            ofertas.append(oferta)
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
def cupon_vigente(o, fecha):
    """Cupón del propio producto (API promo_code_info), vigente en fecha.

    Nada de códigos fijos de campaña: un código solo existe si la API
    lo da para ese producto concreto, con su importe, mínimo y fechas.
    Si ya caducó, no ha empezado o se agotó (cantidad 0), no hay cupón
    y el precio que se muestra es el real sin descuento inventado.
    Campos en la oferta: cd=código, cdt=€ de descuento, cmin=mínimo,
    cdesde/chasta=epoch ms de vigencia, cq=cantidad restante.
    """
    if not isinstance(o, dict) or not o.get("cd"):
        return None
    try:
        dto = float(o.get("cdt") or 0)
        minimo = float(o.get("cmin") or 0)
    except (TypeError, ValueError):
        return None
    if dto <= 0 or dto >= (o.get("p") or 0) or (minimo and dto >= minimo):
        return None
    if o.get("cq") is not None and not (o["cq"] > 0):
        return None
    ahora_ms = int(datetime(fecha.year, fecha.month, fecha.day,
                            tzinfo=ZoneInfo("Europe/Madrid")).timestamp() * 1000)
    # Al generar se evalúa a mediodía para no perder el último día.
    ahora_ms += 12 * 3600 * 1000
    if o.get("cdesde") and ahora_ms < o["cdesde"]:
        return None
    if o.get("chasta") and ahora_ms > o["chasta"]:
        return None
    return {"codigo": o["cd"], "dto": dto, "minimo": minimo}


def precio_con_cupon(o, fecha=None):
    """Precio con el cupón vigente del producto, o None si no aplica."""
    if fecha is None:
        fecha = datetime.now(ZoneInfo("Europe/Madrid")).date()
    cupon = cupon_vigente(o, fecha)
    if not cupon or (o.get("p") or 0) < cupon["minimo"]:
        return None
    return round(o["p"] - cupon["dto"], 2)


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
    prod["m"] = modelo_normalizado(nombre)
    prod["q"] = busquedas_de(nombre, prod["m"])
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
                     fecha_iso, p, None)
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
            # mn, no m: m es el modelo normalizado y pisarlo hacía
            # que la web pintara «Mínimo visto: casco integral ·».
            o["mn"] = minimo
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


# --- Regalos del día por precio máximo -------------------------------------
# Los precios son «hasta»: elegir 50 € significa regalos de hasta 50 €,
# sin mínimo. Un regalo del día por tope (20, 50, 100, 200, 200+): el
# mejor chollo hasta ese precio (puede repetir en varios topes). Va dentro
# de «No sé qué regalar», precargado al abrir y al cambiar de tope, señalado
# como tal; «Otro» da alternativas hasta ese precio. La elección es
# automática al regenerar, salvo que regalo_del_dia.json guarde elecciones
# manuales para ese día, que tienen prioridad si siguen bajo el tope.
# Sí o sí tiene que estar rebajado y con buena rebaja, como reclamo:
# solo entran ofertas con descuento fuerte verificable (≥30 % y ≥8 €
# de ahorro) frente al precio anterior tachado de la fuente o frente
# al precio habitual del histórico. Si en una combinación no hay
# ninguna, esa combinación no tiene regalo del día: no se inventa.

REGALO_DIA = Path(__file__).with_name("regalo_del_dia.json")
FRANJAS_DIA = (
    # clave, mínimo exclusivo, máximo inclusivo: alrededor del precio
    # elegido (si elige 200 €, nada de regalos de 17 €).
    ("0-20", 0.0, 20.0),
    ("20-50", 20.0, 50.0),
    ("50-100", 50.0, 100.0),
    ("100-200", 100.0, 200.0),
    ("200+", 200.0, None),
)


def precio_efectivo(o, hoy):
    """Precio que manda para la franja: con cupón AliExpress si aplica."""
    return precio_con_cupon(o, hoy) or o["p"]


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
    return {}


def rebaja_fuerte(o):
    """(descuento %, ahorro €) si la rebaja es fuerte y verificable.

    Verificable = precio anterior tachado que casa con el precio del
    título (pa/rp/ra) o precio habitual del histórico (h/d). Fuerte =
    al menos un 30 % y 8 € de ahorro. Si no, None.
    """
    final = precio_con_cupon(o) or o["p"]
    candidatas = []
    if o.get("pa") and o["pa"] > final:
        candidatas.append(((1 - final / o["pa"]) * 100, o["pa"] - final))
    if o.get("h") and o["h"] > final:
        candidatas.append(((1 - final / o["h"]) * 100, o["h"] - final))
    fuertes = [(dto, ahorro) for dto, ahorro in candidatas
               if dto >= 30 and ahorro >= 8]
    return max(fuertes) if fuertes else None


def calidad_dia(o, hoy):
    """Puntuación del regalo del día y desempates deterministas.

    Manda la calidad de la oferta: distintivo de mínimo/chollazo, descuento
    frente al habitual y ahorro (ya resumidos en _score por distintivos()),
    bajada reciente y recencia de la publicación.
    """
    puntos_distintivo = {"minimo": 50, "iguala": 45, "chollazo": 40,
                         "casi": 30, "bajada": 20}.get(o.get("b"), 0)
    rebaja = rebaja_fuerte(o)
    puntos_rebaja = (min(rebaja[0], 60) * 1.5 + min(rebaja[1], 200) * 0.15) if rebaja else 0
    try:
        edad = (hoy - date.fromisoformat(o["f"])).days if o.get("f") else 30
    except ValueError:
        edad = 30
    recencia = max(0.0, 14.0 - edad)
    puntuacion = puntos_distintivo + puntos_rebaja + o.get("_score", 0.0) + recencia
    ahorro = rebaja[1] if rebaja else 0.0
    return (puntuacion, o.get("f") or "", ahorro,
            rebaja[0] if rebaja else 0,
            -o["p"], o["n"])


INTERESES_DIA = ("deportista", "friki", "motor", "musica", "cocina",
                 "lectura", "gaming", "belleza", "hogar", "tech", "ropa")


# Regalabilidad del regalo del día: nada puramente utilitario, de
# limpieza, repuesto o consumible, ni dependiente de talla exacta,
# salvo que el usuario esté en esa categoría (interés elegido).
NO_REGALABLE_RE = re.compile(
    r"aspiradora con cable|aspirador con cable|\bcables?\b|recambios?|"
    r"repuestos?|consumibles?|detergente|limpiador|quitamanchas|"
    r"bolsas? (de|para) aspirador|filtros? (de|para)|enchufes?|bombillas?|talla\s*[a-z0-9]|"
    r"robot aspirador|aspirador(a|es)?\b|fregona|limpieza del hogar|cepillo de limpieza|cepillo para polvo|"
    r"\btalla\b|casco integral", re.I)


def es_regalable_dia(o, interes):
    if interes in ("hogar", "cocina"):
        return True  # en Hogar/Cocina el usuario sí busca eso
    return not NO_REGALABLE_RE.search(o.get("n") or "")


def elige_regalos_del_dia(ofertas, hoy):
    """Un regalo del día por tope y por cada interés + tope.

    Marca o["dia"] con las combinaciones ganadoras: la general es la
    clave de franja («20-50») y la de interés es «interes|franja»
    («friki|20-50»). Devuelve [(combinación, oferta, origen)].
    La elección manual de regalo_del_dia.json solo manda en la general.
    """
    manuales = elecciones_manuales(hoy)
    for o in ofertas:
        o.pop("dia", None)  # marca de ayer en acumuladas: fuera
        o["qd"] = round(calidad_dia(o, hoy)[0], 2)
    elegidos = []
    ya_elegidos = set()  # general: un regalo distinto por tope
    combinaciones = [(None, clave, minimo, maximo)
                     for clave, minimo, maximo in FRANJAS_DIA]
    combinaciones += [(interes, clave, minimo, maximo)
                      for interes in INTERESES_DIA
                      for clave, minimo, maximo in FRANJAS_DIA]
    for interes, clave, minimo, maximo in combinaciones:
        candidatas = [o for o in ofertas
                      if es_regalable_dia(o, interes)
                      and rebaja_fuerte(o)
                      and en_franja(precio_efectivo(o, hoy), minimo, maximo)
                      and (interes is None
                           or "int:" + interes in (o.get("tg") or []))]
        if not candidatas:
            continue
        combinacion = clave if interes is None else f"{interes}|{clave}"
        elegida, origen = None, "automática"
        id_manual = manuales.get(clave) if interes is None else None
        if id_manual:
            elegida = next((o for o in candidatas if o["_k"] == id_manual), None)
            if elegida is not None:
                origen = "manual"
            else:
                print(f"Regalo del día {clave}: la elección manual "
                      f"{id_manual!r} no está hoy en esa franja con "
                      "rebaja fuerte verificable; se elige automáticamente")
        if elegida is None:
            if interes is None:
                libres = [o for o in candidatas if o["_k"] not in ya_elegidos]
                candidatas = libres or candidatas
            elegida = max(candidatas, key=lambda o: calidad_dia(o, hoy))
        elegida.setdefault("dia", []).append(combinacion)
        if interes is None:
            ya_elegidos.add(elegida["_k"])
        elegidos.append((combinacion, elegida, origen))
    return elegidos


PLANTILLA = r"""<!DOCTYPE html><html lang="es"><head><meta charset="utf-8"><meta name="viewport" content="width=device-width,initial-scale=1,viewport-fit=cover">
<meta name="theme-color" content="#ffffff">
<title>merkemerke — ideas de regalo al mejor precio</title>
<meta name="description" content="Ideas de regalo con los mejores precios y códigos de descuento, actualizadas a diario.">
<style>
/* MerkeMerke: smartphone primero. La base es el móvil (390px);
   el escritorio es una mejora centrada, no al revés. */
*{box-sizing:border-box;-webkit-tap-highlight-color:transparent}
html{-webkit-text-size-adjust:100%}
body{margin:0;overflow-x:clip;font-family:-apple-system,BlinkMacSystemFont,"Segoe UI",Roboto,Helvetica,Arial,sans-serif;background:#f6f6f4;color:#171717;-webkit-font-smoothing:antialiased}
header{position:relative;padding:8px 16px 5px;background:#fff;border-bottom:1px solid #e5e5e0}
.bar{display:grid;grid-template-columns:1fr auto 1fr;align-items:center;min-height:38px}
.lang{display:flex;align-items:center;gap:2px;font-size:.78rem;justify-self:start}
.lang button{min-width:36px;min-height:44px;padding:2px 4px;border:0;background:none;color:#a3a3a3;cursor:pointer;font-weight:600;font-size:.78rem;letter-spacing:.04em}
.lang button.on{color:#171717;text-decoration:underline;text-underline-offset:3px}
.lang span{color:#d6d6d0}
.logo{display:flex;align-items:center;gap:8px}
.mark{width:30px;height:30px;border-radius:8px;background:#171717;color:#fff;display:flex;align-items:center;justify-content:center;font-size:1.05rem;font-weight:800;letter-spacing:-.05em}
h1{margin:0;font-size:1.45rem;font-weight:800;letter-spacing:-.045em;color:#171717;line-height:1}
h1 span{color:#c81e1e}
.espacio{}
/* Subtítulo alineado con el inicio del texto «merkemerke» (no con la
   «m» del logo): va dentro del bloque del título, pegado a su izquierda */
.logo-texto{position:relative}
.sub{position:absolute;left:0;top:calc(100% + 1px);color:#a89d9d;margin:0;font-size:.58rem;font-weight:500;line-height:1.25;letter-spacing:.08em;text-transform:lowercase;text-align:left;white-space:nowrap}
main{padding:10px 10px calc(28px + env(safe-area-inset-bottom))}
.cab{display:flex;align-items:baseline;gap:8px;margin:20px 2px 14px}
h2{margin:0;font-size:1.05rem;font-weight:750;letter-spacing:-.02em}
.cuenta{color:#8a8a8a;font-size:.8rem}
/* Pestañas como en gasolina.eus: dos secciones, lettering profesional
   en mayúsculas con tracking; la activa en negro sólido como el logo */
.pestanas{display:grid;grid-template-columns:1fr 1fr 1fr;gap:4px;background:#ececea;border:1px solid #e0e0da;border-radius:999px;padding:4px;margin:2px 0 12px}
.pestana{min-height:46px;border:0;border-radius:999px;background:transparent;color:#737373;cursor:pointer;display:flex;align-items:center;justify-content:center;gap:5px;padding:8px 6px;font-family:inherit;font-size:.7rem;font-weight:750;letter-spacing:.04em;white-space:nowrap;text-transform:uppercase;-webkit-tap-highlight-color:transparent;touch-action:manipulation;transition:background .18s ease,color .18s ease,transform .12s cubic-bezier(.34,1.56,.64,1)}
.pestana:active{transform:scale(.97)}
.pestana.on{background:#171717;color:#fff;box-shadow:0 4px 12px rgba(23,23,23,.18)}
.pestana:focus-visible{outline:3px solid rgba(200,30,30,.55);outline-offset:2px}
.pestana-ico{font-size:.9rem;letter-spacing:0}
[hidden]{display:none!important}
.intereses-chollos{border:1px solid #e5e5e0;border-radius:14px;background:#fff;margin:0 0 12px;padding:10px}
.badge{position:absolute;top:6px;left:6px;z-index:1;padding:3px 7px;border-radius:999px;font-size:.64rem;font-weight:800;letter-spacing:.03em;color:#fff}
.badge.minimo,.badge.iguala{background:#15803d}
.badge.chollazo{background:#e11d48}
.badge.casi{background:#fde68a;color:#92400e}
.badge.bajada{background:#64748b}
/* Marca de cupón: pastilla ámbar con estrella encajada en la esquina
   superior izquierda de la foto; si hay distintivo de
   mínimo/chollazo, va justo debajo de él, también encajada. */
.badge-cupon{position:absolute;top:0;left:0;text-align:center;z-index:1;padding:4px 9px 5px;border-radius:0 0 10px 0;background:#f59e0b;color:#3f2a00;font-size:.68rem;font-weight:800;letter-spacing:.02em;line-height:1.2}
.badge+.badge-cupon{top:26px;border-radius:0 10px 10px 0}
.card.minimo,.card.iguala{border-color:#15803d;box-shadow:0 0 0 1px #15803d}
.card.chollazo{border-color:#e11d48;box-shadow:0 0 0 1px #e11d48}
.card.casi{border-color:#d97706}
.hist{overflow-wrap:break-word;color:#737373;font-size:.7rem;line-height:1.4;margin:-2px 0 8px}
/* Tarjetas: una por fila en el móvil, a todo el ancho de la pantalla */
.ver-mas{grid-column:1/-1;padding:14px;border:1px solid #ddd;border-radius:12px;background:#fff;font:inherit;font-weight:600;cursor:pointer}.grid{display:grid;grid-template-columns:minmax(0,1fr);gap:12px}
.card{background:#fff;border:1px solid #e5e5e0;border-radius:14px;padding:12px;display:flex;flex-direction:column;min-width:0;overflow:hidden}
.foto{position:relative;aspect-ratio:16/10;display:flex;align-items:center;justify-content:center;margin-bottom:10px;overflow:hidden}
.foto img{position:absolute;inset:0;width:100%;height:100%;object-fit:contain;background:transparent}
.card h3{overflow-wrap:break-word;margin:0 0 4px;font-size:.95rem;font-weight:600;color:#262626;line-height:1.3;min-height:2.6em;display:-webkit-box;-webkit-line-clamp:2;-webkit-box-orient:vertical;overflow:hidden}
.tienda{color:#8a8a8a;font-size:.74rem;white-space:nowrap;overflow:hidden;text-overflow:ellipsis}
.fecha-oferta{color:#8b8882;font-size:.72rem;margin-top:1px}
.card .fila{margin:4px 0 8px}
.fila{display:flex;align-items:baseline;gap:7px;flex-wrap:wrap}
.precio{font-size:1.22rem;font-weight:800;letter-spacing:-.02em;color:#c81e1e}
/* Con cupón: precio tachado y, al lado, el precio bueno en verde. */
.precio-antes{color:#8a8a8a;text-decoration:line-through;font-size:.95rem;font-weight:650;font-variant-numeric:tabular-nums}
.precio.bueno{color:#15803d}
/* Botón de tienda estilo Amazon, refinado: pastilla amarilla sobria,
   texto oscuro legible, borde fino y sombra discreta. Sin degradados
   estridentes ni aspecto de anuncio. */
a.ver{margin-top:auto;display:flex;align-items:center;justify-content:center;gap:6px;min-height:44px;text-align:center;background:#ffd814;border:1px solid #f0c400;color:#0f1111;font-weight:600;font-size:.86rem;letter-spacing:.01em;padding:9px 16px;border-radius:999px;text-decoration:none;box-shadow:0 2px 5px rgba(15,17,17,.14);transition:background .15s ease,box-shadow .15s ease,transform .1s ease}
a.ver::after{content:'›';font-size:1.05rem;line-height:1;font-weight:600;color:#565959}
a.ver:hover{background:#f7ca00;box-shadow:0 2px 6px rgba(15,17,17,.18)}
a.ver:active{background:#f0b800;transform:scale(.985);box-shadow:inset 0 1px 3px rgba(15,17,17,.18)}
a.ver:focus-visible{outline:3px solid rgba(0,113,133,.55);outline-offset:2px}
/* Cupón AliExpress: una sola línea limpia — descuento, código legible
   y botón de copiar sólido. Sin letra diminuta ni elementos apretados. */
.cupon-card{min-width:0;display:flex;flex-direction:column;gap:4px;background:#fef2f2;border:1px dashed #e8a0a0;border-radius:10px;padding:4px 4px 4px 8px;margin:0 0 8px;white-space:nowrap;transition:background .2s,border-color .2s}
.cupon-fila{display:flex;flex-wrap:wrap;align-items:center;gap:4px}
.cupon-card .dto{flex:none;font-size:.76rem;font-weight:800;color:#c81e1e;font-variant-numeric:tabular-nums}
.cupon-card .codigo{flex:1 0 auto;min-width:max-content;font-family:ui-monospace,SFMono-Regular,Menlo,Consolas,monospace;font-size:.74rem;letter-spacing:0;font-weight:700;color:#171717;text-align:center}
.cupon-card.falta{opacity:.72}
.cupon-card.copiado{background:#f0fdf4;border-color:#86c79a}
.copiar{flex:none;width:auto;min-width:54px;min-height:36px;padding:0 8px;border:0;border-radius:8px;background:#c81e1e;color:#fff;font-weight:700;font-size:.74rem;cursor:pointer;font-family:inherit;white-space:nowrap}
.copiar:active{transform:scale(.96);background:#a81616}
.copiar.copiado{background:#15803d;font-size:.62rem}
footer{color:#8a8a8a;text-align:center;padding:20px 16px calc(20px + env(safe-area-inset-bottom));font-size:.8rem}
/* Pantallas algo mayores: 3 columnas */
@media(min-width:600px){.grid{grid-template-columns:repeat(3,minmax(0,1fr));gap:10px}main{padding-left:16px;padding-right:16px}}
/* Escritorio: centrado y digno, sin mandar */
@media(min-width:900px){
 header{padding:26px 16px 18px;text-align:center}
 .bar{grid-template-columns:1fr}
 .logo{justify-self:center}
 .lang{position:absolute;top:18px;left:20px;flex:none}
 .espacio{display:none}
 .mark{width:34px;height:34px}
 h1{font-size:1.7rem}
 .sub{font-size:.62rem}
 main{max-width:1080px;margin:auto;padding:16px 16px 44px}
 .grid{grid-template-columns:repeat(auto-fill,minmax(210px,1fr));gap:12px}
 .card{padding:10px}
 .card h3{font-size:.88rem}
}

/* Regalo del día: distintivo pequeño y sutil dentro del random */
.dia-banner{align-self:flex-start;background:#fef2f2;color:#b91c1c;border:1px solid #fecaca;font-weight:700;letter-spacing:.08em;text-align:center;padding:3px 9px;border-radius:999px;font-size:.68rem;line-height:1.35}
/* Filtros de interés arriba del regalo; rango de precio debajo,
   chips pequeños excluyentes, solo uno activo */
.intereses{display:flex;flex-wrap:wrap;gap:4px;margin:10px 0 2px;padding:10px 0 2px;border-top:1px solid #f6d7d7}
#intereses{margin:0 0 2px;padding:0 0 8px;border-top:0}
.intereses button{min-height:32px;padding:3px 8px;border-radius:999px;border:1px solid #eccaca;background:rgba(255,255,255,.72);color:#6b4a4a;cursor:pointer;font-size:.72rem;font-family:inherit}
.intereses button:active{transform:scale(.96)}
.intereses button.on{background:#c81e1e;border-color:#c81e1e;color:#fff;font-weight:700}
.fcuenta{align-self:center;color:#8a8a8a;font-size:.74rem;margin-left:2px;white-space:nowrap}
/* No sé qué regalar: banner compacto, entero al abrir en móvil */
.random{background:#fffdfd;border:1px solid #f0d8d8;border-radius:18px;padding:16px 14px;margin:0 0 4px;box-shadow:0 10px 30px rgba(120,40,40,.045)}
.random-cab{display:flex;align-items:center;justify-content:space-between;gap:10px;margin-bottom:4px}
.random h2{font-size:1.15rem}
.rango{display:flex;align-items:flex-start;gap:10px;margin-top:10px}
.rango output{font-weight:800;color:#c81e1e;min-width:64px;text-align:right;font-size:.95rem;padding-top:11px;white-space:nowrap}
/* Hitos integrados en la propia barra: 20, 50, 100, 200 y 200+ €.
   La barra va por pasos (un paso por franja) para que los hitos queden
   repartidos y se puedan tocar bien en el móvil. */
.barra{position:relative;flex:1;min-width:0;height:66px}
.barra input[type=range]{width:100%;height:44px;min-height:44px;margin:0;padding:0;border:0;background:transparent;accent-color:#c81e1e;-webkit-appearance:none;appearance:none;cursor:pointer;vertical-align:middle}
.hito{position:absolute;top:0;width:44px;height:66px;transform:translateX(-50%);background:none;border:0;padding:0;cursor:pointer;font-family:inherit;color:#737373;-webkit-tap-highlight-color:transparent}
.hito::before{content:'';position:absolute;left:50%;top:22px;width:10px;height:10px;transform:translate(-50%,-50%);border-radius:50%;background:#fff;border:2px solid #f0a3a3;box-sizing:border-box}
.hito span{position:absolute;left:50%;top:42px;transform:translateX(-50%);font-size:.72rem;font-weight:600;white-space:nowrap}
.hito:active span{transform:translateX(-50%) scale(.94)}
.hito.on{color:#c81e1e}
.hito.on::before{width:14px;height:14px;background:#c81e1e;border-color:#fff;box-shadow:0 0 0 2px #c81e1e}
.hito.on span{font-weight:800}
.rango input[type=range]::-webkit-slider-runnable-track{height:8px;border-radius:999px;background:#fecaca}
.rango input[type=range]::-webkit-slider-thumb{-webkit-appearance:none;appearance:none;box-sizing:border-box;width:30px;height:30px;margin-top:-11px;border-radius:50%;background:#c81e1e;border:3px solid #fff;box-shadow:0 1px 5px rgba(0,0,0,.35)}
.rango input[type=range]::-moz-range-track{height:8px;border-radius:999px;background:#fecaca}
.rango input[type=range]::-moz-range-thumb{box-sizing:border-box;width:30px;height:30px;border-radius:50%;background:#c81e1e;border:3px solid #fff;box-shadow:0 1px 5px rgba(0,0,0,.35)}
.rdisp{color:#8a8a8a;font-size:.78rem;margin:-4px 0 6px}
/* Sin botón grande abajo (parecía publicidad): la propia pestaña
   «No sé qué regalar», al estar activa, se convierte en
   «Otro regalo ↻» latiendo como un corazón, y pulsarla de nuevo
   muestra el siguiente regalo. El latido va en el refino final. */
.random-cab h2{margin:0;font-weight:500;font-size:.92rem;letter-spacing:.14em;text-transform:lowercase;color:#8a6a6a}
@keyframes dado{0%{transform:rotate(0) scale(1)}40%{transform:rotate(200deg) scale(1.35)}70%{transform:rotate(320deg) scale(1.15)}100%{transform:rotate(360deg) scale(1)}}
.rres.pulso::after{content:'';position:absolute;inset:0;border-radius:14px;border:2px solid rgba(200,30,30,.5);pointer-events:none;animation:anillo .95s cubic-bezier(.22,1,.36,1) forwards}
@keyframes anillo{from{opacity:.9;transform:scale(1)}to{opacity:0;transform:scale(1.015,1.03)}}
/* Resultado justo encima del botón, con altura reservada: al tocar
   «Otro» el regalo se ve entero sobre el dedo y el botón no se mueve. */
.rdisp-fila{display:flex;align-items:baseline;justify-content:space-between;gap:10px}
.rcuenta{color:#a3a3a3;font-size:.74rem;font-variant-numeric:tabular-nums;white-space:nowrap}
/* Random sin scroll: un solo regalo ocupa todo el recuadro y no se
   mueve; solo cambia al pulsar «Otro/Beste bat», con el recuadro
   creciendo un poco en el cambio. */
.rres{position:relative;margin:2px 0 0;min-height:252px;padding:12px;border:1px dashed #d6d6d0;border-radius:14px;background:#fafaf9;display:flex;align-items:stretch;overflow:hidden;transform-origin:center;transition:box-shadow .25s ease}
.rres:has(.rcard){border-style:solid;border-color:#e5e5e0;background:#fff}
/* Revamp del cambio de regalo (solo lo de abajo; el botón de arriba
   no se toca): coreografía lenta tipo ASMR. El recuadro «respira»,
   una luz cálida barre la tarjeta, el regalo anterior se derrite y
   el nuevo se enfoca por capas —foto, textos, precio, cupón y botón—
   y se asienta con un último suspiro de escala. Sin scroll. */
.rres.cambio{animation:respira 1.9s cubic-bezier(.22,1,.36,1)}
@keyframes respira{0%{transform:scale(.997);box-shadow:0 0 0 rgba(200,30,30,0)}38%{transform:scale(1.005);box-shadow:0 14px 34px rgba(200,30,30,.14)}72%{transform:scale(1.0015);box-shadow:0 8px 22px rgba(200,30,30,.08)}100%{transform:scale(1);box-shadow:0 0 0 rgba(200,30,30,0)}}
.rres.cambio::before{content:'';position:absolute;inset:-20% -35%;z-index:3;pointer-events:none;background:linear-gradient(112deg,transparent 38%,rgba(255,205,205,.28) 47%,rgba(255,255,255,.62) 51%,rgba(255,226,196,.30) 55%,transparent 64%);transform:translateX(-72%) rotate(.001deg);animation:barrido-luz 1.85s cubic-bezier(.22,1,.36,1) both;will-change:transform,opacity}
@keyframes barrido-luz{0%{opacity:0;transform:translateX(-72%)}22%{opacity:1}58%{opacity:.9}100%{opacity:0;transform:translateX(72%)}}
.rslide{flex:1 1 auto;width:100%;display:flex;flex-direction:column;gap:10px;min-width:0;will-change:opacity,transform,filter}
.rslide.rsale{position:absolute;top:12px;left:12px;right:12px;width:auto;z-index:2;pointer-events:none}
.rslide.difuminado .rcard,.rslide.difuminado .rcard .rtop,.rslide.difuminado .rcard .cupon-card,.rslide.difuminado .rcard .racciones{animation:none}
/* Suspense breve al pulsar «Otro»: un velo cálido tapa el regalo
   unos instantes («¿Qué será…?») y luego se levanta mientras la
   tarjeta se enfoca por capas. Expectación sin desesperar. */
.velo-suspense{position:absolute;inset:0;z-index:4;display:flex;flex-direction:column;align-items:center;justify-content:center;gap:7px;border-radius:14px;background:radial-gradient(circle at 50% 38%,rgba(255,255,255,.97),rgba(255,241,242,.96) 55%,rgba(254,226,226,.94));backdrop-filter:blur(7px);-webkit-backdrop-filter:blur(7px);animation:velo 1.35s cubic-bezier(.22,1,.36,1) both;will-change:opacity,transform,filter}
.velo-suspense .velo-regalo{font-size:3rem;line-height:1;animation:velo-regalo 1.05s cubic-bezier(.34,1.56,.64,1) both;filter:drop-shadow(0 10px 16px rgba(200,30,30,.20))}
.velo-suspense .velo-texto{font-size:1.02rem;font-weight:700;letter-spacing:.02em;color:#7f1d1d}
.velo-suspense .velo-pista{font-size:.74rem;font-weight:650;letter-spacing:.13em;text-transform:uppercase;color:#b45309}
.velo-suspense .velo-puntos{display:flex;gap:6px;margin-top:2px}
.velo-suspense .velo-puntos i{width:7px;height:7px;border-radius:50%;background:#e11d48;animation:velo-punto .72s ease-in-out infinite}
.velo-suspense .velo-puntos i:nth-child(2){animation-delay:.14s;background:#f97316}
.velo-suspense .velo-puntos i:nth-child(3){animation-delay:.28s;background:#f59e0b}
@keyframes velo{0%{opacity:0;transform:scale(.985);filter:blur(5px)}14%{opacity:1;transform:scale(1);filter:blur(0)}58%{opacity:1;transform:scale(1)}100%{opacity:0;transform:translateY(-12px) scale(1.025);filter:blur(7px)}}
@keyframes velo-regalo{0%{transform:translateY(12px) scale(.72) rotate(-7deg);opacity:0}38%{transform:translateY(-5px) scale(1.12) rotate(5deg);opacity:1}58%{transform:translateY(2px) scale(.98) rotate(-3deg)}76%{transform:translateY(-3px) scale(1.05) rotate(2deg)}100%{transform:none;opacity:1}}
@keyframes velo-punto{0%,100%{transform:translateY(0) scale(.82);opacity:.45}50%{transform:translateY(-5px) scale(1.12);opacity:1}}
.rvacio{flex:1;display:flex;flex-direction:column;align-items:center;justify-content:center;gap:6px;color:#8a8a8a;font-size:.9rem;text-align:center}
.rvacio .dado{font-size:1.9rem;line-height:1}
.rvacio-btns{display:flex;flex-wrap:wrap;gap:8px;justify-content:center;margin-top:10px;padding:0 12px}
.rvacio-btns button{min-height:44px;padding:10px 16px;border:1.5px solid #20201e;border-radius:999px;background:#20201e;color:#fff;font-family:inherit;font-size:.9rem;font-weight:700;cursor:pointer}
.rvacio-btns button.secundario{background:#fff;color:#20201e}
.rcard{flex:1;display:flex;flex-direction:column;gap:10px;min-width:0;min-height:192px;animation:entra 1.55s cubic-bezier(.16,1,.3,1) both}
.rtop{display:flex;gap:14px;flex:1;min-width:0;align-items:stretch}
.rcard .cupon-card{margin:0}
@keyframes entra{0%{opacity:0;transform:translateY(16px) scale(.965) rotate(-.35deg);filter:blur(13px) saturate(.84) brightness(1.06)}42%{opacity:.82;transform:translateY(5px) scale(.99) rotate(.12deg);filter:blur(4px) saturate(.96)}72%{opacity:1;transform:translateY(-2px) scale(1.008);filter:blur(0) saturate(1.05)}88%{transform:translateY(1px) scale(.999)}100%{opacity:1;transform:none;filter:none}}
.rcard .rtop{animation:flota 1.5s cubic-bezier(.16,1,.3,1) .08s both}
.rcard .cupon-card{animation:flota 1.35s cubic-bezier(.16,1,.3,1) .42s both}
.rcard .racciones{animation:flota 1.3s cubic-bezier(.16,1,.3,1) .58s both}
@keyframes flota{0%{opacity:0;transform:translateY(14px) scale(.985);filter:blur(5px)}55%{opacity:1;filter:blur(0)}78%{transform:translateY(-2px) scale(1.004)}100%{opacity:1;transform:none;filter:none}}
.rfoto img{animation:foto 1.9s cubic-bezier(.16,1,.3,1) both}
@keyframes foto{0%{transform:scale(1.15) rotate(.6deg)}62%{transform:scale(1.018) rotate(-.15deg)}100%{transform:scale(1) rotate(0)}}
@media(prefers-reduced-motion:reduce){.rres.cambio,.rres.cambio::before,.rcard,.rcard .rtop,.rcard .cupon-card,.rcard .racciones,.rfoto img,.rres.pulso::after,.velo-suspense,.velo-suspense .velo-regalo,.velo-suspense .velo-puntos i{animation:none}.rres{transition:none}#tab-random.on{animation:none}#tab-random.gira .tab-otro-ico{animation:none}}
.rfoto{position:relative;flex:none;width:124px;display:flex;align-items:center;justify-content:center;overflow:hidden}
.rfoto img{position:absolute;inset:0;width:100%;height:100%;object-fit:contain;background:transparent}
.rinfo{flex:1;min-width:0;display:flex;flex-direction:column;overflow:hidden}
.rinfo h3{margin:0 0 4px;font-size:.92rem;font-weight:650;line-height:1.3;display:-webkit-box;-webkit-line-clamp:2;-webkit-box-orient:vertical;overflow:hidden}
.rinfo .hist{white-space:nowrap;overflow:hidden;text-overflow:ellipsis}
.rinfo .precio{font-size:1.3rem}
.racciones{display:flex;gap:8px;margin-top:0}
.racciones a.ver{flex:1;margin-top:0}
@media(min-width:900px){.random{padding:20px}.rfoto{width:150px}}

/* Refino editorial: un punto más de seriedad sin perder el gancho.
   Paleta neutra, rojo solo como acento de marca, bordes y sombras
   finos; se mantienen pestañas, latido, háptica y animación. */
body{background:#f7f7f5;color:#20201e}
header{border-bottom-color:#e8e6e1}
.mark{background:#20201e;border-radius:7px}
h1{font-weight:760}
h1 span{color:#a52a24}
.sub{color:#8b8882}
.pestanas{background:#eeeeeb;border-color:#e3e1dc}
.pestana{color:#6f6c66;font-size:.78rem;padding:8px 3px;font-weight:650;letter-spacing:.01em;text-transform:none}
.pestana.on{background:#20201e;box-shadow:0 3px 10px rgba(32,32,30,.14)}
.pestana:focus-visible{outline-color:rgba(165,42,36,.45)}
/* Pestaña activa = botón de otro regalo: late como un corazón
   (doble latido con escala y anillo rojo) para invitar a pulsarla
   otra vez; al pulsar se hunde y el ↻ gira. El icono va en un
   círculo rojo suave para que se lea como acción, sin gritar. */
#tab-random.on{font-weight:750;letter-spacing:.015em;animation:tab-latido 1.6s ease-in-out infinite;will-change:transform,box-shadow}
@keyframes tab-latido{0%,100%{transform:scale(1);box-shadow:inset 0 0 0 1px rgba(255,138,128,.28),0 3px 10px rgba(32,32,30,.14),0 0 0 0 rgba(165,42,36,0)}12%{transform:scale(1.035);box-shadow:inset 0 0 0 1px rgba(255,138,128,.45),0 5px 14px rgba(32,32,30,.20),0 0 0 6px rgba(165,42,36,.24)}24%{transform:scale(1);box-shadow:inset 0 0 0 1px rgba(255,138,128,.28),0 3px 10px rgba(32,32,30,.14),0 0 0 0 rgba(165,42,36,0)}38%{transform:scale(1.022);box-shadow:inset 0 0 0 1px rgba(255,138,128,.38),0 4px 12px rgba(32,32,30,.18),0 0 0 5px rgba(165,42,36,.17)}56%{transform:scale(1);box-shadow:inset 0 0 0 1px rgba(255,138,128,.28),0 3px 10px rgba(32,32,30,.14),0 0 0 0 rgba(165,42,36,0)}}
#tab-random.on:active{animation:none;transform:scale(.96)}
.tab-otro-ico{display:inline-flex;align-items:center;justify-content:center;width:1.38em;height:1.38em;border-radius:999px;background:rgba(165,42,36,.94);box-shadow:0 0 0 1px rgba(255,255,255,.20);font-size:1em;line-height:1;color:#fff;will-change:transform}
#tab-random.gira .tab-otro-ico{animation:tab-gira .9s cubic-bezier(.22,1,.36,1)}
@keyframes tab-gira{0%{transform:rotate(0) scale(1)}40%{transform:rotate(200deg) scale(1.35)}70%{transform:rotate(320deg) scale(1.15)}100%{transform:rotate(360deg) scale(1)}}
.random{background:#fff;border-color:#e6e3de;box-shadow:0 8px 28px rgba(32,32,30,.05)}
.intereses{border-top-color:#ece9e4;gap:5px}
/* Tags destacados un pelín más: algo mayores, con más peso y sombra
   suave; el activo (por defecto «Todos») bien visible en negro. */
.intereses button{min-height:34px;padding:4px 10px;background:#fff;border:1px solid #cfc9c0;color:#3f3d39;font-size:.76rem;font-weight:650;box-shadow:0 1px 3px rgba(32,32,30,.07)}
.intereses button.on{background:#20201e;border-color:#20201e;color:#fff;font-weight:800;box-shadow:0 3px 9px rgba(32,32,30,.22)}
.intereses-chollos{border-color:#e6e3de}
/* Rango de precio debajo del regalo, destacado un pelín más:
   caja cálida muy suave, valor en rojo de marca y barra/thumb con
   algo más de presencia, sin perder el tono serio. */
.rango{margin:10px 0 0;background:#fdf6f5;border:1px solid #f0dcd9;border-radius:14px;padding:2px 12px 0}
.rango output{color:#a52a24;font-size:1.02rem;font-weight:850}
.rango input[type=range]{accent-color:#a52a24}
.rango input[type=range]::-webkit-slider-runnable-track{background:#eec9c5}
.rango input[type=range]::-webkit-slider-thumb{width:32px;height:32px;margin-top:-12px;background:#a52a24;box-shadow:0 2px 7px rgba(165,42,36,.35)}
.rango input[type=range]::-moz-range-track{background:#eec9c5}
.rango input[type=range]::-moz-range-thumb{width:32px;height:32px;background:#a52a24;box-shadow:0 2px 7px rgba(165,42,36,.35)}
.hito{color:#6f6c66}
.hito span{font-size:.76rem;font-weight:700}
.hito::before{border-color:#d8a49f}
.hito.on{color:#a52a24}
.hito.on span{font-weight:850}
.hito.on::before{background:#a52a24;box-shadow:0 0 0 2px #a52a24,0 2px 6px rgba(165,42,36,.30)}
.rdisp{margin:4px 0 8px;color:#6f6c66}
.rres{background:#fbfbfa;border-color:#e6e3de}
.rres:has(.rcard){border-color:#e6e3de}
.dia-banner{background:#fdf3e7;color:#8a4b12;border-color:#ecd9bd;font-weight:750}
.dia-banner .dia-dto{color:#b42318}
.card{border-color:#e7e4de;border-radius:16px;box-shadow:0 1px 2px rgba(32,32,30,.035)}
.card.minimo,.card.iguala{border-color:#7fb08f;box-shadow:0 0 0 1px rgba(47,125,79,.35)}
.card.chollazo{border-color:#d8a0a3;box-shadow:0 0 0 1px rgba(166,61,64,.28)}
.card.casi{border-color:#d9c08a}
.foto,.rfoto{background:transparent}
.card h3{font-weight:620;color:#2a2a28}
.tienda{color:#8b8882}
.precio{color:#20201e;font-weight:760}
.precio.bueno{color:#28784a}
.precio-antes{color:#96928c}
.badge{font-weight:700;letter-spacing:.055em}
.badge.minimo,.badge.iguala{background:#2f7d4f}
.badge.chollazo{background:#a63d40}
.badge.casi{background:#f3e5c3;color:#77551c}
.badge.bajada{background:#6b7280}
.badge-cupon{background:#f7ead0;color:#6b4e12;font-weight:700}
.cupon-card{background:#fbfaf7;border:1px solid #e5ded2}
.cupon-card .dto{color:#a52a24}
.cupon-card .codigo{color:#3a3936}
.copiar{background:#20201e}
.copiar:active{background:#33322f}
.copiar.copiado{background:#28784a}
a.ver{background:#f7d54d;border-color:#e3c24a;box-shadow:0 1px 3px rgba(32,32,30,.10)}
a.ver:hover{background:#efc93f;box-shadow:0 1px 4px rgba(32,32,30,.13)}
a.ver:active{background:#e5bd2f}
/* Botón con estilo propio por tienda, serio y reconocible:
   Amazon amarillo en pastilla, AliExpress rojo, PcComponentes
   oscuro con acento naranja, MediaMarkt rojo corporativo. */
a.ver-amazon{background:#ffd814;border-color:#f0c400;color:#0f1111;border-radius:999px}
a.ver-amazon:hover{background:#f7ca00}
a.ver-amazon:active{background:#f0b800}
a.ver-amazon::after{color:#b12704}
a.ver-aliexpress{background:#e62e04;border-color:#c62802;color:#fff;border-radius:12px;box-shadow:0 2px 6px rgba(230,46,4,.25)}
a.ver-aliexpress:hover{background:#d12803}
a.ver-aliexpress:active{background:#b92402}
a.ver-aliexpress::after{color:#ffd9d0}
a.ver-pccomponentes{background:#171a21;border-color:#171a21;color:#fff;border-radius:10px;box-shadow:0 2px 6px rgba(23,26,33,.28)}
a.ver-pccomponentes:hover{background:#22262f}
a.ver-pccomponentes:active{background:#0f1116}
a.ver-pccomponentes::after{color:#ff6000}
a.ver-mediamarkt{background:#df0000;border-color:#b80000;color:#fff;border-radius:10px;box-shadow:0 2px 6px rgba(223,0,0,.28)}
a.ver-mediamarkt:hover{background:#c40000}
a.ver-mediamarkt:active{background:#a80000}
a.ver-zalando{background:#1a1a1a;border-color:#000;color:#fff;border-radius:10px;box-shadow:0 2px 6px rgba(0,0,0,.28)}
a.ver-zalando:hover{background:#333}
a.ver-zalando:active{background:#000}
a.ver-zalando::after{color:#ccc}
a.ver-mediamarkt::after{color:#ffd9d9}
.rres.pulso::after{border-color:rgba(165,42,36,.38)}
.velo-suspense{background:radial-gradient(circle at 50% 38%,rgba(255,255,255,.98),rgba(250,249,246,.97) 58%,rgba(243,240,236,.95))}
.velo-suspense .velo-regalo{font-size:2.55rem;filter:drop-shadow(0 8px 14px rgba(32,32,30,.16))}
.velo-suspense .velo-texto{color:#33322f;font-weight:650}
.velo-suspense .velo-pista{color:#8a6d4b}
.velo-suspense .velo-puntos i{background:#a52a24}
.velo-suspense .velo-puntos i:nth-child(2){background:#c47a3a}
.velo-suspense .velo-puntos i:nth-child(3){background:#d9a441}
footer{color:#8b8882;line-height:1.55}
/* Sin avance automático: solo controles manuales grandes y claros
   —Anterior y Siguiente— en una pastilla segmentada como las
   pestañas, sin parecer anuncio. */
.rauto{margin:9px 2px 0}
.rauto[hidden]{display:none}
.rcontroles{display:grid;grid-template-columns:1fr 1fr;gap:4px;background:#eeeeeb;border:1px solid #e3e1dc;border-radius:999px;padding:4px}
.rcontrol{min-height:44px;border:0;border-radius:999px;background:transparent;color:#4a4843;font-family:inherit;font-size:.78rem;font-weight:700;line-height:1;cursor:pointer;display:flex;align-items:center;justify-content:center;gap:5px;padding:8px 4px;white-space:nowrap;touch-action:manipulation;-webkit-tap-highlight-color:transparent;transition:background .18s ease,color .18s ease,transform .12s cubic-bezier(.34,1.56,.64,1)}
.rcontrol:active{transform:scale(.97);background:#fff}
.rcontrol:disabled{opacity:.38;cursor:default;transform:none;background:transparent}
.rcontrol:focus-visible{outline:3px solid rgba(165,42,36,.45);outline-offset:2px}
.rcontrol .rcontrol-ico{font-size:.72rem;line-height:1}
#r-siguiente{background:#20201e;color:#fff;box-shadow:0 3px 10px rgba(32,32,30,.14)}
#r-siguiente:active{background:#33322f}
#r-siguiente .rcontrol-ico{font-size:.95rem;color:#f0b429}
@media(prefers-reduced-motion:reduce){.rcontrol{transition:none}}

/* Dos pasos: 1 elegir precio máximo y categorías; 2 sugerencias
   dentro de la propia web (nada de pantalla completa: parecía un
   anuncio). Marco de página, cabecera y pestañas siempre visibles,
   y el descuento/ahorro explicados como en una ficha seria. */
#tab-random.on{animation:none}
.paso1{display:flex;flex-direction:column;gap:6px}
.paso-tit{margin:12px 2px 2px;font-size:.78rem;font-weight:800;letter-spacing:.09em;text-transform:uppercase;color:#6f6c66}
.paso-tit:first-child{margin-top:2px}
.paso-tit b{color:#a52a24}
.btn-sugerir{margin-top:14px;min-height:58px;border:0;border-radius:16px;background:#20201e;color:#fff;font-family:inherit;font-size:1.05rem;font-weight:800;letter-spacing:.01em;cursor:pointer;box-shadow:0 8px 22px rgba(32,32,30,.22);display:flex;align-items:center;justify-content:center;gap:9px;touch-action:manipulation;animation:tab-latido 1.9s ease-in-out infinite}
.btn-sugerir:active{transform:scale(.975);animation:none}
.btn-sugerir .sug-ico{display:inline-flex;align-items:center;justify-content:center;width:30px;height:30px;border-radius:50%;background:#a52a24;font-size:1rem}
.paso-nota{color:#8b8882;font-size:.76rem;text-align:center;margin:4px 0 0}
.fs{background:#fff;border:1px solid #e6e3de;border-radius:18px;box-shadow:0 8px 28px rgba(32,32,30,.05);padding:14px 14px 16px;margin:0 0 4px}
.fs[hidden]{display:none!important}
.fs-cab{display:flex;align-items:flex-start;gap:10px;margin-bottom:4px}
.fs-tit-bloque{flex:1;min-width:0}
.fs-tit{display:block;font-weight:800;letter-spacing:-.02em;font-size:1.02rem;line-height:1.25}
/* Rango y categoría editables arriba en sugerencias: dos selectores
   nativos en pastilla, compactos, que reaplican al momento. */
.fs-edit{display:flex;gap:8px;flex-wrap:nowrap;width:100%}
.fs-edit select{appearance:none;-webkit-appearance:none;flex:1 1 0;min-width:0;width:50%;min-height:48px;padding:10px 30px 10px 14px;border:1.5px solid #d9c9bd;border-radius:15px;background:linear-gradient(180deg,#fffaf5,#f7eee6) url("data:image/svg+xml,%3Csvg xmlns='http://www.w3.org/2000/svg' width='12' height='7'%3E%3Cpath d='M1 1l5 5 5-5' fill='none' stroke='%23a52a24' stroke-width='2'/%3E%3C/svg%3E") no-repeat right 12px center;color:#20201e;font-family:inherit;font-size:.95rem;font-weight:800;cursor:pointer;box-shadow:0 4px 14px rgba(165,42,36,.10),inset 0 1px 0 #fff}
.fs-edit select:last-child{border-color:#c9d4c5;background:linear-gradient(180deg,#fbfdf8,#eef5ea) url("data:image/svg+xml,%3Csvg xmlns='http://www.w3.org/2000/svg' width='12' height='7'%3E%3Cpath d='M1 1l5 5 5-5' fill='none' stroke='%231e6b3c' stroke-width='2'/%3E%3C/svg%3E") no-repeat right 12px center;box-shadow:0 4px 14px rgba(30,107,60,.10),inset 0 1px 0 #fff}
.fs-edit select:active{transform:scale(.98)}
.fs-meta{color:#8b8882;font-size:.76rem;line-height:1.45;margin:3px 0 10px}
.fs-cab .rcuenta{padding-top:22px}
.fs .rres{min-height:0;margin:0;border:1px solid #e6e3de;background:#fff}
.fs .rcard{min-height:0}
.fs .rtop{flex-direction:column;gap:10px}
.fs .rfoto{width:100%;flex:none;height:218px}
.fs .rinfo h3{font-size:1.05rem;line-height:1.35;-webkit-line-clamp:3}
.fs .rinfo .precio{font-size:1.65rem}
.fs .precio-antes{font-size:1.05rem}
.fs .hist{white-space:normal;font-size:.82rem;color:#4a4843}
.fs a.ver{min-height:50px;font-size:.95rem}
.fs .rauto{margin-top:10px}
/* Ahorro explicado en una fila de ficha, no en un grito de anuncio:
   antes tachado, descuento y euros que se ahorran, con su origen. */
.r-ahorro{display:flex;align-items:center;gap:8px;flex-wrap:wrap;background:#f2f7f3;border:1px solid #cfe3d4;border-radius:12px;padding:9px 11px;margin:2px 0 0;font-size:.84rem;color:#33523d}
.r-ahorro s{color:#96928c}
.r-ahorro strong{color:#1e6b3c;font-size:.95rem}
.r-ahorro-dto{background:#1e6b3c;color:#fff;font-weight:800;border-radius:999px;padding:2px 9px;font-size:.8rem}
.r-ahorro-origen{flex-basis:100%;color:#7a8a7e;font-size:.72rem;line-height:1.4}
@media(min-width:900px){.fs{padding:20px}.fs .rfoto{height:280px}}
.r-chollo{align-self:flex-start;display:inline-flex;align-items:center;gap:7px;background:#15803d;color:#fff;font-weight:850;letter-spacing:.05em;padding:6px 12px;border-radius:999px;font-size:.86rem}
.r-chollo.suave{background:#ece9e4;color:#6f6c66}
.r-chollo .r-dto{background:rgba(255,255,255,.22);border-radius:999px;padding:1px 8px}

/* Paso 2 de una vez en móvil, sin scroll de página: la vista ocupa
   exactamente el alto visible (100dvh) y la foto es la pieza flexible
   que absorbe la diferencia entre pantallas. Cabecera, pestañas,
   chollo/descuento, botón de tienda y Anterior/Siguiente quedan
   siempre a la vista; el pie se oculta solo en este paso. */
@media(max-width:899px){
body.paso2{height:100dvh;overflow:hidden;display:flex;flex-direction:column}
body.paso2 header{flex:none;padding:5px 16px 4px}
body.paso2 .bar{min-height:34px}
body.paso2 main{flex:1;min-height:0;display:flex;flex-direction:column;padding:7px 10px calc(8px + env(safe-area-inset-bottom))}
body.paso2 .pestanas{flex:none;margin:0 0 8px;padding:3px}
body.paso2 .pestana{min-height:40px;padding:6px}
body.paso2 footer{display:none}
body.paso2 .fs{flex:1;min-height:0;display:flex;flex-direction:column;padding:10px 12px;margin:0}
body.paso2 .fs-cab{flex:none;align-items:center;margin:0 0 8px}
body.paso2 .fs-edit select{min-height:46px;font-size:.92rem;padding:9px 28px 9px 12px}
body.paso2 .fs-meta{display:none}
body.paso2 .fs-cab .rcuenta{padding:0}
body.paso2 .fs .rres{flex:1;min-height:0;padding:10px}
body.paso2 .rslide{height:100%;min-height:0;gap:7px}
body.paso2 .rslide.rsale{top:10px;left:10px;right:10px}
body.paso2 .rcard{height:100%;min-height:0;gap:7px}
body.paso2 .rtop{flex:1;min-height:0;gap:7px}
body.paso2 .fs .rfoto{flex:1 1 auto;min-height:56px;height:auto}
body.paso2 .rinfo{flex:none}
body.paso2 .fs .rinfo h3{font-size:.98rem;line-height:1.28;-webkit-line-clamp:2;margin:0 0 2px}
body.paso2 .fs .rinfo .precio{font-size:1.45rem}
body.paso2 .fs .precio-antes{font-size:.98rem}
body.paso2 .fs .hist{white-space:nowrap;overflow:hidden;text-overflow:ellipsis;font-size:.76rem;margin:0}
body.paso2 .r-chollo{padding:5px 10px;font-size:.8rem}
body.paso2 .r-ahorro{padding:6px 8px;margin:1px 0 0;gap:6px;font-size:.8rem}
body.paso2 .r-ahorro strong{font-size:.9rem}
body.paso2 .r-ahorro-origen{display:none}
body.paso2 .cupon-card{padding:3px 3px 3px 8px}
body.paso2 .copiar{min-height:32px}
body.paso2 .fs a.ver{min-height:44px;padding:7px 14px;font-size:.9rem}
body.paso2 .fs .rauto{flex:none;margin:7px 0 0}
body.paso2 .rcontrol{min-height:42px}
}
/* Pantallas bajas: se recorta lo accesorio antes que la foto y los
   controles, para que siga cabiendo todo sin scroll. */
@media(max-width:899px) and (max-height:640px){
body.paso2 .fs .rinfo h3{-webkit-line-clamp:1;font-size:.92rem}
body.paso2 .rinfo .tienda{display:none}
body.paso2 .r-chollo{padding:4px 9px;font-size:.76rem}
body.paso2 .fs a.ver{min-height:40px}
body.paso2 .rcontrol{min-height:40px}
}
/* Sugerencias como carrusel vertical: se desliza con el dedo hacia
   arriba y cada regalo encaja con snap, pero solo se ve una
   tarjeta: la siguiente no asoma, para que no parezca un scroll
   infinito. Que se puede deslizar lo dice el aviso superpuesto
   «Desliza ↓», que parpadea hasta deslizar por primera vez. Sin
   botón Siguiente. Mismas animaciones e iconos que en horizontal. */
.fs .rres{display:flex;flex-direction:column;gap:12px;overflow-y:auto;overflow-x:hidden;scroll-snap-type:y mandatory;scroll-padding:10px;-webkit-overflow-scrolling:touch;scrollbar-width:none;overscroll-behavior-y:contain;touch-action:pan-y;scroll-behavior:smooth}
.fs .rres::-webkit-scrollbar{display:none}
.fs .rslide{flex:0 0 100%;scroll-snap-align:center;scroll-snap-stop:always;transform-origin:center;will-change:transform,opacity,filter}
.rres-wrap{position:relative}
body.paso2 .rres-wrap{flex:1;min-height:0;display:flex;flex-direction:column}
body.paso2 .rres-wrap .rres{flex:1;min-height:0}
.rdesliza-aviso{position:absolute;inset:0;z-index:5;display:flex;align-items:center;justify-content:center;pointer-events:none}
.rdesliza-aviso[hidden]{display:none}
.rdesliza-aviso span{background:rgba(32,32,30,.84);color:#fff;font-weight:800;font-size:1.05rem;letter-spacing:.02em;padding:12px 22px;border-radius:999px;box-shadow:0 10px 28px rgba(32,32,30,.30);animation:desliza-parpadeo .85s ease-in-out infinite}
@keyframes desliza-parpadeo{0%,100%{opacity:1;transform:translateY(0)}50%{opacity:.35;transform:translateY(12px)}}
@media(prefers-reduced-motion:reduce){.fs .rres{scroll-behavior:auto}.fs .rslide{filter:none!important;opacity:1!important;transform:none!important}.rdesliza-aviso span{animation:none}}
.rdesliza{display:flex;align-items:center;margin:9px 2px 0}
.rprogreso{flex:1;height:4px;border-radius:999px;background:#eeeeeb;overflow:hidden}
.rprogreso i{display:block;height:100%;width:0;border-radius:999px;background:#a52a24;transition:width .25s ease}
.buscar-wrap{position:relative}
.buscar-caja{display:flex;align-items:center;gap:9px;background:#fff;border:1.5px solid #d8d5cd;border-radius:16px;padding:0 14px;min-height:56px;box-shadow:0 4px 14px rgba(32,32,30,.06)}
.buscar-dropdown{margin-top:8px;background:#fff;border:1px solid #d8d5cd;border-radius:16px;box-shadow:0 10px 30px rgba(32,32,30,.14);overflow-x:hidden;max-height:min(46dvh,420px);overflow-y:auto;overscroll-behavior:contain;touch-action:pan-y;-webkit-overflow-scrolling:touch;scrollbar-width:thin}
.buscar-dropdown[hidden]{display:none}
.dd-tit{display:block;font-size:.7rem;font-weight:800;letter-spacing:.09em;text-transform:uppercase;color:#8b8882;padding:12px 16px 5px}
.dd-op{display:flex;align-items:center;gap:11px;width:100%;box-sizing:border-box;border:0;border-top:1px solid #f0eee8;background:#fff;padding:12px 16px;font-family:inherit;font-size:.95rem;color:#20201e;text-align:left;cursor:pointer;touch-action:pan-y;-webkit-tap-highlight-color:transparent;min-height:52px}
.dd-op:first-of-type{border-top:0}
.dd-op .dd-ico{flex:none;color:#8b8882;font-size:.9rem}
.dd-op .dd-txt{flex:1;min-width:0;overflow:hidden;text-overflow:ellipsis;white-space:nowrap}
.dd-op .dd-sub{display:block;font-size:.78rem;color:#73716b;overflow:hidden;text-overflow:ellipsis;white-space:nowrap;margin-top:1px}
.dd-op .dd-precio{flex:none;font-weight:800;font-size:.9rem;white-space:nowrap}
.dd-op.activa,.dd-op:hover{background:#faf6f2}
.dd-op.activa .dd-ico{color:#a52a24}
.buscar-caja:focus-within{border-color:#20201e}
.buscar-ico{font-size:1.05rem;color:#6f6c66}
#buscar-input{flex:1;min-width:0;border:0;outline:0;background:transparent;font-family:inherit;font-size:1rem;color:#20201e}
#buscar-limpiar{border:0;background:#eeeeeb;color:#55534d;border-radius:999px;width:32px;height:32px;font-size:1rem;cursor:pointer;flex:none}
.buscar-nota{color:#73716b;font-size:.85rem;margin:10px 2px 0}
/* Barra de progreso mientras llegan resultados en directo:
   visible hasta que la busqueda termina, luego desaparece. */
.buscar-progreso{height:5px;background:#ece9e2;border-radius:999px;overflow:hidden;margin:14px 2px 2px}
.buscar-progreso i{display:block;height:100%;width:42%;border-radius:999px;background:linear-gradient(90deg,#a52a24,#e07a2f);animation:buscar-barra 1.05s ease-in-out infinite}
@keyframes buscar-barra{0%{transform:translateX(-115%)}100%{transform:translateX(265%)}}
@media (prefers-reduced-motion:reduce){.buscar-progreso i{animation:none;width:100%;opacity:.55}}
.buscar-vacio{text-align:center;color:#73716b;padding:28px 12px}
.buscar-vacio b{display:block;color:#20201e;font-size:1rem;margin-bottom:5px}
/* Sugerencias de variantes según se escribe: pastillas pulsables
   justo bajo el buscador, serias y claras en móvil. */
.buscar-variantes{margin-top:10px}
.buscar-variantes[hidden]{display:none}
.buscar-variantes .var-tit{display:block;font-size:.72rem;font-weight:800;letter-spacing:.09em;text-transform:uppercase;color:#8b8882;margin:0 2px 7px}
.var-lista{display:flex;flex-wrap:wrap;gap:7px}
.var-lista button{border:1px solid #cfc9c0;background:#fff;border-radius:999px;padding:9px 13px;font-family:inherit;font-size:.9rem;font-weight:600;color:#20201e;cursor:pointer;box-shadow:0 1px 3px rgba(32,32,30,.06);touch-action:manipulation;-webkit-tap-highlight-color:transparent}
.var-lista button:active{transform:scale(.97);background:#20201e;color:#fff}
.var-lista button:focus-visible{outline:3px solid rgba(165,42,36,.45);outline-offset:2px}
.auto-estado{color:#73716b;font-size:.9rem;margin:14px 2px 0}
.buscar-cab{display:flex;align-items:baseline;gap:8px;margin:16px 2px 0}.buscar-cab h2{font-size:1.02rem}.auto-lista{display:flex;flex-direction:column;gap:10px;margin-top:12px}
.auto-fila{display:flex;gap:14px;align-items:center;content-visibility:auto;contain-intrinsic-size:auto 108px;touch-action:manipulation;-webkit-tap-highlight-color:transparent;background:#fff;border:1px solid #e3e0d8;border-radius:16px;padding:12px 14px;text-decoration:none;color:#20201e;box-shadow:0 2px 8px rgba(32,32,30,.04)}
.auto-fila:active{transform:scale(.99)}
.auto-fila.mejor{border-color:#1c7c43;box-shadow:0 0 0 1px #1c7c43 inset}
.auto-foto{width:72px;height:72px;flex:none;background:transparent;display:flex;align-items:center;justify-content:center;overflow:hidden;font-size:1.3rem}
.auto-foto img{display:block;width:100%;height:100%;object-fit:contain;background:transparent}
.codigo-chip{background:#fef3c7;color:#92400e;border-color:#fde68a;cursor:pointer;font-family:ui-monospace,Menlo,Consolas,monospace}
.auto-info{flex:1;min-width:0}
.auto-info h3{font-size:1rem;line-height:1.3;margin:0;display:-webkit-box;-webkit-line-clamp:2;-webkit-box-orient:vertical;overflow:hidden}
.auto-tienda{color:#73716b;font-size:.84rem;margin-top:3px}
.auto-precio{text-align:right;flex:none}
.auto-precio b{font-size:1.18rem;display:block}
.auto-precio span{color:#73716b;font-size:.76rem;display:block;margin-top:2px}
.var-chip{display:inline-block;background:#fdf3e3;color:#8a5a00;font-weight:700;font-size:.72rem;border-radius:999px;padding:2px 8px;margin-top:3px}.auto-badge{display:inline-block;background:#e7f4ec;color:#146c3c;font-weight:750;font-size:.72rem;border-radius:999px;padding:2px 8px;margin-bottom:4px}
@media(prefers-reduced-motion:reduce){.btn-sugerir{animation:none}}

/* «No sé qué regalar» estirado hasta abajo y más abierto: el panel
   ocupa el alto visible, respira en vertical y el botón de sugerir
   queda abajo, en la zona del pulgar. */
.random{min-height:calc(100dvh - 252px);display:flex;flex-direction:column;padding:18px 14px 20px}
.paso1{flex:1;gap:8px}
.paso-tit{margin:14px 2px 4px;font-size:.84rem}
.paso-tit:first-child{margin-top:4px}
.rango{padding:6px 14px 2px}
.rdisp{text-align:center;margin:8px 0 2px}
.btn-sugerir{margin-top:16px;min-height:60px;font-size:1.08rem;border-radius:16px}
@media(min-width:900px){.random{min-height:0}}
/* Categorías como tarjetas vistosas con color e icono propios,
   menos minimalistas, en «No sé qué regalar» y en Chollos. */
.intereses{display:grid;grid-template-columns:repeat(3,minmax(0,1fr));gap:7px;border-top:0;padding:0;margin:4px 0}
#intereses{padding:0}
.intereses-chollos{padding:10px}
.intereses button{min-height:50px;padding:8px 6px;border-radius:16px;font-size:.82rem;font-weight:750;line-height:1.15;display:flex;flex-direction:column;align-items:center;justify-content:center;gap:3px;border:1.5px solid transparent;box-shadow:0 3px 10px rgba(32,32,30,.09);transition:transform .12s ease,box-shadow .15s ease}
.intereses button .cat-ico{font-size:1.25rem;line-height:1}
.intereses button:active{transform:scale(.96)}
.intereses button.int-todos{background:linear-gradient(135deg,#20201e,#4a4540);color:#fff}
.intereses button.int-deportista{background:linear-gradient(135deg,#dcfce7,#86efac);color:#14532d}
.intereses button.int-friki{background:linear-gradient(135deg,#ede9fe,#c4b5fd);color:#4c1d95}
.intereses button.int-motor{background:linear-gradient(135deg,#ffedd5,#fdba74);color:#7c2d12}
.intereses button.int-musica{background:linear-gradient(135deg,#fce7f3,#f9a8d4);color:#831843}
.intereses button.int-cocina{background:linear-gradient(135deg,#fef3c7,#fcd34d);color:#78350f}
.intereses button.int-lectura{background:linear-gradient(135deg,#dbeafe,#93c5fd);color:#1e3a8a}
.intereses button.int-gaming{background:linear-gradient(135deg,#e0e7ff,#a5b4fc);color:#312e81}
.intereses button.int-belleza{background:linear-gradient(135deg,#ffe4e6,#fda4af);color:#881337}
.intereses button.int-hogar{background:linear-gradient(135deg,#ccfbf1,#5eead4);color:#134e4a}
.intereses button.int-tech{background:linear-gradient(135deg,#e0f2fe,#7dd3fc);color:#0c4a6e}
.intereses button.int-ropa{background:linear-gradient(135deg,#fae8ff,#e879f9);color:#701a75}
.intereses button.on{outline:3px solid #20201e;outline-offset:1px;transform:scale(1.02);box-shadow:0 6px 16px rgba(32,32,30,.20);filter:saturate(1.18)}
.fcuenta{grid-column:1/-1;text-align:center}
/* Filtros compactos y minimalistas en «No sé qué regalar» y en
   Chollos: 4 columnas con icono pequeño y sin sombra. En el primero,
   panel un poco más alargado y con más aire (sin estirarlo hasta
   abajo), para que «Sugerir regalos» siga visible sin scroll. */
.random{min-height:0;padding:18px 14px 20px}
.paso1{flex:none;gap:8px}
.paso-tit{margin:13px 2px 3px;font-size:.78rem}
.paso-tit:first-child{margin-top:4px}
.rango{padding:6px 12px 2px}
.rdisp{margin:7px 0 2px}
#panel-random .intereses,#panel-chollos .intereses{grid-template-columns:repeat(4,minmax(0,1fr));gap:5px;margin:2px 0}
#panel-chollos .intereses-chollos{padding:8px;border-radius:12px}
#panel-random .intereses button,#panel-chollos .intereses button{min-height:38px;padding:4px 2px;border-radius:11px;font-size:.69rem;font-weight:650;gap:1px;border:1px solid rgba(32,32,30,.06);box-shadow:none;background:rgba(255,255,255,.72);color:#45423d}
#panel-random .intereses button .cat-ico,#panel-chollos .intereses button .cat-ico{font-size:.88rem;opacity:.9}
#panel-random .intereses button.on,#panel-chollos .intereses button.on{outline:1.5px solid #20201e;outline-offset:0;transform:none;box-shadow:none;background:#f3f1ec;color:#20201e;filter:none}
.btn-sugerir{margin-top:14px;min-height:54px;font-size:1rem}
.btn-sugerir .sug-ico{width:26px;height:26px;font-size:.9rem}
.paso-nota{margin:5px 0 0}
/* Títulos de paso 1 y 2: lettering editorial bien visible —
   serif grande y oscura en caja normal (no versalita gris),
   número pequeño en rojo y línea fina. */
.paso-tit{display:block;font-size:.78rem;font-weight:800;letter-spacing:.09em;text-transform:uppercase;color:#6f6c66;line-height:1.15;margin:13px 2px 3px}
.paso-tit:first-child{margin-top:4px}
.paso-tit b{color:#a52a24}
.paso-tit span{font-size:.78rem}

/* Ronda 2 visual: CTA único de marca, Chollos compacto, píldoras */
a.ver,a.ver-amazon,a.ver-aliexpress,a.ver-pccomponentes,a.ver-mediamarkt,a.ver-zalando{background:#20201e;border:1px solid #20201e;color:#fff;border-radius:12px;box-shadow:0 2px 6px rgba(32,32,30,.18)}
a.ver:hover{background:#33322f}a.ver:active{background:#171717}a.ver::after{color:#f0b8b8}
.pestanas{grid-template-columns:1.45fr 1fr 1fr}
.pestana{padding-inline:12px}
@media(max-width:390px){.pestana{font-size:.66rem;letter-spacing:.015em;padding-inline:10px}}
/* Categorías regalos: Todos en su fila, resto simétrico 3 columnas */
#panel-random .intereses{grid-template-columns:repeat(3,minmax(0,1fr));gap:6px}
#panel-random .intereses button{min-height:46px;font-size:.72rem}
#panel-random .intereses button.int-todos{grid-column:1/-1;min-height:44px;flex-direction:row;gap:6px;background:#20201e;color:#fff}
.cat-ico svg{width:18px;height:18px;display:block}
.btn-sugerir .sug-ico svg{width:16px;height:16px}
/* Chollos: categorías en fila deslizable, productos al primer pantallazo */
#panel-chollos .intereses-chollos{border:0;background:transparent;padding:2px 0;margin:0 0 6px}
#panel-chollos .intereses{display:flex;overflow-x:auto;gap:6px;padding:2px 2px 8px;scrollbar-width:none;-webkit-overflow-scrolling:touch}
#panel-chollos .intereses::-webkit-scrollbar{display:none}
#panel-chollos .intereses button{flex:0 0 auto;min-height:44px;padding:6px 12px;border-radius:999px;flex-direction:row;gap:6px;font-size:.76rem;background:#fff;border:1px solid #ddd9d0}
#panel-chollos .intereses button.on{background:#20201e;color:#fff;outline:none}
#panel-chollos .fcuenta{display:none}
.controles{display:flex;gap:8px;margin:8px 0 4px}
.controles label{flex:1;display:flex;flex-direction:column;gap:3px;font-size:.68rem;font-weight:750;letter-spacing:.05em;text-transform:uppercase;color:#73716b}
.controles select{min-height:44px;border:1px solid #ddd9d0;border-radius:11px;background:#fff;padding:0 10px;font:inherit;font-size:.85rem;color:#20201e;text-transform:none;letter-spacing:0}
/* Tarjetas Chollos compactas horizontales: 3-4 por pantalla */
.grid{gap:9px}
.card{flex-direction:row;gap:11px;padding:10px;border-radius:14px}
.card .foto{width:96px;flex:0 0 96px;aspect-ratio:1;margin:0;border-radius:10px}
.card-info{flex:1;min-width:0;display:flex;flex-direction:column}
.card h3{font-size:.88rem;min-height:0}
.card .precio{font-size:1.08rem}
.card a.ver{min-height:40px;padding:7px 12px;font-size:.82rem;margin-top:auto}
@media(min-width:600px){.grid{grid-template-columns:repeat(2,minmax(0,1fr))}}
@media(min-width:900px){.grid{grid-template-columns:repeat(3,minmax(0,1fr))}}
/* Chips de variante en Buscar */
.var-chips{display:flex;flex-wrap:wrap;gap:4px;margin-top:4px}
.var-chip.variante{background:#eef2f7;color:#334155}
.auto-badge.menor{background:#fef3c7;color:#92400e}
.compara-aviso{display:block;color:#92400e;font-size:.72rem;font-weight:650;margin-top:3px}
/* Aviso desliza: abajo, no sobre la foto */
.rdesliza-aviso{inset:auto;left:50%;bottom:10px;transform:translateX(-50%)}
.rdesliza-aviso span{font-size:.85rem;padding:8px 16px}
/* Acciones sugerencia */
.racciones{display:flex;flex-direction:column;gap:8px}
.r-acciones2{display:grid;grid-template-columns:1fr 1fr 1fr;gap:8px}
.r-acciones2 button{min-height:44px;border:1px solid #ddd9d0;background:#fff;border-radius:11px;font:inherit;font-size:.8rem;font-weight:700;color:#20201e;cursor:pointer}
.r-acciones2 button.guardado{background:#fef2f2;border-color:#e8a0a0;color:#b91c1c}
.favs{margin:8px 0;padding:10px;border:1px solid #e5e5e0;border-radius:12px;background:#fff}
.favs a{display:flex;justify-content:space-between;gap:8px;padding:8px 0;color:#20201e;text-decoration:none;border-bottom:1px solid #f0eee9;font-size:.85rem}
.favs button{min-height:36px;border:0;background:none;color:#b91c1c;font:inherit;cursor:pointer}

/* Ronda 3: layout móvil sin aplastar */
.fs-cab{flex-direction:column;gap:7px}
.fs-fila1{display:flex;align-items:center;justify-content:space-between;gap:10px;width:100%}
.fs-fila1 .rcuenta{padding:0}
#btn-favs{min-height:44px;border:1px solid #ddd9d0;background:#fff;border-radius:11px;font:inherit;font-weight:700;cursor:pointer;padding:0 12px;white-space:nowrap}
.fs-edit{flex-wrap:wrap}
.fs-edit select{flex:1 1 140px;min-width:140px;width:auto}
.r-badges{display:flex;flex-wrap:wrap;gap:6px;align-items:center}
.r-badges .badge-cupon{position:static}
.rfoto .badge-cupon{position:static}
.ref-tienda{color:#8a8781;font-size:.78rem;font-weight:600}
.cupon-nota{display:block;color:#6f6c66;font-size:.74rem;margin-top:4px}
.auto-fila{flex-direction:column;align-items:stretch;gap:8px}
.auto-top{display:flex;gap:12px;align-items:flex-start}
.auto-bottom{display:flex;align-items:center;justify-content:space-between;gap:10px}
.auto-bottom .auto-precio{text-align:right;margin-left:auto}
.auto-bottom .compara-aviso{display:inline;margin-left:6px}
#panel-random .intereses{grid-template-columns:repeat(2,minmax(0,1fr));gap:6px}
#panel-random .intereses button{min-height:44px;flex-direction:row;gap:7px;padding:6px 8px;font-size:.78rem}
#panel-chollos .intereses{flex-wrap:nowrap}
.controles{display:grid;grid-template-columns:1.25fr 1fr .9fr;gap:8px}
.controles label{min-width:0}
.controles select{width:100%;min-width:0}
input[type="search"]::-webkit-search-cancel-button{display:none}
.dd-ico{display:inline-flex;align-items:center}
a.ver{white-space:nowrap}
.card a.ver{font-size:.8rem;padding:7px 10px}
.auto-bottom .compara-aviso{display:block}
.compara-aviso{display:block;margin-top:2px}

/* Guardados: drawer superpuesto, no comprime la sugerencia */
.favs-fondo{position:fixed;inset:0;z-index:60;background:rgba(32,32,30,.45);display:flex;align-items:flex-end;justify-content:center}
.favs-fondo[hidden]{display:none!important}
.favs{margin:0;width:100%;max-width:560px;max-height:82dvh;overflow-y:auto;-webkit-overflow-scrolling:touch;border:0;border-radius:18px 18px 0 0;padding:14px 16px calc(16px + env(safe-area-inset-bottom));background:#fff;box-shadow:0 -12px 36px rgba(32,32,30,.25)}
@media(min-width:600px){.favs-fondo{align-items:center;padding:20px}.favs{border-radius:18px}}
.favs-cab{display:flex;align-items:center;justify-content:space-between;gap:10px;margin-bottom:6px}
.favs-cerrar{min-width:44px;min-height:44px;border:1px solid #ddd9d0;background:#fff;border-radius:11px;font:inherit;font-size:1rem;cursor:pointer}
.fav-fila{display:grid;grid-template-columns:minmax(0,1fr) auto;gap:10px;padding:10px 0;border-bottom:1px solid #f0eee9}
.fav-nombre{display:-webkit-box;-webkit-line-clamp:2;-webkit-box-orient:vertical;overflow:hidden;font-size:.88rem;font-weight:650;line-height:1.35;color:#20201e}
.fav-meta{color:#73716b;font-size:.78rem;margin-top:3px}
.fav-no-disp{color:#92400e;font-size:.74rem;font-weight:650;margin-top:3px}
.fav-acciones{display:flex;flex-direction:column;align-items:flex-end;justify-content:center;gap:4px}
.fav-ver{min-height:40px;display:inline-flex;align-items:center;padding:6px 12px;border-radius:10px;background:#20201e;color:#fff;text-decoration:none;font-size:.82rem;font-weight:750;white-space:nowrap}
.fav-quitar{min-height:36px;border:0;background:none;color:#b91c1c;font:inherit;font-size:.8rem;cursor:pointer;padding:4px 6px}
body.favs-abierto{overflow:hidden}

/* Ronda 4.1: Guardados con foto y #rand sin scroll */
.favs{padding-bottom:calc(1.25rem + env(safe-area-inset-bottom))}
.fav-fila{grid-template-columns:64px minmax(0,1fr) auto;align-items:center}
.fav-foto{width:64px;height:64px;border-radius:12px;background:#f6f4ef;display:flex;align-items:center;justify-content:center;overflow:hidden}
.fav-foto img{width:100%;height:100%;object-fit:contain;display:block}
.fav-foto.sin-foto{background:#f1efe9;color:#a8a49b}
.fav-ph{font-size:1.4rem;opacity:.55}
.favs a.fav-ver{color:#fff;min-height:44px}
.fav-quitar{min-height:44px}
.paso-cab{display:flex;align-items:center;justify-content:space-between;gap:10px;margin:10px 2px 3px}
.paso-cab .paso-tit{margin:0}
#todos-random button{display:inline-flex;align-items:center;gap:6px;min-height:40px;padding:6px 14px;border-radius:999px;border:1px solid #ddd9d0;background:#fff;font:inherit;font-size:.78rem;font-weight:750;color:#45423d;cursor:pointer}
#todos-random button.on{background:#20201e;color:#fff;border-color:#20201e}
#todos-random .cat-ico svg{width:15px;height:15px;display:block}
.random{padding:12px 14px 14px}
.paso1{gap:5px}
.paso-tit{margin:9px 2px 2px}
.rango{padding:2px 12px 0}
#panel-random .intereses{gap:5px}
#panel-random .intereses button{min-height:42px}
.sugerir-sticky{position:sticky;bottom:0;background:#fff;border-top:1px solid #eeece6;margin:8px -14px -14px;padding:6px 14px calc(.75rem + env(safe-area-inset-bottom))}
.sugerir-sticky .rdisp{margin:2px 0 6px}
.sugerir-sticky .btn-sugerir{margin-top:0;width:100%;min-height:52px}
/* Ronda 6: chevron completo a 360px e imagen de sugerencia mayor */
.fs-edit{flex-wrap:nowrap}
.fs-edit select{flex:1 1 auto;min-width:0;padding-right:28px;background-position:right 10px center;text-overflow:ellipsis}
@media(max-width:390px){.fs-edit select{font-size:.86rem;padding-left:10px;padding-right:24px;background-position:right 8px center}}
.fs .rfoto{height:260px}
@media(max-width:899px){body.paso2 .fs{padding:8px 10px}body.paso2 .fs .rres{padding:6px}body.paso2 .rcard{gap:5px}body.paso2 .rtop{gap:4px}body.paso2 .fs .rfoto{flex:1 1 auto;min-height:170px}body.paso2 .racciones{gap:6px}body.paso2 .r-acciones2 button{min-height:40px}body.paso2 .fs a.ver{min-height:42px}}
/* Ronda 7: tarjeta sugerencia en flujo, sin solapes; Guardados Ver horizontal */
.fs .rslide{flex:0 0 auto;min-height:100%;height:auto}
body.paso2 .rslide{height:auto;min-height:100%}
body.paso2 .rcard{height:auto;flex:none;gap:9px}
body.paso2 .rtop{flex:none;min-height:0;gap:7px;display:flex;flex-direction:column}
body.paso2 .fs .rfoto{flex:none;height:min(240px,36dvh);min-height:150px}
body.paso2 .rinfo,body.paso2 .cupon-card,body.paso2 .racciones,body.paso2 .r-badges{flex-shrink:0}
body.paso2 .fs .hist{white-space:normal;overflow:visible;text-overflow:clip;overflow-wrap:break-word;line-height:1.4}
body.paso2 .racciones{gap:8px}
body.paso2 .fs a.ver{flex-shrink:0}
.fav-acciones{width:auto;flex-shrink:0;align-items:center;justify-content:center;gap:6px}
.favs a.fav-ver{display:inline-flex;align-items:center;justify-content:center;flex-shrink:0;white-space:nowrap;min-width:76px;height:36px;min-height:36px;padding:0 14px;border-radius:10px;font-size:13px;font-weight:650;border-bottom:0}
.fav-quitar{align-self:center;text-align:center;min-height:40px;padding:4px 10px}
/* Ajuste fino sugerencias: todo de un vistazo en móvil, sin scroll
   de página ni tarjeta cortada. La foto es la única pieza flexible
   y absorbe el alto que sobre o falte; cabecera, Guardados,
   selectores, precio, CTA y acciones quedan siempre visibles.
   Sin alto mínimo de foto: eso era lo que empujaba la tarjeta
   fuera de la pantalla tras la ronda 7. */
@media(max-width:899px){
body.paso2 header{padding:3px 16px 2px}
body.paso2 .bar{min-height:32px}
body.paso2 main{padding:5px 10px calc(6px + env(safe-area-inset-bottom))}
body.paso2 .pestanas{margin:0 0 6px}
body.paso2 .pestana{min-height:38px;padding:5px}
body.paso2 .fs{padding:8px 10px}
body.paso2 .fs-cab{gap:5px;margin:0 0 6px}
body.paso2 .fs-fila1{min-height:38px}
body.paso2 #btn-favs{min-height:38px;padding:0 11px;font-size:.86rem}
body.paso2 .fs-edit select{min-height:42px;padding:7px 26px 7px 11px;font-size:.9rem}
body.paso2 .fs .rres{padding:6px;gap:12px}
body.paso2 .rdesliza{margin:6px 2px 0}
.fs .rslide{flex:0 0 100%;height:100%;min-height:0}
body.paso2 .rslide{height:100%;min-height:0;gap:6px}
body.paso2 .r-badges{flex:none;gap:5px}
body.paso2 .r-chollo{padding:4px 10px;font-size:.78rem}
body.paso2 .rcard{flex:1;min-height:0;height:auto;gap:6px}
body.paso2 .rtop{flex:1;min-height:0;gap:5px;display:flex;flex-direction:column}
body.paso2 .fs .rfoto{flex:1 1 auto;min-height:0;height:auto}
body.paso2 .rinfo{flex:none;gap:1px}
body.paso2 .fs .rinfo h3{font-size:.96rem;line-height:1.25;-webkit-line-clamp:2;margin:0}
body.paso2 .rinfo .tienda{font-size:.8rem;line-height:1.3}
body.paso2 .rinfo .fecha-oferta{font-size:.74rem;line-height:1.3}
body.paso2 .fs .rinfo .precio{font-size:1.38rem;line-height:1.15}
body.paso2 .fs .precio-antes{font-size:.94rem}
body.paso2 .fs .hist{font-size:.74rem;line-height:1.3;white-space:nowrap;overflow:hidden;text-overflow:ellipsis}
body.paso2 .r-ahorro{padding:5px 8px;gap:5px;font-size:.78rem}
body.paso2 .cupon-card{flex:none;gap:2px;padding:3px 3px 3px 8px}
body.paso2 .cupon-nota{font-size:.7rem;margin-top:2px;line-height:1.3}
body.paso2 .racciones{flex:none;gap:6px}
body.paso2 .fs a.ver{min-height:42px;padding:6px 14px}
body.paso2 .r-acciones2{gap:6px}
body.paso2 .r-acciones2 button{min-height:38px;font-size:.78rem;padding:4px 2px}
}
@media(max-width:899px) and (max-height:700px){
body.paso2 .fs .rinfo h3{font-size:.92rem}
body.paso2 .fs .rinfo .precio{font-size:1.28rem}
body.paso2 .rinfo .fecha-oferta{display:none}
}
</style></head><body>
<header><div class="bar"><div class="lang"><button id="btn-eu" onclick="ponLang('eu')" aria-label="Euskera">EUS</button><span>|</span><button id="btn-es" onclick="ponLang('es')" aria-label="Español">ES</button></div><div class="logo"><div class="mark">m</div><div class="logo-texto"><h1>merke<span>merke</span></h1><p class="sub" id="sub"></p></div></div><div class="espacio"></div></div>
</header>
<main>
<nav class="pestanas" role="tablist" aria-label="Secciones">
<button type="button" class="pestana on" id="tab-random" role="tab" aria-selected="true" aria-controls="panel-random" onclick="ponPestana('random')"></button>
<button type="button" class="pestana" id="tab-chollos" role="tab" aria-selected="false" aria-controls="panel-chollos" onclick="ponPestana('chollos')"></button>
<button type="button" class="pestana" id="tab-buscar" role="tab" aria-selected="false" aria-controls="panel-buscar" onclick="ponPestana('buscar')"></button>
</nav>
<section class="random" id="panel-random" role="tabpanel" aria-labelledby="tab-random">
<div class="paso1" id="paso1">
<p class="paso-tit"><b>1</b> · <span id="paso-precio"></span></p>
<div class="rango"><div class="barra"><input type="range" id="rango" min="0" max="4" step="1" value="1" aria-label="Presupuesto"><div id="hitos"></div></div></div>
<div class="paso-cab"><p class="paso-tit"><b>2</b> · <span id="paso-cats"></span></p><span id="todos-random"></span></div>
<div class="intereses" id="intereses" role="group" aria-label="Categorías"></div>
<div class="sugerir-sticky"><p class="rdisp" id="rdisp"></p><button type="button" class="btn-sugerir" id="btn-sugerir" onclick="sugerirRegalos()"></button></div>
</div>
</section>
<section class="fs" id="fs" hidden>
<div class="fs-cab"><div class="fs-fila1"><span class="rcuenta" id="rcuenta"></span><button type="button" id="btn-favs" aria-haspopup="dialog" aria-expanded="false" onclick="alternaFavs()"></button></div><div class="fs-edit"><select id="fs-precio" onchange="editaPrecioSugerencias(this)"></select><select id="fs-cat" onchange="editaCategoriaSugerencias(this)"></select></div><p class="fs-meta" id="fs-meta"></p></div><div class="favs-fondo" id="favs-fondo" hidden onclick="if(event.target===this)cierraFavs()"><div class="favs" id="favs" role="dialog" aria-modal="true" aria-labelledby="favs-tit"></div></div>
<div class="rres-wrap"><div class="rres" id="rres" aria-live="polite"></div><div class="rdesliza-aviso" id="r-desliza-aviso" aria-hidden="true" hidden><span id="r-desliza-aviso-txt"></span></div></div>
<div class="rdesliza"><div class="rprogreso" aria-hidden="true"><i id="r-progreso"></i></div></div>
</section>
<section id="panel-chollos" role="tabpanel" aria-labelledby="tab-chollos" hidden>
<div class="intereses intereses-chollos" id="intereses-chollos" role="group" aria-label="Intereses"></div><div class="controles"><label><span id="ch-orden-tit"></span><select id="ch-orden" onchange="ponOrdenChollos(this.value)"><option value="recientes"></option><option value="menor"></option><option value="descuento"></option></select></label><label><span id="ch-precio-tit"></span><select id="ch-precio" onchange="ponPrecioChollos(this.value)"><option value="0"></option><option value="20">20 €</option><option value="50">50 €</option><option value="100">100 €</option><option value="200">200 €</option></select></label><label><span id="ch-tienda-tit"></span><select id="ch-tienda" onchange="ponTiendaChollos(this.value)"></select></label></div>
<div class="cab"><h2 id="tit-ofertas"></h2><span class="cuenta" id="cuenta"></span></div>
<div class="grid" id="grid"></div>
</section>
<section id="panel-buscar" role="tabpanel" aria-labelledby="tab-buscar" hidden>
<div class="buscar-wrap"><form class="buscar-caja" onsubmit="return buscaAuto(event)"><span class="buscar-ico" aria-hidden="true"><svg viewBox="0 0 24 24" width="18" height="18" fill="none" stroke="currentColor" stroke-width="2" stroke-linecap="round"><circle cx="11" cy="11" r="7"/><path d="M20 20l-3.5-3.5"/></svg></span><input id="buscar-input" type="search" role="combobox" aria-expanded="false" aria-controls="buscar-dropdown" aria-autocomplete="list" autocomplete="off" enterkeyhint="search" oninput="escribeBuscar()" onfocus="abreDropdown()" onkeydown="teclaDropdown(event)"><button type="button" id="buscar-limpiar" aria-label="Limpiar" hidden onclick="limpiaBuscar()">✕</button></form>
<div class="buscar-dropdown" id="buscar-dropdown" role="listbox" hidden></div></div>
<div class="controles"><label><span id="b-orden-tit"></span><select id="b-orden" onchange="ponOrdenBuscar(this.value)"><option value="relevancia"></option><option value="menor"></option><option value="mayor"></option></select></label><label><span id="b-precio-tit"></span><select id="b-precio" onchange="ponPrecioBuscar(this.value)"><option value="0"></option><option value="50">50 €</option><option value="100">100 €</option><option value="200">200 €</option><option value="500">500 €</option></select></label><label><span id="b-tienda-tit"></span><select id="b-tienda" onchange="ponTiendaBuscar(this.value)"></select></label></div><p class="buscar-nota" id="buscar-nota"></p>
<div id="buscar-resultados" aria-live="polite"></div>
</section>
</main>
<footer id="pie"></footer>
<script>
const TIENDAS_OK=['AliExpress','Amazon','PcComponentes','MediaMarkt','Zalando'];
/* Ropa solo de Zalando, nunca de AliExpress (ni de otra tienda):
   el generador ya la descarta; esto es el cinturón en cliente,
   también para resultados directos de Buscar. */
const ROPA_RE=/camiseta|camisa|pantalón|pantalon|vaqueros|chaqueta|abrigo|sudadera|jersey|vestido|falda|bikini|bañador|traje de baño|calcetines|ropa interior|pijama|leggings|bermudas|zapatillas|zapatos|botas|sandalias|gorra|sombrero|boina|bufanda|guantes|bolso|cartera|monedero|mochila|gafas de sol|cinturón|cinturon|corbata|\bropa\b/i;
const esRopa=o=>o.c==='Ropa'||(o.tg||[]).includes('int:ropa')||ROPA_RE.test(o.n||'');
/* Cinturón en cliente: ninguna oferta de más de una semana se
   muestra aunque un refresco se retrase. El borrado de verdad lo
   hace el generador sobre catalogo.json en cada refresco. */
const esReciente=o=>{const cruda=o.fh||o.f||'';const t=Date.parse(cruda.length<=10?cruda+'T23:59:59':cruda);return Number.isFinite(t)&&t>=Date.now()-7*864e5};
const ofertas=__OFERTAS__.filter(o=>TIENDAS_OK.includes(o.t)&&(!esRopa(o)||o.t==='Zalando')&&esReciente(o));
/* Cada producto del catálogo, asociado a su modelo normalizado. */
ofertas.forEach(o=>{if(!o.m)o.m=modeloNormalizado(o.n);if(!o.q)o.q=busquedasDe(o.n,o.m)});
/* Cupón solo si la API lo da para ese producto (cd/cdt/cmin/
   cdesde/chasta/cq) y sigue vigente al verlo: caducado o agotado,
   ni código ni precio rebajado. Nada de códigos fijos de campaña. */
function cuponDe(o){const codigo=o.cd||o.codigo||o.cupon||'';const dto=+(o.cdt??o.codigoDto??o.cuponDto??0);const minimo=+(o.cmin||0);
if(!codigo||!(dto>0)||dto>=o.p||(minimo&&dto>=minimo))return null;
if(o.cq!=null&&!(o.cq>0))return null;
const ahora=Date.now();
if(o.cdesde&&ahora<o.cdesde)return null;
if(o.chasta&&ahora>o.chasta)return null;
return{codigo,dto,minimo,aplica:o.p>=minimo}}
let lang=localStorage.getItem('lang_merkemerke')||'es';
const T={
es:{sub:'ideas de regalo al mejor precio',cupon:(dto,min)=>'Cupón AliExpress: <span class="dto">−'+dto+' €</span> desde '+min+' €',final:'Con cupón:',antes:'Antes',ahorras:x=>'ahorras '+x,conCupon:'Con cupón',estimado:'código vigente para este producto',falta:(falta,dto)=>'Añade '+falta+' y usa el cupón de −'+dto,titOfertas:'Chollos de hoy',chollosTit:'Chollos',buscarTit:'Buscar',buscarPh:'iPhone 16, LEGO, auricular…',buscarNota:'Resultados ordenados por precio. El precio final, con envío, es el de cada tienda.',buscarAutoTit:'Resultados',buscarMejor:'Mejor precio',menorListado:'Menor precio listado',comparaVar:'Compara versión/capacidad antes de comprar',ordenTit:'Orden',precioMaxTit:'Precio máximo',tiendaTit:'Tienda',todasTiendas:'Todas',refTienda:'Ref. tienda',cuponAplicado:'Precio ya con el cupón aplicado; úsalo al pagar.',cuponAdicional:'Descuento adicional al pagar con el código.',sinLimite:'Sin límite',ordRelevancia:'Relevancia',ordMenor:'Menor precio',ordMayor:'Mayor precio',ordRecientes:'Recientes',ordDescuento:'Mayor descuento',notaRelevancia:'Resultados por coincidencia de modelo. El precio final, con envío, es el de cada tienda.',notaMenor:'Resultados ordenados por menor precio. El precio final, con envío, es el de cada tienda.',notaMayor:'Resultados ordenados por mayor precio. El precio final, con envío, es el de cada tienda.',descartar:'Descartar',guardar:'Guardar',guardado:'Guardado',compartir:'Compartir',guardados:'Guardados',quitar:'Quitar',verCorto:'Ver ›',cerrar:'Cerrar',noDisponible:'Puede que ya no esté en el catálogo',sinGuardados:'Aún no has guardado ningún regalo.',enlaceCopiado:'Enlace copiado',buscarEnvioGratis:'envío gratis',buscarEnvio:x=>'envío '+x,buscarEnvioNo:'envío sin indicar',buscarTotal:'total',buscarRes:n=>n+(n===1?' resultado':' resultados'),buscarVacio:'Sin resultados para ese producto',buscarVacioSub:'Prueba con otro nombre o elige una variante.',buscarCargando:'Buscando',buscarVariantes:'Variantes',buscarSugTit:'Sugerencias',buscarDesde:p=>'desde '+p,varianteDistinta:v=>'Variante distinta: '+v,sinExacta:'Sin coincidencia exacta; esto es lo más parecido, etiquetado como variante distinta.',accesorio:'Accesorio',soloAccesorios:'No encontramos el producto principal; estos son accesorios para él.',codigoAli:(c,dto)=>'Código −'+dto+': '+c,buscarEnTienda:(q,t)=>'Buscar «'+q+'» en '+t,diaBadge:'REGALO DEL DÍA',franjas:{'0-20':'hasta 20 €','20-50':'20–50 €','50-100':'50–100 €','100-200':'100–200 €','200+':'200+ €'},randomTit:'No sé qué regalar',pasoPrecio:'Presupuesto',pasoCats:'Categoría',sugerir:'Sugerir regalos',deslizaCorto:'Desliza ↓',fsMeta:'Sugerencias según tu precio y categoría. El descuento se calcula frente al precio anterior publicado; el precio final es el de la tienda.',ahorroOrigen:'Descuento frente al precio anterior publicado para este producto.',chollo:'Chollo comprobado',buenPrecio:'Buen precio',todos:'Todos',sorprendeme:'¡Sorpréndeme!',otro:'Otro regalo',otroSub:'Pulsa para ver el siguiente',siguiente:'Siguiente',anterior:'Anterior',enPausa:'En pausa',pausa:'Pausar',seguir:'Seguir',manual:'Manual',suspense:'¿Qué será…?',rdisp:(n,min,max)=>n+' regalos '+(max?(min?('entre '+min+' y '+max+' €'):('hasta '+max+' €')):('desde '+min+' €'))+(n>40?' · te mostramos 40':''),sinRandom:'Ningún regalo hasta este precio. Sube el presupuesto.',randomVacio:'Tu regalo aparecerá aquí',sinEnBanda:(fr,cat)=>'No hay regalos '+(cat?('de '+cat+' '):'')+fr+' ahora mismo.',verTodosBanda:'Ver Todos en este precio',probarBanda:fr=>'Probar '+fr,sin:'Sin resultados.',verMas:n=>'Ver más ('+n+' restantes)',res:n=>n+' regalos',pie:'merkemerke · Precios orientativos; pueden variar o agotarse en la tienda.',ver:t=>'Ver en '+t,desde:min=>'en compras desde '+min+' €',copiar:'Copiar',copiado:'✓ Copiado',cuponBadge:'★ Cupón',badge:{minimo:'MÍNIMO VISTO',iguala:'IGUALA SU MÍNIMO',chollazo:'CHOLLAZO',casi:'CASI MÍNIMO',bajada:x=>'BAJADA −'+x+'%'},habitual:'Habitual',minimoVisto:'Mínimo visto',publicado:'Publicado',visto:'Visto',meses:['ene','feb','mar','abr','may','jun','jul','ago','sep','oct','nov','dic'],intereses:{deportista:'Deportista',friki:'Friki',motor:'Motor',musica:'Música',cocina:'Cocina',lectura:'Lectura',gaming:'Gaming',belleza:'Belleza',hogar:'Hogar',tech:'Tecnología',ropa:'Ropa'},cats:{Juguetes:'Juguetes',Belleza:'Belleza',Cocina:'Cocina',Hogar:'Hogar',Tech:'Tecnología',Motor:'Motor',Ropa:'Ropa',Deporte:'Deporte'}},
eu:{sub:'opari ideiak preziorik onenean',cupon:(dto,min)=>'AliExpress kupoia: <span class="dto">−'+dto+' €</span> '+min+' €-tik gora',final:'Kupoiarekin:',antes:'Aurretik',ahorras:x=>x+' aurrezten duzu',conCupon:'Kupoiarekin',estimado:'produktu honetarako indarrean dagoen kodea',falta:(falta,dto)=>'Gehitu '+falta+' eta erabili −'+dto+'-ko kupoia',titOfertas:'Gaurko eskaintzak',chollosTit:'Eskaintzak',buscarTit:'Bilatu',buscarPh:'iPhone 16, LEGO, entzungailu…',buscarNota:'Emaitzak prezioaren arabera ordenatuta. Azken prezioa, bidalketarekin, denda bakoitzekoa da.',buscarAutoTit:'Emaitzak',buscarMejor:'Preziorik onena',menorListado:'Zerrendako prezio txikiena',comparaVar:'Konparatu bertsioa/edukiera erosi aurretik',ordenTit:'Ordena',precioMaxTit:'Gehienezko prezioa',tiendaTit:'Denda',todasTiendas:'Guztiak',refTienda:'Dendaren erreferentzia',cuponAplicado:'Prezioa kupoia aplikatuta dago; erabili ordaintzean.',cuponAdicional:'Deskontu gehigarria kodearekin ordaintzean.',sinLimite:'Mugarik gabe',ordRelevancia:'Garrantzia',ordMenor:'Prezio txikiena',ordMayor:'Prezio handiena',ordRecientes:'Berrienak',ordDescuento:'Deskontu handiena',notaRelevancia:'Emaitzak modeloaren bat-etortzearen arabera. Azken prezioa, bidalketarekin, denda bakoitzekoa da.',notaMenor:'Emaitzak prezio txikienaren arabera ordenatuta. Azken prezioa, bidalketarekin, denda bakoitzekoa da.',notaMayor:'Emaitzak prezio handienaren arabera ordenatuta. Azken prezioa, bidalketarekin, denda bakoitzekoa da.',descartar:'Baztertu',guardar:'Gorde',guardado:'Gordeta',compartir:'Partekatu',guardados:'Gordetakoak',quitar:'Kendu',verCorto:'Ikusi ›',cerrar:'Itxi',noDisponible:'Baliteke katalogoan ez egotea',sinGuardados:'Oraindik ez duzu oparirik gorde.',enlaceCopiado:'Esteka kopiatuta',buscarEnvioGratis:'bidalketa doan',buscarEnvio:x=>'bidalketa '+x,buscarEnvioNo:'bidalketa adierazi gabe',buscarTotal:'guztira',buscarRes:n=>n+' emaitza',buscarVacio:'Ez dago emaitzarik produktu horretarako',buscarVacioSub:'Probatu beste izen batekin edo aukeratu aldaera bat.',buscarCargando:'Bilatzen',buscarVariantes:'Aldaerak',buscarSugTit:'Iradokizunak',buscarDesde:p=>p+'-tik aurrera',varianteDistinta:v=>'Beste aldaera: '+v,sinExacta:'Ez dago bat-etortze zehatzik; hau da antzekoena, beste aldaera gisa etiketatuta.',accesorio:'Osagarria',soloAccesorios:'Ez dugu produktu nagusia aurkitu; hauek harentzako osagarriak dira.',codigoAli:(c,dto)=>'Kodea −'+dto+': '+c,buscarEnTienda:(q,t)=>'Bilatu «'+q+'» '+t+'(e)n',diaBadge:'EGUNEKO OPARIA',franjas:{'0-20':'20 € arte','20-50':'20–50 €','50-100':'50–100 €','100-200':'100–200 €','200+':'200+ €'},randomTit:'Ez dakit zer oparitu',pasoPrecio:'Aurrekontua',pasoCats:'Kategoria',sugerir:'Opariak iradoki',deslizaCorto:'Irristatu ↓',fsMeta:'Zure prezioaren eta kategoriaren araberako iradokizunak. Deskontua argitaratutako aurreko prezioarekin kalkulatzen da; azken prezioa dendakoa da.',ahorroOrigen:'Produktu honetarako argitaratutako aurreko prezioarekiko deskontua.',chollo:'Egiaztatutako eskaintza',buenPrecio:'Prezio ona',todos:'Guztiak',sorprendeme:'Harritu nazazu!',otro:'Beste opari bat',otroSub:'Sakatu hurrengoa ikusteko',siguiente:'Hurrengoa',anterior:'Aurrekoa',enPausa:'Pausatuta',pausa:'Pausatu',seguir:'Jarraitu',manual:'Eskuz',suspense:'Zer izango da…?',rdisp:(n,min,max)=>n+' opari '+(max?(min?(min+' eta '+max+' € artean'):(max+' € arte')):(min+' €-tik gora'))+(n>40?' · 40 erakusten dizkizugu':''),sinRandom:'Oparirik ez prezio honetara arte. Igo aurrekontua.',randomVacio:'Zure oparia hemen agertuko da',sinEnBanda:(fr,cat)=>'Ez dago '+(cat?cat+' kategoriako ':'')+'oparirik '+fr+' orain.',verTodosBanda:'Ikusi Guztiak prezio honetan',probarBanda:fr=>'Probatu '+fr,sin:'Emaitzarik ez.',verMas:n=>'Ikusi gehiago ('+n+' geratzen dira)',res:n=>n+' opari',pie:'merkemerke · Prezioak orientagarriak dira; dendan aldatu edo agortu daitezke.',ver:t=>'Ikusi '+t+'-n',desde:min=>min+' €-tik gorako erosketetan',copiar:'Kopiatu',copiado:'✓ Kopiatuta',cuponBadge:'★ Kupoia',badge:{minimo:'IKUSITAKO MINIMOA',iguala:'MINIMOA BERDINTZEN DU',chollazo:'ESKAINTZA HANDIA',casi:'IA MINIMOA',bajada:x=>'JAITSIERA −'+x+'%'},habitual:'Ohikoa',minimoVisto:'Ikusitako minimoa',publicado:'Argitaratua',visto:'Ikusia',meses:['urt','ots','mar','api','mai','eka','uzt','abu','ira','urr','aza','abe'],intereses:{deportista:'Kirolaria',friki:'Friki',motor:'Motorra',musika:'Musika',cocina:'Sukaldea',lectura:'Irakurketa',gaming:'Gaming',belleza:'Edertasuna',hogar:'Etxea',tech:'Teknologia',ropa:'Arropa'},cats:{Juguetes:'Jostailuak',Belleza:'Edertasuna',Cocina:'Sukaldea',Hogar:'Etxea',Tech:'Teknologia',Motor:'Motorra',Ropa:'Arropa',Deporte:'Kirola'}}
};

const svgIco=p=>'<svg viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="1.8" stroke-linecap="round" stroke-linejoin="round" aria-hidden="true">'+p+'</svg>';
const ICONOS={todos:svgIco('<path d="M12 3l1.8 5.2L19 10l-5.2 1.8L12 17l-1.8-5.2L5 10l5.2-1.8z"/>'),deportista:svgIco('<circle cx="14" cy="4.5" r="1.8"/><path d="M13 8l-3 3 2 3-1 6M10 11l-3 2M12 14l3 2 1 5M13 8l3 2 3 1"/>'),friki:svgIco('<path d="M12 3c3 2 5 6 5 10l3 4-5-1a8 8 0 0 1-6 0l-5 1 3-4c0-4 2-8 5-10z"/><circle cx="12" cy="10" r="2.2"/><path d="M10 17c0 2 1 3 2 4 1-1 2-2 2-4"/>'),motor:svgIco('<path d="M4 16l1.5-6A2 2 0 0 1 7.4 8.5h9.2A2 2 0 0 1 18.5 10L20 16M4 16h16M4 16v3M20 16v3"/><circle cx="7.5" cy="16" r="1.6"/><circle cx="16.5" cy="16" r="1.6"/>'),musica:svgIco('<path d="M9 18V6l10-2v11"/><circle cx="6.5" cy="18" r="2.5"/><circle cx="16.5" cy="15" r="2.5"/>'),cocina:svgIco('<path d="M7 13.5A4.5 4.5 0 1 1 8.6 4.6a5 5 0 0 1 6.8 0A4.5 4.5 0 1 1 17 13.5V18H7zM7 21h10"/>'),lectura:svgIco('<path d="M4 5a2 2 0 0 1 2-2h13v16H6a2 2 0 0 0-2 2zM4 19a2 2 0 0 1 2-2h13"/>'),gaming:svgIco('<path d="M7 8h10a5 5 0 0 1 5 5c0 2-1.6 3.5-3.4 3.5-1 0-1.9-.5-2.6-1.5H8c-.7 1-1.6 1.5-2.6 1.5C3.6 16.5 2 15 2 13a5 5 0 0 1 5-5zM7.5 11v4M5.5 13h4"/><circle cx="16.5" cy="11.5" r=".6" fill="currentColor"/><circle cx="18.5" cy="13.5" r=".6" fill="currentColor"/>'),belleza:svgIco('<path d="M10 3h4M11 3v4h2V3M9 7h6l1 3v10a1 1 0 0 1-1 1H9a1 1 0 0 1-1-1V10zM8 14h8"/>'),hogar:svgIco('<path d="M4 11l8-7 8 7M6 9.5V20h12V9.5M10 20v-6h4v6"/>'),tech:svgIco('<rect x="7" y="3" width="10" height="18" rx="2"/><path d="M11 18h2"/>'),ropa:svgIco('<path d="M9 4L4 7l2 3 2-1v11h8V9l2 1 2-3-5-3a3 3 0 0 1-6 0z"/>'),regalo:svgIco('<rect x="4" y="10" width="16" height="4"/><path d="M6 14v7h12v-7M12 10v11M12 10a3 3 0 1 1 3-3c0 2-3 3-3 3zM12 10a3 3 0 1 0-3-3c0 2 3 3 3 3z"/>')};
const interesesLista=["deportista","friki","motor","musica","cocina","lectura","gaming","belleza","hogar","tech","ropa"];
const interesesSel=new Set();
function pintaIntereses(){
['intereses','intereses-chollos'].forEach(id=>{
const c=document.getElementById(id);if(!c)return;c.innerHTML='';
/* «Todos» visible y activo por defecto: sin tag elegido, manda él */
const bt=document.createElement('button');
bt.innerHTML='<span class="cat-ico">'+ICONOS.todos+'</span><span>'+T[lang].todos+'</span>';
bt.setAttribute('aria-pressed',!interesesSel.size);
bt.className='int-todos'+(!interesesSel.size?' on':'');
bt.onclick=()=>{interesesSel.clear();pintaIntereses();pinta(true);pintaPresupuesto();precargaDia()};
if(id==='intereses'){const dest=document.getElementById('todos-random');dest.innerHTML='';dest.appendChild(bt)}else c.appendChild(bt);
interesesLista.filter(i=>ofertas.some(o=>(o.tg||[]).includes('int:'+i))).forEach(i=>{
const b=document.createElement('button');
b.innerHTML='<span class="cat-ico">'+(ICONOS[i]||ICONOS.regalo)+'</span><span>'+(T[lang].intereses[i]||i)+'</span>';
b.setAttribute('aria-pressed',interesesSel.has(i));
b.className='int-'+i+(interesesSel.has(i)?' on':'');
/* Solo una categoría seleccionable, en Regalos y en Chollos:
   elegir otra sustituye a la anterior; tocar la misma vuelve a «Todos». */
b.onclick=()=>{const ya=interesesSel.has(i);interesesSel.clear();if(!ya)interesesSel.add(i);pintaIntereses();pinta(true);pintaPresupuesto();precargaDia()};
c.appendChild(b)});
const n=document.createElement('span');n.className='fcuenta';c.appendChild(n)})}
const fmt=n=>n.toLocaleString(lang==='eu'?'eu-ES':'es-ES',{style:'currency',currency:'EUR'});
const urlSegura=u=>/^https?:\/\//i.test(String(u||''))?String(u):'#';
const esc=s=>String(s??'').replace(/[&<>"']/g,m=>({'&':'&amp;','<':'&lt;','>':'&gt;','"':'&quot;',"'":'&#39;'}[m]));
function claseTienda(t){return t==='Amazon'?'ver-amazon':t==='AliExpress'?'ver-aliexpress':t==='PcComponentes'?'ver-pccomponentes':t==='MediaMarkt'?'ver-mediamarkt':t==='Zalando'?'ver-zalando':''}
function badgeHtml(o){if(!o.b)return'';const txt=o.b==='bajada'?T[lang].badge.bajada(o.bd||0):T[lang].badge[o.b];return `<span class="badge ${o.b}">${esc(txt)}</span>`}
function fechaCorta(iso){if(!iso)return'';const[a,m,d]=iso.split('-');return (+d)+' '+T[lang].meses[+m-1]}
/* Fecha de la oferta en Chollos y sugerencias, estilo «hace X»:
   «Publicado hace 2 días» en las de la fuente habitual (fh); en
   AliExpress API no hay fecha de publicación, así que «Visto» con
   el día de recogida (f), sin inventar la hora. */
function haceTxt(iso){const conHora=iso.length>10&&iso.slice(11,16)!=='00:00';const eu=lang==='eu';if(!conHora){const hoy=new Date();hoy.setHours(0,0,0,0);const dia=new Date(iso.slice(0,10)+'T00:00:00');const dias=Math.round((hoy-dia)/864e5);if(dias<=0)return eu?'gaur':'hoy';if(dias===1)return eu?'orain dela egun 1':'hace 1 día';return eu?'orain dela '+dias+' egun':'hace '+dias+' días'}const min=Math.max(0,Math.floor((Date.now()-new Date(iso))/6e4));if(min<1)return eu?'oraintxe':'ahora mismo';if(min<60)return eu?'orain dela '+min+(min===1?' minutu':' minutu'):'hace '+min+(min===1?' minuto':' minutos');const h=Math.floor(min/60);if(h<24)return eu?'orain dela '+h+(h===1?' ordu':' ordu'):'hace '+h+(h===1?' hora':' horas');const d=Math.floor(h/24);return eu?'orain dela '+d+(d===1?' egun':' egun'):'hace '+d+(d===1?' día':' días')}
function fechaOfertaHtml(o){const iso=o.fh||o.f;if(!iso)return'';const txt=(o.pr?T[lang].publicado:T[lang].visto)+' '+haceTxt(iso);return '<div class="fecha-oferta">'+esc(txt)+'</div>'}
/* Rebaja visible: frente al anterior, contando el cupón si aplica,
   para que banner, precio tachado y ahorro digan lo mismo. */
const precioEfectivo=o=>{const c=cuponDe(o);return c&&c.aplica?Math.max(o.p-c.dto,0):o.p};
function rebajaVisible(o){if(!o.pa)return null;const final=precioEfectivo(o);
return{dto:Math.round((1-final/o.pa)*100),ahorro:o.pa-final}}
function histHtml(o){const partes=[];const rv=o.h?rebajaVisible(o):null;if(rv)partes.push(T[lang].antes+' '+fmt(o.pa)+' · −'+rv.dto+'% · '+T[lang].ahorras(fmt(rv.ahorro)));if(o.h)partes.push(T[lang].habitual+' '+fmt(o.h)+(o.d>0?' · −'+o.d+'%':''));if(typeof o.mn==='number'&&o.mn>0)partes.push(T[lang].minimoVisto+': '+fmt(o.mn)+(o.mf?' · '+fechaCorta(o.mf):''));return partes.length?`<div class="hist">${esc(partes.join(' · '))}</div>`:''}
function cuponHtml(o){const c=cuponDe(o);if(!c)return'';
const titulo=c.aplica?T[lang].cuponAplicado:T[lang].falta(fmt(c.minimo-o.p),fmt(c.dto));
return `<div class="cupon-card${c.aplica?'':' falta'}" title="${esc(titulo)}"><div class="cupon-fila"><span class="dto">−${fmt(c.dto)}</span><span class="codigo">${esc(c.codigo)}</span><button class="copiar" aria-label="${esc(T[lang].copiar+' '+c.codigo)}" onclick="copiar(this,'${esc(c.codigo)}')">${T[lang].copiar}</button></div><span class="cupon-nota">${esc(titulo)}</span></div>`}
/* Precio de la tarjeta: con cupón aplicable, el precio tachado y al
   lado el precio bueno en verde; sin cupón, el precio normal. */
function precioHtml(o){const final=precioEfectivo(o),conCupon=final<o.p;
if(o.pa&&o.h)return `<span class="precio-antes">${fmt(o.pa)}</span><span class="precio bueno">${fmt(final)}</span>`;
if(o.pa)return `<span class="precio">${fmt(final)}</span> <span class="ref-tienda">${esc(T[lang].refTienda)}: ${fmt(o.pa)}</span>`;
if(conCupon)return `<span class="precio-antes">${fmt(o.p)}</span><span class="precio bueno">${fmt(final)}</span>`;
return `<span class="precio">${fmt(o.p)}</span>`}
function cuponBadgeHtml(o){const c=cuponDe(o);if(!c||!c.aplica)return'';return `<span class="badge-cupon">${esc(T[lang].cuponBadge)}</span>`}
function tarjetaHtml(o,etiqueta){return `<article class="card ${o.b||''}"><div class="foto">${badgeHtml(o)}${cuponBadgeHtml(o)}${o.i?`<img src="${esc(urlSegura(o.i))}" alt="${esc(o.n)}" loading="lazy" decoding="async" referrerpolicy="no-referrer" onerror="this.remove()">`:''}</div><div class="card-info"><h3>${esc(o.n)}</h3><div class="tienda">${esc(o.t)} · ${esc(T[lang].cats[o.c]||o.c)}</div>${fechaOfertaHtml(o)}${etiqueta?`<span class="var-chip">${esc(etiqueta)}</span>`:""}<div class="fila">${precioHtml(o)}</div>${histHtml(o)}${cuponHtml(o)}<a class="ver ${claseTienda(o.t)}" href="${esc(urlSegura(o.u))}" target="_blank" rel="noopener nofollow">${esc(T[lang].ver(o.t))}</a></div></article>`}
const normaliza=x=>(x||'').toLowerCase().normalize('NFD').replace(/[\u0300-\u036f]/g,'');
/* Buscar: una sola lista integrada, solo AliExpress, Amazon,
   PcComponentes y MediaMarkt, sin botón externo. Amazon,
   PcComponentes y MediaMarkt salen del
   catálogo; AliExpress se busca en directo contra su API de
   afiliación a través de nuestro Worker de Cloudflare (firma con los
   secretos guardados allí, enlaces de afiliación y código de
   descuento si aplica). Todo mezclado, ordenado por coincidencia
   exacta de variante y precio. Sin comparadores ni apartados. */
const BUSCAR_API='https://merkemerke-buscar.aritzgurrutxaga.workers.dev/';
let buscarSeq=0,buscarTimer=null,buscarRemotoQ='',buscarRemotos=[];
const buscarCache=new Map();let buscarAbort=null,buscarRaf=0;
/* Índice del catálogo una sola vez: antes cada tecla retokenizaba
   los ~1.200 productos varias veces y la búsqueda se arrastraba. */
ofertas.forEach(o=>{o._todo=tokensModelo(o.n+' '+o.t+' '+o.c+' '+(o.m||'')+' '+(o.q||'')+' '+(o.tg||[]).join(' '));o._norm=normaliza(o.n)});
const relevanteToks=(toks,terminos)=>terminos.every(t=>tokenCasa(t,toks));
let ddPermitido=false,ddTocando=false,ddPendiente=null,ddUltimoScroll=0,resTocando=false,resPendiente=false;
function escribeBuscar(){ddPermitido=true;if(buscarRaf)cancelAnimationFrame(buscarRaf);buscarRaf=requestAnimationFrame(()=>{buscarRaf=0;pintaBuscar()})}
function cierraBusqueda(){ddPermitido=false;ddPendiente=null;ocultaDropdown();document.getElementById('buscar-input').blur();pintaBuscar();ocultaDropdown();requestAnimationFrame(()=>{const w=document.querySelector('.buscar-wrap');if(w)window.scrollTo({top:Math.max(0,w.getBoundingClientRect().top+window.scrollY-8),behavior:'smooth'})})}
function buscaAuto(e){e.preventDefault();cierraBusqueda();return false}
function ponBusqueda(q){document.getElementById('buscar-input').value=q;cierraBusqueda()}
/* Coincidencia exacta de modelo/variante, general: el nombre del
   modelo es la secuencia de tokens buscada. Si el título mete otro
   token de modelo entre medias («Redmi 17 Pro» → «Redmi NOTE 17
   Pro»), pegado al número («Xiaomi 15» → «15T»), justo después
   («iPhone 16» → «16 Pro») o le falta uno pedido («Redmi Note 17
   Pro» → «Redmi 17 Pro»), es otra variante y NO se muestra: en
   Buscar solo sale la coincidencia exacta, sin variantes después;
   si no hay exacta, aviso claro y nada de relleno. Los descriptores
   (5G, versión europea, colores, capacidad…) no cuentan. */
const MODELO_IGNORA=new Set(['5g','4g','3g','lte','wifi','wi','fi','global','version','europea','europeo','eea','eu','original','nuevo','nueva','smartphone','movil','telefono','phone','dual','sim','nfc','gb','tb','mb','ram','rom','memoria','almacenamiento','negro','blanco','gris','azul','rojo','verde','rosa','plata','dorado','amarillo','morado','naranja','black','white','grey','gray','blue','red','green','pink','silver','gold','de','del','la','el','los','las','con','sin','para','por','en','y','a','al','un','una','the','with','for','and','pack','oferta','envio','gratis','robot','aspirador','aspiradora','auriculares','audifonos','headphones','smartwatch','reloj','tablet','tableta','consola','portatil','laptop','televisor','tv','monitor','altavoz','camara','inalambrico','inalambrica','inalambricos','inalambricas','bluetooth','ldac','anc','gaming','ergonomica','ergonomico']);
const MODELO_MARCAS={note:'Note','pro+':'Pro+',pro:'Pro',plus:'Plus',ultra:'Ultra',max:'Max',mini:'Mini',lite:'Lite',fe:'FE',edge:'Edge',air:'Air',xl:'XL',fold:'Fold',flip:'Flip',oled:'OLED',digital:'Digital',slim:'Slim',neo:'Neo',gt:'GT',rsr:'RSR',se:'SE',anc:'ANC',gps:'GPS',cellular:'Cellular'};
const MODELO_RE=/\b(iphone|galaxy|pixel|redmi|xiaomi|poco|honor|oneplus|oppo|vivo|realme|motorola|huawei|nothing|airpods|ipad|macbook|ps5|playstation|xbox|switch|roborock|dreame|ecovacs|dyson|lego|sony|samsung|apple|garmin|amazfit|buds|watch|lenovo|asus|acer|hp|dell|msi|nintendo)\b/;
function tokensModelo(x){return normaliza(x).split(/[^a-z0-9+]+/).filter(Boolean)}
function bonitaModelo(t){if(MODELO_MARCAS[t])return MODELO_MARCAS[t];
if(/^\d+[a-z]+$/.test(t))return t.replace(/([a-z]+)$/,s=>s.toUpperCase());
if(t.length<=3)return t.toUpperCase();
return t.charAt(0).toUpperCase()+t.slice(1)}
function tokenCasa(t,nt){
if(/^\d+$/.test(t)||MODELO_MARCAS[t])return nt.includes(t);
return nt.some(x=>x===t||x.startsWith(t)||(x.length>=4&&t.startsWith(x)))}
function varianteInfo(q,nombre){
const qt=tokensModelo(q),nt=tokensModelo(nombre);
const extras=[];const add=v=>{if(v&&!extras.includes(v))extras.push(v)};
const modeloLike=MODELO_RE.test(normaliza(q))||qt.some(t=>/\d/.test(t));
/* Tokens de línea/variante conocidos en cualquier posición. */
const ventana=nt.slice(0,10);
for(const k of Object.keys(MODELO_MARCAS)){
if(k==='anc'&&!qt.includes('airpods'))continue;
const enNombre=ventana.includes(k),enBusqueda=qt.includes(k);
if(enNombre&&!enBusqueda&&!(k==='pro'&&extras.includes('Pro+')))add(MODELO_MARCAS[k]);
if(enBusqueda&&!enNombre)add('sin '+MODELO_MARCAS[k])}
/* Token pedido que falta, o pegado a otro («15» → «15T»). */
for(const t of qt){
if(nt.includes(t)||MODELO_IGNORA.has(t))continue;
const pegado=nt.find(x=>x!==t&&/\d/.test(x)&&/[a-z]/.test(x)&&!/^\d+(gb|tb|mb|mm|hz|w|mah|mp)$/.test(x)&&(x.startsWith(t)||x.endsWith(t)));
if(pegado)add(bonitaModelo(pegado));
else if(!/^\d+$/.test(t))add('sin '+bonitaModelo(t))}
/* Alineación de la secuencia buscada dentro del título: lo que
   sobre entre tokens buscados es parte del nombre del modelo. */
let pos=-1,emparejados=0;
for(const t of qt){
let i=nt.indexOf(t,pos+1);
if(i<0)i=nt.findIndex((x,j)=>j>pos&&x!==t&&/\d/.test(x)&&/[a-z]/.test(x)&&(x.startsWith(t)||x.endsWith(t)));
if(i<0)continue;
if(emparejados&&modeloLike)for(let j=pos+1;j<i;j++){
const x=nt[j];
if(!MODELO_IGNORA.has(x)&&!qt.includes(x)&&!/^\d+(gb|tb|mb|mm|hz|w|mah|mp)$/.test(x))add(bonitaModelo(x))}
emparejados++;pos=i}
/* Token de modelo justo después del último buscado («16 Pro»,
   «Qrevo Curv»), saltando descriptores y especificaciones. */
/* Código numérico largo al final («LEGO 75331»): lo que sigue es el
   nombre del set/producto («Razor Crest»), no una variante. */
if(modeloLike&&emparejados===qt.length&&qt.length&&!/^\d{4,}$/.test(qt[qt.length-1])){
const x=nt[pos+1];
if(x&&!MODELO_IGNORA.has(x)&&!/^\d+$/.test(x)&&!/^\d+(gb|tb|mb|mm|hz|w|mah|mp)$/.test(x)&&!qt.includes(x))add(bonitaModelo(x))}
const capQ=(qt.join(' ').match(/\b(64|128|256|512|1024)\s?gb\b/)||[])[1];
const capN=(nt.join(' ').match(/\b(64|128|256|512|1024)\s?gb\b/)||[])[1];
if(capQ&&capN&&capQ!==capN)add(capN+' GB');
return{exacta:!extras.length,etiqueta:extras.length?T[lang].varianteDistinta(extras.join(' ')):''}}
/* Solo se exige exacta en producto concreto (modelo con número o
   marca+modelo): «redmi 17» solo da el Redmi 17. En genéricos o
   marca sola («silla», «auriculares», «roborock») no hay una única
   variante exacta que exigir y manda la intención. */
/* Modelo normalizado interno de cada producto: la secuencia
   marca/línea/número/sufijos sin descriptores ni especificaciones
   («Xiaomi Redmi Note 17 Pro 5G, Versión EEA» → «redmi note 17 pro»;
   «Xiaomi Redmi 17 4G» → «redmi 17»). Buscar compara modelos
   normalizados iguales, no subcadenas: «redmi 18 pro» solo da ese,
   nada de Note ni Note Pro. */
const MODELO_SKIP=new Set(['transparente','magnetica','magnetico','silicona','cuero','piel','antichoque','protectora','protector','series','serie','pulgadas','inch','inches','pantalla','screen','display','amoled','lcd','retina','4k','8k','uhd','hibiscus','obsidian','porcelain','mint','lavanda','coral','turquesa','beige','marfil','fregasuelos','fregona','aspiradora','aspirador','blanca','blancas','blancos','negra','negras','negros','roja','rojas','rojos','azules','verdes','rosas','grises','dorada','plateada','plateado','marron','violeta','lila','algodon','lana','poliester','nylon','metal','madera','plastico','cristal','acero','oro','women','men','woman','man','mujer','hombre','femenino','femenina','masculino','masculina','unisex','nino','nina','ninos','ninas','infantil','juvenil','talla','size','facial','hidratante','antiedad','suave','ligera','ligero','comoda','comodo','ajustable','grande','pequena','pequeno','eau','toilette','parfum']);
const MODELO_ALIAS={'xiaomi redmi':'redmi','xiaomi poco':'poco','samsung galaxy':'galaxy','apple iphone':'iphone','apple airpods':'airpods','apple watch':'watch','apple ipad':'ipad','apple macbook':'macbook','google pixel':'pixel'};
const MODELO_MARCAS_SET=new Set(['iphone','galaxy','pixel','redmi','xiaomi','poco','honor','oneplus','oppo','vivo','realme','motorola','huawei','nothing','airpods','ipad','macbook','ps5','playstation','xbox','switch','roborock','dreame','ecovacs','dyson','lego','sony','samsung','apple','garmin','amazfit','buds','watch','lenovo','asus','acer','hp','dell','msi','nintendo','google','philips','bosch','makita','anker','jbl','bose','sennheiser','lg','tcl','hisense','lacoste','dior','chanel','nike','adidas','puma','eastpak','casio','nivea','cecotec','rowenta','braun','ikea','zara','mango','bershka','stradivarius','levis','tommy','hilfiger','calvin','klein','ralph','lauren','armani','versace','gucci','prada','burberry','hugo','boss','carolina','herrera','rabanne','givenchy','kenzo','azzaro','montblanc','bvlgari','dolce','gabbana','converse','vans','skechers','asics','reebok','fila']);
const MODELO_CAT=new Set(['perfume','colonia','zapatillas','mochila','camiseta','vestido','pantalon','chaqueta','gafas','bolso','cartera','gorra','sudadera','jersey','falda','botas','sandalias','crema','champu','gel','maquillaje','pintalabios','mascara','silla','mesa','lampara','sofa','cama','armario','escritorio','teclado','raton']);
const MODELO_ACC=new Set(['funda','fundas','carcasa','carcasas','correa','correas','cargador','cargadores','cable','cables','base','protector','protectora','soporte','adaptador','estuche','bolsa','mochila']);
const MODELO_SINONIMOS={carcasa:'funda',carcasas:'funda',colonia:'perfume',cascos:'auriculares'};
const LINEA_CATEGORIA={ipad:['tablet','tableta'],iphone:['smartphone','movil','telefono'],galaxy:['smartphone','movil','telefono'],pixel:['smartphone','movil','telefono'],redmi:['smartphone','movil','telefono'],poco:['smartphone','movil','telefono'],macbook:['portatil','laptop','ordenador'],airpods:['auriculares','audifonos','cascos'],buds:['auriculares','audifonos','cascos'],watch:['reloj','smartwatch'],ps5:['consola'],xbox:['consola'],switch:['consola'],roborock:['robot','aspirador','aspiradora','fregasuelos','fregona'],ecovacs:['robot','aspirador','aspiradora','fregasuelos','fregona']};
const FABRICANTES=new Set(['apple','samsung','xiaomi','google','sony','nintendo','microsoft','huawei','honor','oneplus','oppo','vivo','realme','motorola','nothing','lenovo','asus','acer','hp','dell','msi','lg','tcl','hisense','philips','bosch','makita','anker','jbl','bose','sennheiser','garmin','amazfit','dyson','lego','cecotec','rowenta','braun','ikea']);
const GENERICO_CABEZA=new Set(['ordenador','set','kit','edicion','coleccion','mas','smart','pc']);
function modeloNormalizado(nombre){
const segmento=String(nombre||'').split(/[,|]/)[0];
let nt=tokensModelo(segmento).flatMap(t=>t==='airfryer'?['freidora','aire']:[MODELO_SINONIMOS[t]||t]);
/* LEGO con código de set en el título: el modelo es marca+código. */
if(nt[0]==='lego'){const cod=nt.find(t=>/^\d{4,}$/.test(t));if(cod)return 'lego '+cod}
/* Ancla en la primera marca conocida: fuera el ruido previo
   («Robot aspirador y fregasuelos Roborock…»), salvo sustantivo
   de accesorio («Funda iPhone 16», «Correa Galaxy Watch 7»). */
const bi=nt.findIndex(t=>MODELO_MARCAS_SET.has(t));
/* El sustantivo inicial manda: si el título empieza por otro
   producto («Cabina de fotos… iPad», «Teclado… iPad») ese es el
   producto y la marca es compatibilidad, no al revés. Solo se
   descarta el prefijo genérico («Tablet Apple iPad», «Robot
   aspirador Roborock…») o el fabricante. */
const li=nt.findIndex(t=>LINEA_CATEGORIA[t]);
const cabezaAjena=li>0&&!MODELO_IGNORA.has(nt[0])&&!MODELO_SKIP.has(nt[0])&&!FABRICANTES.has(nt[0])&&!GENERICO_CABEZA.has(nt[0])&&!LINEA_CATEGORIA[nt[li]].includes(nt[0])&&!/^\d/.test(nt[0]);
if(bi>0)nt=(MODELO_ACC.has(nt[0])||MODELO_CAT.has(nt[0])||cabezaAjena)?[nt[0],...nt.slice(bi)]:nt.slice(bi);
const out=[];
for(let i=0;i<nt.length;i++){
const t=nt[i];
if(/^\d+$/.test(t)&&['gb','tb','mb'].includes(nt[i+1]))break;
if(/^\d+$/.test(t)&&/^\d+(gb|tb|mb)$/.test(nt[i+1]||''))break;
if(/^20\d\d$/.test(t)&&out.some(x=>/\d/.test(x)))break;
if(MODELO_IGNORA.has(t)||MODELO_SKIP.has(t)||/^\d+(gb|tb|mb|mm|hz|w|mah|mp)$/.test(t)){
if(out.some(x=>/\d/.test(x))||out.length>=2)break;continue}
out.push(t);
if(/^\d{4,}$/.test(t))break;
if(out.length>=6)break}
if(!out.length&&nt.length)out.push(nt[0]);
let modelo=out.join(' ');
for(const [de,a] of Object.entries(MODELO_ALIAS)){
const re=new RegExp('(^| )'+de+'(?= |$)');
if(re.test(modelo)){modelo=modelo.replace(re,'$1'+a);break}}
return modelo}
function capacidadDe(x){const m=tokensModelo(x).join(' ').match(/\b(64|128|256|512|1024)\s?gb\b/);return m?m[1]:''}
function esExactaModelo(q,o){
if(modeloNormalizado(q)!==(o.m||modeloNormalizado(o.n)))return false;
const cq=capacidadDe(q),cn=capacidadDe(o.n);
return !cq||!cn||cq===cn}
/* Índice de búsqueda interno: cómo buscaría el usuario cada
   producto. Alias por categoría, marca madre y sinónimos, además
   del modelo normalizado. Se guarda en o.q y solo sirve para
   encontrar; el filtro exacto sigue siendo el modelo o.m. */
function busquedasDe(nombre,modelo){
const m=modelo||modeloNormalizado(nombre);if(!m)return'';
const n=normaliza(nombre);const mt=m.split(' ');const out=new Set([m]);
const add=x=>{x=(x||'').replace(/\s+/g,' ').trim();if(x&&x.length<=64)out.add(x)};
if(/^(redmi|poco)\b/.test(m))add('xiaomi '+m);
if(/^galaxy\b/.test(m))add('samsung '+m);
if(/^(iphone|airpods|ipad|macbook|watch)\b/.test(m))add('apple '+m);
if(/^pixel\b/.test(m))add('google '+m);
if(MODELO_CAT.has(mt[0])||MODELO_ACC.has(mt[0])){
add(mt.slice(1).join(' '));
if(mt[1])add(mt[0]+' '+mt[1])}
const sinCat=(MODELO_CAT.has(mt[0])||MODELO_ACC.has(mt[0]))?mt.slice(1).join(' '):m;
if(/\b(iphone|galaxy|redmi|poco|pixel)\b/.test(m)&&!/^(funda|fundas|carcasa|carcasas|correa|correas|cargador|cargadores|cable|cables)\b/.test(m)){
add('movil '+m);add('smartphone '+m)}
if(/\b(auriculares|buds|airpods|headphones|cascos)\b/.test(n)||/\b(buds|airpods)\b/.test(m)){
add('auriculares '+sinCat);add('cascos '+sinCat)}
if(/^perfume\b/.test(m))add('colonia '+sinCat);
if(/^funda\b/.test(m))add('carcasa '+sinCat);
if(/^zapatillas\b/.test(m))add('deportivas '+sinCat);
if(/\b(roborock|dreame|ecovacs)\b/.test(m)||/\baspirador/.test(n)){
add('robot aspirador '+sinCat);add('aspiradora '+sinCat)}
if(/\bfreidora\b/.test(n)||/\bairfryer\b/.test(n)){
add('airfryer '+sinCat.replace(/^freidora( de)? aire ?/,''));add('freidora de aire '+sinCat.replace(/^freidora( de)? aire ?/,''))}
if(/\b(reloj|smartwatch|watch)\b/.test(n)||/^watch\b/.test(m)){
add('reloj '+sinCat);add('smartwatch '+sinCat)}
if(/\bps5\b/.test(m))add(m.replace(/\bps5\b/,'playstation 5'));
if(/\bplaystation 5\b/.test(m))add(m.replace(/\bplaystation 5\b/,'ps5'));
const cap=capacidadDe(nombre);if(cap)add(m+' '+cap+' gb');
return[...out].slice(0,8).join('|')}
function esModeloConcreto(q){
const qt=tokensModelo(q).filter(t=>!MODELO_IGNORA.has(t));
return qt.some(t=>/\d/.test(t))||(qt.length>=2&&MODELO_RE.test(normaliza(q)))}

/* Intención: «funda iphone 16» busca fundas; «iphone 16» busca el
   móvil. Sin intención explícita, accesorios y recambios fuera. */
const ACC_RE=/\b(fundas?|carcasas?|cases?|covers?|protector(?:es)?(?: de pantalla)?|cristal templado|screen protector|templado|cargador(?:es)?|chargers?|cables?|kabel|cavo|laadkabel|cords?|wires?|adaptador(?:es)?|adapters?|correas?|straps?|soportes?|holders?|mounts?|estuches?|bolsas?|mochilas?|repuestos?|recambios?|replacement|pegatinas?|skins?|laminas?|micas?|peliculas?|hidrogel|tarjeteros?|grips?|accesorios?|accessories|tapas?|cubiertas?|digitalizador(?:es)?|digitizer|ensamblaje|assembly|piezas?|reparacion|reemplazo|modulo de pantalla|tapa trasera|back cover|flex|conector(?:es)?|connector|plug|puerto de carga|bateria de repuesto|compatible con|mando|controller|joystick|dock|base de carga|power ?bank|bateria externa|microfono lavalier|anillo magnetico|agarre|estencil|placa base|herramientas?|dispositivo de prueba|placa de control|estacion de soldadura|tiradores?|pomos?|herrajes?|cabinas?|photobooth|fotomaton|quioscos?|kioscos?|teclados?|lapiz optico|stylus|gamepads?|kit de limpieza|tapones|pasta termica|altavoz para|auriculares con cable|linea de carga|charging line|data line|bandeja sim|ranura sim|cola|pegamento|adhesivo|tornillos?|tuercas?|arandelas?|bisagras?|lubricante|aceite para|limpiador|quitamanchas)\b/;
/* Recambios que se disfrazan de producto principal: pantallas,
 películas y piezas para un móvil no son el móvil. */
const REP_RE=/(digitalizador|digitizer|reparacion|reemplazo|ensamblaje|assembly|pelicula|hidrogel|prueba antes del envio|^(?:tft|lcd)\b|pantalla[^.]{0,90}\bpara\b|pantalla (?:lcd|tft|tactil)\b|(?:screen|display|lcd|oled)[^.]{0,60}\bfor\b|screen replacement|display replacement)/;
const PARA_RE=/\b(?:para|for)\s+(?:el\s+|la\s+)?(iphone|galaxy|pixel|redmi|xiaomi|poco|honor|oneplus|oppo|vivo|realme|motorola|huawei|nothing|ps5|playstation|xbox|switch|ipad|macbook|airpods|apple watch|smartphone|telefono|movil)\b/;
const MOVIL_RE=/\b(iphone|galaxy|pixel|redmi|xiaomi|poco|honor|oneplus|oppo|vivo|realme|motorola|huawei|nothing phone|smartphone|movil|telefono)\b/;
/* Categorías que comparten marca con un móvil pero no son un móvil:
   «Redmi Buds 8 Pro» son auriculares (~45-70 €), no un teléfono
   Redmi; aplicarles el suelo de precio de móvil tiraba los baratos
   y solo dejaba los de 80 € o más. */
const NO_MOVIL_RE=/\b(buds|earbuds|auriculares|audifonos|headphones|airpods|watch|smartwatch|reloj|band|pulsera|pad|tablet|tableta|tv|television|monitor|aspirador|robot|altavoz|speaker|camara|dron|patinete|scooter|bicicleta|freidora|cafetera)\b/;

/* El sustantivo buscado es el producto, no el destino: «silla»
   no debe dar «cola para sillas» ni «funda para silla»; en cambio
   «silla para oficina» sí es una silla. Si lo buscado solo aparece
   después de «para/for» y no como sustantivo principal antes, es
   un accesorio o consumible para ese producto. */
function esParaOtro(nombre,q){
  const n=normaliza(nombre); const m=n.match(/\b(?:para|for)\b/);
  if(!m)return false;
  const antes=n.slice(0,m.index), despues=n.slice(m.index+m[0].length);
  const terminos=normaliza(q).split(/\s+/).filter(t=>t.length>2&&!/^\d+$/.test(t));
  if(!terminos.length)return false;
  const en=(txt,t)=>new RegExp('\\b'+t.replace(/s$/,'')+'s?\\b').test(txt);
  if(terminos.some(t=>en(antes,t)))return false;
  return terminos.some(t=>en(despues,t));
}
const CABEZA_RE=/^(?:\d+\s*(?:uds?|unidades|piezas|pcs)\s+)?(patas?|cojin|almohadilla|ruedas?|cuerda|reposabrazos|respaldo de repuesto|asiento de repuesto|modelo de tren|juguete de peluche)\b/;
function quiereAccesorio(q){return ACC_RE.test(normaliza(q))||REP_RE.test(normaliza(q))||CABEZA_RE.test(normaliza(q))}
/* Otro producto que menciona la línea buscada: «Cabina de fotos
   con espejo iPad» no es un iPad y «Juego PS5» no es la consola.
   Si antes de la línea hay un sustantivo concreto distinto de su
   categoría («Tablet Apple iPad», «Consola PS5») y del fabricante,
   es un accesorio/compatible, no el producto principal. */
function esOtroProducto(nombre,q){
const qt=tokensModelo(q);const linea=qt.find(t=>LINEA_CATEGORIA[t]);if(!linea)return false;
const nt=tokensModelo(nombre);const li=nt.indexOf(linea);if(li<=0)return false;
const cats=LINEA_CATEGORIA[linea].concat(qt.includes('tab')?['tablet','tableta']:[]);
for(let i=0;i<li;i++){const t=nt[i];
if(MODELO_IGNORA.has(t)||MODELO_SKIP.has(t)||/^\d/.test(t)||['nuevo','nueva','gran','grande','profesional','original','pack','kit','set','edicion','libre','inteligente','digital','deportivo','deportiva','videojuegos','pc','mini','electrico','electrica','automatico','automatica','premium'].includes(t))continue;
return !(qt.includes(t)||FABRICANTES.has(t)||cats.includes(t))}
return false}
function esAccesorio(nombre,q,precio,modelo){
if(quiereAccesorio(q))return false;
const n=normaliza(nombre);
if(ACC_RE.test(n)||REP_RE.test(n)||PARA_RE.test(n)||CABEZA_RE.test(n)||esParaOtro(nombre,q)||esOtroProducto(nombre+' '+(modelo||''),q))return true;
const nq=normaliza(q);
/* Buscando un móvil, una tablet o un reloj no es el producto. */
if(MOVIL_RE.test(nq)&&!/\b(pad|tablet|tableta|watch|reloj|smartwatch)\b/.test(nq)
 &&/\b(pad|tablet|tableta|smartwatch)\b/.test(n))return true;
/* Un móvil/consola/portátil de verdad no cuesta 5 €: si el precio
 es de accesorio, no es el producto principal. */
if(!NO_MOVIL_RE.test(nq)&&/\b(iphone|galaxy|pixel)\b/.test(nq)&&precio<200)return true;
if(!NO_MOVIL_RE.test(nq)&&/\b(honor|oneplus|oppo|vivo|realme|motorola|huawei|xiaomi)\b/.test(nq)&&precio<120)return true;
if(!NO_MOVIL_RE.test(nq)&&/\b(redmi|poco|smartphone|movil|telefono)\b/.test(nq)&&precio<80)return true;
if(/\b(ps5|playstation|xbox|switch|consola)\b/.test(nq)&&precio<100)return true;
if(/\b(ipad|macbook|portatil|laptop)\b/.test(nq)&&precio<150)return true;
return false;
}

function esRelevante(nombre,q){
const nt=tokensModelo(nombre);
return tokensModelo(q).every(t=>tokenCasa(t,nt))}
function copiarCodigo(e,codigo){e.preventDefault();e.stopPropagation();
const el=e.currentTarget;const antes=el.textContent;
if(navigator.clipboard)navigator.clipboard.writeText(codigo).catch(()=>{});
el.textContent='✓ '+T[lang].copiado;setTimeout(()=>el.textContent=antes,1600)}
/* Código de descuento en Buscar, de cualquier plataforma si consta
   (o.codigo/o.cupon en los datos) y, en AliExpress, el código vigente
   según importe. Pulsarlo lo copia sin salir de la lista. */
function codigoAliHtml(o){
const c=cuponDe(o);if(!c||!c.aplica)return'';
const codigo=c.codigo,dto=c.dto;
const texto=dto?T[lang].codigoAli(codigo,fmt(dto)):'★ '+codigo;
return '<span class="var-chip codigo-chip" role="button" title="'+esc(T[lang].copiar)+'" onclick="copiarCodigo(event,\''+esc(codigo)+'\')">★ '+esc(texto.replace(/^★ /,''))+'</span>'}

let buscarOrden='relevancia',buscarMax=0,chollosOrden='recientes',chollosMax=0,buscarTienda='',chollosTienda='';
function ponTiendaBuscar(v){buscarTienda=v;pintaBuscar()}
function ponTiendaChollos(v){chollosTienda=v;pinta(true)}
function pintaTiendas(){const tiendas=[...new Set(ofertas.map(o=>o.t))].sort();[['ch-tienda',chollosTienda],['b-tienda',buscarTienda]].forEach(([id,sel])=>{const el=document.getElementById(id);if(el)el.innerHTML='<option value="">'+esc(T[lang].todasTiendas)+'</option>'+tiendas.map(t=>'<option value="'+esc(t)+'"'+(t===sel?' selected':'')+'>'+esc(t)+'</option>').join('')})}
function ponOrdenBuscar(v){buscarOrden=v;actualizaNotaBuscar();pintaBuscar()}
function ponPrecioBuscar(v){buscarMax=+v||0;pintaBuscar()}
function ponOrdenChollos(v){chollosOrden=v;pinta(true)}
function ponPrecioChollos(v){chollosMax=+v||0;pinta(true)}
function actualizaNotaBuscar(){const el=document.getElementById('buscar-nota');if(el)el.textContent=buscarOrden==='menor'?T[lang].notaMenor:buscarOrden==='mayor'?T[lang].notaMayor:T[lang].notaRelevancia}
function variantesDe(o){const n=' '+(o.n||'')+' ';const out=[];const add=v=>{if(v&&!out.includes(v))out.push(v)};
let m=n.match(/\b(\d{1,2})\s*\/\s*(64|128|256|512|1024)\s*(?:gb)?\b/i);if(m)add(m[1]+'/'+m[2]+' GB');
else{m=n.match(/\b(4|6|8|12|16|18|24)\s*gb(?:\s*ram)?[\s/+]+(64|128|256|512|1024)\s*gb\b/i);if(m)add(m[1]+'/'+m[2]+' GB');
else{m=n.match(/\b(64|128|256|512|1024)\s*gb\b/i);if(m)add(m[1]+' GB')}}
m=n.match(/\b(\d{1,2})\s*gb\s*ram\b/i);if(m)add(m[1]+' GB RAM');
if(/\b5g\b/i.test(n))add('5G');
if(/versi[oó]n global|global version|\bglobal\b/i.test(n))add('Global');
else if(/\b(cn|china|versi[oó]n china)\b/i.test(n))add('CN');
if(/reacondicionad/i.test(n))add(lang==='eu'?'Berritua':'Reacondicionado');
else if(/\busado\b|segunda mano/i.test(n))add(lang==='eu'?'Erabilia':'Usado');
m=n.match(/\btalla\s*(xs|s|m|l|xl|xxl|\d{2})\b/i);if(m)add((lang==='eu'?'Neurria ':'Talla ')+m[1].toUpperCase());
m=n.match(/\bpack\s*(?:de\s*)?(\d+)\b|\bx\s*(\d+)\s*(?:uds|unidades)\b/i);if(m)add('Pack '+(m[1]||m[2]));
return out}
const claveVariante=o=>variantesDe(o).join('|').toLowerCase();
function filaBuscarHtml(o,i,crudo,insignia){
const exactaFila=esModeloConcreto(crudo)?esExactaModelo(crudo,o):varianteInfo(crudo,o.n).exacta;const v={exacta:exactaFila,etiqueta:exactaFila?'':(varianteInfo(crudo,o.n).etiqueta||T[lang].varianteDistinta(o.m||nombreCorto(o.n)))};const rv=rebajaVisible(o);const acc=esAccesorio(o.n,crudo,precioEfectivo(o),o.m);
const precio=precioEfectivo(o);
const chips=variantesDe(o);const rvChip=o.h&&rv&&rv.dto>=5?'<span class="var-chip">−'+rv.dto+'%</span>':'';
const insigniaHtml=insignia==='mejor'?'<span class="auto-badge">★ '+esc(T[lang].buscarMejor)+'</span>':insignia==='menor'?'<span class="auto-badge menor">'+esc(T[lang].menorListado)+'</span>':'';
const refHtml=o.pa?(o.h?'<span><s>'+fmt(o.pa)+'</s></span>':'<span class="ref-tienda">'+esc(T[lang].refTienda)+': '+fmt(o.pa)+'</span>'):'';
return `<a class="auto-fila${insignia==='mejor'?' mejor':''}" href="${esc(urlSegura(o.u))}" target="_blank" rel="noopener nofollow"><span class="auto-top"><span class="auto-foto">${o.i?`<img src="${esc(urlSegura(o.i))}" alt="" loading="lazy" decoding="async" referrerpolicy="no-referrer" onerror="this.remove()">`:''}</span><span class="auto-info"><h3>${esc(o.n)}</h3><span class="auto-tienda">${esc(o.t)}</span>${acc?'<span class="var-chip">'+esc(T[lang].accesorio)+'</span>':''}${v.etiqueta?'<span class="var-chip">'+esc(v.etiqueta)+'</span>':''}${rvChip}${chips.length?'<span class="var-chips">'+chips.map(c=>'<span class="var-chip variante">'+esc(c)+'</span>').join('')+'</span>':''}${codigoAliHtml(o)}</span></span><span class="auto-bottom"><span>${insigniaHtml}</span><span class="auto-precio"><b>${fmt(precio)}</b>${refHtml}</span></span>${insignia==='menor'?'<span class="compara-aviso">'+esc(T[lang].comparaVar)+'</span>':''}</a>`}

/* Sugerencias según se escribe: SOLO modelos que existen.
   Cada sugerencia es el modelo normalizado (o.m) de al menos un
   producto real del catálogo o de los resultados directos ya
   recibidos para esta búsqueda. Nada de variantes conocidas ni
   completados inventados: si se escribe «redmi note» salen
   «Redmi Note 17», «Redmi Note 17 Pro Max»… porque esos productos
   están; «redmi pro» no sale porque no existe en nuestros datos.
   Cada sugerencia lleva a la derecha «desde X €» con el precio
   mínimo real de ese modelo. Sin sección de productos concretos.
   Al elegir una, se busca ese modelo exacto. */
function etiquetaModelo(m){
const esp={iphone:'iPhone',ipad:'iPad',airpods:'AirPods',macbook:'MacBook',ps5:'PS5',playstation:'PlayStation',xbox:'Xbox',lego:'LEGO',samsung:'Samsung',galaxy:'Galaxy',pixel:'Pixel',roborock:'Roborock',dyson:'Dyson',redmi:'Redmi',xiaomi:'Xiaomi',poco:'Poco',sony:'Sony',amazfit:'Amazfit',garmin:'Garmin',nintendo:'Nintendo',switch:'Switch',gb:'GB',tb:'TB'};
return String(m||'').split(' ').filter(Boolean).map(t=>esp[t]||MODELO_MARCAS[t]||(/^\d/.test(t)?t:(t.length<=2?t:t.charAt(0).toUpperCase()+t.slice(1)))).join(' ')}
function pintaVariantes(q){
const caja=document.getElementById('buscar-dropdown');if(!caja)return;
const crudo=(q||'').trim();
if(crudo.length<2){ocultaDropdown();return}
const nq=normaliza(crudo);
const terminos=nq.split(/\s+/).filter(Boolean);
const remotosProd=(typeof buscarRemotos!=='undefined'&&buscarRemotoQ===nq?buscarRemotos:[]);
/* Modelos reales que coinciden con lo escrito (el último término
   puede estar a medias: «redmi not» ya ofrece los Note que hay). */
const porModelo=new Map();
for(const o of [...remotosProd,...ofertas]){
if(!TIENDAS_OK.includes(o.t))continue;
const modelo=(o.m||modeloNormalizado(o.n)||'').trim();
if(!modelo||modelo===nq)continue;
const mt=modelo.split(' ');
if(!terminos.every(t=>mt.some(x=>x===t||x.startsWith(t))))continue;
if(esAccesorio(o.n,crudo,precioEfectivo(o),o.m))continue;
const precio=precioEfectivo(o);const prev=porModelo.get(modelo);
if(prev){prev.n++;prev.min=Math.min(prev.min,precio)}
else porModelo.set(modelo,{modelo,mt,n:1,min:precio})}
const numMax=mt=>Math.max(0,...mt.map(t=>/^\d+$/.test(t)?+t:0));
const prefijo=x=>terminos.every((t,i)=>x.mt[i]&&(x.mt[i]===t||x.mt[i].startsWith(t)))?0:1;
const busquedas=[...porModelo.values()]
.sort((a,b)=>prefijo(a)-prefijo(b)||numMax(b.mt)-numMax(a.mt)||a.mt.length-b.mt.length||b.n-a.n||a.min-b.min)
.slice(0,7);
if(!busquedas.length){ocultaDropdown();return}
if(!ddPermitido){ocultaDropdown();return}
let html='';
if(busquedas.length)html+='<span class="dd-tit">'+esc(T[lang].buscarSugTit)+'</span>'+
busquedas.map(x=>{const et=etiquetaModelo(x.modelo);return '<button type="button" class="dd-op" role="option" aria-selected="false" data-q="'+esc(et)+'"><span class="dd-ico" aria-hidden="true"><svg viewBox="0 0 24 24" width="16" height="16" fill="none" stroke="currentColor" stroke-width="2" stroke-linecap="round"><circle cx="11" cy="11" r="7"/><path d="M20 20l-3.5-3.5"/></svg></span><span class="dd-txt">'+esc(et)+'</span><span class="dd-precio">'+esc(T[lang].buscarDesde(fmt(x.min)))+'</span></button>'}).join('');
if(!caja.hidden&&caja.dataset.html===html)return;
if(ddTocando){ddPendiente=()=>pintaVariantes(q);return}
const st=caja.scrollTop;caja.innerHTML=html;caja.dataset.html=html;caja.hidden=false;ddActiva=-1;caja.scrollTop=st;
document.getElementById('buscar-input').setAttribute('aria-expanded','true');
caja.querySelectorAll('button[data-q]').forEach(b=>{
b.addEventListener('pointerdown',e=>{if(e.pointerType==='mouse')e.preventDefault()});
b.addEventListener('click',()=>ponBusqueda(b.getAttribute('data-q')))})}
let ddActiva=-1;
function nombreCorto(n){return (n||'').replace(/\([^)]*\)/g,' ').replace(/[,|–—-].*$/,'').trim().split(/\s+/).slice(0,7).join(' ')}
function ocultaDropdown(){const caja=document.getElementById('buscar-dropdown');if(caja){caja.hidden=true;caja.innerHTML='';caja.dataset.html=''}ddActiva=-1;const inp=document.getElementById('buscar-input');if(inp)inp.setAttribute('aria-expanded','false')}
function cierraDropdown(){setTimeout(ocultaDropdown,120)}
function abreDropdown(){const inp=document.getElementById('buscar-input');if(inp&&inp.value.trim().length>=2){ddPermitido=true;pintaVariantes(inp.value.trim())}}
function teclaDropdown(e){const caja=document.getElementById('buscar-dropdown');
if(e.key==='Escape'){ddPermitido=false;ocultaDropdown();return}
if(!caja||caja.hidden)return;
const ops=[...caja.querySelectorAll('button[data-q]')];if(!ops.length)return;
if(e.key==='ArrowDown'||e.key==='ArrowUp'){e.preventDefault();
ddActiva=e.key==='ArrowDown'?Math.min(ddActiva+1,ops.length-1):Math.max(ddActiva-1,0);
ops.forEach((o,i)=>{o.classList.toggle('activa',i===ddActiva);o.setAttribute('aria-selected',i===ddActiva?'true':'false')});
if(ops[ddActiva])ops[ddActiva].scrollIntoView({block:'nearest'})}
else if(e.key==='Enter'&&ddActiva>=0&&ops[ddActiva]){e.preventDefault();ponBusqueda(ops[ddActiva].getAttribute('data-q'))}}
function pintaBuscar(){const inp=document.getElementById('buscar-input');if(!inp)return;
const crudo=inp.value.trim();const q=normaliza(crudo);const terminos=q.split(/\s+/).filter(Boolean);
if(buscarCache.has(q)&&buscarRemotoQ!==q){buscarRemotoQ=q;buscarRemotos=buscarCache.get(q)}
document.getElementById('buscar-limpiar').hidden=!q;
const caja=document.getElementById('buscar-resultados');if(!caja)return;
if(!terminos.length){pintaVariantes('');caja.innerHTML='';caja.dataset.html='';return}
pintaVariantes(crudo);
const catalogo=ofertas.filter(o=>relevanteToks(o._todo,terminos));
const remotos=(buscarRemotoQ===q?buscarRemotos:[]).filter(o=>relevanteToks(o._todo||tokensModelo(o.n+' '+(o.m||'')+' '+(o.q||'')),terminos));
const claves=new Set(catalogo.map(o=>normaliza(o.n).slice(0,60)+'|'+o.p));
const mezclados=catalogo.concat(remotos.filter(o=>!claves.has(normaliza(o.n).slice(0,60)+'|'+o.p)));
const mqSet=new Set(modeloNormalizado(crudo).split(' ').filter(Boolean));
const puntuados=mezclados.map(o=>{const precio=precioEfectivo(o);
const exacta=esModeloConcreto(crudo)?esExactaModelo(crudo,o):varianteInfo(crudo,o.n).exacta;
const moSet=new Set((o.m||modeloNormalizado(o.n)).split(' ').filter(Boolean));
const cercania=[...mqSet].filter(t=>!moSet.has(t)).length+[...moSet].filter(t=>!mqSet.has(t)).length;
return{o,exacta,precio,cercania,acc:esAccesorio(o.n,crudo,precio,o.m)}})
.sort((a,b)=>(a.acc-b.acc)||(b.exacta-a.exacta)||(a.cercania-b.cercania)||(a.precio-b.precio));
const vistosTit=new Set();const unicos=puntuados.filter(x=>{
const k=normaliza(x.o.n).replace(/[^a-z0-9]+/g,' ').slice(0,45);
if(vistosTit.has(k))return false;vistosTit.add(k);return true});
const mains=unicos.filter(x=>!x.acc);
const base=quiereAccesorio(crudo)?unicos:mains;
const exactas=base.filter(x=>x.exacta);
let res=esModeloConcreto(crudo)&&exactas.length?exactas:base;
if(buscarMax)res=res.filter(x=>x.precio<=buscarMax);
if(buscarTienda)res=res.filter(x=>x.o.t===buscarTienda);
if(buscarOrden==='menor')res=[...res].sort((a,b)=>a.precio-b.precio);
else if(buscarOrden==='mayor')res=[...res].sort((a,b)=>b.precio-a.precio);
/* Mejor precio solo con equivalencia verificada: un solo exacto,
   misma variante en todos, o ningún dato de variante en ninguno.
   Si el barato no declara GB/versión y otro sí, es solo el menor
   precio listado. */
const cand=res.filter(x=>x.exacta&&!x.acc).sort((a,b)=>a.precio-b.precio);
let insigniaDe=null;
if(cand.length){const claves=cand.map(x=>claveVariante(x.o));
const verificada=cand.length===1||claves.every(c=>c===claves[0]);
insigniaDe={o:cand[0].o,tipo:verificada?'mejor':'menor'}}
const cargando=crudo.length>=3&&buscarRemotoQ!==q;
const cab='<div class="buscar-cab"><span class="cuenta" aria-live="polite">'+esc(T[lang].buscarRes(res.length))+'</span></div>';
const aviso=(cargando?'<div class="buscar-progreso" role="progressbar" aria-label="'+esc(T[lang].buscarCargando)+'"><i></i></div><p class="auto-estado">'+esc(T[lang].buscarCargando)+'…</p>'
:res.length&&!exactas.length&&esModeloConcreto(crudo)?'<p class="auto-estado">'+esc(T[lang].sinExacta)+'</p>'
:!mains.length&&unicos.length&&!quiereAccesorio(crudo)?'<p class="auto-estado">'+esc(T[lang].soloAccesorios)+'</p>':'');
const vacio=res.length||cargando||(!mains.length&&unicos.length&&!quiereAccesorio(crudo))?'':'<div class="buscar-vacio"><b>'+esc(T[lang].buscarVacio)+'</b>'+esc(T[lang].buscarVacioSub)+'</div>';
const htmlRes=cab+aviso+'<div class="auto-lista">'+res.map((x,i)=>filaBuscarHtml(x.o,i,crudo,insigniaDe&&x.o===insigniaDe.o?insigniaDe.tipo:'')).join('')+'</div>'+vacio;
if(htmlRes!==caja.dataset.html){if(resTocando&&caja.dataset.html){resPendiente=true}else{caja.innerHTML=htmlRes;caja.dataset.html=htmlRes}}
if(cargando){const seq=++buscarSeq;clearTimeout(buscarTimer);
buscarTimer=setTimeout(()=>{if(buscarAbort)buscarAbort.abort();
const ctrl=new AbortController();buscarAbort=ctrl;
Promise.race([fetch(BUSCAR_API+'?q='+encodeURIComponent(crudo),{signal:ctrl.signal}),new Promise((_,rej)=>setTimeout(()=>rej(new Error('timeout')),12000))])
.then(r=>r.ok?r.json():{resultados:[]}).then(d=>{
if(seq!==buscarSeq)return;
buscarRemotoQ=q;buscarRemotos=(d.resultados||[]).filter(o=>TIENDAS_OK.includes(o.t)&&(!esRopa(o)||o.t==='Zalando'));
buscarRemotos.forEach(o=>{o._todo=tokensModelo(o.n+' '+(o.m||'')+' '+(o.q||''))});
buscarCache.set(q,buscarRemotos);pintaBuscar()})
.catch(e=>{if(seq!==buscarSeq||buscarAbort!==ctrl)return;buscarRemotoQ=q;buscarRemotos=[];pintaBuscar()})},160)}}
function limpiaBuscar(){const inp=document.getElementById('buscar-input');inp.value='';ddPermitido=false;ocultaDropdown();pintaBuscar();inp.focus()}
/* No repintar dropdown ni resultados mientras el dedo esta encima:
   hacerlo reemplazaba el DOM bajo el toque, el click se perdia y
   la lista saltaba/desaparecia al bajar. Se difiere a soltar. */
function aplicaDdPendiente(){if(ddTocando||Date.now()-ddUltimoScroll<250){setTimeout(aplicaDdPendiente,250);return}if(ddPendiente){const f=ddPendiente;ddPendiente=null;f()}}
(function(){const dd=document.getElementById('buscar-dropdown');if(dd){dd.addEventListener('pointerdown',()=>{ddTocando=true});const finDd=()=>{ddTocando=false;setTimeout(aplicaDdPendiente,300)};dd.addEventListener('pointerup',finDd);dd.addEventListener('pointercancel',finDd);dd.addEventListener('scroll',()=>{ddUltimoScroll=Date.now()},{passive:true})}
const res=document.getElementById('buscar-resultados');if(res){res.addEventListener('pointerdown',()=>{resTocando=true});const finRes=()=>{resTocando=false;setTimeout(()=>{if(resPendiente&&!resTocando){resPendiente=false;pintaBuscar()}},400)};res.addEventListener('pointerup',finRes);res.addEventListener('pointercancel',finRes)}
/* Al bajar para ver resultados, fuera el teclado: solo blur del
   input, sin tocar ddPermitido ni repintar, así ni el desplegable
   ni los resultados se cierran. Tocar el buscador lo devuelve. */
const inp=document.getElementById('buscar-input');
if(inp){let toqueY=null,scrollBase=window.scrollY,focoEn=0;
inp.addEventListener('focus',()=>{focoEn=Date.now();scrollBase=window.scrollY});
const ocultaTeclado=()=>{if(document.activeElement===inp)inp.blur()};
document.addEventListener('touchstart',e=>{toqueY=e.touches[0].clientY},{passive:true});
document.addEventListener('touchmove',e=>{if(toqueY===null||document.activeElement!==inp)return;if(toqueY-e.touches[0].clientY>28){ocultaTeclado();toqueY=null}},{passive:true});
window.addEventListener('scroll',()=>{if(document.activeElement!==inp)return;if(Date.now()-focoEn<600){scrollBase=window.scrollY;return}if(window.scrollY-scrollBase>48)ocultaTeclado();else if(window.scrollY<scrollBase)scrollBase=window.scrollY},{passive:true});
window.addEventListener('wheel',e=>{if(e.deltaY>24)ocultaTeclado()},{passive:true})}})();
let visiblesChollos=60;
function pinta(reset){
if(reset)visiblesChollos=60;
let lista=ofertas;
if(interesesSel.size)lista=lista.filter(o=>[...interesesSel].some(i=>(o.tg||[]).includes('int:'+i)));
/* En Chollos mandan primero las ofertas habituales (marca interna
   pr), en el orden reciente de la fuente: fecha/hora de publicación
   (fh) descendente y posición en la recogida (po) como desempate,
   para que la última publicada sea la primera aunque el catálogo
   venga ordenado por puntuación. Después, el resto del catálogo en
   su orden. Sin nombrar la fuente en la web. */
if(chollosMax)lista=lista.filter(o=>precioEfectivo(o)<=chollosMax);
if(chollosTienda)lista=lista.filter(o=>o.t===chollosTienda);
if(chollosOrden==='menor')lista=[...lista].sort((a,b)=>precioEfectivo(a)-precioEfectivo(b));
else if(chollosOrden==='descuento')lista=[...lista].sort((a,b)=>((rebajaVisible(b)||{}).dto||0)-((rebajaVisible(a)||{}).dto||0));
else{const habituales=lista.filter(o=>o.pr).sort((a,b)=>(b.fh||b.f||'').localeCompare(a.fh||a.f||'')||((a.po??1e9)-(b.po??1e9)));
lista=[...habituales,...lista.filter(o=>!o.pr)]}
document.getElementById('cuenta').textContent=lista.length;document.querySelectorAll('.fcuenta').forEach(fc=>fc.textContent=interesesSel.size?T[lang].res(lista.length):'');
const resto=lista.length-visiblesChollos;
document.getElementById('grid').innerHTML=(lista.slice(0,visiblesChollos).map(o=>tarjetaHtml(o)).join('')||'<p>'+T[lang].sin+'</p>')+(resto>0?'<button type="button" class="ver-mas" onclick="visiblesChollos+=60;pinta()">'+esc(T[lang].verMas(resto))+'</button>':'')}

/* No sé qué regalar por franjas de precio, con barra: el regalo del día de
   cada franja viene precargado al abrir y al cambiar de franja; «Otro»
   da alternativas de la misma franja dentro del presupuesto. */
let presupuesto=50,regaloRandom=null,listaRandom=[],diaActual=null,indiceActualRandom=0,pestana=null,historialRandom=[],paso2=false;
const franjaDe=x=>x<=20?'0-20':x<=50?'20-50':x<=100?'50-100':x<=200?'100-200':'200+';
let franjaActual=franjaDe(presupuesto);
/* Alrededor del precio elegido, no «hasta»: banda estricta 55-100 %
   (50 € → 27,5-50 €, «entre 28 y 50») y 200+ → desde 200 €, sin
   techo. SIN ensanchado ni relleno de «cercanos»: si en la banda y
   categoría hay 3, se muestran 3 (1/3); si hay 0, estado vacío
   honesto con botones. Antes, con <8 en banda se ensanchaba el
   factor (en 200+ eso bajaba el techo 420*factor hasta hacerlo
   imposible) y al final entraban los 60 «más cercanos» de la
   categoría a cualquier precio: así un espresso de 5,69 € salía
   como 1/40 en «desde 200 € + Cocina», donde hay 0 reales. */
const LIMITES_BANDA={'0-20':[0,20],'20-50':[20,50],'50-100':[50,100],'100-200':[100,200],'200+':[200,Infinity]};
const enBanda=(o,fr)=>{const p=precioEfectivo(o),lim=LIMITES_BANDA[fr];return p>lim[0]&&p<=lim[1]};
const NO_REGALABLE=/robot aspirador|aspirador(a|es)?\b|fregona|limpieza del hogar|cepillo de limpieza|cepillo para polvo|\bcables?\b|recambios?|repuestos?|consumibles?|detergente|limpiador|quitamanchas|\btalla\b|casco integral|adaptador|organizador|correa de repuesto|funda de|soporte de pared/i;
const porInteresPara=(o,sel)=>{const util=NO_REGALABLE.test(o.n||'');if(util&&!sel.has('hogar')&&!sel.has('cocina'))return false;return sel.size?[...sel].some(i=>(o.tg||[]).includes('int:'+i)):true};
const poolPara=(fr,sel)=>ofertas.filter(o=>enBanda(o,fr)&&porInteresPara(o,sel));
const poolRandom=()=>poolPara(franjaActual,interesesSel);
/* La pestaña «No sé qué regalar», al estar activa, cambia su texto a
   «Otro regalo ↻» y late: pulsarla de nuevo da el siguiente regalo.
   Al pasar a Chollos vuelve a «No sé qué regalar» y deja de latir. */
function pintaPestanas(){const tr=document.getElementById('tab-random');const tc=document.getElementById('tab-chollos');const tb=document.getElementById('tab-buscar');const activa=pestana==='random';
if(tr){tr.textContent=T[lang].randomTit;tr.setAttribute('aria-label',T[lang].randomTit);tr.title=''}
if(tc)tc.textContent=T[lang].chollosTit;
if(tb)tb.textContent=T[lang].buscarTit}
const hitos=[[20,'0-20','20 €'],[50,'20-50','50 €'],[100,'50-100','100 €'],[200,'100-200','200 €'],[500,'200+','200+ €']];
function pintaPresupuesto(){const c=document.getElementById('hitos');c.innerHTML='';hitos.forEach(([x,fr,etiqueta],i)=>{const b=document.createElement('button');b.type='button';b.className='hito'+(franjaActual===fr?' on':'');b.style.left='calc(15px + (100% - 30px) * '+(i/4)+')';b.setAttribute('aria-label',T[lang].franjas[fr]);b.setAttribute('aria-pressed',franjaActual===fr);const s=document.createElement('span');s.textContent=etiqueta;b.appendChild(s);b.onclick=()=>ponPresupuesto(x);c.appendChild(b)});
const paso=hitos.findIndex(h=>h[1]===franjaActual);const r=document.getElementById('rango');r.value=paso;r.setAttribute('aria-valuetext',T[lang].franjas[franjaActual]);const pool=poolRandom();document.getElementById('rdisp').textContent=T[lang].rdisp(pool.length,LIMITES_BANDA[franjaActual][0],franjaActual==='200+'?0:LIMITES_BANDA[franjaActual][1])}
/* Regalo del día de la combinación elegida: sin filtro manda el general
   del tope; con un interés elegido, el de esa categoría+tope. */
function eligeDia(pool){if(!pool.length)return null;
const claves=interesesSel.size?[...interesesSel].map(i=>i+'|'+franjaActual):[franjaActual];
const ganadores=pool.filter(o=>claves.some(c=>(o.dia||[]).includes(c)));
if(!ganadores.length)return null;
return ganadores.reduce((mejor,o)=>((o.qd||0)>(mejor.qd||0)?o:mejor),ganadores[0])}
function precargaDia(){const pool=poolRandom();diaActual=eligeDia(pool);
const resto=pool.filter(o=>o!==diaActual);
for(let i=resto.length-1;i>0;i--){const j=Math.floor(Math.random()*(i+1));[resto[i],resto[j]]=[resto[j],resto[i]]}
listaRandom=(diaActual?[diaActual,...resto]:resto).slice(0,40);
regaloRandom=listaRandom[0]||null;indiceActualRandom=0;historialRandom=[];
if(regaloRandom)pintaRandomLista(0);else{pintaPestanas();pintaVacioRandom()}}
function ponPresupuesto(x){presupuesto=x;const fr=franjaDe(x);
 if(fr!==franjaActual){franjaActual=fr;pintaPresupuesto();precargaDia()}
 else pintaPresupuesto()}
document.getElementById('rango').oninput=e=>ponPresupuesto(hitos[+e.target.value][0]);
function vacioVerTodos(){interesesSel.clear();pintaIntereses();pinta(true);pintaPresupuesto();refrescaSugerencias()}
function vacioVerFranja(x){presupuesto=x;franjaActual=franjaDe(x);pintaPresupuesto();refrescaSugerencias()}
function pintaVacioRandom(){listaRandom=[];diaActual=null;indiceActualRandom=0;regaloRandom=null;historialRandom=[];document.getElementById('rcuenta').textContent='';const t=T[lang];const cat=interesesSel.size?(t.intereses[[...interesesSel][0]]||''):'';const idx=hitos.findIndex(h=>h[1]===franjaActual);const orden=hitos.map((h,i)=>i).filter(i=>i!==idx).sort((a,b)=>Math.abs(a-idx)-Math.abs(b-idx)||a-b);const alt=orden.find(i=>poolPara(hitos[i][1],interesesSel).length);const btns=(interesesSel.size&&poolPara(franjaActual,new Set()).length?'<button type="button" onclick="vacioVerTodos()">'+esc(t.verTodosBanda)+'</button>':'')+(alt!=null?'<button type="button" class="secundario" onclick="vacioVerFranja('+hitos[alt][0]+')">'+esc(t.probarBanda(t.franjas[hitos[alt][1]]))+'</button>':'');document.getElementById('rres').innerHTML='<div class="rslide"><div class="rvacio"><span class="dado">🎲</span><span>'+esc(t.sinEnBanda(t.franjas[franjaActual],cat))+'</span>'+(btns?'<div class="rvacio-btns">'+btns+'</div>':'')+'</div></div>';sincronizaAuto()}
function indiceRandom(){return Math.min(listaRandom.length-1,Math.max(0,indiceActualRandom))}
function actualizaCuentaRandom(){const c=document.getElementById('rcuenta');if(c)c.textContent=listaRandom.length>=1?(indiceRandom()+1)+' / '+listaRandom.length:''}
/* Carrusel deslizable: sin botones ni avance automático. Sin
   mensaje bajo el carrusel: solo la barra de progreso; el aviso
   superpuesto ya dice que se puede deslizar.
   bloqueaAuto/desbloqueaAuto quedan como no-ops para el resto. */
function pintaAuto(){
const avisoTxt=document.getElementById('r-desliza-aviso-txt');
if(avisoTxt)avisoTxt.textContent=T[lang].deslizaCorto;
const barra=document.getElementById('r-progreso');
if(barra)barra.style.width=listaRandom.length>1?((indiceRandom()+1)/listaRandom.length*100)+'%':'0'}
function sincronizaAuto(){pintaAuto()}
function bloqueaAuto(){}
function desbloqueaAuto(){}
function reiniciaAuto(){pintaAuto()}
/* Al deslizar, la tarjeta centrada manda: contador, progreso,
   realce de la activa y un toque háptico suave al encajar otra. */
/* Aviso superpuesto «Desliza ↓»: parpadea al abrir las
   sugerencias (solo se ve una tarjeta, nada asoma) y NO se quita
   solo ni al tocar: se queda hasta deslizar por primera vez
   (scroll del carrusel, ver abajo).
   No bloquea el gesto: pointer-events:none en CSS. */
function ocultaAvisoDesliza(){
const a=document.getElementById('r-desliza-aviso');if(a)a.hidden=true}
/* Sin memoria entre visitas: el aviso sale en cada entrada a
   sugerencias y solo se quita al deslizar esa vez. Guardarlo en
   localStorage hacía que, tras la primera vez, no saliera nunca
   más, aunque el usuario volviera otro día. */
function muestraAvisoDesliza(){const a=document.getElementById('r-desliza-aviso');
if(!a||listaRandom.length<2){if(a)a.hidden=true;return}
document.getElementById('r-desliza-aviso-txt').textContent=T[lang].deslizaCorto;
a.hidden=false}
/* Difuminado smooth al deslizar: la tarjeta centrada queda nítida
   y a tamaño completo; al alejarse del centro se difumina, baja su
   opacidad y encoge un pelín, de forma continua con el dedo. Solo
   se repintan las cercanas para que el gesto siga ligero. */
function aplicaDifuminadoCarrusel(){const r=document.getElementById('rres');const slides=r.children;
if(!slides.length)return;
if(matchMedia('(prefers-reduced-motion: reduce)').matches){[...slides].forEach(el=>{el.style.filter='';el.style.opacity='';el.style.transform='';delete el.dataset.difuminado});return}
const paso=slides[0].offsetHeight+12;if(!paso)return;
const pos=r.scrollTop/paso;
[...slides].forEach((el,j)=>{const lejos=Math.abs(pos-j)>1.5;
if(lejos&&el.dataset.difuminado==='max')return;
const d=Math.min(1,Math.abs(pos-j));const e=d*d*(3-2*d);
el.style.opacity=(1-.38*e).toFixed(3);
el.style.filter=e<.01?'none':'blur('+(3.2*e).toFixed(2)+'px)';
el.style.transform='scale('+(1-.04*e).toFixed(4)+')';
el.dataset.difuminado=lejos?'max':'cerca'})}
window.addEventListener('resize',aplicaDifuminadoCarrusel,{passive:true});
let tickCarrusel=false;
document.getElementById('rres').addEventListener('scroll',()=>{
if(tickCarrusel)return;tickCarrusel=true;
requestAnimationFrame(()=>{tickCarrusel=false;
const r=document.getElementById('rres');const slides=r.children;
aplicaDifuminadoCarrusel();
if(r.scrollTop>24)ocultaAvisoDesliza();
if(slides.length<2)return;
const paso=slides[0].offsetHeight+12;
const i=Math.min(slides.length-1,Math.max(0,Math.round(r.scrollTop/paso)));
[...slides].forEach((el,j)=>el.classList.toggle('activa',j===i));
if(i!==indiceActualRandom){indiceActualRandom=i;regaloRandom=listaRandom[i]||null;
actualizaCuentaRandom();pintaAuto();
if(paso2&&!matchMedia('(prefers-reduced-motion: reduce)').matches&&navigator.vibrate)navigator.vibrate(5)}})},{passive:true});
/* Siguiente: vibración háptica y el regalo entra con su suspense y
   su animación lenta de siempre. */
function eligeRandom(e,automatico){if(e)e.stopPropagation();const r=document.getElementById('rres');const b=document.getElementById('tab-random');r.classList.remove('pulso');if(b)b.classList.remove('gira');void r.offsetWidth;r.classList.add('pulso');if(b)b.classList.add('gira');if(!automatico&&!matchMedia('(prefers-reduced-motion: reduce)').matches&&navigator.vibrate)navigator.vibrate(8);
if(!listaRandom.length){precargaDia();return}
historialRandom.push(indiceRandom());if(historialRandom.length>100)historialRandom.shift();
indiceActualRandom=(indiceRandom()+1)%listaRandom.length;
regaloRandom=listaRandom[indiceActualRandom];
pintaRandomLista(indiceActualRandom,true,automatico)}
/* Volver al regalo anterior realmente visto (historial), no al
   anterior de la lista: se puede retroceder varias veces seguidas. */
function anteriorRandom(e){if(e)e.stopPropagation();if(!historialRandom.length||!listaRandom.length)return;
const r=document.getElementById('rres');r.classList.remove('pulso');void r.offsetWidth;r.classList.add('pulso');
if(!matchMedia('(prefers-reduced-motion: reduce)').matches&&navigator.vibrate)navigator.vibrate(8);
indiceActualRandom=historialRandom.pop();
regaloRandom=listaRandom[indiceActualRandom];
pintaRandomLista(indiceActualRandom,true,false)}

const FAVS_KEY='merke_favs';
const leeFavs=()=>{try{const f=JSON.parse(localStorage.getItem(FAVS_KEY)||'[]');if(!Array.isArray(f))return[];const vistos=new Set();return f.filter(x=>x&&typeof x.u==='string'&&x.u&&!vistos.has(x.u)&&vistos.add(x.u))}catch(e){return[]}};
const guardaFavs=f=>{try{localStorage.setItem(FAVS_KEY,JSON.stringify(f))}catch(e){}};
const esFav=o=>leeFavs().some(f=>f.u===o.u);
function alternaFav(u){const o=listaRandom.find(x=>x.u===u)||ofertas.find(x=>x.u===u);if(!o)return;
let f=leeFavs();if(f.some(x=>x.u===u))f=f.filter(x=>x.u!==u);
else f.unshift({u:o.u,n:o.n,p:precioEfectivo(o),t:o.t,i:o.i||''});
guardaFavs(f);pintaRandomLista(indiceRandom());pintaFavs()}
function quitaFav(u){guardaFavs(leeFavs().filter(f=>f.u!==u));pintaFavs();if(listaRandom.length)pintaRandomLista(indiceRandom())}
function pintaFavs(){const f=leeFavs();const t=T[lang];const bf=document.getElementById('btn-favs');if(bf){bf.textContent='♥ '+t.guardados+' ('+f.length+')';bf.setAttribute('aria-label',t.guardados+' ('+f.length+')')}const c=document.getElementById('favs');if(!c)return;
c.innerHTML='<div class="favs-cab"><b id="favs-tit">'+esc(t.guardados)+' ('+f.length+')</b><button type="button" class="favs-cerrar" aria-label="'+esc(t.cerrar)+'" onclick="cierraFavs()">✕</button></div>'+(f.length?f.map(x=>{const enCat=ofertas.find(o=>o.u===x.u);const img=x.i||x.img||x.image||x.imageUrl||(enCat&&enCat.i)||'';const foto=img?'<img src="'+esc(urlSegura(img))+'" alt="" loading="lazy" decoding="async" referrerpolicy="no-referrer" onerror="this.parentNode.classList.add(\'sin-foto\');this.remove()">':'<span class="fav-ph" aria-hidden="true">🎁</span>';return '<div class="fav-fila"><div class="fav-foto'+(img?'':' sin-foto')+'">'+foto+'</div><div class="fav-info"><div class="fav-nombre">'+esc(x.n)+'</div><div class="fav-meta">'+esc(x.t||'')+(x.t?' · ':'')+fmt(x.p)+'</div>'+(enCat?'':'<div class="fav-no-disp">'+esc(t.noDisponible)+'</div>')+'</div><div class="fav-acciones"><a class="fav-ver" href="'+esc(urlSegura(x.u))+'" target="_blank" rel="noopener nofollow">'+esc(t.verCorto)+'</a><button type="button" class="fav-quitar" onclick="quitaFav(\''+esc(x.u).replace(/'/g,"\\'")+'\')">'+esc(t.quitar)+'</button></div></div>'}).join(''):'<p>'+esc(t.sinGuardados)+'</p>')}
function cierraFavs(){const f=document.getElementById('favs-fondo');if(!f||f.hidden)return;f.hidden=true;document.body.classList.remove('favs-abierto');const b=document.getElementById('btn-favs');if(b){b.setAttribute('aria-expanded','false');b.focus()}}
function alternaFavs(){const f=document.getElementById('favs-fondo');if(!f)return;if(!f.hidden){cierraFavs();return}pintaFavs();f.hidden=false;document.body.classList.add('favs-abierto');const b=document.getElementById('btn-favs');if(b)b.setAttribute('aria-expanded','true');const x=document.querySelector('.favs-cerrar');if(x)x.focus()}
async function comparteRegalo(u){const o=listaRandom.find(x=>x.u===u);if(!o)return;
const datos={title:o.n,text:o.n+' · '+fmt(precioEfectivo(o))+' · merkemerke',url:o.u};
try{if(navigator.share){await navigator.share(datos);return}}catch(e){return}
try{await navigator.clipboard.writeText(o.u)}catch(e){}
const b=document.getElementById('btn-compartir');if(b){const antes=b.textContent;b.textContent=T[lang].enlaceCopiado;setTimeout(()=>b.textContent=antes,1600)}}
function descartaRegalo(){if(listaRandom.length<2)return;ocultaAvisoDesliza();
const r=document.getElementById('rres');const paso=r.children.length?r.children[0].offsetHeight+12:r.clientHeight;
r.scrollBy({top:paso,behavior:'smooth'})}
function tarjetaRandom(o){const esDia=o===diaActual;
const rvDia=o.h?rebajaVisible(o):null;const dtoDia=(rvDia?rvDia.dto:0)||o.d||0;
const esChollo=esDia||['minimo','iguala','chollazo'].includes(o.b)||dtoDia>=30;
const bannerTxt=esChollo?`<span class="r-chollo">${esc(esDia?'★ '+T[lang].diaBadge:T[lang].chollo)}</span>`:(dtoDia>=10?`<span class="r-chollo suave">${esc(T[lang].buenPrecio)}</span>`:'');
const banner=(bannerTxt||cuponBadgeHtml(o))?`<div class="r-badges">${bannerTxt}${cuponBadgeHtml(o)}</div>`:'';
const rv=o.h?rebajaVisible(o):null;
const ahorro=rv&&rv.dto>=5?`<div class="r-ahorro"><span>${esc(T[lang].antes)} <s>${fmt(o.pa)}</s></span><span class="r-ahorro-dto">−${rv.dto}%</span><strong>${esc(T[lang].ahorras(fmt(rv.ahorro)))}</strong><span class="r-ahorro-origen">${esc(T[lang].ahorroOrigen)}</span></div>`:'';
return `<div class="rslide">${banner}<article class="rcard"><div class="rtop"><div class="rfoto">${esDia?'':badgeHtml(o)}${o.i?`<img src="${esc(urlSegura(o.i))}" alt="${esc(o.n)}" loading="lazy" decoding="async" referrerpolicy="no-referrer" onerror="this.remove()">`:''}</div><div class="rinfo"><h3>${esc(o.n)}</h3><div class="tienda">${esc(o.t)} · ${esc(T[lang].cats[o.c]||o.c)}</div>${fechaOfertaHtml(o)}<div class="fila">${precioHtml(o)}</div>${ahorro}${rv?'':histHtml(o)}</div></div>${cuponHtml(o)}<div class="racciones"><a class="ver ${claseTienda(o.t)}" href="${esc(urlSegura(o.u))}" target="_blank" rel="noopener nofollow">${esc(T[lang].ver(o.t))}</a><div class="r-acciones2"><button type="button" onclick="descartaRegalo()">${esc(T[lang].descartar)}</button><button type="button" class="${esFav(o)?'guardado':''}" aria-pressed="${esFav(o)}" onclick="alternaFav('${esc(o.u).replace(/'/g,"\\'")}')">${esFav(o)?'♥ ':'♡ '}${esc(esFav(o)?T[lang].guardado:T[lang].guardar)}</button><button type="button" id="btn-compartir" onclick="comparteRegalo('${esc(o.u).replace(/'/g,"\\'")}')">${esc(T[lang].compartir)}</button></div></div></article></div>`}
function pintaRandomLista(indice){pintaPestanas();const r=document.getElementById('rres');
indiceActualRandom=Math.min(listaRandom.length-1,Math.max(0,indice||0));
regaloRandom=listaRandom[indiceActualRandom]||null;
r.innerHTML=listaRandom.map(tarjetaRandom).join('');
[...r.children].forEach((el,j)=>el.classList.toggle('activa',j===indiceActualRandom));
const slide=r.children[indiceActualRandom];
if(slide)r.scrollTop=slide.offsetTop-(r.clientHeight-slide.offsetHeight)/2;
aplicaDifuminadoCarrusel();
actualizaCuentaRandom();pintaAuto()}

/* Paso 2 dentro de la web, sin pantalla completa: se oculta el
   paso 1 y las sugerencias ocupan su sitio bajo las pestañas, con
   la cabecera visible. Atrás vuelve al paso 1. */
function pintaFsTit(){const t=T[lang];
const sp=document.getElementById('fs-precio'),sc=document.getElementById('fs-cat');
sp.setAttribute('aria-label',t.pasoPrecio);sc.setAttribute('aria-label',t.pasoCats);
sp.innerHTML=hitos.map(([x,fr])=>'<option value="'+x+'"'+(fr===franjaActual?' selected':'')+'>'+esc(t.franjas[fr])+' ▾</option>').join('');
const catSel=interesesSel.size?[...interesesSel][0]:'';
sc.innerHTML='<option value=""'+(!catSel?' selected':'')+'>'+esc(t.todos)+' ▾</option>'+interesesLista.filter(i=>ofertas.some(o=>(o.tg||[]).includes('int:'+i))).map(i=>'<option value="'+i+'"'+(i===catSel?' selected':'')+'>'+esc(t.intereses[i]||i)+' ▾</option>').join('');
document.getElementById('fs-meta').textContent=t.fsMeta;
}
/* Editar rango/categoría sin salir de sugerencias: se reaplica la
   banda y la lista al momento, sin crear entradas de historial. */
function refrescaSugerencias(){precargaDia();pintaFsTit();
if(listaRandom.length){pintaRandomLista(0);muestraAvisoDesliza()}else ocultaAvisoDesliza();
sincronizaAuto()}
function editaPrecioSugerencias(sel){presupuesto=+sel.value;franjaActual=franjaDe(presupuesto);pintaPresupuesto();refrescaSugerencias()}
function editaCategoriaSugerencias(sel){interesesSel.clear();if(sel.value)interesesSel.add(sel.value);pintaIntereses();pinta(true);pintaPresupuesto();refrescaSugerencias()}
function sugerirRegalos(){precargaDia();
/* Entrada propia en el historial: atrás vuelve a elegir precio y
   categoría dentro de la web, no a la página anterior. */
try{if(!history.state||history.state.merke!=='sugerencias')history.pushState({merke:'sugerencias'},'','#sugerencias')}catch(e){}
paso2=true;document.body.classList.add('paso2');document.getElementById('panel-random').hidden=true;
const fs=document.getElementById('fs');fs.hidden=false;pintaFsTit();
if(!matchMedia('(prefers-reduced-motion: reduce)').matches&&navigator.vibrate)navigator.vibrate(12);
pintaRandomLista(0);sincronizaAuto();muestraAvisoDesliza();window.scrollTo(0,0)}
function cerrarSugerencias(){cierraFavs();if(!paso2)return;ocultaAvisoDesliza();paso2=false;document.body.classList.remove('paso2');
document.getElementById('fs').hidden=true;
if(pestana==='random')document.getElementById('panel-random').hidden=false;
sincronizaAuto()}
function salirSugerencias(){if(paso2&&history.state&&history.state.merke==='sugerencias'){history.back();return}cerrarSugerencias();window.scrollTo(0,0)}
window.addEventListener('popstate',e=>{
if(e.state&&e.state.merke==='sugerencias'){if(!paso2&&pestana==='random')sugerirRegalos();return}
if(paso2){cerrarSugerencias();window.scrollTo(0,0);return}
const p={'#chollos':'chollos','#choll':'chollos','#buscar':'buscar','#busc':'buscar'}[location.hash]||'random';
if(p!==pestana)ponPestana(p)});
document.addEventListener('keydown',e=>{const ff=document.getElementById('favs-fondo');if(ff&&!ff.hidden){if(e.key==='Escape')cierraFavs();return}if(!paso2)return;const r=document.getElementById('rres');const paso=r.children.length?r.children[0].offsetHeight+12:r.clientHeight;if(e.key==='Escape')salirSugerencias();else if(e.key==='ArrowDown'||e.key==='ArrowRight'){e.preventDefault();r.scrollBy({top:paso,behavior:'smooth'})}else if(e.key==='ArrowUp'||e.key==='ArrowLeft'){e.preventDefault();r.scrollBy({top:-paso,behavior:'smooth'})}});
function ponLang(l){lang=l;localStorage.setItem('lang_merkemerke',l);document.documentElement.lang=l;const t=T[l];
document.getElementById('btn-eu').classList.toggle('on',l==='eu');document.getElementById('btn-es').classList.toggle('on',l==='es');
document.getElementById('sub').textContent=t.sub;
document.getElementById('paso-precio').textContent=t.pasoPrecio;
document.getElementById('paso-cats').textContent=t.pasoCats;
document.getElementById('btn-sugerir').innerHTML='<span class="sug-ico" aria-hidden="true">'+ICONOS.regalo+'</span>'+esc(t.sugerir);
pintaFsTit();
document.getElementById('tit-ofertas').textContent=t.titOfertas;actualizaNotaBuscar();
[['ch-orden-tit',t.ordenTit],['ch-precio-tit',t.precioMaxTit],['ch-tienda-tit',t.tiendaTit],['b-orden-tit',t.ordenTit],['b-precio-tit',t.precioMaxTit],['b-tienda-tit',t.tiendaTit]].forEach(([id,txt])=>{const e=document.getElementById(id);if(e)e.textContent=txt});
const ponOps=(id,ops)=>{const sel=document.getElementById(id);if(sel)[...sel.options].forEach((op,i)=>{if(ops[i]!=null)op.textContent=ops[i]})};
ponOps('ch-orden',[t.ordRecientes,t.ordMenor,t.ordDescuento]);ponOps('b-orden',[t.ordRelevancia,t.ordMenor,t.ordMayor]);
ponOps('ch-precio',[t.sinLimite]);ponOps('b-precio',[t.sinLimite]);pintaTiendas();
const bf=document.getElementById('btn-favs');if(bf)bf.textContent='♥ '+t.guardados+' ('+leeFavs().length+')';pintaFavs();document.getElementById('buscar-input').placeholder=t.buscarPh;pintaBuscar();pintaPestanas();pintaPresupuesto();if(listaRandom.length)pintaRandomLista(indiceRandom());else precargaDia();document.getElementById('pie').textContent=t.pie;
pintaIntereses();pinta()}
async function copiar(btn,codigo){bloqueaAuto('cupon',6000);try{await navigator.clipboard.writeText(codigo)}catch(e){const t=document.createElement('textarea');t.value=codigo;document.body.appendChild(t);t.select();document.execCommand('copy');t.remove()}const caja=btn.closest('.cupon-card');btn.textContent=T[lang].copiado;btn.classList.add('copiado');if(caja)caja.classList.add('copiado');setTimeout(()=>{btn.textContent=T[lang].copiar;btn.classList.remove('copiado');if(caja)caja.classList.remove('copiado')},1800)}
function ponPestana(p){if(p==='random'&&pestana==='random'&&!paso2){try{history.replaceState(null,'','#random')}catch(e){}return}ddPermitido=false;ocultaDropdown();if(p!=='random'&&paso2)cerrarSugerencias();pestana=p;document.getElementById('panel-random').hidden=p!=='random'||paso2;document.getElementById('panel-chollos').hidden=p!=='chollos';document.getElementById('panel-buscar').hidden=p!=='buscar';['random','chollos','buscar'].forEach(x=>{const t=document.getElementById('tab-'+x);t.classList.toggle('on',x===p);t.setAttribute('aria-selected',x===p)});pintaPestanas();if(p==='random')desbloqueaAuto('pestana');else bloqueaAuto('pestana');try{history.replaceState(null,'',p==='chollos'?'#chollos':p==='buscar'?'#buscar':'#random')}catch(e){}window.scrollTo(0,0)}
ponLang(lang);
const HASH_ALIAS={'#chollos':'chollos','#choll':'chollos','#buscar':'buscar','#busc':'buscar','#random':'random','#rand':'random'};
ponPestana(HASH_ALIAS[location.hash]||'random');
if(location.hash==='#sugerencias'||location.hash==='#suge')sugerirRegalos();
</script></body></html>
"""


# --- Catálogo acumulativo -------------------------------------------------
# Cada refresco suma productos nuevos a los ya almacenados en vez de
# sustituirlos, pero solo dentro de la última semana: lo que pasa de
# DIAS_MAX_OFERTA se borra de catalogo.json, no se queda acumulado
# ni oculto. Los frescos van primero (precio y fecha de hoy); los
# acumulados recientes que no vuelven a salir se quedan detrás con
# su último precio conocido hasta cumplir la semana. Tope alto para
# que la página siga cargando bien en móvil; al llegar, caen los
# acumulados más antiguos.
CATALOGO = Path(__file__).with_name("catalogo.json")
CATALOGO_MAX = 4000


def _clave_catalogo(o):
    return o.get("id") or o.get("_k") or o.get("u") or (
        (o.get("n") or "").lower() + "|" + (o.get("t") or ""))


def carga_catalogo_previo():
    try:
        datos = json.loads(CATALOGO.read_text(encoding="utf-8"))
        if isinstance(datos, dict):
            datos = datos.get("ofertas") or []
        if isinstance(datos, list) and datos:
            return datos
    except Exception:  # noqa: BLE001 - sin catálogo previo, se siembra
        pass
    try:
        pagina = OUT.read_text(encoding="utf-8")
        i = pagina.index("const ofertas=") + len("const ofertas=")
        ofertas, _ = json.JSONDecoder().raw_decode(pagina[i:])
        return ofertas if isinstance(ofertas, list) else []
    except Exception:  # noqa: BLE001
        return []


def fusiona_catalogo(actuales, previas):
    ahora = datetime.now(ZoneInfo("Europe/Madrid"))
    actuales = filtra_antiguas(actuales, ahora)
    vistos = {_clave_catalogo(o) for o in actuales}
    # Deduplicación conservadora: mismo título normalizado, tienda y
    # precio = misma oferta repetida; ante duda (precio distinto)
    # se conservan ambas.
    def firma(o):
        titulo = re.sub(r"[^a-z0-9]+", " ",
                        (o.get("n") or "").lower()).strip()
        return (titulo, o.get("t"), round(o.get("p") or 0, 2))
    firmas = {firma(o) for o in actuales}
    acumuladas = []
    for o in previas:
        if not isinstance(o, dict):
            continue
        if not oferta_reciente(o, ahora):
            continue  # más de una semana: borrada del catálogo
        if o.get("t") not in TIENDAS_PERMITIDAS or not o.get("u"):
            continue
        if es_ropa(o) and o.get("t") != "Zalando":
            continue  # ropa acumulada de otra tienda: fuera
        if not o.get("n") or not (o.get("p") or 0) > 0:
            continue
        clave = _clave_catalogo(o)
        if clave in vistos or firma(o) in firmas:
            continue
        vistos.add(clave)
        firmas.add(firma(o))
        limpia_o = {k: v for k, v in o.items() if not k.startswith("_")}
        if limpia_o.get("cd") and not cupon_vigente(
                limpia_o, datetime.now(ZoneInfo("Europe/Madrid")).date()):
            for campo in ("cd", "cdt", "cmin", "cdesde", "chasta", "cq"):
                limpia_o.pop(campo, None)
        # Reprocesar con las reglas de hoy: títulos sin precio pegado
        # y categoría/etiquetas corregidas también en acumuladas.
        limpia_o["n"] = limpia(limpia_o["n"])
        limpia_o["c"] = categoria(limpia_o["n"])
        limpia_o["tg"] = etiquetas(limpia_o["n"])
        if limpia_o.get("t") == "Zalando":
            limpia_o["c"] = "Ropa"
            limpia_o["tg"] = sorted(set(limpia_o["tg"]) | {"int:ropa"})
        elif "int:ropa" in limpia_o["tg"]:
            limpia_o["tg"] = [t for t in limpia_o["tg"] if t != "int:ropa"]
        limpia_o.pop("mn", None)  # mínimo viejo: se recalcula en frescas
        limpia_o.pop("dia", None)  # regalo del día viejo: solo frescas de hoy
        limpia_o["m"] = modelo_normalizado(limpia_o["n"])
        limpia_o["q"] = busquedas_de(limpia_o["n"], limpia_o["m"])
        if "pr" not in limpia_o:
            # Catálogo anterior a la marca de prioridad: las tiendas
            # que no son AliExpress solo entran por la fuente habitual,
            # y en AliExpress la foto enlazada distingue el origen
            # (la API sirve sus fotos desde su propio CDN).
            anfitrion = urllib.parse.urlparse(limpia_o.get("i") or "").netloc
            if (limpia_o.get("t") != "AliExpress"
                    or anfitrion == urllib.parse.urlparse(BASE).netloc):
                limpia_o["pr"] = 1
        if limpia_o.get("pr") == 1 and not limpia_o.get("fh") \
                and limpia_o.get("f"):
            # Acumuladas anteriores al campo fh: en la fuente
            # habitual f ya era la fecha de publicación (solo día),
            # así que se deja explícita en fh para todo el catálogo.
            limpia_o["fh"] = limpia_o["f"]
        acumuladas.append(limpia_o)
    acumuladas.sort(key=lambda o: o.get("f") or "", reverse=True)
    total = (actuales + acumuladas)[:CATALOGO_MAX]
    return total, len(total) - len(actuales)


def main():
    ahora = datetime.now(ZoneInfo("Europe/Madrid"))
    ofertas = filtra_antiguas(filtra_ropa(
        [o for o in recoge() if o.get("t") in TIENDAS_PERMITIDAS]), ahora)
    hoy = ahora.date()
    historico = carga_historico()
    if not historico["productos"] or "--sembrar" in sys.argv:
        print(f"Siembra inicial: {siembra(historico, hoy)} observaciones antiguas")
    conteo = distintivos(ofertas, historico, hoy)
    regalos_dia = elige_regalos_del_dia(ofertas, hoy)
    for combinacion, elegida, origen in regalos_dia:
        if "|" not in combinacion:
            print(f"Regalo del día {combinacion} ({origen}): {elegida['n']} — "
                  f"{precio_efectivo(elegida, hoy):.2f} € en {elegida['t']} "
                  f"[id: {elegida['_k']}]")
    print(f"Regalos del día por interés+precio: "
          f"{sum(1 for c, _, _ in regalos_dia if '|' in c)} combinaciones")
    for o in ofertas:
        o["n"] = limpia(o["n"])  # también AliExpress: sin precio/código pegado
        registra(historico, o["_k"], o["n"], o["t"], hoy.isoformat(), o["p"],
                 precio_con_cupon(o, hoy))
        o["id"] = o["_k"]  # ID estable, para la elección manual en JSON
        o["m"] = modelo_normalizado(o["n"])  # modelo normalizado interno
        o["q"] = busquedas_de(o["n"], o["m"])  # índice de búsqueda interno
        for interno in ("_k", "_amb", "_score", "_bajada"):
            o.pop(interno, None)
    guarda_historico(historico)
    catalogo, acumuladas = fusiona_catalogo(ofertas, carga_catalogo_previo())
    CATALOGO.write_text(json.dumps(
        {"actualizado": ahora.isoformat(), "productos": len(catalogo),
         "ofertas": catalogo}, ensure_ascii=False), encoding="utf-8")
    print(f"Catálogo: {len(ofertas)} frescas + {acumuladas} acumuladas "
          f"= {len(catalogo)} productos")
    print(f"Histórico: {len(historico['productos'])} productos; "
          f"distintivos hoy: {dict(conteo) or 'ninguno'}")
    meses = ["enero", "febrero", "marzo", "abril", "mayo", "junio", "julio",
             "agosto", "septiembre", "octubre", "noviembre", "diciembre"]
    fecha = f"{ahora.day} de {meses[ahora.month - 1]} de {ahora.year}, {ahora:%H:%M}"
    pagina = (PLANTILLA
              .replace("__FECHA__", fecha)
              .replace("__OFERTAS__", json.dumps(catalogo, ensure_ascii=False)))
    OUT.write_text(pagina, encoding="utf-8")
    print(f"{OUT}: {len(catalogo)} ofertas, {fecha}")


if __name__ == "__main__":
    sys.exit(main())
