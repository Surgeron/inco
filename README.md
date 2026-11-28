# SBC — Ingenio La Esperanza

Sistema Basado en Conocimiento (SBC) para el **Control de Calidad y Retroalimentación Operativa** del Ingenio La Esperanza (Grupo 10 · Ingeniería del Conocimiento).

## Cómo ejecutarlo

Con Python 3 instalado, cloná el repositorio y ejecutá:

```bash
python app_sbc_gui.py
```

Si `rdflib` o `pyvis` no están instalados todavía en tu computadora, `app_sbc_gui.py` los instala automáticamente en el primer arranque (también podés instalarlos manualmente con `pip install -r requirements.txt`).

## Archivos principales

* `app_sbc_gui.py`: Interfaz gráfica incremental (hecho a hecho) que muestra una única recomendación principal y permite inspeccionar la traza de reglas y el grafo causal.
* `sbc_motor.py`: Base de conocimiento RDF/SPARQL (`72` consultas: `13` auxiliares + `56` reglas `R1`–`R56`) y motor de inferencia hacia adelante.
* `SBC-IngenioLaEsperanza-Colab.ipynb`: Notebook de referencia para Google Colab.
* `docs/`: Entrevistas, análisis de educción, estudio de viabilidad, especificación técnica y reglas del dominio.
