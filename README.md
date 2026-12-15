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
y euros que se ahorran, con el origen del descuento explicado. Pasa
solo cada 7 segundos o con Siguiente; también Anterior,
Pausar/Seguir, deslizar ↑ y «← Cambiar» (o Esc) para volver al paso 1.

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
animación lenta de siempre. También se puede deslizar hacia arriba
sobre el propio regalo (flick rápido) para ver el siguiente; un
arrastre lento sigue haciendo el scroll normal de la página. Además,
el regalo pasa solo al siguiente tras 7 segundos de regalo ya visible
(tras el suspense y el revelado, para dar tiempo a ver cupón y botón),
con una barra de progreso fina y cuenta atrás bajo la tarjeta. Se
pausa al mantener el dedo sobre el regalo, al pasar el ratón, al
enfocar o copiar el cupón, al tocar la tienda, al usar filtros o
precio, y al salir de la pestaña o de la pantalla. Debajo hay
controles manuales grandes y claros —Anterior (vuelve al regalo
anterior realmente visto, con historial), Pausar/Seguir y
Siguiente— en una pastilla segmentada. Sin avance automático si el
sistema pide movimiento reducido, pero los controles manuales
quedan. La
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
