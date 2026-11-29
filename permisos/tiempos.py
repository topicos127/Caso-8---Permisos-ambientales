"""«Mis tiempos»: cuanto tarda la consultora en preparar, someter y obtener respuesta, y cuanto retrabajo tiene.

Todo sale de lo que Apto ya guarda (fechas del expediente, resoluciones, devoluciones internas y versiones de los
documentos); no hay datos nuevos que cargar. Sirve para medir el efecto de trabajar con la plataforma (antes y despues)
y para que el director vea donde se le va el tiempo. Son funciones puras: reciben filas ya leidas y no tocan la base.

Definiciones:
- Preparacion: dias calendario desde que el expediente entra hasta que se somete.
- Evaluacion: dias habiles desde el sometimiento hasta la fecha de la resolucion registrada.
- Devolucion: el director devuelve el expediente al consultor con observaciones (retrabajo interno antes de someter).
- Reentrega: un documento que se subio mas de una vez (tiene mas de una version).
"""
from datetime import date

from .reglas import como_fecha, dias_habiles_entre

CATEGORIAS = ("I", "II", "III")
MESES_ES = ["ene", "feb", "mar", "abr", "may", "jun", "jul", "ago", "sep", "oct", "nov", "dic"]
MESES_DE_SERIE = 6


def _promedio(valores, decimales=1):
    valores = list(valores)
    return round(sum(valores) / len(valores), decimales) if valores else None


def _porcentaje(parte, total):
    return round(parte * 100 / total, 1) if total else None


def _meses_hacia_atras(hoy, cantidad):
    """Lista de (anio, mes) de los ultimos `cantidad` meses, del mas viejo al actual."""
    anio, mes = hoy.year, hoy.month
    salida = []
    for _ in range(cantidad):
        salida.append((anio, mes))
        mes -= 1
        if mes == 0:
            anio, mes = anio - 1, 12
    return list(reversed(salida))


def _del_expediente(e, resolucion, devoluciones):
    """Los tiempos de un expediente: preparacion (calendario), evaluacion (habiles) y devoluciones."""
    ingreso = como_fecha(e.get("fecha_ingreso"))
    sometido = como_fecha(e.get("fecha_sometimiento"))
    resuelto = como_fecha(resolucion["fecha_resolucion"]) if resolucion else None
    preparacion = (sometido - ingreso).days if ingreso and sometido and sometido >= ingreso else None
    evaluacion = dias_habiles_entre(sometido, resuelto) if sometido and resuelto and resuelto >= sometido else None
    return {"ingreso": ingreso, "sometido": sometido, "preparacion": preparacion, "evaluacion": evaluacion,
            "devoluciones": devoluciones, "resultado": resolucion["resultado"] if resolucion else None}


def calcular(expedientes, resoluciones, devoluciones, documentos, hoy):
    """expedientes: filas con categoria, estado, fecha_ingreso y fecha_sometimiento (id incluido).
    resoluciones: {expediente_id: {"resultado", "fecha_resolucion"}}. devoluciones: {expediente_id: cantidad}.
    documentos: filas {"versiones": n} de los documentos recibidos. hoy: date."""
    filas = []
    for e in expedientes:
        f = _del_expediente(e, resoluciones.get(e["id"]), int(devoluciones.get(e["id"], 0)))
        f["categoria"] = e["categoria"] if e["categoria"] in CATEGORIAS else "II"
        filas.append(f)

    def resumen(grupo):
        sometidos = [f for f in grupo if f["sometido"]]
        resueltos = [f for f in grupo if f["resultado"]]
        return {
            "expedientes": len(grupo),
            "sometidos": len(sometidos),
            "resueltos": len(resueltos),
            "aprobados": sum(1 for f in resueltos if f["resultado"] == "aprobado"),
            "rechazados": sum(1 for f in resueltos if f["resultado"] == "rechazado"),
            "preparacion": {"promedio": _promedio(f["preparacion"] for f in sometidos if f["preparacion"] is not None),
                            "n": sum(1 for f in sometidos if f["preparacion"] is not None)},
            "evaluacion": {"promedio": _promedio(f["evaluacion"] for f in resueltos if f["evaluacion"] is not None),
                           "n": sum(1 for f in resueltos if f["evaluacion"] is not None)},
            "aprobacion_pct": _porcentaje(sum(1 for f in resueltos if f["resultado"] == "aprobado"), len(resueltos)),
            "devoluciones": {"total": sum(f["devoluciones"] for f in grupo),
                             "por_expediente": _promedio((f["devoluciones"] for f in grupo), 2),
                             "expedientes_devueltos": sum(1 for f in grupo if f["devoluciones"] > 0),
                             "pct_devueltos": _porcentaje(sum(1 for f in grupo if f["devoluciones"] > 0), len(grupo))},
        }

    total = resumen(filas)
    recibidos = len(documentos)
    con_reentrega = sum(1 for d in documentos if int(d["versiones"]) > 1)
    total["documentos"] = {
        "recibidos": recibidos, "con_reentrega": con_reentrega, "pct_reentrega": _porcentaje(con_reentrega, recibidos),
        "versiones_por_documento": _promedio((max(1, int(d["versiones"])) for d in documentos), 2),
    }

    por_categoria = {c: resumen([f for f in filas if f["categoria"] == c]) for c in CATEGORIAS}

    por_mes = []
    for anio, mes in _meses_hacia_atras(hoy, MESES_DE_SERIE):
        del_mes = [f for f in filas if f["ingreso"] and (f["ingreso"].year, f["ingreso"].month) == (anio, mes)]
        sometidos = [f for f in del_mes if f["sometido"] and f["preparacion"] is not None]
        por_mes.append({"mes": f"{anio}-{mes:02d}", "etiqueta": f"{MESES_ES[mes - 1]} {anio}", "ingresados": len(del_mes),
                        "sometidos": len(sometidos), "preparacion": _promedio(f["preparacion"] for f in sometidos)})

    return {"resumen": total, "por_categoria": por_categoria, "por_mes": por_mes,
            "hay_datos": bool(filas), "generado": hoy.isoformat() if isinstance(hoy, date) else None}
