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

## Regalos del día por precio máximo

La web es un feed tipo Reels/YouTube Shorts: cada regalo va en un
recuadro centrado, la siguiente tarjeta asoma por abajo y se desliza
hacia arriba para verla (scroll-snap vertical). La configuración
rápida va en una barra superior compacta: primero el precio, con
hitos seleccionables en la propia barra —∞ sin límite por defecto, o
hasta 20, 50, 100 o 200 €, o 200+ €— y luego los tags de interés,
todos visibles, pequeños y excluyentes —cualquiera por defecto—.
La primera pantalla es el regalo del día de
la combinación precio+tags, señalado con un banner sutil «★ Regalo del
día», con foto grande, precio, tienda y botón de compra en cada
pantalla. Los precios son «hasta», sin mínimo (precio con cupón AliExpress
cuando aplica), y hay un regalo del día por tope y por cada filtro de
interés + tope, el mejor chollo de esa combinación. La elección es
automática al regenerar, por calidad de la oferta: distintivo de
mínimo visto/chollazo, descuento frente al precio habitual, ahorro,
bajada reciente y recencia.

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
