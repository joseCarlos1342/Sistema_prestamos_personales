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
        // Construcción segura del DOM
        const iconSpan = document.createElement('span');
        iconSpan.className = 'alerta__icon';
        iconSpan.setAttribute('aria-hidden', 'true');
        // nosemgrep: javascript.browser.security.improper-innerhtml
        iconSpan.innerHTML = icon; // Safe: icons are static SVGs from getIcon()

        const contentDiv = document.createElement('div');
        contentDiv.className = 'alerta__content';
        contentDiv.textContent = message; // Safe: text content prevents XSS

        alert.appendChild(iconSpan);
        alert.appendChild(contentDiv);

        if (dismissible) {
            const closeBtn = document.createElement('button');
            closeBtn.className = 'alerta__close';
            closeBtn.setAttribute('aria-label', 'Cerrar alerta');
            closeBtn.setAttribute('data-dismiss', 'alert');
            closeBtn.innerHTML = '<span aria-hidden="true"><svg xmlns="http://www.w3.org/2000/svg" width="16" height="16" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2" stroke-linecap="round" stroke-linejoin="round"><line x1="18" y1="6" x2="6" y2="18"></line><line x1="6" y1="6" x2="18" y2="18"></line></svg></span>';
            alert.appendChild(closeBtn);
        }

        // Añadir al contenedor
        this.container.appendChild(alert);

        // Configurar comportamiento
        this.setupAlert(alert);

        // Limitar número de alertas
        this.enforceMaxAlerts();

        // Auto-dismiss (todas las alertas se auto-cierran)
        if (persistMs > 0) {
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

        // Auto-dismiss para alertas server-side (todas las alertas después de 3 segundos)
        const category = alert.dataset.category;
        if (alert.dataset.autoDismiss === 'true') {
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
            success: '<svg xmlns="http://www.w3.org/2000/svg" width="20" height="20" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2" stroke-linecap="round" stroke-linejoin="round"><polyline points="20 6 9 17 4 12"></polyline></svg>',
            danger: '<svg xmlns="http://www.w3.org/2000/svg" width="20" height="20" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2" stroke-linecap="round" stroke-linejoin="round"><circle cx="12" cy="12" r="10"></circle><line x1="15" y1="9" x2="9" y2="15"></line><line x1="9" y1="9" x2="15" y2="15"></line></svg>',
            warning: '<svg xmlns="http://www.w3.org/2000/svg" width="20" height="20" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2" stroke-linecap="round" stroke-linejoin="round"><path d="M10.29 3.86L1.82 18a2 2 0 0 0 1.71 3h16.94a2 2 0 0 0 1.71-3L13.71 3.86a2 2 0 0 0-3.42 0z"></path><line x1="12" y1="9" x2="12" y2="13"></line><line x1="12" y1="17" x2="12.01" y2="17"></line></svg>',
            info: '<svg xmlns="http://www.w3.org/2000/svg" width="20" height="20" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2" stroke-linecap="round" stroke-linejoin="round"><circle cx="12" cy="12" r="10"></circle><line x1="12" y1="16" x2="12" y2="12"></line><line x1="12" y1="8" x2="12.01" y2="8"></line></svg>'
        };
        return icons[type] || icons['info'];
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

    error(message, persistMs = 3000) { // Los errores también se auto-cierran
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
if (typeof window !== 'undefined' && window.location && window.location.hostname === 'localhost') {
    window.AlertsDebug = alertSystem;
    console.log('🔧 AlertSystem debug disponible como window.AlertsDebug');
}