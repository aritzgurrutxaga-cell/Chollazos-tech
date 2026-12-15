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
    """Categoría del producto (sin destinatarios)."""
    t = titulo.lower()
    reglas = [
        ("Juguetes", r"lego|juguete|peluche|muñeca|juego de mesa|puzzle|calendario de adviento"),
        ("Belleza", r"maquillaje|crema|sérum|serum|plancha de pelo|secador|perfume|colonia|afeitadora|maquinilla|cepillo de dientes|masajeador"),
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
    """Etiquetas de interés para los filtros (multiselección)."""
    t = titulo.lower()
    tg = set()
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
    }
    for nombre, patron in intereses.items():
        if re.search(patron, t):
            tg.add("int:" + nombre)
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


# --- Regalos del día por precio máximo -------------------------------------
# Los precios son «hasta»: elegir 50 € significa regalos de hasta 50 €,
# sin mínimo. Un regalo del día por tope (20, 50, 100, 200, 200+): el
# mejor chollo hasta ese precio (puede repetir en varios topes). Encabeza
# el feed vertical de la configuración precio+tags elegida (por defecto
# sin límite y cualquier tag), señalado con banner sutil. La elección es
# automática al regenerar, salvo que regalo_del_dia.json guarde elecciones
# manuales para ese día, que tienen prioridad si siguen bajo el tope.

REGALO_DIA = Path(__file__).with_name("regalo_del_dia.json")
FRANJAS_DIA = (
    # clave, mínimo exclusivo (ninguno: es «hasta»), máximo inclusivo
    ("0-20", None, 20.0),
    ("20-50", None, 50.0),
    ("50-100", None, 100.0),
    ("100-200", None, 200.0),
    ("200+", None, None),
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


INTERESES_DIA = ("deportista", "friki", "motor", "musica", "cocina",
                 "lectura", "gaming", "belleza", "hogar", "tech", "ropa")


def elige_regalos_del_dia(ofertas, hoy):
    """Un regalo del día por tope y por cada interés + tope.

    Marca o["dia"] con las combinaciones ganadoras: la general es la
    clave de franja («20-50») y la de interés es «interes|franja»
    («friki|20-50»). Devuelve [(combinación, oferta, origen)].
    La elección manual de regalo_del_dia.json solo manda en la general.
    """
    manuales = elecciones_manuales(hoy)
    for o in ofertas:
        o["q"] = round(calidad_dia(o, hoy)[0], 2)
    elegidos = []
    ya_elegidos = set()  # general: un regalo distinto por tope
    combinaciones = [(None, clave, minimo, maximo)
                     for clave, minimo, maximo in FRANJAS_DIA]
    combinaciones += [(interes, clave, minimo, maximo)
                      for interes in INTERESES_DIA
                      for clave, minimo, maximo in FRANJAS_DIA]
    for interes, clave, minimo, maximo in combinaciones:
        candidatas = [o for o in ofertas
                      if en_franja(precio_efectivo(o, hoy), minimo, maximo)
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
                      f"{id_manual!r} no está hoy en esa franja; "
                      "se elige automáticamente")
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
<title>MerkeMerke — ideas de regalo al mejor precio</title>
<meta name="description" content="Ideas de regalo con los mejores precios y códigos de descuento, actualizadas a diario.">
<style>
/* MerkeMerke: smartphone primero. La base es el móvil (390px);
   el escritorio es una mejora centrada, no al revés. */
*{box-sizing:border-box;-webkit-tap-highlight-color:transparent}
html{-webkit-text-size-adjust:100%}
body{margin:0;overflow-x:clip;font-family:-apple-system,BlinkMacSystemFont,"Segoe UI",Roboto,Helvetica,Arial,sans-serif;background:#f6f6f4;color:#171717;-webkit-font-smoothing:antialiased}
header{position:relative;padding:10px 16px 6px;background:#fff;border-bottom:1px solid #e5e5e0}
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
.sub{color:#525252;margin:0;font-size:.9rem;text-align:center}
main{padding:10px 10px calc(28px + env(safe-area-inset-bottom))}
.cab{display:flex;align-items:baseline;gap:8px;margin:2px 2px 10px}
h2{margin:0;font-size:1.05rem;font-weight:750;letter-spacing:-.02em}
.cuenta{color:#8a8a8a;font-size:.8rem}
.badge{position:absolute;top:6px;left:6px;z-index:1;padding:3px 7px;border-radius:999px;font-size:.64rem;font-weight:800;letter-spacing:.03em;color:#fff}
.badge.minimo,.badge.iguala{background:#15803d}
.badge.chollazo{background:#e11d48}
.badge.casi{background:#fde68a;color:#92400e}
.badge.bajada{background:#64748b}
.card.minimo,.card.iguala{border-color:#15803d;box-shadow:0 0 0 1px #15803d}
.card.chollazo{border-color:#e11d48;box-shadow:0 0 0 1px #e11d48}
.card.casi{border-color:#d97706}
.hist{overflow-wrap:break-word;color:#737373;font-size:.7rem;line-height:1.4;margin:-2px 0 8px}
/* Feed vertical: una tarjeta por fila, foto a la izquierda */
.grid{display:flex;flex-direction:column;gap:10px}
.card{background:#fff;border:1px solid #e5e5e0;border-radius:16px;padding:10px;display:flex;gap:12px;min-width:0;overflow:hidden}
.card.dia{border-color:#f3c2c2;background:#fffafa}
.foto{position:relative;flex:none;width:128px;min-height:150px;border-radius:12px;background:#fafafa;display:flex;align-items:center;justify-content:center;font-size:1.6rem;color:#bbb;overflow:hidden}
.info{flex:1;min-width:0;display:flex;flex-direction:column}
.foto img{position:absolute;inset:0;width:100%;height:100%;object-fit:contain;background:#fff;padding:5px}
.card h3{overflow-wrap:break-word;margin:0 0 4px;font-size:.95rem;font-weight:600;color:#262626;line-height:1.3;min-height:2.6em;display:-webkit-box;-webkit-line-clamp:2;-webkit-box-orient:vertical;overflow:hidden}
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
@media(min-width:600px){main{padding-left:16px;padding-right:16px}.foto{width:168px;min-height:170px}}
/* Escritorio: centrado y digno, sin mandar */
@media(min-width:900px){
 header{padding:26px 16px 18px;text-align:center}
 .bar{justify-content:center}
 .lang{position:absolute;top:18px;left:20px;flex:none}
 .espacio{display:none}
 .mark{width:34px;height:34px}
 h1{font-size:1.7rem}
 .sub{font-size:.95rem}
 main{max-width:820px;margin:auto;padding:16px 16px 44px}
 .card{padding:12px}
 .card h3{font-size:1rem}
}

/* Regalo del día: banner sutil en la primera tarjeta del feed */
.dia-banner{align-self:flex-start;background:#fef2f2;color:#b91c1c;border:1px solid #fecaca;font-weight:700;letter-spacing:.08em;padding:3px 9px;border-radius:999px;font-size:.68rem;line-height:1.35;margin-bottom:6px}
/* Configuración muy rápida, fija arriba al hacer scroll vertical:
   primero precio (sin límite por defecto), luego tags (cualquiera). */
.config{position:sticky;top:0;z-index:20;background:rgba(246,246,244,.94);backdrop-filter:blur(8px);margin:-10px -10px 12px;padding:10px;border-bottom:1px solid #e5e5e0}
.config-fila{display:flex;align-items:center;gap:8px}
.config-fila+.config-fila{margin-top:6px}
.config-etq{flex:none;width:52px;font-size:.74rem;font-weight:750;color:#525252}
.chips{display:flex;gap:6px;overflow-x:auto;padding:2px 0;scrollbar-width:none;-webkit-overflow-scrolling:touch}
.chips::-webkit-scrollbar{display:none}
.chips button{flex:none;min-height:36px;padding:5px 12px;border-radius:999px;border:1px solid #d6d6d0;background:#fff;color:#404040;cursor:pointer;font-size:.8rem;font-family:inherit;white-space:nowrap}
.chips button:active{transform:scale(.96)}
.chips button.on{background:#c81e1e;border-color:#c81e1e;color:#fff;font-weight:700}
.aviso{color:#92400e;background:#fffbeb;border:1px solid #fde68a;border-radius:10px;padding:8px 10px;font-size:.8rem;margin:0 0 10px}
@media(min-width:900px){.config{margin:-16px -16px 16px;padding:12px 16px}}
</style></head><body>
<header><div class="bar"><div class="lang"><button id="btn-eu" onclick="ponLang('eu')">EU</button><span>|</span><button id="btn-es" onclick="ponLang('es')">ES</button></div><div class="logo"><div class="mark">m</div><h1>merke<span>merke</span></h1></div><div class="espacio"></div></div>
<p class="sub" id="sub"></p>
</header>
<main>
<section class="config" aria-label="Configuración">
<div class="config-fila"><span class="config-etq" id="etq-precio"></span><div class="chips" id="precios" role="group"></div></div>
<div class="config-fila"><span class="config-etq" id="etq-tags"></span><div class="chips" id="intereses" role="group"></div></div>
</section>
<div class="cab"><h2 id="tit-ofertas"></h2><span class="cuenta" id="cuenta"></span></div>
<p class="aviso" id="aviso" hidden></p>
<div class="grid" id="grid"></div>
</main>
<footer id="pie"></footer>
<script>
const ofertas=__OFERTAS__;
const cupones=[["SNNES02","SNES02",2,19],["SNNES07","SNES07",7,59],["SNNES13","SNES13",13,109],["SNNES29","SNES29",29,239],["SNNES39","SNES39",39,329]];
let lang=localStorage.getItem('lang_merkemerke')||'es';
const T={
es:{sub:'Ideas de regalo al mejor precio',cupon:(dto,min)=>'Cupón AliExpress: <span class="dto">−'+dto+' €</span> desde '+min+' €',final:'Con cupón:',estimado:'estimado, solo productos Promo hasta el 18 dic',falta:(falta,dto)=>'Añade '+falta+' y usa el cupón de −'+dto+' €',titOfertas:'Regalos de hoy',diaBadge:'REGALO DEL DÍA',franjas:{'0-20':'hasta 20 €','20-50':'hasta 50 €','50-100':'hasta 100 €','100-200':'hasta 200 €','200+':'200 € +'},randomTit:'🎲 Regalo random',sorprendeme:'Sorpréndeme',otro:'🎲 Otro',rdisp:n=>n+' regalos hasta este precio',respaldo:'Sin nada en esa categoría hasta este precio · mostrando los más cercanos por precio',sinRandom:'Ningún regalo hasta este precio. Sube el presupuesto.',randomVacio:'Tu regalo aparecerá aquí',sin:'Sin resultados.',res:n=>n+' regalos',pie:'MerkeMerke.com · Los precios y cupones pueden caducar o agotarse sin aviso.',ver:t=>'Ver en '+t,desde:min=>'en compras desde '+min+' €',siNo:alt=>'Si no entra, prueba '+alt,copiar:'Copiar',copiado:'¡Copiado! ✓',badge:{minimo:'MÍNIMO VISTO',iguala:'IGUALA SU MÍNIMO',chollazo:'CHOLLAZO',casi:'CASI MÍNIMO',bajada:x=>'BAJADA −'+x+'%'},habitual:'Habitual',minimoVisto:'Mínimo visto',meses:['ene','feb','mar','abr','may','jun','jul','ago','sep','oct','nov','dic'],intereses:{deportista:'Deportista',friki:'Friki',motor:'Motor',musica:'Música',cocina:'Cocina',lectura:'Lectura',gaming:'Gaming',belleza:'Belleza',hogar:'Hogar',tech:'Tech',ropa:'Ropa'},cats:{Juguetes:'Juguetes',Belleza:'Belleza',Hogar:'Hogar',Tech:'Tech',Ropa:'Ropa',Deporte:'Deporte'}},
eu:{sub:'Opari ideiak preziorik onenean',cupon:(dto,min)=>'AliExpress kupoia: <span class="dto">−'+dto+' €</span> '+min+' €-tik gora',final:'Kupoiarekin:',estimado:'gutxi gorabehera, Promo produktuak bakarrik abenduaren 18ra arte',falta:(falta,dto)=>'Gehitu '+falta+' eta erabili −'+dto+' €-ko kupoia',titOfertas:'Gaurko opariak',diaBadge:'EGUNEKO OPARIA',franjas:{'0-20':'20 € arte','20-50':'50 € arte','50-100':'100 € arte','100-200':'200 € arte','200+':'200 € +'},randomTit:'🎲 Ausazko oparia',sorprendeme:'Harritu nazazu',otro:'🎲 Beste bat',rdisp:n=>n+' opari prezio honetara arte',respaldo:'Kategoria horretan ezer ez prezio honetara arte · preziotik hurbilenak erakusten',sinRandom:'Oparirik ez prezio honetara arte. Igo aurrekontua.',randomVacio:'Zure oparia hemen agertuko da',sin:'Emaitzarik ez.',res:n=>n+' opari',pie:'MerkeMerke.com · Prezioak eta kupoiak abisurik gabe iraungi edo agortu daitezke.',ver:t=>'Ikusi '+t+'(e)n',desde:min=>min+' €-tik gorako erosketetan',siNo:alt=>'Sartzen ez bada, probatu '+alt,copiar:'Kopiatu',copiado:'Kopiatuta! ✓',badge:{minimo:'IKUSITAKO MINIMOA',iguala:'MINIMOA BERDINTZEN DU',chollazo:'ESKAINTZA HANDIA',casi:'IA MINIMOA',bajada:x=>'JAITSIERA −'+x+'%'},habitual:'Ohikoa',minimoVisto:'Ikusitako minimoa',meses:['urt','ots','mar','api','mai','eka','uzt','abu','ira','urr','aza','abe'],intereses:{deportista:'Kirolaria',friki:'Friki',motor:'Motorra',musika:'Musika',cocina:'Sukaldea',lectura:'Irakurketa',gaming:'Gaming',belleza:'Edertasuna',hogar:'Etxea',tech:'Tech',ropa:'Arropa'},cats:{Juguetes:'Jostailuak',Belleza:'Edertasuna',Hogar:'Etxea',Tech:'Tech',Ropa:'Arropa',Deporte:'Kirola'}}
};
Object.assign(T.es,{etqPrecio:'Precio',etqTags:'Gustos',sinLimite:'Sin límite',cualquiera:'Cualquiera',hasta:x=>'hasta '+x+' €',mas200:'200 € +'});Object.assign(T.eu,{etqPrecio:'Prezioa',etqTags:'Gustuak',sinLimite:'Mugarik gabe',cualquiera:'Edozein',hasta:x=>x+' € arte',mas200:'200 € +'});
const interesesLista=["deportista","friki","motor","musica","cocina","lectura","gaming","belleza","hogar","tech","ropa"];
const interesesSel=new Set();
/* Configuración: precio «hasta» (null = sin límite, por defecto;
   '200+' = más de 200) y tags (vacío = cualquiera, por defecto). */
let precioSel=null;
const opcionesPrecio=[null,20,50,100,200,'200+'];
const etiquetaPrecio=x=>x===null?T[lang].sinLimite:x==='200+'?T[lang].mas200:T[lang].hasta(x);
function pintaPrecios(){const c=document.getElementById('precios');c.innerHTML='';opcionesPrecio.forEach(x=>{const b=document.createElement('button');b.type='button';b.textContent=etiquetaPrecio(x);b.setAttribute('aria-pressed',precioSel===x);if(precioSel===x)b.className='on';b.onclick=()=>{precioSel=x;pintaPrecios();pinta();window.scrollTo({top:0,behavior:'smooth'})};c.appendChild(b)})}
function pintaIntereses(){const c=document.getElementById('intereses');c.innerHTML='';
const cualquiera=document.createElement('button');cualquiera.type='button';cualquiera.textContent=T[lang].cualquiera;cualquiera.setAttribute('aria-pressed',!interesesSel.size);if(!interesesSel.size)cualquiera.className='on';cualquiera.onclick=()=>{interesesSel.clear();pintaIntereses();pinta()};c.appendChild(cualquiera);
interesesLista.filter(i=>ofertas.some(o=>(o.tg||[]).includes('int:'+i))).forEach(i=>{const b=document.createElement('button');b.type='button';b.textContent=T[lang].intereses[i]||i;b.setAttribute('aria-pressed',interesesSel.has(i));if(interesesSel.has(i))b.className='on';b.onclick=()=>{interesesSel.has(i)?interesesSel.delete(i):interesesSel.add(i);pintaIntereses();pinta()};c.appendChild(b)})}
const fmt=n=>n.toLocaleString(lang==='eu'?'eu-ES':'es-ES',{style:'currency',currency:'EUR'});
const esc=s=>s.replace(/[&<>"']/g,m=>({'&':'&amp;','<':'&lt;','>':'&gt;','"':'&quot;',"'":'&#39;'}[m]));
function badgeHtml(o){if(!o.b)return'';const txt=o.b==='bajada'?T[lang].badge.bajada(o.bd||0):T[lang].badge[o.b];return `<span class="badge ${o.b}">${esc(txt)}</span>`}
function fechaCorta(iso){if(!iso)return'';const[a,m,d]=iso.split('-');return (+d)+' '+T[lang].meses[+m-1]}
function histHtml(o){const partes=[];if(o.h)partes.push(T[lang].habitual+' '+fmt(o.h)+(o.d>0?' · −'+o.d+'%':''));if(o.m)partes.push(T[lang].minimoVisto+': '+fmt(o.m)+' · '+fechaCorta(o.mf));return partes.length?`<div class="hist">${esc(partes.join(' · '))}</div>`:''}
const cuponesVigentes=new Date()<=new Date('2026-12-18T23:59:59');
function cuponHtml(o){if(!cuponesVigentes||o.t!=='AliExpress')return'';
const aplicables=cupones.filter(c=>o.p>=c[3]);
if(!aplicables.length){const [c,alt,dto,min]=cupones[0];return `<div class="cupon-card" title="${esc(T[lang].falta(fmt(min-o.p),dto)+' · '+T[lang].siNo(alt))}"><span class="dto">−${dto}€</span> <span class="codigo">${c}</span><button class="copiar" onclick="copiar(this,'${c}')">${T[lang].copiar}</button></div>`}
const [c,alt,dto,min]=aplicables[aplicables.length-1];
return `<div class="cupon-card" title="${esc(T[lang].estimado+' · '+T[lang].siNo(alt))}"><span class="dto">−${dto}€</span> <span class="codigo">${c}</span> <span class="final">→${Math.round(Math.max(o.p-dto,0))}€</span><button class="copiar" onclick="copiar(this,'${c}')">${T[lang].copiar}</button></div>`}
const precioEfectivo=o=>{if(!cuponesVigentes||o.t!=='AliExpress')return o.p;const a=cupones.filter(c=>o.p>=c[3]);return a.length?Math.max(o.p-a[a.length-1][2],0):o.p};
const enPrecio=o=>precioSel===null||(precioSel==='200+'?precioEfectivo(o)>200:precioEfectivo(o)<=precioSel);
const conTags=o=>!interesesSel.size||[...interesesSel].some(i=>(o.tg||[]).includes('int:'+i));
const claveFranja=()=>precioSel===null||precioSel==='200+'?'200+':precioSel<=20?'0-20':precioSel<=50?'20-50':precioSel<=100?'50-100':'100-200';
/* Regalo del día de la combinación precio+tags: sin tags manda el
   general del tope; con tags, el de esa categoría+tope (con varios,
   el mejor de los ganadores). Si ninguno está marcado en el pool
   (p. ej. más de 200), manda el de mayor calidad del pool. */
function eligeDia(pool){if(!pool.length)return null;
const claves=interesesSel.size?[...interesesSel].map(i=>i+'|'+claveFranja()):[claveFranja()];
const ganadores=pool.filter(o=>claves.some(c=>(o.dia||[]).includes(c)));
const base=ganadores.length?ganadores:pool;
return base.reduce((mejor,o)=>((o.q||0)>(mejor.q||0)?o:mejor),base[0])}
function tarjeta(o,esDia){return `<article class="card ${o.b||''}${esDia?' dia':''}"><div class="foto">${esDia?'':badgeHtml(o)}📦${o.i?`<img src="${esc(o.i)}" alt="${esc(o.n)}" loading="lazy" decoding="async" referrerpolicy="no-referrer" onerror="this.remove()">`:''}</div><div class="info">${esDia?`<div class="dia-banner">★ ${esc(T[lang].diaBadge)}</div>`:''}<h3>${esc(o.n)}</h3><div class="tienda">${esc(o.t)} · ${esc(T[lang].cats[o.c]||o.c)}</div><div class="fila"><span class="precio">${fmt(o.p)}</span></div>${histHtml(o)}${cuponHtml(o)}<a class="ver" href="${esc(o.u)}" target="_blank" rel="noopener nofollow">${esc(T[lang].ver(o.t))}</a></div></article>`}
function pinta(){
let lista=ofertas.filter(o=>enPrecio(o)&&conTags(o));
let respaldo=false;
if(!lista.length){
/* Sin nada en esa combinación: los de precio inferior más cercanos
   al tope (o los más cercanos por encima si es 200+), avisando. */
respaldo=true;
lista=ofertas.filter(enPrecio).sort((a,b)=>precioSel==='200+'?precioEfectivo(a)-precioEfectivo(b):precioEfectivo(b)-precioEfectivo(a));
if(!lista.length)lista=[...ofertas].sort((a,b)=>precioEfectivo(a)-precioEfectivo(b))}
const dia=respaldo?null:eligeDia(lista);
const ordenada=dia?[dia,...lista.filter(o=>o!==dia)]:lista;
document.getElementById('cuenta').textContent=T[lang].res(ordenada.length);
const aviso=document.getElementById('aviso');aviso.hidden=!respaldo;aviso.textContent=respaldo?T[lang].respaldo:'';
document.getElementById('grid').innerHTML=ordenada.map(o=>tarjeta(o,o===dia)).join('')||'<p>'+T[lang].sin+'</p>'}

function ponLang(l){lang=l;localStorage.setItem('lang_merkemerke',l);document.documentElement.lang=l;const t=T[l];
document.getElementById('btn-eu').classList.toggle('on',l==='eu');document.getElementById('btn-es').classList.toggle('on',l==='es');
document.getElementById('sub').textContent=t.sub;
document.getElementById('etq-precio').textContent=t.etqPrecio;document.getElementById('etq-tags').textContent=t.etqTags;
document.getElementById('tit-ofertas').textContent=t.titOfertas;document.getElementById('pie').textContent=t.pie;
pintaPrecios();pintaIntereses();pinta()}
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
    regalos_dia = elige_regalos_del_dia(ofertas, hoy)
    for combinacion, elegida, origen in regalos_dia:
        if "|" not in combinacion:
            print(f"Regalo del día {combinacion} ({origen}): {elegida['n']} — "
                  f"{precio_efectivo(elegida, hoy):.2f} € en {elegida['t']} "
                  f"[id: {elegida['_k']}]")
    print(f"Regalos del día por interés+precio: "
          f"{sum(1 for c, _, _ in regalos_dia if '|' in c)} combinaciones")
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
