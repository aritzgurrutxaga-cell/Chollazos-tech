#!/usr/bin/env python3
"""Regenera index.html con las ofertas actuales de nolodejesescapar.com.

Recoge datos de oferta (producto, precio orientativo del título, tienda
y enlace a la tienda) y enlaza la foto destacada del producto. No copia
descripciones. Prueba, en orden: API REST de WordPress, RSS y portada.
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
    t = titulo.lower()
    reglas = [
        ("Ropa", r"camiseta|pantalón|pantalon|zapatillas|zapatos|chaqueta|abrigo|vestido|falda|sudadera|jersey|calcetines|ropa interior|sujetador|bikini|bañador|gorra|bufanda|guantes|mochila|bolso|monedero|cartera|gafas de sol"),
        ("Regalos", r"lego|juguete|peluche|muñeca|juego de mesa|puzzle|perfume|colonia|ramo|flores|chocolate|vino|cerveza|calendario de adviento"),
        ("Belleza", r"afeitadora|maquinilla|cepillo de dientes|secador|plancha de pelo|crema|sérum|serum|maquillaje|masajeador"),
        ("Deporte", r"cuerda para saltar|mancuernas|pesas|yoga|esterilla|balón|balon|raqueta|tienda de campaña|senderismo|camping"),
        ("Móviles", r"redmi|iphone|pixel|galaxy|poco|smartphone|móvil|oneplus|nothing phone"),
        ("TV", r"smart tv|televisor|\btv\b|qled|oled.*pulgadas"),
        ("Audio", r"auricular|altavoz|barra de sonido|airpods|buds"),
        ("Informática", r"portátil|monitor|ssd|teclado|ratón|mini pc|ordenador|tablet|ipad"),
        ("Gaming", r"nintendo|playstation|ps5|xbox|consola|videojuego|cockpit"),
        ("Hogar", r"robot|aspirador|freidora|calefactor|hidrolimpiadora|enchuf|limpiacristales|cadenas de nieve|cama|colchón|sofá|silla|mesa|lámpara|taladro|herramienta|pistola de aire"),
        ("Movilidad", r"patinete|bicicleta|ebike|scooter"),
        ("Wearables", r"smartwatch|reloj|pulsera|airtag"),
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
            ofertas.append({
                "n": limpia(titulo), "c": categoria(titulo),
                "t": tienda(enlace, titulo, cats), "p": p, "u": enlace,
                "f": fecha[:10], "i": imagen,
            })
        if ofertas:
            print(f"Fuente usada: {nombre} ({len(ofertas)} ofertas con precio)")
            return ofertas[:MAX_OFERTAS]
        errores.append(f"{nombre}: sin ofertas con precio")
    raise SystemExit("No se pudieron recoger ofertas. " + "; ".join(errores))


PLANTILLA = """<!DOCTYPE html><html lang="es"><head><meta charset="utf-8"><meta name="viewport" content="width=device-width,initial-scale=1">
<title>MerkeMerke — chollos de tecnología, ropa, hogar y regalos</title>
<meta name="description" content="Chollos de tecnología, ropa, hogar y regalos, y códigos de descuento de AliExpress, actualizados a diario.">
<style>
*{box-sizing:border-box}
body{margin:0;font-family:system-ui,-apple-system,Segoe UI,Roboto,sans-serif;background:#fff8f0;color:#334155}
header{padding:30px 16px 18px;text-align:center;background:linear-gradient(135deg,#fff1d6,#ffe4ec 55%,#dff6f1)}
h1{margin:0;font-size:2.1rem;color:#1e293b}h1 span{color:#f43f5e}
.sub{color:#64748b;margin:6px 0}.fecha{color:#94a3b8;font-size:.85rem}
main{max-width:960px;margin:auto;padding:16px 16px 44px}
input{width:100%;padding:13px 16px;border-radius:999px;border:2px solid #fde68a;background:#fff;color:#1e293b;font-size:1rem;box-shadow:0 2px 10px rgba(251,191,36,.15)}
input:focus{outline:2px solid #fbbf24;border-color:#fbbf24}
.filtros{display:flex;gap:8px;flex-wrap:wrap;margin:14px 0}
.filtros button{padding:8px 15px;border-radius:999px;border:2px solid #e2e8f0;background:#fff;color:#475569;cursor:pointer;font-size:.95rem}
.filtros button.on{background:#f43f5e;color:#fff;border-color:#f43f5e;font-weight:700}
.grid{display:grid;grid-template-columns:repeat(auto-fill,minmax(240px,1fr));gap:16px}
.card{background:#fff;border:1px solid #f1e7d7;border-radius:20px;padding:14px;box-shadow:0 4px 16px rgba(100,80,40,.08);display:flex;flex-direction:column}
.foto{position:relative;height:180px;border-radius:14px;background:linear-gradient(135deg,#fff7ed,#fdf2f8);display:flex;align-items:center;justify-content:center;font-size:3rem;margin-bottom:12px;overflow:hidden}
.foto img{position:absolute;inset:0;width:100%;height:100%;object-fit:contain;background:#fff;padding:8px}
.card h3{margin:0 0 6px;font-size:1rem;color:#1e293b;line-height:1.35}
.tienda{color:#94a3b8;font-size:.85rem}
.precio{font-size:1.7rem;font-weight:800;color:#f43f5e}
a.ver{margin-top:auto;display:inline-block;text-align:center;background:linear-gradient(135deg,#fb923c,#f43f5e);color:#fff;font-weight:700;padding:11px 16px;border-radius:999px;text-decoration:none}
.card .fila{margin:8px 0 12px}
h2{margin:26px 0 6px;color:#1e293b}
.condiciones{color:#94a3b8;font-size:.75rem;margin:0 0 8px}
#seccion-cupones h2{font-size:1.05rem;margin:14px 0 4px}
#cupones{display:grid;grid-template-columns:repeat(auto-fill,minmax(118px,1fr));gap:8px}
.cupon{background:#fff;border:1.5px dashed #fbbf24;border-radius:12px;padding:8px;text-align:center;box-shadow:0 2px 10px rgba(251,191,36,.12);display:flex;flex-direction:column;gap:4px}
.cupon .dto{font-size:1.1rem;font-weight:800;color:#f43f5e}
.cupon .desde{color:#64748b;font-size:.75rem}
.codigo{font-family:monospace;font-size:.92rem;font-weight:800;color:#d97706;background:#fffbeb;border-radius:10px;padding:4px 2px;letter-spacing:.3px}
.cupon .alt{color:#94a3b8;font-size:.68rem}
.copiar{margin-top:auto;background:#14b8a6;border:0;color:#fff;font-weight:700;padding:6px 10px;border-radius:999px;cursor:pointer;font-size:.8rem}
.copiar:active{transform:scale(.97)}
.extra{display:grid;grid-template-columns:repeat(auto-fill,minmax(220px,1fr));gap:8px;margin-top:8px}
.extra .cupon{border-style:solid;border-color:#bae6fd;text-align:left}
.extra .dto{font-size:.95rem;color:#0284c7}
footer{color:#94a3b8;text-align:center;padding:22px;font-size:.85rem}
.lang{position:absolute;top:14px;right:14px;display:flex;gap:4px}
.lang button{padding:6px 12px;border-radius:999px;border:2px solid #e2e8f0;background:#fff;color:#475569;cursor:pointer;font-weight:700}
.lang button.on{background:#f43f5e;color:#fff;border-color:#f43f5e}
header{position:relative}
@media(max-width:560px){.grid{grid-template-columns:1fr 1fr;gap:10px}.foto{height:130px}.card{padding:10px}.precio{font-size:1.35rem}h1{font-size:1.8rem}}
@media(max-width:380px){.grid{grid-template-columns:1fr}.foto{height:190px}}
</style></head><body>
<header><div class="lang"><button id="btn-eu" onclick="ponLang('eu')">EU</button><button id="btn-es" onclick="ponLang('es')">ES</button></div><h1>🔥 Merke<span>Merke</span></h1>
<p class="sub" id="sub"></p>
<p class="fecha"><span id="actualizado"></span>: __FECHA__ · <span id="aviso-precio"></span></p></header>
<main>
<section id="seccion-cupones">
<h2 id="tit-cupones"></h2>
<p class="condiciones" id="cond-cupones"></p>
<div id="cupones"></div>
<div class="extra">
<div class="cupon"><div class="dto" id="klarna-tit"></div><div class="desde" id="klarna-txt"></div></div>
<div class="cupon"><div class="dto">MediaMarkt: 10 €</div><div class="desde" id="mm-txt"></div></div>
</div>
</section>
<h2 id="tit-ofertas"></h2>
<input id="busca" type="search">
<div class="filtros" id="filtros"></div>
<div class="grid" id="grid"></div>
</main>
<footer id="pie"></footer>
<script>
const ofertas=__OFERTAS__;
const cupones=[["SNNES02","SNES02",2,19],["SNNES07","SNES07",7,59],["SNNES13","SNES13",13,109],["SNNES29","SNES29",29,239],["SNNES39","SNES39",39,329]];
let cat="Todo";
let lang=localStorage.getItem('lang_merkemerke')||'es';
const T={
es:{sub:'Chollos de tecnología, ropa, hogar y regalos',actualizado:'Actualizado',aviso:'El precio final y la disponibilidad se confirman en la tienda.',titCupones:'🎟️ Cupones AliExpress — Ofertas de Nieve',cond:'Hasta el <strong>18 de diciembre a las 23:59</strong> o hasta agotar cupones. Solo productos con sello <strong>Promo</strong>, no acumulables ni válidos en productos virtuales. Pega el código al pagar.',klarnaTit:'−10 € extra con Klarna',klarnaTxt:'En AliExpress pagando con Klarna en compras desde 99 €, además del cupón.',mm:'Cupón de 10 € al suscribirte a su newsletter, para tu primera compra en 30 días en productos vendidos y enviados por MediaMarkt. Sin código público: te lo envían por email.',titOfertas:'🔥 Ofertas de hoy',busca:'Buscar chollos: móvil, ropa, regalo…',sin:'Sin resultados.',pie:'MerkeMerke.com · Los precios y cupones pueden caducar o agotarse sin aviso.',ver:t=>'Ver en '+t,desde:min=>'en compras desde '+min+' €',siNo:alt=>'Si no entra, prueba '+alt,copiar:'Copiar código',copiado:'¡Copiado! ✓',cats:{Todo:'Todo',Ropa:'Ropa',Regalos:'Regalos',Belleza:'Belleza',Deporte:'Deporte','Móviles':'Móviles',TV:'TV',Audio:'Audio','Informática':'Informática',Gaming:'Gaming',Hogar:'Hogar',Movilidad:'Movilidad',Wearables:'Wearables','Tecnología':'Tecnología'}},
eu:{sub:'Teknologia, arropa, etxea eta oparietako eskaintzak',actualizado:'Eguneratua',aviso:'Azken prezioa eta erabilgarritasuna dendan baieztatzen dira.',titCupones:'🎟️ AliExpress kupoiak — Elur Eskaintzak',cond:'<strong>Abenduaren 18ko 23:59</strong> arte edo kupoiak agortu arte. <strong>Promo</strong> zigilua duten produktuetan bakarrik, ez metagarriak eta ez produktu birtualetan. Itsatsi kodea ordaintzean.',klarnaTit:'−10 € gehiago Klarnarekin',klarnaTxt:'AliExpressen Klarnarekin ordainduta, 99 €-tik gorako erosketetan, kupoiaz gain.',mm:'10 €-ko kupoia newsletterrera harpidetzean, 30 eguneko lehen erosketarako MediaMarktek saldu eta bidalitako produktuetan. Kode publikorik gabe: email bidez bidaltzen dizute.',titOfertas:'🔥 Gaurko eskaintzak',busca:'Bilatu eskaintzak: mugikorra, arropa, oparia…',sin:'Emaitzarik ez.',pie:'MerkeMerke.com · Prezioak eta kupoiak abisurik gabe iraungi edo agortu daitezke.',ver:t=>'Ikusi '+t+'(e)n',desde:min=>min+' €-tik gorako erosketetan',siNo:alt=>'Sartzen ez bada, probatu '+alt,copiar:'Kopiatu kodea',copiado:'Kopiatuta! ✓',cats:{Todo:'Guztiak',Ropa:'Arropa',Regalos:'Opariak',Belleza:'Edertasuna',Deporte:'Kirola','Móviles':'Mugikorrak',TV:'TB',Audio:'Audioa','Informática':'Informatika',Gaming:'Gaming',Hogar:'Etxea',Movilidad:'Mugikortasuna',Wearables:'Wearables','Tecnología':'Teknologia'}}
};
const cats=["Todo",...new Set(ofertas.map(o=>o.c))];
const f=document.getElementById('filtros');
const fmt=n=>n.toLocaleString(lang==='eu'?'eu-ES':'es-ES',{style:'currency',currency:'EUR'});
const esc=s=>s.replace(/[&<>"']/g,m=>({'&':'&amp;','<':'&lt;','>':'&gt;','"':'&quot;',"'":'&#39;'}[m]));
function pintaFiltros(){f.innerHTML='';cats.forEach(c=>{const b=document.createElement('button');b.textContent=T[lang].cats[c]||c;if(c===cat)b.className='on';b.onclick=()=>{cat=c;pintaFiltros();pinta()};f.appendChild(b)})}
function pinta(){const q=document.getElementById('busca').value.toLowerCase();
document.getElementById('grid').innerHTML=ofertas.filter(o=>(cat==='Todo'||o.c===cat)&&o.n.toLowerCase().includes(q))
.map(o=>`<article class="card"><div class="foto">📦${o.i?`<img src="${esc(o.i)}" alt="${esc(o.n)}" loading="lazy" decoding="async" referrerpolicy="no-referrer" onerror="this.remove()">`:''}</div><h3>${esc(o.n)}</h3><div class="tienda">${esc(o.t)} · ${esc(T[lang].cats[o.c]||o.c)}</div><div class="fila"><span class="precio">${fmt(o.p)}</span></div><a class="ver" href="${esc(o.u)}" target="_blank" rel="noopener nofollow">${esc(T[lang].ver(o.t))}</a></article>`).join('')||'<p>'+T[lang].sin+'</p>'}
function pintaCupones(){document.getElementById('cupones').innerHTML=cupones.map(([c,alt,dto,min])=>`<div class="cupon"><div class="dto">−${dto} €</div><div class="desde">${T[lang].desde(min)}</div><div class="codigo">${c}</div><div class="alt">${T[lang].siNo(alt)}</div><button class="copiar" onclick="copiar(this,'${c}')">${T[lang].copiar}</button></div>`).join('')}
function ponLang(l){lang=l;localStorage.setItem('lang_merkemerke',l);document.documentElement.lang=l;const t=T[l];
document.getElementById('btn-eu').classList.toggle('on',l==='eu');document.getElementById('btn-es').classList.toggle('on',l==='es');
document.getElementById('sub').textContent=t.sub;document.getElementById('actualizado').textContent=t.actualizado;document.getElementById('aviso-precio').textContent=t.aviso;
document.getElementById('tit-cupones').textContent=t.titCupones;document.getElementById('cond-cupones').innerHTML=t.cond;
document.getElementById('klarna-tit').textContent=t.klarnaTit;document.getElementById('klarna-txt').textContent=t.klarnaTxt;document.getElementById('mm-txt').textContent=t.mm;
document.getElementById('tit-ofertas').textContent=t.titOfertas;document.getElementById('busca').placeholder=t.busca;document.getElementById('pie').textContent=t.pie;
pintaFiltros();pinta();pintaCupones()}
document.getElementById('busca').oninput=pinta;
if(new Date()>new Date('2026-12-18T23:59:59'))document.getElementById('seccion-cupones').style.display='none';
async function copiar(btn,codigo){try{await navigator.clipboard.writeText(codigo)}catch(e){const t=document.createElement('textarea');t.value=codigo;document.body.appendChild(t);t.select();document.execCommand('copy');t.remove()}btn.textContent=T[lang].copiado;setTimeout(()=>btn.textContent=T[lang].copiar,1800)}
ponLang(lang);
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
