"""Analisis de las bases limpias entregadas por el personal del hotel."""

import argparse
from pathlib import Path

import numpy as np
import pandas as pd
from scipy.stats import chi2_contingency, spearmanr

INFLUENCIA = ["Nada", "Poco", "Moderadamente", "Bastante", "Mucho"]
VARIABLES_ENCUESTA = [
    "Motivo_Viaje", "Medio_Llegada", "Motivo_Eleccion_Hotel",
    "Importancia_Ubicacion_1a5", "Uso_Terminal_Buses", "Influencia_Traslado",
]
COLUMNAS_ESTADIAS = [
    "Nro_Estadia", "Fecha_CheckIn", "Fecha_CheckOut", "Habitacion",
    "Total_Huespedes", "Noches", "Monto_Cobrado_Bs", "Pais_Origen",
]


def cargar_csv(ruta, columnas, identificador, fechas=()):
    if not ruta.is_file():
        raise FileNotFoundError(f"No se encontro {ruta}. Ejecuta primero la limpieza.")
    datos = pd.read_csv(ruta)
    faltantes = set(columnas) - set(datos.columns)
    if faltantes:
        raise ValueError(f"{ruta.name}: faltan columnas {sorted(faltantes)}.")
    requeridos = datos[columnas].replace(r"^\s*$", np.nan, regex=True)
    if datos.empty or requeridos.isna().any().any():
        raise ValueError(f"{ruta.name}: base vacia o campos requeridos sin datos.")
    if datos[identificador].duplicated().any():
        raise ValueError(f"{ruta.name}: hay identificadores duplicados.")
    for columna in fechas:
        datos[columna] = pd.to_datetime(datos[columna], format="%Y-%m-%d", errors="raise")
    return datos


def validar_datos(estadias, habitaciones, encuesta):
    for datos, columnas in [
        (estadias, ["Nro_Estadia", "Habitacion", "Total_Huespedes", "Noches"]),
        (habitaciones, ["Habitacion"]),
        (encuesta, ["Nro_Encuesta", "Importancia_Ubicacion_1a5"]),
    ]:
        for columna in columnas:
            valores = pd.to_numeric(datos[columna], errors="raise")
            if not (np.isfinite(valores) & (valores > 0) & (valores % 1 == 0)).all():
                raise ValueError(f"{columna}: se requieren enteros positivos.")
            datos[columna] = valores
    montos = pd.to_numeric(estadias["Monto_Cobrado_Bs"], errors="raise")
    if not (np.isfinite(montos) & (montos >= 0)).all():
        raise ValueError("Monto_Cobrado_Bs contiene importes invalidos.")
    estadias["Monto_Cobrado_Bs"] = montos
    duracion = estadias["Fecha_CheckOut"] - estadias["Fecha_CheckIn"]
    if not duracion.eq(pd.to_timedelta(estadias["Noches"], unit="D")).all():
        raise ValueError("Las noches no coinciden con las fechas de ingreso y salida.")
    if not estadias["Habitacion"].isin(habitaciones["Habitacion"]).all():
        raise ValueError("Hay estadias con habitaciones ausentes del inventario.")
    for columna, categorias in {
        "Importancia_Ubicacion_1a5": range(1, 6),
        "Uso_Terminal_Buses": ["No", "S\u00ed"],
        "Influencia_Traslado": INFLUENCIA,
    }.items():
        if not encuesta[columna].isin(categorias).all():
            raise ValueError(f"{columna}: hay categorias fuera del catalogo.")


def resumir_hotel(estadias, habitaciones):
    huespedes = estadias["Total_Huespedes"].sum()
    noches = estadias["Noches"].sum()
    monto = estadias["Monto_Cobrado_Bs"].sum()
    nacionales = estadias.loc[estadias["Pais_Origen"].eq("Bolivia"), "Total_Huespedes"].sum()
    indicadores = {
        "Estadias": len(estadias),
        "Huespedes acumulados": huespedes,
        "Noches vendidas": noches,
        "Estancia media (noches)": round(noches / len(estadias), 2),
        "Monto cobrado total (Bs)": round(monto, 2),
        "Tarifa efectiva media por noche (Bs)": round(monto / noches, 2),
        "Huespedes nacionales (%)": round(100 * nacionales / huespedes, 2),
        "Habitaciones del hotel": habitaciones["Habitacion"].nunique(),
    }
    return pd.DataFrame(indicadores.items(), columns=["Indicador", "Valor"])


def resumir_meses(estadias):
    # El resumen mensual se agrupa por la fecha de ingreso.
    meses = estadias["Fecha_CheckIn"].dt.to_period("M").astype(str)
    resumen = estadias.assign(Anio_Mes=meses).groupby("Anio_Mes", as_index=False).agg(
        Estadias=("Nro_Estadia", "size"),
        Huespedes=("Total_Huespedes", "sum"),
        Noches=("Noches", "sum"),
        Monto_Cobrado_Bs=("Monto_Cobrado_Bs", "sum"),
    )
    resumen["Estancia_Media"] = resumen["Noches"] / resumen["Estadias"]
    resumen["Tarifa_Efectiva_Noche_Bs"] = resumen["Monto_Cobrado_Bs"] / resumen["Noches"]
    return resumen.round({
        "Monto_Cobrado_Bs": 2, "Estancia_Media": 2, "Tarifa_Efectiva_Noche_Bs": 2,
    })


def resumir_encuesta(encuesta):
    filas = []
    for variable in VARIABLES_ENCUESTA:
        for categoria, frecuencia in encuesta[variable].value_counts().items():
            filas.append({
                "Variable": variable, "Categoria": categoria,
                "Frecuencia": int(frecuencia),
                "Porcentaje": round(100 * frecuencia / len(encuesta), 2),
            })
    indicadores = {
        "Uso de terminal": encuesta["Uso_Terminal_Buses"].eq("S\u00ed"),
        "Ubicacion importante o muy importante": encuesta["Importancia_Ubicacion_1a5"].isin([4, 5]),
        "Influencia bastante o mucho": encuesta["Influencia_Traslado"].isin(INFLUENCIA[3:]),
        "Influencia moderada o mayor": encuesta["Influencia_Traslado"].isin(INFLUENCIA[2:]),
    }
    resumen = "\n".join(
        f"{nombre}: {int(mascara.sum())} ({100 * mascara.mean():.2f}%)"
        for nombre, mascara in indicadores.items()
    )
    return pd.DataFrame(filas), resumen


def interpretar_efecto(valor, spearman=False):
    if not np.isfinite(valor):
        return "No interpretable"
    # Cortes descriptivos del proyecto: no son umbrales universales.
    cortes = [(0.10, "Muy debil"), (0.30, "Debil"), (0.50, "Moderada")]
    cortes += [(0.70, "Fuerte"), (np.inf, "Muy fuerte")] if spearman else [(np.inf, "Fuerte")]
    return next(etiqueta for limite, etiqueta in cortes if abs(valor) < limite)


def resultado(nombre, prueba, variable, n, estadistico, p, medida, efecto, **extras):
    fila = {
        "Analisis": nombre, "Prueba": prueba, "Variable_1": variable,
        "Variable_2": "Influencia_Traslado", "N": n, "Estadistico": estadistico,
        "Grados_Libertad": np.nan, "P_Valor": p,
        "Significativo_005": ("Si" if p < 0.05 else "No") if np.isfinite(p) else "No evaluable",
        "Medida_Efecto": medida, "Efecto": efecto,
        "Interpretacion_Efecto": interpretar_efecto(efecto, spearman=medida == "Rho de Spearman"),
        "Minimo_Esperado": np.nan, "Pct_Celdas_Esperadas_Menor_5": np.nan,
    }
    fila.update(extras)
    return fila


def analizar_asociaciones(encuesta):
    tabla = pd.crosstab(encuesta["Uso_Terminal_Buses"], encuesta["Influencia_Traslado"])
    tabla = tabla.reindex(index=["No", "S\u00ed"], columns=INFLUENCIA, fill_value=0)
    # Las categorias vacias se conservan al exportar, pero no entran en el contraste.
    observados = tabla.loc[tabla.sum(axis=1) > 0, tabla.sum(axis=0) > 0]
    chi2 = p_chi = gl = v = minimo = porcentaje = np.nan
    if min(observados.shape) >= 2:
        chi2, p_chi, gl, esperados = chi2_contingency(observados, correction=False)
        v = np.sqrt(chi2 / (len(encuesta) * (min(observados.shape) - 1)))
        minimo = float(esperados.min())
        porcentaje = float(100 * (esperados < 5).mean())
    chi = resultado(
        "Uso de terminal vs influencia del traslado", "Chi-cuadrado", "Uso_Terminal_Buses",
        len(encuesta), chi2, p_chi, "V de Cramer", v, Grados_Libertad=gl,
        Minimo_Esperado=minimo, Pct_Celdas_Esperadas_Menor_5=porcentaje,
    )
    x = encuesta["Importancia_Ubicacion_1a5"]
    y = encuesta["Influencia_Traslado"].map(dict(zip(INFLUENCIA, range(1, 6))))
    rho = p_spearman = np.nan
    if len(encuesta) >= 3 and x.nunique() > 1 and y.nunique() > 1:
        rho, p_spearman = spearmanr(x, y, alternative="two-sided", nan_policy="raise")
    spearman = resultado(
        "Importancia de ubicacion vs influencia del traslado", "Correlacion de Spearman",
        "Importancia_Ubicacion_1a5", len(encuesta), rho, p_spearman, "Rho de Spearman", rho,
    )
    return pd.DataFrame([chi, spearman]), tabla


def ejecutar(entrada, salida):
    estadias = cargar_csv(
        entrada / "Estadias_Limpias_Final.csv", COLUMNAS_ESTADIAS, "Nro_Estadia",
        fechas=["Fecha_CheckIn", "Fecha_CheckOut"],
    )
    habitaciones = cargar_csv(entrada / "Habitaciones_Limpias_Final.csv", ["Habitacion"], "Habitacion")
    encuesta = cargar_csv(
        entrada / "Encuesta_Limpia_Final.csv", ["Nro_Encuesta", "Fecha_Encuesta", *VARIABLES_ENCUESTA],
        "Nro_Encuesta", fechas=["Fecha_Encuesta"],
    )
    validar_datos(estadias, habitaciones, encuesta)
    hotel = resumir_hotel(estadias, habitaciones)
    frecuencias, indicadores = resumir_encuesta(encuesta)
    inferencia, tabla = analizar_asociaciones(encuesta)
    archivos = {
        "Resumen_Hotel.csv": hotel,
        "Resumen_Mensual_Hotel.csv": resumir_meses(estadias),
        "Frecuencias_Encuesta.csv": frecuencias,
        "Tabla_UsoTerminal_vs_Influencia.csv": tabla,
        "Analisis_Estadistico_Final.csv": inferencia,
    }
    salida.mkdir(parents=True, exist_ok=True)
    for nombre, datos in archivos.items():
        datos.to_csv(salida / nombre, index=nombre.startswith("Tabla_"), encoding="utf-8-sig")
    vista = inferencia[["Prueba", "N", "Estadistico", "P_Valor", "Efecto", "Significativo_005"]]
    texto = (
        "ANALISIS ESTADISTICO FINAL\n\n"
        f"DATOS DEL HOTEL\n{hotel.to_string(index=False)}\n\n"
        f"ENCUESTA (N = {len(encuesta)})\n{indicadores}\n\n"
        f"ASOCIACIONES\n{vista.to_string(index=False, float_format=lambda v: f'{v:.6g}')}\n\n"
        "Fuente: bases limpias entregadas por el personal del hotel.\n"
        "Las noches son de habitacion. Los huespedes acumulados no son personas unicas.\n"
        "La tarifa efectiva expresa monto cobrado por noche. No mide utilidad.\n"
        "Los CSV conservan precision: un resultado no evaluable se deja vacio.\n"
        "Los valores p son asintoticos. Revisar las frecuencias esperadas de chi-cuadrado.\n"
        "La asociacion no demuestra causalidad ni garantiza representatividad.\n"
    )
    if inferencia.iloc[0]["Minimo_Esperado"] < 5:
        texto += "Atencion: hay frecuencias esperadas menores que cinco. Revisar la aproximacion.\n"
    (salida / "Resumen_Analisis_Estadistico.txt").write_text(texto, encoding="utf-8")
    print(texto)
    print(f"Se guardaron seis archivos en {salida.resolve()}")


def main():
    carpeta = Path(__file__).resolve().parent
    en_paquete = carpeta.name == "03_SCRIPTS"
    base = carpeta.parent if en_paquete else carpeta
    parser = argparse.ArgumentParser(description="Analiza las bases limpias del hotel.")
    parser.add_argument("--entrada", type=Path, default=base / "02_LIMPIOS")
    parser.add_argument("--salida", type=Path, default=base / ("04_RESULTADOS" if en_paquete else "03_RESULTADOS"))
    args = parser.parse_args()
    if args.entrada.resolve() == args.salida.resolve():
        parser.error("Las carpetas de entrada y salida deben ser distintas.")
    try:
        ejecutar(args.entrada, args.salida)
    except (OSError, ValueError) as error:
        parser.exit(1, f"Error: {error}\n")


if __name__ == "__main__":
    main()
