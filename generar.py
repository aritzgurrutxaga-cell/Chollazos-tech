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
body{margin:0;font-family:-apple-system,BlinkMacSystemFont,"Segoe UI",Roboto,Helvetica,Arial,sans-serif;background:#f6f6f4;color:#171717;-webkit-font-smoothing:antialiased}
header{position:relative;padding:22px 16px 16px;text-align:center;background:#fff;border-bottom:1px solid #e5e5e0}
.logo{display:inline-flex;align-items:center;gap:10px}
.mark{width:34px;height:34px;border-radius:8px;background:#171717;color:#fff;display:flex;align-items:center;justify-content:center;font-size:1.15rem;font-weight:800;letter-spacing:-.05em}
h1{margin:0;font-size:1.7rem;font-weight:800;letter-spacing:-.045em;color:#171717;line-height:1}
h1 span{color:#c81e1e}
.sub{color:#525252;margin:8px 0 2px;font-size:.95rem}
.fecha{color:#8a8a8a;font-size:.78rem;margin:2px 0 0}
main{max-width:1080px;margin:auto;padding:14px 12px 40px}
h2{margin:4px 0 10px;font-size:1.05rem;font-weight:750;letter-spacing:-.02em;color:#171717}
input{width:100%;padding:11px 14px;border-radius:10px;border:1px solid #d6d6d0;background:#fff;color:#171717;font-size:.95rem}
input:focus{outline:2px solid #171717;outline-offset:1px;border-color:#171717}
.filtros{display:flex;gap:6px;flex-wrap:wrap;margin:10px 0 12px}
.filtros button{padding:6px 12px;border-radius:999px;border:1px solid #d6d6d0;background:#fff;color:#404040;cursor:pointer;font-size:.85rem}
.filtros button.on{background:#171717;color:#fff;border-color:#171717;font-weight:650}
.grid{display:grid;grid-template-columns:repeat(auto-fill,minmax(185px,1fr));gap:10px}
.card{background:#fff;border:1px solid #e5e5e0;border-radius:12px;padding:10px;display:flex;flex-direction:column}
.foto{position:relative;height:118px;border-radius:8px;background:#fafafa;display:flex;align-items:center;justify-content:center;font-size:1.6rem;color:#bbb;margin-bottom:8px;overflow:hidden}
.foto img{position:absolute;inset:0;width:100%;height:100%;object-fit:contain;background:#fff;padding:5px}
.card h3{margin:0 0 4px;font-size:.86rem;font-weight:600;color:#262626;line-height:1.3;display:-webkit-box;-webkit-line-clamp:3;-webkit-box-orient:vertical;overflow:hidden}
.tienda{color:#8a8a8a;font-size:.75rem}
.card .fila{margin:5px 0 8px}
.precio{font-size:1.25rem;font-weight:800;letter-spacing:-.02em;color:#c81e1e}
a.ver{margin-top:auto;display:block;text-align:center;background:#171717;color:#fff;font-weight:650;font-size:.85rem;padding:8px 10px;border-radius:8px;text-decoration:none}
a.ver:active{background:#404040}
.cupon-card{background:#fffbeb;border:1px dashed #d97706;border-radius:8px;padding:6px 8px;margin:0 0 8px;font-size:.76rem;color:#78350f;line-height:1.45}
.cupon-card .dto{font-weight:800;color:#c81e1e}
.cupon-card .codigo{font-family:ui-monospace,Menlo,monospace;font-weight:700;color:#92400e;background:#fff;border:1px solid #fde68a;border-radius:5px;padding:1px 5px}
.cupon-card .alt{color:#a3a3a3;font-size:.68rem;display:block;margin-top:2px}
.cupon-card .final{display:block;margin-top:3px;color:#404040}
.cupon-card .final strong{color:#15803d;font-size:.95rem}
.copiar{background:#fff;border:1px solid #d97706;color:#92400e;font-weight:650;padding:3px 8px;border-radius:999px;cursor:pointer;font-size:.72rem;margin-left:4px}
footer{color:#8a8a8a;text-align:center;padding:20px;font-size:.8rem}
.lang{position:absolute;top:16px;left:16px;display:flex;align-items:center;gap:2px;font-size:.78rem}
.lang button{padding:2px 4px;border:0;background:none;color:#a3a3a3;cursor:pointer;font-weight:600;font-size:.78rem;letter-spacing:.04em}
.lang button.on{color:#171717;text-decoration:underline;text-underline-offset:3px}
.lang span{color:#d6d6d0}
@media(max-width:560px){.grid{grid-template-columns:1fr 1fr;gap:8px}.foto{height:104px}.card{padding:8px}.precio{font-size:1.12rem}h1{font-size:1.5rem}.mark{width:30px;height:30px}main{padding:12px 8px 36px}header{padding-top:18px}}
@media(max-width:360px){.grid{gap:6px}.foto{height:92px}.card h3{font-size:.8rem}}
</style></head><body>
<header><div class="lang"><button id="btn-eu" onclick="ponLang('eu')">EU</button><span>|</span><button id="btn-es" onclick="ponLang('es')">ES</button></div><div class="logo"><div class="mark">m</div><h1>merke<span>merke</span></h1></div>
<p class="sub" id="sub"></p>
<p class="fecha"><span id="actualizado"></span>: __FECHA__ · <span id="aviso-precio"></span></p></header>
<main>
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
es:{sub:'Chollos de tecnología, ropa, hogar y regalos',actualizado:'Actualizado',aviso:'El precio final y la disponibilidad se confirman en la tienda.',cupon:(dto,min)=>'Cupón AliExpress: <span class="dto">−'+dto+' €</span> desde '+min+' €',final:'Con cupón:',estimado:'estimado, solo productos Promo hasta el 18 dic',falta:(falta,dto)=>'Añade '+falta+' y usa el cupón de −'+dto+' €',titOfertas:'Ofertas de hoy',busca:'Buscar chollos: móvil, ropa, regalo…',sin:'Sin resultados.',pie:'MerkeMerke.com · Los precios y cupones pueden caducar o agotarse sin aviso.',ver:t=>'Ver en '+t,desde:min=>'en compras desde '+min+' €',siNo:alt=>'Si no entra, prueba '+alt,copiar:'Copiar código',copiado:'¡Copiado! ✓',cats:{Todo:'Todo',Ropa:'Ropa',Regalos:'Regalos',Belleza:'Belleza',Deporte:'Deporte','Móviles':'Móviles',TV:'TV',Audio:'Audio','Informática':'Informática',Gaming:'Gaming',Hogar:'Hogar',Movilidad:'Movilidad',Wearables:'Wearables','Tecnología':'Tecnología'}},
eu:{sub:'Teknologia, arropa, etxea eta oparietako eskaintzak',actualizado:'Eguneratua',aviso:'Azken prezioa eta erabilgarritasuna dendan baieztatzen dira.',cupon:(dto,min)=>'AliExpress kupoia: <span class="dto">−'+dto+' €</span> '+min+' €-tik gora',final:'Kupoiarekin:',estimado:'gutxi gorabehera, Promo produktuak bakarrik abenduaren 18ra arte',falta:(falta,dto)=>'Gehitu '+falta+' eta erabili −'+dto+' €-ko kupoia',titOfertas:'Gaurko eskaintzak',busca:'Bilatu eskaintzak: mugikorra, arropa, oparia…',sin:'Emaitzarik ez.',pie:'MerkeMerke.com · Prezioak eta kupoiak abisurik gabe iraungi edo agortu daitezke.',ver:t=>'Ikusi '+t+'(e)n',desde:min=>min+' €-tik gorako erosketetan',siNo:alt=>'Sartzen ez bada, probatu '+alt,copiar:'Kopiatu kodea',copiado:'Kopiatuta! ✓',cats:{Todo:'Guztiak',Ropa:'Arropa',Regalos:'Opariak',Belleza:'Edertasuna',Deporte:'Kirola','Móviles':'Mugikorrak',TV:'TB',Audio:'Audioa','Informática':'Informatika',Gaming:'Gaming',Hogar:'Etxea',Movilidad:'Mugikortasuna',Wearables:'Wearables','Tecnología':'Teknologia'}}
};
const cats=["Todo",...new Set(ofertas.map(o=>o.c))];
const f=document.getElementById('filtros');
const fmt=n=>n.toLocaleString(lang==='eu'?'eu-ES':'es-ES',{style:'currency',currency:'EUR'});
const esc=s=>s.replace(/[&<>"']/g,m=>({'&':'&amp;','<':'&lt;','>':'&gt;','"':'&quot;',"'":'&#39;'}[m]));
function pintaFiltros(){f.innerHTML='';cats.forEach(c=>{const b=document.createElement('button');b.textContent=T[lang].cats[c]||c;if(c===cat)b.className='on';b.onclick=()=>{cat=c;pintaFiltros();pinta()};f.appendChild(b)})}
const cuponesVigentes=new Date()<=new Date('2026-12-18T23:59:59');
function cuponHtml(o){if(!cuponesVigentes||o.t!=='AliExpress')return'';
const aplicables=cupones.filter(c=>o.p>=c[3]);
if(!aplicables.length){const [c,alt,dto,min]=cupones[0];return `<div class="cupon-card">${T[lang].falta(fmt(min-o.p),dto)} <span class="codigo">${c}</span><button class="copiar" onclick="copiar(this,'${c}')">${T[lang].copiar}</button><span class="alt">${T[lang].siNo(alt)}</span></div>`}
const [c,alt,dto,min]=aplicables[aplicables.length-1];
return `<div class="cupon-card">${T[lang].cupon(dto,min)} <span class="codigo">${c}</span><button class="copiar" onclick="copiar(this,'${c}')">${T[lang].copiar}</button><span class="alt">${T[lang].siNo(alt)}</span><span class="final">${T[lang].final} <strong>${fmt(Math.max(o.p-dto,0))}</strong> <span class="alt">(${T[lang].estimado})</span></span></div>`}
function pinta(){const q=document.getElementById('busca').value.toLowerCase();
document.getElementById('grid').innerHTML=ofertas.filter(o=>(cat==='Todo'||o.c===cat)&&o.n.toLowerCase().includes(q))
.map(o=>`<article class="card"><div class="foto">📦${o.i?`<img src="${esc(o.i)}" alt="${esc(o.n)}" loading="lazy" decoding="async" referrerpolicy="no-referrer" onerror="this.remove()">`:''}</div><h3>${esc(o.n)}</h3><div class="tienda">${esc(o.t)} · ${esc(T[lang].cats[o.c]||o.c)}</div><div class="fila"><span class="precio">${fmt(o.p)}</span></div>${cuponHtml(o)}<a class="ver" href="${esc(o.u)}" target="_blank" rel="noopener nofollow">${esc(T[lang].ver(o.t))}</a></article>`).join('')||'<p>'+T[lang].sin+'</p>'}
function ponLang(l){lang=l;localStorage.setItem('lang_merkemerke',l);document.documentElement.lang=l;const t=T[l];
document.getElementById('btn-eu').classList.toggle('on',l==='eu');document.getElementById('btn-es').classList.toggle('on',l==='es');
document.getElementById('sub').textContent=t.sub;document.getElementById('actualizado').textContent=t.actualizado;document.getElementById('aviso-precio').textContent=t.aviso;
document.getElementById('tit-ofertas').textContent=t.titOfertas;document.getElementById('busca').placeholder=t.busca;document.getElementById('pie').textContent=t.pie;
pintaFiltros();pinta()}
document.getElementById('busca').oninput=pinta;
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
