/**
 * ============================================================================
 * LOADING MANAGER - SISTEMA COMPLETO DE ESTADOS DE CARGA
 * ============================================================================
 *
 * Provides comprehensive loading states and visual feedback
 * Integrated with design system and accessibility standards
 * WCAG 2.2 AA compliant with ARIA support
 */

class LoadingManager {
    constructor() {
        this.activeLoaders = new Set();
        this.overlayId = 'global-loading-overlay';
        this.toastContainerId = 'toast-container';
        this.templates = this.createTemplates();
        this.isNavigationLoading = false;
        this.init();
    }

    /**
     * Initialize the loading manager
     */
    init() {
        this.createGlobalLoader();
        this.createToastContainer();
        this.setupFormInterceptors();
        this.setupAjaxInterceptors();
        this.setupAccessibility();
    }

    /**
     * Create reusable HTML templates
     */
    createTemplates() {
        return {
            spinner: `
                <div class="loading-spinner" role="dialog" aria-modal="true" aria-labelledby="loading-text" tabindex="-1">
                    <div class="spinner-ring" aria-hidden="true">
                        <div></div><div></div><div></div><div></div>
                    </div>
                    <div class="loading-text" id="loading-text">Processing...</div>
                    <div class="loading-progress" aria-hidden="true" style="display: none;">
                        <div class="progress-bar" role="progressbar" aria-valuenow="0" aria-valuemin="0" aria-valuemax="100"></div>
                    </div>
                </div>
            `,
            toast: (type, icon, message) => `
                <div class="toast-icon" aria-hidden="true">${icon}</div>
                <div class="toast-content">
                    <div class="toast-message">${this.escapeHtml(message)}</div>
                </div>
                <button class="toast-close" aria-label="Close notification" type="button">&times;</button>
            `,
            inlineLoader: (message) => `
                <div class="inline-spinner" aria-hidden="true"></div>
                <span>${this.escapeHtml(message)}</span>
            `,
            buttonSpinner: `<span class="button-spinner" aria-hidden="true"></span>`
        };
    }

    /**
     * Create global loading overlay
     */
    createGlobalLoader() {
        if (document.getElementById(this.overlayId)) {
            return; // Already exists
        }

        const overlay = document.createElement('div');
        overlay.id = this.overlayId;
        overlay.className = 'loading-overlay';
        overlay.setAttribute('aria-hidden', 'true');
        overlay.setAttribute('aria-live', 'polite');
        overlay.style.display = 'none';
        // nosemgrep: javascript.browser.security.improper-innerhtml
        overlay.innerHTML = this.templates.spinner;

        document.body.appendChild(overlay);
    }

    /**
     * Create toast notifications container
     */
    createToastContainer() {
        if (document.getElementById(this.toastContainerId)) {
            return; // Already exists
        }

        const container = document.createElement('div');
        container.id = this.toastContainerId;
        container.className = 'toast-container';
        container.setAttribute('role', 'status');
        container.setAttribute('aria-live', 'polite');
        container.setAttribute('aria-label', 'Notifications');

        document.body.appendChild(container);
    }

    /**
     * Setup accessibility features
     */
    setupAccessibility() {
        // Focus management for overlay
        document.addEventListener('keydown', (e) => {
            const overlay = document.getElementById(this.overlayId);
            if (overlay && overlay.getAttribute('aria-hidden') === 'false' && e.key === 'Escape') {
                this.hide();
            }
        });
    }

    /**
     * Show navigation specific loading indicator (top progress bar)
     */
    showNavigation() {
        this.isNavigationLoading = true;
        document.documentElement.classList.add('nav-loading');
    }

    /**
     * Hide navigation specific loading indicator
     */
    hideNavigation() {
        this.isNavigationLoading = false;
        document.documentElement.classList.remove('nav-loading');
    }

    /**
     * Show global loading overlay
     * @param {string} message - Loading message
     * @param {boolean} showProgress - Show progress bar
     */
    show(message = 'Processing...', showProgress = false) {
        const overlay = document.getElementById(this.overlayId);
        if (!overlay) {
            console.warn('[LoadingManager] Global loading overlay not found');
            return;
        }

        const textElement = overlay.querySelector('.loading-text');
        const progressElement = overlay.querySelector('.loading-progress');
        const spinner = overlay.querySelector('.loading-spinner');

        if (textElement) {
            textElement.textContent = message;
        }

        if (progressElement) {
            // Suppress internal progress bar if a navigation indicator is already active
            const shouldShow = showProgress && !this.isNavigationLoading;
            progressElement.style.display = shouldShow ? 'block' : 'none';
            if (shouldShow) {
                progressElement.setAttribute('aria-hidden', 'false');
            }
        }

        // Show overlay
        overlay.style.display = 'flex';
        overlay.setAttribute('aria-hidden', 'false');
        overlay.setAttribute('aria-busy', 'true');

        // Focus management
        if (spinner) {
            spinner.focus();
        }

        // Prevent body scroll
        document.body.style.overflow = 'hidden';
        document.body.classList.add('modal-open');

        this.activeLoaders.add('global');
    }

    /**
     * Hide global loading overlay
     */
    hide() {
        const overlay = document.getElementById(this.overlayId);
        if (!overlay) {
            console.warn('[LoadingManager] Global loading overlay not found for hide');
            return;
        }

        overlay.style.display = 'none';
        overlay.setAttribute('aria-hidden', 'true');
        overlay.setAttribute('aria-busy', 'false');

        // Restore body scroll
        document.body.style.overflow = '';
        document.body.classList.remove('modal-open');

        this.activeLoaders.delete('global');
    }

    /**
     * Update progress bar
     * @param {number} percentage - Progress percentage (0-100)
     */
    updateProgress(percentage) {
        const progressBar = document.querySelector(`#${this.overlayId} .progress-bar`);
        if (progressBar) {
            const clampedPercentage = Math.max(0, Math.min(100, percentage));
            progressBar.style.width = `${clampedPercentage}%`;
            progressBar.setAttribute('aria-valuenow', clampedPercentage);
        } else {
            console.warn('[LoadingManager] Progress bar not found');
        }
    }

    /**
     * Show loading state on button
     * @param {HTMLElement} button - Button element
     * @param {string} text - Loading text
     */
    showButtonLoader(button, text = 'Processing...') {
        if (!button || button.dataset.originalText) {
            return; // Invalid button or already loading
        }

        button.dataset.originalText = button.innerHTML;
        button.disabled = true;
        button.setAttribute('aria-busy', 'true');
        // nosemgrep: javascript.browser.security.improper-innerhtml
        button.innerHTML = `${this.templates.buttonSpinner} ${this.escapeHtml(text)}`;
        button.classList.add('loading');
    }

    /**
     * Hide loading state from button
     * @param {HTMLElement} button - Button element
     */
    hideButtonLoader(button) {
        if (!button || !button.dataset.originalText) {
            return; // Invalid button or not loading
        }

        button.innerHTML = button.dataset.originalText;
        button.disabled = false;
        button.removeAttribute('aria-busy');
        button.classList.remove('loading');
        delete button.dataset.originalText;
    }

    /**
     * Show inline loader in element
     * @param {string} elementId - Target element ID
     * @param {string} message - Loading message
     */
    showInlineLoader(elementId, message = 'Loading...') {
        const element = document.getElementById(elementId);
        if (!element) {
            console.warn(`[LoadingManager] Element with ID '${elementId}' not found`);
            return;
        }

        const existingLoader = document.getElementById(`loader-${elementId}`);
        if (existingLoader) {
            return; // Already has loader
        }

        const loader = document.createElement('div');
        loader.className = 'inline-loader';
        loader.id = `loader-${elementId}`;
        loader.setAttribute('aria-live', 'polite');
        // nosemgrep: javascript.browser.security.improper-innerhtml
        loader.innerHTML = this.templates.inlineLoader(message);

        element.appendChild(loader);
        this.activeLoaders.add(elementId);
    }

    /**
     * Hide inline loader from element
     * @param {string} elementId - Target element ID
     */
    hideInlineLoader(elementId) {
        const loader = document.getElementById(`loader-${elementId}`);
        if (loader) {
            loader.remove();
            this.activeLoaders.delete(elementId);
        }
    }

    /**
     * Setup form loading interceptors
     */
    setupFormInterceptors() {
        document.addEventListener('submit', (e) => {
            const form = e.target;
            if (form.tagName !== 'FORM' || form.dataset.noLoading === 'true') {
                return;
            }

            const submitButton = form.querySelector('button[type="submit"], input[type="submit"]');
            if (submitButton) {
                this.showButtonLoader(submitButton, 'Submitting...');
            }

            // Add form loading class
            form.classList.add('form-loading');

            // Auto-hide after 15 seconds as fallback
            setTimeout(() => {
                if (submitButton) {
                    this.hideButtonLoader(submitButton);
                }
                form.classList.remove('form-loading');
            }, 15000);
        });
    }

    /**
     * Setup AJAX loading interceptors
     */
    setupAjaxInterceptors() {
        const originalFetch = window.fetch;
        let loadingTimeout;

        window.fetch = (...args) => {
            // Only show loading for requests that might take time
            const url = typeof args[0] === 'string' ? args[0] : args[0]?.url || '';
            // Skip loading overlay for health checks and API endpoints
            // that handle their own loading states (AJAX pagination, lazy load, etc.)
            const shouldShowLoading = !url.includes('ping') 
                && !url.includes('health')
                && !url.includes('/api/')
                && !url.includes('/lazy/');

            if (shouldShowLoading && !this.isNavigationLoading) {
                // Debounce rapid requests
                clearTimeout(loadingTimeout);
                loadingTimeout = setTimeout(() => {
                    this.show('Loading data...');
                }, 200);
            }

            return originalFetch(...args)
                .finally(() => {
                    clearTimeout(loadingTimeout);
                    if (shouldShowLoading) {
                        this.hide();
                    }
                });
        };
    }

    /**
     * Show toast notification
     * @param {string} message - Notification message
     * @param {string} type - Toast type (success, error, warning, info)
     * @param {number} duration - Auto-hide duration in ms (0 = no auto-hide)
     */
    showToast(message, type = 'info', duration = 4000) {
        const container = document.getElementById(this.toastContainerId);
        if (!container) {
            console.warn('[LoadingManager] Toast container not found');
            return;
        }

        const toast = document.createElement('div');
        const toastId = `toast-${Date.now()}-${Math.random().toString(36).substr(2, 9)}`;

        toast.id = toastId;
        toast.className = `toast toast-${type}`;
        toast.setAttribute('role', 'alert');
        toast.setAttribute('aria-live', 'assertive');

        const icon = this.getToastIcon(type);
        // nosemgrep: javascript.browser.security.improper-innerhtml
        toast.innerHTML = this.templates.toast(type, icon, message);

        container.appendChild(toast);

        // Entrance animation
        requestAnimationFrame(() => {
            toast.classList.add('show');
        });

        // Auto-remove function
        const removeToast = () => {
            toast.classList.remove('show');
            setTimeout(() => {
                if (toast.parentNode) {
                    container.removeChild(toast);
                }
            }, 300);
        };

        // Auto-hide
        let autoHideTimeout;
        if (duration > 0) {
            autoHideTimeout = setTimeout(removeToast, duration);
        }

        // Close button
        const closeButton = toast.querySelector('.toast-close');
        if (closeButton) {
            closeButton.addEventListener('click', () => {
                clearTimeout(autoHideTimeout);
                removeToast();
            });
        }

        return {
            remove: removeToast,
            element: toast
        };
    }

    /**
     * Get icon for toast type
     * @param {string} type - Toast type
     * @returns {string} Icon character
     */
    getToastIcon(type) {
        const icons = {
            success: '✅',
            error: '❌',
            warning: '⚠️',
            info: 'ℹ️'
        };
        return icons[type] || icons.info;
    }

    /**
     * Convenience methods for different toast types
     */
    success(message, duration = 4000) {
        return this.showToast(message, 'success', duration);
    }

    error(message, duration = 6000) {
        return this.showToast(message, 'error', duration);
    }

    warning(message, duration = 5000) {
        return this.showToast(message, 'warning', duration);
    }

    info(message, duration = 4000) {
        return this.showToast(message, 'info', duration);
    }

    /**
     * Wrap promise with loading state
     * @param {Promise} promise - Promise to wrap
     * @param {string} message - Loading message
     * @returns {Promise} Original promise result
     */
    async withLoading(promise, message = 'Processing...') {
        this.show(message);
        try {
            const result = await promise;
            return result;
        } catch (error) {
            console.error('[LoadingManager] Promise failed:', error);
            throw error;
        } finally {
            this.hide();
        }
    }

    /**
     * Add loading state to element
     * @param {string|HTMLElement} element - Element or element ID
     * @param {string} type - Loading type (card, table, form)
     */
    addLoadingState(element, type = 'card') {
        const el = typeof element === 'string' ? document.getElementById(element) : element;
        if (!el) return;

        el.classList.add(`${type}-loading`);
        el.setAttribute('aria-busy', 'true');
    }

    /**
     * Remove loading state from element
     * @param {string|HTMLElement} element - Element or element ID
     * @param {string} type - Loading type (card, table, form)
     */
    removeLoadingState(element, type = 'card') {
        const el = typeof element === 'string' ? document.getElementById(element) : element;
        if (!el) return;

        el.classList.remove(`${type}-loading`);
        el.removeAttribute('aria-busy');
    }

    /**
     * Escape HTML to prevent XSS
     * @param {string} text - Text to escape
     * @returns {string} Escaped text
     */
    escapeHtml(text) {
        const div = document.createElement('div');
        div.textContent = text;
        return div.innerHTML;
    }

    /**
     * Cleanup all loading states and elements
     */
    cleanup() {
        this.activeLoaders.clear();

        const overlay = document.getElementById(this.overlayId);
        if (overlay) {
            overlay.remove();
        }

        const toastContainer = document.getElementById(this.toastContainerId);
        if (toastContainer) {
            toastContainer.remove();
        }

        // Restore body state
        document.body.style.overflow = '';
        document.body.classList.remove('modal-open');

        // Cleanup navigation state
        this.hideNavigation();
    }

    /**
     * Get current loading state
     * @returns {Object} Loading state information
     */
    getState() {
        return {
            activeLoaders: Array.from(this.activeLoaders),
            globalLoading: this.activeLoaders.has('global'),
            overlayVisible: document.getElementById(this.overlayId)?.getAttribute('aria-hidden') === 'false'
        };
    }
}

// Create global instance
const loadingManager = new LoadingManager();

// Global API for easy access
window.Loading = {
    show: (message, showProgress) => loadingManager.show(message, showProgress),
    hide: () => loadingManager.hide(),
    updateProgress: (percentage) => loadingManager.updateProgress(percentage),
    showButton: (button, text) => loadingManager.showButtonLoader(button, text),
    hideButton: (button) => loadingManager.hideButtonLoader(button),
    showInline: (elementId, message) => loadingManager.showInlineLoader(elementId, message),
    hideInline: (elementId) => loadingManager.hideInlineLoader(elementId),
    addState: (element, type) => loadingManager.addLoadingState(element, type),
    removeState: (element, type) => loadingManager.removeLoadingState(element, type),
    success: (message, duration) => loadingManager.success(message, duration),
    error: (message, duration) => loadingManager.error(message, duration),
    warning: (message, duration) => loadingManager.warning(message, duration),
    info: (message, duration) => loadingManager.info(message, duration),
    withLoading: (promise, message) => loadingManager.withLoading(promise, message),
    showNavigation: () => loadingManager.showNavigation(),
    hideNavigation: () => loadingManager.hideNavigation(),
    getState: () => loadingManager.getState()
};

// Auto-cleanup on page unload
window.addEventListener('beforeunload', () => {
    loadingManager.cleanup();
});

// Initialize when DOM is ready
if (document.readyState === 'loading') {
    document.addEventListener('DOMContentLoaded', () => {
        console.log('✅ LoadingManager initialized with design system integration');
    });
} else {
    console.log('✅ LoadingManager initialized with design system integration');
}

// Export for module systems
if (typeof module !== 'undefined' && module.exports) {
    module.exports = LoadingManager;
}
