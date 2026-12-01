"""
Interfaz gráfica minimalista (Tkinter) para el SBC - Ingenio La Esperanza.

Permite ingresar hechos uno a uno (mediciones, eventos/observaciones,
contexto, seguimiento y hechos simbólicos directos), ejecutar el motor de
inferencia RDF/SPARQL de `sbc_motor.py` sin modificar sus reglas y mostrar
una única recomendación principal priorizada.
"""

from __future__ import annotations

from dataclasses import dataclass
from decimal import Decimal, InvalidOperation
import importlib
import importlib.util
from pathlib import Path
import site
import subprocess
import sys
import tempfile
import tkinter as tk
from tkinter import messagebox, ttk
from typing import Any
import webbrowser


def _asegurar_dependencias() -> None:
    """Instala rdflib y pyvis automáticamente si faltan al clonar el repositorio."""
    if getattr(sys, "frozen", False):
        return
    faltantes = [pkg for pkg in ("rdflib", "pyvis") if importlib.util.find_spec(pkg) is None]
    if not faltantes:
        return

    print(f"Instalando dependencias faltantes ({', '.join(faltantes)})...")
    try:
        subprocess.check_call(
            [sys.executable, "-m", "pip", "install", *faltantes],
            timeout=180,
        )
        user_site = site.getusersitepackages()
        if user_site and user_site not in sys.path and Path(user_site).exists():
            sys.path.append(user_site)
        importlib.invalidate_caches()
    except Exception as exc:
        mensaje = (
            "Faltan las librerías necesarias para ejecutar el SBC: "
            + ", ".join(faltantes)
            + ".\n\nEjecutá manualmente:\n"
            + f"  {sys.executable} -m pip install {' '.join(faltantes)}\n\n"
            + f"Detalle: {exc}"
        )
        print(mensaje, file=sys.stderr)
        try:
            root_err = tk.Tk()
            root_err.withdraw()
            messagebox.showerror("Dependencias faltantes", mensaje)
            root_err.destroy()
        except Exception:
            pass
        sys.exit(1)


_asegurar_dependencias()

from rdflib import Graph, Literal, RDF, RDFS, URIRef, XSD

import sbc_motor

ing = sbc_motor.ing

_ACCIONES_SEGUIMIENTO = [
    "EnfriarTacho",
    "AumentarSemilla",
    "DisminuirSemilla",
    "AumentarTiempoLavado",
    "ReducirTiempoLavado",
]

_COLOR_MAX_POR_DEFECTO = {
    "CTA": Decimal("150"),
    "Crudo": Decimal("400"),
}


@dataclass(frozen=True)
class DefinicionHecho:
    clave: str
    categoria: str
    etiqueta: str
    tipo: str  # "decimal" | "enum" | "bool" | "accion" | "causa"
    predicado: URIRef | None
    unidad: str = ""
    opciones: tuple[str, ...] = ()
    default_valor: str = ""
    ayuda: str = ""


def _construir_catalogo_hechos() -> list[DefinicionHecho]:
    return [
        # --- Contexto / Lote ---
        DefinicionHecho(
            clave="ctx:tipo_azucar",
            categoria="Contexto / Lote",
            etiqueta="Tipo de azúcar",
            tipo="enum",
            predicado=ing.tipoAzucar,
            opciones=("CTA", "Crudo", "Organica"),
            default_valor="CTA",
            ayuda="Define la ficha técnica aplicable (CTA, Crudo) o tratamiento orgánico (R47).",
        ),
        DefinicionHecho(
            clave="ctx:color_max_ui",
            categoria="Contexto / Lote",
            etiqueta="Límite color ficha cliente (UI)",
            tipo="decimal",
            predicado=ing.colorMaxFichaUI,
            unidad="UI",
            default_valor="150",
            ayuda="Opcional: por defecto 150 UI (CTA) o 400 UI (Crudo); cliente puede pedir 200 o 600.",
        ),
        # --- Mediciones ---
        DefinicionHecho(
            clave="med:vacio_cm_hg",
            categoria="Medición",
            etiqueta="Vacío del tacho",
            tipo="decimal",
            predicado=ing.vacioCmHg,
            unidad="cmHg",
            ayuda="S2: Normal 60–62 cmHg | Bajo < 60 cmHg.",
        ),
        DefinicionHecho(
            clave="med:temperatura_tacho_c",
            categoria="Medición",
            etiqueta="Temperatura del tacho",
            tipo="decimal",
            predicado=ing.temperaturaTachoC,
            unidad="°C",
            ayuda="S1: Normal ≤ 70 °C | Alerta > 70–85 °C | Crítica > 85 °C.",
        ),
        DefinicionHecho(
            clave="med:brix_entrada_tacho",
            categoria="Medición",
            etiqueta="Brix jugo de entrada",
            tipo="decimal",
            predicado=ing.brixEntradaTacho,
            unidad="°Bx",
            ayuda="S3: Normal 60–63 °Bx | Bajo < 60 °Bx | Alto > 63 °Bx.",
        ),
        DefinicionHecho(
            clave="med:brix_masa_cocida",
            categoria="Medición",
            etiqueta="Brix masa cocida",
            tipo="decimal",
            predicado=ing.brixMasaCocida,
            unidad="°Bx",
            ayuda="R53: Descarga estándar del tacho al alcanzar ≥ 92 °Bx.",
        ),
        DefinicionHecho(
            clave="med:semilla",
            categoria="Medición",
            etiqueta="Cantidad de semilla",
            tipo="decimal",
            predicado=ing.cantidadSemilla,
            unidad="u/tacho",
            ayuda="S4: Normal 100–150 | Poca < 100 | Mucha > 150.",
        ),
        DefinicionHecho(
            clave="med:color_ui",
            categoria="Medición",
            etiqueta="Color ICUMSA",
            tipo="decimal",
            predicado=ing.colorUI,
            unidad="UI",
            ayuda="S5: CTA ≤ 150 (o 200) UI | Crudo ≤ 400 (o 600) UI.",
        ),
        DefinicionHecho(
            clave="med:granulometria_mm",
            categoria="Medición",
            etiqueta="Granulometría",
            tipo="decimal",
            predicado=ing.granulometriaMm,
            unidad="mm",
            ayuda="S8: CTA 0.50–0.55 mm | Crudo 0.60–0.65 mm.",
        ),
        DefinicionHecho(
            clave="med:retenido_malla25_pct",
            categoria="Medición",
            etiqueta="Retenido malla 25",
            tipo="decimal",
            predicado=ing.retenidoMalla25Pct,
            unidad="%",
            ayuda="Ficha CTA: máximo ≤ 20 %.",
        ),
        DefinicionHecho(
            clave="med:pol_pct",
            categoria="Medición",
            etiqueta="Polarización (Pol)",
            tipo="decimal",
            predicado=ing.polPct,
            unidad="°Z / %",
            ayuda="S6: CTA ≥ 99.6 | Crudo ≥ 98.4.",
        ),
        DefinicionHecho(
            clave="med:sedimentos_mg_kg",
            categoria="Medición",
            etiqueta="Sedimentos",
            tipo="decimal",
            predicado=ing.sedimentosMgKg,
            unidad="mg/kg",
            ayuda="S7: Máximo permitido ≤ 30 mg/kg.",
        ),
        # --- Eventos / Observaciones ---
        DefinicionHecho(
            clave="ev:tachero_ve_grano_grande",
            categoria="Evento / Observación",
            etiqueta="Tachero detecta grano grande (tacto/vista)",
            tipo="bool",
            predicado=ing.tacheroVeGranoGrande,
            default_valor="Verdadero",
            ayuda="R10: Anticipación sensorial en toma-muestras del tacho.",
        ),
        DefinicionHecho(
            clave="ev:color_oscuro_observado",
            categoria="Evento / Observación",
            etiqueta="Color oscuro observado",
            tipo="bool",
            predicado=ing.colorOscuroObservado,
            default_valor="Verdadero",
            ayuda="R38: Activa aumento de lavado si la causa es lavado en centrífuga.",
        ),
        DefinicionHecho(
            clave="ev:color_demasiado_claro",
            categoria="Evento / Observación",
            etiqueta="Color observado demasiado claro",
            tipo="bool",
            predicado=ing.colorDemasiadoClaro,
            default_valor="Verdadero",
            ayuda="AUX / R39: Marca color fuera y reduce tiempo de lavado en centrífuga.",
        ),
        DefinicionHecho(
            clave="ev:tachero_nota_color_oscuro_antes_laboratorio",
            categoria="Evento / Observación",
            etiqueta="Tachero nota color oscuro antes del laboratorio",
            tipo="bool",
            predicado=ing.tacheroNotaColorOscuroAntesLaboratorio,
            default_valor="Verdadero",
            ayuda="R29: Alerta temprana en cocimiento antes del reporte de laboratorio.",
        ),
        DefinicionHecho(
            clave="ev:jefe_ve_color_distinto",
            categoria="Evento / Observación",
            etiqueta="Jefe advierte color distinto a simple vista",
            tipo="bool",
            predicado=ing.jefeVeColorDistinto,
            default_valor="Verdadero",
            ayuda="R50: Solicita muestras instantáneas al laboratorio (2–3 por hora).",
        ),
        DefinicionHecho(
            clave="ev:tacho_en_coccion",
            categoria="Evento / Observación",
            etiqueta="Tacho en cocción",
            tipo="bool",
            predicado=ing.tachoEnCoccion,
            default_valor="Verdadero",
            ayuda="R54: Control de muestra por el maestro cada 15 minutos.",
        ),
        DefinicionHecho(
            clave="ev:primera_muestra_turno",
            categoria="Evento / Observación",
            etiqueta="Primera muestra del turno (10–15 min)",
            tipo="bool",
            predicado=ing.primeraMuestraTurno,
            default_valor="Verdadero",
            ayuda="R49: Toma inicial de muestra por laboratorio.",
        ),
        DefinicionHecho(
            clave="ev:paso_una_hora",
            categoria="Evento / Observación",
            etiqueta="Transcurrió 1 hora de operación",
            tipo="bool",
            predicado=ing.pasoUnaHora,
            default_valor="Verdadero",
            ayuda="R49: Muestreo horario reglamentario de laboratorio.",
        ),
        DefinicionHecho(
            clave="ev:tacho_descargado_centrifugas",
            categoria="Evento / Observación",
            etiqueta="Tacho descargado a centrífugas",
            tipo="bool",
            predicado=ing.tachoDescargadoACentrifugas,
            default_valor="Verdadero",
            ayuda="R51: Laboratorio toma muestra para medir sedimentos.",
        ),
        DefinicionHecho(
            clave="ev:falta_maestro_primera",
            categoria="Evento / Observación",
            etiqueta="Falta maestro de primera",
            tipo="bool",
            predicado=ing.faltaMaestroPrimera,
            default_valor="Verdadero",
            ayuda="R28: Combinar con 'Hay reemplazo de otro turno = Falso'.",
        ),
        DefinicionHecho(
            clave="ev:reemplazo_turno",
            categoria="Evento / Observación",
            etiqueta="Hay reemplazo de otro turno",
            tipo="bool",
            predicado=ing.reemplazoTurno,
            default_valor="Falso",
            ayuda="R28: Elegir Falso si no hay reemplazo de turno anterior o siguiente.",
        ),
        DefinicionHecho(
            clave="ev:se_va_a_sembrar",
            categoria="Evento / Observación",
            etiqueta="Se va a efectuar sembrado",
            tipo="bool",
            predicado=ing.seVaASembrar,
            default_valor="Verdadero",
            ayuda="R30: Criterio estándar de siembra (100–150 y Brix parejo).",
        ),
        DefinicionHecho(
            clave="ev:detectado_en_zaranda",
            categoria="Evento / Observación",
            etiqueta="Desvío detectado en zaranda",
            tipo="bool",
            predicado=ing.detectadoEnZaranda,
            default_valor="Verdadero",
            ayuda="R35: Junto con granulometría fuera y proceso continuo.",
        ),
        DefinicionHecho(
            clave="ev:proceso_continuo",
            categoria="Evento / Observación",
            etiqueta="Proceso continuo en marcha",
            tipo="bool",
            predicado=ing.procesoContinuo,
            default_valor="Verdadero",
            ayuda="R35: No retamizar mientras la planta está en proceso continuo.",
        ),
        DefinicionHecho(
            clave="ev:lote_terminado",
            categoria="Evento / Observación",
            etiqueta="Lote terminado de producir",
            tipo="bool",
            predicado=ing.loteTerminado,
            default_valor="Verdadero",
            ayuda="R36: Autoriza retamizar si la granulometría quedó fuera.",
        ),
        DefinicionHecho(
            clave="ev:secador_terroneado",
            categoria="Evento / Observación",
            etiqueta="Secador: azúcar con terrones (humedad baja)",
            tipo="bool",
            predicado=ing.secadorTerroneado,
            default_valor="Verdadero",
            ayuda="R41: Registrar observación preventiva en secadores.",
        ),
        DefinicionHecho(
            clave="ev:secador_azucar_humeda",
            categoria="Evento / Observación",
            etiqueta="Secador: azúcar húmeda escurriendo miel",
            tipo="bool",
            predicado=ing.secadorAzucarHumeda,
            default_valor="Verdadero",
            ayuda="R42: Alarma por riesgo comercial (humedad alta).",
        ),
        # --- Seguimiento ---
        DefinicionHecho(
            clave="seg:accion_aplicada",
            categoria="Seguimiento",
            etiqueta="Acción correctiva ya aplicada",
            tipo="accion",
            predicado=ing.accionAplicada,
            opciones=tuple(_ACCIONES_SEGUIMIENTO),
            default_valor="EnfriarTacho",
            ayuda="R27 / R56: Corrección que se ejecutó previamente en planta.",
        ),
        DefinicionHecho(
            clave="seg:horas_desde_correccion",
            categoria="Seguimiento",
            etiqueta="Horas transcurridas desde corrección",
            tipo="decimal",
            predicado=ing.horasDesdeCorreccion,
            unidad="h",
            default_valor="3",
            ayuda="R27: Con ≥ 3 h y parámetro aún fuera, dicta corrección sin efecto.",
        ),
        DefinicionHecho(
            clave="seg:dos_muestras_horarias_dentro_ficha",
            categoria="Seguimiento",
            etiqueta="2 muestras horarias consecutivas conformes",
            tipo="bool",
            predicado=ing.dosMuestrasHorariasDentroFicha,
            default_valor="Verdadero",
            ayuda="R56: Valida que la corrección dio resultado (vuelve a muestreo normal).",
        ),
        # --- Hechos simbólicos directos ---
        DefinicionHecho(
            clave="sym:vacioBajo",
            categoria="Hecho simbólico",
            etiqueta="vacio_bajo (Vacío bajo)",
            tipo="bool",
            predicado=ing.vacioBajo,
            default_valor="Verdadero",
            ayuda="Dispara R1 (ebullición alta) y R14 (pérdida de vacío si hay color fuera).",
        ),
        DefinicionHecho(
            clave="sym:tempEbullicionAlta",
            categoria="Hecho simbólico",
            etiqueta="temp_ebullicion_alta (Ebullición alta)",
            tipo="bool",
            predicado=ing.tempEbullicionAlta,
            default_valor="Verdadero",
            ayuda="Dispara R2 (temperatura excedida).",
        ),
        DefinicionHecho(
            clave="sym:tempExcedida",
            categoria="Hecho simbólico",
            etiqueta="temp_excedida (Temperatura excedida)",
            tipo="bool",
            predicado=ing.tempExcedida,
            default_valor="Verdadero",
            ayuda="Dispara R3, R4, R19 (enfriar) y R13 (quemado si hay color fuera).",
        ),
        DefinicionHecho(
            clave="sym:azucarQuemado",
            categoria="Hecho simbólico",
            etiqueta="azucar_quemado (Azúcar quemado)",
            tipo="bool",
            predicado=ing.azucarQuemado,
            default_valor="Verdadero",
            ayuda="Dispara R4 (color oscuro).",
        ),
        DefinicionHecho(
            clave="sym:colorOscuro",
            categoria="Hecho simbólico",
            etiqueta="color_oscuro (Color oscuro)",
            tipo="bool",
            predicado=ing.colorOscuro,
            default_valor="Verdadero",
            ayuda="Dispara R38 si la causa de color es lavado en centrífuga.",
        ),
        DefinicionHecho(
            clave="sym:brixBajo",
            categoria="Hecho simbólico",
            etiqueta="brix_bajo (Brix bajo)",
            tipo="bool",
            predicado=ing.brixBajo,
            default_valor="Verdadero",
            ayuda="Dispara R6 (grano chico), R8 (pureza baja), R34 y R17.",
        ),
        DefinicionHecho(
            clave="sym:brixAlto",
            categoria="Hecho simbólico",
            etiqueta="brix_alto (Brix alto)",
            tipo="bool",
            predicado=ing.brixAlto,
            default_valor="Verdadero",
            ayuda="Junto con semilla_poca dispara R5 (grano grande) y R15.",
        ),
        DefinicionHecho(
            clave="sym:semillaPoca",
            categoria="Hecho simbólico",
            etiqueta="semilla_poca (Semilla poca)",
            tipo="bool",
            predicado=ing.semillaPoca,
            default_valor="Verdadero",
            ayuda="Junto con brix_alto dispara R5 (grano grande) y R15.",
        ),
        DefinicionHecho(
            clave="sym:semillaMucha",
            categoria="Hecho simbólico",
            etiqueta="semilla_mucha (Semilla mucha)",
            tipo="bool",
            predicado=ing.semillaMucha,
            default_valor="Verdadero",
            ayuda="Dispara R6 (grano chico) y R16 (exceso de semilla).",
        ),
        DefinicionHecho(
            clave="sym:granoGrande",
            categoria="Hecho simbólico",
            etiqueta="grano_grande (Grano grande)",
            tipo="bool",
            predicado=ing.granoGrande,
            default_valor="Verdadero",
            ayuda="Dispara R7 (granulometría fuera) y R20 (descarga urgente).",
        ),
        DefinicionHecho(
            clave="sym:granoChico",
            categoria="Hecho simbólico",
            etiqueta="grano_chico (Grano chico)",
            tipo="bool",
            predicado=ing.granoChico,
            default_valor="Verdadero",
            ayuda="Dispara R7, R33 y, según contexto, R16 o R34.",
        ),
        DefinicionHecho(
            clave="sym:purezaBaja",
            categoria="Hecho simbólico",
            etiqueta="pureza_baja (Pureza baja)",
            tipo="bool",
            predicado=ing.purezaBaja,
            default_valor="Verdadero",
            ayuda="Dispara R9 (granulometría fuera).",
        ),
        DefinicionHecho(
            clave="sym:colorFuera",
            categoria="Hecho simbólico",
            etiqueta="color_fuera (Color fuera de ficha)",
            tipo="bool",
            predicado=ing.colorFuera,
            default_valor="Verdadero",
            ayuda="Permite evaluar R12, R13, R37, R17 y R18.",
        ),
        DefinicionHecho(
            clave="sym:granulometriaFuera",
            categoria="Hecho simbólico",
            etiqueta="granulometria_fuera (Granulometría fuera)",
            tipo="bool",
            predicado=ing.granulometriaFuera,
            default_valor="Verdadero",
            ayuda="Permite evaluar R12, R15, R16, R17, R18, R35 y R36.",
        ),
        DefinicionHecho(
            clave="sym:purezaFuera",
            categoria="Hecho simbólico",
            etiqueta="pureza_fuera (Pol / pureza fuera)",
            tipo="bool",
            predicado=ing.purezaFuera,
            default_valor="Verdadero",
            ayuda="Dispara R12 (lote no conforme).",
        ),
        DefinicionHecho(
            clave="sym:sedimentosFuera",
            categoria="Hecho simbólico",
            etiqueta="sedimentos_fuera (Sedimentos fuera)",
            tipo="bool",
            predicado=ing.sedimentosFuera,
            default_valor="Verdadero",
            ayuda="Dispara R12, R31 (ajustar zaranda) y R32.",
        ),
        DefinicionHecho(
            clave="sym:loteNoConforme",
            categoria="Hecho simbólico",
            etiqueta="lote_no_conforme (Lote no conforme)",
            tipo="bool",
            predicado=ing.loteNoConforme,
            default_valor="Verdadero",
            ayuda="Activa reglas diagnósticas R13, R15, R16, R37 y rechazo R43.",
        ),
        DefinicionHecho(
            clave="sym:correccionSinEfecto",
            categoria="Hecho simbólico",
            etiqueta="correccion_sin_efecto (Corrección sin efecto)",
            tipo="bool",
            predicado=ing.correccionSinEfecto,
            default_valor="Verdadero",
            ayuda="Junto con color_fuera o granulometria_fuera dispara R18 -> R25 (tacho sucio).",
        ),
        DefinicionHecho(
            clave="sym:correccionLograda",
            categoria="Hecho simbólico",
            etiqueta="correccion_lograda (Corrección lograda)",
            tipo="bool",
            predicado=ing.correccionLograda,
            default_valor="Verdadero",
            ayuda="Dispara R49 (retorno a muestreo normal de laboratorio).",
        ),
        DefinicionHecho(
            clave="sym:loteEnDeposito",
            categoria="Hecho simbólico",
            etiqueta="lote_en_deposito (Lote en depósito)",
            tipo="bool",
            predicado=ing.loteEnDeposito,
            default_valor="Verdadero",
            ayuda="Dispara R44 (licuar y reingresar) y R46.",
        ),
        DefinicionHecho(
            clave="sym:mielReingresada",
            categoria="Hecho simbólico",
            etiqueta="miel_reingresada (Miel reingresada)",
            tipo="bool",
            predicado=ing.mielReingresada,
            default_valor="Verdadero",
            ayuda="Dispara R45 (presentar opciones de destino al jefe de turno).",
        ),
        DefinicionHecho(
            clave="sym:causaColor_LavadoCentrifuga",
            categoria="Hecho simbólico",
            etiqueta="causa_color = lavado_centrifuga",
            tipo="bool",
            predicado=None,
            default_valor="Verdadero",
            ayuda="Hecho causal directo para activar R38 o R39.",
        ),
        DefinicionHecho(
            clave="sym:causaTecnica_TachoSucio",
            categoria="Hecho simbólico",
            etiqueta="causa = tacho_sucio",
            tipo="bool",
            predicado=None,
            default_valor="Verdadero",
            ayuda="Hecho causal directo para activar R25.",
        ),
        DefinicionHecho(
            clave="sym:causaTecnica_SemillaInsuficiente",
            categoria="Hecho simbólico",
            etiqueta="causa = semilla_insuficiente",
            tipo="bool",
            predicado=None,
            default_valor="Verdadero",
            ayuda="Hecho causal directo para activar R21.",
        ),
        DefinicionHecho(
            clave="sym:causaTecnica_ExcesoDeSemilla",
            categoria="Hecho simbólico",
            etiqueta="causa = exceso_de_semilla",
            tipo="bool",
            predicado=None,
            default_valor="Verdadero",
            ayuda="Hecho causal directo para activar R22.",
        ),
        DefinicionHecho(
            clave="sym:causaTecnica_JugoDeEntradaPobre",
            categoria="Hecho simbólico",
            etiqueta="causa = jugo_de_entrada_pobre",
            tipo="bool",
            predicado=None,
            default_valor="Verdadero",
            ayuda="Hecho causal directo para activar R24.",
        ),
        DefinicionHecho(
            clave="sym:causaRaiz_PerdidaDeVacio",
            categoria="Hecho simbólico",
            etiqueta="causa_raiz = perdida_de_vacio",
            tipo="bool",
            predicado=None,
            default_valor="Verdadero",
            ayuda="Hecho causal directo para activar R23.",
        ),
    ]


CATALOGO_HECHOS = _construir_catalogo_hechos()
HECHOS_POR_CLAVE: dict[str, DefinicionHecho] = {h.clave: h for h in CATALOGO_HECHOS}
CATEGORIAS_HECHOS = [
    "Todas",
    "Contexto / Lote",
    "Medición",
    "Evento / Observación",
    "Hecho simbólico",
    "Seguimiento",
]


def _parse_decimal(texto: str) -> Decimal:
    normalizado = texto.strip().replace(",", ".")
    if not normalizado:
        raise ValueError("Ingresá un valor numérico.")
    try:
        return Decimal(normalizado)
    except InvalidOperation as exc:
        raise ValueError(f"Valor numérico inválido: {texto!r}") from exc


def _triples_de_hecho(
    lote: URIRef,
    defn: DefinicionHecho,
    valor: Any,
) -> list[tuple[URIRef, URIRef, Any]]:
    if defn.clave == "ctx:tipo_azucar":
        return [(lote, ing.tipoAzucar, ing[str(valor)])]
    if defn.clave == "seg:accion_aplicada":
        return [(lote, ing.accionAplicada, ing[str(valor)])]
    if defn.clave == "sym:causaColor_LavadoCentrifuga":
        return [(lote, ing.causaColor, ing.LavadoCentrifuga)] if valor else []
    if defn.clave == "sym:causaRaiz_PerdidaDeVacio":
        return [(lote, ing.causaRaiz, ing.PerdidaDeVacio)] if valor else []
    if defn.clave.startswith("sym:causaTecnica_"):
        causa = defn.clave.split("_", 1)[1]
        return [(lote, ing.causaTecnica, ing[causa])] if valor else []
    if defn.predicado is None:
        return []
    if defn.tipo == "decimal":
        return [(lote, defn.predicado, Literal(valor, datatype=XSD.decimal))]
    if defn.tipo == "bool":
        return [(lote, defn.predicado, Literal(bool(valor), datatype=XSD.boolean))]
    return []


def evaluar_hechos_incrementales(
    hechos_ingresados: list[dict[str, Any]],
    id_lote: str = "Lote_001",
) -> dict[str, Any]:
    """Construye un grafo RDF solo con los hechos ingresados y corre sbc_motor."""
    grafo = Graph()
    grafo += sbc_motor.G_ESQUEMA
    for prefijo, namespace in [
        ("ing", ing),
        ("rdf", RDF),
        ("rdfs", RDFS),
        ("xsd", XSD),
    ]:
        grafo.bind(prefijo, namespace)

    lote = ing[id_lote]
    grafo.add((lote, RDF.type, ing.Lote))
    grafo.add((lote, RDFS.label, Literal(id_lote, lang="es")))

    claves_presentes = {h["clave"] for h in hechos_ingresados}
    tipo_azucar = None
    mediciones_sim: dict[str, float] = {}

    for h in hechos_ingresados:
        defn = HECHOS_POR_CLAVE[h["clave"]]
        if defn.clave == "ctx:tipo_azucar":
            tipo_azucar = str(h["valor"])
        elif defn.clave.startswith("med:"):
            mediciones_sim[defn.clave.split(":", 1)[1]] = float(h["valor"])
        for t in _triples_de_hecho(lote, defn, h["valor"]):
            grafo.add(t)

    # Si se especificó CTA/Crudo sin límite explícito de color, aplicar el supuesto conservador S5.
    if tipo_azucar in _COLOR_MAX_POR_DEFECTO and "ctx:color_max_ui" not in claves_presentes:
        grafo.add(
            (
                lote,
                ing.colorMaxFichaUI,
                Literal(_COLOR_MAX_POR_DEFECTO[tipo_azucar], datatype=XSD.decimal),
            )
        )

    historial, activaciones = sbc_motor.motor_inferencia(grafo, sbc_motor.base_de_reglas)

    estados = [sbc_motor.format_valor(x) for x in grafo.objects(lote, ing.estadoLote)]
    indicadores_detectados = [
        nombre
        for clave, nombre in sbc_motor.ETIQUETAS_INDICADORES.items()
        if (lote, ing[clave], Literal(True, datatype=XSD.boolean)) in grafo
    ]

    diagnosticos: list[dict[str, str]] = []
    for pred, tipo_causa in [
        (ing.causaColor, "Causa de Color"),
        (ing.causaRaiz, "Causa Raíz"),
        (ing.causaTecnica, "Causa Técnica"),
    ]:
        for causa_uri in grafo.objects(lote, pred):
            cid = sbc_motor.format_valor(causa_uri)
            nombre_legible, exp_legible = sbc_motor.CAUSAS_DESCRIPCION.get(cid, (cid, ""))
            diagnosticos.append(
                {
                    "tipo": tipo_causa,
                    "id": cid,
                    "nombre": nombre_legible,
                    "explicacion": exp_legible,
                }
            )

    origen_acciones: dict[str, list[str]] = {}
    for s, p, o, origen in historial:
        if s == lote and p == ing.recomiendaAccion:
            aid = sbc_motor.format_valor(o)
            origen_acciones.setdefault(aid, [])
            if origen not in origen_acciones[aid]:
                origen_acciones[aid].append(origen)

    acciones_uris = sorted(set(grafo.objects(lote, ing.recomiendaAccion)), key=sbc_motor.format_valor)
    acciones_recomendadas: list[dict[str, str]] = []
    for accion_uri in acciones_uris:
        aid = sbc_motor.format_valor(accion_uri)
        etiqueta = grafo.value(accion_uri, RDFS.label)
        desc = str(etiqueta) if etiqueta else sbc_motor.ACCIONES.get(aid, aid)
        acciones_recomendadas.append(
            {
                "id": aid,
                "descripcion": desc,
                "regla_origen": ", ".join(origen_acciones.get(aid, [])),
                "origenes": origen_acciones.get(aid, []),
            }
        )

    opciones_destino_miel: list[str] = []
    for opcion_uri in sorted(set(grafo.objects(lote, ing.opcionDestinoMiel)), key=sbc_motor.format_valor):
        etiqueta = grafo.value(opcion_uri, RDFS.label)
        opciones_destino_miel.append(str(etiqueta) if etiqueta else sbc_motor.format_valor(opcion_uri))

    advertencias = [str(a) for a in grafo.objects(lote, ing.advertencia)]
    plazos = [str(p) for p in grafo.objects(lote, ing.plazoVerificacion)]

    faltantes: list[str] = []
    notas_validacion: list[str] = []
    if tipo_azucar in ("CTA", "Crudo"):
        faltantes, notas_validacion = sbc_motor.validar_entrada(
            {
                "tipo_azucar": tipo_azucar,
                "mediciones": mediciones_sim,
            }
        )
    elif tipo_azucar == "Organica":
        _, notas_validacion = sbc_motor.validar_entrada(
            {
                "tipo_azucar": "Organica",
                "mediciones": mediciones_sim,
            }
        )

    return {
        "datos_entrada": {
            "id_lote": id_lote,
            "tipo_azucar": tipo_azucar or "Sin definir",
        },
        "faltantes": faltantes,
        "notas_validacion": notas_validacion,
        "estado_lote": estados,
        "indicadores_detectados": indicadores_detectados,
        "diagnosticos": diagnosticos,
        "acciones_recomendadas": acciones_recomendadas,
        "opciones_destino_miel": opciones_destino_miel,
        "advertencias": advertencias,
        "plazos": plazos,
        "activaciones": activaciones,
        "grafo": grafo,
        "lote_uri": lote,
        "hechos_ingresados": list(hechos_ingresados),
    }


def _regla_corta(regla_id: str) -> str:
    return regla_id.split("_", 1)[0]


def seleccionar_recomendacion_unica(resultado: dict[str, Any]) -> dict[str, Any]:
    """
    Aplica la jerarquía de severidad de la documentación técnica sobre la salida
    de `sbc_motor.py` para devolver UNA sola recomendación principal clara.
    """
    hechos = resultado["hechos_ingresados"]
    claves = {h["clave"] for h in hechos}
    acciones_por_id = {a["id"]: a for a in resultado["acciones_recomendadas"]}
    causas_por_id = {d["id"]: d for d in resultado["diagnosticos"]}
    reglas_disparadas = {a["regla"] for a in resultado["activaciones"]}
    estados = set(resultado["estado_lote"])
    grafo: Graph = resultado["grafo"]
    lote: URIRef = resultado["lote_uri"]

    def _nota_contexto() -> str:
        # Ayuda sutil si cargaron parámetro de ficha o bandera fuera sin tipo de azúcar ni loteNoConforme.
        requiere_tipo = bool(
            claves
            & {
                "med:color_ui",
                "med:granulometria_mm",
                "med:retenido_malla25_pct",
                "med:pol_pct",
                "sym:colorFuera",
                "sym:granulometriaFuera",
                "sym:purezaFuera",
                "sym:sedimentosFuera",
            }
        )
        tiene_tipo_o_lote = (
            "ctx:tipo_azucar" in claves or "sym:loteNoConforme" in claves
        )
        if requiere_tipo and not tiene_tipo_o_lote:
            return (
                "Sugerencia: agregá 'Tipo de azúcar' (CTA/Crudo) o 'lote_no_conforme' "
                "para habilitar la evaluación de ficha y el diagnóstico completo."
            )
        if resultado["faltantes"]:
            return (
                "Ficha parcial: faltan "
                + ", ".join(resultado["faltantes"])
                + " para dictaminar Aprobado/No Conforme."
            )
        return ""

    if not hechos:
        return {
            "nivel": "espera",
            "badge": "SIN HECHOS",
            "recomendacion": "Ingresá el primer hecho para iniciar la inferencia.",
            "subtitulo": "La base de hechos comienza vacía. Agregá mediciones, observaciones o hechos simbólicos de a uno.",
            "regla": "—",
            "secundarias": [],
        }

    candidatos: list[tuple[int, dict[str, Any]]] = []

    def agregar(prioridad: int, nivel: str, badge: str, texto: str, regla: str, subtitulo: str) -> None:
        candidatos.append(
            (
                prioridad,
                {
                    "nivel": nivel,
                    "badge": badge,
                    "recomendacion": texto,
                    "subtitulo": subtitulo,
                    "regla": regla,
                },
            )
        )

    # 1. Crítico de planta: R25 (Tacho sucio)
    if "TachoSucio" in causas_por_id or "PararTacho" in acciones_por_id or "LimpiarTacho" in acciones_por_id:
        agregar(
            100,
            "critico",
            "CRÍTICO · TACHO SUCIO",
            "Separar la masa como mala calidad para reproceso, parar el tacho y limpiarlo.",
            "R25",
            "Regla R25 · Causa: Tacho sucio (la falla persiste tras corrección o fue indicada directamente).",
        )

    # 2. Emergencia de calidad: R20 (Grano grande -> descarga inmediata)
    if "DescargarTachoUrgente" in acciones_por_id:
        causa_txt = " · Causa: Semilla insuficiente" if "SemillaInsuficiente" in causas_por_id else ""
        agregar(
            90,
            "critico",
            "EMERGENCIA DE CALIDAD",
            sbc_motor.ACCIONES["DescargarTachoUrgente"],
            "R20",
            f"Regla R20 · Prioridad de corte para evitar mayor crecimiento del cristal{causa_txt}.",
        )

    # 3. Causa raíz física: R23 (Pérdida de vacío)
    if "RecuperarVacio" in acciones_por_id:
        agregar(
            80,
            "correccion",
            "ACCIÓN CORRECTIVA · CAUSA RAÍZ",
            sbc_motor.ACCIONES["RecuperarVacio"],
            "R23",
            "Regla R23 · Causa raíz: Pérdida de vacío (elevó la temperatura y quemó el azúcar).",
        )

    # 4. Corrección térmica directa: R19 (Enfriar tacho)
    if "EnfriarTacho" in acciones_por_id:
        causa_txt = (
            " · Causa: Quemado por temperatura"
            if "QuemadoPorTemperatura" in causas_por_id
            else ""
        )
        agregar(
            75,
            "correccion",
            "ACCIÓN CORRECTIVA",
            sbc_motor.ACCIONES["EnfriarTacho"],
            "R19",
            f"Regla R19 · Temperatura del tacho excedida (> 85 °C o ebullición alta){causa_txt}.",
        )

    # 5. Concentración / evaporación: R24
    if "ConcentrarJugoEvaporacion" in acciones_por_id:
        regla_causa = "R34" if "ConcentracionBajaEnTacho" in causas_por_id else "R17"
        causa_nombre = (
            "Concentración baja en tacho"
            if "ConcentracionBajaEnTacho" in causas_por_id
            else "Jugo de entrada pobre"
        )
        agregar(
            72,
            "correccion",
            "ACCIÓN CORRECTIVA",
            sbc_motor.ACCIONES["ConcentrarJugoEvaporacion"],
            "R24",
            f"Regla R24 (vía {regla_causa}) · Causa: {causa_nombre}.",
        )

    # 6. Semilla: R21 / R22
    if "AumentarSemilla" in acciones_por_id:
        agregar(
            70,
            "correccion",
            "ACCIÓN CORRECTIVA",
            sbc_motor.ACCIONES["AumentarSemilla"],
            "R21",
            "Regla R21 · Causa: Semilla insuficiente.",
        )
    if "DisminuirSemilla" in acciones_por_id:
        agregar(
            70,
            "correccion",
            "ACCIÓN CORRECTIVA",
            sbc_motor.ACCIONES["DisminuirSemilla"],
            "R22",
            "Regla R22 · Causa: Exceso de semilla.",
        )

    # 7. Lavado en centrífuga: R38 / R39 (y R37 si aún falta dirección claro/oscuro)
    if "AumentarTiempoLavado" in acciones_por_id:
        agregar(
            68,
            "correccion",
            "ACCIÓN CORRECTIVA",
            sbc_motor.ACCIONES["AumentarTiempoLavado"],
            "R38",
            "Regla R38 · Causa de color: Lavado en centrífuga (color oscuro con temp. normal).",
        )
    if "ReducirTiempoLavado" in acciones_por_id:
        agregar(
            68,
            "correccion",
            "ACCIÓN CORRECTIVA",
            sbc_motor.ACCIONES["ReducirTiempoLavado"],
            "R39",
            "Regla R39 · Causa de color: Lavado en centrífuga (color demasiado claro).",
        )
    if "LavadoCentrifuga" in causas_por_id and not (
        {"AumentarTiempoLavado", "ReducirTiempoLavado"} & set(acciones_por_id)
    ):
        agregar(
            66,
            "correccion",
            "DIAGNÓSTICO DE COLOR",
            "Revisar el ciclo y tiempo de lavado en centrífuga (color fuera con temperatura ≤ 70 °C).",
            "R37",
            "Regla R37 · Agregá si el color se ve oscuro o demasiado claro para indicar aumento o reducción.",
        )

    # 8. Sedimentos / Zaranda: R31 / R32
    if "AjustarZaranda" in acciones_por_id:
        agregar(
            65,
            "correccion",
            "ACCIÓN CORRECTIVA",
            sbc_motor.ACCIONES["AjustarZaranda"],
            "R31",
            "Regla R31 · Sedimentos fuera de ficha (> 30 mg/kg); revisar tachos y zaranda (R32).",
        )
    elif "RevisarTachosYZaranda" in acciones_por_id:
        agregar(
            64,
            "correccion",
            "DIAGNÓSTICO DE SEDIMENTOS",
            sbc_motor.ACCIONES["RevisarTachosYZaranda"],
            "R32",
            "Regla R32 · Sedimentos por encima del límite permitido.",
        )

    # 9. Cierre de seguimiento exitoso: R56
    if "VolverMuestreoNormal" in acciones_por_id:
        agregar(
            60,
            "aprobado",
            "CORRECCIÓN LOGRADA",
            sbc_motor.ACCIONES["VolverMuestreoNormal"],
            "R56",
            "Regla R56 · Dos muestras horarias consecutivas conformes a ficha.",
        )

    # 10. Lote Aprobado: R11
    if "Aprobado" in estados and "NoConforme" not in estados:
        agregar(
            58,
            "aprobado",
            "LOTE APROBADO",
            "Lote aprobado: todos los parámetros cumplen la ficha técnica del cliente; continuar hacia embolsado.",
            "R11",
            "Regla R11 · Cumplimiento completo de Color, Granulometría, Pol y Sedimentos.",
        )

    # 11. Descarga normal a 92 °Bx: R53
    if "DescargarTachoPorBrix92" in acciones_por_id:
        agregar(
            55,
            "aprobado",
            "OPERACIÓN NORMAL",
            sbc_motor.ACCIONES["DescargarTachoPorBrix92"],
            "R53",
            "Regla R53 · La masa cocida alcanzó 92 °Bx.",
        )

    # 12. Alertas preventivas y contingencias de contexto
    if "R55_TemperaturaAlerta" in reglas_disparadas:
        agregar(
            50,
            "alerta",
            "ALERTA PREVENTIVA",
            sbc_motor.ACCIONES["AvisarTachero"],
            "R55",
            "Regla R55 · Temperatura entre > 70 y 85 °C (verificar vacío sin enfriar todavía).",
        )
    if "RevisarTemperaturaYBrix" in acciones_por_id:
        agregar(
            48,
            "alerta",
            "ALERTA TEMPRANA",
            sbc_motor.ACCIONES["RevisarTemperaturaYBrix"],
            "R29",
            "Regla R29 · Color oscuro detectado en tacho antes del reporte de laboratorio.",
        )
    if "AvisarMaestrosAzucareros" in acciones_por_id:
        agregar(
            47,
            "alerta",
            "ALERTA OPERATIVA",
            sbc_motor.ACCIONES["AvisarMaestrosAzucareros"],
            "R33",
            "Regla R33 · Grano chico detectado.",
        )
    if "MaestroSegundaPasaPrimera" in acciones_por_id:
        agregar(
            46,
            "alerta",
            "CONTINGENCIA DE TURNO",
            "El maestro de segunda pasa a primera por ausencia del maestro de primera; respetar grano y especialmente temperatura.",
            "R28",
            "Regla R28 · Prioridad de control: Temperatura.",
        )
    if "AvisarAzucarHumedaSecador" in acciones_por_id:
        agregar(
            45,
            "alerta",
            "ALARMA EN SECADORES",
            sbc_motor.ACCIONES["AvisarAzucarHumedaSecador"],
            "R42",
            "Regla R42 · Humedad alta en secadores.",
        )
    if "AvisarTerronesSecador" in acciones_por_id:
        agregar(
            44,
            "alerta",
            "OBSERVACIÓN EN SECADORES",
            sbc_motor.ACCIONES["AvisarTerronesSecador"],
            "R41",
            "Regla R41 · Humedad baja (formación de terrones).",
        )
    if "NoRetamizarDuranteProceso" in acciones_por_id:
        agregar(
            43,
            "alerta",
            "RESTRICCIÓN DE ZARANDA",
            sbc_motor.ACCIONES["NoRetamizarDuranteProceso"],
            "R35",
            "Regla R35 · Granulometría fuera detectada en zaranda durante proceso continuo.",
        )
    if "RetamizarLoteTerminado" in acciones_por_id:
        agregar(
            43,
            "alerta",
            "REPROCESO EN ZARANDA",
            sbc_motor.ACCIONES["RetamizarLoteTerminado"],
            "R36",
            "Regla R36 · Lote terminado de producir con granulometría fuera.",
        )

    # 13. Destino de lote rechazado / en depósito (cuando no hay acción correctiva específica superior)
    if "sym:mielReingresada" in claves and "DecisionJefeTurno" in acciones_por_id:
        agregar(
            40,
            "alerta",
            "DECISIÓN JEFE DE TURNO",
            "Elegir destino de la miel reingresada: tanque de jugo encalado, miel de segunda o diluir en otro sector.",
            "R45",
            "Regla R45 · Decisión asignada al jefe de turno (no se automatiza).",
        )
    if "sym:loteEnDeposito" in claves and "LicuarAzucarYReingresar" in acciones_por_id:
        agregar(
            39,
            "alerta",
            "LOTE EN DEPÓSITO",
            sbc_motor.ACCIONES["LicuarAzucarYReingresar"],
            "R44",
            "Regla R44 · Convertir en miel y reingresar al circuito (luego aplica R45).",
        )
    if "SepararMasaParaReproceso" in acciones_por_id:
        agregar(
            35,
            "correccion",
            "LOTE NO CONFORME",
            sbc_motor.ACCIONES["SepararMasaParaReproceso"],
            "R43",
            "Regla R43 · El lote no cumple la ficha técnica; laboratorio rechaza y deriva a depósito.",
        )

    # 14. Muestreo, siembra y tratamiento químico por tipo de azúcar
    if "AvisarLaboratorio" in acciones_por_id or "TomarMuestrasInstantaneas" in acciones_por_id:
        agregar(
            30,
            "alerta",
            "MUESTREO INSTANTÁNEO",
            "Avisar al laboratorio para tomar hasta 2-3 muestras instantáneas por hora.",
            "R50",
            "Regla R50 · Desvío visual de color detectado por el jefe de turno.",
        )
    if "MuestraSedimentos" in acciones_por_id:
        agregar(
            28,
            "info",
            "CONTROL DE DESCARGA",
            sbc_motor.ACCIONES["MuestraSedimentos"],
            "R51",
            "Regla R51 · Tacho descargado a centrífugas.",
        )
    if "SembrarCantidadEstandar" in acciones_por_id:
        agregar(
            26,
            "info",
            "CRITERIO DE SIEMBRA",
            sbc_motor.ACCIONES["SembrarCantidadEstandar"],
            "R30",
            "Regla R30 · Procedimiento estándar al sembrar el tacho.",
        )
    if "TomarMuestraLaboratorio" in acciones_por_id:
        agregar(
            24,
            "info",
            "MUESTREO DE LABORATORIO",
            sbc_motor.ACCIONES["TomarMuestraLaboratorio"],
            "R49",
            "Regla R49 · Rutina horaria o inicio de turno.",
        )
    if "MuestrearMaestroCada15Min" in acciones_por_id and "R54_MuestreoTachero" in reglas_disparadas:
        agregar(
            22,
            "info",
            "CONTROL EN TACHO",
            sbc_motor.ACCIONES["MuestrearMaestroCada15Min"],
            "R54",
            "Regla R54 · Tacho en cocción.",
        )
    if "UsarSoloCal" in acciones_por_id:
        agregar(
            15,
            "info",
            "TRATAMIENTO ORGÁNICA",
            sbc_motor.ACCIONES["UsarSoloCal"],
            "R47",
            "Regla R47 · Parámetro químico para azúcar orgánica.",
        )
    if "UsarAditivosDOR" in acciones_por_id:
        agregar(
            14,
            "info",
            "TRATAMIENTO CTA",
            sbc_motor.ACCIONES["UsarAditivosDOR"],
            "R48",
            "Regla R48 · Tratamiento químico base para azúcar CTA.",
        )

    if not candidatos:
        nota = _nota_contexto()
        sub = nota or "Los hechos actuales están en rango normal o aún no completan una regla."
        return {
            "nivel": "espera",
            "badge": "EN EVALUACIÓN",
            "recomendacion": "Aún no hay una recomendación definitiva. Seguí agregando hechos.",
            "subtitulo": sub,
            "regla": "—",
            "secundarias": [],
        }

    candidatos.sort(key=lambda item: -item[0])
    ganadora = dict(candidatos[0][1])

    # Nota contextual discreta si falta info para dictaminar ficha o diagnóstico
    nota = _nota_contexto()
    if nota and ganadora["regla"] in ("R47", "R48", "R19", "R55"):
        ganadora["subtitulo"] = f"{ganadora['subtitulo']}\n{nota}"

    # Construir lista de elementos secundarios para la vista "Ver por qué / regla"
    secundarias: list[str] = []
    for a in resultado["acciones_recomendadas"]:
        reg_orig = ", ".join(_regla_corta(r) for r in a["origenes"])
        if reg_orig == ganadora["regla"]:
            continue
        secundarias.append(f"[{reg_orig}] {a['descripcion']}")
    for adv in resultado["advertencias"]:
        secundarias.append(f"[R40 - Advertencia] {adv}")
    for plazo in resultado["plazos"]:
        secundarias.append(f"[R26 - Seguimiento] Verificar efecto en {plazo}.")
    if resultado["opciones_destino_miel"] and ganadora["regla"] != "R45":
        secundarias.append(
            "[R45 - Opciones jefe de turno] " + " | ".join(resultado["opciones_destino_miel"])
        )

    # También incluimos causas deducidas que no hayan sido la primaria
    if (lote, ing.causaTecnica, ing.SemillaInsuficiente) in grafo and ganadora["regla"] == "R20":
        secundarias.insert(
            0,
            "[R15/R21] Además se diagnosticó semilla insuficiente; para la próxima templa aumentar semilla (100–150).",
        )

    ganadora["secundarias"] = secundarias
    return ganadora


def _habilitar_hidpi_windows() -> None:
    """Activa escalado High-DPI en Windows antes de crear la ventana raíz."""
    if sys.platform != "win32":
        return
    try:
        import ctypes

        try:
            ctypes.windll.shcore.SetProcessDpiAwareness(1)
        except Exception:
            ctypes.windll.user32.SetProcessDPIAware()
    except Exception:
        pass


def _aplicar_barra_titulo_windows(ventana: tk.Tk | tk.Toplevel, oscuro: bool) -> None:
    """Sincroniza la barra de título nativa de Windows con el tema oscuro/claro."""
    if sys.platform != "win32":
        return
    try:
        import ctypes

        ventana.update_idletasks()
        hwnd = ctypes.windll.user32.GetParent(ventana.winfo_id()) or ventana.winfo_id()
        valor = ctypes.c_int(1 if oscuro else 0)
        for attr in (20, 19):
            res = ctypes.windll.dwmapi.DwmSetWindowAttribute(
                hwnd,
                attr,
                ctypes.byref(valor),
                ctypes.sizeof(valor),
            )
            if res == 0:
                break
    except Exception:
        pass


TEMAS: dict[str, dict[str, Any]] = {
    "dark": {
        "bg": "#0B1120",
        "card": "#1E293B",
        "border": "#2D3A4F",
        "input_bg": "#0F172A",
        "input_border": "#334155",
        "list_bg": "#0F172A",
        "fg": "#F1F5F9",
        "fg_sec": "#94A3B8",
        "fg_field": "#CBD5E1",
        "accent": "#38BDF8",
        "accent_hover": "#7DD3FC",
        "accent_active": "#0EA5E9",
        "accent_fg": "#082F49",
        "btn_sec_bg": "#273549",
        "btn_sec_hover": "#334155",
        "btn_sec_active": "#1E293B",
        "btn_sec_fg": "#F1F5F9",
        "btn_sec_border": "#475569",
        "disabled_bg": "#172033",
        "disabled_fg": "#64748B",
        "select_bg": "#0369A1",
        "select_fg": "#F8FAFC",
        "scroll_trough": "#0F172A",
        "scroll_bg": "#334155",
        "scroll_active": "#475569",
        "arrow": "#CBD5E1",
        "rec": {
            "espera": ("#334155", "#E2E8F0", "#0F172A", "#F1F5F9", "#94A3B8"),
            "info": ("#0C4A6E", "#BAE6FD", "#0F2537", "#E0F2FE", "#7DD3FC"),
            "aprobado": ("#065F46", "#A7F3D0", "#0B2E26", "#D1FAE5", "#6EE7B7"),
            "alerta": ("#78350F", "#FDE68A", "#2F210A", "#FEF3C7", "#FCD34D"),
            "correccion": ("#7C2D12", "#FED7AA", "#311A0E", "#FFEDD5", "#FDBA74"),
            "critico": ("#881337", "#FECDD3", "#33111D", "#FFE4E6", "#FDA4AF"),
        },
    },
    "light": {
        "bg": "#F3F5F8",
        "card": "#FFFFFF",
        "border": "#CBD5E1",
        "input_bg": "#FFFFFF",
        "input_border": "#CBD5E1",
        "list_bg": "#F8FAFC",
        "fg": "#0F172A",
        "fg_sec": "#475569",
        "fg_field": "#334155",
        "accent": "#0284C7",
        "accent_hover": "#0369A1",
        "accent_active": "#075985",
        "accent_fg": "#FFFFFF",
        "btn_sec_bg": "#F1F5F9",
        "btn_sec_hover": "#E2E8F0",
        "btn_sec_active": "#CBD5E1",
        "btn_sec_fg": "#0F172A",
        "btn_sec_border": "#CBD5E1",
        "disabled_bg": "#F1F5F9",
        "disabled_fg": "#94A3B8",
        "select_bg": "#DBEAFE",
        "select_fg": "#1E3A8A",
        "scroll_trough": "#F1F5F9",
        "scroll_bg": "#CBD5E1",
        "scroll_active": "#94A3B8",
        "arrow": "#334155",
        "rec": {
            "espera": ("#E2E8F0", "#334155", "#F8FAFC", "#0F172A", "#475569"),
            "info": ("#DBEAFE", "#1E40AF", "#EFF6FF", "#1E3A8A", "#1E40AF"),
            "aprobado": ("#D1FAE5", "#065F46", "#ECFDF5", "#064E3B", "#065F46"),
            "alerta": ("#FEF3C7", "#92400E", "#FFFBEB", "#78350F", "#92400E"),
            "correccion": ("#FFEDD5", "#9A3412", "#FFF7ED", "#7C2D12", "#9A3412"),
            "critico": ("#FFE4E6", "#9F1239", "#FFF1F2", "#881337", "#9F1239"),
        },
    },
}


class SBCApp:
    def __init__(self, root: tk.Tk) -> None:
        self.root = root
        self.root.title("SBC · Ingenio La Esperanza")
        self.root.geometry("960x640")
        self.root.minsize(820, 540)

        self.tema_actual: str = "dark"
        self.hechos_ingresados: list[dict[str, Any]] = []
        self.resultado_actual: dict[str, Any] | None = None
        self.recomendacion_actual: dict[str, Any] | None = None
        self.hechos_filtrados: list[DefinicionHecho] = list(CATALOGO_HECHOS)
        self._ventanas_detalle: list[tuple[tk.Toplevel, tk.Text]] = []

        # Precompilar reglas una sola vez al iniciar para respuesta inmediata.
        sbc_motor.preparar_reglas()

        self.style = ttk.Style()
        try:
            self.style.theme_use("clam")
        except tk.TclError:
            pass

        self._configurar_estilos()
        self._construir_ui()
        self._aplicar_tema()
        self._actualizar_lista_hechos_disponibles()
        self._recalcular_inferencia()

    def _configurar_estilos(self) -> None:
        t = TEMAS[self.tema_actual]
        style = self.style

        style.configure("TFrame", background=t["bg"])
        style.configure("App.TFrame", background=t["bg"])
        style.configure("Card.TFrame", background=t["card"], relief="flat")

        style.configure("TLabel", background=t["bg"], foreground=t["fg"])
        style.configure("Header.TLabel", background=t["bg"], foreground=t["fg"], font=("Segoe UI", 16, "bold"))
        style.configure("Subheader.TLabel", background=t["bg"], foreground=t["fg_sec"], font=("Segoe UI", 10))
        style.configure("Section.TLabel", background=t["card"], foreground=t["fg"], font=("Segoe UI", 11, "bold"))
        style.configure("Field.TLabel", background=t["card"], foreground=t["fg_field"], font=("Segoe UI", 9, "bold"))
        style.configure("Hint.TLabel", background=t["card"], foreground=t["fg_sec"], font=("Segoe UI", 9))

        style.configure(
            "TButton",
            background=t["btn_sec_bg"],
            foreground=t["btn_sec_fg"],
            bordercolor=t["btn_sec_border"],
            lightcolor=t["btn_sec_bg"],
            darkcolor=t["btn_sec_bg"],
            focuscolor=t["accent"],
            relief="flat",
            borderwidth=1,
            padding=(10, 5),
        )
        style.map(
            "TButton",
            background=[
                ("disabled", t["disabled_bg"]),
                ("pressed", t["btn_sec_active"]),
                ("active", t["btn_sec_hover"]),
            ],
            foreground=[("disabled", t["disabled_fg"])],
            bordercolor=[("focus", t["accent"]), ("active", t["accent"])],
        )

        style.configure(
            "Primary.TButton",
            background=t["accent"],
            foreground=t["accent_fg"],
            bordercolor=t["accent"],
            lightcolor=t["accent"],
            darkcolor=t["accent"],
            focuscolor=t["accent_hover"],
            relief="flat",
            borderwidth=1,
            font=("Segoe UI", 10, "bold"),
            padding=(12, 6),
        )
        style.map(
            "Primary.TButton",
            background=[
                ("disabled", t["disabled_bg"]),
                ("pressed", t["accent_active"]),
                ("active", t["accent_hover"]),
            ],
            foreground=[("disabled", t["disabled_fg"])],
            bordercolor=[("active", t["accent_hover"]), ("focus", t["accent_hover"])],
        )

        style.configure(
            "Secondary.TButton",
            background=t["btn_sec_bg"],
            foreground=t["btn_sec_fg"],
            bordercolor=t["btn_sec_border"],
            lightcolor=t["btn_sec_bg"],
            darkcolor=t["btn_sec_bg"],
            focuscolor=t["accent"],
            relief="flat",
            borderwidth=1,
            font=("Segoe UI", 9),
            padding=(10, 5),
        )
        style.map(
            "Secondary.TButton",
            background=[
                ("disabled", t["disabled_bg"]),
                ("pressed", t["btn_sec_active"]),
                ("active", t["btn_sec_hover"]),
            ],
            foreground=[("disabled", t["disabled_fg"])],
            bordercolor=[("focus", t["accent"]), ("active", t["accent"])],
        )

        style.configure(
            "TEntry",
            fieldbackground=t["input_bg"],
            foreground=t["fg"],
            insertcolor=t["fg"],
            bordercolor=t["input_border"],
            lightcolor=t["input_bg"],
            darkcolor=t["input_bg"],
            selectbackground=t["select_bg"],
            selectforeground=t["select_fg"],
            padding=(6, 4),
        )
        style.map(
            "TEntry",
            fieldbackground=[("disabled", t["disabled_bg"])],
            foreground=[("disabled", t["disabled_fg"])],
            bordercolor=[("focus", t["accent"]), ("active", t["border"])],
        )

        style.configure(
            "TCombobox",
            fieldbackground=t["input_bg"],
            background=t["btn_sec_bg"],
            foreground=t["fg"],
            arrowcolor=t["arrow"],
            bordercolor=t["input_border"],
            lightcolor=t["btn_sec_bg"],
            darkcolor=t["btn_sec_bg"],
            selectbackground=t["select_bg"],
            selectforeground=t["select_fg"],
            padding=(6, 4),
        )
        style.map(
            "TCombobox",
            fieldbackground=[
                ("readonly", "disabled", t["disabled_bg"]),
                ("readonly", t["input_bg"]),
                ("disabled", t["disabled_bg"]),
            ],
            background=[
                ("readonly", "active", t["btn_sec_hover"]),
                ("readonly", t["btn_sec_bg"]),
                ("active", t["btn_sec_hover"]),
                ("disabled", t["disabled_bg"]),
            ],
            foreground=[
                ("disabled", t["disabled_fg"]),
                ("readonly", t["fg"]),
            ],
            selectbackground=[("readonly", t["input_bg"])],
            selectforeground=[("readonly", t["fg"])],
            arrowcolor=[("disabled", t["disabled_fg"]), ("readonly", t["arrow"])],
            bordercolor=[("focus", t["accent"]), ("active", t["accent"])],
        )

        style.configure(
            "TScrollbar",
            background=t["scroll_bg"],
            troughcolor=t["scroll_trough"],
            bordercolor=t["border"],
            lightcolor=t["scroll_bg"],
            darkcolor=t["scroll_bg"],
            arrowcolor=t["arrow"],
            relief="flat",
        )
        style.map(
            "TScrollbar",
            background=[
                ("pressed", t["scroll_active"]),
                ("active", t["scroll_active"]),
            ],
        )

        self.root.option_add("*TCombobox*Listbox.background", t["list_bg"])
        self.root.option_add("*TCombobox*Listbox.foreground", t["fg"])
        self.root.option_add("*TCombobox*Listbox.selectBackground", t["select_bg"])
        self.root.option_add("*TCombobox*Listbox.selectForeground", t["select_fg"])

    def _construir_ui(self) -> None:
        contenedor = ttk.Frame(self.root, style="App.TFrame", padding=18)
        contenedor.pack(fill=tk.BOTH, expand=True)

        # --- Encabezado ---
        header = ttk.Frame(contenedor, style="App.TFrame")
        header.pack(fill=tk.X, pady=(0, 12))

        titulos = ttk.Frame(header, style="App.TFrame")
        titulos.pack(side=tk.LEFT, fill=tk.X, expand=True)
        ttk.Label(titulos, text="Asesor SBC — Ingenio La Esperanza", style="Header.TLabel").pack(anchor="w")
        ttk.Label(
            titulos,
            text="Ingresá los hechos uno a uno para obtener la recomendación correspondiente.",
            style="Subheader.TLabel",
        ).pack(anchor="w", pady=(2, 0))

        acciones_header = ttk.Frame(header, style="App.TFrame")
        acciones_header.pack(side=tk.RIGHT, anchor="center")
        self.btn_tema = ttk.Button(
            acciones_header,
            text="☀ Tema Claro",
            style="Secondary.TButton",
            command=self._alternar_tema,
        )
        self.btn_tema.pack(side=tk.LEFT, padx=(0, 8))
        ttk.Button(
            acciones_header,
            text="Nuevo caso (Reiniciar)",
            style="Secondary.TButton",
            command=self._reiniciar_caso,
        ).pack(side=tk.LEFT)

        # --- 1. Panel de ingreso de hechos ---
        self.card_ingreso = tk.Frame(
            contenedor,
            bg=TEMAS[self.tema_actual]["card"],
            highlightbackground=TEMAS[self.tema_actual]["border"],
            highlightthickness=1,
            padx=16,
            pady=14,
        )
        self.card_ingreso.pack(fill=tk.X, pady=(0, 12))

        ttk.Label(self.card_ingreso, text="1. Ingresar un hecho", style="Section.TLabel").grid(
            row=0, column=0, columnspan=4, sticky="w", pady=(0, 10)
        )

        ttk.Label(self.card_ingreso, text="Categoría", style="Field.TLabel").grid(row=1, column=0, sticky="w", padx=(0, 8))
        ttk.Label(self.card_ingreso, text="Hecho", style="Field.TLabel").grid(row=1, column=1, sticky="w", padx=(0, 8))
        ttk.Label(self.card_ingreso, text="Valor", style="Field.TLabel").grid(row=1, column=2, sticky="w", padx=(0, 8))

        self.var_categoria = tk.StringVar(value="Todas")
        self.combo_categoria = ttk.Combobox(
            self.card_ingreso,
            textvariable=self.var_categoria,
            values=CATEGORIAS_HECHOS,
            state="readonly",
            width=20,
            font=("Segoe UI", 10),
        )
        self.combo_categoria.grid(row=2, column=0, sticky="ew", padx=(0, 10))
        self.combo_categoria.bind("<<ComboboxSelected>>", lambda _e: self._actualizar_lista_hechos_disponibles())

        self.var_hecho = tk.StringVar()
        self.combo_hecho = ttk.Combobox(
            self.card_ingreso,
            textvariable=self.var_hecho,
            state="readonly",
            width=40,
            font=("Segoe UI", 10),
        )
        self.combo_hecho.grid(row=2, column=1, sticky="ew", padx=(0, 10))
        self.combo_hecho.bind("<<ComboboxSelected>>", lambda _e: self._al_seleccionar_hecho())

        self.frame_valor = tk.Frame(self.card_ingreso, bg=TEMAS[self.tema_actual]["card"])
        self.frame_valor.grid(row=2, column=2, sticky="ew", padx=(0, 10))

        self.var_valor = tk.StringVar()
        self.entry_valor = ttk.Entry(self.frame_valor, textvariable=self.var_valor, width=14, font=("Segoe UI", 10))
        self.entry_valor.bind("<Return>", lambda _e: self._agregar_hecho())

        self.combo_valor = ttk.Combobox(
            self.frame_valor,
            textvariable=self.var_valor,
            state="readonly",
            width=18,
            font=("Segoe UI", 10),
        )
        self.combo_valor.bind("<Return>", lambda _e: self._agregar_hecho())

        self.lbl_unidad = tk.Label(
            self.frame_valor,
            text="",
            bg=TEMAS[self.tema_actual]["card"],
            fg=TEMAS[self.tema_actual]["fg_sec"],
            font=("Segoe UI", 9, "bold"),
        )

        self.btn_agregar = ttk.Button(
            self.card_ingreso,
            text="+ Agregar hecho",
            style="Primary.TButton",
            command=self._agregar_hecho,
        )
        self.btn_agregar.grid(row=2, column=3, sticky="e")

        self.lbl_ayuda = ttk.Label(self.card_ingreso, text="", style="Hint.TLabel")
        self.lbl_ayuda.grid(row=3, column=0, columnspan=4, sticky="w", pady=(8, 0))

        self.card_ingreso.columnconfigure(1, weight=3)
        self.card_ingreso.columnconfigure(2, weight=1)

        # --- Cuerpo principal: izquierda hechos / derecha recomendación única ---
        cuerpo = ttk.Frame(contenedor, style="App.TFrame")
        cuerpo.pack(fill=tk.BOTH, expand=True)
        cuerpo.columnconfigure(0, weight=5)
        cuerpo.columnconfigure(1, weight=7)
        cuerpo.rowconfigure(0, weight=1)

        # Izquierda: Base de hechos ingresados
        self.card_hechos = tk.Frame(
            cuerpo,
            bg=TEMAS[self.tema_actual]["card"],
            highlightbackground=TEMAS[self.tema_actual]["border"],
            highlightthickness=1,
            padx=14,
            pady=14,
        )
        self.card_hechos.grid(row=0, column=0, sticky="nsew", padx=(0, 10))

        self.top_hechos = tk.Frame(self.card_hechos, bg=TEMAS[self.tema_actual]["card"])
        self.top_hechos.pack(fill=tk.X, pady=(0, 8))
        ttk.Label(self.top_hechos, text="2. Hechos ingresados", style="Section.TLabel").pack(side=tk.LEFT)
        self.lbl_contador_hechos = tk.Label(
            self.top_hechos,
            text="0 hechos",
            bg=TEMAS[self.tema_actual]["card"],
            fg=TEMAS[self.tema_actual]["fg_sec"],
            font=("Segoe UI", 9),
        )
        self.lbl_contador_hechos.pack(side=tk.RIGHT)

        self.list_wrap = tk.Frame(self.card_hechos, bg=TEMAS[self.tema_actual]["card"])
        self.list_wrap.pack(fill=tk.BOTH, expand=True)

        scroll = ttk.Scrollbar(self.list_wrap, orient=tk.VERTICAL)
        self.listbox_hechos = tk.Listbox(
            self.list_wrap,
            yscrollcommand=scroll.set,
            font=("Segoe UI", 10),
            bg=TEMAS[self.tema_actual]["list_bg"],
            fg=TEMAS[self.tema_actual]["fg"],
            selectbackground=TEMAS[self.tema_actual]["select_bg"],
            selectforeground=TEMAS[self.tema_actual]["select_fg"],
            borderwidth=0,
            highlightthickness=1,
            highlightbackground=TEMAS[self.tema_actual]["border"],
            activestyle="none",
        )
        scroll.config(command=self.listbox_hechos.yview)
        self.listbox_hechos.pack(side=tk.LEFT, fill=tk.BOTH, expand=True)
        scroll.pack(side=tk.RIGHT, fill=tk.Y)

        self.bot_hechos = tk.Frame(self.card_hechos, bg=TEMAS[self.tema_actual]["card"])
        self.bot_hechos.pack(fill=tk.X, pady=(10, 0))
        self.btn_quitar = ttk.Button(
            self.bot_hechos,
            text="Quitar seleccionado",
            style="Secondary.TButton",
            command=self._quitar_hecho_seleccionado,
        )
        self.btn_quitar.pack(side=tk.LEFT)

        # Derecha: Tarjeta única de recomendación
        self.card_rec = tk.Frame(
            cuerpo,
            bg=TEMAS[self.tema_actual]["card"],
            highlightbackground=TEMAS[self.tema_actual]["border"],
            highlightthickness=1,
            padx=20,
            pady=18,
        )
        self.card_rec.grid(row=0, column=1, sticky="nsew")

        self.top_rec = tk.Frame(self.card_rec, bg=TEMAS[self.tema_actual]["card"])
        self.top_rec.pack(fill=tk.X)
        ttk.Label(self.top_rec, text="3. Recomendación del sistema", style="Section.TLabel").pack(side=tk.LEFT)

        rec_espera = TEMAS[self.tema_actual]["rec"]["espera"]
        self.lbl_badge = tk.Label(
            self.top_rec,
            text="SIN HECHOS",
            bg=rec_espera[0],
            fg=rec_espera[1],
            font=("Segoe UI", 9, "bold"),
            padx=10,
            pady=3,
        )
        self.lbl_badge.pack(side=tk.RIGHT)

        self.frame_banner = tk.Frame(self.card_rec, bg=rec_espera[2], padx=18, pady=22)
        self.frame_banner.pack(fill=tk.BOTH, expand=True, pady=(14, 14))

        self.lbl_recomendacion = tk.Label(
            self.frame_banner,
            text="",
            bg=rec_espera[2],
            fg=rec_espera[3],
            font=("Segoe UI", 16, "bold"),
            wraplength=430,
            justify="left",
            anchor="nw",
        )
        self.lbl_recomendacion.pack(fill=tk.X, anchor="nw")

        self.lbl_subtitulo_rec = tk.Label(
            self.frame_banner,
            text="",
            bg=rec_espera[2],
            fg=rec_espera[4],
            font=("Segoe UI", 10),
            wraplength=430,
            justify="left",
            anchor="nw",
        )
        self.lbl_subtitulo_rec.pack(fill=tk.X, anchor="nw", pady=(12, 0))

        self.bot_rec = tk.Frame(self.card_rec, bg=TEMAS[self.tema_actual]["card"])
        self.bot_rec.pack(fill=tk.X)

        self.lbl_resumen_motor = tk.Label(
            self.bot_rec,
            text="",
            bg=TEMAS[self.tema_actual]["card"],
            fg=TEMAS[self.tema_actual]["fg_sec"],
            font=("Segoe UI", 9),
        )
        self.lbl_resumen_motor.pack(side=tk.LEFT)

        self.btn_ver_porque = ttk.Button(
            self.bot_rec,
            text="Ver por qué / regla",
            style="Secondary.TButton",
            command=self._abrir_detalle_explicacion,
        )
        self.btn_ver_porque.pack(side=tk.RIGHT)

    def _alternar_tema(self) -> None:
        self.tema_actual = "light" if self.tema_actual == "dark" else "dark"
        self._aplicar_tema()

    def _aplicar_tema(self) -> None:
        t = TEMAS[self.tema_actual]
        oscuro = self.tema_actual == "dark"

        self._configurar_estilos()
        self.root.configure(bg=t["bg"])
        self.btn_tema.config(text="☀ Tema Claro" if oscuro else "🌙 Tema Oscuro")

        for card in (self.card_ingreso, self.card_hechos, self.card_rec):
            card.config(bg=t["card"], highlightbackground=t["border"], highlightcolor=t["border"])

        for frame_interno in (
            self.frame_valor,
            self.top_hechos,
            self.list_wrap,
            self.bot_hechos,
            self.top_rec,
            self.bot_rec,
        ):
            frame_interno.config(bg=t["card"])

        for lbl in (self.lbl_unidad, self.lbl_contador_hechos, self.lbl_resumen_motor):
            lbl.config(bg=t["card"], fg=t["fg_sec"])

        self.listbox_hechos.config(
            bg=t["list_bg"],
            fg=t["fg"],
            selectbackground=t["select_bg"],
            selectforeground=t["select_fg"],
            highlightbackground=t["border"],
            highlightcolor=t["accent"],
        )

        # Actualizar listboxes desplegables de combobox ya instanciados.
        for combo in (self.combo_categoria, self.combo_hecho, self.combo_valor):
            try:
                popdown = self.root.tk.call("ttk::combobox::PopdownWindow", str(combo))
                lb_path = f"{popdown}.f.l"
                if self.root.tk.call("winfo", "exists", lb_path):
                    self.root.tk.call(
                        lb_path,
                        "configure",
                        "-background",
                        t["list_bg"],
                        "-foreground",
                        t["fg"],
                        "-selectbackground",
                        t["select_bg"],
                        "-selectforeground",
                        t["select_fg"],
                    )
            except tk.TclError:
                pass

        if self.recomendacion_actual is not None and self.resultado_actual is not None:
            self._pintar_recomendacion(self.recomendacion_actual, self.resultado_actual)

        _aplicar_barra_titulo_windows(self.root, oscuro=oscuro)

        ventanas_vivas: list[tuple[tk.Toplevel, tk.Text]] = []
        for win, txt in self._ventanas_detalle:
            if win.winfo_exists():
                win.configure(bg=t["bg"])
                txt.configure(
                    bg=t["list_bg"],
                    fg=t["fg"],
                    insertbackground=t["fg"],
                    selectbackground=t["select_bg"],
                    selectforeground=t["select_fg"],
                    highlightbackground=t["border"],
                    highlightcolor=t["accent"],
                )
                _aplicar_barra_titulo_windows(win, oscuro=oscuro)
                ventanas_vivas.append((win, txt))
        self._ventanas_detalle = ventanas_vivas

    def _formato_opcion_combo(self, defn: DefinicionHecho) -> str:
        if self.var_categoria.get() == "Todas":
            return f"[{defn.categoria}] {defn.etiqueta}"
        return defn.etiqueta

    def _actualizar_lista_hechos_disponibles(self) -> None:
        cat = self.var_categoria.get()
        if cat == "Todas":
            self.hechos_filtrados = list(CATALOGO_HECHOS)
        else:
            self.hechos_filtrados = [h for h in CATALOGO_HECHOS if h.categoria == cat]

        etiquetas = [self._formato_opcion_combo(h) for h in self.hechos_filtrados]
        self.combo_hecho["values"] = etiquetas
        if etiquetas:
            self.combo_hecho.current(0)
            self._al_seleccionar_hecho()

    def _hecho_seleccionado(self) -> DefinicionHecho | None:
        idx = self.combo_hecho.current()
        if idx < 0 or idx >= len(self.hechos_filtrados):
            return None
        return self.hechos_filtrados[idx]

    def _al_seleccionar_hecho(self) -> None:
        defn = self._hecho_seleccionado()
        if defn is None:
            return

        for w in (self.entry_valor, self.combo_valor, self.lbl_unidad):
            w.pack_forget()

        if defn.tipo == "decimal":
            self.var_valor.set(defn.default_valor)
            self.entry_valor.pack(side=tk.LEFT, fill=tk.X, expand=True)
            if defn.unidad:
                self.lbl_unidad.config(text=defn.unidad)
                self.lbl_unidad.pack(side=tk.LEFT, padx=(6, 0))
            self.entry_valor.focus_set()
        elif defn.tipo == "bool":
            self.combo_valor["values"] = ("Verdadero", "Falso")
            self.var_valor.set(defn.default_valor or "Verdadero")
            self.combo_valor.pack(side=tk.LEFT, fill=tk.X, expand=True)
        elif defn.tipo in ("enum", "accion"):
            self.combo_valor["values"] = defn.opciones
            self.var_valor.set(defn.default_valor or (defn.opciones[0] if defn.opciones else ""))
            self.combo_valor.pack(side=tk.LEFT, fill=tk.X, expand=True)

        self.lbl_ayuda.config(text=defn.ayuda)

    def _agregar_hecho(self) -> None:
        defn = self._hecho_seleccionado()
        if defn is None:
            return

        bruto = self.var_valor.get()
        if defn.tipo == "decimal":
            try:
                val: Any = _parse_decimal(bruto)
            except ValueError as exc:
                messagebox.showwarning("Valor inválido", str(exc), parent=self.root)
                return
            val_texto = f"{val:g} {defn.unidad}".strip()
        elif defn.tipo == "bool":
            val = bruto == "Verdadero"
            val_texto = "Verdadero" if val else "Falso"
        else:
            if not bruto:
                messagebox.showwarning("Valor requerido", "Seleccioná un valor.", parent=self.root)
                return
            val = bruto
            val_texto = bruto

        nuevo = {
            "clave": defn.clave,
            "etiqueta": defn.etiqueta,
            "valor": val,
            "valor_texto": val_texto,
        }

        # Reemplazar si ya existía ese mismo hecho para mantener consistencia en la BH.
        reemplazado = False
        for idx, h in enumerate(self.hechos_ingresados):
            if h["clave"] == defn.clave:
                self.hechos_ingresados[idx] = nuevo
                reemplazado = True
                break
        if not reemplazado:
            self.hechos_ingresados.append(nuevo)

        if defn.tipo == "decimal":
            self.var_valor.set("")

        self._refrescar_lista_hechos()
        self._recalcular_inferencia()

    def _quitar_hecho_seleccionado(self) -> None:
        sel = self.listbox_hechos.curselection()
        if not sel:
            return
        idx = sel[0]
        if 0 <= idx < len(self.hechos_ingresados):
            self.hechos_ingresados.pop(idx)
            self._refrescar_lista_hechos()
            self._recalcular_inferencia()

    def _reiniciar_caso(self) -> None:
        self.hechos_ingresados.clear()
        self._refrescar_lista_hechos()
        self._recalcular_inferencia()

    def _refrescar_lista_hechos(self) -> None:
        self.listbox_hechos.delete(0, tk.END)
        for i, h in enumerate(self.hechos_ingresados, start=1):
            self.listbox_hechos.insert(tk.END, f" {i}. {h['etiqueta']} = {h['valor_texto']}")
        n = len(self.hechos_ingresados)
        self.lbl_contador_hechos.config(text=f"{n} hecho" if n == 1 else f"{n} hechos")

    def _recalcular_inferencia(self) -> None:
        self.resultado_actual = evaluar_hechos_incrementales(self.hechos_ingresados)
        self.recomendacion_actual = seleccionar_recomendacion_unica(self.resultado_actual)
        self._pintar_recomendacion(self.recomendacion_actual, self.resultado_actual)

    def _pintar_recomendacion(self, rec: dict[str, Any], res: dict[str, Any]) -> None:
        paleta = TEMAS[self.tema_actual]["rec"]
        badge_bg, badge_fg, card_bg, text_fg, sub_fg = paleta.get(rec["nivel"], paleta["espera"])

        self.lbl_badge.config(text=rec["badge"], bg=badge_bg, fg=badge_fg)
        self.frame_banner.config(bg=card_bg)
        self.lbl_recomendacion.config(text=rec["recomendacion"], bg=card_bg, fg=text_fg)
        self.lbl_subtitulo_rec.config(text=rec["subtitulo"], bg=card_bg, fg=sub_fg)

        n_reglas = len(res["activaciones"])
        n_hechos_in = len(self.hechos_ingresados)
        if n_hechos_in == 0:
            self.lbl_resumen_motor.config(text="Sin hechos en memoria de trabajo.")
            self.btn_ver_porque.state(["disabled"])
        else:
            self.lbl_resumen_motor.config(
                text=f"Reglas disparadas: {n_reglas} · Indicadores deducidos: {len(res['indicadores_detectados'])}"
            )
            self.btn_ver_porque.state(["!disabled"])

    def _abrir_detalle_explicacion(self) -> None:
        if not self.resultado_actual or not self.recomendacion_actual:
            return
        res = self.resultado_actual
        rec = self.recomendacion_actual
        t = TEMAS[self.tema_actual]

        win = tk.Toplevel(self.root)
        win.title("Explicación de la inferencia — SBC")
        win.geometry("760x560")
        win.configure(bg=t["bg"])

        frame = ttk.Frame(win, style="App.TFrame", padding=14)
        frame.pack(fill=tk.BOTH, expand=True)

        txt = tk.Text(
            frame,
            wrap=tk.WORD,
            font=("Consolas", 10),
            bg=t["list_bg"],
            fg=t["fg"],
            insertbackground=t["fg"],
            selectbackground=t["select_bg"],
            selectforeground=t["select_fg"],
            borderwidth=0,
            highlightthickness=1,
            highlightbackground=t["border"],
            highlightcolor=t["accent"],
            padx=10,
            pady=10,
        )
        scroll = ttk.Scrollbar(frame, orient=tk.VERTICAL, command=txt.yview)
        txt.configure(yscrollcommand=scroll.set)
        txt.pack(side=tk.LEFT, fill=tk.BOTH, expand=True)
        scroll.pack(side=tk.RIGHT, fill=tk.Y)

        lineas: list[str] = [
            f"RECOMENDACIÓN PRINCIPAL ({rec['regla']})",
            f"  {rec['recomendacion']}",
            f"  {rec['subtitulo']}",
            "",
        ]
        if res["estado_lote"]:
            lineas.append("ESTADO DEL LOTE: " + ", ".join(res["estado_lote"]))
        if res["diagnosticos"]:
            lineas.append("DIAGNÓSTICOS:")
            for d in res["diagnosticos"]:
                lineas.append(f"  - [{d['tipo']}] {d['nombre']}: {d['explicacion']}")
        if res["indicadores_detectados"]:
            lineas.append("INDICADORES DEDUCIDOS:")
            for ind in res["indicadores_detectados"]:
                lineas.append(f"  - {ind}")
        if rec.get("secundarias"):
            lineas.append("")
            lineas.append("ACCIONES / NOTAS SECUNDARIAS DEL MOTOR:")
            for sec in rec["secundarias"]:
                lineas.append(f"  - {sec}")

        lineas.append("")
        lineas.append(f"TRAZA DE ACTIVACIONES ({len(res['activaciones'])} ciclos):")
        if not res["activaciones"]:
            lineas.append("  (No se disparó ninguna regla todavía.)")
        else:
            for act in res["activaciones"]:
                lineas.append(
                    f"  Ciclo {act['ciclo']:>2} | {act['regla']} (prio {act['prioridad']}) -> {act['descripcion']}"
                )
                for tri in act["tripletas"]:
                    lineas.append(f"      + {tri}")

        txt.insert("1.0", "\n".join(lineas))
        txt.configure(state="disabled")

        acciones_pie = ttk.Frame(win, style="App.TFrame", padding=(14, 0, 14, 14))
        acciones_pie.pack(fill=tk.X)
        ttk.Button(
            acciones_pie,
            text="Abrir grafo causal (HTML)",
            style="Secondary.TButton",
            command=lambda: self._abrir_grafo_html(win),
        ).pack(side=tk.LEFT)
        ttk.Button(
            acciones_pie,
            text="Cerrar",
            style="Secondary.TButton",
            command=win.destroy,
        ).pack(side=tk.RIGHT)

        _aplicar_barra_titulo_windows(win, oscuro=(self.tema_actual == "dark"))
        entrada = (win, txt)
        self._ventanas_detalle.append(entrada)

        def _al_cerrar(event: tk.Event) -> None:
            if event.widget is win and entrada in self._ventanas_detalle:
                self._ventanas_detalle.remove(entrada)

        win.bind("<Destroy>", _al_cerrar)

    def _abrir_grafo_html(self, parent: tk.Misc) -> None:
        if not self.resultado_actual or not self.resultado_actual["activaciones"]:
            messagebox.showinfo(
                "Sin grafo aún",
                "Agregá hechos que disparen al menos una regla para visualizar el grafo.",
                parent=parent,
            )
            return
        ruta_tmp = Path(tempfile.gettempdir()) / "grafo_sbc_actual.html"
        ruta_html = sbc_motor.exportar_grafo_pyvis(
            self.resultado_actual,
            ruta_salida=ruta_tmp,
            tema=self.tema_actual,
        )
        webbrowser.open(Path(ruta_html).as_uri())


def _ejecutar_selftest(ruta_reporte: str) -> int:
    """Ejecuta una verificación automatizada de inferencia, PyVis y GUI (útil para el .exe)."""
    import traceback

    reporte = Path(ruta_reporte)
    try:
        hechos_prueba = [
            {"clave": "ctx:tipo_azucar", "etiqueta": "Tipo de azúcar", "valor": "CTA", "valor_texto": "CTA"},
            {"clave": "med:vacio_cm_hg", "etiqueta": "Vacío del tacho", "valor": Decimal("55"), "valor_texto": "55 cmHg"},
            {"clave": "med:temperatura_tacho_c", "etiqueta": "Temperatura del tacho", "valor": Decimal("88"), "valor_texto": "88 °C"},
            {"clave": "med:color_ui", "etiqueta": "Color ICUMSA", "valor": Decimal("180"), "valor_texto": "180 UI"},
        ]
        res = evaluar_hechos_incrementales(hechos_prueba)
        rec = seleccionar_recomendacion_unica(res)
        assert len(res["activaciones"]) > 0, "No se dispararon reglas."
        assert "NoConforme" in res["estado_lote"], f"Estado inesperado: {res['estado_lote']}"
        assert rec["recomendacion"], "Recomendación principal vacía."

        ruta_html = Path(tempfile.gettempdir()) / "grafo_sbc_selftest.html"
        html_generado = Path(
            sbc_motor.exportar_grafo_pyvis(res, ruta_salida=ruta_html, tema="dark")
        )
        contenido_html = html_generado.read_text(encoding="utf-8")
        assert len(contenido_html) > 10_000, f"HTML demasiado pequeño: {len(contenido_html)}"
        assert '"hierarchical"' in contenido_html, "Falta layout hierarchical en HTML PyVis."

        _habilitar_hidpi_windows()
        root = tk.Tk()
        root.withdraw()
        app = SBCApp(root)
        app.hechos_ingresados = list(hechos_prueba)
        app._refrescar_lista_hechos()
        app._recalcular_inferencia()
        root.update()
        assert app.recomendacion_actual is not None
        root.destroy()

        resumen = "\n".join(
            [
                "SELF-TEST OK",
                f"Frozen: {getattr(sys, 'frozen', False)}",
                f"Ciclos: {len(res['activaciones'])}",
                f"Estado: {res['estado_lote']}",
                f"Recomendacion ({rec['regla']}): {rec['recomendacion']}",
                f"PyVis HTML ({len(contenido_html)} bytes): {html_generado}",
            ]
        )
        reporte.parent.mkdir(parents=True, exist_ok=True)
        reporte.write_text(resumen, encoding="utf-8")
        return 0
    except Exception:
        reporte.parent.mkdir(parents=True, exist_ok=True)
        reporte.write_text(traceback.format_exc(), encoding="utf-8")
        return 1


def main() -> None:
    if len(sys.argv) >= 3 and sys.argv[1] == "--self-test":
        sys.exit(_ejecutar_selftest(sys.argv[2]))
    _habilitar_hidpi_windows()
    root = tk.Tk()
    SBCApp(root)
    root.mainloop()


if __name__ == "__main__":
    main()
