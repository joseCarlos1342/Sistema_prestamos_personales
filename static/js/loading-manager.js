/**
 * Sistema de Loading y Feedback Visual Avanzado
 * Mejora la experiencia de usuario durante operaciones largas
 */

class LoadingManager {
    constructor() {
        this.activeLoaders = new Set();
        this.init();
    }

    init() {
        this.createGlobalLoader();
        this.createToastContainer();
        this.setupFormInterceptors();
        this.setupAjaxInterceptors();
    }

    createGlobalLoader() {
        // Crear overlay global de loading
        const overlay = document.createElement('div');
        overlay.id = 'global-loading-overlay';
        overlay.className = 'loading-overlay hidden';
        overlay.innerHTML = `
            <div class="loading-spinner">
                <div class="spinner-ring">
                    <div></div><div></div><div></div><div></div>
                </div>
                <div class="loading-text">Procesando...</div>
                <div class="loading-progress">
                    <div class="progress-bar"></div>
                </div>
            </div>
        `;
        document.body.appendChild(overlay);
    }

    createToastContainer() {
        // Crear contenedor de notificaciones toast
        const container = document.createElement('div');
        container.id = 'toast-container';
        container.className = 'toast-container';
        document.body.appendChild(container);
    }

    show(message = 'Procesando...', showProgress = false) {
        const overlay = document.getElementById('global-loading-overlay');
        const textElement = overlay.querySelector('.loading-text');
        const progressElement = overlay.querySelector('.loading-progress');
        
        textElement.textContent = message;
        progressElement.style.display = showProgress ? 'block' : 'none';
        
        overlay.classList.remove('hidden');
        document.body.style.overflow = 'hidden';
        
        this.activeLoaders.add('global');
    }

    hide() {
        const overlay = document.getElementById('global-loading-overlay');
        overlay.classList.add('hidden');
        document.body.style.overflow = '';
        
        this.activeLoaders.delete('global');
    }

    updateProgress(percentage) {
        const progressBar = document.querySelector('.progress-bar');
        if (progressBar) {
            progressBar.style.width = `${percentage}%`;
        }
    }

    showButtonLoader(button, text = 'Procesando...') {
        if (button.dataset.originalText) return; // Ya está en loading
        
        button.dataset.originalText = button.innerHTML;
        button.disabled = true;
        button.innerHTML = `
            <span class="button-spinner"></span>
            ${text}
        `;
        button.classList.add('loading');
    }

    hideButtonLoader(button) {
        if (!button.dataset.originalText) return;
        
        button.innerHTML = button.dataset.originalText;
        button.disabled = false;
        button.classList.remove('loading');
        delete button.dataset.originalText;
    }

    showInlineLoader(elementId, message = 'Cargando...') {
        const element = document.getElementById(elementId);
        if (!element) return;

        const loader = document.createElement('div');
        loader.className = 'inline-loader';
        loader.innerHTML = `
            <div class="inline-spinner"></div>
            <span>${message}</span>
        `;
        loader.id = `loader-${elementId}`;
        
        element.appendChild(loader);
        this.activeLoaders.add(elementId);
    }

    hideInlineLoader(elementId) {
        const loader = document.getElementById(`loader-${elementId}`);
        if (loader) {
            loader.remove();
            this.activeLoaders.delete(elementId);
        }
    }

    setupFormInterceptors() {
        // Interceptar envío de formularios para mostrar loading
        document.addEventListener('submit', (e) => {
            const form = e.target;
            if (form.tagName !== 'FORM') return;

            const submitButton = form.querySelector('button[type="submit"], input[type="submit"]');
            if (submitButton) {
                this.showButtonLoader(submitButton, 'Enviando...');
            }

            // Auto-hide después de 10 segundos como fallback
            setTimeout(() => {
                if (submitButton) {
                    this.hideButtonLoader(submitButton);
                }
            }, 10000);
        });
    }

    setupAjaxInterceptors() {
        // Interceptar peticiones AJAX para mostrar loading automáticamente
        const originalFetch = window.fetch;
        window.fetch = (...args) => {
            this.show('Cargando datos...');
            
            return originalFetch(...args)
                .finally(() => {
                    this.hide();
                });
        };
    }

    // Sistema de Toast Notifications
    showToast(message, type = 'info', duration = 4000) {
        const toast = document.createElement('div');
        toast.className = `toast toast-${type}`;
        
        const icon = this.getToastIcon(type);
        toast.innerHTML = `
            <div class="toast-icon">${icon}</div>
            <div class="toast-content">
                <div class="toast-message">${message}</div>
            </div>
            <button class="toast-close">&times;</button>
        `;

        const container = document.getElementById('toast-container');
        container.appendChild(toast);

        // Animación de entrada
        setTimeout(() => toast.classList.add('show'), 100);

        // Auto-remove
        const removeToast = () => {
            toast.classList.remove('show');
            setTimeout(() => {
                if (toast.parentNode) {
                    container.removeChild(toast);
                }
            }, 300);
        };

        // Cerrar automáticamente
        if (duration > 0) {
            setTimeout(removeToast, duration);
        }

        // Botón de cerrar
        toast.querySelector('.toast-close').addEventListener('click', removeToast);
    }

    getToastIcon(type) {
        const icons = {
            success: '✅',
            error: '❌', 
            warning: '⚠️',
            info: 'ℹ️'
        };
        return icons[type] || icons.info;
    }

    // Utilidades de conveniencia
    success(message, duration = 4000) {
        this.showToast(message, 'success', duration);
    }

    error(message, duration = 6000) {
        this.showToast(message, 'error', duration);
    }

    warning(message, duration = 5000) {
        this.showToast(message, 'warning', duration);
    }

    info(message, duration = 4000) {
        this.showToast(message, 'info', duration);
    }

    // Loading para operaciones específicas
    async withLoading(promise, message = 'Procesando...') {
        this.show(message);
        try {
            const result = await promise;
            return result;
        } finally {
            this.hide();
        }
    }

    // Cleanup al salir de la página
    cleanup() {
        this.activeLoaders.clear();
        const overlay = document.getElementById('global-loading-overlay');
        if (overlay) overlay.remove();
        
        const toastContainer = document.getElementById('toast-container');
        if (toastContainer) toastContainer.remove();
    }
}

// Instancia global
const loadingManager = new LoadingManager();

// API global para fácil uso
window.Loading = {
    show: (message, showProgress) => loadingManager.show(message, showProgress),
    hide: () => loadingManager.hide(),
    updateProgress: (percentage) => loadingManager.updateProgress(percentage),
    showButton: (button, text) => loadingManager.showButtonLoader(button, text),
    hideButton: (button) => loadingManager.hideButtonLoader(button),
    showInline: (elementId, message) => loadingManager.showInlineLoader(elementId, message),
    hideInline: (elementId) => loadingManager.hideInlineLoader(elementId),
    success: (message, duration) => loadingManager.success(message, duration),
    error: (message, duration) => loadingManager.error(message, duration),
    warning: (message, duration) => loadingManager.warning(message, duration),
    info: (message, duration) => loadingManager.info(message, duration),
    withLoading: (promise, message) => loadingManager.withLoading(promise, message)
};

// Cleanup automático
window.addEventListener('beforeunload', () => {
    loadingManager.cleanup();
});

// Interceptar flash messages y convertirlas a toast
document.addEventListener('DOMContentLoaded', () => {
    const flashMessages = document.querySelectorAll('.alert');
    flashMessages.forEach(alert => {
        const message = alert.textContent.trim();
        const type = alert.classList.contains('alert-success') ? 'success' :
                    alert.classList.contains('alert-danger') ? 'error' :
                    alert.classList.contains('alert-warning') ? 'warning' : 'info';
        
        loadingManager.showToast(message, type);
        alert.style.display = 'none'; // Ocultar el flash message original
    });
});