"""Limpieza de estadias e inventario entregados por el personal del hotel."""

import argparse
from pathlib import Path

import pandas as pd

COLUMNAS_ESTADIAS = [
    "Nro_Estadia", "Fecha_CheckIn", "Fecha_CheckOut", "Noches", "Habitacion",
    "Tipo_Habitacion", "Total_Huespedes", "Pais_Origen", "Departamento_Origen",
    "Monto_Cobrado_Bs",
]
COLUMNAS_HABITACIONES = [
    "Habitacion", "Piso", "Tipo_Habitacion", "Capacidad", "Tarifa_Base_Bs",
]
CAPACIDADES = {
    "Simple": 1, "Matrimonial": 2, "Doble": 2, "Triple": 3,
    "Cu\u00e1druple": 4, "Familiar": 3, "Fami Duo": 6,
}
PAISES = [
    "Bolivia", "Argentina", "Per\u00fa", "Brasil", "Chile", "Paraguay",
    "Colombia", "Ecuador", "Estados Unidos", "Espa\u00f1a", "Francia", "Alemania",
]
DEPARTAMENTOS = [
    "La Paz", "Cochabamba", "Santa Cruz", "Oruro", "Potos\u00ed",
    "Chuquisaca", "Tarija", "Beni", "Pando",
]
ALIAS_TIPOS = {"matrimonal": "Matrimonial", "familar": "Familiar", "famiduo": "Fami Duo"}


def cargar_csv(ruta, columnas):
    if not ruta.is_file():
        raise FileNotFoundError(f"No se encontro: {ruta}")
    datos = pd.read_csv(ruta, dtype="string", encoding="utf-8-sig")
    faltantes = set(columnas) - set(datos.columns)
    if faltantes:
        raise ValueError(f"{ruta.name}: faltan columnas {sorted(faltantes)}.")
    datos = datos[columnas].copy()
    for columna in columnas:
        datos[columna] = (
            datos[columna].str.strip().str.replace(r"\s+", " ", regex=True)
            .replace("", pd.NA)
        )
    return datos


def normalizar(serie, opciones, alias=None):
    def clave(valores):
        return (
            valores.astype("string").str.casefold().str.normalize("NFKD")
            .str.replace(r"[\u0300-\u036f]", "", regex=True)
        )
    mapa = dict(zip(clave(pd.Series(list(opciones))), opciones))
    mapa.update(alias or {})
    return clave(serie).map(mapa).fillna(serie)


def convertir_fecha(serie):
    fechas = pd.Series(pd.NaT, index=serie.index, dtype="datetime64[ns]")
    for formato in ("%Y-%m-%d", "%d/%m/%Y", "%d-%m-%Y"):
        pendientes = fechas.isna()
        fechas.loc[pendientes] = pd.to_datetime(
            serie.loc[pendientes], format=formato, errors="coerce"
        )
    return fechas


def convertir_numero(serie, moneda=False):
    if moneda:
        serie = (
            serie.str.replace(r"(?i)^bs\.?\s*", "", regex=True)
            .str.replace(" ", "", regex=False).str.replace(",", ".", regex=False)
        )
    return pd.to_numeric(serie, errors="coerce").replace(
        [float("inf"), -float("inf")], pd.NA
    )


def entero_valido(serie, minimo=1):
    return (serie.ge(minimo) & serie.lt(2**63) & serie.mod(1).eq(0)).fillna(False)


def limpiar_habitaciones(datos):
    datos = datos.copy()
    datos["Tipo_Habitacion"] = normalizar(datos["Tipo_Habitacion"], CAPACIDADES, ALIAS_TIPOS)
    for columna in ("Habitacion", "Piso", "Capacidad"):
        datos[columna] = convertir_numero(datos[columna])
    datos["Tarifa_Base_Bs"] = convertir_numero(datos["Tarifa_Base_Bs"], moneda=True)

    capacidad = datos["Tipo_Habitacion"].map(CAPACIDADES)
    corregidas = capacidad.notna() & ~datos["Capacidad"].eq(capacidad).fillna(False)
    datos["Capacidad"] = capacidad
    validas = (
        entero_valido(datos["Habitacion"]) & entero_valido(datos["Piso"], minimo=0)
        & entero_valido(datos["Capacidad"]) & datos["Tipo_Habitacion"].isin(CAPACIDADES)
        & datos["Tarifa_Base_Bs"].ge(0).fillna(False)
    )
    limpias = datos.loc[validas].copy()
    duplicadas = limpias["Habitacion"].duplicated(keep="first")
    limpias = limpias.loc[~duplicadas].copy()
    for columna in ("Habitacion", "Piso", "Capacidad"):
        limpias[columna] = limpias[columna].astype("int64")
    limpias["Tarifa_Base_Bs"] = limpias["Tarifa_Base_Bs"].astype(float).round(2)

    resumen = {
        "Habitaciones duplicadas eliminadas": int(duplicadas.sum()),
        "Capacidades de habitacion corregidas": int(corregidas.sum()),
        "Habitaciones invalidas eliminadas": int((~validas).sum()),
    }
    return limpias.sort_values("Habitacion").reset_index(drop=True), resumen


def limpiar_estadias(datos, habitaciones):
    originales = datos.copy()
    datos = datos.copy()
    datos["Tipo_Habitacion"] = normalizar(datos["Tipo_Habitacion"], CAPACIDADES, ALIAS_TIPOS)
    datos["Pais_Origen"] = normalizar(datos["Pais_Origen"], PAISES)
    datos["Departamento_Origen"] = normalizar(
        datos["Departamento_Origen"], DEPARTAMENTOS,
        {"sta. cruz": "Santa Cruz", "sta cruz": "Santa Cruz"},
    )
    for columna in ("Fecha_CheckIn", "Fecha_CheckOut"):
        datos[columna] = convertir_fecha(datos[columna])
    for columna in ("Nro_Estadia", "Noches", "Habitacion", "Total_Huespedes"):
        datos[columna] = convertir_numero(datos[columna])
    datos["Monto_Cobrado_Bs"] = convertir_numero(datos["Monto_Cobrado_Bs"], moneda=True)

    # Las noches se calculan con las fechas y el tipo se toma del inventario.
    noches = (datos["Fecha_CheckOut"] - datos["Fecha_CheckIn"]).dt.days
    noches_corregidas = noches.notna() & ~datos["Noches"].eq(noches).fillna(False)
    datos["Noches"] = noches
    maestro = habitaciones.set_index("Habitacion")
    tipo = datos["Habitacion"].map(maestro["Tipo_Habitacion"])
    capacidad = datos["Habitacion"].map(maestro["Capacidad"])
    tipos_corregidos = tipo.notna() & ~datos["Tipo_Habitacion"].eq(tipo).fillna(False)
    datos["Tipo_Habitacion"] = tipo

    problemas = pd.DataFrame({
        "ID de estadia invalido": ~entero_valido(datos["Nro_Estadia"]),
        "Fecha invalida": datos[["Fecha_CheckIn", "Fecha_CheckOut"]].isna().any(axis=1),
        "Check-Out <= Check-In": noches.le(0),
        "Habitacion inexistente o invalida": (
            ~entero_valido(datos["Habitacion"]) | ~datos["Habitacion"].isin(maestro.index)
        ),
        "Total de huespedes invalido": ~entero_valido(datos["Total_Huespedes"]),
        "Huespedes exceden capacidad": datos["Total_Huespedes"].gt(capacidad),
        "Monto invalido": ~datos["Monto_Cobrado_Bs"].ge(0).fillna(False),
        "Pais de origen vacio": datos["Pais_Origen"].isna(),
    }).fillna(False)
    invalidas = problemas.any(axis=1)
    revision = originales.loc[invalidas].copy()
    revision["Motivo_Revision"] = problemas.loc[invalidas].apply(
        lambda fila: ": ".join(fila.index[fila]), axis=1
    ) if invalidas.any() else pd.Series(dtype="string")

    limpias = datos.loc[~invalidas].copy()
    duplicadas = limpias["Nro_Estadia"].duplicated(keep="first")
    limpias = limpias.loc[~duplicadas].copy()
    limpias.loc[limpias["Pais_Origen"].ne("Bolivia"), "Departamento_Origen"] = pd.NA
    for columna in ("Nro_Estadia", "Noches", "Habitacion", "Total_Huespedes"):
        limpias[columna] = limpias[columna].astype("int64")
    for columna in ("Fecha_CheckIn", "Fecha_CheckOut"):
        limpias[columna] = limpias[columna].dt.strftime("%Y-%m-%d")
    limpias["Monto_Cobrado_Bs"] = limpias["Monto_Cobrado_Bs"].astype(float).round(2)
    limpias = limpias.sort_values(["Fecha_CheckIn", "Nro_Estadia"]).reset_index(drop=True)

    resumen = {
        "Duplicados de estadia eliminados": int(duplicadas.sum()),
        "Habitaciones inexistentes en estadias": int(problemas["Habitacion inexistente o invalida"].sum()),
        "Noches recalculadas": int(noches_corregidas.sum()),
        "Tipos de habitacion corregidos": int(tipos_corregidos.sum()),
        "Estadias que excedian capacidad": int(problemas["Huespedes exceden capacidad"].sum()),
        "Montos invalidos": int(problemas["Monto invalido"].sum()),
    }
    return limpias, revision, resumen


def ejecutar(entrada, salida):
    archivo_estadias = entrada / "01_Estadias_2025_Ago2026.csv"
    archivo_habitaciones = entrada / "04_Habitaciones_59.csv"
    estadias = cargar_csv(archivo_estadias, COLUMNAS_ESTADIAS)
    habitaciones = cargar_csv(archivo_habitaciones, COLUMNAS_HABITACIONES)
    filas_estadias, filas_habitaciones = len(estadias), len(habitaciones)
    habitaciones, resumen_hab = limpiar_habitaciones(habitaciones)
    estadias, revision, resumen_est = limpiar_estadias(estadias, habitaciones)

    indicadores = {
        "Filas DATOS estadias": filas_estadias,
        "Filas DATOS habitaciones": filas_habitaciones,
        "Duplicados de estadia eliminados": resumen_est.pop("Duplicados de estadia eliminados"),
        **resumen_hab,
        **resumen_est,
        "Registros enviados a revision": len(revision),
        "Habitaciones finales": len(habitaciones),
        "Estadias finales": len(estadias),
        "Huespedes acumulados finales": int(estadias["Total_Huespedes"].sum()),
        "Noches acumuladas finales": int(estadias["Noches"].sum()),
    }
    auditoria = pd.DataFrame(indicadores.items(), columns=["Indicador", "Resultado"])
    salida.mkdir(parents=True, exist_ok=True)
    for nombre, tabla in {
        "Estadias_Limpias_Final.csv": estadias,
        "Habitaciones_Limpias_Final.csv": habitaciones,
        "Auditoria_Limpieza_Estadias.csv": auditoria,
        "Registros_Estadias_Para_Revisar.csv": revision,
    }.items():
        tabla.to_csv(salida / nombre, index=False, encoding="utf-8-sig")
    print(auditoria.to_string(index=False))
    print(f"Resultados guardados en: {salida.resolve()}")


def main():
    carpeta = Path(__file__).resolve().parent
    en_scripts = carpeta.name == "03_SCRIPTS"
    base = carpeta.parent if en_scripts else carpeta
    parser = argparse.ArgumentParser(description="Limpieza de estadias y habitaciones.")
    parser.add_argument("--entrada", type=Path, default=base / "01_DATOS" if en_scripts else base)
    parser.add_argument("--salida", type=Path, default=base / "02_LIMPIOS")
    args = parser.parse_args()
    ejecutar(args.entrada, args.salida)


if __name__ == "__main__":
    main()
