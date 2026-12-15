#!/usr/bin/env python3
"""Regenera index.html con las ofertas actuales de nolodejesescapar.com.

Solo recoge datos de oferta (producto, precio orientativo del título,
tienda probable y enlace a la ficha fuente). No copia descripciones
ni imágenes. Prueba, en orden: RSS, API REST de WordPress y portada.
"""
import html
import json
import re
import sys
import urllib.error
import urllib.parse
import urllib.request
import xml.etree.ElementTree as ET
from datetime import datetime
from pathlib import Path
from zoneinfo import ZoneInfo

BASE = "https://nolodejesescapar.com"
UA = {"User-Agent": "ChollazosTech/1.0 (+https://aritzgurrutxaga-cell.github.io/Chollazos-tech/)"}
OUT = Path(__file__).with_name("index.html")
MAX_OFERTAS = 60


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
    t = titulo.lower()
    reglas = [
        ("Móviles", r"redmi|iphone|pixel|galaxy|poco|smartphone|móvil|oneplus|nothing phone"),
        ("TV", r"smart tv|televisor|\btv\b|qled|oled.*pulgadas"),
        ("Audio", r"auricular|altavoz|barra de sonido|airpods|buds"),
        ("Informática", r"portátil|monitor|ssd|teclado|ratón|mini pc|ordenador|tablet|ipad"),
        ("Gaming", r"nintendo|playstation|ps5|xbox|consola|lego|videojuego|cockpit"),
        ("Hogar", r"robot|aspirador|freidora|calefactor|hidrolimpiadora|enchuf|limpiacristales|cadenas de nieve"),
        ("Movilidad", r"patinete|bicicleta|ebike|scooter"),
        ("Wearables", r"smartwatch|reloj|pulsera|airtag|gafas"),
    ]
    for nombre, patron in reglas:
        if re.search(patron, t):
            return nombre
    return "Tecnología"



def limpia_afiliacion(url):
    u = urllib.parse.urlparse(url)
    qs = {k: v for k, v in urllib.parse.parse_qs(u.query).items()
          if k not in ("tag", "linkCode", "awc", "origin")
          and not k.startswith(("utm_", "sv_", "sv1"))}
    return urllib.parse.urlunparse(u._replace(query=urllib.parse.urlencode(qs, doseq=True)))


def resuelve_redireccion(url):
    class SinRedireccion(urllib.request.HTTPRedirectHandler):
        def redirect_request(self, *args, **kwargs):
            return None
    try:
        req = urllib.request.Request(url, headers=UA, method="GET")
        with urllib.request.build_opener(SinRedireccion).open(req, timeout=15) as r:
            return r.headers.get("Location", "") or url
    except urllib.error.HTTPError as e:
        return e.headers.get("Location", "") or url
    except Exception:
        return url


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
        for hijo in item:
            if hijo.tag.endswith("}encoded"):
                contenido = hijo.text or ""
        ofertas.append((titulo, enlace_tienda(contenido), fecha, cats))
    return ofertas


def desde_wp_api():
    if not robots_permite("/wp-json/"):
        return []
    datos = json.loads(get(BASE + "/wp-json/wp/v2/posts?per_page=50&_fields=title,link,date,content"))
    return [(d["title"]["rendered"], enlace_tienda(d.get("content", {}).get("rendered", "")), d.get("date", ""), "") for d in datos]


def desde_portada():
    pagina = get(BASE + "/")
    vistos, ofertas = set(), []
    for enlace, titulo in re.findall(
            r'href="(https://nolodejesescapar\.com/[^"#]+/)"[^>]*>(?:<[^>]+>)*\s*([^<]{10,})', pagina):
        titulo = html.unescape(titulo).strip()
        if enlace in vistos or "€" not in titulo:
            continue
        vistos.add(enlace)
        ofertas.append((titulo, "", "", ""))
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
        for titulo, enlace, fecha, cats in crudas:
            p = precio(titulo)
            if p is None or not enlace:
                continue
            ofertas.append({
                "n": limpia(titulo), "c": categoria(titulo),
                "t": tienda(enlace, titulo, cats), "p": p, "u": enlace,
                "f": fecha[:10],
            })
        if ofertas:
            print(f"Fuente usada: {nombre} ({len(ofertas)} ofertas con precio)")
            return ofertas[:MAX_OFERTAS]
        errores.append(f"{nombre}: sin ofertas con precio")
    raise SystemExit("No se pudieron recoger ofertas. " + "; ".join(errores))


PLANTILLA = """<!DOCTYPE html><html lang="es"><head><meta charset="utf-8"><meta name="viewport" content="width=device-width,initial-scale=1">
<title>Chollazos tech — ofertas agresivas de móviles y tecnología</title>
<meta name="description" content="Ofertas agresivas de móviles y tecnología en España y códigos de descuento de AliExpress, actualizados a diario.">
<style>
*{box-sizing:border-box}body{margin:0;font-family:system-ui,-apple-system,Segoe UI,Roboto,sans-serif;background:#0f172a;color:#e2e8f0}
header{padding:28px 16px 12px;text-align:center}h1{margin:0;font-size:2rem}h1 span{color:#facc15}
.sub{color:#94a3b8;margin:6px 0}.fecha{color:#64748b;font-size:.85rem}
main{max-width:900px;margin:auto;padding:12px 16px 40px}
input{width:100%;padding:12px;border-radius:12px;border:1px solid #334155;background:#1e293b;color:#fff;font-size:1rem}
.filtros{display:flex;gap:8px;flex-wrap:wrap;margin:12px 0}
.filtros button{padding:8px 14px;border-radius:999px;border:1px solid #334155;background:#1e293b;color:#e2e8f0;cursor:pointer}
.filtros button.on{background:#facc15;color:#111;border-color:#facc15;font-weight:700}
.grid{display:grid;grid-template-columns:repeat(auto-fill,minmax(240px,1fr));gap:12px}
.card{background:#1e293b;border:1px solid #334155;border-radius:16px;padding:16px}
.card h3{margin:0 0 8px;font-size:1rem}.tienda{color:#94a3b8;font-size:.85rem}
.precio{font-size:1.6rem;font-weight:800;color:#facc15}
a.ver{display:inline-block;margin-top:10px;background:#facc15;color:#111;font-weight:700;padding:9px 16px;border-radius:10px;text-decoration:none}
h2{margin:32px 0 12px}.cupon{display:flex;justify-content:space-between;align-items:center;background:#1e293b;border:1px dashed #facc15;border-radius:14px;padding:14px 16px;margin-bottom:10px}
.codigo{font-family:monospace;font-size:1.2rem;font-weight:800;color:#facc15}
.copiar{background:#facc15;border:0;color:#111;font-weight:700;padding:9px 14px;border-radius:10px;cursor:pointer}
footer{color:#64748b;text-align:center;padding:20px;font-size:.85rem}footer a{color:#94a3b8}
</style></head><body>
<header><h1>🔥 Chollazos <span>tech</span></h1>
<p class="sub">Ofertas agresivas de móviles y tecnología en España</p>
<p class="fecha">Actualizado: __FECHA__ · El precio final y la disponibilidad se confirman en la tienda.</p></header>
<main>
<input id="busca" type="search" placeholder="Buscar móvil, auriculares, consola…">
<div class="filtros" id="filtros"></div>
<div class="grid" id="grid"></div>
<h2>🎟️ Códigos AliExpress — Ofertas de Nieve (15–18 dic)</h2>
<div id="cupones"></div>
<p class="fecha">Válidos en pedidos enviados a España, productos con etiqueta Promo. Introduce el código antes de pagar y comprueba su vigencia.</p>
</main>
<footer>Chollazos tech · Los precios y cupones pueden caducar o agotarse sin aviso.</footer>
<script>
const ofertas=__OFERTAS__;
const cupones=[["SNNES02","2 € desde 19 €"],["SNNES07","7 € desde 59 €"],["SNNES13","13 € desde 109 €"],["SNNES29","29 € desde 239 €"],["SNNES39","39 € desde 329 €"]];
let cat="Todo";
const cats=["Todo",...new Set(ofertas.map(o=>o.c))];
const f=document.getElementById('filtros');
cats.forEach(c=>{const b=document.createElement('button');b.textContent=c;if(c===cat)b.className='on';b.onclick=()=>{cat=c;[...f.children].forEach(x=>x.classList.toggle('on',x.textContent===c));pinta()};f.appendChild(b)});
const fmt=n=>n.toLocaleString('es-ES',{style:'currency',currency:'EUR'});
const esc=s=>s.replace(/[&<>"']/g,m=>({'&':'&amp;','<':'&lt;','>':'&gt;','"':'&quot;',"'":'&#39;'}[m]));
function pinta(){const q=document.getElementById('busca').value.toLowerCase();
document.getElementById('grid').innerHTML=ofertas.filter(o=>(cat==='Todo'||o.c===cat)&&o.n.toLowerCase().includes(q))
.map(o=>`<article class="card"><h3>${esc(o.n)}</h3><div class="tienda">${esc(o.t)} · ${esc(o.c)}</div><div><span class="precio">${fmt(o.p)}</span></div><a class="ver" href="${esc(o.u)}" target="_blank" rel="noopener nofollow">Ver en ${esc(o.t)}</a></article>`).join('')||'<p>Sin resultados.</p>'}
document.getElementById('busca').oninput=pinta;pinta();
document.getElementById('cupones').innerHTML=cupones.map(([c,d])=>`<div class="cupon"><div><div class="codigo">${c}</div><div class="tienda">${d}</div></div><button class="copiar" onclick="navigator.clipboard.writeText('${c}');this.textContent='¡Copiado!'">Copiar</button></div>`).join('');
</script></body></html>
"""


def main():
    ofertas = recoge()
    ahora = datetime.now(ZoneInfo("Europe/Madrid"))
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
