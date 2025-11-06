/**
 * Sistema unificado de alertas - API JavaScript
 * Compatible con el sistema de flask() server-side
 * Ubicación: top-right, estilo píldora, auto-dismiss
 */

class AlertSystem {
    constructor() {
        this.container = null;
        this.alertQueue = [];
        this.maxAlerts = 5;
        this.init();
    }

    init() {
        this.findOrCreateContainer();
        this.initializeServerAlerts();
    }

    findOrCreateContainer() {
        this.container = document.getElementById('alerts-root');
        if (!this.container) {
            // Crear contenedor si no existe (fallback)
            this.container = document.createElement('div');
            this.container.id = 'alerts-root';
            this.container.className = 'alerts-root';
            this.container.setAttribute('aria-live', 'polite');
            this.container.setAttribute('aria-atomic', 'true');
            document.body.appendChild(this.container);
        }
    }

    initializeServerAlerts() {
        // Inicializar alertas server-side existentes
        const serverAlerts = this.container.querySelectorAll('.alerta[data-auto-dismiss="true"]');
        serverAlerts.forEach(alert => this.setupAlert(alert));
    }

    show({ type, message, persistMs = 3000, dismissible = true }) {
        // Normalizar tipos: error -> danger para consistencia
        const normalizedType = type === 'error' ? 'danger' : type;
        
        // Crear elemento de alerta
        const alert = document.createElement('div');
        alert.className = `alerta alerta--${normalizedType}`;
        alert.setAttribute('role', ['error', 'danger'].includes(normalizedType) ? 'alert' : 'status');
        alert.setAttribute('data-category', type);
        alert.setAttribute('data-auto-dismiss', 'true');

        // Icono basado en tipo
        const icon = this.getIcon(normalizedType);
        
        // Estructura HTML
        alert.innerHTML = `
            <span class="alerta__icon" aria-hidden="true">${icon}</span>
            <div class="alerta__content">${message}</div>
            ${dismissible ? '<button class="alerta__close" aria-label="Cerrar alerta" data-dismiss="alert"><span aria-hidden="true">×</span></button>' : ''}
        `;

        // Añadir al contenedor
        this.container.appendChild(alert);
        
        // Configurar comportamiento
        this.setupAlert(alert);
        
        // Limitar número de alertas
        this.enforceMaxAlerts();

        // Auto-dismiss (errores no se auto-cierran por defecto)
        if (persistMs > 0 && !['error', 'danger'].includes(normalizedType)) {
            setTimeout(() => this.dismiss(alert), persistMs);
        }

        return alert;
    }

    setupAlert(alert) {
        // Configurar botón de cierre
        const closeBtn = alert.querySelector('.alerta__close');
        if (closeBtn) {
            closeBtn.addEventListener('click', () => this.dismiss(alert));
        }

        // Aplicar animación de entrada
        requestAnimationFrame(() => {
            alert.classList.add('alerta--entering');
        });

        // Auto-dismiss para alertas server-side
        const category = alert.dataset.category;
        if (alert.dataset.autoDismiss === 'true' && !['error', 'danger'].includes(category)) {
            setTimeout(() => this.dismiss(alert), 3000);
        }
    }

    dismiss(alert) {
        if (!alert || !alert.parentNode) return;

        alert.classList.add('alerta--leaving');
        
        setTimeout(() => {
            if (alert.parentNode) {
                alert.remove();
            }
        }, 300); // Duración de la animación de salida
    }

    getIcon(type) {
        const icons = {
            success: '✅',
            danger: '❌',
            warning: '⚠️',
            info: 'ℹ️'
        };
        return icons[type] || '📢';
    }

    enforceMaxAlerts() {
        const alerts = this.container.querySelectorAll('.alerta');
        if (alerts.length > this.maxAlerts) {
            // Remover las alertas más antiguas
            const excess = alerts.length - this.maxAlerts;
            for (let i = 0; i < excess; i++) {
                this.dismiss(alerts[i]);
            }
        }
    }

    // Métodos de conveniencia
    success(message, persistMs = 3000) {
        return this.show({ type: 'success', message, persistMs });
    }

    error(message, persistMs = 0) { // Los errores no se auto-cierran
        return this.show({ type: 'error', message, persistMs });
    }

    warning(message, persistMs = 5000) {
        return this.show({ type: 'warning', message, persistMs });
    }

    info(message, persistMs = 4000) {
        return this.show({ type: 'info', message, persistMs });
    }

    // Limpiar todas las alertas
    clear() {
        const alerts = this.container.querySelectorAll('.alerta');
        alerts.forEach(alert => this.dismiss(alert));
    }

    // Contar alertas activas
    count() {
        return this.container.querySelectorAll('.alerta').length;
    }

    // Verificar si hay alertas de error
    hasErrors() {
        return this.container.querySelectorAll('.alerta--danger, .alerta--error').length > 0;
    }
}

// Instancia global
const alertSystem = new AlertSystem();

// API global simple
window.Alerts = {
    show: (config) => alertSystem.show(config),
    success: (message, persistMs) => alertSystem.success(message, persistMs),
    error: (message, persistMs) => alertSystem.error(message, persistMs),
    warning: (message, persistMs) => alertSystem.warning(message, persistMs),
    info: (message, persistMs) => alertSystem.info(message, persistMs),
    clear: () => alertSystem.clear(),
    count: () => alertSystem.count(),
    hasErrors: () => alertSystem.hasErrors()
};

// Inicialización cuando el DOM esté listo
document.addEventListener('DOMContentLoaded', () => {
    console.log('✅ Sistema unificado de alertas inicializado');
});

// Debug en desarrollo
if (typeof window !== 'undefined' && window.location.hostname === 'localhost') {
    window.AlertsDebug = alertSystem;
    console.log('🔧 AlertSystem debug disponible como window.AlertsDebug');
}