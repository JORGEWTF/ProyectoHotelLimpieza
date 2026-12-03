# -*- coding: utf-8 -*-
"""
LIMPIEZA DE ENCUESTA 2026
Cuestionario breve de experiencia del huésped.

Coloca este script en la misma carpeta que:
- 02_Encuestas_2026.csv

También acepta:
- 02_Encuestas_2026_SIN_ULTIMA_COLUMNA.csv

Genera:
- 02_LIMPIOS/Encuesta_Limpia_Final.csv
- 02_LIMPIOS/Auditoria_Limpieza_Encuesta.csv

IMPORTANTE:
La encuesta es anónima, por lo que NO se intenta unir cada
respuesta con una estadía específica.
"""

import pandas as pd
from pathlib import Path

# ============================================================
# CONFIGURACIÓN
# ============================================================

BASE = Path(__file__).resolve().parent

CANDIDATOS = [
    BASE / "02_Encuestas_2026_SIN_ULTIMA_COLUMNA.csv",
    BASE / "02_Encuestas_2026.csv",
]

RAW_ENCUESTA = next(
    (p for p in CANDIDATOS if p.exists()),
    None
)

if RAW_ENCUESTA is None:
    raise FileNotFoundError(
        "No se encontró 02_Encuestas_2026.csv ni "
        "02_Encuestas_2026_SIN_ULTIMA_COLUMNA.csv"
    )

SALIDA = BASE / "02_LIMPIOS"
SALIDA.mkdir(exist_ok=True)

ARCHIVO_FINAL = SALIDA / "Encuesta_Limpia_Final.csv"
ARCHIVO_AUDITORIA = SALIDA / "Auditoria_Limpieza_Encuesta.csv"


# ============================================================
# FUNCIONES
# ============================================================

def limpiar_texto(serie):
    return (
        serie.astype("string")
        .str.strip()
        .str.replace(r"\s+", " ", regex=True)
    )


def normalizar_por_mapa(serie, mapa):
    serie = limpiar_texto(serie)

    mapa_cf = {
        str(k).strip().casefold(): v
        for k, v in mapa.items()
    }

    return serie.map(
        lambda x: mapa_cf.get(str(x).casefold(), x)
        if pd.notna(x)
        else pd.NA
    )


def convertir_fecha(serie):
    resultado = pd.Series(
        pd.NaT,
        index=serie.index,
        dtype="datetime64[ns]"
    )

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


# ============================================================
# CATÁLOGOS DE RESPUESTAS
# ============================================================

MAPA_MOTIVO_VIAJE = {
    "trabajo / negocios": "Trabajo / negocios",
    "trabajo/negocios": "Trabajo / negocios",
    "turismo / vacaciones": "Turismo / vacaciones",
    "turismo/vacaciones": "Turismo / vacaciones",
    "salud": "Salud",
    "visita a familiares o amigos": "Visita a familiares o amigos",
    "estudios / trámites": "Estudios / trámites",
    "estudios/trámites": "Estudios / trámites",
    "estudios / tramites": "Estudios / trámites",
    "otro": "Otro",
}

MAPA_MEDIO = {
    "bus": "Bus",
    "avión": "Avión",
    "avion": "Avión",
    "vehículo particular": "Vehículo particular",
    "vehiculo particular": "Vehículo particular",
    "otro": "Otro",
}

MAPA_ELECCION = {
    "precio": "Precio",
    "ubicación": "Ubicación",
    "ubicacion": "Ubicación",
    "recomendación": "Recomendación",
    "recomendacion": "Recomendación",
    "ya me hospedé anteriormente": "Ya me hospedé anteriormente",
    "ya me hospede anteriormente": "Ya me hospedé anteriormente",
    "disponibilidad de habitación": "Disponibilidad de habitación",
    "disponibilidad de habitacion": "Disponibilidad de habitación",
    "otro": "Otro",
}

MAPA_SI_NO = {
    "sí": "Sí",
    "si": "Sí",
    "1": "Sí",
    "no": "No",
    "0": "No",
}

MAPA_INFLUENCIA = {
    "nada": "Nada",
    "poco": "Poco",
    "moderadamente": "Moderadamente",
    "bastante": "Bastante",
    "mucho": "Mucho",
}


# ============================================================
# 1. CARGAR
# ============================================================

df = pd.read_csv(RAW_ENCUESTA)

filas_raw = len(df)

# Si accidentalmente quedó una columna auxiliar, se elimina.
columnas_auxiliares_eliminadas = []

for columna in ["Tipo_Dato"]:
    if columna in df.columns:
        columnas_auxiliares_eliminadas.append(columna)
        df = df.drop(columns=[columna])


# ============================================================
# 2. VALIDAR ESTRUCTURA
# ============================================================

columnas_finales = [
    "Nro_Encuesta",
    "Fecha_Encuesta",
    "Motivo_Viaje",
    "Medio_Llegada",
    "Motivo_Eleccion_Hotel",
    "Importancia_Ubicacion_1a5",
    "Uso_Terminal_Buses",
    "Influencia_Traslado",
]

faltan = set(columnas_finales) - set(df.columns)

if faltan:
    raise ValueError(
        f"Faltan columnas en la encuesta: {sorted(faltan)}"
    )


# ============================================================
# 3. LIMPIEZA GENERAL
# ============================================================

for columna in df.select_dtypes(include=["object", "string"]).columns:
    df[columna] = limpiar_texto(df[columna])

df["Fecha_Encuesta"] = convertir_fecha(
    df["Fecha_Encuesta"]
)

df["Nro_Encuesta"] = pd.to_numeric(
    df["Nro_Encuesta"],
    errors="coerce"
)

df["Importancia_Ubicacion_1a5"] = pd.to_numeric(
    df["Importancia_Ubicacion_1a5"],
    errors="coerce"
)


# ============================================================
# 4. NORMALIZAR CATEGORÍAS
# ============================================================

df["Motivo_Viaje"] = normalizar_por_mapa(
    df["Motivo_Viaje"],
    MAPA_MOTIVO_VIAJE
)

df["Medio_Llegada"] = normalizar_por_mapa(
    df["Medio_Llegada"],
    MAPA_MEDIO
)

df["Motivo_Eleccion_Hotel"] = normalizar_por_mapa(
    df["Motivo_Eleccion_Hotel"],
    MAPA_ELECCION
)

df["Uso_Terminal_Buses"] = normalizar_por_mapa(
    df["Uso_Terminal_Buses"],
    MAPA_SI_NO
)

df["Influencia_Traslado"] = normalizar_por_mapa(
    df["Influencia_Traslado"],
    MAPA_INFLUENCIA
)


# ============================================================
# 5. VALIDACIONES
# ============================================================

duplicados_id = int(
    df["Nro_Encuesta"].duplicated(keep="first").sum()
)

# Solo se elimina por ID repetido.
# Dos personas pueden responder exactamente igual y ambas son válidas.
df = (
    df.drop_duplicates(
        subset=["Nro_Encuesta"],
        keep="first"
    )
    .copy()
)

fecha_invalida = df["Fecha_Encuesta"].isna()

id_invalido = (
    df["Nro_Encuesta"].isna()
    |
    (df["Nro_Encuesta"] <= 0)
)

importancia_fuera_rango = (
    df["Importancia_Ubicacion_1a5"].isna()
    |
    ~df["Importancia_Ubicacion_1a5"].between(1, 5)
)

categorias_invalidas = (
    ~df["Uso_Terminal_Buses"].isin(["Sí", "No"])
    |
    ~df["Influencia_Traslado"].isin([
        "Nada",
        "Poco",
        "Moderadamente",
        "Bastante",
        "Mucho"
    ])
)

cantidad_fecha_invalida = int(fecha_invalida.sum())
cantidad_id_invalido = int(id_invalido.sum())
cantidad_importancia_invalida = int(importancia_fuera_rango.sum())
cantidad_categoria_invalida = int(categorias_invalidas.sum())

problema = (
    fecha_invalida
    |
    id_invalido
    |
    importancia_fuera_rango
    |
    categorias_invalidas
)

registros_invalidos = int(problema.sum())

# Los registros no válidos se excluyen del archivo limpio.
df = df.loc[~problema].copy()


# ============================================================
# 6. FORMATOS FINALES
# ============================================================

df["Nro_Encuesta"] = df["Nro_Encuesta"].astype(int)
df["Importancia_Ubicacion_1a5"] = (
    df["Importancia_Ubicacion_1a5"].astype(int)
)
df["Fecha_Encuesta"] = (
    df["Fecha_Encuesta"].dt.strftime("%Y-%m-%d")
)

df = (
    df[columnas_finales]
    .sort_values(["Fecha_Encuesta", "Nro_Encuesta"])
    .reset_index(drop=True)
)


# ============================================================
# 7. AUDITORÍA
# ============================================================

auditoria = pd.DataFrame([
    {"Indicador": "Encuestas RAW", "Resultado": filas_raw},
    {
        "Indicador": "Columnas auxiliares eliminadas",
        "Resultado": ", ".join(columnas_auxiliares_eliminadas)
        if columnas_auxiliares_eliminadas
        else "Ninguna"
    },
    {"Indicador": "IDs duplicados eliminados", "Resultado": duplicados_id},
    {"Indicador": "Fechas inválidas", "Resultado": cantidad_fecha_invalida},
    {"Indicador": "IDs inválidos", "Resultado": cantidad_id_invalido},
    {
        "Indicador": "Importancia fuera de rango",
        "Resultado": cantidad_importancia_invalida
    },
    {
        "Indicador": "Categorías inválidas",
        "Resultado": cantidad_categoria_invalida
    },
    {"Indicador": "Registros inválidos eliminados", "Resultado": registros_invalidos},
    {"Indicador": "Encuestas finales", "Resultado": len(df)},
    {
        "Indicador": "Encuestas con uso de terminal = Sí",
        "Resultado": int((df["Uso_Terminal_Buses"] == "Sí").sum())
    },
    {
        "Indicador": "Encuestas con uso de terminal = No",
        "Resultado": int((df["Uso_Terminal_Buses"] == "No").sum())
    },
])


# ============================================================
# 8. GUARDAR
# ============================================================

df.to_csv(
    ARCHIVO_FINAL,
    index=False,
    encoding="utf-8-sig"
)

auditoria.to_csv(
    ARCHIVO_AUDITORIA,
    index=False,
    encoding="utf-8-sig"
)

print("\n====================================")
print("LIMPIEZA DE ENCUESTA TERMINADA")
print("====================================\n")
print(auditoria.to_string(index=False))
print("\nArchivos creados:")
print("✓", ARCHIVO_FINAL)
print("✓", ARCHIVO_AUDITORIA)
