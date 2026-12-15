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

## Regalo del día

El regalo del día va dentro del regalo random, no como sección aparte:
es el mejor chollo del día por debajo de 40 € (precio con cupón
AliExpress cuando aplica) y es la primera propuesta del random cuando
entra en el presupuesto de la barra, señalado como «Regalo del día»;
«Otro» da alternativas dentro del mismo presupuesto. La elección es
automática al regenerar, por calidad de la oferta: distintivo de mínimo
visto/chollazo, descuento frente al precio habitual, ahorro, bajada
reciente y recencia.

Para fijarlo a mano un día concreto, edita `regalo_del_dia.json`: pon
`fecha` de hoy (`AAAA-MM-DD`) y el `id` de la oferta. El `id` sale en
el registro de `generar.py` («Regalo del día … [id: …]») y en los datos
de la página. La elección manual tiene prioridad si esa oferta sigue hoy
entre las recogidas y por debajo de 40 €; si no, se elige
automáticamente.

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
