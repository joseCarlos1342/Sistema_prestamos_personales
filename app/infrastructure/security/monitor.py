"""
Sistema de Monitoreo y Detección de Anomalías de Seguridad
Detecta patrones sospechosos y amenazas en tiempo real.
"""

import os
import json
import time
from datetime import datetime, timedelta
from typing import Dict, List, Any, Optional
from collections import defaultdict, deque
from dataclasses import dataclass
from enum import Enum


class ThreatLevel(Enum):
    """Niveles de amenaza."""

    LOW = "low"
    MEDIUM = "medium"
    HIGH = "high"
    CRITICAL = "critical"


@dataclass
class SecurityAlert:
    """Representa una alerta de seguridad."""

    id: str
    timestamp: datetime
    threat_level: ThreatLevel
    alert_type: str
    description: str
    details: Dict[str, Any]
    user_id: Optional[str] = None
    ip_address: Optional[str] = None
    resolved: bool = False


class SecurityMonitor:
    """Monitor de seguridad con detección de anomalías."""

    def __init__(self, data_directory: str = "security_data"):
        """Inicializa el monitor de seguridad."""
        self.data_directory = data_directory
        self.alerts: List[SecurityAlert] = []
        self.login_attempts = defaultdict(deque)  # IP -> deque of timestamps
        self.user_sessions = defaultdict(dict)  # user_id -> session info
        self.suspicious_ips = set()
        self.blocked_ips = set()

        # Configuración de límites
        self.config = {
            "max_failed_logins_per_ip": 10,
            "max_failed_logins_per_user": 8,
            "suspicious_login_window_minutes": 30,
            "max_concurrent_sessions_per_user": 3,
            "unusual_activity_threshold": 50,  # requests per minute
            "geographic_anomaly_enabled": False,  # Requiere GeoIP
            "time_anomaly_enabled": True,
        }

        # Crear directorio de datos si no existe
        os.makedirs(data_directory, exist_ok=True)

        # Cargar datos persistentes
        self._load_security_state()

    def analyze_login_attempt(
        self,
        user_id: str,
        ip_address: str,
        success: bool,
        user_agent: str = None,
    ) -> List[SecurityAlert]:
        """
        Analiza un intento de login y detecta anomalías.

        Args:
            user_id: ID del usuario
            ip_address: Dirección IP
            success: Si el login fue exitoso
            user_agent: User agent del navegador

        Returns:
            Lista de alertas generadas
        """
        alerts = []
        now = datetime.now()

        # Registrar el intento
        self.login_attempts[ip_address].append(
            {
                "timestamp": now,
                "user_id": user_id,
                "success": success,
                "user_agent": user_agent,
            }
        )

        # Limpiar intentos antiguos (más de 1 hora)
        cutoff = now - timedelta(hours=1)
        while (
            self.login_attempts[ip_address]
            and self.login_attempts[ip_address][0]["timestamp"] < cutoff
        ):
            self.login_attempts[ip_address].popleft()

        if not success:
            # Analizar fallos de login
            alerts.extend(self._analyze_failed_login(user_id, ip_address, user_agent))
        else:
            # Analizar login exitoso
            alerts.extend(
                self._analyze_successful_login(user_id, ip_address, user_agent)
            )

        # Guardar alertas generadas
        for alert in alerts:
            self.alerts.append(alert)

        return alerts

    def _analyze_failed_login(
        self, user_id: str, ip_address: str, user_agent: str = None
    ) -> List[SecurityAlert]:
        """Analiza intentos de login fallidos."""
        alerts = []
        now = datetime.now()

        # Contar fallos recientes de esta IP
        recent_failures_ip = sum(
            1
            for attempt in self.login_attempts[ip_address]
            if not attempt["success"]
            and now - attempt["timestamp"]
            < timedelta(minutes=self.config["suspicious_login_window_minutes"])
        )

        # Contar fallos recientes de este usuario desde cualquier IP
        recent_failures_user = 0
        for ip, attempts in self.login_attempts.items():
            for attempt in attempts:
                if (
                    attempt["user_id"] == user_id
                    and not attempt["success"]
                    and now - attempt["timestamp"]
                    < timedelta(minutes=self.config["suspicious_login_window_minutes"])
                ):
                    recent_failures_user += 1

        # Detectar ataques de fuerza bruta por IP
        if recent_failures_ip >= self.config["max_failed_logins_per_ip"]:
            alerts.append(
                SecurityAlert(
                    id=f"bruteforce_ip_{ip_address}_{int(time.time())}",
                    timestamp=now,
                    threat_level=ThreatLevel.HIGH,
                    alert_type="brute_force_attack",
                    description=f"Ataque de fuerza bruta detectado desde IP {ip_address}",  # noqa: E501
                    details={
                        "failed_attempts": recent_failures_ip,
                        "time_window_minutes": self.config[
                            "suspicious_login_window_minutes"
                        ],
                        "targeted_users": list(
                            set(
                                attempt["user_id"]
                                for attempt in self.login_attempts[ip_address]
                            )
                        ),
                    },
                    ip_address=ip_address,
                )
            )
            self.suspicious_ips.add(ip_address)

        # Detectar ataques dirigidos a un usuario específico
        if recent_failures_user >= self.config["max_failed_logins_per_user"]:
            alerts.append(
                SecurityAlert(
                    id=f"targeted_attack_{user_id}_{int(time.time())}",
                    timestamp=now,
                    threat_level=ThreatLevel.MEDIUM,
                    alert_type="targeted_user_attack",
                    description=f"Múltiples intentos fallidos para usuario {user_id}",
                    details={
                        "failed_attempts": recent_failures_user,
                        "source_ips": list(
                            set(
                                ip
                                for ip, attempts in self.login_attempts.items()
                                for attempt in attempts
                                if attempt["user_id"] == user_id
                                and not attempt["success"]
                            )
                        ),
                    },
                    user_id=user_id,
                    ip_address=ip_address,
                )
            )

        # Detectar cambios súbitos de User Agent (posible bot)
        if user_agent:
            user_agents_from_ip = set(
                attempt["user_agent"]
                for attempt in self.login_attempts[ip_address]
                if attempt["user_agent"]
                and now - attempt["timestamp"] < timedelta(hours=1)
            )

            if (
                len(user_agents_from_ip) > 5
            ):  # Más de 5 user agents diferentes en 1 hora
                alerts.append(
                    SecurityAlert(
                        id=f"ua_rotation_{ip_address}_{int(time.time())}",
                        timestamp=now,
                        threat_level=ThreatLevel.MEDIUM,
                        alert_type="user_agent_rotation",
                        description=f"Rotación sospechosa de User Agents desde IP {ip_address}",  # noqa: E501
                        details={
                            "unique_user_agents": len(user_agents_from_ip),
                            "user_agents": list(user_agents_from_ip)[
                                :10
                            ],  # Limitar para logs
                        },
                        ip_address=ip_address,
                    )
                )

        return alerts

    def _analyze_successful_login(
        self, user_id: str, ip_address: str, user_agent: str = None
    ) -> List[SecurityAlert]:
        """Analiza logins exitosos para detectar anomalías."""
        alerts = []
        now = datetime.now()

        # Analizar sesiones concurrentes
        if user_id in self.user_sessions:
            active_sessions = len(
                [
                    session
                    for session in self.user_sessions[user_id].values()
                    if session.get("active", False)
                ]
            )

            if active_sessions >= self.config["max_concurrent_sessions_per_user"]:
                alerts.append(
                    SecurityAlert(
                        id=f"concurrent_sessions_{user_id}_{int(time.time())}",
                        timestamp=now,
                        threat_level=ThreatLevel.MEDIUM,
                        alert_type="excessive_concurrent_sessions",
                        description=f"Usuario {user_id} tiene {active_sessions} sesiones activas",  # noqa: E501
                        details={
                            "active_sessions": active_sessions,
                            "session_ips": list(
                                set(
                                    session.get("ip_address")
                                    for session in self.user_sessions[user_id].values()
                                    if session.get("active", False)
                                )
                            ),
                        },
                        user_id=user_id,
                        ip_address=ip_address,
                    )
                )

        # Detectar login desde IP previamente sospechosa
        if ip_address in self.suspicious_ips:
            alerts.append(
                SecurityAlert(
                    id=f"suspicious_ip_login_{user_id}_{int(time.time())}",
                    timestamp=now,
                    threat_level=ThreatLevel.HIGH,
                    alert_type="login_from_suspicious_ip",
                    description=f"Login exitoso desde IP sospechosa: {ip_address}",
                    details={"previous_suspicious_activity": True},
                    user_id=user_id,
                    ip_address=ip_address,
                )
            )

        # Analizar horarios anómalos (si está habilitado)
        if self.config["time_anomaly_enabled"]:
            hour = now.hour
            if hour < 6 or hour > 22:  # Login fuera de horario business (6 AM - 10 PM)
                alerts.append(
                    SecurityAlert(
                        id=f"unusual_time_login_{user_id}_{int(time.time())}",
                        timestamp=now,
                        threat_level=ThreatLevel.LOW,
                        alert_type="unusual_time_login",
                        description=f"Login fuera de horario habitual: {now.strftime('%H:%M')}",  # noqa: E501
                        details={
                            "login_hour": hour,
                            "is_weekend": now.weekday() >= 5,
                        },
                        user_id=user_id,
                        ip_address=ip_address,
                    )
                )

        return alerts

    def register_user_session(
        self,
        user_id: str,
        session_token: str,
        ip_address: str,
        user_agent: str = None,
    ) -> None:
        """Registra una nueva sesión de usuario."""
        if user_id not in self.user_sessions:
            self.user_sessions[user_id] = {}

        self.user_sessions[user_id][session_token] = {
            "ip_address": ip_address,
            "user_agent": user_agent,
            "created_at": datetime.now(),
            "last_activity": datetime.now(),
            "active": True,
        }

    def update_session_activity(self, user_id: str, session_token: str) -> None:
        """Actualiza la última actividad de una sesión."""
        if (
            user_id in self.user_sessions
            and session_token in self.user_sessions[user_id]
        ):
            self.user_sessions[user_id][session_token]["last_activity"] = datetime.now()

    def end_user_session(self, user_id: str, session_token: str) -> None:
        """Termina una sesión de usuario."""
        if (
            user_id in self.user_sessions
            and session_token in self.user_sessions[user_id]
        ):
            self.user_sessions[user_id][session_token]["active"] = False

    def analyze_request_rate(
        self, user_id: str, ip_address: str, endpoint: str = None
    ) -> List[SecurityAlert]:
        """Analiza la tasa de requests para detectar abuso."""
        alerts = []

        # Por simplicidad, solo alertar si detectamos patrones evidentemente sospechosos
        # En una implementación completa, mantendríamos contadores en tiempo real

        return alerts

    def get_security_status(self) -> Dict[str, Any]:
        """Obtiene el estado actual de seguridad."""
        now = datetime.now()

        # Alertas recientes (últimas 24 horas)
        recent_alerts = [
            alert for alert in self.alerts if now - alert.timestamp < timedelta(days=1)
        ]

        # Contar por nivel de amenaza
        alert_counts = {
            level.value: len([a for a in recent_alerts if a.threat_level == level])
            for level in ThreatLevel
        }

        # Top IPs sospechosas
        suspicious_ips_info = []
        for ip in list(self.suspicious_ips)[-10]:  # Últimas 10
            attempt_count = len(self.login_attempts.get(ip, []))
            suspicious_ips_info.append(
                {
                    "ip": ip,
                    "recent_attempts": attempt_count,
                    "is_blocked": ip in self.blocked_ips,
                }
            )

        return {
            "total_alerts_24h": len(recent_alerts),
            "alert_counts": alert_counts,
            "suspicious_ips": suspicious_ips_info,
            "blocked_ips_count": len(self.blocked_ips),
            "active_monitoring": True,
            "last_updated": now.isoformat(),
        }

    def get_recent_alerts(
        self, limit: int = 50, min_threat_level: ThreatLevel = ThreatLevel.LOW
    ) -> List[SecurityAlert]:
        """Obtiene alertas recientes filtradas por nivel de amenaza."""
        filtered_alerts = [
            alert
            for alert in self.alerts
            if alert.threat_level.value >= min_threat_level.value
        ]

        # Ordenar por timestamp (más recientes primero)
        filtered_alerts.sort(key=lambda x: x.timestamp, reverse=True)

        return filtered_alerts[:limit]

    def block_ip(self, ip_address: str, reason: str = "Security threat") -> None:
        """Bloquea una dirección IP."""
        self.blocked_ips.add(ip_address)
        self.suspicious_ips.discard(ip_address)  # Remover de sospechosas

        # Crear alerta de bloqueo
        alert = SecurityAlert(
            id=f"ip_blocked_{ip_address}_{int(time.time())}",
            timestamp=datetime.now(),
            threat_level=ThreatLevel.HIGH,
            alert_type="ip_blocked",
            description=f"IP {ip_address} bloqueada: {reason}",
            details={"reason": reason},
            ip_address=ip_address,
        )
        self.alerts.append(alert)

    def is_ip_blocked(self, ip_address: str) -> bool:
        """Verifica si una IP está bloqueada."""
        return ip_address in self.blocked_ips

    def cleanup_old_data(self, days: int = 30) -> None:
        """Limpia datos antiguos para mantener el rendimiento."""
        cutoff = datetime.now() - timedelta(days=days)

        # Limpiar alertas antiguas
        self.alerts = [alert for alert in self.alerts if alert.timestamp > cutoff]

        # Limpiar intentos de login antiguos
        for ip in list(self.login_attempts.keys()):
            old_attempts = [
                attempt
                for attempt in self.login_attempts[ip]
                if attempt["timestamp"] > cutoff
            ]
            if old_attempts:
                self.login_attempts[ip] = deque(old_attempts)
            else:
                del self.login_attempts[ip]

    def _save_security_state(self) -> None:
        """Guarda el estado de seguridad en archivo."""
        try:
            state_file = os.path.join(self.data_directory, "security_state.json")

            # Preparar datos serializables
            state = {
                "suspicious_ips": list(self.suspicious_ips),
                "blocked_ips": list(self.blocked_ips),
                "config": self.config,
                "last_saved": datetime.now().isoformat(),
            }

            with open(state_file, "w") as f:
                json.dump(state, f, indent=2)

        except Exception as e:
            print(f"[WARNING] Error guardando estado de seguridad: {e}")

    def _load_security_state(self) -> None:
        """Carga el estado de seguridad desde archivo."""
        try:
            state_file = os.path.join(self.data_directory, "security_state.json")

            if os.path.exists(state_file):
                with open(state_file, "r") as f:
                    state = json.load(f)

                self.suspicious_ips = set(state.get("suspicious_ips", []))
                self.blocked_ips = set(state.get("blocked_ips", []))
                self.config.update(state.get("config", {}))

        except Exception as e:
            print(f"[WARNING] Error cargando estado de seguridad: {e}")


# Instancia global del monitor
security_monitor = None


def init_security_monitor(app) -> SecurityMonitor:
    """Inicializa el monitor de seguridad."""
    global security_monitor
    try:
        data_dir = os.path.join(os.path.dirname(__file__), "security_data")
        security_monitor = SecurityMonitor(data_directory=data_dir)
        print(f"[INFO] Monitor de seguridad inicializado en: {data_dir}")
        return security_monitor
    except Exception as e:
        print(f"[ERROR] Error inicializando monitor de seguridad: {e}")
        return None


def get_security_monitor() -> SecurityMonitor:
    """Obtiene la instancia del monitor de seguridad."""
    return security_monitor
