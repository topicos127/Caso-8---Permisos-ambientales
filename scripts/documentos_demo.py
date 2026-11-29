"""Documentos de demostracion con aspecto de un estudio de impacto ambiental real (PDF de varias paginas y shapefile).

Todo es ficticio y lo dice en cada pagina; pero tiene la estructura que reconoce quien trabaja con estos estudios:
linea base, plan de manejo, anexos legales, foro publico y cartografia. Se usa para cargar la demostracion
(scripts/demo_produccion.py) y para generar los archivos que se suben en vivo:

    python scripts/documentos_demo.py CARPETA_DE_SALIDA "Urbanización Brisas del Golfo" II

Sin dependencias externas salvo fpdf2, que ya usa la aplicacion.
"""
import hashlib
import io
import math
import os
import random
import struct
import sys
import zipfile
from datetime import date

AVISO = "DOCUMENTO DE DEMOSTRACIÓN · Ficticio, generado por Apto · No contiene información real"


def _l1(texto):
    return str(texto).encode("latin-1", "replace").decode("latin-1")


# ---------------------------------------------------------------------------------------------- perfiles por tipo de proyecto
PERFILES = {
    "urbano": dict(
        actividad="desarrollo urbanístico", obras="lotes, calles internas, redes de agua potable, alcantarillado sanitario y pluvial, y áreas verdes",
        ha=(6, 38), lluvia=2150, region="Pacífico",
        impactos=[("Remoción de la cobertura vegetal", "Construcción", "Moderado"), ("Movimiento de tierras y erosión", "Construcción", "Moderado"),
                  ("Generación de polvo y ruido", "Construcción", "Bajo"), ("Aumento de la escorrentía pluvial", "Operación", "Moderado"),
                  ("Generación de aguas residuales y desechos", "Operación", "Moderado"), ("Empleo local y dinamización económica", "Construcción", "Positivo")],
        medidas=[("Reforestación compensatoria con especies nativas en proporción 3:1", "Promotor", "Construcción"), ("Cunetas, sedimentadores y control de erosión", "Contratista", "Construcción"),
                 ("Riego de caminos y horario de trabajo de 7:00 a. m. a 5:00 p. m.", "Contratista", "Construcción"), ("Sistema de retención y drenaje pluvial", "Promotor", "Operación"),
                 ("Conexión a planta de tratamiento y plan de manejo de desechos", "Promotor", "Operación")]),
    "comercial": dict(
        actividad="obra comercial y de servicios", obras="edificaciones, estacionamientos, tanques y redes de servicios",
        ha=(1, 9), lluvia=2050, region="Pacífico",
        impactos=[("Generación de polvo y ruido", "Construcción", "Bajo"), ("Manejo de combustibles y aceites", "Operación", "Moderado"),
                  ("Aumento del tráfico vehicular", "Operación", "Moderado"), ("Impermeabilización del suelo", "Operación", "Bajo"),
                  ("Empleo local", "Operación", "Positivo")],
        medidas=[("Contención secundaria y kit antiderrames", "Operador", "Operación"), ("Trampas de grasa y separador de hidrocarburos", "Operador", "Operación"),
                 ("Señalización y plan de tráfico", "Promotor", "Construcción"), ("Áreas verdes y pavimento permeable en estacionamientos", "Promotor", "Operación")]),
    "costero": dict(
        actividad="infraestructura costera y turística", obras="muelle, rompeolas, dragado de mantenimiento, áreas de servicio y edificaciones de apoyo",
        ha=(3, 14), lluvia=3150, region="Caribe",
        impactos=[("Turbidez y alteración del fondo marino", "Construcción", "Moderado"), ("Afectación de arrecifes y praderas de pastos marinos", "Construcción", "Alto"),
                  ("Derrames de combustible y aguas de sentina", "Operación", "Moderado"), ("Ruido submarino y tráfico de embarcaciones", "Operación", "Bajo"),
                  ("Empleo local y turismo náutico", "Operación", "Positivo")],
        medidas=[("Cortinas de turbidez y dragado fuera de la época de desove", "Contratista", "Construcción"), ("Traslado de corales y monitoreo de arrecifes", "Promotor", "Construcción"),
                 ("Estación de recepción de aguas de sentina y desechos", "Operador", "Operación"), ("Límites de velocidad y rutas de navegación", "Operador", "Operación")]),
    "hidro": dict(
        actividad="generación hidroeléctrica", obras="azud o presa, toma de agua, tubería de presión, casa de máquinas y canal de descarga",
        ha=(12, 160), lluvia=3400, region="Pacífico",
        impactos=[("Alteración del régimen del río y caudal ecológico", "Operación", "Alto"), ("Pérdida de hábitat ribereño", "Construcción", "Moderado"),
                  ("Barrera a la migración de peces y camarones", "Operación", "Moderado"), ("Sedimentación aguas arriba", "Operación", "Moderado"),
                  ("Energía renovable para la red nacional", "Operación", "Positivo")],
        medidas=[("Caudal ecológico mínimo en el tramo de caudal reducido", "Promotor", "Operación"), ("Escalera de peces y monitoreo de ictiofauna", "Promotor", "Operación"),
                 ("Reforestación de la franja de protección del río", "Promotor", "Construcción"), ("Desarenador y plan de manejo de sedimentos", "Operador", "Operación")]),
    "energia": dict(
        actividad="infraestructura eléctrica", obras="estructuras, subestación o paneles, caminos de acceso y franja de servidumbre",
        ha=(8, 220), lluvia=1750, region="Pacífico",
        impactos=[("Limpieza de la franja de servidumbre", "Construcción", "Moderado"), ("Colisión de aves con estructuras o cables", "Operación", "Bajo"),
                  ("Campos electromagnéticos cerca de viviendas", "Operación", "Bajo"), ("Alteración del paisaje", "Operación", "Moderado"),
                  ("Energía limpia y empleo local", "Operación", "Positivo")],
        medidas=[("Poda selectiva y no uso de herbicidas en la servidumbre", "Contratista", "Construcción"), ("Dispositivos de visibilidad en cables y monitoreo de aves", "Operador", "Operación"),
                 ("Distancias de seguridad y señalización", "Operador", "Operación"), ("Reforestación y cortina vegetal", "Promotor", "Construcción")]),
    "agro": dict(
        actividad="proyecto agroindustrial", obras="infraestructura de producción, captación de agua, lagunas de tratamiento y caminos internos",
        ha=(4, 60), lluvia=1650, region="Pacífico",
        impactos=[("Consumo de agua", "Operación", "Moderado"), ("Efluentes con carga orgánica", "Operación", "Alto"), ("Olores", "Operación", "Moderado"),
                  ("Uso de agroquímicos", "Operación", "Moderado"), ("Empleo rural", "Operación", "Positivo")],
        medidas=[("Lagunas de estabilización y reúso del efluente tratado", "Operador", "Operación"), ("Barrera vegetal y manejo de olores", "Operador", "Operación"),
                 ("Plan de manejo integrado de plagas", "Operador", "Operación"), ("Medición de caudal captado y respeto del caudal ecológico", "Operador", "Operación")]),
    "agua": dict(
        actividad="saneamiento y tratamiento de aguas", obras="cámaras de rejas, reactores biológicos, sedimentadores, lechos de secado y emisario",
        ha=(1, 6), lluvia=2100, region="Pacífico",
        impactos=[("Olores en la etapa de operación", "Operación", "Moderado"), ("Manejo y disposición de lodos", "Operación", "Moderado"),
                  ("Mejora de la calidad del cuerpo receptor", "Operación", "Positivo"), ("Ruido de equipos", "Operación", "Bajo")],
        medidas=[("Cobertura de unidades y biofiltro de olores", "Operador", "Operación"), ("Deshidratación y disposición autorizada de lodos", "Operador", "Operación"),
                 ("Monitoreo trimestral del efluente y del cuerpo receptor", "Operador", "Operación")]),
}
PALABRAS = [("hidro", "hidro"), ("marina", "costero"), ("muelle", "costero"), ("transmisión", "energia"), ("subestación", "energia"), ("solar", "energia"),
            ("riego", "agro"), ("porcina", "agro"), ("granja", "agro"), ("procesadora", "agro"), ("tratamiento", "agua"),
            ("centro comercial", "comercial"), ("almacén", "comercial"), ("estación de servicio", "comercial")]
LUGARES = [("isla grande", ("Colón", "Portobelo", 9.60, -79.57)), ("boquete", ("Chiriquí", "Boquete", 8.78, -82.44)), ("chiriquí", ("Chiriquí", "David", 8.43, -82.43)),
           ("gorgona", ("Panamá Oeste", "Chame", 8.60, -79.90)), ("playa blanca", ("Coclé", "Antón", 8.40, -80.07)), ("coclé", ("Coclé", "Penonomé", 8.52, -80.36)),
           ("penonomé", ("Coclé", "Penonomé", 8.52, -80.36)), ("azuero", ("Los Santos", "Las Tablas", 7.77, -80.28)), ("santos", ("Los Santos", "Las Tablas", 7.77, -80.28)),
           ("llanos", ("Herrera", "Chitré", 7.96, -80.43)), ("esperanza", ("Veraguas", "Santiago", 8.10, -80.98)), ("colón", ("Colón", "Colón", 9.36, -79.90)),
           ("boca chica", ("Chiriquí", "San Lorenzo", 8.20, -82.21)), ("río chico", ("Panamá Oeste", "Capira", 8.75, -79.88)), ("honda", ("Veraguas", "Santa Fe", 8.51, -81.07)),
           ("brisas del golfo", ("Panamá", "San Miguelito", 9.07, -79.45)), ("la ribera", ("Panamá Oeste", "La Chorrera", 8.88, -79.78))]
FLORA = [("Guácimo", "Guazuma ulmifolia"), ("Espavé", "Anacardium excelsum"), ("Corotú", "Enterolobium cyclocarpum"), ("Roble", "Tabebuia rosea"),
         ("Cedro espino", "Pachira quinata"), ("Higuerón", "Ficus insipida"), ("Jobo", "Spondias mombin"), ("Balso", "Ochroma pyramidale")]
FAUNA = [("Iguana verde", "Iguana iguana", "Preocupación menor"), ("Perezoso de dos dedos", "Choloepus hoffmanni", "Preocupación menor"),
         ("Mono aullador", "Alouatta palliata", "Vulnerable (CITES I)"), ("Garza blanca", "Ardea alba", "Preocupación menor"),
         ("Tordo", "Quiscalus mexicanus", "Preocupación menor"), ("Zorra común", "Didelphis marsupialis", "Preocupación menor"),
         ("Boa", "Boa constrictor", "CITES II"), ("Sapo común", "Rhinella marina", "Preocupación menor")]
NOMBRES = ["Ana Batista", "Carlos Domínguez", "Marisol Quintero", "José Pinzón", "Lourdes Araúz", "Rogelio Castillo", "Edith Samaniego", "Víctor Tuñón",
           "Dalys Mendoza", "Ricardo Vergara", "Yaritza Ábrego", "Omar Espinosa", "Nelly Caballero", "Aníbal Rodríguez"]


def perfil(proyecto):
    p = proyecto.lower()
    for palabra, clave in PALABRAS:
        if palabra in p:
            return PERFILES[clave]
    return PERFILES["urbano"]


def lugar(proyecto):
    p = proyecto.lower()
    for palabra, v in LUGARES:
        if palabra in p:
            return v
    return ("Panamá", "Panamá", 9.00, -79.52)


def _rng(*partes):
    return random.Random(int(hashlib.sha1("|".join(map(str, partes)).encode("utf-8"), usedforsecurity=False).hexdigest()[:12], 16))


# ---------------------------------------------------------------------------------------------- PDF
def _clase_pdf():
    from fpdf import FPDF

    class Doc(FPDF):
        titulo_corto = ""
        pie_codigo = ""

        def header(self):
            if self.page_no() == 1:
                return
            self.set_font("Helvetica", "I", 8)
            self.set_text_color(110, 120, 115)
            self.cell(0, 6, _l1(self.titulo_corto), align="L", new_x="LMARGIN", new_y="NEXT")
            self.set_draw_color(23, 128, 90)
            self.line(self.l_margin, self.get_y(), self.w - self.r_margin, self.get_y())
            self.ln(4)
            self.set_text_color(0, 0, 0)

        def footer(self):
            self.set_y(-14)
            self.set_font("Helvetica", "I", 7.5)
            self.set_text_color(130, 90, 90)
            self.cell(0, 5, _l1(AVISO), align="C", new_x="LMARGIN", new_y="NEXT")
            self.set_text_color(110, 120, 115)
            self.cell(0, 4, _l1(f"{self.pie_codigo}  ·  Página {self.page_no()}"), align="C")

    return Doc


class _Escritor:
    def __init__(self, pdf):
        self.pdf = pdf

    def h1(self, texto):
        self.pdf.ln(2)
        self.pdf.set_font("Helvetica", "B", 14)
        self.pdf.set_text_color(15, 61, 46)
        self.pdf.multi_cell(0, 8, _l1(texto), new_x="LMARGIN", new_y="NEXT")
        self.pdf.set_draw_color(181, 224, 90)
        self.pdf.set_line_width(0.6)
        self.pdf.line(self.pdf.l_margin, self.pdf.get_y(), self.pdf.l_margin + 40, self.pdf.get_y())
        self.pdf.ln(3)
        self.pdf.set_text_color(0, 0, 0)

    def h2(self, texto):
        self.pdf.ln(1)
        self.pdf.set_font("Helvetica", "B", 11)
        self.pdf.set_text_color(23, 128, 90)
        self.pdf.multi_cell(0, 6, _l1(texto), new_x="LMARGIN", new_y="NEXT")
        self.pdf.set_text_color(0, 0, 0)

    def p(self, texto):
        self.pdf.set_font("Helvetica", "", 10)
        self.pdf.multi_cell(0, 5.2, _l1(texto), align="J", new_x="LMARGIN", new_y="NEXT")
        self.pdf.ln(2)

    def lista(self, items):
        self.pdf.set_font("Helvetica", "", 10)
        for t in items:
            self.pdf.set_x(self.pdf.l_margin + 4)
            self.pdf.multi_cell(0, 5.2, _l1("- " + t), align="L", new_x="LMARGIN", new_y="NEXT")
        self.pdf.ln(2)

    def tabla(self, cabecera, filas, anchos):
        pdf = self.pdf
        pdf.set_draw_color(190, 200, 194)
        pdf.set_line_width(0.2)
        pdf.set_font("Helvetica", "B", 8.5)
        pdf.set_fill_color(15, 61, 46)
        pdf.set_text_color(255, 255, 255)
        for t, a in zip(cabecera, anchos):
            pdf.cell(a, 6.5, _l1(t), border=1, fill=True)
        pdf.ln()
        pdf.set_text_color(0, 0, 0)
        pdf.set_font("Helvetica", "", 8.5)
        for n, f in enumerate(filas):
            pdf.set_fill_color(243, 246, 241) if n % 2 else pdf.set_fill_color(255, 255, 255)
            altura = 6.0
            lineas = max(len(pdf.multi_cell(a, 4.6, _l1(str(t)), dry_run=True, output="LINES")) for t, a in zip(f, anchos))
            altura = max(6.0, lineas * 4.6 + 1.4)
            if pdf.get_y() + altura > pdf.h - 22:
                pdf.add_page()
            x0, y0 = pdf.get_x(), pdf.get_y()
            for t, a in zip(f, anchos):
                pdf.set_xy(x0, y0)
                pdf.multi_cell(a, 4.6, _l1(str(t)), border=0, align="L", fill=True, max_line_height=4.6)
                x0 += a
            x0 = pdf.l_margin
            pdf.set_xy(x0, y0)
            for a in anchos:
                pdf.rect(x0, y0, a, altura)
                x0 += a
            pdf.set_xy(pdf.l_margin, y0 + altura)
        pdf.ln(3)


def _portada(pdf, titulo, proyecto, categoria, empresa, cliente, codigo, version, lugar_, fecha):
    pdf.add_page()
    pdf.set_fill_color(15, 61, 46)
    pdf.rect(0, 0, 210, 62, "F")
    pdf.set_xy(15, 14)
    pdf.set_font("Helvetica", "B", 9)
    pdf.set_text_color(181, 224, 90)
    pdf.cell(0, 6, _l1("ESTUDIO DE IMPACTO AMBIENTAL · CATEGORÍA " + categoria), new_x="LMARGIN", new_y="NEXT")
    pdf.set_x(15)
    pdf.set_font("Helvetica", "B", 20)
    pdf.set_text_color(255, 255, 255)
    pdf.multi_cell(180, 9, _l1(titulo), new_x="LMARGIN", new_y="NEXT")
    pdf.set_x(15)
    pdf.set_font("Helvetica", "", 11)
    pdf.set_text_color(212, 236, 166)
    pdf.cell(0, 7, _l1(proyecto))
    pdf.set_text_color(0, 0, 0)
    pdf.set_xy(15, 78)
    pdf.set_font("Helvetica", "", 11)
    filas = [("Proyecto", proyecto), ("Promotor", cliente or "—"), ("Consultora responsable", empresa), ("Ubicación", f"{lugar_[1]}, provincia de {lugar_[0]}, República de Panamá"),
             ("Expediente en Apto", codigo), ("Versión del documento", str(version)), ("Fecha", fecha)]
    for k, v in filas:
        pdf.set_x(15)
        pdf.set_font("Helvetica", "B", 10)
        pdf.cell(55, 8, _l1(k))
        pdf.set_font("Helvetica", "", 10)
        pdf.multi_cell(125, 8, _l1(v), new_x="LMARGIN", new_y="NEXT")
    pdf.set_xy(15, 160)
    pdf.set_font("Helvetica", "I", 9)
    pdf.set_text_color(120, 70, 70)
    pdf.multi_cell(180, 5, _l1("Este documento es ficticio. Se generó automáticamente para mostrar cómo Apto guarda, versiona y entrega los documentos "
                               "de un estudio de impacto ambiental. Los nombres, cifras, especies y referencias son ilustrativos."), align="J")
    pdf.set_text_color(0, 0, 0)


def pdf_realista(empresa, proyecto, codigo, carpeta, version, categoria="II", cliente=""):
    """PDF de varias paginas segun la carpeta del expediente. Distinto en cada proyecto, carpeta y version."""
    Doc = _clase_pdf()
    pdf = Doc(format="A4")
    pdf.set_auto_page_break(True, margin=20)
    pdf.set_margins(18, 16, 18)
    pdf.titulo_corto = f"{carpeta} · {proyecto}"
    pdf.pie_codigo = f"{codigo} · versión {version}"
    pdf.set_title(_l1(f"{carpeta} - {proyecto}"))
    pdf.set_author(_l1(empresa))
    r = _rng(proyecto, carpeta, version)
    pf, lg = perfil(proyecto), lugar(proyecto)
    ha = round(pf["ha"][0] + r.random() * (pf["ha"][1] - pf["ha"][0]), 1)
    fecha = date(2026, 11, 1 + (version * 3 + len(proyecto)) % 27).strftime("%d/%m/%Y")
    w = _Escritor(pdf)
    titulos = {"Línea Base": "Línea base ambiental", "Plan de Manejo": "Plan de manejo ambiental", "Anexos Legales": "Anexos legales",
               "Evidencia Foro Público": "Evidencia del foro público"}
    _portada(pdf, titulos.get(carpeta, carpeta), proyecto, categoria, empresa, cliente, codigo, version, lg, fecha)

    if carpeta == "Línea Base":
        pdf.add_page()
        w.h1("1. Resumen ejecutivo")
        w.p(f"El proyecto «{proyecto}» consiste en un(a) {pf['actividad']} sobre una superficie aproximada de {ha} hectáreas en {lg[1]}, provincia de {lg[0]}. "
            f"Contempla {pf['obras']}. Este documento presenta la línea base ambiental del área de influencia: el estado del medio físico, biológico y "
            f"socioeconómico antes de intervenir, que sirve de referencia para evaluar los impactos y para vigilar el cumplimiento del plan de manejo.")
        w.p("La evaluación se preparó conforme a la Ley 41 de 1998 (General de Ambiente) y al reglamento del proceso de evaluación de impacto ambiental, "
            f"y corresponde a un estudio de categoría {categoria}. La información proviene de visitas de campo, de mediciones puntuales y de fuentes oficiales.")
        w.h1("2. Descripción del proyecto")
        w.tabla(["Concepto", "Descripción"], [
            ("Actividad", pf["actividad"].capitalize()), ("Superficie", f"{ha} ha"), ("Ubicación", f"{lg[1]}, {lg[0]} (coordenadas {lg[2]:.4f}, {lg[3]:.4f})"),
            ("Obras principales", pf["obras"]), ("Duración de la construcción", f"{r.randint(8, 30)} meses"), ("Vida útil estimada", f"{r.choice([25, 30, 40, 50])} años"),
            ("Empleos en construcción", f"{r.randint(40, 420)} directos"), ("Inversión estimada", f"B/. {r.randint(8, 95) * 100000:,}")], [50, 124])
        w.h1("3. Área de influencia")
        w.p(f"El área de influencia directa abarca el polígono del proyecto y una franja de {r.choice([50, 100, 200])} metros alrededor; el área de influencia indirecta "
            f"incluye las comunidades y cuerpos de agua que reciben efectos secundarios, hasta {r.choice([1, 2, 3])} km desde el centro del proyecto.")
        w.h1("4. Línea base física")
        w.h2("4.1 Clima")
        w.p(f"La zona presenta clima tropical de la vertiente del {pf['region']}, con una temporada seca de diciembre a abril y una lluviosa de mayo a noviembre. "
            f"La precipitación media anual es de unos {pf['lluvia'] + r.randint(-120, 120):,} mm y la temperatura media, de {26 + r.random() * 2:.1f} °C.")
        w.h2("4.2 Suelos, geología e hidrología")
        w.p(f"Los suelos son de textura {r.choice(['franco-arcillosa', 'arcillosa', 'franco-arenosa'])}, con pendientes del {r.randint(2, 18)} % y drenaje "
            f"{r.choice(['moderado', 'lento', 'bueno'])}. El área pertenece a la cuenca del río {r.choice(['Juan Díaz', 'Chico', 'Caimito', 'Santa María', 'La Villa', 'Chagres', 'Escárrea'])}; "
            f"se identificó {r.choice(['una quebrada intermitente', 'dos quebradas permanentes', 'un cauce natural'])} dentro del polígono.")
        w.h2("4.3 Calidad del aire y ruido")
        w.tabla(["Parámetro", "Punto 1", "Punto 2", "Punto 3", "Referencia"], [
            ("PM10 (µg/m3, 24 h)", f"{r.randint(18, 40)}", f"{r.randint(18, 40)}", f"{r.randint(18, 40)}", "50"),
            ("Ruido diurno (dB)", f"{r.randint(42, 58)}", f"{r.randint(42, 58)}", f"{r.randint(42, 58)}", "60"),
            ("Ruido nocturno (dB)", f"{r.randint(36, 48)}", f"{r.randint(36, 48)}", f"{r.randint(36, 48)}", "50")], [50, 28, 28, 28, 40])
        w.p("Las mediciones se hicieron en tres puntos representativos del área; todos los valores quedaron por debajo de las referencias. Los resultados de laboratorio se adjuntan en los anexos.")
        w.h1("5. Línea base biológica")
        w.p(f"Se hicieron {r.randint(4, 9)} transectos de observación. La cobertura actual es {r.choice(['rastrojo y pastizal con árboles dispersos', 'bosque secundario joven', 'potrero con remanentes de bosque de galería'])}. "
            "No se registraron especies endémicas de distribución restringida dentro del polígono.")
        flora = r.sample(FLORA, 5)
        w.tabla(["Nombre común", "Nombre científico", "Abundancia", "Estado"], [(a, b, r.choice(["Común", "Frecuente", "Escasa"]), "Nativa") for a, b in flora], [42, 62, 35, 35])
        fauna = r.sample(FAUNA, 5)
        w.tabla(["Fauna", "Nombre científico", "Estado de conservación"], [(a, b, c) for a, b, c in fauna], [50, 55, 69])
        w.h1("6. Línea base socioeconómica")
        w.p(f"Se encuestaron {r.randint(80, 240)} hogares de las comunidades cercanas. La actividad principal es {r.choice(['el comercio y los servicios', 'la agricultura y la ganadería', 'el empleo en la ciudad y el comercio informal'])}; "
            f"el {r.randint(70, 96)} % de las viviendas tiene acceso a agua potable y el {r.randint(55, 94)} % a energía eléctrica continua. "
            f"El {r.randint(62, 91)} % de las personas consultadas manifestó que apoya el proyecto si se cumplen las medidas de manejo.")
        w.h1("7. Conclusiones")
        w.lista(["El área no presenta condiciones ambientales críticas ni especies de distribución restringida dentro del polígono.", "Los impactos esperados son manejables con las medidas del plan de manejo.",
                 "Se recomienda mantener el monitoreo de agua, ruido y cobertura vegetal durante toda la construcción."])
    elif carpeta == "Plan de Manejo":
        pdf.add_page()
        w.h1("1. Objetivo y alcance")
        w.p(f"El plan de manejo ambiental de «{proyecto}» reúne las medidas para prevenir, mitigar, controlar y compensar los impactos identificados en las etapas de construcción y operación, "
            "con sus responsables, su momento de ejecución, su costo y los indicadores con que se vigilará su cumplimiento.")
        w.h1("2. Matriz de impactos")
        w.tabla(["Impacto", "Etapa", "Significancia"], pf["impactos"], [100, 37, 37])
        w.h1("3. Medidas de manejo")
        w.tabla(["Medida", "Responsable", "Momento"], pf["medidas"], [112, 31, 31])
        w.h1("4. Plan de monitoreo")
        w.tabla(["Parámetro", "Frecuencia", "Indicador de cumplimiento"], [
            ("Calidad del agua superficial", "Trimestral", "Parámetros dentro de la norma"), ("Ruido y calidad del aire", "Mensual en construcción", "Valores bajo la referencia"),
            ("Cobertura vegetal y reforestación", "Semestral", f"Supervivencia mayor al {r.randint(80, 90)} %"), ("Manejo de desechos", "Mensual", "Cero acumulaciones fuera de sitios autorizados"),
            ("Quejas de la comunidad", "Continuo", "Respuesta en menos de 15 días")], [64, 44, 66])
        w.h1("5. Plan de contingencias")
        w.p("Se definen procedimientos para derrames, incendios, accidentes laborales y eventos de lluvia extrema. Cada frente de trabajo tendrá un responsable de emergencias, "
            "un directorio de contactos (Sistema Nacional de Protección Civil, Cuerpo de Bomberos y la autoridad ambiental regional) y un kit de respuesta.")
        w.h1("6. Cronograma y presupuesto")
        base = r.randint(6, 40) * 1000
        w.tabla(["Componente", "Costo anual (B/.)", "Cronograma"], [
            ("Control de erosión y sedimentos", f"{base:,}", "Meses 1 a 12"), ("Reforestación y áreas verdes", f"{int(base * 1.6):,}", "Meses 3 a 18"),
            ("Monitoreo ambiental", f"{int(base * 0.7):,}", "Todo el proyecto"), ("Manejo de desechos", f"{int(base * 0.5):,}", "Todo el proyecto"),
            ("Capacitación y comunicación", f"{int(base * 0.25):,}", "Meses 1 a 6"), ("Total estimado", f"{int(base * 4.05):,}", "")], [76, 48, 50])
        w.p("El cumplimiento se reportará a la autoridad ambiental con informes de seguimiento semestrales firmados por la consultora responsable.")
    elif carpeta == "Anexos Legales":
        pdf.add_page()
        w.h1("Índice de anexos")
        w.tabla(["Anexo", "Documento", "Estado"], [
            ("1", "Declaración jurada del promotor", "Incluida"), ("2", "Certificación del Registro Público de la finca", "Incluida"), ("3", "Certificación de uso de suelo", "Incluida"),
            ("4", "Paz y salvo del promotor", "Incluido"), ("5", "Copia del aviso de consulta ciudadana", "Incluida"), ("6", "Resultados de laboratorio (agua, aire y ruido)", "Incluidos")], [20, 114, 40])
        w.h1("Anexo 1. Declaración jurada")
        w.p(f"Yo, representante legal de {cliente or 'el promotor'}, declaro bajo juramento que la información presentada en el estudio de impacto ambiental del proyecto «{proyecto}» es veraz, "
            "que la actividad propuesta se ajusta a la normativa ambiental vigente y que el promotor asume las medidas del plan de manejo aprobado. "
            f"Dada en la ciudad de Panamá, el {fecha}.")
        w.h1("Anexo 2. Registro Público")
        w.p(f"Finca N.º {r.randint(10000, 99999)}, inscrita en el Registro Público, sección de propiedad, provincia de {lg[0]}. Superficie: {ha} ha. "
            "Titular: el promotor. Sin gravámenes que impidan la actividad propuesta (documento ilustrativo).")
        w.h1("Anexo 3. Uso de suelo")
        w.p("La zona de ubicación del proyecto está clasificada como compatible con la actividad propuesta según el esquema de ordenamiento territorial vigente. "
            f"Certificación N.º {r.randint(100, 999)}-2026 (documento ilustrativo).")
        w.h1("Anexo 4. Paz y salvo y Anexo 5. Aviso de consulta")
        w.p("El promotor se encuentra a paz y salvo con las obligaciones ambientales y municipales. El aviso de consulta ciudadana se publicó en un diario de circulación nacional y se fijó "
            "en la alcaldía y en los lugares de mayor concurrencia de la comunidad, con diez días de anticipación.")
    elif carpeta == "Evidencia Foro Público":
        pdf.add_page()
        w.h1("Acta del foro público")
        w.p(f"El {fecha}, a las 6:00 p. m., se realizó el foro público del proyecto «{proyecto}» en la sede comunal de {lg[1]}, con la presencia de representantes del promotor, "
            f"de la consultora {empresa} y de {r.randint(24, 80)} personas de la comunidad.")
        w.h2("Temas presentados")
        w.lista(["Descripción del proyecto y cronograma.", "Principales impactos y medidas de manejo.", "Empleos locales y mecanismo de atención de quejas."])
        w.h2("Preguntas y respuestas")
        w.tabla(["Pregunta de la comunidad", "Respuesta del equipo"], [
            ("¿Habrá afectación al agua de la quebrada?", "Se mantendrá una franja de protección y se monitorea la calidad del agua cada trimestre."),
            ("¿Se contratará gente de la comunidad?", f"Sí: al menos el {r.randint(35, 60)} % de la mano de obra no especializada será local."),
            ("¿Cuánto durará el ruido de la construcción?", "El horario será de 7:00 a. m. a 5:00 p. m. y se medirá el ruido mensualmente.")], [80, 94])
        w.h2("Listado de asistentes (muestra)")
        w.tabla(["N.º", "Nombre", "Comunidad", "Firma"], [(str(i + 1), n, lg[1], "firmado") for i, n in enumerate(r.sample(NOMBRES, 8))], [14, 70, 50, 40])
    else:
        w.h1(carpeta)
        w.p(f"Documento complementario del proyecto «{proyecto}», preparado por {empresa}. Versión {version}.")
    return bytes(pdf.output())


def con_javascript(pdf_bytes):
    """Agrega al PDF una accion de JavaScript (actualizacion incremental): la revision de Apto debe rechazarlo."""
    import re
    final = re.findall(rb"startxref\s+(\d+)", pdf_bytes)[-1]
    raiz = int(re.search(rb"/Root\s+(\d+)\s+0\s+R", pdf_bytes).group(1))
    tam = int(re.search(rb"/Size\s+(\d+)", pdf_bytes).group(1))
    cat = re.search(rb"%d 0 obj\s*<<(.*?)>>\s*endobj" % raiz, pdf_bytes, re.S).group(1)
    nuevo_js, nuevo_cat = tam, raiz
    cuerpo = bytearray()
    base = len(pdf_bytes)
    o_js = base + len(cuerpo)
    cuerpo += b"\n%d 0 obj\n<< /S /JavaScript /JS (app.alert\\('Documento con contenido activo'\\);) >>\nendobj\n" % nuevo_js
    o_cat = base + len(cuerpo)
    cuerpo += b"%d 0 obj\n<<%s /OpenAction %d 0 R >>\nendobj\n" % (nuevo_cat, cat, nuevo_js)
    x = base + len(cuerpo)
    cuerpo += b"xref\n%d 1\n%010d 00000 n \n%d 1\n%010d 00000 n \n" % (nuevo_cat, o_cat, nuevo_js, o_js)
    cuerpo += b"trailer\n<< /Size %d /Root %d 0 R /Prev %d >>\nstartxref\n%d\n%%%%EOF\n" % (tam + 1, raiz, int(final), x)
    return pdf_bytes + bytes(cuerpo)


# ---------------------------------------------------------------------------------------------- shapefile
def _poligono(proyecto, ha):
    lg = lugar(proyecto)
    r = _rng(proyecto, "poligono")
    lat0, lon0 = lg[2] + (r.random() - 0.5) * 0.02, lg[3] + (r.random() - 0.5) * 0.02
    lado = math.sqrt(ha * 10000)  # metros
    n = 8
    pts = []
    for i in range(n):
        ang = 2 * math.pi * i / n
        rad = lado / 2 * (0.78 + 0.34 * r.random())
        pts.append((lon0 + rad * math.cos(ang) / (111320 * math.cos(math.radians(lat0))), lat0 + rad * math.sin(ang) / 110574))
    pts = pts[::-1]  # sentido horario, como pide el formato
    pts.append(pts[0])
    area = 0.0
    for (x1, y1), (x2, y2) in zip(pts, pts[1:]):
        area += (x1 * math.cos(math.radians(lat0)) * 111320) * (y2 * 110574) - (x2 * math.cos(math.radians(lat0)) * 111320) * (y1 * 110574)
    return pts, abs(area) / 2 / 10000


def shapefile(proyecto, codigo="", categoria="II", ha=None):
    """(shp, shx, dbf, prj): un poligono real del area del proyecto, en WGS 84."""
    ha = ha or round(perfil(proyecto)["ha"][0] + _rng(proyecto, "ha").random() * (perfil(proyecto)["ha"][1] - perfil(proyecto)["ha"][0]), 1)
    pts, area_ha = _poligono(proyecto, ha)
    xs, ys = [p[0] for p in pts], [p[1] for p in pts]
    caja = (min(xs), min(ys), max(xs), max(ys))
    contenido = struct.pack("<i4dii", 5, *caja, 1, len(pts)) + struct.pack("<i", 0) + b"".join(struct.pack("<2d", x, y) for x, y in pts)
    reg_len = len(contenido) // 2
    cab_shp = lambda largo: (struct.pack(">7i", 9994, 0, 0, 0, 0, 0, largo // 2) + struct.pack("<2i", 1000, 5) + struct.pack("<8d", *caja, 0, 0, 0, 0))
    shp = cab_shp(100 + 8 + len(contenido)) + struct.pack(">2i", 1, reg_len) + contenido
    shx = cab_shp(100 + 8) + struct.pack(">2i", 50, reg_len)
    campos = [("NOMBRE", "C", 40, 0), ("CODIGO", "C", 20, 0), ("CATEGORIA", "C", 3, 0), ("AREA_HA", "N", 10, 2)]
    largo_reg = 1 + sum(c[2] for c in campos)
    dbf = struct.pack("<BBBBIHH20x", 3, 126, 11, 29, 1, 32 + 32 * len(campos) + 1, largo_reg)
    for nombre, tipo, ancho, dec in campos:
        dbf += nombre.encode("ascii").ljust(11, b"\x00") + tipo.encode("ascii") + b"\x00" * 4 + struct.pack("BB", ancho, dec) + b"\x00" * 14
    dbf += b"\x0d" + b" " + _l1(proyecto)[:40].ljust(40).encode("latin-1") + _l1(codigo)[:20].ljust(20).encode("latin-1") + _l1(categoria)[:3].ljust(3).encode("latin-1")
    dbf += f"{area_ha:10.2f}".encode("ascii") + b"\x1a"
    prj = ('GEOGCS["GCS_WGS_1984",DATUM["D_WGS_1984",SPHEROID["WGS_1984",6378137.0,298.257223563]],PRIMEM["Greenwich",0.0],'
           'UNIT["Degree",0.0174532925199433]]').encode("ascii")
    return shp, shx, dbf, prj


def zip_cartografia_real(proyecto, codigo="", categoria="II", version=1, completo=True):
    """ZIP con el shapefile del area del proyecto (.shp, .shx, .dbf y .prj). Con completo=False solo trae el .shp."""
    shp, shx, dbf, prj = shapefile(proyecto, codigo, categoria)
    base = "area_proyecto"
    salida = io.BytesIO()
    with zipfile.ZipFile(salida, "w", zipfile.ZIP_DEFLATED) as z:
        z.writestr(f"{base}.shp", shp)
        if completo:
            z.writestr(f"{base}.shx", shx)
            z.writestr(f"{base}.dbf", dbf)
            z.writestr(f"{base}.prj", prj)
            z.writestr("LEEME.txt", _l1(f"Cartografía ficticia de «{proyecto}» (versión {version}).\nPolígono del área del proyecto en WGS 84 (EPSG:4326). "
                                         "Se abre con QGIS o ArcGIS.\n").encode("latin-1"))
    return salida.getvalue()


# ---------------------------------------------------------------------------------------------- archivos para la demostracion en vivo
def generar_archivos_demo(carpeta, proyecto="Urbanización Brisas del Golfo", categoria="II", empresa="Consultora Ambiental Istmo", cliente="Inmobiliaria Costa Verde S.A.",
                          codigo="SP-A8-2026-000"):
    os.makedirs(carpeta, exist_ok=True)
    escribe = lambda nombre, datos: open(os.path.join(carpeta, nombre), "wb").write(datos)
    escribe("1_cartografia_INCOMPLETA_se_rechaza.zip", zip_cartografia_real(proyecto, codigo, categoria, completo=False))
    escribe("2_cartografia_COMPLETA_se_acepta.zip", zip_cartografia_real(proyecto, codigo, categoria))
    escribe("3_informe_con_JavaScript_se_rechaza.pdf", con_javascript(pdf_realista(empresa, proyecto, codigo, "Línea Base", 3, categoria, cliente)))
    escribe("4_plan_de_manejo_version_nueva.pdf", pdf_realista(empresa, proyecto, codigo, "Plan de Manejo", 3, categoria, cliente))
    return sorted(os.listdir(carpeta))


if __name__ == "__main__":
    destino = sys.argv[1] if len(sys.argv) > 1 else "archivos_demo"
    proy = sys.argv[2] if len(sys.argv) > 2 else "Urbanización Brisas del Golfo"
    cat = sys.argv[3] if len(sys.argv) > 3 else "II"
    for f in generar_archivos_demo(destino, proy, cat):
        print(os.path.join(destino, f))
