"""
Sistema de Auditoría Avanzado
Proporciona trazabilidad completa de acciones críticas del sistema con cifrado.
"""

import os
import json
import time
import hashlib
from datetime import datetime, timezone, timedelta
from typing import Dict, List, Any, Optional
from dataclasses import dataclass
from enum import Enum
from cryptography.fernet import Fernet
import sqlite3
from contextlib import contextmanager


class AuditLevel(Enum):
    """Niveles de auditoría."""

    INFO = "info"
    WARNING = "warning"
    CRITICAL = "critical"
    SECURITY = "security"


class ActionCategory(Enum):
    """Categorías de acciones auditables."""

    AUTH = "authentication"
    DATA = "data_modification"
    ADMIN = "administrative"
    SECURITY = "security_event"
    BACKUP = "backup_operation"
    SYSTEM = "system_operation"
    USER = "user_action"


@dataclass
class AuditEvent:
    """Representa un evento de auditoría."""

    id: str
    timestamp: datetime
    user_id: Optional[str]
    session_id: Optional[str]
    ip_address: Optional[str]
    user_agent: Optional[str]
    level: AuditLevel
    category: ActionCategory
    action: str
    resource: Optional[str]
    details: Dict[str, Any]
    result: str  # success, failure, error
    duration_ms: Optional[int] = None
    risk_score: int = 0  # 0-100
    fingerprint: Optional[str] = None  # Hash único del evento


class AuditSystem:
    """Sistema de auditoría con cifrado y análisis de riesgos."""

    def __init__(self, audit_directory: str = "audit_data", encryption_key: str = None):
        """
        Inicializa el sistema de auditoría.

        Args:
            audit_directory: Directorio para almacenar datos de auditoría
            encryption_key: Clave de cifrado (se deriva si no se proporciona)
        """
        self.audit_directory = audit_directory
        self.db_path = os.path.join(audit_directory, "audit.db")

        # Configurar cifrado
        self.encryption_key = encryption_key or self._derive_encryption_key()
        self.fernet = (
            Fernet(self.encryption_key.encode()) if self.encryption_key else None
        )

        # Crear directorio si no existe
        os.makedirs(audit_directory, exist_ok=True)

        # Inicializar base de datos
        self._init_audit_database()

        # Configuración de retención
        self.retention_days = {
            AuditLevel.INFO: 30,
            AuditLevel.WARNING: 90,
            AuditLevel.CRITICAL: 365,
            AuditLevel.SECURITY: 1095,  # 3 años
        }

    def _derive_encryption_key(self) -> str:
        """Deriva una clave de cifrado DETERMINISTA desde la configuración de la app."""
        import base64

        try:
            from flask import current_app

            app_secret = current_app.config.get("SECRET_KEY", "default-audit-key")
        except Exception:
            app_secret = os.environ.get("SECRET_KEY", "default-audit-key")

        # Usar hash para crear clave consistente (CORREGIDO: ahora se usa la derivada)
        key_material = hashlib.sha256(f"{app_secret}_audit_2024".encode()).digest()
        return base64.urlsafe_b64encode(key_material).decode()

    def _init_audit_database(self):
        """Inicializa la base de datos de auditoría."""
        try:
            with self._get_audit_connection() as conn:
                cursor = conn.cursor()

                # Tabla principal de auditoría
                cursor.execute(
                    """
                    CREATE TABLE IF NOT EXISTS audit_events (
                        id TEXT PRIMARY KEY,
                        timestamp TEXT NOT NULL,
                        user_id TEXT,
                        session_id TEXT,
                        ip_address TEXT,
                        user_agent TEXT,
                        level TEXT NOT NULL,
                        category TEXT NOT NULL,
                        action TEXT NOT NULL,
                        resource TEXT,
                        details_encrypted TEXT,  -- JSON cifrado
                        result TEXT NOT NULL,
                        duration_ms INTEGER,
                        risk_score INTEGER DEFAULT 0,
                        fingerprint TEXT,
                        created_at TEXT DEFAULT CURRENT_TIMESTAMP
                    )
                """
                )

                # Tabla de patrones sospechosos
                cursor.execute(
                    """
                    CREATE TABLE IF NOT EXISTS suspicious_patterns (
                        id INTEGER PRIMARY KEY AUTOINCREMENT,
                        pattern_type TEXT NOT NULL,
                        pattern_data TEXT NOT NULL,  -- JSON cifrado
                        first_seen TEXT NOT NULL,
                        last_seen TEXT NOT NULL,
                        occurrence_count INTEGER DEFAULT 1,
                        risk_level INTEGER NOT NULL,
                        is_active BOOLEAN DEFAULT TRUE
                    )
                """
                )

                # Tabla de métricas de auditoría
                cursor.execute(
                    """
                    CREATE TABLE IF NOT EXISTS audit_metrics (
                        date TEXT PRIMARY KEY,
                        total_events INTEGER DEFAULT 0,
                        critical_events INTEGER DEFAULT 0,
                        security_events INTEGER DEFAULT 0,
                        failed_logins INTEGER DEFAULT 0,
                        admin_actions INTEGER DEFAULT 0,
                        data_changes INTEGER DEFAULT 0,
                        risk_score_avg REAL DEFAULT 0,
                        unique_users INTEGER DEFAULT 0,
                        unique_ips INTEGER DEFAULT 0
                    )
                """
                )

                # Índices para performance
                cursor.execute(
                    "CREATE INDEX IF NOT EXISTS idx_audit_timestamp ON audit_events(timestamp)"  # noqa: E501
                )
                cursor.execute(
                    "CREATE INDEX IF NOT EXISTS idx_audit_user ON audit_events(user_id)"
                )
                cursor.execute(
                    "CREATE INDEX IF NOT EXISTS idx_audit_level ON audit_events(level)"
                )
                cursor.execute(
                    "CREATE INDEX IF NOT EXISTS idx_audit_category ON audit_events(category)"  # noqa: E501
                )
                cursor.execute(
                    "CREATE INDEX IF NOT EXISTS idx_audit_fingerprint ON audit_events(fingerprint)"  # noqa: E501
                )

                conn.commit()

        except Exception as e:
            print(f"[WARNING] Error inicializando BD de auditoría: {e}")

    @contextmanager
    def _get_audit_connection(self):
        """Context manager para conexiones a la BD de auditoría."""
        conn = sqlite3.connect(self.db_path, timeout=10.0)
        conn.row_factory = sqlite3.Row
        try:
            yield conn
        finally:
            conn.close()

    def _encrypt_data(self, data: Dict[str, Any]) -> str:
        """Cifra datos sensibles."""
        if not self.fernet:
            return json.dumps(data)

        try:
            json_data = json.dumps(data, default=str, ensure_ascii=False)
            encrypted_data = self.fernet.encrypt(json_data.encode())
            return encrypted_data.decode()
        except Exception:
            return json.dumps({"error": "encryption_failed"})

    def _decrypt_data(self, encrypted_data: str) -> Dict[str, Any]:
        """Descifra datos."""
        if not self.fernet:
            try:
                return json.loads(encrypted_data)
            except Exception:
                return {}

        try:
            decrypted_data = self.fernet.decrypt(encrypted_data.encode())
            return json.loads(decrypted_data.decode())
        except Exception:
            return {"error": "decryption_failed"}

    def _calculate_risk_score(self, event: AuditEvent) -> int:
        """Calcula el score de riesgo para un evento."""
        score = 0

        # Puntaje base por nivel
        level_scores = {
            AuditLevel.INFO: 10,
            AuditLevel.WARNING: 30,
            AuditLevel.CRITICAL: 70,
            AuditLevel.SECURITY: 90,
        }
        score += level_scores.get(event.level, 10)

        # Puntaje por categoría
        if event.category == ActionCategory.SECURITY:
            score += 20
        elif event.category == ActionCategory.ADMIN:
            score += 15
        elif event.category == ActionCategory.DATA:
            score += 10

        # Puntaje por resultado
        if event.result == "failure":
            score += 20
        elif event.result == "error":
            score += 15

        # Factores adicionales
        if event.ip_address and self._is_suspicious_ip(event.ip_address):
            score += 25

        if event.action in [
            "login_failure",
            "permission_denied",
            "unauthorized_access",
        ]:
            score += 15

        return min(score, 100)

    def _is_suspicious_ip(self, ip_address: str) -> bool:
        """Verifica si una IP es sospechosa basado en patrones históricos."""
        try:
            with self._get_audit_connection() as conn:
                cursor = conn.cursor()

                # Buscar IP en patrones sospechosos
                cursor.execute(
                    """
                    SELECT COUNT(*) FROM suspicious_patterns
                    WHERE pattern_type = 'suspicious_ip'
                    AND pattern_data LIKE ?
                    AND is_active = TRUE
                """,
                    (f"%{ip_address}%",),
                )

                return cursor.fetchone()[0] > 0
        except Exception:
            return False

    def _generate_fingerprint(self, event: AuditEvent) -> str:
        """Genera un fingerprint único para el evento."""
        fingerprint_data = f"{event.user_id}:{event.action}:{event.resource}:{event.ip_address}"  # noqa: E501
        return hashlib.sha256(fingerprint_data.encode()).hexdigest()[:16]

    def log_event(
        self,
        user_id: Optional[str],
        action: str,
        category: ActionCategory = ActionCategory.USER,
        level: AuditLevel = AuditLevel.INFO,
        resource: Optional[str] = None,
        details: Optional[Dict[str, Any]] = None,
        result: str = "success",
        duration_ms: Optional[int] = None,
        ip_address: Optional[str] = None,
        user_agent: Optional[str] = None,
        session_id: Optional[str] = None,
    ) -> str:
        """
        Registra un evento de auditoría.

        Returns:
            ID único del evento registrado
        """
        try:
            # Crear evento
            event_id = f"audit_{int(time.time() * 1000)}_{hashlib.md5(os.urandom(8)).hexdigest()[:8]}"  # noqa: E501
            now = datetime.now(timezone.utc)

            event = AuditEvent(
                id=event_id,
                timestamp=now,
                user_id=user_id,
                session_id=session_id,
                ip_address=ip_address,
                user_agent=user_agent,
                level=level,
                category=category,
                action=action,
                resource=resource,
                details=details or {},
                result=result,
                duration_ms=duration_ms,
            )

            # Calcular risk score y fingerprint
            event.risk_score = self._calculate_risk_score(event)
            event.fingerprint = self._generate_fingerprint(event)

            # Guardar en BD
            with self._get_audit_connection() as conn:
                cursor = conn.cursor()

                # Cifrar detalles
                encrypted_details = self._encrypt_data(event.details)

                cursor.execute(
                    """
                    INSERT INTO audit_events (
                        id, timestamp, user_id, session_id, ip_address, user_agent,
                        level, category, action, resource, details_encrypted,
                        result, duration_ms, risk_score, fingerprint
                    ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
                """,
                    (
                        event.id,
                        event.timestamp.isoformat(),
                        event.user_id,
                        event.session_id,
                        event.ip_address,
                        event.user_agent,
                        event.level.value,
                        event.category.value,
                        event.action,
                        event.resource,
                        encrypted_details,
                        event.result,
                        event.duration_ms,
                        event.risk_score,
                        event.fingerprint,
                    ),
                )

                conn.commit()

            # Actualizar métricas diarias
            self._update_daily_metrics(event)

            # Detectar patrones sospechosos
            self._analyze_suspicious_patterns(event)

            return event_id

        except Exception as e:
            print(f"[ERROR] Error registrando evento de auditoría: {e}")
            return ""

    def _update_daily_metrics(self, event: AuditEvent):
        """Actualiza las métricas diarias."""
        try:
            date_str = event.timestamp.date().isoformat()

            with self._get_audit_connection() as conn:
                cursor = conn.cursor()

                # Obtener métricas actuales
                cursor.execute(
                    "SELECT * FROM audit_metrics WHERE date = ?", (date_str,)
                )
                current = cursor.fetchone()

                if current:
                    # Actualizar existente
                    updates = {
                        "total_events": current["total_events"] + 1,
                        "critical_events": current["critical_events"]
                        + (1 if event.level == AuditLevel.CRITICAL else 0),
                        "security_events": current["security_events"]
                        + (1 if event.category == ActionCategory.SECURITY else 0),
                        "failed_logins": current["failed_logins"]
                        + (
                            1
                            if "login" in event.action and event.result == "failure"
                            else 0
                        ),
                        "admin_actions": current["admin_actions"]
                        + (1 if event.category == ActionCategory.ADMIN else 0),
                        "data_changes": current["data_changes"]
                        + (1 if event.category == ActionCategory.DATA else 0),
                    }

                    cursor.execute(
                        """
                        UPDATE audit_metrics SET
                        total_events = ?, critical_events = ?, security_events = ?,
                        failed_logins = ?, admin_actions = ?, data_changes = ?
                        WHERE date = ?
                    """,
                        (*updates.values(), date_str),
                    )
                else:
                    # Crear nueva entrada
                    cursor.execute(
                        """
                        INSERT INTO audit_metrics (
                            date, total_events, critical_events, security_events,
                            failed_logins, admin_actions, data_changes
                        ) VALUES (?, 1, ?, ?, ?, ?, ?)
                    """,
                        (
                            date_str,
                            1 if event.level == AuditLevel.CRITICAL else 0,
                            (1 if event.category == ActionCategory.SECURITY else 0),
                            (
                                1
                                if "login" in event.action and event.result == "failure"
                                else 0
                            ),
                            1 if event.category == ActionCategory.ADMIN else 0,
                            1 if event.category == ActionCategory.DATA else 0,
                        ),
                    )

                conn.commit()
        except Exception as e:
            print(f"[WARNING] Error actualizando métricas diarias: {e}")

    def _analyze_suspicious_patterns(self, event: AuditEvent):
        """Analiza patrones sospechosos en el evento."""
        try:
            # Detectar múltiples fallos de login desde la misma IP
            if (
                "login" in event.action
                and event.result == "failure"
                and event.ip_address
            ):
                self._track_suspicious_pattern(
                    "repeated_login_failures",
                    {"ip": event.ip_address, "user_id": event.user_id},
                    50,
                )

            # Detectar acciones administrativas fuera de horario
            if event.category == ActionCategory.ADMIN:
                hour = event.timestamp.hour
                if hour < 6 or hour > 22:  # Fuera de horario business
                    self._track_suspicious_pattern(
                        "off_hours_admin",
                        {
                            "user_id": event.user_id,
                            "action": event.action,
                            "hour": hour,
                        },
                        30,
                    )

            # Detectar cambios de datos críticos
            if (
                event.category == ActionCategory.DATA
                and event.level == AuditLevel.CRITICAL
            ):
                self._track_suspicious_pattern(
                    "critical_data_change",
                    {"user_id": event.user_id, "resource": event.resource},
                    40,
                )

        except Exception as e:
            print(f"[WARNING] Error analizando patrones sospechosos: {e}")

    def _track_suspicious_pattern(
        self, pattern_type: str, pattern_data: Dict, risk_level: int
    ):
        """Rastrea un patrón sospechoso."""
        try:
            with self._get_audit_connection() as conn:
                cursor = conn.cursor()

                # Cifrar datos del patrón
                encrypted_pattern = self._encrypt_data(pattern_data)
                now = datetime.now(timezone.utc).isoformat()

                # Verificar si el patrón ya existe
                cursor.execute(
                    """
                    SELECT id, occurrence_count FROM suspicious_patterns
                    WHERE pattern_type = ? AND pattern_data = ?
                """,
                    (pattern_type, encrypted_pattern),
                )

                existing = cursor.fetchone()

                if existing:
                    # Incrementar contador
                    new_count = existing["occurrence_count"] + 1
                    cursor.execute(
                        """
                        UPDATE suspicious_patterns
                        SET occurrence_count = ?, last_seen = ?, risk_level = ?
                        WHERE id = ?
                    """,
                        (
                            new_count,
                            now,
                            risk_level + min(new_count * 5, 50),
                            existing["id"],
                        ),
                    )
                else:
                    # Crear nuevo patrón
                    cursor.execute(
                        """
                        INSERT INTO suspicious_patterns (
                            pattern_type, pattern_data, first_seen, last_seen,
                            occurrence_count, risk_level
                        ) VALUES (?, ?, ?, ?, 1, ?)
                    """,
                        (
                            pattern_type,
                            encrypted_pattern,
                            now,
                            now,
                            risk_level,
                        ),
                    )

                conn.commit()
        except Exception as e:
            print(f"[WARNING] Error rastreando patrón sospechoso: {e}")

    def get_audit_events(
        self,
        limit: int = 100,
        level: Optional[AuditLevel] = None,
        category: Optional[ActionCategory] = None,
        user_id: Optional[str] = None,
        start_date: Optional[datetime] = None,
        end_date: Optional[datetime] = None,
    ) -> List[Dict[str, Any]]:
        """Obtiene eventos de auditoría con filtros."""
        try:
            with self._get_audit_connection() as conn:
                cursor = conn.cursor()

                # Construir query con filtros
                conditions = []
                params = []

                if level:
                    conditions.append("level = ?")
                    params.append(level.value)

                if category:
                    conditions.append("category = ?")
                    params.append(category.value)

                if user_id:
                    conditions.append("user_id = ?")
                    params.append(user_id)

                if start_date:
                    conditions.append("timestamp >= ?")
                    params.append(start_date.isoformat())

                if end_date:
                    conditions.append("timestamp <= ?")
                    params.append(end_date.isoformat())

                where_clause = (
                    " WHERE " + " AND ".join(conditions) if conditions else ""
                )
                params.append(limit)

                query = f"""
                    SELECT * FROM audit_events
                    {where_clause}
                    ORDER BY timestamp DESC
                    LIMIT ?
                """

                cursor.execute(
                    query, params
                )  # nosemgrep: python.lang.security.audit.formatted-sql-query.formatted-sql-query  # noqa: E501
                rows = cursor.fetchall()

                # Procesar resultados
                events = []
                for row in rows:
                    event_dict = dict(row)

                    # Descifrar detalles
                    if event_dict["details_encrypted"]:
                        event_dict["details"] = self._decrypt_data(
                            event_dict["details_encrypted"]
                        )
                    else:
                        event_dict["details"] = {}

                    del event_dict["details_encrypted"]
                    events.append(event_dict)

                return events
        except Exception as e:
            print(f"[ERROR] Error obteniendo eventos de auditoría: {e}")
            return []

    def get_audit_statistics(self, days: int = 30) -> Dict[str, Any]:
        """Obtiene estadísticas de auditoría."""
        try:
            start_date = datetime.now(timezone.utc) - timedelta(days=days)

            with self._get_audit_connection() as conn:
                cursor = conn.cursor()

                # Estadísticas generales
                cursor.execute(
                    """
                    SELECT
                        COUNT(*) as total_events,
                        COUNT(DISTINCT user_id) as unique_users,
                        COUNT(DISTINCT ip_address) as unique_ips,
                        AVG(risk_score) as avg_risk_score,
                        MAX(risk_score) as max_risk_score
                    FROM audit_events
                    WHERE timestamp >= ?
                """,
                    (start_date.isoformat(),),
                )

                general_stats = dict(cursor.fetchone())

                # Estadísticas por nivel
                cursor.execute(
                    """
                    SELECT level, COUNT(*) as count
                    FROM audit_events
                    WHERE timestamp >= ?
                    GROUP BY level
                """,
                    (start_date.isoformat(),),
                )

                level_stats = {row["level"]: row["count"] for row in cursor.fetchall()}

                # Estadísticas por categoría
                cursor.execute(
                    """
                    SELECT category, COUNT(*) as count
                    FROM audit_events
                    WHERE timestamp >= ?
                    GROUP BY category
                """,
                    (start_date.isoformat(),),
                )

                category_stats = {
                    row["category"]: row["count"] for row in cursor.fetchall()
                }

                # Top usuarios más activos
                cursor.execute(
                    """
                    SELECT user_id, COUNT(*) as count
                    FROM audit_events
                    WHERE timestamp >= ? AND user_id IS NOT NULL
                    GROUP BY user_id
                    ORDER BY count DESC
                    LIMIT 10
                """,
                    (start_date.isoformat(),),
                )

                top_users = [dict(row) for row in cursor.fetchall()]

                # Patrones sospechosos activos
                cursor.execute(
                    """
                    SELECT pattern_type, COUNT(*) as count, AVG(risk_level) as avg_risk
                    FROM suspicious_patterns
                    WHERE is_active = TRUE
                    GROUP BY pattern_type
                """
                )

                suspicious_patterns = [dict(row) for row in cursor.fetchall()]

                return {
                    "period_days": days,
                    "general": general_stats,
                    "by_level": level_stats,
                    "by_category": category_stats,
                    "top_users": top_users,
                    "suspicious_patterns": suspicious_patterns,
                    "generated_at": datetime.now(timezone.utc).isoformat(),
                }
        except Exception as e:
            print(f"[ERROR] Error obteniendo estadísticas de auditoría: {e}")
            return {}

    def cleanup_old_events(self):
        """
        Limpia eventos antiguos basado en políticas de retención.

        Returns:
            Dict con estadísticas de la limpieza
        """
        try:
            deleted_events = 0
            deleted_patterns = 0

            with self._get_audit_connection() as conn:
                cursor = conn.cursor()

                for level, days in self.retention_days.items():
                    cutoff_date = datetime.now(timezone.utc) - timedelta(days=days)

                    cursor.execute(
                        """
                        DELETE FROM audit_events
                        WHERE level = ? AND timestamp < ?
                    """,
                        (level.value, cutoff_date.isoformat()),
                    )

                    deleted_events += cursor.rowcount

                # Limpiar patrones sospechosos inactivos más antiguos de 90 días
                old_patterns_date = datetime.now(timezone.utc) - timedelta(days=90)
                cursor.execute(
                    """
                    DELETE FROM suspicious_patterns
                    WHERE is_active = FALSE AND last_seen < ?
                """,
                    (old_patterns_date.isoformat(),),
                )

                deleted_patterns = cursor.rowcount
                conn.commit()

            result = {
                "deleted_events": deleted_events,
                "deleted_patterns": deleted_patterns,
                "success": True,
            }

            print(
                f"[INFO] Limpieza de auditoría completada - Eventos: {deleted_events}, Patrones: {deleted_patterns}"  # noqa: E501
            )
            return result

        except Exception as e:
            error_msg = f"Error en limpieza de auditoría: {e}"
            print(f"[ERROR] {error_msg}")
            return {
                "deleted_events": 0,
                "deleted_patterns": 0,
                "success": False,
                "error": error_msg,
            }


# Instancia global del sistema de auditoría
audit_system = None


def init_audit_system(app) -> AuditSystem:
    """Inicializa el sistema de auditoría."""
    global audit_system
    try:
        audit_dir = app.config.get(
            "AUDIT_DIRECTORY",
            os.path.join(os.path.dirname(__file__), "audit_data"),
        )
        audit_system = AuditSystem(audit_directory=audit_dir)
        print(f"[INFO] Sistema de auditoría inicializado en: {audit_dir}")
        return audit_system
    except Exception as e:
        print(f"[ERROR] Error inicializando sistema de auditoría: {e}")
        return None


def get_audit_system() -> AuditSystem:
    """Obtiene la instancia del sistema de auditoría."""
    return audit_system


# Decorador para auditar funciones automáticamente
def audit_action(
    action: str,
    category: ActionCategory = ActionCategory.USER,
    level: AuditLevel = AuditLevel.INFO,
    resource: str = None,
):
    """Decorador para auditar acciones automáticamente."""

    def decorator(func):
        def wrapper(*args, **kwargs):
            start_time = time.time()
            result = "success"
            error_details = None

            try:
                return func(*args, **kwargs)
            except Exception as e:
                result = "error"
                error_details = str(e)
                raise
            finally:
                if audit_system:
                    duration_ms = int((time.time() - start_time) * 1000)

                    # Obtener contexto de Flask si está disponible
                    user_id = None
                    ip_address = None
                    user_agent = None
                    session_id = None

                    try:
                        from flask import session, request

                        user_id = session.get("username")
                        ip_address = request.remote_addr
                        user_agent = request.headers.get("User-Agent")
                        session_id = session.get("session_token")
                    except Exception:
                        pass

                    details = {"function": func.__name__}
                    if error_details:
                        details["error"] = error_details

                    audit_system.log_event(
                        user_id=user_id,
                        action=action,
                        category=category,
                        level=level,
                        resource=resource,
                        details=details,
                        result=result,
                        duration_ms=duration_ms,
                        ip_address=ip_address,
                        user_agent=user_agent,
                        session_id=session_id,
                    )

        wrapper.__name__ = func.__name__
        return wrapper

    return decorator
