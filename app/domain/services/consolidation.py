# -*- coding: utf-8 -*-
"""
Servicio de Consolidación y Refinanciamiento
=============================================

Lógica de negocio para:
- Consolidación de múltiples préstamos
- Refinanciamiento de préstamos existentes
- Cálculo de nuevas condiciones

Autor: Sistema de Gestión de Préstamos
Versión: 2.0.0
"""

from decimal import Decimal, InvalidOperation, ROUND_HALF_UP
from datetime import date, datetime
from typing import Dict, Any, Optional, List
import logging

from app.infrastructure.database.connection import (
    get_transaction,
    execute_query,
)
from app.domain.services.financial import get_financial_service

logger = logging.getLogger(__name__)


class ConsolidationService:
    """
    Servicio para consolidación y refinanciamiento de préstamos.
    """

    def __init__(self):
        self.financial = get_financial_service()

    # =========================================================================
    # CONSOLIDACIÓN
    # =========================================================================

    def consolidar_prestamos(
        self,
        prestamo_ids: List[int],
        nombre_cliente: str,
        nueva_tasa: float = None,
        nuevas_cuotas: int = None,
        frecuencia_pago: str = "mensual",
        incluir_intereses: bool = True,
        observaciones: str = "",
    ) -> Dict[str, Any]:
        """
        Consolida múltiples préstamos en uno nuevo.

        Args:
            prestamo_ids: IDs de préstamos a consolidar
            nombre_cliente: Nombre del cliente
            nueva_tasa: Nueva tasa de interés (usa promedio si None)
            nuevas_cuotas: Número de cuotas del nuevo préstamo
            frecuencia_pago: Frecuencia de pago
            incluir_intereses: Si incluir intereses pendientes
            observaciones: Notas adicionales

        Returns:
            Diccionario con resultado de la consolidación
        """
        self._validar_condiciones_nuevas(
            nueva_tasa, nuevas_cuotas, frecuencia_pago
        )
        if len(prestamo_ids) < 2:
            raise ValueError("Se requieren al menos 2 préstamos para consolidar")
        if len(set(prestamo_ids)) != len(prestamo_ids):
            raise ValueError("No se pueden repetir préstamos en una consolidación")

        # Calcular saldos de cada préstamo
        saldos = []
        tasas = []

        for pid in prestamo_ids:
            prestamo = self._obtener_prestamo(pid)
            if prestamo is None:
                raise ValueError(f"Préstamo {pid} no encontrado")

            if prestamo["estado"] not in ["activo"]:
                raise ValueError(f"Préstamo {pid} no está activo")

            if prestamo["nombre_cliente"] != nombre_cliente:
                raise ValueError(
                    f"Préstamo {pid} no pertenece al cliente {nombre_cliente}"
                )

            saldo = self.financial.calcular_saldo_pendiente(pid)

            if incluir_intereses:
                monto_consolidar = saldo.total
            else:
                monto_consolidar = saldo.capital_pendiente
            if monto_consolidar <= self.financial.TOLERANCIA_SALDO:
                raise ValueError(f"Préstamo {pid} no tiene saldo para consolidar")

            saldos.append(
                {
                    "prestamo_id": pid,
                    "capital": float(saldo.capital_pendiente),
                    "interes": float(saldo.interes_corriente),
                    "total": float(monto_consolidar),
                    "monto_original": float(prestamo["monto"]),
                    "cuotas": prestamo.get("cuotas"),
                    "frecuencia": prestamo.get("frecuencia_pago", "mensual"),
                }
            )
            tasas.append(float(prestamo["interes"]))

        # Calcular monto total a consolidar
        monto_total = sum(s["total"] for s in saldos)

        # Tasa del nuevo préstamo
        if nueva_tasa is None:
            # Promedio ponderado de tasas
            suma_ponderada = sum(s["total"] * t for s, t in zip(saldos, tasas))
            nueva_tasa = suma_ponderada / monto_total if monto_total > 0 else 0.03

        versiones_abonos = self._capturar_versiones_abonos(prestamo_ids)

        # Crear nuevo préstamo y cerrar los anteriores
        with get_transaction() as conn:
            cursor = conn.cursor()

            for pid in prestamo_ids:
                row = cursor.execute(
                    "SELECT estado FROM prestamos WHERE id = ?", (pid,)
                ).fetchone()
                if not row or row[0] != "activo":
                    raise ValueError(f"Préstamo {pid} dejó de estar activo")
                version_actual = self._obtener_huella_abonos(cursor, pid)
                if version_actual != versiones_abonos[pid]:
                    raise RuntimeError(
                        f"El préstamo {pid} cambió mientras se preparaba "
                        "la consolidación"
                    )

            # Crear nuevo préstamo consolidado
            fecha_hoy = date.today().isoformat()

            # Generar observación automática solo si no hay observaciones manuales
            if observaciones and observaciones.strip():
                obs_final = f"Consolidación de préstamos #{', #'.join(str(p) for p in prestamo_ids)}. {observaciones}"  # noqa: E501
            else:
                obs_final = f"Consolidación de préstamos #{', #'.join(str(p) for p in prestamo_ids)}"  # noqa: E501

            cursor.execute(
                """
                INSERT INTO prestamos
                (nombre_cliente, monto, interes, fecha, observaciones,
                 cuotas, frecuencia_pago, estado)
                VALUES (?, ?, ?, ?, ?, ?, ?, 'activo')
            """,
                (
                    nombre_cliente,
                    monto_total,
                    nueva_tasa,
                    fecha_hoy,
                    obs_final,
                    nuevas_cuotas,
                    frecuencia_pago,
                ),
            )
            nuevo_id = cursor.lastrowid

            # Marcar préstamos originales como consolidados
            for pid in prestamo_ids:
                cursor.execute(
                    """
                    UPDATE prestamos SET estado = 'consolidado' WHERE id = ?
                """,
                    (pid,),
                )

            # Calcular métricas para el historial
            total_capital_original = sum(s["capital"] for s in saldos)
            total_saldo_original = sum(s["total"] for s in saldos)
            promedio_interes_original = sum(tasas) / len(tasas) if tasas else 0
            costo_actual = sum(
                self._calcular_total_plan_lineal(
                    monto=Decimal(str(saldo["monto_original"])),
                    tasa=Decimal(str(tasa)),
                    saldo=Decimal(str(saldo["capital"])),
                    cuotas=saldo["cuotas"],
                    frecuencia=saldo["frecuencia"],
                )
                + (Decimal(str(saldo["interes"])) if incluir_intereses else 0)
                for saldo, tasa in zip(saldos, tasas)
            )
            costo_nuevo = self._calcular_total_plan_lineal(
                monto=Decimal(str(monto_total)),
                tasa=Decimal(str(nueva_tasa)),
                saldo=Decimal(str(monto_total)),
                cuotas=nuevas_cuotas,
                frecuencia=frecuencia_pago,
            )
            ahorro_interes_estimado = float(
                max(Decimal("0"), costo_actual - costo_nuevo)
            )

            # Registrar en tabla consolidaciones
            cursor.execute(
                """
                INSERT INTO consolidaciones (
                    prestamo_consolidado_id, fecha_consolidacion, observaciones,
                    total_prestamos_originales, total_capital_original,
                    total_saldo_original,
                    promedio_interes_original, nuevo_capital, nueva_tasa_interes,
                    nuevas_cuotas, nueva_frecuencia, ahorro_interes_estimado,
                    reduccion_cuota_mensual
                ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
            """,
                (
                    nuevo_id,
                    fecha_hoy,
                    observaciones,
                    len(prestamo_ids),
                    total_capital_original,
                    total_saldo_original,
                    promedio_interes_original,
                    monto_total,
                    nueva_tasa,
                    nuevas_cuotas,
                    frecuencia_pago,
                    max(0, ahorro_interes_estimado),
                    0,  # reduccion_cuota_mensual - calcular si es necesario
                ),
            )
            consolidacion_id = cursor.lastrowid

            # Registrar cada préstamo original en consolidacion_prestamos
            for saldo_item in saldos:
                prestamo_orig = self._obtener_prestamo(saldo_item["prestamo_id"])
                cursor.execute(
                    """
                    INSERT INTO abonos (
                        prestamo_id, monto, fecha, tipo, observaciones,
                        monto_capital, monto_interes
                    ) VALUES (?, ?, ?, 'consolidacion', ?, ?, ?)
                    """,
                    (
                        saldo_item["prestamo_id"],
                        saldo_item["total"],
                        fecha_hoy,
                        f"Transferencia de consolidación #{consolidacion_id} "
                        f"al préstamo #{nuevo_id}",
                        saldo_item["capital"],
                        saldo_item["interes"] if incluir_intereses else 0,
                    ),
                )
                cursor.execute(
                    """
                    INSERT INTO consolidacion_prestamos (
                        consolidacion_id, prestamo_original_id, saldo_al_consolidar,
                        interes_original, fecha_original
                    ) VALUES (?, ?, ?, ?, ?)
                """,
                    (
                        consolidacion_id,
                        saldo_item["prestamo_id"],
                        saldo_item["total"],
                        prestamo_orig["interes"] if prestamo_orig else 0,
                        prestamo_orig["fecha"] if prestamo_orig else fecha_hoy,
                    ),
                )

            # Registrar en log
            cursor.execute(
                """
                INSERT INTO logs (fecha, accion, detalle)
                VALUES (?, ?, ?)
            """,
                (
                    datetime.now().isoformat(),
                    "CONSOLIDACION",
                    f"Préstamos {prestamo_ids} consolidados en {nuevo_id} por ${monto_total:,.2f}",  # noqa: E501
                ),
            )

        logger.info(f"Consolidación completada: {prestamo_ids} -> {nuevo_id}")

        return {
            "nuevo_prestamo_id": nuevo_id,
            "monto_consolidado": monto_total,
            "nueva_tasa": nueva_tasa,
            "cuotas": nuevas_cuotas,
            "prestamos_cerrados": prestamo_ids,
            "detalle_saldos": saldos,
        }

    def simular_consolidacion(
        self,
        prestamo_ids: List[int],
        nueva_tasa: float = None,
        nuevas_cuotas: int = None,
        incluir_intereses: bool = True,
        frecuencia_pago: str = "mensual",
    ) -> Dict[str, Any]:
        """
        Simula una consolidación sin ejecutarla.

        Returns:
            Diccionario con la simulación en el formato esperado por el frontend
        """
        saldos = []
        tasas = []
        cuotas_mensuales_actuales = []

        for pid in prestamo_ids:
            prestamo = self._obtener_prestamo(pid)
            if prestamo is None:
                continue

            saldo = self.financial.calcular_saldo_pendiente(pid)

            if incluir_intereses:
                monto_consolidar = saldo.total
            else:
                monto_consolidar = saldo.capital_pendiente

            saldos.append(
                {
                    "prestamo_id": pid,
                    "cliente": prestamo["nombre_cliente"],
                    "capital": float(saldo.capital_pendiente),
                    "interes": float(saldo.interes_corriente),
                    "total": float(monto_consolidar),
                    "monto_original": float(prestamo["monto"]),
                    "cuotas": prestamo.get("cuotas"),
                    "frecuencia": prestamo.get("frecuencia_pago", "mensual"),
                }
            )
            tasas.append(float(prestamo["interes"]))

            pago_actual = self.financial.calcular_pago_lineal(
                monto=Decimal(str(prestamo["monto"])),
                tasa_interes=Decimal(str(prestamo["interes"])),
                saldo_capital=saldo.capital_pendiente,
                num_cuotas=prestamo.get("cuotas"),
                frecuencia=prestamo.get("frecuencia_pago", "mensual"),
            )
            cuotas_mensuales_actuales.append(float(pago_actual["total"]))

        monto_total = sum(s["total"] for s in saldos)
        saldo_pendiente_total = sum(s["capital"] for s in saldos)

        # Calcular tasa promedio actual
        if tasas and monto_total > 0:
            suma_ponderada_actual = sum(s["total"] * t for s, t in zip(saldos, tasas))
            tasa_promedio_actual = suma_ponderada_actual / monto_total
        else:
            tasa_promedio_actual = 0.03

        # Si no se especifica nueva tasa, usar la promedio actual
        if nueva_tasa is None:
            nueva_tasa = tasa_promedio_actual

        # Calcular cuota del nuevo préstamo
        cuota_nueva = None
        if nuevas_cuotas and nuevas_cuotas > 0:
            pago_nuevo = self.financial.calcular_pago_lineal(
                Decimal(str(monto_total)),
                Decimal(str(nueva_tasa)),
                Decimal(str(monto_total)),
                nuevas_cuotas,
                frecuencia_pago,
            )
            cuota_nueva = float(pago_nuevo["total"])
        else:
            # Pago único: capital + un mes de intereses
            cuota_nueva = monto_total * (1 + nueva_tasa)

        # Cuota mensual estimada actual (suma de todas)
        cuota_mensual_actual = (
            sum(cuotas_mensuales_actuales)
            if cuotas_mensuales_actuales
            else monto_total * (1 + tasa_promedio_actual)
        )

        # Diferencia de tasa (negativo = ahorro)
        diferencia_tasa = nueva_tasa - tasa_promedio_actual

        # Comparar el costo futuro de ambos cronogramas con capital constante.
        costo_actual = sum(
            self._calcular_total_plan_lineal(
                monto=Decimal(str(saldo["monto_original"])),
                tasa=Decimal(str(tasa)),
                saldo=Decimal(str(saldo["capital"])),
                cuotas=saldo["cuotas"],
                frecuencia=saldo["frecuencia"],
            )
            + (Decimal(str(saldo["interes"])) if incluir_intereses else 0)
            for saldo, tasa in zip(saldos, tasas)
        )
        costo_nuevo = self._calcular_total_plan_lineal(
            monto=Decimal(str(monto_total)),
            tasa=Decimal(str(nueva_tasa)),
            saldo=Decimal(str(monto_total)),
            cuotas=nuevas_cuotas,
            frecuencia=frecuencia_pago,
        )

        ahorro_total = float(max(Decimal("0"), costo_actual - costo_nuevo))

        # Determinar si es beneficiosa
        es_beneficiosa = nueva_tasa <= tasa_promedio_actual

        return {
            "prestamos_originales": len(prestamo_ids),
            "situacion_actual": {
                "total_prestamos": len(prestamo_ids),
                "saldo_pendiente": saldo_pendiente_total,
                "promedio_interes": tasa_promedio_actual,
                "cuota_mensual_estimada": cuota_mensual_actual,
            },
            "situacion_nueva": {
                "capital": monto_total,
                "tasa_interes": nueva_tasa,
                "cuotas": nuevas_cuotas,
                "cuota_estimada": cuota_nueva,
            },
            "beneficios": {
                "diferencia_tasa": diferencia_tasa,
                "ahorro_total": ahorro_total,
            },
            "es_beneficiosa": es_beneficiosa,
            "prestamos": saldos,
        }

    # =========================================================================
    # REFINANCIAMIENTO
    # =========================================================================

    def refinanciar_prestamo(
        self,
        prestamo_id: int,
        nueva_tasa: float = None,
        nuevas_cuotas: int = None,
        frecuencia_pago: str = None,
        monto_adicional: float = 0,
        incluir_intereses: bool = True,
        observaciones: str = "",
    ) -> Dict[str, Any]:
        """
        Refinancia un préstamo existente.

        Args:
            prestamo_id: ID del préstamo a refinanciar
            nueva_tasa: Nueva tasa (mantiene actual si None)
            nuevas_cuotas: Nuevas cuotas
            frecuencia_pago: Nueva frecuencia
            monto_adicional: Monto adicional a prestar
            incluir_intereses: Si incluir intereses pendientes
            observaciones: Notas

        Returns:
            Diccionario con resultado
        """
        self._validar_condiciones_nuevas(
            nueva_tasa, nuevas_cuotas, frecuencia_pago or "mensual"
        )
        if monto_adicional < 0:
            raise ValueError("El capital adicional no puede ser negativo")

        prestamo = self._obtener_prestamo(prestamo_id)
        if prestamo is None:
            raise ValueError(f"Préstamo {prestamo_id} no encontrado")

        if prestamo["estado"] != "activo":
            raise ValueError(f"Préstamo {prestamo_id} no está activo")

        # Calcular saldo actual
        saldo = self.financial.calcular_saldo_pendiente(prestamo_id)

        if incluir_intereses:
            monto_base = float(saldo.total)
        else:
            monto_base = float(saldo.capital_pendiente)
        if monto_base <= float(self.financial.TOLERANCIA_SALDO):
            raise ValueError(f"Préstamo {prestamo_id} no tiene saldo para refinanciar")

        monto_nuevo = monto_base + monto_adicional

        # Usar valores actuales si no se especifican nuevos
        if nueva_tasa is None:
            nueva_tasa = float(prestamo["interes"])
        if frecuencia_pago is None:
            frecuencia_pago = prestamo["frecuencia_pago"] or "mensual"

        version_abonos = self._capturar_versiones_abonos([prestamo_id])[prestamo_id]

        # Simular para obtener beneficios y métricas
        simulacion = self.simular_refinanciamiento(
            prestamo_id=prestamo_id,
            nueva_tasa=nueva_tasa,
            nuevas_cuotas=nuevas_cuotas,
            monto_adicional=monto_adicional,
            incluir_intereses=incluir_intereses,
            frecuencia_pago=frecuencia_pago,
        )

        with get_transaction() as conn:
            cursor = conn.cursor()

            row = cursor.execute(
                "SELECT estado FROM prestamos WHERE id = ?", (prestamo_id,)
            ).fetchone()
            if not row or row[0] != "activo":
                raise ValueError(f"Préstamo {prestamo_id} dejó de estar activo")
            version_actual = self._obtener_huella_abonos(cursor, prestamo_id)
            if version_actual != version_abonos:
                raise RuntimeError(
                    "El préstamo cambió mientras se preparaba el refinanciamiento"
                )

            # Crear nuevo préstamo
            fecha_hoy = date.today().isoformat()

            cursor.execute(
                """
                INSERT INTO prestamos
                (nombre_cliente, monto, interes, fecha, observaciones,
                 cuotas, frecuencia_pago, estado)
                VALUES (?, ?, ?, ?, ?, ?, ?, 'activo')
            """,
                (
                    prestamo["nombre_cliente"],
                    monto_nuevo,
                    nueva_tasa,
                    fecha_hoy,
                    f"Refinanciamiento de préstamo #{prestamo_id}. {observaciones}",
                    nuevas_cuotas,
                    frecuencia_pago,
                ),
            )
            nuevo_id = cursor.lastrowid

            # Liquidar préstamo original con un abono especial
            cursor.execute(
                """
                INSERT INTO abonos (prestamo_id, monto, fecha, tipo, observaciones,
                monto_capital)
                VALUES (?, ?, ?, 'refinanciamiento', ?, ?)
            """,
                (
                    prestamo_id,
                    monto_base,
                    fecha_hoy,
                    f"Saldo liquidado por refinanciamiento en préstamo #{nuevo_id}",
                    monto_base,
                ),
            )

            # Marcar préstamo original como refinanciado
            obs_refi = f"[REFINANCIADO el {fecha_hoy} en préstamo #{nuevo_id}]"
            cursor.execute(
                """
                UPDATE prestamos
                SET estado = 'refinanciado',
                    observaciones = COALESCE(observaciones || ' ', '') || ?
                WHERE id = ?
            """,
                (obs_refi, prestamo_id),
            )

            # Registrar en la tabla de refinanciamientos para historial y detalles
            cursor.execute(
                """
                INSERT INTO refinanciamientos (
                    prestamo_original_id, prestamo_refinanciado_id,
                    fecha_refinanciamiento,
                    usuario, observaciones, saldo_pendiente_original, interes_original,
                    cuotas_restantes_original, capital_adicional,
                    nuevo_capital_total, nueva_tasa_interes, nuevas_cuotas,
                    nueva_frecuencia,
                    ahorro_interes_estimado, diferencia_tasa, reduccion_cuota_estimada
                ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
            """,
                (
                    prestamo_id,
                    nuevo_id,
                    fecha_hoy,
                    "Sistema",
                    observaciones,
                    monto_base,
                    float(prestamo["interes"]),
                    int(prestamo.get("cuotas_restantes", 0)),
                    monto_adicional,
                    monto_nuevo,
                    nueva_tasa,
                    nuevas_cuotas,
                    frecuencia_pago,
                    simulacion["beneficios"].get("ahorro_total", 0),
                    simulacion["beneficios"].get("diferencia_tasa", 0),
                    0,  # reduccion_cuota_estimada
                ),
            )

            # Log
            cursor.execute(
                """
                INSERT INTO logs (fecha, accion, detalle)
                VALUES (?, ?, ?)
            """,
                (
                    datetime.now().isoformat(),
                    "REFINANCIAMIENTO",
                    f"Préstamo {prestamo_id} refinanciado como {nuevo_id} por ${monto_nuevo:,.2f}",  # noqa: E501
                ),
            )

        logger.info(f"Refinanciamiento completado: {prestamo_id} -> {nuevo_id}")

        return {
            "nuevo_prestamo_id": nuevo_id,
            "prestamo_original": prestamo_id,
            "monto_anterior": monto_base,
            "monto_adicional": monto_adicional,
            "monto_nuevo": monto_nuevo,
            "tasa_anterior": float(prestamo["interes"]),
            "tasa_nueva": nueva_tasa,
            "cuotas": nuevas_cuotas,
        }

    def simular_refinanciamiento(
        self,
        prestamo_id: int,
        nueva_tasa: float = None,
        nuevas_cuotas: int = None,
        monto_adicional: float = 0,
        incluir_intereses: bool = True,
        frecuencia_pago: str = "mensual",
    ) -> Dict[str, Any]:
        """
        Simula un refinanciamiento sin ejecutarlo.

        Returns:
            Diccionario con simulación
        """
        self._validar_condiciones_nuevas(
            nueva_tasa, nuevas_cuotas, frecuencia_pago
        )
        if monto_adicional < 0:
            raise ValueError("El capital adicional no puede ser negativo")

        prestamo = self._obtener_prestamo(prestamo_id)
        if prestamo is None:
            return {"error": "Préstamo no encontrado"}

        saldo = self.financial.calcular_saldo_pendiente(prestamo_id)

        if incluir_intereses:
            monto_base = float(saldo.total)
        else:
            monto_base = float(saldo.capital_pendiente)

        monto_nuevo = monto_base + monto_adicional

        if nueva_tasa is None:
            nueva_tasa = float(prestamo["interes"])

        cuota_mensual = None
        if nuevas_cuotas and nuevas_cuotas > 0:
            pago_nuevo = self.financial.calcular_pago_lineal(
                Decimal(str(monto_nuevo)),
                Decimal(str(nueva_tasa)),
                Decimal(str(monto_nuevo)),
                nuevas_cuotas,
                frecuencia_pago,
            )
            cuota_mensual = pago_nuevo["total"]

        costo_actual = self._calcular_total_plan_lineal(
            monto=Decimal(str(prestamo["monto"])),
            tasa=Decimal(str(prestamo["interes"])),
            saldo=saldo.capital_pendiente,
            cuotas=prestamo.get("cuotas"),
            frecuencia=prestamo.get("frecuencia_pago", "mensual"),
        )
        if incluir_intereses:
            costo_actual += saldo.interes_corriente
        costo_nuevo = self._calcular_total_plan_lineal(
            monto=Decimal(str(monto_nuevo)),
            tasa=Decimal(str(nueva_tasa)),
            saldo=Decimal(str(monto_nuevo)),
            cuotas=nuevas_cuotas,
            frecuencia=frecuencia_pago,
        )

        return {
            "prestamo_id": prestamo_id,
            "cliente": prestamo["nombre_cliente"],
            "saldo_actual": {
                "capital": float(saldo.capital_pendiente),
                "interes": float(saldo.interes_corriente),
                "total": float(saldo.total),
            },
            "monto_adicional": monto_adicional,
            "monto_nuevo_total": monto_nuevo,
            "tasa_actual": float(prestamo["interes"]),
            "tasa_nueva": nueva_tasa,
            "cuotas_nuevas": nuevas_cuotas,
            "cuota_mensual": float(cuota_mensual) if cuota_mensual else None,
            "beneficios": {
                "diferencia_tasa": float(prestamo["interes"]) - nueva_tasa,
                "ahorro_total": float(max(Decimal("0"), costo_actual - costo_nuevo)),
            },
        }

    def deshacer_consolidacion(self, consolidacion_id: int) -> Dict[str, Any]:
        """
        Deshace una consolidación, reactivando los préstamos originales.

        Args:
            consolidacion_id: ID de la consolidación a deshacer

        Returns:
            Resultado de la operación
        """
        # 1. Obtener datos de la consolidación
        consolidacion = self._obtener_consolidacion(consolidacion_id)
        if not consolidacion:
            return {
                "error": f"No se encontró la consolidación con ID {consolidacion_id}"
            }

        prestamo_consolidado_id = consolidacion["prestamo_consolidado_id"]
        nombre_cliente = consolidacion["cliente"]  # Cambiado de 'nombre_cliente'
        fecha_consolidacion = consolidacion[
            "fecha"
        ]  # Cambiado de 'fecha_consolidacion'

        # 2. Obtener los préstamos originales
        query_orig = """
            SELECT prestamo_original_id, saldo_al_consolidar
            FROM consolidacion_prestamos
            WHERE consolidacion_id = ?
        """
        prestamos_originales = execute_query(query_orig, (consolidacion_id,))
        if not prestamos_originales:
            return {"error": "No se encontraron préstamos originales vinculados"}

        prestamos_ids = [p[0] for p in prestamos_originales]

        # 3. Ejecutar reversión en transacción
        with get_transaction() as conn:
            cursor = conn.cursor()

            # Eliminar abonos de consolidación de los préstamos originales
            abonos_eliminados = 0
            for p_id, saldo in prestamos_originales:
                # Reactivar préstamo (cambiando estado)
                cursor.execute(
                    """
                    UPDATE prestamos SET estado = 'activo'
                    WHERE id = ? AND estado = 'consolidado'
                    """,
                    (p_id,),
                )
                if cursor.rowcount != 1:
                    raise RuntimeError(
                        f"El préstamo {p_id} ya no está consolidado"
                    )

                # Eliminar el abono 'virtual' que cerró el préstamo
                asiento_count = cursor.execute(
                    """
                    SELECT COUNT(*) FROM abonos
                    WHERE prestamo_id = ?
                      AND tipo = 'consolidacion'
                      AND observaciones LIKE ?
                      AND monto = ?
                    """,
                    (
                        p_id,
                        f"%Transferencia de consolidación #{consolidacion_id} "
                        f"al préstamo #{prestamo_consolidado_id}%",
                        saldo,
                    ),
                ).fetchone()[0]
                if asiento_count > 1:
                    raise RuntimeError(
                        "Se encontraron varios asientos de consolidación "
                        "para un préstamo"
                    )

                # Las consolidaciones históricas no tenían asiento virtual; la
                # relación consolidacion_prestamos actúa como su trazabilidad.
                cursor.execute(
                    """
                    DELETE FROM abonos
                    WHERE prestamo_id = ?
                    AND tipo = 'consolidacion'
                    AND observaciones LIKE ?
                    AND monto = ?
                """,
                    (
                        p_id,
                        f"%Transferencia de consolidación #{consolidacion_id} "
                        f"al préstamo #{prestamo_consolidado_id}%",
                        saldo,
                    ),
                )
                if asiento_count == 1 and cursor.rowcount != 1:
                    raise RuntimeError(
                        "No se pudo eliminar el asiento de consolidación esperado"
                    )
                abonos_eliminados += cursor.rowcount

                # Limpiar observaciones
                cursor.execute(
                    """
                    UPDATE prestamos
                    SET observaciones = REPLACE(observaciones,
                        '[CONSOLIDADO el ' || ? || ' en préstamo #' || ? || ']', '')
                    WHERE id = ?
                """,
                    (fecha_consolidacion, prestamo_consolidado_id, p_id),
                )

            # Eliminar registros de consolidación
            cursor.execute(
                "DELETE FROM consolidacion_prestamos WHERE consolidacion_id = ?",
                (consolidacion_id,),
            )
            cursor.execute(
                "DELETE FROM consolidaciones WHERE id = ?", (consolidacion_id,)
            )

            # Eliminar el préstamo consolidado (si no tiene pagos REALES)
            # Primero checar si tiene pagos reales (que no sean la creación)
            cursor.execute(
                "SELECT COUNT(*) FROM abonos WHERE prestamo_id = ?",
                (prestamo_consolidado_id,),
            )
            if cursor.fetchone()[0] == 0:
                cursor.execute(
                    "DELETE FROM prestamos WHERE id = ?",
                    (prestamo_consolidado_id,),
                )
            else:
                # Si tiene pagos, mejor marcarlo como anulado o lanzar error
                cursor.execute(
                    "UPDATE prestamos SET estado = 'anulado' WHERE id = ?",
                    (prestamo_consolidado_id,),
                )

        return {
            "exito": True,
            "prestamos_reactivados": prestamos_ids,
            "cliente": nombre_cliente,
            "abonos_eliminados": abonos_eliminados,
        }

    def deshacer_refinanciamiento(self, refinanciamiento_id: int) -> Dict[str, Any]:
        """
        Deshace un refinanciamiento, reactivando el préstamo original.
        """
        # 1. Obtener datos del refinanciamiento
        query = "SELECT * FROM refinanciamientos WHERE id = ?"
        ref = execute_query(query, (refinanciamiento_id,), one=True, dict_format=True)
        if not ref:
            return {
                "error": f"No se encontró el refinanciamiento con ID {refinanciamiento_id}"  # noqa: E501
            }

        orig_id = ref["prestamo_original_id"]
        nuevo_id = ref["prestamo_refinanciado_id"]
        saldo_liquidado = ref["saldo_pendiente_original"]
        fecha_refi = ref["fecha_refinanciamiento"]

        # Obtener nombre cliente para el log
        prestamo_orig = self._obtener_prestamo(orig_id)
        nombre_cliente = (
            prestamo_orig["nombre_cliente"] if prestamo_orig else "Desconocido"
        )

        with get_transaction() as conn:
            cursor = conn.cursor()

            asiento_count = cursor.execute(
                """
                SELECT COUNT(*) FROM abonos
                WHERE prestamo_id = ? AND tipo = 'refinanciamiento' AND monto = ?
                """,
                (orig_id, saldo_liquidado),
            ).fetchone()[0]
            if asiento_count != 1:
                raise RuntimeError(
                    "El asiento de refinanciamiento esperado no es único"
                )

            # 2. Eliminar registro de refinanciamiento (PRIMERO para liberar FKs)
            cursor.execute(
                "DELETE FROM refinanciamientos WHERE id = ?",
                (refinanciamiento_id,),
            )

            # 3. Reactivar préstamo original
            cursor.execute(
                """
                UPDATE prestamos SET estado = 'activo'
                WHERE id = ? AND estado = 'refinanciado'
                """,
                (orig_id,),
            )
            if cursor.rowcount != 1:
                raise RuntimeError(f"El préstamo {orig_id} ya no está refinanciado")

            # 4. Eliminar abono de liquidación
            cursor.execute(
                """
                DELETE FROM abonos
                WHERE prestamo_id = ?
                AND tipo = 'refinanciamiento'
                AND monto = ?
            """,
                (orig_id, saldo_liquidado),
            )
            if cursor.rowcount != 1:
                raise RuntimeError(
                    "No se pudo eliminar el asiento de refinanciamiento esperado"
                )

            # 5. Limpiar observaciones del préstamo original
            obs_refi = f"[REFINANCIADO el {fecha_refi} en préstamo #{nuevo_id}]"
            cursor.execute(
                """
                UPDATE prestamos
                SET observaciones = REPLACE(observaciones, ?, '')
                WHERE id = ?
            """,
                (obs_refi, orig_id),
            )

            # 6. Eliminar el nuevo préstamo (si no tiene abonos REALES) o anularlo
            cursor.execute(
                "SELECT COUNT(*) FROM abonos WHERE prestamo_id = ?",
                (nuevo_id,),
            )
            abonos_count = cursor.fetchone()[0]

            if abonos_count == 0:
                # Verificar si hay logs u otros registros asociados antes de eliminar
                cursor.execute(
                    "DELETE FROM logs WHERE detalle LIKE ?",
                    (f"%Préstamo {orig_id} refinanciado como {nuevo_id}%",),
                )
                cursor.execute("DELETE FROM prestamos WHERE id = ?", (nuevo_id,))
            else:
                cursor.execute(
                    "UPDATE prestamos SET estado = 'anulado' WHERE id = ?",
                    (nuevo_id,),
                )

            # Registrar log de la reversión
            cursor.execute(
                """
                INSERT INTO logs (fecha, accion, detalle)
                VALUES (?, ?, ?)
            """,
                (
                    datetime.now().isoformat(),
                    "REFINANCIAMIENTO_DESHECHO",
                    f"Se deshizo el refinanciamiento {refinanciamiento_id}. Reactivado original #{orig_id}, anulado/borrado nuevo #{nuevo_id}",  # noqa: E501
                ),
            )

        return {
            "exito": True,
            "prestamo_original_id": orig_id,
            "nuevo_prestamo_id": nuevo_id,
            "cliente": nombre_cliente,
        }

    def get_consolidatable_loans(
        self, nombre_cliente: str = None
    ) -> List[Dict[str, Any]]:
        """
        Obtiene préstamos que pueden ser consolidados.
        """
        query = """
            SELECT p.id, p.monto, p.interes, p.fecha, p.nombre_cliente, p.estado,
                   p.cuotas, p.frecuencia_pago
            FROM prestamos p
            WHERE p.estado = 'activo'
        """
        params = []
        if nombre_cliente:
            query += " AND NORMALIZE(p.nombre_cliente) = NORMALIZE(?)"
            params.append(nombre_cliente)

        rows = execute_query(query, tuple(params))
        saldos_lote = self.financial.calcular_saldo_lote([row[0] for row in rows])

        resultado = []
        for r in rows:
            p_id = r[0]
            saldo_info = saldos_lote.get(p_id)
            if not saldo_info:
                continue
            resultado.append(
                {
                    "id": p_id,
                    "monto": float(r[1]),
                    "monto_original": float(r[1]),  # Alias para el template
                    "interes": float(r[2]),
                    "fecha": r[3],
                    "nombre_cliente": r[4],
                    "saldo_actual": float(saldo_info.total),
                    "capital_pendiente": float(saldo_info.capital_pendiente),
                    "cuotas": r[6],
                    "frecuencia": r[7] or "mensual",
                }
            )
        return resultado

    def get_consolidation_history(
        self, nombre_cliente: str = None
    ) -> List[Dict[str, Any]]:
        """
        Obtiene el historial de consolidaciones mapeado para la plantilla.
        """
        query = """
            SELECT c.*, p.nombre_cliente
            FROM consolidaciones c
            JOIN prestamos p ON c.prestamo_consolidado_id = p.id
        """
        params = []
        if nombre_cliente:
            query += " WHERE p.nombre_cliente = ?"
            params.append(nombre_cliente)

        query += " ORDER BY c.fecha_consolidacion DESC"

        rows = execute_query(query, tuple(params))

        historial = []
        for r in rows:
            if hasattr(r, "keys"):
                d = dict(r)
                historial.append(
                    {
                        "id": d.get("id"),
                        "fecha": d.get("fecha_consolidacion"),
                        "cliente": d.get("nombre_cliente"),
                        "total_prestamos_originales": d.get(
                            "total_prestamos_originales", 0
                        ),
                        "prestamo_consolidado_id": d.get("prestamo_consolidado_id"),
                        "saldo_original": float(d.get("total_saldo_original", 0)),
                        "nuevo_capital": float(d.get("nuevo_capital", 0)),
                        "nueva_tasa": float(d.get("nueva_tasa_interes", 0)),
                        "ahorro_estimado": float(d.get("ahorro_interes_estimado", 0)),
                        "reduccion_cuota": float(d.get("reduccion_cuota_mensual", 0)),
                    }
                )
            else:
                # Fallback para tuplas
                historial.append(
                    {
                        "id": r[0],
                        "prestamo_consolidado_id": r[1],
                        "fecha": r[2],
                        "total_prestamos_originales": r[5],
                        "saldo_original": float(r[7] or 0),
                        "nuevo_capital": float(r[9] or 0),
                        "nueva_tasa": float(r[10] or 0),
                        "ahorro_estimado": float(r[13] or 0),
                        "reduccion_cuota": float(r[14] or 0),
                        "cliente": r[15] if len(r) > 15 else "Desconocido",
                    }
                )
        return historial

    def get_consolidation_details(
        self, consolidacion_id: int
    ) -> Optional[Dict[str, Any]]:
        """
        Obtiene detalles completos de una consolidación para la plantilla.
        """
        consolidacion = self._obtener_consolidacion(consolidacion_id)
        if not consolidacion:
            return None

        # Corregir nombres de columnas en la consulta de préstamos originales
        query_orig = """
            SELECT p.id, cp.saldo_al_consolidar, cp.interes_original, cp.fecha_original
            FROM consolidacion_prestamos cp
            JOIN prestamos p ON cp.prestamo_original_id = p.id
            WHERE cp.consolidacion_id = ?
        """
        orig_rows = execute_query(query_orig, (consolidacion_id,))

        # El template espera una lista de tuplas o diccionarios con índices específicos
        consolidacion["prestamos_originales"] = [
            (r[0], float(r[1]), float(r[2]), str(r[3])) for r in orig_rows
        ]

        return consolidacion

        return consolidacion

    def get_refinanceable_loans(
        self, nombre_cliente: str = None
    ) -> List[Dict[str, Any]]:
        """
        Obtiene préstamos que pueden ser refinanciados.
        """
        # Por ahora es similar a consolidables pero quizá con reglas distintas después
        rows = self.get_consolidatable_loans(nombre_cliente)
        return [{**r, "saldo_pendiente": r["saldo_actual"]} for r in rows]

    def get_refinance_history(self, nombre_cliente: str = None) -> List[Dict[str, Any]]:
        """
        Obtiene el historial de refinanciamientos con todos los campos para el template.
        """
        query = """
            SELECT r.*, p.nombre_cliente, p_new.monto as monto_final
            FROM refinanciamientos r
            JOIN prestamos p_new ON r.prestamo_refinanciado_id = p_new.id
            JOIN prestamos p ON r.prestamo_original_id = p.id
        """
        params = []
        if nombre_cliente:
            query += " WHERE NORMALIZE(p.nombre_cliente) = NORMALIZE(?)"
            params.append(nombre_cliente)

        query += " ORDER BY r.fecha_refinanciamiento DESC"

        rows = execute_query(query, tuple(params), dict_format=True)
        return rows if rows else []

    def get_refinance_details(
        self, refinanciamiento_id: int
    ) -> Optional[Dict[str, Any]]:
        """
        Obtiene detalles de un refinanciamiento configurados para el template.
        """
        query = """
            SELECT r.*, p_orig.monto as monto_orig_db,
                   p_orig.interes as interes_orig_db,
                   p_orig.nombre_cliente, p_new.monto as monto_new_db
            FROM refinanciamientos r
            JOIN prestamos p_orig ON r.prestamo_original_id = p_orig.id
            JOIN prestamos p_new ON r.prestamo_refinanciado_id = p_new.id
            WHERE r.id = ?
        """
        row = execute_query(query, (refinanciamiento_id,), one=True, dict_format=True)
        if not row:
            return None

        return {
            "id": row["id"],
            "fecha_refinanciamiento": row["fecha_refinanciamiento"],
            "usuario": row["usuario"],
            "observaciones": row["observaciones"],
            "capital_adicional": float(row["capital_adicional"] or 0),
            "capital_total": float(row["nuevo_capital_total"]),
            "prestamo_original": {
                "id": row["prestamo_original_id"],
                "monto_original": float(row["monto_orig_db"]),
                "interes": float(row["interes_orig_db"]),
                "saldo_al_refinanciar": float(row["saldo_pendiente_original"]),
                "nombre_cliente": row["nombre_cliente"],
            },
            "prestamo_nuevo": {
                "id": row["prestamo_refinanciado_id"],
                "tasa_interes": float(row["nueva_tasa_interes"]),
                "cuotas": row["nuevas_cuotas"],
                "monto": float(row["monto_new_db"]),
                "frecuencia": row["nueva_frecuencia"],
            },
            "beneficios": {
                "ahorro_interes_estimado": float(row["ahorro_interes_estimado"] or 0),
                "diferencia_tasa": float(row["diferencia_tasa"] or 0),
                "reduccion_cuota": float(row["reduccion_cuota_estimada"] or 0),
            },
        }

    # =========================================================================
    # MÉTODOS AUXILIARES
    # =========================================================================

    def _obtener_consolidacion(self, consolidacion_id: int) -> Optional[Dict[str, Any]]:
        """Obtiene datos completos de una consolidación para el detalle."""
        query = """
            SELECT c.*, p.nombre_cliente
            FROM consolidaciones c
            JOIN prestamos p ON c.prestamo_consolidado_id = p.id
            WHERE c.id = ?
        """
        row = execute_query(query, (consolidacion_id,), one=True)
        if row:
            d = (
                dict(row)
                if hasattr(row, "keys")
                else {
                    "id": row[0],
                    "prestamo_consolidado_id": row[1],
                    "fecha_consolidacion": row[2],
                    "total_prestamos_originales": row[6],
                    "total_saldo_original": row[8],
                    "nuevo_capital": row[11],
                    "nueva_tasa_interes": row[12],
                    "nuevas_cuotas": row[13],
                    "nueva_frecuencia": row[14],
                    "ahorro_interes_estimado": row[15],
                    "reduccion_cuota_mensual": row[16],
                    "nombre_cliente": (row[17] if len(row) > 17 else "Desconocido"),
                }
            )

            # Mapear a las claves que espera la plantilla consolidacion_detalle.html
            return {
                "id": d.get("id"),
                "cliente": d.get("nombre_cliente"),
                "fecha": d.get("fecha_consolidacion"),
                "prestamo_consolidado_id": d.get("prestamo_consolidado_id"),
                "saldo_original": float(d.get("total_saldo_original", 0)),
                "nuevo_capital": float(d.get("nuevo_capital", 0)),
                "frecuencia": d.get("nueva_frecuencia", "mensual"),
                "ahorro_estimado": float(d.get("ahorro_interes_estimado", 0)),
                "reduccion_cuota": float(d.get("reduccion_cuota_mensual", 0)),
                "nueva_tasa": float(d.get("nueva_tasa_interes", 0)),
                "tasa_promedio_anterior": float(d.get("promedio_interes_original", 0)),
                "cuotas": d.get("nuevas_cuotas", 1),
                "observaciones": d.get("observaciones"),
            }
        return None

    def _calcular_total_plan_lineal(
        self,
        monto: Decimal,
        tasa: Decimal,
        saldo: Decimal,
        cuotas: Optional[int],
        frecuencia: str = "mensual",
    ) -> Decimal:
        """Calcula el total futuro de un plan de capital constante."""
        if saldo <= 0:
            return Decimal("0.00")

        if not cuotas or cuotas <= 0:
            pago = self.financial.calcular_pago_lineal(
                monto, tasa, saldo, None, frecuencia
            )
            return (saldo + pago["interes"]).quantize(
                Decimal("0.01"), rounding=ROUND_HALF_UP
            )

        total = Decimal("0.00")
        saldo_restante = saldo
        for _ in range(cuotas):
            pago = self.financial.calcular_pago_lineal(
                monto, tasa, saldo_restante, cuotas, frecuencia
            )
            total += pago["total"]
            saldo_restante -= pago["capital"]
            if saldo_restante <= 0:
                break

        return total.quantize(Decimal("0.01"))

    @staticmethod
    def _capturar_versiones_abonos(
        prestamo_ids: List[int],
    ) -> Dict[int, tuple[str, str, str, str, str, str]]:
        """Captura una huella de abonos para detectar cambios concurrentes.

        Todos los valores de la huella se normalizan a ``str`` para que la
        comparación con :meth:`_obtener_huella_abonos` (que se calcula dentro de
        la transacción) sea consistente. De lo contrario, el ``COUNT`` quedaría
        como ``int`` en una función y como ``str`` en la otra, provocando que la
        verificación de concurrencia fallara siempre para préstamos con abonos.
        """
        if not prestamo_ids:
            return {}
        placeholders = ", ".join("?" for _ in prestamo_ids)
        rows = execute_query(
            f"""
            SELECT prestamo_id, COUNT(*),
                   COALESCE(SUM(monto), 0),
                   COALESCE(SUM(monto_capital), 0),
                   COALESCE(SUM(monto_interes), 0),
                   COALESCE(SUM(monto_interes_extra), 0),
                   COALESCE(MAX(id), 0)
            FROM abonos
            WHERE prestamo_id IN ({placeholders})
            GROUP BY prestamo_id
            """,
            tuple(prestamo_ids),
        )
        versions = {
            prestamo_id: ("0", "0", "0", "0", "0", "0")
            for prestamo_id in prestamo_ids
        }
        versions.update(
            {
                row[0]: tuple(str(value) for value in row[1:])
                for row in rows
            }
        )
        return versions

    @staticmethod
    def _obtener_huella_abonos(cursor, prestamo_id: int) -> tuple:
        """Obtiene la misma huella de abonos desde una transacción abierta."""
        row = cursor.execute(
            """
            SELECT COUNT(*),
                   COALESCE(SUM(monto), 0),
                   COALESCE(SUM(monto_capital), 0),
                   COALESCE(SUM(monto_interes), 0),
                   COALESCE(SUM(monto_interes_extra), 0),
                   COALESCE(MAX(id), 0)
            FROM abonos
            WHERE prestamo_id = ?
            """,
            (prestamo_id,),
        ).fetchone()
        # Normaliza TODOS los valores a str (incluido COUNT) para que la huella
        # coincida exactamente con la capturada en _capturar_versiones_abonos.
        return tuple(str(value) for value in row)

    @staticmethod
    def _validar_condiciones_nuevas(
        tasa: Optional[float], cuotas: Optional[int], frecuencia: str
    ) -> None:
        """Valida condiciones comunes de consolidación y refinanciación."""
        if frecuencia not in ("mensual", "quincenal"):
            raise ValueError("La frecuencia debe ser mensual o quincenal")

        if tasa is not None:
            try:
                tasa_decimal = Decimal(str(tasa))
            except (InvalidOperation, ValueError, TypeError) as exc:
                raise ValueError("La tasa de interés no es válida") from exc
            if not tasa_decimal.is_finite() or not 0 <= tasa_decimal <= 1:
                raise ValueError("La tasa de interés debe estar entre 0% y 100%")

        if cuotas is not None:
            try:
                cuotas_decimal = Decimal(str(cuotas))
            except (InvalidOperation, ValueError, TypeError) as exc:
                raise ValueError("El número de cuotas no es válido") from exc
            if (
                not cuotas_decimal.is_finite()
                or cuotas_decimal < 0
                or cuotas_decimal > 360
                or cuotas_decimal != cuotas_decimal.to_integral_value()
            ):
                raise ValueError("El número de cuotas debe ser entero entre 1 y 360")

    def _obtener_prestamo(self, prestamo_id: int) -> Optional[Dict[str, Any]]:
        """Obtiene datos de un préstamo."""
        query = """
            SELECT id, nombre_cliente, monto, interes, fecha,
                   cuotas, frecuencia_pago, estado
            FROM prestamos WHERE id = ?
        """
        row = execute_query(query, (prestamo_id,), one=True)
        if row:
            return {
                "id": row[0],
                "nombre_cliente": row[1],
                "monto": row[2],
                "interes": row[3],
                "fecha": row[4],
                "cuotas": row[5],
                "frecuencia_pago": row[6],
                "estado": row[7],
            }
        return None

# =============================================================================
# SINGLETON
# =============================================================================
# ... (rest of singleton logic)


# =============================================================================
# SINGLETON
# =============================================================================

_consolidation_service_instance = None


def get_consolidation_service() -> ConsolidationService:
    """Obtiene la instancia singleton del servicio de consolidación."""
    global _consolidation_service_instance
    if _consolidation_service_instance is None:
        _consolidation_service_instance = ConsolidationService()
    return _consolidation_service_instance
