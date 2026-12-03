# -*- coding: utf-8 -*-
"""
ANÁLISIS ESTADÍSTICO FINAL
Monografía: Impacto potencial del traslado de la Terminal de Buses
en la demanda hotelera de Cochabamba.

Requiere ejecutar antes:
1) limpiar_estadias_habitaciones.py
2) limpiar_encuesta.py

Genera resultados descriptivos e inferenciales compatibles
con las tablas nuevas utilizadas en Tableau.
"""

import pandas as pd
import numpy as np

from pathlib import Path
from scipy.stats import chi2_contingency, spearmanr

# ============================================================
# CONFIGURACIÓN
# ============================================================

BASE = Path(__file__).resolve().parent
LIMPIOS = BASE / "02_LIMPIOS"

ESTADIAS = LIMPIOS / "Estadias_Limpias_Final.csv"
HABITACIONES = LIMPIOS / "Habitaciones_Limpias_Final.csv"
ENCUESTA = LIMPIOS / "Encuesta_Limpia_Final.csv"

SALIDA = BASE / "03_RESULTADOS"
SALIDA.mkdir(exist_ok=True)

RESUMEN_HOTEL = SALIDA / "Resumen_Hotel.csv"
RESUMEN_MENSUAL = SALIDA / "Resumen_Mensual_Hotel.csv"
FRECUENCIAS_ENCUESTA = SALIDA / "Frecuencias_Encuesta.csv"
CONTINGENCIA_TERMINAL = SALIDA / "Tabla_UsoTerminal_vs_Influencia.csv"
RESULTADOS_INFERENCIA = SALIDA / "Analisis_Estadistico_Final.csv"
RESUMEN_TXT = SALIDA / "Resumen_Analisis_Estadistico.txt"


# ============================================================
# FUNCIONES
# ============================================================

def cramers_v(tabla):
    chi2 = chi2_contingency(tabla)[0]
    n = tabla.to_numpy().sum()

    filas, columnas = tabla.shape
    minimo = min(filas - 1, columnas - 1)

    if minimo <= 0 or n <= 0:
        return np.nan

    return np.sqrt(chi2 / (n * minimo))


def interpretar_v(v):
    if pd.isna(v):
        return "No interpretable"
    if v < 0.10:
        return "Muy débil"
    if v < 0.30:
        return "Débil"
    if v < 0.50:
        return "Moderada"
    return "Fuerte"


def interpretar_rho(rho):
    valor = abs(rho)

    if valor < 0.10:
        return "Muy débil"
    if valor < 0.30:
        return "Débil"
    if valor < 0.50:
        return "Moderada"
    if valor < 0.70:
        return "Fuerte"
    return "Muy fuerte"


def analisis_chi2(df, variable_1, variable_2, nombre):
    datos = df[[variable_1, variable_2]].dropna()

    tabla = pd.crosstab(
        datos[variable_1],
        datos[variable_2]
    )

    chi2, p, gl, esperados = chi2_contingency(tabla)
    v = cramers_v(tabla)

    esperados = np.asarray(esperados)

    porcentaje_esperados_menor_5 = (
        (esperados < 5).sum()
        / esperados.size
        * 100
    )

    return {
        "Analisis": nombre,
        "Prueba": "Chi-cuadrado",
        "Variable_1": variable_1,
        "Variable_2": variable_2,
        "N": len(datos),
        "Estadistico": round(chi2, 4),
        "Grados_Libertad": gl,
        "P_Valor": round(p, 8),
        "Significativo_005": "Sí" if p < 0.05 else "No",
        "Medida_Efecto": "V de Cramér",
        "Efecto": round(v, 4),
        "Interpretacion_Efecto": interpretar_v(v),
        "Minimo_Esperado": round(float(esperados.min()), 2),
        "Pct_Celdas_Esperadas_Menor_5": round(
            porcentaje_esperados_menor_5,
            2
        ),
    }, tabla


# ============================================================
# 1. CARGAR DATOS
# ============================================================

for archivo in [ESTADIAS, HABITACIONES, ENCUESTA]:
    if not archivo.exists():
        raise FileNotFoundError(
            f"No se encontró {archivo}. "
            "Ejecuta primero los scripts de limpieza."
        )

estadias = pd.read_csv(
    ESTADIAS,
    parse_dates=["Fecha_CheckIn", "Fecha_CheckOut"]
)

habitaciones = pd.read_csv(HABITACIONES)

encuesta = pd.read_csv(
    ENCUESTA,
    parse_dates=["Fecha_Encuesta"]
)


# ============================================================
# 2. ESTADÍSTICA DESCRIPTIVA DEL HOTEL
# ============================================================

n_estadias = len(estadias)
total_huespedes = int(estadias["Total_Huespedes"].sum())
total_noches = int(estadias["Noches"].sum())
monto_total = float(estadias["Monto_Cobrado_Bs"].sum())

estancia_media = (
    total_noches / n_estadias
    if n_estadias
    else np.nan
)

tarifa_efectiva_noche = (
    monto_total / total_noches
    if total_noches
    else np.nan
)

huespedes_nacionales = int(
    estadias.loc[
        estadias["Pais_Origen"].eq("Bolivia"),
        "Total_Huespedes"
    ].sum()
)

pct_nacionales = (
    huespedes_nacionales / total_huespedes * 100
    if total_huespedes
    else np.nan
)

resumen_hotel = pd.DataFrame([
    {"Indicador": "Estadías", "Valor": n_estadias},
    {"Indicador": "Huéspedes acumulados", "Valor": total_huespedes},
    {"Indicador": "Noches vendidas", "Valor": total_noches},
    {"Indicador": "Estancia media (noches)", "Valor": round(estancia_media, 2)},
    {"Indicador": "Monto cobrado total (Bs)", "Valor": round(monto_total, 2)},
    {
        "Indicador": "Tarifa efectiva media por noche (Bs)",
        "Valor": round(tarifa_efectiva_noche, 2)
    },
    {
        "Indicador": "Huéspedes nacionales (%)",
        "Valor": round(pct_nacionales, 2)
    },
    {
        "Indicador": "Habitaciones del hotel",
        "Valor": int(habitaciones["Habitacion"].nunique())
    },
])

resumen_hotel.to_csv(
    RESUMEN_HOTEL,
    index=False,
    encoding="utf-8-sig"
)


# ============================================================
# 3. RESUMEN MENSUAL
# ============================================================

estadias["Anio_Mes"] = (
    estadias["Fecha_CheckIn"]
    .dt.to_period("M")
    .astype(str)
)

resumen_mensual = (
    estadias
    .groupby("Anio_Mes", as_index=False)
    .agg(
        Estadias=("Nro_Estadia", "nunique"),
        Huespedes=("Total_Huespedes", "sum"),
        Noches=("Noches", "sum"),
        Monto_Cobrado_Bs=("Monto_Cobrado_Bs", "sum"),
    )
)

resumen_mensual["Estancia_Media"] = (
    resumen_mensual["Noches"]
    / resumen_mensual["Estadias"]
)

resumen_mensual["Tarifa_Efectiva_Noche_Bs"] = (
    resumen_mensual["Monto_Cobrado_Bs"]
    / resumen_mensual["Noches"]
)

resumen_mensual = resumen_mensual.round({
    "Monto_Cobrado_Bs": 2,
    "Estancia_Media": 2,
    "Tarifa_Efectiva_Noche_Bs": 2,
})

resumen_mensual.to_csv(
    RESUMEN_MENSUAL,
    index=False,
    encoding="utf-8-sig"
)


# ============================================================
# 4. FRECUENCIAS DE LA ENCUESTA
# ============================================================

variables_encuesta = [
    "Motivo_Viaje",
    "Medio_Llegada",
    "Motivo_Eleccion_Hotel",
    "Importancia_Ubicacion_1a5",
    "Uso_Terminal_Buses",
    "Influencia_Traslado",
]

frecuencias = []

for variable in variables_encuesta:
    conteos = encuesta[variable].value_counts(dropna=False)
    porcentajes = (
        encuesta[variable]
        .value_counts(normalize=True, dropna=False)
        .mul(100)
    )

    for categoria, n in conteos.items():
        frecuencias.append({
            "Variable": variable,
            "Categoria": categoria,
            "Frecuencia": int(n),
            "Porcentaje": round(float(porcentajes.loc[categoria]), 2),
        })

frecuencias_df = pd.DataFrame(frecuencias)

frecuencias_df.to_csv(
    FRECUENCIAS_ENCUESTA,
    index=False,
    encoding="utf-8-sig"
)


# ============================================================
# 5. INDICADORES CLAVE DE ENCUESTA
# ============================================================

n_encuestas = len(encuesta)

uso_terminal_si = int(
    encuesta["Uso_Terminal_Buses"].eq("Sí").sum()
)

pct_uso_terminal = (
    uso_terminal_si / n_encuestas * 100
    if n_encuestas
    else np.nan
)

ubicacion_importante = int(
    encuesta["Importancia_Ubicacion_1a5"]
    .isin([4, 5])
    .sum()
)

pct_ubicacion_importante = (
    ubicacion_importante / n_encuestas * 100
    if n_encuestas
    else np.nan
)

influencia_alta = int(
    encuesta["Influencia_Traslado"]
    .isin(["Bastante", "Mucho"])
    .sum()
)

pct_influencia_alta = (
    influencia_alta / n_encuestas * 100
    if n_encuestas
    else np.nan
)

influencia_moderada_o_mas = int(
    encuesta["Influencia_Traslado"]
    .isin(["Moderadamente", "Bastante", "Mucho"])
    .sum()
)

pct_influencia_moderada_o_mas = (
    influencia_moderada_o_mas / n_encuestas * 100
    if n_encuestas
    else np.nan
)


# ============================================================
# 6. CHI-CUADRADO:
#    USO DE TERMINAL VS INFLUENCIA DEL TRASLADO
# ============================================================

resultado_chi, tabla_terminal = analisis_chi2(
    encuesta,
    "Uso_Terminal_Buses",
    "Influencia_Traslado",
    "Uso de terminal vs influencia del traslado"
)

# Orden lógico de las columnas.
orden_influencia = [
    "Nada",
    "Poco",
    "Moderadamente",
    "Bastante",
    "Mucho",
]

tabla_terminal = tabla_terminal.reindex(
    columns=orden_influencia,
    fill_value=0
)

tabla_terminal.to_csv(
    CONTINGENCIA_TERMINAL,
    encoding="utf-8-sig"
)


# ============================================================
# 7. SPEARMAN:
#    IMPORTANCIA DE UBICACIÓN VS INFLUENCIA DEL TRASLADO
# ============================================================

orden_influencia_numerico = {
    "Nada": 1,
    "Poco": 2,
    "Moderadamente": 3,
    "Bastante": 4,
    "Mucho": 5,
}

datos_spearman = encuesta[
    ["Importancia_Ubicacion_1a5", "Influencia_Traslado"]
].dropna().copy()

datos_spearman["Influencia_Numerica"] = (
    datos_spearman["Influencia_Traslado"]
    .map(orden_influencia_numerico)
)

datos_spearman = datos_spearman.dropna(
    subset=["Influencia_Numerica"]
)

rho, p_spearman = spearmanr(
    datos_spearman["Importancia_Ubicacion_1a5"],
    datos_spearman["Influencia_Numerica"]
)

resultado_spearman = {
    "Analisis": "Importancia de ubicación vs influencia del traslado",
    "Prueba": "Correlación de Spearman",
    "Variable_1": "Importancia_Ubicacion_1a5",
    "Variable_2": "Influencia_Traslado",
    "N": len(datos_spearman),
    "Estadistico": round(float(rho), 4),
    "Grados_Libertad": pd.NA,
    "P_Valor": round(float(p_spearman), 8),
    "Significativo_005": "Sí" if p_spearman < 0.05 else "No",
    "Medida_Efecto": "Rho de Spearman",
    "Efecto": round(float(rho), 4),
    "Interpretacion_Efecto": interpretar_rho(rho),
    "Minimo_Esperado": pd.NA,
    "Pct_Celdas_Esperadas_Menor_5": pd.NA,
}


# ============================================================
# 8. GUARDAR RESULTADOS INFERENCIALES
# ============================================================

resultados = pd.DataFrame([
    resultado_chi,
    resultado_spearman,
])

resultados.to_csv(
    RESULTADOS_INFERENCIA,
    index=False,
    encoding="utf-8-sig"
)


# ============================================================
# 9. RESUMEN TXT
# ============================================================

with open(
    RESUMEN_TXT,
    "w",
    encoding="utf-8"
) as archivo:

    archivo.write(
        "ANÁLISIS ESTADÍSTICO FINAL\n"
        "===============================================\n\n"
    )

    archivo.write("DATOS DEL HOTEL\n")
    archivo.write("------------------------------\n")
    archivo.write(f"Estadías: {n_estadias:,}\n")
    archivo.write(f"Huéspedes acumulados: {total_huespedes:,}\n")
    archivo.write(f"Noches vendidas: {total_noches:,}\n")
    archivo.write(f"Estancia media: {estancia_media:.2f} noches\n")
    archivo.write(f"Monto cobrado total: Bs {monto_total:,.2f}\n")
    archivo.write(
        f"Tarifa efectiva media por noche: "
        f"Bs {tarifa_efectiva_noche:.2f}\n"
    )
    archivo.write(
        f"Huéspedes nacionales: {pct_nacionales:.2f}%\n\n"
    )

    archivo.write("ENCUESTA\n")
    archivo.write("------------------------------\n")
    archivo.write(f"Encuestas analizadas: {n_encuestas}\n")
    archivo.write(
        f"Usó la Terminal de Buses: "
        f"{uso_terminal_si} ({pct_uso_terminal:.2f}%)\n"
    )
    archivo.write(
        f"Ubicación importante o muy importante: "
        f"{ubicacion_importante} "
        f"({pct_ubicacion_importante:.2f}%)\n"
    )
    archivo.write(
        f"Influencia bastante o mucho: "
        f"{influencia_alta} "
        f"({pct_influencia_alta:.2f}%)\n"
    )
    archivo.write(
        f"Influencia moderada o mayor: "
        f"{influencia_moderada_o_mas} "
        f"({pct_influencia_moderada_o_mas:.2f}%)\n\n"
    )

    archivo.write("INFERENCIA\n")
    archivo.write("------------------------------\n")
    archivo.write(
        "Uso de terminal vs influencia del traslado\n"
    )
    archivo.write(
        f"Chi2 = {resultado_chi['Estadistico']}\n"
    )
    archivo.write(
        f"gl = {resultado_chi['Grados_Libertad']}\n"
    )
    archivo.write(
        f"p = {resultado_chi['P_Valor']}\n"
    )
    archivo.write(
        f"V de Cramér = {resultado_chi['Efecto']} "
        f"({resultado_chi['Interpretacion_Efecto']})\n"
    )
    archivo.write(
        f"Mínimo esperado = "
        f"{resultado_chi['Minimo_Esperado']}\n\n"
    )

    archivo.write(
        "Importancia de ubicación vs influencia del traslado\n"
    )
    archivo.write(
        f"Rho de Spearman = {rho:.4f}\n"
    )
    archivo.write(
        f"p = {p_spearman:.8f}\n"
    )
    archivo.write(
        f"Intensidad = {interpretar_rho(rho)}\n"
    )


# ============================================================
# 10. MOSTRAR RESULTADOS
# ============================================================

print("\n==============================================")
print("ANÁLISIS ESTADÍSTICO FINAL TERMINADO")
print("==============================================\n")

print(resumen_hotel.to_string(index=False))

print("\nIndicadores de encuesta:")
print(
    f"- Uso de terminal: "
    f"{pct_uso_terminal:.2f}%"
)
print(
    f"- Ubicación importante/muy importante: "
    f"{pct_ubicacion_importante:.2f}%"
)
print(
    f"- Influencia bastante/mucho: "
    f"{pct_influencia_alta:.2f}%"
)
print(
    f"- Influencia moderada o mayor: "
    f"{pct_influencia_moderada_o_mas:.2f}%"
)

print("\nResultados inferenciales:")
print(resultados.to_string(index=False))

print("\nArchivos creados:")
print("✓", RESUMEN_HOTEL)
print("✓", RESUMEN_MENSUAL)
print("✓", FRECUENCIAS_ENCUESTA)
print("✓", CONTINGENCIA_TERMINAL)
print("✓", RESULTADOS_INFERENCIA)
print("✓", RESUMEN_TXT)
