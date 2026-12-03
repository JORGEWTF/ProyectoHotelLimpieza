# -*- coding: utf-8 -*-
"""
LIMPIEZA DE ESTADÍAS Y HABITACIONES
Monografía: Impacto potencial del traslado de la Terminal de Buses
Autor: Jorge Jair Condori Requena

Coloca este script en la misma carpeta que:
- 01_Estadias_Tableau_2025_Ago2026_CORREGIDO.csv
- 04_Habitaciones_Tableau_59_CORREGIDO.csv

Genera:
- 02_LIMPIOS/Estadias_Limpias_Final.csv
- 02_LIMPIOS/Habitaciones_Limpias_Final.csv
- 02_LIMPIOS/Auditoria_Limpieza_Estadias.csv
- 02_LIMPIOS/Registros_Estadias_Para_Revisar.csv
"""

import pandas as pd
import numpy as np
from pathlib import Path

# ============================================================
# CONFIGURACIÓN
# ============================================================

BASE = Path(__file__).resolve().parent

ARCHIVO_ESTADIAS = BASE / "01_Estadias_Tableau_2025_Ago2026_CORREGIDO.csv"
ARCHIVO_HABITACIONES = BASE / "04_Habitaciones_Tableau_59_CORREGIDO.csv"

SALIDA = BASE / "02_LIMPIOS"
SALIDA.mkdir(exist_ok=True)

ESTADIAS_LIMPIAS = SALIDA / "Estadias_Limpias_Final.csv"
HABITACIONES_LIMPIAS = SALIDA / "Habitaciones_Limpias_Final.csv"
AUDITORIA = SALIDA / "Auditoria_Limpieza_Estadias.csv"
PARA_REVISAR = SALIDA / "Registros_Estadias_Para_Revisar.csv"


# ============================================================
# FUNCIONES AUXILIARES
# ============================================================

def limpiar_texto(serie):
    return (
        serie.astype("string")
        .str.strip()
        .str.replace(r"\s+", " ", regex=True)
    )


def convertir_fecha(serie):
    """
    Acepta YYYY-MM-DD, DD/MM/YYYY y DD-MM-YYYY.
    """
    resultado = pd.Series(pd.NaT, index=serie.index, dtype="datetime64[ns]")

    for formato in ("%Y-%m-%d", "%d/%m/%Y", "%d-%m-%Y"):
        faltan = resultado.isna()
        if not faltan.any():
            break

        convertido = pd.to_datetime(
            serie.loc[faltan].astype("string").str.strip(),
            format=formato,
            errors="coerce"
        )
        resultado.loc[faltan] = convertido

    return resultado


def limpiar_numero(serie):
    texto = (
        serie.astype("string")
        .str.strip()
        .str.replace("Bs", "", case=False, regex=False)
        .str.replace(" ", "", regex=False)
        .str.replace(",", ".", regex=False)
        .str.replace(r"[^0-9.\-]", "", regex=True)
    )
    return pd.to_numeric(texto, errors="coerce")


def normalizar_por_mapa(serie, mapa):
    serie = limpiar_texto(serie)
    mapa_cf = {str(k).strip().casefold(): v for k, v in mapa.items()}

    return serie.map(
        lambda x: mapa_cf.get(str(x).casefold(), x)
        if pd.notna(x)
        else pd.NA
    )


# ============================================================
# CATÁLOGOS DEL HOTEL
# ============================================================

MAPA_TIPO = {
    "simple": "Simple",
    "matrimonial": "Matrimonial",
    "matrimonal": "Matrimonial",
    "doble": "Doble",
    "triple": "Triple",
    "cuadruple": "Cuádruple",
    "cuádruple": "Cuádruple",
    "familiar": "Familiar",
    "familar": "Familiar",
    "fami duo": "Fami Duo",
    "famiduo": "Fami Duo",
}

CAPACIDAD_POR_TIPO = {
    "Simple": 1,
    "Matrimonial": 2,
    "Doble": 2,
    "Triple": 3,
    "Cuádruple": 4,
    "Familiar": 3,
    "Fami Duo": 6,
}

MAPA_PAISES = {
    "bolivia": "Bolivia",
    "argentina": "Argentina",
    "perú": "Perú",
    "peru": "Perú",
    "brasil": "Brasil",
    "chile": "Chile",
    "paraguay": "Paraguay",
    "colombia": "Colombia",
    "ecuador": "Ecuador",
    "estados unidos": "Estados Unidos",
    "españa": "España",
    "francia": "Francia",
    "alemania": "Alemania",
}

MAPA_DEPARTAMENTOS = {
    "la paz": "La Paz",
    "cochabamba": "Cochabamba",
    "santa cruz": "Santa Cruz",
    "sta. cruz": "Santa Cruz",
    "sta cruz": "Santa Cruz",
    "oruro": "Oruro",
    "potosi": "Potosí",
    "potosí": "Potosí",
    "chuquisaca": "Chuquisaca",
    "tarija": "Tarija",
    "beni": "Beni",
    "pando": "Pando",
}


# ============================================================
# 1. CARGAR ARCHIVOS
# ============================================================

if not ARCHIVO_ESTADIAS.exists():
    raise FileNotFoundError(f"No se encontró: {ARCHIVO_ESTADIAS}")

if not ARCHIVO_HABITACIONES.exists():
    raise FileNotFoundError(f"No se encontró: {ARCHIVO_HABITACIONES}")

estadias = pd.read_csv(ARCHIVO_ESTADIAS)
habitaciones = pd.read_csv(ARCHIVO_HABITACIONES)

filas_estadias_raw = len(estadias)
filas_habitaciones_raw = len(habitaciones)


# ============================================================
# 2. VALIDAR COLUMNAS
# ============================================================

columnas_estadias = [
    "Nro_Estadia",
    "Fecha_CheckIn",
    "Fecha_CheckOut",
    "Noches",
    "Habitacion",
    "Tipo_Habitacion",
    "Total_Huespedes",
    "Pais_Origen",
    "Departamento_Origen",
    "Monto_Cobrado_Bs",
]

columnas_habitaciones = [
    "Habitacion",
    "Piso",
    "Tipo_Habitacion",
    "Capacidad",
    "Tarifa_Base_Bs",
]

faltan_est = set(columnas_estadias) - set(estadias.columns)
faltan_hab = set(columnas_habitaciones) - set(habitaciones.columns)

if faltan_est:
    raise ValueError(f"Faltan columnas en estadías: {sorted(faltan_est)}")

if faltan_hab:
    raise ValueError(f"Faltan columnas en habitaciones: {sorted(faltan_hab)}")


# ============================================================
# 3. LIMPIEZA DE HABITACIONES
# ============================================================

habitaciones["Tipo_Habitacion"] = normalizar_por_mapa(
    habitaciones["Tipo_Habitacion"],
    MAPA_TIPO
)

for c in ["Habitacion", "Piso", "Capacidad"]:
    habitaciones[c] = pd.to_numeric(habitaciones[c], errors="coerce")

habitaciones["Tarifa_Base_Bs"] = limpiar_numero(
    habitaciones["Tarifa_Base_Bs"]
)

duplicadas_hab = int(
    habitaciones["Habitacion"].duplicated(keep="first").sum()
)

habitaciones = (
    habitaciones
    .drop_duplicates(subset=["Habitacion"], keep="first")
    .copy()
)

# Capacidad oficial por tipo; Familiar = 3.
capacidad_original = habitaciones["Capacidad"].copy()

habitaciones["Capacidad"] = (
    habitaciones["Tipo_Habitacion"]
    .map(CAPACIDAD_POR_TIPO)
    .fillna(habitaciones["Capacidad"])
)

capacidades_corregidas = int(
    (
        capacidad_original.notna()
        &
        habitaciones["Capacidad"].notna()
        &
        (capacidad_original != habitaciones["Capacidad"])
    ).sum()
)

habitaciones_invalidas = (
    habitaciones[
        ["Habitacion", "Piso", "Tipo_Habitacion", "Capacidad", "Tarifa_Base_Bs"]
    ]
    .isna()
    .any(axis=1)
)

cantidad_habitaciones_invalidas = int(habitaciones_invalidas.sum())

if cantidad_habitaciones_invalidas:
    habitaciones = habitaciones.loc[~habitaciones_invalidas].copy()

habitaciones["Habitacion"] = habitaciones["Habitacion"].astype(int)
habitaciones["Piso"] = habitaciones["Piso"].astype(int)
habitaciones["Capacidad"] = habitaciones["Capacidad"].astype(int)
habitaciones["Tarifa_Base_Bs"] = habitaciones["Tarifa_Base_Bs"].round(2)

habitaciones = habitaciones.sort_values("Habitacion").reset_index(drop=True)


# ============================================================
# 4. LIMPIEZA GENERAL DE ESTADÍAS
# ============================================================

for c in ["Tipo_Habitacion", "Pais_Origen", "Departamento_Origen"]:
    estadias[c] = limpiar_texto(estadias[c])

estadias["Tipo_Habitacion"] = normalizar_por_mapa(
    estadias["Tipo_Habitacion"],
    MAPA_TIPO
)

estadias["Pais_Origen"] = normalizar_por_mapa(
    estadias["Pais_Origen"],
    MAPA_PAISES
)

estadias["Departamento_Origen"] = normalizar_por_mapa(
    estadias["Departamento_Origen"],
    MAPA_DEPARTAMENTOS
)

estadias["Fecha_CheckIn"] = convertir_fecha(estadias["Fecha_CheckIn"])
estadias["Fecha_CheckOut"] = convertir_fecha(estadias["Fecha_CheckOut"])

for c in ["Nro_Estadia", "Noches", "Habitacion", "Total_Huespedes"]:
    estadias[c] = pd.to_numeric(estadias[c], errors="coerce")

estadias["Monto_Cobrado_Bs"] = limpiar_numero(
    estadias["Monto_Cobrado_Bs"]
)


# ============================================================
# 5. DUPLICADOS DE ESTADÍA
# ============================================================

duplicados_estadia = int(
    estadias["Nro_Estadia"].duplicated(keep="first").sum()
)

estadias = (
    estadias
    .drop_duplicates(subset=["Nro_Estadia"], keep="first")
    .copy()
)


# ============================================================
# 6. VALIDAR HABITACIÓN CONTRA INVENTARIO
# ============================================================

maestro = habitaciones.set_index("Habitacion")

habitaciones_existentes = set(habitaciones["Habitacion"])

habitacion_no_existe = (
    estadias["Habitacion"].notna()
    &
    ~estadias["Habitacion"].isin(habitaciones_existentes)
)

cantidad_habitacion_no_existe = int(habitacion_no_existe.sum())


# ============================================================
# 7. FECHAS Y NOCHES
# ============================================================

fecha_invalida = (
    estadias["Fecha_CheckIn"].isna()
    |
    estadias["Fecha_CheckOut"].isna()
)

checkout_invalido = (
    estadias["Fecha_CheckIn"].notna()
    &
    estadias["Fecha_CheckOut"].notna()
    &
    (estadias["Fecha_CheckOut"] <= estadias["Fecha_CheckIn"])
)

noches_calculadas = (
    estadias["Fecha_CheckOut"] - estadias["Fecha_CheckIn"]
).dt.days

noches_diferentes = (
    estadias["Noches"].notna()
    &
    noches_calculadas.notna()
    &
    (estadias["Noches"] != noches_calculadas)
)

cantidad_noches_corregidas = int(noches_diferentes.sum())

# Las noches sí pueden derivarse objetivamente de las fechas.
estadias.loc[
    noches_calculadas.notna(),
    "Noches"
] = noches_calculadas.loc[noches_calculadas.notna()]


# ============================================================
# 8. TIPO Y CAPACIDAD SEGÚN HABITACIÓN
# ============================================================

tipo_maestro = estadias["Habitacion"].map(
    maestro["Tipo_Habitacion"]
)

capacidad_maestro = estadias["Habitacion"].map(
    maestro["Capacidad"]
)

tipo_diferente = (
    tipo_maestro.notna()
    &
    estadias["Tipo_Habitacion"].notna()
    &
    (estadias["Tipo_Habitacion"] != tipo_maestro)
)

cantidad_tipo_corregido = int(tipo_diferente.sum())

# El inventario de habitaciones es la fuente maestra del tipo.
estadias.loc[
    tipo_maestro.notna(),
    "Tipo_Habitacion"
] = tipo_maestro.loc[tipo_maestro.notna()]

huespedes_invalidos = (
    estadias["Total_Huespedes"].isna()
    |
    (estadias["Total_Huespedes"] < 1)
)

excede_capacidad = (
    estadias["Total_Huespedes"].notna()
    &
    capacidad_maestro.notna()
    &
    (estadias["Total_Huespedes"] > capacidad_maestro)
)

cantidad_excede_capacidad = int(excede_capacidad.sum())


# ============================================================
# 9. PAÍS Y DEPARTAMENTO
# ============================================================

# Para extranjeros el departamento boliviano no corresponde.
estadias.loc[
    estadias["Pais_Origen"].notna()
    &
    estadias["Pais_Origen"].ne("Bolivia"),
    "Departamento_Origen"
] = pd.NA


# ============================================================
# 10. MONTO
# ============================================================

monto_invalido = (
    estadias["Monto_Cobrado_Bs"].isna()
    |
    (estadias["Monto_Cobrado_Bs"] < 0)
)

cantidad_monto_invalido = int(monto_invalido.sum())


# ============================================================
# 11. REGISTROS PARA REVISAR
# ============================================================

problema_critico = (
    fecha_invalida
    |
    checkout_invalido
    |
    habitacion_no_existe
    |
    huespedes_invalidos
    |
    excede_capacidad
    |
    monto_invalido
)

revision = estadias.loc[problema_critico].copy()

motivos = []
for idx in revision.index:
    m = []

    if fecha_invalida.loc[idx]:
        m.append("Fecha inválida")
    if checkout_invalido.loc[idx]:
        m.append("Check-Out <= Check-In")
    if habitacion_no_existe.loc[idx]:
        m.append("Habitación inexistente")
    if huespedes_invalidos.loc[idx]:
        m.append("Total de huéspedes inválido")
    if excede_capacidad.loc[idx]:
        m.append("Huéspedes exceden capacidad")
    if monto_invalido.loc[idx]:
        m.append("Monto inválido")

    motivos.append("; ".join(m))

revision["Motivo_Revision"] = motivos

# No se inventan valores dudosos: se separan de la tabla final.
estadias = estadias.loc[~problema_critico].copy()


# ============================================================
# 12. FORMATOS FINALES
# ============================================================

for c in ["Nro_Estadia", "Noches", "Habitacion", "Total_Huespedes"]:
    estadias[c] = estadias[c].astype(int)

estadias["Monto_Cobrado_Bs"] = estadias["Monto_Cobrado_Bs"].round(2)

estadias["Fecha_CheckIn"] = estadias["Fecha_CheckIn"].dt.strftime("%Y-%m-%d")
estadias["Fecha_CheckOut"] = estadias["Fecha_CheckOut"].dt.strftime("%Y-%m-%d")

estadias = (
    estadias[columnas_estadias]
    .sort_values(["Fecha_CheckIn", "Nro_Estadia"])
    .reset_index(drop=True)
)

habitaciones = habitaciones[columnas_habitaciones]


# ============================================================
# 13. GUARDAR
# ============================================================

estadias.to_csv(
    ESTADIAS_LIMPIAS,
    index=False,
    encoding="utf-8-sig"
)

habitaciones.to_csv(
    HABITACIONES_LIMPIAS,
    index=False,
    encoding="utf-8-sig"
)

revision.to_csv(
    PARA_REVISAR,
    index=False,
    encoding="utf-8-sig"
)


# ============================================================
# 14. AUDITORÍA
# ============================================================

auditoria = pd.DataFrame([
    {"Indicador": "Filas RAW estadías", "Resultado": filas_estadias_raw},
    {"Indicador": "Filas RAW habitaciones", "Resultado": filas_habitaciones_raw},
    {"Indicador": "Duplicados de estadía eliminados", "Resultado": duplicados_estadia},
    {"Indicador": "Habitaciones duplicadas eliminadas", "Resultado": duplicadas_hab},
    {"Indicador": "Capacidades de habitación corregidas", "Resultado": capacidades_corregidas},
    {"Indicador": "Habitaciones inválidas eliminadas", "Resultado": cantidad_habitaciones_invalidas},
    {"Indicador": "Habitaciones inexistentes en estadías", "Resultado": cantidad_habitacion_no_existe},
    {"Indicador": "Noches recalculadas", "Resultado": cantidad_noches_corregidas},
    {"Indicador": "Tipos de habitación corregidos", "Resultado": cantidad_tipo_corregido},
    {"Indicador": "Estadías que excedían capacidad", "Resultado": cantidad_excede_capacidad},
    {"Indicador": "Montos inválidos", "Resultado": cantidad_monto_invalido},
    {"Indicador": "Registros enviados a revisión", "Resultado": len(revision)},
    {"Indicador": "Habitaciones finales", "Resultado": len(habitaciones)},
    {"Indicador": "Estadías finales", "Resultado": len(estadias)},
    {"Indicador": "Huéspedes acumulados finales", "Resultado": int(estadias["Total_Huespedes"].sum())},
    {"Indicador": "Noches acumuladas finales", "Resultado": int(estadias["Noches"].sum())},
])

auditoria.to_csv(
    AUDITORIA,
    index=False,
    encoding="utf-8-sig"
)

print("\n==============================================")
print("LIMPIEZA DE ESTADÍAS Y HABITACIONES TERMINADA")
print("==============================================\n")
print(auditoria.to_string(index=False))
print("\nArchivos creados:")
print("✓", ESTADIAS_LIMPIAS)
print("✓", HABITACIONES_LIMPIAS)
print("✓", AUDITORIA)
print("✓", PARA_REVISAR)
