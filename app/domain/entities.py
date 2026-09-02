# -*- coding: utf-8 -*-
"""
Entidades del Dominio
=====================

Dataclasses que representan las entidades principales del sistema.
Incluyen validación de tipos y lógica de dominio básica.

Autor: Sistema de Gestión de Préstamos
Versión: 2.0.0
"""

from dataclasses import dataclass
from datetime import date, datetime
from decimal import Decimal, ROUND_HALF_UP
from typing import Optional
from enum import Enum


class EstadoPrestamo(Enum):
    """Estados posibles de un préstamo."""

    ACTIVO = "activo"
    PAGADO = "pagado"
    REFINANCIADO = "refinanciado"
    CONSOLIDADO = "consolidado"
    ANULADO = "anulado"


class FrecuenciaPago(Enum):
    """Frecuencias de pago disponibles."""

    MENSUAL = "mensual"
    QUINCENAL = "quincenal"
    SEMANAL = "semanal"
    DIARIO = "diario"


class TipoAbono(Enum):
    """Tipos de abono posibles."""

    CAPITAL = "capital"
    INTERES = "interes"
    TOTAL = "total"
    CAPITAL_INTERES = "capital_interes"
    CONDONACION_CAPITAL = "condonacion_capital"
    CONDONACION_INTERES = "condonacion_interes"
    REFINANCIAMIENTO = "refinanciamiento"
    CONSOLIDACION = "consolidacion"


class NivelRiesgo(Enum):
    """Niveles de riesgo crediticio."""

    BAJO = "BAJO"
    MEDIO = "MEDIO"
    ALTO = "ALTO"


# =============================================================================
# ENTIDAD: PRÉSTAMO
# =============================================================================


@dataclass
class Prestamo:
    """
    Entidad que representa un préstamo.

    Attributes:
        id: Identificador único del préstamo
        nombre_cliente: Nombre del cliente
        monto: Monto total del préstamo
        interes: Tasa de interés mensual (decimal, ej: 0.03 = 3%)
        fecha: Fecha de otorgamiento
        observaciones: Notas adicionales
        cuotas: Número de cuotas (opcional)
        frecuencia_pago: Frecuencia de pagos
        fecha_vencimiento: Fecha de vencimiento (opcional)
        estado: Estado actual del préstamo
    """

    id: int
    nombre_cliente: str
    monto: Decimal
    interes: Decimal
    fecha: date
    observaciones: str = ""
    cuotas: Optional[int] = None
    frecuencia_pago: FrecuenciaPago = FrecuenciaPago.MENSUAL
    fecha_vencimiento: Optional[date] = None
    estado: EstadoPrestamo = EstadoPrestamo.ACTIVO

    def __post_init__(self):
        """Validaciones después de inicialización."""
        # Convertir strings a tipos correctos si es necesario
        if isinstance(self.monto, (int, float)):
            self.monto = Decimal(str(self.monto))
        if isinstance(self.interes, (int, float)):
            self.interes = Decimal(str(self.interes))
        if isinstance(self.fecha, str):
            self.fecha = datetime.strptime(self.fecha, "%Y-%m-%d").date()
        if isinstance(self.frecuencia_pago, str):
            self.frecuencia_pago = FrecuenciaPago(self.frecuencia_pago)
        if isinstance(self.estado, str):
            self.estado = EstadoPrestamo(self.estado)
        if isinstance(self.fecha_vencimiento, str):
            self.fecha_vencimiento = datetime.strptime(
                self.fecha_vencimiento, "%Y-%m-%d"
            ).date()

        # Convertir cuotas de string a int si es necesario, y 0 a None
        if isinstance(self.cuotas, str):
            try:
                self.cuotas = int(self.cuotas)
            except (ValueError, TypeError):
                self.cuotas = None

        # Convertir 0 cuotas a None (0 = sin cuotas definidas)
        if self.cuotas is not None and self.cuotas <= 0:
            self.cuotas = None

        # Validaciones de negocio
        if self.monto <= 0:
            raise ValueError("El monto del préstamo debe ser positivo")
        if self.interes < 0 or self.interes > 1:
            raise ValueError("La tasa de interés debe estar entre 0 y 1")

    @property
    def tasa_diaria(self) -> Decimal:
        """Calcula la tasa de interés diaria."""
        return self.interes / Decimal("30")

    @property
    def monto_cuota(self) -> Optional[Decimal]:
        """Calcula el monto de cada cuota si hay cuotas definidas."""
        if self.cuotas is None or self.cuotas == 0:
            return None
        return (self.monto / self.cuotas).quantize(
            Decimal("0.01"), rounding=ROUND_HALF_UP
        )

    @property
    def es_activo(self) -> bool:
        """Verifica si el préstamo está activo."""
        return self.estado == EstadoPrestamo.ACTIVO

    @classmethod
    def from_row(cls, row: tuple) -> "Prestamo":
        """
        Crea una instancia desde una fila de base de datos.

        Args:
            row: Tupla con datos (id, cliente, monto, interes, fecha, obs, cuotas, freq,
            venc, estado)
        """
        return cls(
            id=row[0],
            nombre_cliente=row[1],
            monto=Decimal(str(row[2])),
            interes=Decimal(str(row[3])),
            fecha=(
                row[4]
                if isinstance(row[4], date)
                else datetime.strptime(row[4], "%Y-%m-%d").date()
            ),
            observaciones=row[5] or "",
            cuotas=row[6] if len(row) > 6 else None,
            frecuencia_pago=(
                FrecuenciaPago(row[7])
                if len(row) > 7 and row[7]
                else FrecuenciaPago.MENSUAL
            ),
            fecha_vencimiento=row[8] if len(row) > 8 else None,
            estado=(
                EstadoPrestamo(row[9])
                if len(row) > 9 and row[9]
                else EstadoPrestamo.ACTIVO
            ),
        )


# =============================================================================
# ENTIDAD: ABONO
# =============================================================================


@dataclass
class Abono:
    """
    Entidad que representa un abono/pago.

    Attributes:
        id: Identificador único del abono
        prestamo_id: ID del préstamo asociado
        monto: Monto total del abono
        fecha: Fecha del abono
        tipo: Tipo de abono
        observaciones: Notas adicionales
        monto_capital: Monto aplicado a capital
        monto_interes: Monto aplicado a interés
        monto_interes_mora: Monto aplicado a mora
        monto_interes_extra: Monto extra pagado
    """

    id: int
    prestamo_id: int
    monto: Decimal
    fecha: date
    tipo: TipoAbono = TipoAbono.TOTAL
    observaciones: str = ""
    monto_capital: Decimal = Decimal("0")
    monto_interes: Decimal = Decimal("0")
    monto_interes_mora: Decimal = Decimal("0")
    monto_interes_extra: Decimal = Decimal("0")

    def __post_init__(self):
        """Validaciones y conversiones."""
        if isinstance(self.monto, (int, float)):
            self.monto = Decimal(str(self.monto))
        if isinstance(self.fecha, str):
            self.fecha = datetime.strptime(self.fecha, "%Y-%m-%d").date()
        if isinstance(self.tipo, str):
            self.tipo = TipoAbono(self.tipo)

        # Convertir montos parciales
        for attr in [
            "monto_capital",
            "monto_interes",
            "monto_interes_mora",
            "monto_interes_extra",
        ]:
            val = getattr(self, attr)
            if isinstance(val, (int, float)):
                setattr(self, attr, Decimal(str(val)))
            elif val is None:
                setattr(self, attr, Decimal("0"))

        # Validación
        if self.monto < 0:
            raise ValueError("El monto del abono no puede ser negativo")

    @property
    def es_condonacion(self) -> bool:
        """Verifica si el abono es una condonación."""
        return self.tipo in [
            TipoAbono.CONDONACION_CAPITAL,
            TipoAbono.CONDONACION_INTERES,
        ]

    @classmethod
    def from_row(cls, row: tuple) -> "Abono":
        """Crea una instancia desde una fila de base de datos."""
        return cls(
            id=row[0],
            prestamo_id=row[1],
            monto=Decimal(str(row[2])),
            fecha=(
                row[3]
                if isinstance(row[3], date)
                else datetime.strptime(row[3], "%Y-%m-%d").date()
            ),
            tipo=(TipoAbono(row[4]) if len(row) > 4 and row[4] else TipoAbono.TOTAL),
            observaciones=row[5] if len(row) > 5 else "",
            monto_capital=(
                Decimal(str(row[6])) if len(row) > 6 and row[6] else Decimal("0")
            ),
            monto_interes=(
                Decimal(str(row[7])) if len(row) > 7 and row[7] else Decimal("0")
            ),
            monto_interes_mora=(
                Decimal(str(row[8])) if len(row) > 8 and row[8] else Decimal("0")
            ),
            monto_interes_extra=(
                Decimal(str(row[9])) if len(row) > 9 and row[9] else Decimal("0")
            ),
        )


# =============================================================================
# ENTIDAD: CLIENTE
# =============================================================================


@dataclass
class Cliente:
    """
    Entidad que representa un cliente.

    Attributes:
        id: Identificador único
        nombre: Nombre completo del cliente
        puntaje_crediticio: Puntaje crediticio (0-1000)
        total_prestamos_historicos: Número total de préstamos
        total_abonado_historico: Suma total de abonos realizados
        promedio_dias_pago: Promedio de días para pagar
        prestamos_activos: Número de préstamos activos
        prestamos_finalizados: Número de préstamos pagados
        categoria_riesgo: Categoría de riesgo (BAJO, MEDIO, ALTO)
        fecha_registro: Fecha de registro del cliente
        ultimo_prestamo: Fecha del préstamo más reciente
        observaciones_cliente: Notas adicionales
    """

    id: int
    nombre: str
    puntaje_crediticio: int = 500
    total_prestamos_historicos: int = 0
    total_abonado_historico: Decimal = Decimal("0")
    promedio_dias_pago: float = 0.0
    prestamos_activos: int = 0
    prestamos_finalizados: int = 0
    categoria_riesgo: str = "MEDIO"
    fecha_registro: Optional[date] = None
    ultimo_prestamo: Optional[date] = None
    observaciones_cliente: str = ""

    @property
    def nivel_confianza(self) -> str:
        """Determina el nivel de confianza basado en el puntaje."""
        if self.puntaje_crediticio >= 800:
            return "Excelente"
        elif self.puntaje_crediticio >= 600:
            return "Bueno"
        elif self.puntaje_crediticio >= 400:
            return "Regular"
        else:
            return "Bajo"


# =============================================================================
# ENTIDAD: LOG
# =============================================================================


@dataclass
class LogEntry:
    """
    Entidad que representa una entrada de log.

    Attributes:
        id: Identificador único
        fecha: Fecha y hora del evento
        accion: Tipo de acción
        detalle: Descripción detallada
        datos_json: Datos adicionales en JSON
    """

    id: int
    fecha: datetime
    accion: str
    detalle: str
    datos_json: Optional[str] = None


# =============================================================================
# ENTIDAD: SESIÓN ACTIVA
# =============================================================================


@dataclass
class SesionActiva:
    """
    Entidad que representa una sesión de usuario activa.

    Attributes:
        id: Identificador único
        user_id: ID del usuario
        session_token: Token de sesión
        ip_address: Dirección IP
        user_agent: Navegador/cliente
        created_at: Fecha de creación
        last_activity: Última actividad
        is_active: Si está activa
    """

    id: int
    user_id: str
    session_token: str
    ip_address: str
    user_agent: str
    created_at: datetime
    last_activity: datetime
    is_active: bool = True


# =============================================================================
# VALUE OBJECTS
# =============================================================================


@dataclass(frozen=True)
class SaldoPendiente:
    """
    Value Object que representa el saldo pendiente de un préstamo.

    Es inmutable para garantizar integridad de datos en cálculos.
    """

    capital_pendiente: Decimal
    interes_corriente: Decimal
    interes_mora: Decimal = Decimal("0")
    dias_atraso: int = 0

    @property
    def total(self) -> Decimal:
        """Calcula el saldo total pendiente."""
        return self.capital_pendiente + self.interes_corriente + self.interes_mora

    def to_dict(self) -> dict:
        """Convierte a diccionario."""
        return {
            "capital_pendiente": float(self.capital_pendiente),
            "interes_corriente_pendiente": float(self.interes_corriente),
            "interes_mora_pendiente": float(self.interes_mora),
            "total": float(self.total),
            "dias_atraso": self.dias_atraso,
        }


@dataclass(frozen=True)
class ResultadoRiesgo:
    """Value Object para el resultado de evaluación de riesgo."""

    nivel: NivelRiesgo
    probabilidad_impago: Decimal
    razon: str
    puntaje: int = 0

    def to_dict(self) -> dict:
        return {
            "nivel": self.nivel.value,
            "probabilidad": float(self.probabilidad_impago),
            "razon": self.razon,
            "puntaje": self.puntaje,
        }
