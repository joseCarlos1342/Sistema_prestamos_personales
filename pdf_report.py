"""
Módulo para generación de informes ejecutivos en PDF
Diseño profesional moderno con métricas clave del negocio
"""

from io import BytesIO
from datetime import datetime
from typing import Dict, Any, List, Tuple

from reportlab.lib.pagesizes import A4
from reportlab.lib.styles import getSampleStyleSheet, ParagraphStyle
from reportlab.lib.units import cm, mm
from reportlab.lib import colors
from reportlab.lib.enums import TA_CENTER, TA_LEFT, TA_RIGHT
from reportlab.platypus import (
    SimpleDocTemplate, Paragraph, Spacer, Table, TableStyle,
    PageBreak, KeepTogether, Image, Frame, PageTemplate
)
from reportlab.graphics.shapes import Drawing, Rect, String
from reportlab.graphics.charts.barcharts import VerticalBarChart
from reportlab.graphics.charts.linecharts import HorizontalLineChart
from reportlab.graphics.widgets.markers import makeMarker

# =============================================================================
# PALETA DE COLORES MODERNA Y PROFESIONAL
# =============================================================================

# Colores primarios
COLOR_PRIMARY = colors.HexColor('#2563eb')      # Azul vibrante
COLOR_PRIMARY_LIGHT = colors.HexColor('#60a5fa')
COLOR_PRIMARY_DARK = colors.HexColor('#1e40af')

# Colores de acento
COLOR_SUCCESS = colors.HexColor('#10b981')      # Verde moderno
COLOR_WARNING = colors.HexColor('#f59e0b')      # Naranja
COLOR_DANGER = colors.HexColor('#ef4444')       # Rojo
COLOR_INFO = colors.HexColor('#06b6d4')         # Cyan

# Colores neutros
COLOR_DARK = colors.HexColor('#1f2937')         # Gris oscuro
COLOR_MEDIUM = colors.HexColor('#6b7280')       # Gris medio
COLOR_LIGHT = colors.HexColor('#f3f4f6')        # Gris muy claro
COLOR_WHITE = colors.HexColor('#ffffff')

# Gradientes (simulados con transparencias)
COLOR_BG_GRADIENT_START = colors.HexColor('#f9fafb')
COLOR_BG_GRADIENT_END = colors.HexColor('#f3f4f6')

# =============================================================================
# ESTILOS PERSONALIZADOS MODERNOS
# =============================================================================

def crear_estilos():
    """Crea estilos personalizados modernos."""
    styles = getSampleStyleSheet()
    
    # Título principal - más grande y bold
    styles.add(ParagraphStyle(
        name='TituloPrincipal',
        parent=styles['Heading1'],
        fontSize=32,
        textColor=COLOR_WHITE,
        spaceAfter=5*mm,
        alignment=TA_CENTER,
        fontName='Helvetica-Bold',
        leading=38
    ))
    
    # Subtítulo elegante
    styles.add(ParagraphStyle(
        name='Subtitulo',
        parent=styles['Normal'],
        fontSize=12,
        textColor=COLOR_PRIMARY_LIGHT,
        spaceAfter=8*mm,
        alignment=TA_CENTER,
        fontName='Helvetica'
    ))
    
    # Encabezado de sección con icono
    styles.add(ParagraphStyle(
        name='EncabezadoSeccion',
        parent=styles['Heading2'],
        fontSize=16,
        textColor=COLOR_DARK,
        spaceAfter=6*mm,
        spaceBefore=4*mm,
        fontName='Helvetica-Bold',
        borderPadding=2*mm,
        leftIndent=0
    ))
    
    # KPI Título pequeño
    styles.add(ParagraphStyle(
        name='KPITitulo',
        fontSize=8,
        textColor=COLOR_MEDIUM,
        fontName='Helvetica',
        alignment=TA_CENTER,
        leading=10
    ))
    
    # KPI Valor grande
    styles.add(ParagraphStyle(
        name='KPIValor',
        fontSize=20,
        textColor=COLOR_PRIMARY,
        fontName='Helvetica-Bold',
        alignment=TA_CENTER,
        leading=24
    ))
    
    return styles


# =============================================================================
# COMPONENTES VISUALES MODERNOS
# =============================================================================

def crear_portada_moderna(styles) -> List:
    """Genera portada moderna con banner de color."""
    story = []
    
    # Banner superior con color
    banner_data = [['']]
    banner = Table(banner_data, colWidths=[17*cm], rowHeights=[3*cm])
    banner.setStyle(TableStyle([
        ('BACKGROUND', (0, 0), (-1, -1), COLOR_PRIMARY),
        ('VALIGN', (0, 0), (-1, -1), 'MIDDLE'),
    ]))
    story.append(banner)
    
    # Espacio
    story.append(Spacer(1, -3*cm))
    
    # Contenido del banner
    story.append(Spacer(1, 1.2*cm))
    story.append(Paragraph("INFORME EJECUTIVO", styles['TituloPrincipal']))
    story.append(Paragraph("DE NEGOCIOS", styles['TituloPrincipal']))
    story.append(Spacer(1, 0.5*cm))
    story.append(Paragraph("Sistema de Gestión de Préstamos", styles['Subtitulo']))
    story.append(Spacer(1, 1*cm))
    
    # Línea decorativa
    linea_data = [['']]
    linea = Table(linea_data, colWidths=[8*cm], rowHeights=[0.3*cm])
    linea.setStyle(TableStyle([
        ('BACKGROUND', (0, 0), (-1, -1), COLOR_PRIMARY_LIGHT),
        ('ALIGN', (0, 0), (-1, -1), 'CENTER'),
    ]))
    
    # Centrar la línea
    linea_wrapper = Table([[linea]], colWidths=[17*cm])
    linea_wrapper.setStyle(TableStyle([
        ('ALIGN', (0, 0), (-1, -1), 'CENTER'),
        ('VALIGN', (0, 0), (-1, -1), 'MIDDLE'),
    ]))
    story.append(linea_wrapper)
    
    # Espacio grande
    story.append(Spacer(1, 6*cm))
    
    # Información de generación
    fecha_actual = datetime.now().strftime("%d de %B de %Y")
    hora_actual = datetime.now().strftime("%H:%M")
    
    info_style = ParagraphStyle(
        name='InfoPortada',
        fontSize=10,
        textColor=COLOR_MEDIUM,
        alignment=TA_CENTER,
        fontName='Helvetica'
    )
    
    story.append(Paragraph(f"<b>Generado el:</b> {fecha_actual}", info_style))
    story.append(Spacer(1, 0.3*cm))
    story.append(Paragraph(f"<b>Hora:</b> {hora_actual}", info_style))
    
    # Box informativo en la parte inferior
    story.append(Spacer(1, 4*cm))
    
    box_data = [
        [Paragraph("<b>DOCUMENTO CONFIDENCIAL</b>", info_style)],
        [Paragraph("Este informe contiene información financiera reservada", info_style)]
    ]
    box = Table(box_data, colWidths=[15*cm])
    box.setStyle(TableStyle([
        ('BACKGROUND', (0, 0), (-1, -1), COLOR_LIGHT),
        ('BOX', (0, 0), (-1, -1), 1, COLOR_PRIMARY),
        ('TOPPADDING', (0, 0), (-1, -1), 8*mm),
        ('BOTTOMPADDING', (0, 0), (-1, -1), 8*mm),
        ('ALIGN', (0, 0), (-1, -1), 'CENTER'),
    ]))
    
    # Centrar el box
    box_wrapper = Table([[box]], colWidths=[17*cm])
    box_wrapper.setStyle(TableStyle([
        ('ALIGN', (0, 0), (-1, -1), 'CENTER'),
    ]))
    story.append(box_wrapper)
    
    story.append(PageBreak())
    return story


def crear_kpi_card_moderna(titulo: str, valor: str, styles, color=COLOR_PRIMARY, ancho=5.3*cm):
    """Crea KPI card moderna con sombra y mejor diseño."""
    
    # Card con padding interno
    inner_data = [
        [Paragraph(titulo.upper(), styles['KPITitulo'])],
        [Spacer(1, 2*mm)],
        [Paragraph(valor, styles['KPIValor'])]
    ]
    
    inner_table = Table(inner_data, colWidths=[ancho - 8*mm])
    inner_table.setStyle(TableStyle([
        ('ALIGN', (0, 0), (-1, -1), 'CENTER'),
        ('VALIGN', (0, 0), (-1, -1), 'MIDDLE'),
    ]))
    
    # Card exterior con borde y fondo
    card_data = [[inner_table]]
    card = Table(card_data, colWidths=[ancho], rowHeights=[2.5*cm])
    card.setStyle(TableStyle([
        ('BACKGROUND', (0, 0), (-1, -1), COLOR_WHITE),
        ('BOX', (0, 0), (-1, -1), 2, color),
        ('LEFTPADDING', (0, 0), (-1, -1), 4*mm),
        ('RIGHTPADDING', (0, 0), (-1, -1), 4*mm),
        ('TOPPADDING', (0, 0), (-1, -1), 4*mm),
        ('BOTTOMPADDING', (0, 0), (-1, -1), 4*mm),
        ('VALIGN', (0, 0), (-1, -1), 'MIDDLE'),
    ]))
    
    return card


def crear_tabla_moderna(headers: List[str], data: List[List[str]], col_widths=None):
    """Crea tabla moderna con gradiente en header."""
    
    if col_widths is None:
        col_widths = [17*cm / len(headers)] * len(headers)
    
    # Preparar headers con estilo
    header_style = ParagraphStyle(
        name='HeaderTabla',
        fontSize=10,
        textColor=COLOR_WHITE,
        fontName='Helvetica-Bold',
        alignment=TA_CENTER
    )
    
    styled_headers = [Paragraph(str(h), header_style) for h in headers]
    
    # Preparar data con estilo centrado
    data_style = ParagraphStyle(
        name='DataTabla',
        fontSize=9,
        textColor=COLOR_DARK,
        fontName='Helvetica',
        alignment=TA_CENTER  # Todo centrado
    )
    
    styled_data = []
    for row in data:
        styled_row = []
        for cell in row:
            styled_row.append(Paragraph(str(cell), data_style))
        styled_data.append(styled_row)
    
    # Construir tabla
    table_data = [styled_headers] + styled_data
    table = Table(table_data, colWidths=col_widths)
    
    # Estilos de tabla moderna
    table_style = [
        # Header con gradiente simulado
        ('BACKGROUND', (0, 0), (-1, 0), COLOR_PRIMARY),
        ('TEXTCOLOR', (0, 0), (-1, 0), COLOR_WHITE),
        ('ALIGN', (0, 0), (-1, 0), 'CENTER'),
        ('FONTNAME', (0, 0), (-1, 0), 'Helvetica-Bold'),
        ('FONTSIZE', (0, 0), (-1, 0), 10),
        ('TOPPADDING', (0, 0), (-1, 0), 6*mm),
        ('BOTTOMPADDING', (0, 0), (-1, 0), 6*mm),
        
        # Data rows
        ('TOPPADDING', (0, 1), (-1, -1), 4*mm),
        ('BOTTOMPADDING', (0, 1), (-1, -1), 4*mm),
        ('LEFTPADDING', (0, 0), (-1, -1), 3*mm),
        ('RIGHTPADDING', (0, 0), (-1, -1), 3*mm),
        
        # Bordes sutiles
        ('LINEBELOW', (0, 0), (-1, 0), 2, COLOR_PRIMARY_DARK),
        ('LINEBELOW', (0, 1), (-1, -1), 0.5, COLOR_LIGHT),
        ('BOX', (0, 0), (-1, -1), 1, COLOR_PRIMARY),
        
        # Alternar colores suaves
        ('ROWBACKGROUNDS', (0, 1), (-1, -1), [COLOR_WHITE, COLOR_LIGHT]),
    ]
    
    table.setStyle(TableStyle(table_style))
    return table


def crear_grafico_linea_moderno(titulo: str, meses: List[str], valores: List[float]):
    """Crea gráfico de líneas moderno."""
    drawing = Drawing(16*cm, 9*cm)
    
    lc = HorizontalLineChart()
    lc.x = 30*mm
    lc.y = 15*mm
    lc.height = 6*cm
    lc.width = 13*cm
    lc.data = [valores]
    lc.categoryAxis.categoryNames = meses
    
    # Styling moderno
    lc.lines[0].strokeColor = COLOR_SUCCESS
    lc.lines[0].strokeWidth = 3
    lc.lines[0].symbol = makeMarker('Circle')
    lc.lines[0].symbol.size = 6
    lc.lines[0].symbol.fillColor = COLOR_SUCCESS
    lc.lines[0].symbol.strokeColor = COLOR_WHITE
    lc.lines[0].symbol.strokeWidth = 2
    
    # Axes
    lc.valueAxis.valueMin = 0
    lc.valueAxis.valueMax = max(valores) * 1.15 if valores else 100
    lc.valueAxis.labels.fontSize = 8
    lc.valueAxis.labels.fillColor = COLOR_MEDIUM
    lc.valueAxis.strokeColor = COLOR_LIGHT
    lc.valueAxis.gridStrokeColor = COLOR_LIGHT
    lc.valueAxis.gridStrokeWidth = 0.5
    
    lc.categoryAxis.labels.fontSize = 8
    lc.categoryAxis.labels.fillColor = COLOR_MEDIUM
    lc.categoryAxis.labels.angle = 0  # Horizontal, no rotadas
    lc.categoryAxis.strokeColor = COLOR_LIGHT
    
    drawing.add(lc)
    
    # Título moderno
    title = String(
        8*cm, 8.3*cm, titulo,
        fontSize=11,
        fillColor=COLOR_DARK,
        textAnchor='middle',
        fontName='Helvetica-Bold'
    )
    drawing.add(title)
    
    return drawing


# =============================================================================
# SECCIONES DEL INFORME
# =============================================================================

def generar_seccion_kpis_moderna(metricas: Dict[str, Any], styles) -> List:
    """Genera sección de KPIs con diseño moderno."""
    story = []
    
    # Encabezado
    story.append(Paragraph("■ INDICADORES CLAVE DE RENDIMIENTO", styles['EncabezadoSeccion']))
    story.append(Spacer(1, 4*mm))
    
    # Primera fila: 3 KPIs
    kpis_fila1 = [
        crear_kpi_card_moderna(
            "Capital Activo",
            f"${metricas.get('capital_activo', 0):,.0f}",
            styles,
            COLOR_PRIMARY
        ),
        crear_kpi_card_moderna(
            "Préstamos Activos",
            str(metricas.get('prestamos_activos', 0)),
            styles,
            COLOR_SUCCESS
        ),
        crear_kpi_card_moderna(
            "Tasa Recuperación",
            f"{metricas.get('tasa_recuperacion', 0):.1f}%",
            styles,
            COLOR_WARNING
        ),
    ]
    
    table1 = Table([kpis_fila1], colWidths=[5.3*cm, 5.3*cm, 5.3*cm])
    table1.setStyle(TableStyle([
        ('ALIGN', (0, 0), (-1, -1), 'CENTER'),
        ('VALIGN', (0, 0), (-1, -1), 'MIDDLE'),
    ]))
    story.append(table1)
    story.append(Spacer(1, 6*mm))
    
    # Segunda fila: 3 KPIs
    kpis_fila2 = [
        crear_kpi_card_moderna(
            "Intereses Pendientes",
            f"${metricas.get('intereses_pendientes', 0):,.0f}",
            styles,
            COLOR_INFO
        ),
        crear_kpi_card_moderna(
            "Entregado Este Mes",
            f"${metricas.get('entregado_mes', 0):,.0f}",
            styles,
            COLOR_SUCCESS
        ),
        crear_kpi_card_moderna(
            "Recuperado Este Mes",
            f"${metricas.get('recuperado_mes', 0):,.0f}",
            styles,
            COLOR_PRIMARY
        ),
    ]
    
    table2 = Table([kpis_fila2], colWidths=[5.3*cm, 5.3*cm, 5.3*cm])
    table2.setStyle(TableStyle([
        ('ALIGN', (0, 0), (-1, -1), 'CENTER'),
        ('VALIGN', (0, 0), (-1, -1), 'MIDDLE'),
    ]))
    story.append(table2)
    
    return story


def generar_seccion_performance_moderna(metricas: Dict[str, Any], styles) -> List:
    """Genera sección de rendimiento financiero moderna."""
    story = []
    
    story.append(Paragraph("■ RENDIMIENTO FINANCIERO", styles['EncabezadoSeccion']))
    story.append(Spacer(1, 4*mm))
    
    # Tabla de métricas
    resumen_data = [
        ["Concepto", "Valor"],
        ["Ingresos Totales (Histórico)", f"${metricas.get('ingresos_totales', 0):,.2f}"],
        ["Ganancias Estimadas", f"${metricas.get('ganancias_estimadas', 0):,.2f}"],
        ["ROI Promedio", f"{metricas.get('roi_promedio', 0):.2f}%"],
        ["Rotación (Promedio/Mes)", f"{metricas.get('rotacion_cartera', 0):.1f}"],
    ]
    
    table = crear_tabla_moderna(
        resumen_data[0],
        resumen_data[1:],
        col_widths=[10*cm, 7*cm]
    )
    story.append(table)
    
    story.append(Spacer(1, 8*mm))
    
    # Gráfico de ganancias
    if metricas.get('ganancias_mensuales'):
        meses = [g[0] for g in metricas['ganancias_mensuales'][:6]]
        valores = [g[1] for g in metricas['ganancias_mensuales'][:6]]
        
        chart = crear_grafico_linea_moderno("Evolución de Ganancias - Últimos 6 Meses", meses, valores)
        story.append(chart)
    
    return story


def generar_seccion_clientes_moderna(metricas: Dict[str, Any], styles) -> List:
    """Genera sección de clientes moderna."""
    story = []
    
    story.append(Paragraph("■ TOP 10 CLIENTES POR SALDO PENDIENTE", styles['EncabezadoSeccion']))
    story.append(Spacer(1, 4*mm))
    
    if metricas.get('top_clientes'):
        clientes_data = [
            ["#", "Cliente", "Saldo Pendiente"],
        ]
        
        for idx, cliente in enumerate(metricas['top_clientes'][:10], 1):
            clientes_data.append([
                str(idx),
                cliente.get('nombre', 'N/A')[:30],  # Truncar nombres largos
                f"${cliente.get('saldo', 0):,.2f}",
            ])
        
        table = crear_tabla_moderna(
            clientes_data[0],
            clientes_data[1:],
            col_widths=[1.5*cm, 10*cm, 5.5*cm]
        )
        story.append(table)
    
    return story


def generar_seccion_operacional_moderna(metricas: Dict[str, Any], styles) -> List:
    """Genera sección operacional moderna."""
    story = []
    
    story.append(Paragraph("■ MÉTRICAS OPERACIONALES", styles['EncabezadoSeccion']))
    story.append(Spacer(1, 4*mm))
    
    operacional_data = [
        ["Métrica", "Valor"],
        ["Total de Transacciones", f"{metricas.get('total_transacciones', 0):,}"],
        ["Total de Clientes Activos", str(metricas.get('total_clientes', 0))],
        ["Proyección Ingresos 30 Días", f"${metricas.get('proyeccion_30_dias', 0):,.2f}"],
        ["Alertas Activas", f"{metricas.get('alertas_activas', 0)}"],
    ]
    
    table = crear_tabla_moderna(
        operacional_data[0],
        operacional_data[1:],
        col_widths=[10*cm, 7*cm]
    )
    story.append(table)
    
    return story


# =============================================================================
# FUNCIÓN PRINCIPAL
# =============================================================================

def generar_informe_pdf(metricas: Dict[str, Any]) -> BytesIO:
    """
    Genera informe ejecutivo completo con diseño moderno y profesional.
    
    Args:
        metricas: Diccionario con métricas del negocio
        
    Returns:
        BytesIO con el PDF generado
    """
    buffer = BytesIO()
    
    # Configurar documento
    doc = SimpleDocTemplate(
        buffer,
        pagesize=A4,
        rightMargin=2*cm,
        leftMargin=2*cm,
        topMargin=2*cm,
        bottomMargin=2*cm
    )
    
    # Crear estilos
    styles = crear_estilos()
    
    # Construir story
    story = []
    
    # 1. PORTADA MODERNA
    story.extend(crear_portada_moderna(styles))
    
    # 2. KPIs MODERNOS
    story.extend(generar_seccion_kpis_moderna(metricas, styles))
    story.append(PageBreak())
    
    # 3. PERFORMANCE FINANCIERO
    story.extend(generar_seccion_performance_moderna(metricas, styles))
    story.append(PageBreak())
    
    # 4. CLIENTES
    story.extend(generar_seccion_clientes_moderna(metricas, styles))
    story.append(PageBreak())
    
    # 5. OPERACIONAL
    story.extend(generar_seccion_operacional_moderna(metricas, styles))
    
    # Construir PDF
    doc.build(story)
    
    buffer.seek(0)
    return buffer


# =============================================================================
# REPORTE PREMIUM (V2) - CLIENTE DETALLE AVANZADO
# =============================================================================

def generar_reporte_cliente_premium(cliente: Dict, estadisticas: Dict,
                                  historial: List, rentabilidad: Dict,
                                  chart_data: Dict) -> BytesIO:
    """
    Genera un reporte PDF premium para el cliente con diseño exclusivo.
    
    Args:
        cliente: Datos del cliente (nombre, id, puntaje...)
        estadisticas: Estadísticas generales
        historial: Historial de puntajes (lista de tuplas/objetos)
        rentabilidad: Datos financieros
        chart_data: Datos para el gráfico (fechas, valores)
        
    Returns:
        BytesIO con el PDF generado
    """
    buffer = BytesIO()
    
    # 1. Configuración del Documento (A4)
    doc = SimpleDocTemplate(
        buffer,
        pagesize=A4,
        rightMargin=2*cm,
        leftMargin=2*cm,
        topMargin=2*cm,
        bottomMargin=2*cm
    )
    
    # 2. Definición de Colores Premium
    COLOR_VIOLET = colors.HexColor('#7f13ec')
    COLOR_VIOLET_LIGHT = colors.HexColor('#f3e8ff')
    COLOR_TEXT_SEC = colors.HexColor('#6b7280')
    
    # 3. Estilos Locales
    styles = getSampleStyleSheet()
    
    style_title = ParagraphStyle(
        'PremiumTitle',
        parent=styles['Heading1'],
        fontName='Helvetica-Bold',
        fontSize=24,
        textColor=COLOR_VIOLET,
        leading=28,
        spaceAfter=1*cm
    )
    
    style_subtitle = ParagraphStyle(
        'PremiumSubtitle',
        parent=styles['Normal'],
        fontName='Helvetica',
        fontSize=10,
        textColor=COLOR_TEXT_SEC,
        alignment=TA_RIGHT
    )
    
    style_kpi_label = ParagraphStyle(
        'KPILabel',
        fontName='Helvetica-Bold',
        fontSize=8,
        textColor=COLOR_TEXT_SEC,
        alignment=TA_LEFT,
        textTransform='uppercase'
    )
    
    style_kpi_value = ParagraphStyle(
        'KPIValue',
        fontName='Helvetica-Bold',
        fontSize=18,
        textColor=COLOR_VIOLET,
        alignment=TA_LEFT,
        leading=22
    )

    style_section = ParagraphStyle(
        'SectionHeader',
        fontName='Helvetica-Bold',
        fontSize=14,
        textColor=COLOR_VIOLET,
        spaceBefore=1.5*cm,
        spaceAfter=0.5*cm
    )

    story = []
    
    # --- HEADER ---
    header_table_data = [
        [
            Paragraph("Análisis Crediticio Detallado", style_title),
            [
                Paragraph("REPORTE CONFIDENCIAL", style_subtitle),
                Spacer(1, 2*mm),
                Paragraph(f"Generado el: {datetime.now().strftime('%d %B %Y')}", style_subtitle),
                Paragraph(f"Cliente: {cliente.get('nombre', 'N/A')}", style_subtitle)
            ]
        ]
    ]
    
    header_table = Table(header_table_data, colWidths=[11*cm, 6*cm])
    header_table.setStyle(TableStyle([
        ('VALIGN', (0,0), (-1,-1), 'TOP'),
        ('ALIGN', (1,0), (1,0), 'RIGHT'),
        ('LINEBELOW', (0,0), (-1,-1), 0.5, COLOR_VIOLET_LIGHT),
        ('BOTTOMPADDING', (0,0), (-1,-1), 10),
    ]))
    story.append(header_table)
    story.append(Spacer(1, 1*cm))
    
    # --- KPI GRID ---
    kpi1_data = [[Paragraph("SCORE ACTUAL", style_kpi_label)], [Spacer(1, 5)], [Paragraph(f"{cliente.get('puntaje_crediticio', 0)}", style_kpi_value)], [Paragraph("Puntos", style_subtitle)]]
    kpi2_data = [[Paragraph("TOTAL PRESTADO", style_kpi_label)], [Spacer(1, 5)], [Paragraph(f"${rentabilidad.get('capital_total_prestado', 0):,.0f}", style_kpi_value)], [Paragraph("Acumulado", style_subtitle)]]
    kpi3_data = [[Paragraph("TOTAL ABONADO", style_kpi_label)], [Spacer(1, 5)], [Paragraph(f"${estadisticas.get('total_abonado', 0):,.0f}", style_kpi_value)], [Paragraph("Pagado", style_subtitle)]]
    kpi4_data = [[Paragraph("% RECUPERACIÓN", style_kpi_label)], [Spacer(1, 5)], [Paragraph(f"{rentabilidad.get('tasa_recuperacion', 0):.1f}%", style_kpi_value)], [Paragraph("Global", style_subtitle)]]
    
    def crear_kpi_box(data):
        box = Table(data, colWidths=[4*cm])
        box.setStyle(TableStyle([
            ('BOX', (0,0), (-1,-1), 0.5, colors.lightgrey),
            ('BACKGROUND', (0,0), (-1,-1), colors.white),
            ('TOPPADDING', (0,0), (-1,-1), 10),
            ('BOTTOMPADDING', (0,0), (-1,-1), 10),
            ('LEFTPADDING', (0,0), (-1,-1), 10),
        ]))
        return box

    kpis_layout = Table([[crear_kpi_box(kpi1_data), crear_kpi_box(kpi2_data), crear_kpi_box(kpi3_data), crear_kpi_box(kpi4_data)]], colWidths=[4.2*cm, 4.2*cm, 4.2*cm, 4.2*cm])
    kpis_layout.setStyle(TableStyle([('ALIGN', (0,0), (-1,-1), 'CENTER'), ('VALIGN', (0,0), (-1,-1), 'TOP')]))
    story.append(kpis_layout)
    
    # --- CHART ---
    story.append(Paragraph("Evolución del Puntaje", style_section))
    story.append(Paragraph("Comportamiento histórico (últimos 12 meses)", style_subtitle))
    story.append(Spacer(1, 0.5*cm))
    
    fechas = chart_data.get('fechas_puntaje', [])
    valores = chart_data.get('valores_puntaje', [])
    
    if fechas and valores:
        if len(fechas) > 12:
            step = len(fechas) // 12 + 1
            fechas_chart = fechas[::step]
            valores_chart = valores[::step]
        else:
            fechas_chart = fechas
            valores_chart = valores

        drawing = Drawing(16*cm, 8*cm)
        lc = HorizontalLineChart()
        lc.x = 1*cm
        lc.y = 1*cm
        lc.height = 6*cm
        lc.width = 14*cm
        lc.data = [valores_chart]
        lc.categoryAxis.categoryNames = [str(f)[:7] for f in fechas_chart]
        lc.categoryAxis.labels.angle = 45
        lc.categoryAxis.labels.boxAnchor = 'ne'
        lc.lines[0].strokeColor = COLOR_VIOLET
        lc.lines[0].strokeWidth = 2
        lc.lines[0].symbol = makeMarker('FilledCircle')
        lc.lines[0].symbol.fillColor = COLOR_VIOLET
        lc.lines[0].symbol.strokeColor = colors.white
        lc.lines[0].symbol.size = 4
        lc.valueAxis.valueMin = 300
        lc.valueAxis.valueMax = 850
        lc.valueAxis.gridStrokeColor = colors.lightgrey
        lc.valueAxis.gridStrokeWidth = 0.5
        drawing.add(lc)
        story.append(drawing)
    else:
        story.append(Paragraph("No hay datos suficientes para el gráfico.", style_subtitle))
    
    story.append(Spacer(1, 1*cm))
    
    # --- TABLE ---
    story.append(Paragraph("Historial de Cambios", style_section))
    
    # Headers
    headers = [
        Paragraph("Fecha", style_kpi_label),
        Paragraph("Anterior", style_kpi_label),
        Paragraph("Nuevo", style_kpi_label),
        Paragraph("Motivo", style_kpi_label)
    ]
    table_data = [headers]
    
    if historial:
        # Estilo para texto de celda normal
        style_cell = ParagraphStyle(
            'CellText',
            parent=styles['Normal'],
            fontName='Helvetica',
            fontSize=9,
            leading=11
        )
        
        for item in historial[:20]:
            # La query en app.py devuelve: (puntaje_anterior, puntaje_nuevo, motivo, fecha_cambio)
            punt_ant = item[0]
            punt_nue = item[1]
            motivo = item[2]
            fecha_str = item[3]
            
            # Formatear fecha si es objeto datetime o string
            if hasattr(fecha_str, 'strftime'):
                fecha_fmt = fecha_str.strftime('%d-%m-%Y')
            else:
                fecha_fmt = str(fecha_str) # Asumimos string YYYY-MM-DD
            
            row = [
                Paragraph(fecha_fmt, style_cell),
                Paragraph(str(punt_ant), style_cell),
                Paragraph(str(punt_nue), style_cell),
                Paragraph(str(motivo), style_cell) # Paragraph necesario para wrap de texto largo
            ]
            table_data.append(row)

    # Ajustamos anchos: Fecha, Ant, Nue, Motivo (este último más ancho)
    t = Table(table_data, colWidths=[2.5*cm, 2*cm, 2*cm, 9.5*cm])
    
    t_style = [
        ('BACKGROUND', (0,0), (-1,0), COLOR_VIOLET),
        ('VALIGN', (0,0), (-1,-1), 'TOP'), # Alineación superior para texto largo
        ('TOPPADDING', (0,0), (-1,-1), 8),
        ('BOTTOMPADDING', (0,0), (-1,-1), 8),
        ('GRID', (0,0), (-1,-1), 0.5, colors.lightgrey),
        # Headers background fix (Paragraphs inside table usually need explicit background on cell)
    ]
    
    for i in range(1, len(table_data)):
        if i % 2 == 0:
            t_style.append(('BACKGROUND', (0, i), (-1, i), COLOR_VIOLET_LIGHT))
            
    t.setStyle(TableStyle(t_style))
    story.append(t)
    
    doc.build(story)
    buffer.seek(0)
    return buffer
