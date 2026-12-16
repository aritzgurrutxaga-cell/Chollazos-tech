# MerkeMerke (merkemerke.com)

Ofertas recogidas de [nolodejesescapar.com](https://nolodejesescapar.com/)
(producto, precio del título, tienda, enlace a la tienda y foto destacada
del producto enlazada; sin descripciones de la fuente). Diseño claro y
amigable, móvil primero, con foto en cada tarjeta.

## Refrescar a mano

```bash
python3 generar.py
```

El generador prueba la API REST de WordPress de la fuente, luego su RSS
y por último la portada, respetando `robots.txt`, y regenera `index.html`
con las ofertas recientes que llevan precio en el título.

## «No sé qué regalar» en dos pasos

Paso 1: elegir precio máximo y una sola categoría (elegir otra
sustituye a la anterior; tocar la misma o «Todos» la limpia;
igual en Chollos) y pulsar «Sugerir regalos». Paso 2: las
sugerencias se muestran dentro de la propia web, bajo las pestañas y
con la cabecera visible (nada de pantalla completa: parecía un
anuncio), con ruta «merkemerke · No sé qué regalar», el precio y las
categoría elegida, distintivo de chollo comprobado/regalo del día
y una fila de ahorro clara: precio anterior tachado, % de descuento
y euros que se ahorran, con el origen del descuento explicado. No
avanza automáticamente: se pasa deslizando en vertical, con una
sola tarjeta visible (la siguiente no asoma, para que no parezca un
scroll infinito) y un aviso superpuesto «Desliza ↓» parpadeando al
abrir las sugerencias, que no se quita hasta deslizar por primera vez.
Bajo el carrusel no hay mensaje de deslizar, solo la barra de
progreso.
Al deslizar, la tarjeta centrada queda nítida y las que se alejan
se difuminan, bajan de opacidad y encogen un pelín de forma
continua (sin efecto con movimiento reducido).
Arriba en el paso 2, el rango de precio y la categoría son
editables (dos selectores lado a lado en la misma fila, con
color y sombra, nada minimalistas) y se reaplican al momento
sin salir de las sugerencias ni crear entradas de historial.
No hay botón «Cambiar».
«Sugerir regalos» crea una entrada propia en el historial del
navegador (`#sugerencias`): el botón atrás (o Esc)
vuelve al paso 1 a elegir precio y categoría sin salir de la web,
y adelante reabre las sugerencias. En móvil
el paso 2 cabe de una vez en la pantalla, sin scroll de página: la
foto se ajusta al alto visible y los controles quedan siempre a la
vista.

## Regalos del día por precio máximo

El regalo del día va dentro del regalo random, no como sección aparte:
los precios son «hasta», sin mínimo: hay uno por tope (hasta 20 €,
hasta 50 €, hasta 100 €, hasta 200 € y 200 € o más; precio con cupón
AliExpress cuando aplica) y uno por cada filtro de interés + tope, el
mejor chollo de esa combinación. Viene precargado al abrir la web y al
cambiar de filtro o de tope, señalado con un banner sutil «★ Regalo
del día» con su % de rebaja. Sí o sí tiene que estar rebajado y con
buena rebaja, como reclamo: solo entran ofertas con descuento fuerte
verificable (≥30 % y ≥8 € de ahorro) frente al precio anterior
tachado del bloque de la fuente —que tiene que casar con el precio
del título— o frente al precio habitual del histórico. Si en una
combinación no hay ninguna, esa combinación no tiene regalo del día.
Sin botón grande abajo: la pestaña «No sé qué regalar», al estar
activa, cambia su texto a «Otro regalo ↻» latiendo, y pulsarla de
nuevo muestra el siguiente regalo, con suspense, háptica y la
animación lenta de siempre. La
elección es automática al regenerar,
por fuerza de la rebaja, distintivo, ahorro y recencia.

Para fijar un tope a mano un día concreto, edita
`regalo_del_dia.json`: pon `fecha` de hoy (`AAAA-MM-DD`) y el `id` de la
oferta en su tope (`0-20`, `20-50`, `50-100`, `100-200`, `200+`). El
`id` sale en el registro de `generar.py` («Regalo del día … [id: …]») y
en los datos de la página. La elección manual tiene prioridad si esa
oferta sigue hoy entre las recogidas y bajo ese tope; si no, ese tope
se elige automáticamente.

## Refresco cada hora con AliExpress

El workflow completo está en `.github/workflows/actualizar.yml`, listo
para pegar entero en el repo `Chollazos-tech` (Actions → New workflow).
Usa los secretos `ALIEXPRESS_APP_KEY` y `ALIEXPRESS_APP_SECRET` de
GitHub para llamar a la API oficial de afiliación
(`aliexpress.affiliate.product.query`, firma HMAC-SHA256, con reserva
a la puerta clásica TOP MD5 si la app solo responde por ahí), trae
productos de regalo en euros con envío a España y enlace de afiliación
`promotion_link`, los mezcla con las ofertas habituales sin tocar
`generar.py`, regenera `index.html` e `historico_precios.json`, guarda
`aliexpress.json` como registro y hace commit; GitHub Pages publica.
Corre a mano (`workflow_dispatch`, barrido completo) y cada hora
(`23 * * * *` UTC). Para no saturar la API de AliExpress —98
búsquedas por barrido serían 2.352 llamadas al día y agotarían la
cuota de la app—, cada ejecución programada consulta solo una
octava parte de las búsquedas en rotación por hora (12-13 llamadas
por hora, las mismas ~294 al día que antes con tres barridos; cada
búsqueda se refresca cada 8 horas y el catálogo acumulativo
conserva el resto con su último precio, pero solo durante una
semana: ninguna oferta de más de 7 días se queda en
`catalogo.json`, se borra en el refresco, no solo se oculta; la
fecha que manda es `fh` en la fuente habitual y `f` —última
recogida— en AliExpress, y el cliente repite el filtro por si un
refresco se retrasa). La fuente habitual se
recoge cada hora con 2 páginas (8 en el barrido manual).
Si AliExpress falla en horario, la web se
regenera igual con las ofertas habituales y queda aviso en el resumen;
en manual, cero productos de AliExpress hace fallar el workflow para
ver el motivo. Opcional: el secreto `ALIEXPRESS_TRACKING_ID` con el
tracking ID de Portals atribuye las comisiones; sin él funciona igual.
Las claves nunca van en el código ni en la web.

Nota: GitHub no está programando el schedule de este repo (0
ejecuciones `schedule` a 16 dic 2026, igual que en gasolina.eus), así
que Muse lo fuerza cada hora sobre el minuto 38 con el token de Aritz
(cron `merkemerke-dispatch-horario`), lanzando el dispatch con
`modo=horario` para que haga la misma tanda rotada que haría el
schedule, sin saturar AliExpress. Si una ejecución `schedule` aparece
en la última hora, Muse no fuerza y avisa una vez de que GitHub
volvió a programar. El dispatch manual desde Actions sigue siendo
barrido completo (`modo=completo`, por defecto).

## Chollos: primero las ofertas habituales

En la pestaña «Chollos» se muestran siempre primero las ofertas de
la fuente habitual, en su orden reciente (la última publicada
primero, también con filtros de interés), y después el resto del
catálogo (los productos de AliExpress aprovisionados por la API).
La marca es interna (`pr` en los datos, asignada al recoger y
deducida para el catálogo acumulado anterior; `fh`/`po` guardan la
fecha/hora y la posición en la fuente para ordenar por recencia,
porque el catálogo viene ordenado por puntuación) y la fuente no
se nombra en la web. La fecha se muestra en cada tarjeta de
Chollos y en las sugerencias de «No sé qué regalar»: estilo «hace X»: «Publicado hace 2 días» en las de la fuente
(`fh`) y «Visto hoy / hace X días» en las
de AliExpress API (`f`, última recogida, porque la API no da fecha
de publicación).

## Buscar: solo AliExpress, Amazon, PcComponentes, MediaMarkt y Zalando

La web presenta cinco tiendas: AliExpress, Amazon, PcComponentes,
MediaMarkt y Zalando, integradas en una misma lista, sin apartados
por tienda ni comparadores. `generar.py` descarta cualquier oferta
de otra tienda al recogerla y al generar, y el cliente vuelve a
filtrar por si otra fuente mezclara alguna. Zalando solo entra si
la fuente publica ofertas suyas (el 16-12-2026 no había ninguna
en las 800 recientes; queda como tienda permitida con botón propio
para cuando aparezca).

Ropa solo de Zalando, nunca de AliExpress: un producto de ropa
(camiseta, gorra, zapatillas, bolso…) de cualquier otra tienda se
descarta al recoger, al mezclar AliExpress, al fusionar el
catálogo acumulado y en el cliente (también en resultados
directos de Buscar). Lo de Zalando entra siempre como categoría
Ropa. Sin ofertas de Zalando, la categoría Ropa no se muestra.

La pestaña «Buscar» muestra una sola lista: primero los productos
reales del catálogo de esas tiendas que coinciden (AliExpress
con su enlace de afiliación y su código de descuento si aplica),
ordenados por coincidencia exacta de variante y precio —si buscas
«redmi note 17», el Pro+ va después y etiquetado como variante
distinta— y al final de la misma lista una fila por tienda para
buscar el producto directamente en AliExpress, Amazon,
PcComponentes o MediaMarkt. Sin precios inventados: el final, con envío, es el
de cada tienda.

Según se escribe se abre un desplegable de sugerencias bajo el
buscador para que el cliente elija: primero modelos que existen en
nuestros datos (el modelo normalizado `m` de productos reales del
catálogo o de los resultados directos ya recibidos; «redmi note»
ofrece «Redmi Note 17», «Redmi Note 17 Pro Max»… solo si están, y
nunca variantes inventadas tipo «redmi pro»), cada una con
«desde X €» a la derecha según el precio mínimo real de ese
modelo y sin sección de productos concretos. Se elige con el
dedo/ratón o con flechas + Enter; Esc o salir del buscador lo
cierra. Al elegir, se rellena el buscador y se busca ese modelo.

El sustantivo inicial manda: «Cabina de fotos… iPad» o «Juego
PS5» no son el producto principal buscado («iPad», «PS5»), sino
otro producto compatible, y quedan fuera de Buscar salvo que se
pidan («cabina iPad», «funda iPad»). El modelo normalizado guarda
esa cabeza («cabina ipad») y el filtro de accesorios descarta
cualquier título cuyo sustantivo inicial sea otro producto
distinto de la categoría de la línea («Tablet Apple iPad» sí es
un iPad). Si de una línea solo salen compatibles, el Worker hace
otra pasada pidiendo el aparato por su categoría («apple ipad
tablet»).

AliExpress entra en el catálogo vía el workflow de arriba: la API de
afiliación trae productos con enlace `promotion_link` al regenerar la
web (la firma se hace en GitHub Actions con los secretos; el secreto
nunca va en el cliente).
