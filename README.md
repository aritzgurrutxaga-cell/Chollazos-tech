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

Paso 1: elegir precio máximo y categorías (se pueden marcar varias;
«Todos» las limpia) y pulsar «Sugerir regalos». Paso 2: las
sugerencias se muestran dentro de la propia web, bajo las pestañas y
con la cabecera visible (nada de pantalla completa: parecía un
anuncio), con ruta «merkemerke · No sé qué regalar», el precio y las
categorías elegidos, distintivo de chollo comprobado/regalo del día
y una fila de ahorro clara: precio anterior tachado, % de descuento
y euros que se ahorran, con el origen del descuento explicado. No
avanza automáticamente ni cambia deslizando: solo con los botones
Anterior/Siguiente, y «← Cambiar» (o Esc) vuelve al paso 1. En móvil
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

## Refresco diario automático

Hay que crear en este repo el archivo `.github/workflows/actualizar.yml`
con este contenido completo (o dar al token de Muse permiso sobre este
repo para que lo cree él):

```yaml
name: Actualizar ofertas

on:
  workflow_dispatch:
  schedule:
    - cron: "23 7,13,19 * * *"

permissions:
  contents: write

concurrency:
  group: actualizar-ofertas
  cancel-in-progress: true

jobs:
  actualizar:
    runs-on: ubuntu-latest
    steps:
      - uses: actions/checkout@v4
      - uses: actions/setup-python@v5
        with:
          python-version: "3.11"
      - name: Generar ofertas
        run: python3 generar.py
      - name: Guardar cambios
        run: |
          git config user.name "github-actions"
          git config user.email "github-actions@github.com"
          git add index.html historico_precios.json regalo_del_dia.json
          if git diff --cached --quiet; then
            echo "Sin cambios"
            exit 0
          fi
          git commit -m "Actualizar ofertas"
          git push
```

Nota: GitHub a veces retrasa o salta los horarios programados; el
`workflow_dispatch` permite lanzarlo a mano desde la pestaña Actions.

## Buscar: mejor PVP automático

La pestaña «Buscar» consulta automáticamente SeeStocks
(es.seestocks.com), comparador de tiendas españolas, mediante su MCP
público de solo lectura (`POST https://es.seestocks.com/mcp`,
`tools/call` → `buscar_productos`), sin clave y con CORS abierto.
Su API JSON `/api/buscar` no manda cabeceras CORS, por eso se usa el
MCP. Los resultados se muestran dentro de la web ordenados por
precio total (precio + envío cuando consta), con tienda y enlace a
la ficha, que salta a la tienda. Sin precios inventados.

Según se escribe salen sugerencias de variantes pulsables
(«iphone 17» → 256 GB, Pro, Pro Max…): variantes conocidas al
instante para familias comunes y variantes reales extraídas de los
nombres de los resultados cuando llegan. Al pulsar una, se rellena
el buscador y se busca esa variante.

AliExpress está integrado como fuente con bloque propio y enlace a
su buscador ya rellenado. Sus datos en vivo exigen clave: la API de
afiliación de Portals/Open Platform
(`aliexpress.affiliate.product.query`) pide cuenta de afiliado
aprobada, App Key + App Secret, `tracking_id` y firma HMAC en
servidor. El secreto nunca puede ir en el cliente y la web es
estática, así que hacen falta la aprobación de Portals y un backend
donde firmar; sin eso no hay precios de AliExpress dentro de la web
(no se hace scraping de su buscador).

Otras fuentes con clave, preparadas pero no bloqueantes: Awin, eBay
Browse y Amazon Creators. No se usarán hasta tener clave y un
backend donde guardarla; nunca en el cliente.
Descartadas sin clave: UPCitemdb (CORS solo a su dominio, ofertas
mayormente de EE. UU. y antiguas), Open Prices (solo alimentación,
cobertura escasa en España) e idealo/Kelkoo (sin API pública; solo
enlaces de búsqueda en «Ampliar la búsqueda fuera»).
