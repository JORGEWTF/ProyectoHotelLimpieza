"""Limpieza de encuestas anonimas entregadas por el personal del hotel."""

import argparse
from pathlib import Path

import pandas as pd

COLUMNAS = [
    "Nro_Encuesta", "Fecha_Encuesta", "Motivo_Viaje", "Medio_Llegada",
    "Motivo_Eleccion_Hotel", "Importancia_Ubicacion_1a5",
    "Uso_Terminal_Buses", "Influencia_Traslado",
]
CATALOGOS = {
    "Motivo_Viaje": [
        "Trabajo / negocios", "Turismo / vacaciones", "Salud",
        "Visita a familiares o amigos", "Estudios / tr\u00e1mites", "Otro",
    ],
    "Medio_Llegada": ["Bus", "Avi\u00f3n", "Veh\u00edculo particular", "Otro"],
    "Motivo_Eleccion_Hotel": [
        "Precio", "Ubicaci\u00f3n", "Recomendaci\u00f3n", "Ya me hosped\u00e9 anteriormente",
        "Disponibilidad de habitaci\u00f3n", "Otro",
    ],
    "Uso_Terminal_Buses": ["S\u00ed", "No"],
    "Influencia_Traslado": ["Nada", "Poco", "Moderadamente", "Bastante", "Mucho"],
}


def normalizar_claves(serie):
    return (
        serie.astype("string").str.casefold().str.normalize("NFKD")
        .str.replace(r"[\u0300-\u036f]", "", regex=True)
        .str.replace(r"\s*/\s*", "/", regex=True)
    )


def convertir_fecha(serie):
    fechas = pd.Series(pd.NaT, index=serie.index, dtype="datetime64[ns]")
    for formato in ("%Y-%m-%d", "%d/%m/%Y", "%d-%m-%Y"):
        pendientes = fechas.isna()
        fechas.loc[pendientes] = pd.to_datetime(
            serie.loc[pendientes], format=formato, errors="coerce"
        )
    return fechas


def limpiar_encuesta(archivo):
    datos = pd.read_csv(archivo, dtype="string", encoding="utf-8-sig")
    faltantes = set(COLUMNAS) - set(datos.columns)
    if faltantes:
        raise ValueError(f"Faltan columnas en la encuesta: {sorted(faltantes)}.")

    filas_datos = len(datos)
    auxiliares = [columna for columna in datos.columns if columna not in COLUMNAS]
    datos = datos[COLUMNAS].copy()
    for columna in COLUMNAS:
        datos[columna] = (
            datos[columna].str.strip().str.replace(r"\s+", " ", regex=True)
            .replace("", pd.NA)
        )

    datos["Fecha_Encuesta"] = convertir_fecha(datos["Fecha_Encuesta"])
    for columna in ("Nro_Encuesta", "Importancia_Ubicacion_1a5"):
        datos[columna] = pd.to_numeric(datos[columna], errors="coerce").replace(
            [float("inf"), -float("inf")], pd.NA
        )

    for columna, opciones in CATALOGOS.items():
        mapa = dict(zip(normalizar_claves(pd.Series(opciones)), opciones))
        if columna == "Uso_Terminal_Buses":
            mapa.update({"1": "S\u00ed", "0": "No", "1.0": "S\u00ed", "0.0": "No"})
        datos[columna] = normalizar_claves(datos[columna]).map(mapa)

    identificadores = datos["Nro_Encuesta"]
    problemas = pd.DataFrame({
        "Fechas invalidas": datos["Fecha_Encuesta"].isna(),
        "IDs invalidos": ~(
            identificadores.gt(0) & identificadores.lt(2**63)
            & identificadores.mod(1).eq(0)
        ).fillna(False),
        "Importancia fuera de rango": ~datos["Importancia_Ubicacion_1a5"].isin(range(1, 6)),
        "Categorias invalidas": datos[list(CATALOGOS)].isna().any(axis=1),
    })
    invalidos = problemas.any(axis=1)
    validos = datos.loc[~invalidos].copy()

    # Se conserva la primera respuesta valida de cada ID.
    duplicados = validos["Nro_Encuesta"].duplicated(keep="first")
    limpios = validos.loc[~duplicados].copy()
    for columna in ("Nro_Encuesta", "Importancia_Ubicacion_1a5"):
        limpios[columna] = limpios[columna].astype("int64")
    limpios["Fecha_Encuesta"] = limpios["Fecha_Encuesta"].dt.strftime("%Y-%m-%d")
    limpios = limpios.sort_values(["Fecha_Encuesta", "Nro_Encuesta"]).reset_index(drop=True)

    indicadores = {
        "Encuestas DATOS": filas_datos,
        "Columnas auxiliares eliminadas": ", ".join(auxiliares) or "Ninguna",
        "IDs duplicados eliminados": int(duplicados.sum()),
        **{nombre: int(problemas[nombre].sum()) for nombre in problemas},
        "Registros invalidos eliminados": int(invalidos.sum()),
        "Encuestas finales": len(limpios),
        "Encuestas con uso de terminal = Si": int(limpios["Uso_Terminal_Buses"].eq("S\u00ed").sum()),
        "Encuestas con uso de terminal = No": int(limpios["Uso_Terminal_Buses"].eq("No").sum()),
    }
    auditoria = pd.DataFrame(indicadores.items(), columns=["Indicador", "Resultado"])
    return limpios, auditoria


def main():
    parser = argparse.ArgumentParser(description="Limpieza de la encuesta de huespedes.")
    parser.add_argument("--entrada", type=Path, help="Archivo CSV de encuestas.")
    parser.add_argument("--salida", type=Path, help="Carpeta para los archivos limpios.")
    args = parser.parse_args()

    base = Path(__file__).resolve().parent
    carpeta_datos = base
    if base.name == "03_SCRIPTS":
        base = base.parent
        carpeta_datos = base / "01_DATOS"

    archivo = args.entrada or carpeta_datos / "02_Encuestas_2026.csv"
    if not archivo.is_file():
        raise FileNotFoundError(f"No se encontro: {archivo}")

    limpios, auditoria = limpiar_encuesta(archivo)
    salida = args.salida or base / "02_LIMPIOS"
    salida.mkdir(parents=True, exist_ok=True)
    for nombre, tabla in {
        "Encuesta_Limpia_Final.csv": limpios,
        "Auditoria_Limpieza_Encuesta.csv": auditoria,
    }.items():
        tabla.to_csv(salida / nombre, index=False, encoding="utf-8-sig")

    print(f"Archivo procesado: {archivo.name}")
    print(auditoria.to_string(index=False))
    print(f"Archivos guardados en: {salida.resolve()}")


if __name__ == "__main__":
    main()
