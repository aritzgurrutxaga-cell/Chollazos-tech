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
          git add index.html historico_precios.json
          if git diff --cached --quiet; then
            echo "Sin cambios"
            exit 0
          fi
          git commit -m "Actualizar ofertas"
          git push
```

Nota: GitHub a veces retrasa o salta los horarios programados; el
`workflow_dispatch` permite lanzarlo a mano desde la pestaña Actions.
