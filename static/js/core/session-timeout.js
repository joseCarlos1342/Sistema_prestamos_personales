/**
 * Session Timeout Manager
 * ========================
 * Cierra sesión automáticamente después de inactividad prolongada.
 * 
 * IMPORTANTE: Esto es diferente al "Remember Me" (30 días/24h).
 * Este script detecta cuando la página está abierta pero el usuario
 * no interactúa (no mueve mouse, no escribe, no hace click).
 * 
 * Configuración:
 * - inactivityTimeout: 30 minutos sin actividad → logout
 * - warningTime: 5 minutos antes muestra advertencia
 */

(function() {
    'use strict';
    
    // ===== CONFIGURACIÓN =====
    const INACTIVITY_TIMEOUT = 30 * 60 * 1000; // 30 minutos en ms
    const WARNING_TIME = 5 * 60 * 1000;        // 5 minutos antes de logout
    const THROTTLE_DELAY = 1000;               // Throttle de actividad (1 seg)
    
    // ===== ESTADO =====
    let timeoutId = null;
    let warningTimeoutId = null;
    let lastActivity = Date.now();
    let warningShown = false;
    
    // ===== DETECTAR ACTIVIDAD =====
    const activityEvents = ['mousemove', 'keypress', 'click', 'scroll', 'touchstart'];
    
    let throttleTimer = null;
    function handleActivity() {
        // Throttle para evitar demasiadas actualizaciones
        if (throttleTimer) return;
        
        throttleTimer = setTimeout(() => {
            throttleTimer = null;
        }, THROTTLE_DELAY);
        
        lastActivity = Date.now();
        
        // Si la advertencia está visible, ocultarla
        if (warningShown) {
            hideWarning();
        }
        
        // Reiniciar timers
        resetTimers();
    }
    
    // ===== TIMERS =====
    function resetTimers() {
        clearTimeout(timeoutId);
        clearTimeout(warningTimeoutId);
        
        // Timer para mostrar advertencia
        warningTimeoutId = setTimeout(() => {
            showWarning();
        }, INACTIVITY_TIMEOUT - WARNING_TIME);
        
        // Timer para logout
        timeoutId = setTimeout(() => {
            performLogout();
        }, INACTIVITY_TIMEOUT);
    }
    
    // ===== ADVERTENCIA =====
    function showWarning() {
        if (warningShown) return;
        warningShown = true;
        
        // Usar el sistema de alertas global si existe
        if (window.Alerts && typeof window.Alerts.warning === 'function') {
            window.Alerts.warning(
                '⏱️ Tu sesión expirará en 5 minutos por inactividad. Mueve el mouse para continuar.',
                { duration: 30000 }
            );
        } else {
            // Fallback: crear toast simple
            const toast = document.createElement('div');
            toast.id = 'session-warning-toast';
            toast.style.cssText = `
                position: fixed;
                top: 20px;
                right: 20px;
                background: linear-gradient(135deg, #f59e0b, #d97706);
                color: white;
                padding: 16px 24px;
                border-radius: 12px;
                box-shadow: 0 8px 24px rgba(0, 0, 0, 0.2);
                z-index: 10000;
                font-family: var(--font-sans, system-ui, sans-serif);
                font-size: 14px;
                font-weight: 500;
                display: flex;
                align-items: center;
                gap: 12px;
                animation: slideIn 0.3s ease;
            `;
            toast.innerHTML = `
                <span style="font-size: 20px;">⏱️</span>
                <span>Tu sesión expirará en 5 minutos por inactividad</span>
            `;
            
            // Agregar estilos de animación si no existen
            if (!document.getElementById('session-timeout-styles')) {
                const style = document.createElement('style');
                style.id = 'session-timeout-styles';
                style.textContent = `
                    @keyframes slideIn {
                        from { transform: translateX(100%); opacity: 0; }
                        to { transform: translateX(0); opacity: 1; }
                    }
                    @keyframes slideOut {
                        from { transform: translateX(0); opacity: 1; }
                        to { transform: translateX(100%); opacity: 0; }
                    }
                `;
                document.head.appendChild(style);
            }
            
            document.body.appendChild(toast);
        }
    }
    
    function hideWarning() {
        warningShown = false;
        
        const toast = document.getElementById('session-warning-toast');
        if (toast) {
            toast.style.animation = 'slideOut 0.3s ease';
            setTimeout(() => toast.remove(), 300);
        }
    }
    
    // ===== LOGOUT =====
    function performLogout() {
        // Mostrar mensaje antes de redirigir
        if (window.Alerts && typeof window.Alerts.info === 'function') {
            window.Alerts.info('Sesión cerrada por inactividad. Redirigiendo...', { duration: 3000 });
        }
        
        // Redirigir a logout con razón
        setTimeout(() => {
            window.location.href = '/logout?reason=inactivity';
        }, 1500);
    }
    
    // ===== INICIALIZACIÓN =====
    function init() {
        // No inicializar en páginas de login/registro
        const noTimeoutPages = ['/login', '/register', '/forgot-password', '/reset-password'];
        if (noTimeoutPages.some(page => window.location.pathname.startsWith(page))) {
            return;
        }
        
        // Registrar eventos de actividad
        activityEvents.forEach(event => {
            document.addEventListener(event, handleActivity, { passive: true });
        });
        
        // Iniciar timers
        resetTimers();
        
        console.log('🔒 Session timeout manager inicializado (30 min inactividad)');
    }
    
    // Iniciar cuando el DOM esté listo
    if (document.readyState === 'loading') {
        document.addEventListener('DOMContentLoaded', init);
    } else {
        init();
    }
    
    // Exponer para debugging
    window.__sessionTimeout = {
        getLastActivity: () => new Date(lastActivity).toLocaleTimeString(),
        getTimeRemaining: () => Math.max(0, INACTIVITY_TIMEOUT - (Date.now() - lastActivity)) / 1000 + ' segundos'
    };
})();
